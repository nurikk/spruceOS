import os
import queue
import subprocess
import threading
from pathlib import Path

import sdl2
from sdl2 import sdlmixer

from utils.logger import PyUiLogger
from utils.time_logger import log_timing


# Commands for the worker
class _Cmd:
    def __init__(self, name: str, args: tuple[object, ...] = (), kwargs: dict | None = None, resp_q: queue.Queue[object] | None = None):
        self.name = name
        self.args = args
        self.kwargs = {} if kwargs is None else kwargs
        self.resp_q = resp_q

class Sdl2AudioPlayer:
    # Worker state
    _worker_thread: threading.Thread | None = None
    _cmd_q: queue.Queue[_Cmd] | None = None
    _running = False

    # Public state
    _initialized = False
    _init_failed = False
    _current_volume = 128  # 0..128

    # Worker-owned resources (only touched by worker thread)
    # chunk_map: path -> Mix_Chunk pointer, music_map: path -> Mix_Music pointer
    # NOTE: these are stored and freed only in worker
    # (the main thread NEVER touches these pointers).
    # Worker owns lifecycle.
    @staticmethod
    def _ensure_worker():
        if Sdl2AudioPlayer._worker_thread and Sdl2AudioPlayer._running:
            return

        Sdl2AudioPlayer._cmd_q = queue.Queue()
        Sdl2AudioPlayer._running = True
        Sdl2AudioPlayer._worker_thread = threading.Thread(target=Sdl2AudioPlayer._worker_loop, daemon=True)
        Sdl2AudioPlayer._worker_thread.start()
        PyUiLogger.get_logger().info("Sdl2AudioPlayer worker thread started.")

    @staticmethod
    def _get_command_queue() -> queue.Queue[_Cmd]:
        command_queue = Sdl2AudioPlayer._cmd_q
        if command_queue is None:
            raise RuntimeError("Sdl2AudioPlayer worker is not initialized")
        return command_queue

    @staticmethod
    def _send_cmd(cmd_name, *args, expect_reply=False, **kwargs):
        Sdl2AudioPlayer._ensure_worker()
        resp_q: queue.Queue[object] | None = queue.Queue(maxsize=1) if expect_reply else None
        cmd = _Cmd(cmd_name, args=args, kwargs=kwargs, resp_q=resp_q)
        Sdl2AudioPlayer._get_command_queue().put(cmd)
        if expect_reply:
            try:
                if resp_q is not None:
                    return resp_q.get(timeout=2.0)
                return None
            except queue.Empty:
                return None
        return None

    # Public API: these post commands to the worker and return immediately (or return result)
    @staticmethod
    def _init():
        with log_timing("SDL2 Audio initialization", PyUiLogger.get_logger()):    
            # Move init into worker; main thread asks worker to init
            res = Sdl2AudioPlayer._send_cmd("init", expect_reply=True)
            # res will be True/False or None on timeout
            if res is True:
                Sdl2AudioPlayer._initialized = True
                Sdl2AudioPlayer._init_failed = False
            else:
                Sdl2AudioPlayer._initialized = False
                Sdl2AudioPlayer._init_failed = True

    @staticmethod
    def audio_set_volume(volume: int):
        # Map 0..10 -> 0..128 as before
        vol = max(0, min(128, int(volume * 12.8)))
        Sdl2AudioPlayer._current_volume = vol
        Sdl2AudioPlayer._send_cmd("set_volume", vol)

    @staticmethod
    def audio_play_wav(file_path: str):
        Sdl2AudioPlayer._send_cmd("play_wav_once", file_path)

    @staticmethod
    def audio_loop_wav(file_path: str):
        # stops any existing loop and starts a new looping WAV
        Sdl2AudioPlayer._send_cmd("start_loop_wav", file_path)

    @staticmethod
    def mp3_to_safe_ogg(mp3_path: str) -> str | None:
        """
        Convert MP3 to OGG once. Returns path to OGG or None on failure.
        """
        src = Path(mp3_path)
        if not src.exists():
            return None

        safe_path = src.with_suffix(".__safe__.ogg")

        # Already converted?
        if safe_path.exists():
            return str(safe_path)

        PyUiLogger.get_logger().warning(f"Converting MP3 to safe OGG: {src.name}")

        try:
            result = subprocess.run(
                [
                    "ffmpeg",
                    "-y",                 # overwrite if partial exists
                    "-v", "error",
                    "-i", str(src),
                    "-c:a", "libvorbis",
                    "-q:a", "4",
                    str(safe_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=10,
                check=False,
            )
            if result.returncode != 0:
                PyUiLogger.get_logger().warning(f"FFmpeg failed converting {src}")
                return None

            return str(safe_path)

        except (OSError, subprocess.TimeoutExpired) as error:
            PyUiLogger.get_logger().warning(f"MP3 conversion failed for {src}: {error}")
            return None           
         
    @staticmethod
    def audio_loop_mp3(file_path: str):
        Sdl2AudioPlayer._send_cmd("start_loop_music", file_path)

    @staticmethod
    def audio_stop_loop():
        Sdl2AudioPlayer._send_cmd("stop_loop")

    @staticmethod
    def audio_cleanup():
        # Request worker to cleanup and terminate; block until worker exits or timeout
        Sdl2AudioPlayer._send_cmd("cleanup")
        if Sdl2AudioPlayer._worker_thread:
            Sdl2AudioPlayer._worker_thread.join(timeout=3.0)
        Sdl2AudioPlayer._worker_thread = None
        Sdl2AudioPlayer._cmd_q = None
        Sdl2AudioPlayer._running = False
        Sdl2AudioPlayer._initialized = False
        Sdl2AudioPlayer._init_failed = False
        PyUiLogger.get_logger().info("Sdl2AudioPlayer cleaned up.")

    @staticmethod
    def load_wav(file_path: str):
        """Preload a WAV file into the worker's chunk_map."""
        return Sdl2AudioPlayer._send_cmd("preload_wav", file_path, expect_reply=True)
    
    # --------------------------
    # Worker implementation below
    # --------------------------
    @staticmethod
    def _worker_loop():
        """
        All SDL_mixer and SDL2 calls happen here ONLY.
        Commands come in through _cmd_q. Worker maintains its own maps.
        """
        chunk_map = {}  # path -> Mix_Chunk pointer
        music_map = {}  # path -> Mix_Music pointer
        loop_channel = None
        loop_music_path = None
        loop_chunk_path = None

        def reply_ok(resp_q, ok=True):
            if resp_q:
                try:
                    resp_q.put(ok, timeout=0.5)
                except queue.Full:
                    return

        # Helper wrappers (worker-only)
        def worker_init():
            try:
                # check driver
                driver = sdl2.SDL_GetCurrentAudioDriver()
                if driver:
                    PyUiLogger.get_logger().info(f"Audio driver (pre-init): {driver.decode()}")
                else:
                    PyUiLogger.get_logger().warning("No SDL audio driver detected (pre-init).")

                if sdl2.SDL_InitSubSystem(sdl2.SDL_INIT_AUDIO) != 0:
                    PyUiLogger.get_logger().warning(f"SDL_InitSubSystem failed: {sdl2.SDL_GetError().decode()}")
                    return False

                # Try a few formats
                opened = False
                for freq, buf in [(44100, 1024), (22050, 1024), (16000, 512)]:
                    try:
                        if sdlmixer.Mix_OpenAudio(freq, sdl2.AUDIO_S16SYS, 2, buf) == 0:
                            PyUiLogger.get_logger().info(f"Mix_OpenAudio succeeded: {freq}@{buf}")
                            opened = True
                            break
                        else:
                            PyUiLogger.get_logger().warning(f"Mix_OpenAudio({freq}) failed: {sdlmixer.Mix_GetError().decode()}")
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Mix_OpenAudio failed: {error}")
                if not opened:
                    return False
                sdlmixer.Mix_AllocateChannels(8)
                # set the initial volume
                sdlmixer.Mix_Volume(-1, Sdl2AudioPlayer._current_volume)
                sdlmixer.Mix_VolumeMusic(Sdl2AudioPlayer._current_volume)
                return True
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"SDL audio initialization failed: {error}")
                return False

        def safe_load_chunk(path):
            if path in chunk_map:
                return chunk_map[path]
            try:
                c = sdlmixer.Mix_LoadWAV(path.encode())
                if not c:
                    PyUiLogger.get_logger().warning(f"Mix_LoadWAV failed for {path}: {sdlmixer.Mix_GetError().decode()}")
                    return None
                chunk_map[path] = c
                return c
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Mix_LoadWAV failed for {path}: {error}")
                return None

        def safe_load_music(path):
            if path in music_map:
                return music_map[path]
            try:
                m = sdlmixer.Mix_LoadMUS(path.encode())
                if not m:
                    PyUiLogger.get_logger().warning(f"Mix_LoadMUS failed for {path}: {sdlmixer.Mix_GetError().decode()}")
                    return None
                music_map[path] = m
                return m
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Mix_LoadMUS failed for {path}: {error}")
                return None

        def reinit_audio():
            """Tear down and reinitialize SDL2 audio (e.g. after sleep/wake kills ALSA)."""
            nonlocal loop_channel, loop_music_path, loop_chunk_path
            PyUiLogger.get_logger().warning("Reinitializing SDL2 audio after sleep/wake...")
            loop_channel = None
            loop_music_path = None
            loop_chunk_path = None
            # Save paths so we can re-preload after reinit
            old_chunk_paths = list(chunk_map.keys())
            for p, cptr in list(chunk_map.items()):
                try:
                    sdlmixer.Mix_FreeChunk(cptr)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    PyUiLogger.get_logger().warning(f"Could not free audio chunk during reinitialization: {error}")
            chunk_map.clear()
            for p, mptr in list(music_map.items()):
                try:
                    sdlmixer.Mix_FreeMusic(mptr)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    PyUiLogger.get_logger().warning(f"Could not free audio music during reinitialization: {error}")
            music_map.clear()
            try:
                sdlmixer.Mix_CloseAudio()
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Could not close audio during reinitialization: {error}")
            try:
                sdl2.SDL_QuitSubSystem(sdl2.SDL_INIT_AUDIO)
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Could not quit SDL audio subsystem during reinitialization: {error}")
            ok = worker_init()
            if ok:
                PyUiLogger.get_logger().info("SDL2 audio reinit succeeded.")
                # Re-preload previously cached WAVs
                for p in old_chunk_paths:
                    safe_load_chunk(p)
            else:
                PyUiLogger.get_logger().warning("SDL2 audio reinit failed.")
            return ok

        def stop_loop_internal():
            nonlocal loop_channel, loop_music_path, loop_chunk_path
            # Stop both music and chunk loop if present
            try:
                if loop_channel is not None:
                    sdlmixer.Mix_HaltChannel(loop_channel)
                if loop_music_path:
                    sdlmixer.Mix_HaltMusic()
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Could not stop audio loop: {error}")

            # Wait for channels to settle
            for _ in range(50):
                # check playing channel (if any)
                try:
                    playing = sdlmixer.Mix_Playing(loop_channel) if loop_channel is not None else 0
                except (OSError, RuntimeError, TypeError, ValueError):
                    playing = 0
                if not playing:
                    break
                sdl2.SDL_Delay(10)

            # do NOT free chunk/music here if you want to be extra-safe.
            # We'll free in cleanup() below.
            loop_channel = None
            loop_music_path = None
            loop_chunk_path = None

        # Initialize audio now (worker does the actual init)
        init_ok = worker_init()
        # post result to main via shared flags
        Sdl2AudioPlayer._initialized = init_ok
        Sdl2AudioPlayer._init_failed = not init_ok

        # main worker loop
        while Sdl2AudioPlayer._running:
            try:
                cmd = Sdl2AudioPlayer._get_command_queue().get(timeout=0.2)
            except queue.Empty:
                # Check if device requested audio reinit (e.g. A30 after sleep/wake)
                if os.path.exists("/tmp/audio_reinit_needed"):
                    os.remove("/tmp/audio_reinit_needed")
                    reinit_audio()
                continue

            try:
                name = cmd.name
                if name == "init":
                    reply_ok(cmd.resp_q, init_ok)
                elif name == "set_volume":
                    if not cmd.args or not isinstance(cmd.args[0], int):
                        reply_ok(cmd.resp_q, False)
                        continue
                    vol = cmd.args[0]
                    try:
                        sdlmixer.Mix_Volume(-1, vol)
                        sdlmixer.Mix_VolumeMusic(vol)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not set audio volume: {error}")
                    reply_ok(cmd.resp_q, True)
                elif name == "preload_wav":
                    if not cmd.args or not isinstance(cmd.args[0], str):
                        reply_ok(cmd.resp_q, False)
                        continue
                    path = cmd.args[0]
                    if path in chunk_map:
                        reply_ok(cmd.resp_q, True)
                        continue
                    try:
                        c = sdlmixer.Mix_LoadWAV(path.encode())
                        if not c:
                            PyUiLogger.get_logger().warning(f"preload_wav: Mix_LoadWAV failed for {path}: {sdlmixer.Mix_GetError().decode()}")
                            reply_ok(cmd.resp_q, False)
                            continue
                        chunk_map[path] = c
                        PyUiLogger.get_logger().info(f"preload_wav: {path} loaded successfully")
                        reply_ok(cmd.resp_q, True)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not preload WAV {path}: {error}")
                        reply_ok(cmd.resp_q, False)
                elif name == "play_wav_once":
                    if not cmd.args or not isinstance(cmd.args[0], str):
                        reply_ok(cmd.resp_q, False)
                        continue
                    path = cmd.args[0]
                    c = chunk_map.get(path)
                    if not c:
                        PyUiLogger.get_logger().warning(f"WAV {path} not preloaded, cannot play safely while MP3 is active")
                        reply_ok(cmd.resp_q, False)
                        continue

                    try:
                        sdlmixer.Mix_VolumeChunk(c, Sdl2AudioPlayer._current_volume)
                        ch = sdlmixer.Mix_PlayChannel(-1, c, 0)
                        if ch == -1:
                            PyUiLogger.get_logger().warning(f"Mix_PlayChannel failed for {path}: {sdlmixer.Mix_GetError().decode()}")
                            reply_ok(cmd.resp_q, False)
                            continue
                        reply_ok(cmd.resp_q, True)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not play WAV {path}: {error}")
                        reply_ok(cmd.resp_q, False)
                elif name == "start_loop_wav":
                    if not cmd.args or not isinstance(cmd.args[0], str):
                        reply_ok(cmd.resp_q, False)
                        continue
                    path = cmd.args[0]
                    # stop any existing loop
                    stop_loop_internal()
                    c = safe_load_chunk(path)
                    if not c:
                        reply_ok(cmd.resp_q, False)
                        continue
                    try:
                        sdlmixer.Mix_VolumeChunk(c, Sdl2AudioPlayer._current_volume)
                        ch = sdlmixer.Mix_PlayChannel(-1, c, -1)
                        if ch == -1:
                            PyUiLogger.get_logger().warning(f"start_loop_wav: Mix_PlayChannel failed for {path}: {sdlmixer.Mix_GetError().decode()}")
                            reply_ok(cmd.resp_q, False)
                            continue
                        loop_channel = ch
                        loop_chunk_path = path
                        reply_ok(cmd.resp_q, True)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not loop WAV {path}: {error}")
                        reply_ok(cmd.resp_q, False)
                elif name == "start_loop_music":
                    if not cmd.args or not isinstance(cmd.args[0], str):
                        reply_ok(cmd.resp_q, False)
                        continue
                    original_path = cmd.args[0]

                    # Stop anything currently playing
                    stop_loop_internal()

                    # Convert MP3 → OGG (or reuse cached)
                    safe_path = Sdl2AudioPlayer.mp3_to_safe_ogg(original_path)
                    if not safe_path:
                        PyUiLogger.get_logger().warning(
                            f"start_loop_music: could not obtain safe audio for {original_path}"
                        )
                        reply_ok(cmd.resp_q, False)
                        continue

                    # Load ONLY the safe format
                    m = safe_load_music(safe_path)
                    if not m:
                        reply_ok(cmd.resp_q, False)
                        continue

                    try:
                        sdlmixer.Mix_VolumeMusic(Sdl2AudioPlayer._current_volume)
                        if sdlmixer.Mix_PlayMusic(m, -1) == -1:
                            PyUiLogger.get_logger().warning(
                                f"Mix_PlayMusic failed for {safe_path}: {sdlmixer.Mix_GetError().decode()}"
                            )
                            reply_ok(cmd.resp_q, False)
                            continue

                        loop_music_path = safe_path
                        reply_ok(cmd.resp_q, True)

                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not loop music {safe_path}: {error}")
                        reply_ok(cmd.resp_q, False)
                elif name == "stop_loop":
                    stop_loop_internal()
                    reply_ok(cmd.resp_q, True)
                elif name == "cleanup":
                    # stop loops
                    stop_loop_internal()
                    # halt everything and wait a bit
                    try:
                        sdlmixer.Mix_HaltChannel(-1)
                        sdlmixer.Mix_HaltMusic()
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not halt audio during cleanup: {error}")
                    sdl2.SDL_Delay(80)
                    # free all chunks and musics safely
                    for p, cptr in list(chunk_map.items()):
                        try:
                            sdlmixer.Mix_FreeChunk(cptr)
                        except (OSError, RuntimeError, TypeError, ValueError) as error:
                            PyUiLogger.get_logger().warning(f"Could not free audio chunk {p}: {error}")
                        finally:
                            chunk_map.pop(p, None)
                    for p, mptr in list(music_map.items()):
                        try:
                            sdlmixer.Mix_FreeMusic(mptr)
                        except (OSError, RuntimeError, TypeError, ValueError) as error:
                            PyUiLogger.get_logger().warning(f"Could not free audio music {p}: {error}")
                        finally:
                            music_map.pop(p, None)
                    # close audio
                    try:
                        sdlmixer.Mix_CloseAudio()
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not close audio during cleanup: {error}")
                    try:
                        sdl2.SDL_QuitSubSystem(sdl2.SDL_INIT_AUDIO)
                    except (OSError, RuntimeError, TypeError, ValueError) as error:
                        PyUiLogger.get_logger().warning(f"Could not quit SDL audio subsystem during cleanup: {error}")
                    # stop worker
                    Sdl2AudioPlayer._running = False
                    reply_ok(cmd.resp_q, True)
                    # break out after replying
                    break
                else:
                    PyUiLogger.get_logger().warning(f"Unknown worker command: {name}")
                    reply_ok(cmd.resp_q, False)
            # The worker command loop is the boundary for arbitrary SDL backend failures.
            except Exception as error:  # noqa: BLE001
                PyUiLogger.get_logger().warning(f"Audio worker command {cmd.name} failed: {error}")
                reply_ok(cmd.resp_q, False)

        # ensure final cleanup (if any left)
        try:
            # best-effort free leftover
            for p, cptr in list(chunk_map.items()):
                try:
                    sdlmixer.Mix_FreeChunk(cptr)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    PyUiLogger.get_logger().warning(f"Could not free audio chunk on worker exit: {error}")
                chunk_map.pop(p, None)
            for p, mptr in list(music_map.items()):
                try:
                    sdlmixer.Mix_FreeMusic(mptr)
                except (OSError, RuntimeError, TypeError, ValueError) as error:
                    PyUiLogger.get_logger().warning(f"Could not free audio music on worker exit: {error}")
                music_map.pop(p, None)
            try:
                sdlmixer.Mix_CloseAudio()
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Could not close audio on worker exit: {error}")
            try:
                sdl2.SDL_QuitSubSystem(sdl2.SDL_INIT_AUDIO)
            except (OSError, RuntimeError, TypeError, ValueError) as error:
                PyUiLogger.get_logger().warning(f"Could not quit SDL audio subsystem on worker exit: {error}")
        # Final worker cleanup must contain arbitrary backend failures during thread teardown.
        except Exception:  # noqa: BLE001
            PyUiLogger.get_logger().warning("Audio worker cleanup failed", exc_info=True)

        PyUiLogger.get_logger().info("Sdl2AudioPlayer worker exiting.")

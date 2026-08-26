# TG4040 PyUI simulator

This runs the real spruce `principal.sh` lifecycle and PyUI against the firmware tree in a native Ubuntu 22.04 Docker container. `principal.sh` starts PyUI, consumes validated app or game requests, waits for them to finish, and returns to the menu. A Simulator platform shim replaces hardware hooks with safe synthetic behavior. The container presents a 1024x768 SDL desktop through noVNC at `127.0.0.1:6080` and stores simulated SD changes in a named Docker volume.

## Start on macOS

```sh
git clone --branch simulator/tg4040 https://github.com/nurikk/spruceOS.git
cd spruceOS
./tools/hydrate-runtime.sh
docker compose -f simulator/compose.yaml up --build
open 'http://localhost:6080/vnc.html?autoconnect=1&resize=scale'
```

The firmware checkout is mounted read-only. The named `simulator-sdcard` volume is writable and is preloaded with the SPRUCE, Avocado, Black, and Grape themes. ROMs are mounted read-only from `../Roms` by default.

To use ROMs in another directory, pass an absolute Mac path:

```sh
ROM_DIR=/Users/me/Retro/Roms docker compose -f simulator/compose.yaml up --build
```

For destructive smoke testing with disposable ROM copies, explicitly make that bind writable:

```sh
ROM_DIR=/Users/me/.cache/spruceOS-simulator-roms ROM_DIR_READ_ONLY=false docker compose -f simulator/compose.yaml up --build
```

The Compose build uses Ubuntu's native architecture packages, so Docker Desktop can build and run it on Apple Silicon or Intel Macs without a hardcoded platform.

## Controls

| Keyboard | PyUI button |
| --- | --- |
| Arrow keys | D-pad |
| `Z` or Enter | A / confirm |
| `X` or Escape | B / back |
| `A` | X |
| `S` | Y |
| `Q` / `W` | L1 / R1 |
| `E` / `R` | L2 / R2 |
| Backspace | START |
| Tab | SELECT |
| Space | MENU |
| H | HOME |

A connected SDL game controller is also supported with the usual SDL button mapping.

## Stop and reset

```sh
docker compose -f simulator/compose.yaml down
# Remove the writable simulated SD volume and start from a clean state:
docker compose -f simulator/compose.yaml down -v
```

## App coverage

The simulator ignores hardware-device filters so all 22 configured app entries can be inspected. It validates and stages only the launcher declared by each app's `config.json`; the same `principal.sh` request loop used on a console executes it and returns to PyUI. Other launch paths are refused.

Application launchers are not replaced with simulator-only screens. They run through the same `principal.sh` request lifecycle and see the same `BrickPro` platform identity as the TG4040 console. `/mnt/SDCARD/App` is a complete writable mirror of the firmware app tree rather than a list of simulator-specific app copies, so app-local behavior matches a writable device SD card. Portable compatibility fixes are shared with device behavior.

Hardware is not emulated. Launchers that require unavailable device binaries, firmware flash, GPIO, USB gadget, block devices, or privileged mounts may report their real errors in the container. The firmware checkout and ROM mount remain read-only by default; reset the persistent simulator SD card with `docker compose -f simulator/compose.yaml down -v`.

## Emulator coverage

PyUI uses the real themes, configuration, ROM menus, and box art from the read-only firmware tree. Game selections are staged for `principal.sh`, which launches desktop RetroArch in the same X display when an installed Ubuntu libretro core exists for GB/GBC, GBA, SFC, MD/MS/GG, PS, PCE/PCE-CD, Virtual Boy, WonderSwan/WonderSwan Color, or NDS. N64 mapping exists, but Ubuntu 22.04 has no Mupen64Plus libretro package. Missing cores open a clear desktop message instead of running device ARM launch scripts. Emulator performance is not claimed.

This is not device emulation. Mali, `/dev/disp`, evdev, suspend/power, stock services, hardware-specific standalone binaries, and the device's hardware performance are not emulated. Wi-Fi is represented as an always-connected synthetic network so network-backed PyUI flows can run through the container's connection; Bluetooth remains disabled. x11vnc has no password because the VNC and noVNC ports are bound only to host loopback by Compose; do not expose this service publicly.

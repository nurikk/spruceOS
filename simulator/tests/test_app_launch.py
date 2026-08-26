import ast
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "App" / "PyUI" / "main-ui"))

Device = importlib.import_module("devices.device").Device
MiyooAppConfig = importlib.import_module("apps.miyoo.miyoo_app_config").MiyooAppConfig
app_launch = importlib.import_module("devices.simulator.app_launch")
AppLaunchError = app_launch.AppLaunchError
resolve_configured_app_launch = app_launch.resolve_configured_app_launch

DEVICE_SOURCE = (
    ROOT / "App" / "PyUI" / "main-ui" / "devices" / "simulator" / "tg4040_simulator.py"
)


class FakeDevice:
    def __init__(self, name: str, aliases: list[str]):
        self.name = name
        self.aliases = aliases

    def get_device_name(self) -> str:
        return self.name

    def get_device_names(self) -> list[str]:
        return self.aliases


class SimulatorAppLaunchTest(unittest.TestCase):
    def test_only_configured_launcher_is_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            apps_root = Path(temporary) / "App"
            app_dir = apps_root / "Example"
            app_dir.mkdir(parents=True)
            launcher = app_dir / "launch.sh"
            launcher.write_text("#!/bin/sh\n")
            (app_dir / "other.sh").write_text("#!/bin/sh\n")
            (app_dir / "config.json").write_text(
                json.dumps({"label": "Example", "launch": "launch.sh"})
            )

            folder, resolved_launcher, config = resolve_configured_app_launch(
                str(app_dir), str(launcher), apps_root
            )

            self.assertEqual(app_dir.resolve(), folder)
            self.assertEqual(launcher.resolve(), resolved_launcher)
            self.assertEqual("Example", config["label"])
            with self.assertRaises(AppLaunchError):
                resolve_configured_app_launch(
                    str(app_dir), str(app_dir / "other.sh"), apps_root
                )
            with self.assertRaises(AppLaunchError):
                resolve_configured_app_launch(
                    str(apps_root / "Forged"), str(launcher), apps_root
                )

    def test_simulator_ignores_hardware_device_filters(self):
        original = Device._impl
        try:
            Device._impl = FakeDevice("BrickPro", ["BrickPro"])  # type: ignore[assignment]
            self.assertFalse(Device.supports_device(["MiyooMini"]))
            Device._impl = FakeDevice(  # type: ignore[assignment]
                "TG4040_SIMULATOR", ["BrickPro"]
            )
            self.assertTrue(Device.supports_device(["MiyooMini"]))
        finally:
            Device._impl = original

    def test_all_configured_apps_have_labels_and_pass_filters_in_simulator(self):
        original_device = Device._impl
        original_simulator = os.environ.get("PYUI_SIMULATOR")
        try:
            Device._impl = FakeDevice(  # type: ignore[assignment]
                "TG4040_SIMULATOR", ["BrickPro"]
            )
            os.environ["PYUI_SIMULATOR"] = "1"
            apps = [
                MiyooAppConfig(str(path))
                for path in sorted((ROOT / "App").glob("*/config.json"))
            ]
            visible = [
                app
                for app in apps
                if app.get_label() is not None
                and Device.supports_device(app.get_devices())
            ]
            self.assertEqual(22, len(visible))
        finally:
            Device._impl = original_device
            if original_simulator is None:
                os.environ.pop("PYUI_SIMULATOR", None)
            else:
                os.environ["PYUI_SIMULATOR"] = original_simulator

    def test_runner_stages_validated_requests_without_app_dispatch(self):
        tree = ast.parse(DEVICE_SOURCE.read_text())
        device_class = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "TG4040Simulator"
        )
        class_names = {
            node.target.id
            for node in device_class.body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        methods = {
            node.name: node
            for node in device_class.body
            if isinstance(node, ast.FunctionDef)
        }
        run_app_calls = {
            node.func.id
            for node in ast.walk(methods["run_app"])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        run_game_calls = {
            node.func.id
            for node in ast.walk(methods["run_game"])
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        source = DEVICE_SOURCE.read_text()

        self.assertNotIn("APP_HANDLERS", class_names)
        self.assertNotIn("APP_MESSAGES", class_names)
        self.assertIn("resolve_configured_app_launch", run_app_calls)
        self.assertIn("stage_app", run_app_calls)
        self.assertIn("stage_game", run_game_calls)
        self.assertIn("launcher_args=", source)
        self.assertNotIn("_consume_staged_game_request", methods)
        self.assertNotIn("subprocess", source)
        self.assertGreaterEqual(source.count("self.exit_pyui()"), 2)

    def test_app_launchers_preserve_device_behavior(self):
        configs = sorted((ROOT / "App").glob("*/config.json"))
        self.assertEqual(22, len(configs))
        for config_path in configs:
            config = json.loads(config_path.read_text())
            launcher = config_path.parent / config["launch"]
            self.assertTrue(launcher.is_file())
            source = launcher.read_text(errors="ignore")
            self.assertNotIn("PYUI_SIMULATOR", source, config_path.parent.name)
            self.assertNotIn("simulator-app.sh", source, config_path.parent.name)

    def test_entrypoint_seeds_one_writable_app_tree(self):
        entrypoint = (ROOT / "simulator" / "entrypoint.sh").read_text()
        self.assertIn('cp -a /firmware/App/. "$apps_dir/"', entrypoint)
        self.assertIn('cp -au /firmware/App/. "$apps_dir/"', entrypoint)
        self.assertNotIn("for app_name in", entrypoint)
        self.assertNotIn("simulator-apps", entrypoint)
        self.assertIn("seed_spruce", entrypoint)
        self.assertIn("seed_roms", entrypoint)
        self.assertNotIn("safe_link /roms /mnt/SDCARD/Roms", entrypoint)

    def test_portmaster_launcher_is_posix_and_respects_platform_override(self):
        launch = (ROOT / "App" / "PortMaster" / "launch.sh").read_text()
        inner = (ROOT / "App" / "PortMaster" / "PortMaster.txt").read_text()
        self.assertNotIn("&>", launch)
        self.assertIn('if [ -z "${PLATFORM:-}" ]; then', launch)
        self.assertIn('if [ -z "${PLATFORM:-}" ]; then', inner)

    def test_supervisor_runs_principal_lifecycle(self):
        startup = (ROOT / "simulator" / "start-principal.sh").read_text()
        supervisor = (ROOT / "simulator" / "supervisord.conf").read_text()
        compose = (ROOT / "simulator" / "compose.yaml").read_text()
        launch = (ROOT / "App" / "PyUI" / "launch.sh").read_text()

        self.assertIn("exec /bin/sh /mnt/SDCARD/spruce/scripts/principal.sh", startup)
        self.assertNotIn("mainui.py", startup)
        self.assertIn("[program:principal]", supervisor)
        self.assertIn('/usr/local/bin/healthcheck.sh', compose)
        healthcheck = (ROOT / "simulator" / "healthcheck.sh").read_text()
        self.assertIn("status principal", healthcheck)
        self.assertIn("mainui.py.*-device TG4040_SIMULATOR", healthcheck)
        self.assertIn("/tmp/spruce-launch/active.json", healthcheck)
        self.assertIn("env PYUI_SIMULATOR=1", healthcheck)
        self.assertIn('if [ "${PYUI_SIMULATOR:-0}" = "1" ]; then', launch)
        self.assertIn("-device TG4040_SIMULATOR", launch)

    def test_simulator_game_launcher_reports_missing_core(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = Path(temporary)
            fake_xmessage = temporary_path / "xmessage"
            fake_xmessage.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\"\n")
            fake_xmessage.chmod(0o755)
            rom = temporary_path / "Roms" / "UNKNOWN" / "test.rom"
            rom.parent.mkdir(parents=True)
            rom.touch()
            environment = os.environ.copy()
            environment["PATH"] = temporary
            result = subprocess.run(
                [
                    "/bin/sh",
                    str(ROOT / "App" / "PyUI" / "simulator-game-launch.sh"),
                    str(rom),
                ],
                env=environment,
                check=True,
                text=True,
                capture_output=True,
            )
            self.assertIn("No installed simulator core for UNKNOWN", result.stdout)

    def test_simulator_approves_canonical_rom_mount(self):
        environment = os.environ.copy()
        environment["PYUI_SIMULATOR"] = "1"
        environment["PYTHONPATH"] = str(ROOT / "App" / "PyUI" / "main-ui")
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "from utils.launch_request import ROM_ROOTS; print(*ROM_ROOTS)",
            ],
            env=environment,
            check=True,
            text=True,
            capture_output=True,
        )
        self.assertIn("/roms", result.stdout.split())


    def test_simulator_game_launcher_accepts_canonical_rom_mount(self):
        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = Path(temporary)
            core_dir = temporary_path / "cores"
            core_dir.mkdir()
            core = core_dir / "mgba_libretro.so"
            core.touch()
            fake_retroarch = temporary_path / "retroarch"
            fake_retroarch.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\"\n")
            fake_retroarch.chmod(0o755)
            environment = os.environ.copy()
            environment["LIBRETRO_DIRS"] = str(core_dir)
            environment["RETROARCH_BIN"] = str(fake_retroarch)
            result = subprocess.run(
                [
                    "/bin/sh",
                    str(ROOT / "App" / "PyUI" / "simulator-game-launch.sh"),
                    "/roms/GAMEBOYADVANCE/test.gba",
                    "GBA",
                ],
                env=environment,
                check=True,
                text=True,
                capture_output=True,
            )
            self.assertIn(
                f"--fullscreen -L {core} /roms/GAMEBOYADVANCE/test.gba",
                result.stdout,
            )



if __name__ == "__main__":
    unittest.main()

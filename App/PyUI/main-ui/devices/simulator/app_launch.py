import json
import os
from pathlib import Path


class AppLaunchError(ValueError):
    pass


def resolve_configured_app_launch(
    folder: str,
    launch: str,
    apps_root: Path = Path("/mnt/SDCARD/App"),
) -> tuple[Path, Path, dict]:
    app_name = Path(folder).name
    expected_folder = apps_root / app_name
    if Path(folder) != expected_folder:
        raise AppLaunchError(f"unexpected app folder: {folder}")

    config_path = expected_folder / "config.json"
    try:
        resolved_folder = expected_folder.resolve(strict=True)
        resolved_config = config_path.resolve(strict=True)
        resolved_config.relative_to(resolved_folder)
        with resolved_config.open(encoding="utf-8") as config_file:
            config = json.load(config_file)
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        raise AppLaunchError(f"invalid app config: {config_path}") from error

    declared_launch = config.get("launch")
    if not isinstance(declared_launch, str) or not declared_launch:
        raise AppLaunchError("app config has no launcher")
    declared_path = Path(declared_launch)
    if declared_path.is_absolute() or ".." in declared_path.parts:
        raise AppLaunchError("app config has an unsafe launcher")

    expected_launch = expected_folder / declared_path
    requested_launch = Path(launch)
    if not requested_launch.is_absolute():
        requested_launch = expected_folder / requested_launch
    if os.path.normpath(requested_launch) != os.path.normpath(expected_launch):
        raise AppLaunchError(f"launch does not match app config: {launch}")

    try:
        resolved_launch = expected_launch.resolve(strict=True)
        resolved_launch.relative_to(resolved_folder)
    except (OSError, RuntimeError, ValueError) as error:
        raise AppLaunchError(f"invalid app launcher: {expected_launch}") from error

    return resolved_folder, resolved_launch, config

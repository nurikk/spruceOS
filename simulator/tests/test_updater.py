import importlib.util
import logging
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
UPDATER_PATH = ROOT / "App" / "-Updater" / "updater.py"


def load_updater_module():
    spec = importlib.util.spec_from_file_location("spruce_updater_test", UPDATER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load updater module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    with mock.patch.object(logging, "FileHandler", return_value=logging.NullHandler()):
        spec.loader.exec_module(module)
    return module


UPDATER = load_updater_module()


class UpdaterArchiveTest(unittest.TestCase):
    def test_parse_archive_versions_without_consuming_extension(self):
        cases = {
            "spruceV4.3.6.7z": ("4.3.6", (4, 3, 6, 2, 0)),
            "spruceV4.3.6-nurikk.9.7z": ("4.3.6-nurikk.9", (4, 3, 6, 3, 9)),
            "spruceV4.3.6.9.7z": ("4.3.6-nurikk.9", (4, 3, 6, 3, 9)),
            "spruceV4.3.6-Beta.20260826153045.7z": (
                "4.3.6-Beta.20260826153045",
                (4, 3, 6, 1, 20260826153045),
            ),
            "spruceV4.3.6-Nightly.20260826153045.7z": (
                "4.3.6-Nightly.20260826153045",
                (4, 3, 6, 0, 20260826153045),
            ),
            "spruceV4.3.6-Beta.7z": ("4.3.6-Beta", (4, 3, 6, 1, 0)),
            "spruceV4.3.6-20260826.7z": ("4.3.6-20260826", (4, 3, 6, 0, 20260826)),
        }
        for filename, expected in cases.items():
            self.assertEqual(UPDATER.parse_archive_version(filename), expected)
        self.assertIsNone(
            UPDATER.parse_archive_version("spruceV4.3.6-nurikk.9.7z.extra")
        )
        self.assertIsNone(UPDATER.parse_archive_version("spruceV4.3.6.10.7z"))
        self.assertIsNone(UPDATER.parse_archive_version("spruceV4.3.6-Beta.123.7z"))

    def test_bootstrap_filename_is_newer_for_old_updater(self):
        match = re.search(r"spruceV([\d.]+)", "spruceV4.3.6.9.7z")
        self.assertIsNotNone(match)
        assert match is not None
        old_updater_key = tuple(int(part) for part in match.group(1).split("."))
        self.assertGreater(old_updater_key, (4, 3, 6))
        self.assertEqual(
            UPDATER.parse_archive_version("spruceV4.3.6.9.7z"),
            ("4.3.6-nurikk.9", (4, 3, 6, 3, 9)),
        )

    def test_version_ordering(self):
        parse = UPDATER.parse_version
        self.assertGreater(parse("4.3.6-nurikk.9"), parse("4.3.6-nurikk.8"))
        self.assertGreater(parse("4.3.6-nurikk.8"), parse("4.3.6"))
        self.assertGreater(parse("4.4.0"), parse("4.3.99-nurikk.999"))
        self.assertGreater(
            parse("4.3.6-Nightly.20260826153046"),
            parse("4.3.6-Nightly.20260826153045"),
        )

    def test_exact_update_file_selection_and_safe_fallback_sort(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with mock.patch.object(UPDATER, "SD_ROOT", str(root)):
                base = root / "spruceV4.3.6.7z"
                revision_8 = root / "spruceV4.3.6-nurikk.8.7z"
                revision_9 = root / "spruceV4.3.6-nurikk.9.7z"
                bootstrap = root / "spruceV4.3.6.9.7z"
                invalid = root / "spruceV4.3.6-nurikk.10.7z.extra"
                for path in (base, revision_8, revision_9, bootstrap, invalid):
                    path.touch()

                self.assertEqual(
                    UPDATER.find_update_file(str(revision_8)), str(revision_8)
                )
                self.assertEqual(
                    UPDATER.find_update_file(str(bootstrap)), str(bootstrap)
                )
                self.assertIn(
                    UPDATER.find_update_file(), {str(revision_9), str(bootstrap)}
                )
                self.assertIsNone(UPDATER.find_update_file(str(invalid)))

                outside = root.parent / f"{root.name}-spruceV9.9.9.7z"
                outside.touch()
                self.addCleanup(outside.unlink)
                self.assertIsNone(UPDATER.find_update_file(str(outside)))

                link = root / "spruceV9.9.9.7z"
                link.symlink_to(outside)
                self.assertIsNone(UPDATER.find_update_file(str(link)))

    def test_verify_representative_archive_with_licenses_archive(self):
        self.assertIsNotNone(shutil.which("7z"))
        self.assertIsNotNone(shutil.which("7zr"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for directory in (
                ".system",
                ".tmp_update",
                "App",
                "Emu",
                "RetroArch",
                "spruce",
                "trimui",
            ):
                path = root / directory
                path.mkdir()
                (path / "fixture").write_text(directory)
            license_source = root / "license.txt"
            license_source.write_text("license")
            subprocess.run(
                ["7z", "a", "Licenses.7z", "license.txt"],
                cwd=root,
                check=True,
                capture_output=True,
            )
            license_source.unlink()
            (root / "spruce" / "spruce").write_text("4.3.6-nurikk.9\n")
            archive = root / "spruceV4.3.6.9.7z"
            subprocess.run(
                [
                    "7z",
                    "a",
                    archive.name,
                    ".system",
                    ".tmp_update",
                    "App",
                    "Emu",
                    "RetroArch",
                    "spruce",
                    "trimui",
                    "Licenses.7z",
                ],
                cwd=root,
                check=True,
                capture_output=True,
            )
            self.assertTrue(UPDATER.verify_7z_content(str(archive)))
            installed_version = subprocess.run(
                ["7z", "x", "-so", archive.name, "spruce/spruce"],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(installed_version.stdout.strip(), "4.3.6-nurikk.9")
            contents = subprocess.run(
                ["7z", "l", "-ba", archive.name],
                cwd=root,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("Licenses.7z", contents.stdout)


if __name__ == "__main__":
    unittest.main()

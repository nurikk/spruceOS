import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"


class ForkAutomationTest(unittest.TestCase):
    def test_initial_ota_metadata_is_consistent_fork_release_schema(self):
        metadata = dict(
            line.split("=", 1)
            for line in (ROOT / "OTA" / "spruce").read_text().splitlines()
            if line
        )
        required = {
            "RELEASE_VERSION",
            "RELEASE_CHECKSUM",
            "RELEASE_SIZE_IN_MB",
            "RELEASE_LINK",
            "RELEASE_INFO",
        }
        self.assertTrue(required <= metadata.keys())
        self.assertRegex(metadata["RELEASE_CHECKSUM"], r"^[0-9a-f]{32}$")
        self.assertRegex(metadata["RELEASE_SIZE_IN_MB"], r"^[1-9][0-9]*$")
        version_match = re.fullmatch(
            r"(?P<base>[0-9]+\.[0-9]+\.[0-9]+)-nurikk\.(?P<revision>[0-9]+)",
            metadata["RELEASE_VERSION"],
        )
        self.assertIsNotNone(version_match)
        assert version_match is not None
        self.assertGreaterEqual(int(version_match.group("revision")), 8)
        tag = f"v{metadata['RELEASE_VERSION']}"
        release_root = "https://github.com/nurikk/spruceOS/releases"
        self.assertEqual(metadata["RELEASE_INFO"], f"{release_root}/tag/{tag}")
        expected_native = f"spruceV{metadata['RELEASE_VERSION']}.7z"
        compatibility_assets = {
            "4.3.6-nurikk.8": "spruceV4.3.6.7z",
            "4.3.6-nurikk.9": "spruceV4.3.6.9.7z",
        }
        allowed_links = {f"{release_root}/download/{tag}/{expected_native}"}
        compatibility_asset = compatibility_assets.get(metadata["RELEASE_VERSION"])
        if compatibility_asset is not None:
            allowed_links.add(f"{release_root}/download/{tag}/{compatibility_asset}")
        self.assertIn(metadata["RELEASE_LINK"], allowed_links)

    def test_ota_clients_use_only_fork_metadata(self):
        downloader = (ROOT / "App" / "-OTA" / "downloader.sh").read_text()
        runtime = (ROOT / "spruce" / "scripts" / "runtimeHelper.sh").read_text()
        self.assertNotIn("OTA is disabled in this fork", downloader)
        self.assertNotIn("spruceui.github.io/OTA/spruce", downloader + runtime)
        self.assertNotIn("spruceUI/spruceSource", downloader + runtime)
        self.assertIn("raw.githubusercontent.com/nurikk/spruceOS", downloader)
        self.assertIn("raw.githubusercontent.com/nurikk/spruceOS", runtime)
        self.assertIn("github.com/nurikk/spruceOS/releases/latest", downloader)
        self.assertIn(
            'version_is_newer "$TARGET_VERSION" "$CURRENT_VERSION"', downloader
        )
        self.assertIn('version_is_newer "$TARGET_VERSION" "$CURRENT_VERSION"', runtime)
        self.assertIn('updater.py "/mnt/SDCARD/$FILENAME"', downloader)
        self.assertIn("Nightly\\.", runtime)

    def test_workflows_have_no_cross_repository_credentials_or_writes(self):
        workflows = "\n".join(path.read_text() for path in WORKFLOWS.glob("*.yml"))
        self.assertNotIn("PAT_TOKEN", workflows)
        self.assertNotRegex(workflows, r"repository:\s*spruceUI/")
        self.assertNotRegex(workflows, r"git push[^\n]*spruceUI/")
        self.assertIn("GITHUB_REPOSITORY", workflows)

    def test_external_actions_are_sha_pinned(self):
        for path in WORKFLOWS.glob("*.yml"):
            for reference in re.findall(r"uses:\s*[^\s@]+@([^\s#]+)", path.read_text()):
                self.assertRegex(reference, r"^[0-9a-f]{40}$", f"{path}: {reference}")

    def test_ota_workflow_strictly_validates_channels_and_assets(self):
        workflow = (WORKFLOWS / "update-ota-on-publish.yml").read_text()
        for channel in ("release", "beta", "nightly"):
            self.assertIn(f"- {channel}", workflow)
        self.assertIn("-nurikk\\.[0-9]+$", workflow)
        self.assertIn("-Beta(\\.[0-9]{14})?$", workflow)
        self.assertIn("Nightly\\.[0-9]{14}", workflow)
        self.assertIn('expected="spruceV${TAG#v}.7z"', workflow)
        self.assertIn("v4.3.6-nurikk.8", workflow)
        self.assertIn("expected=spruceV4.3.6.7z", workflow)
        self.assertIn("v4.3.6-nurikk.9", workflow)
        self.assertIn("expected=spruceV4.3.6.9.7z", workflow)
        self.assertIn(
            "${GITHUB_REPOSITORY}/releases/download/${TAG}/${ASSET}", workflow
        )
        self.assertIn("Stable release metadata cannot be cleared", workflow)
        self.assertIn("Refusing stable OTA downgrade", workflow)
        self.assertIn("sort -V", workflow)
        self.assertIn("for attempt in 1 2 3", workflow)
        self.assertIn("Prune superseded channel releases", workflow)
        self.assertLess(
            workflow.index("Commit and push metadata"),
            workflow.index("Prune superseded channel releases"),
        )
        self.assertIn("remaining=0", workflow)
        self.assertIn("remaining=$((keep - 1))", workflow)
        self.assertIn("cancel-in-progress: false", workflow)

    def test_stable_metadata_version_order_is_monotonic(self):
        def allows(current, requested):
            result = subprocess.run(
                ["sort", "-V"],
                input=f"{current}\n{requested}\n",
                check=True,
                capture_output=True,
                text=True,
            )
            return result.stdout.splitlines()[0] == current

        self.assertTrue(allows("4.3.6-nurikk.8", "4.3.6-nurikk.8"))
        self.assertTrue(allows("4.3.6-nurikk.8", "4.3.6-nurikk.9"))
        self.assertTrue(allows("4.3.6-nurikk.9", "4.4.0-nurikk.9"))
        self.assertFalse(allows("4.3.6-nurikk.9", "4.3.6-nurikk.8"))

    def test_release_builder_persists_emitted_version(self):
        builder = (
            ROOT / ".github" / "scripts" / "build-firmware-archive.sh"
        ).read_text()
        stable = (WORKFLOWS / "create-latest-release-2026.yml").read_text()
        self.assertRegex(builder, r"printf '%s\\n' \"\$version\"\s*>\s*spruce/spruce")
        for exclusion in (
            "-x!.python-version",
            "-x!pyproject.toml",
            "-x!uv.lock",
            "-x!OTA/*",
            "-x!simulator/*",
            "-xr!__pycache__",
            "-xr!*.pyc",
        ):
            self.assertIn(exclusion, builder)
        self.assertNotIn("-xr!simulator", builder)
        self.assertNotIn('7z u "$archive" "$notes_file"', builder)
        self.assertNotIn("Licenses.7z", builder)
        self.assertIn("-nurikk\\.([0-9]+)", stable)
        self.assertIn("expected_revision=$((latest_revision + 1))", stable)
        self.assertIn('[ "$expected_revision" -ge 9 ] || expected_revision=9', stable)
        self.assertIn("Refusing to replace an asset on published release", stable)
        self.assertIn("spruceV4.3.6.9.7z", stable)
        self.assertIn('mv "$ARCHIVE" "$output"', stable)
        self.assertIn("SOURCE_SHA: ${{ steps.source.outputs.sha }}", stable)
        self.assertIn('--target "$SOURCE_SHA"', stable)
        self.assertIn('tag_sha" = "$SOURCE_SHA', stable)
        self.assertNotIn("inputs.ref", stable)
        self.assertIn("persist-credentials: false", stable)
        self.assertNotIn("token: ${{ github.token }}", stable)

    def test_channel_builders_are_unique_immutable_and_serialized(self):
        beta = (WORKFLOWS / "create-beta.yml").read_text()
        nightly = (WORKFLOWS / "create-nightly.yml").read_text()
        self.assertIn("-Beta.$(date -u +%Y%m%d%H%M%S)", beta)
        self.assertIn("-Nightly.$(date -u +%Y%m%d%H%M%S)", nightly)
        for workflow in (beta, nightly):
            self.assertIn("cancel-in-progress: false", workflow)
            self.assertIn("Refuse an existing tag", workflow)
            self.assertNotIn("--clobber", workflow)
            self.assertNotIn("gh release delete", workflow)
            self.assertIn("gh workflow run update-ota-on-publish.yml", workflow)
            self.assertIn("source_sha=$(git rev-parse HEAD)", workflow)
            self.assertIn('--target "$SOURCE_SHA"', workflow)
            self.assertIn("persist-credentials: false", workflow)
            self.assertNotIn("inputs.ref", workflow)
            self.assertNotIn("token: ${{ github.token }}", workflow)


if __name__ == "__main__":
    unittest.main()

@echo off
setlocal

echo Source-only release builds require Linux filesystem semantics.
echo Run create_spruce_release.sh from a Linux or WSL Linux-filesystem checkout,
echo or use the GitHub Actions release workflow.
exit /b 1

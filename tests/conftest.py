"""Isolate application startup as well as per-test dependency overrides."""
import os
import tempfile
from pathlib import Path

_workspace = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_workspace.name) / "startup.sqlite").as_posix()
os.environ["COOKIE_SECURE"] = "false"
os.environ["DEMO_MODE"] = "true"
# Offline tests mock extraction. Preserve the explicitly selected live-test workflow.
def pytest_configure(config):
    if config.option.markexpr != "live":
        os.environ["GEMINI_API_KEY"] = ""
        os.environ["WISPR_MCP_OAUTH_TOKEN"] = ""

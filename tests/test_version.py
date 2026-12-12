from importlib.metadata import version
from pathlib import Path
import tomllib

import session_manager


def test_version_matches_metadata() -> None:
    """Ensure package __version__ matches installed distribution metadata."""
    assert session_manager.__version__ != "unknown"
    assert session_manager.__version__ == version("omero-session-manager")


def test_version_matches_pyproject() -> None:
    """Ensure package __version__ matches pyproject.toml (catches stale editable installs)."""
    pyproject_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
    with pyproject_path.open("rb") as f:
        pyproject_data = tomllib.load(f)

    expected_version = pyproject_data["project"]["version"]
    assert session_manager.__version__ == expected_version

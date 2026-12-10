from pathlib import Path
import re

from setuptools import find_packages, setup

init_text = (Path(__file__).parent / "session_manager" / "__init__.py").read_text(
    encoding="utf-8"
)
version_match = re.search(
    r'^__version__\s*=\s*["\']([^"\']+)["\']', init_text, re.MULTILINE
)
if not version_match:
    raise RuntimeError("Unable to find __version__ in session_manager/__init__.py")

setup(
    name="omero-session-manager",
    version=version_match.group(1),
    description="OMERO web app to manage user sessions",
    packages=find_packages(),
    keywords=["omero", "session", "webapp"],
)


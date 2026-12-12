import re
from pathlib import Path

from setuptools import find_packages, setup

init_text = (Path(__file__).parent / "session_manager" / "__init__.py").read_text(
    encoding="utf-8"
)
version_match = re.search(
    r'^__version__\s*=\s*["\']([^"\']+)["\']',
    init_text,
    re.MULTILINE
)
if not version_match:
    raise RuntimeError("Unable to find __version__ in session_manager/__init__.py")

setup(
    name="omero-session-manager",
    version=version_match.group(1),
    python_requires=">=3.10",
    install_requires=["omero-web>=5.28"],
    description="OMERO web app to manage user sessions",
    long_description=(Path(__file__).parent / "README.rst").read_text(encoding="utf-8"),
    long_description_content_type="text/x-rst",
    license="GPLv2+",
    license_files=["LICENSE"],
    author="Pierre Pouchin",
    author_email="pierre.pouchin@uca.fr",
    keywords=["omero", "session", "webapp"],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Framework :: Django",
        "Intended Audience :: Developers",
        "Intended Audience :: Science/Research",
        "Intended Audience :: System Administrators",
        "License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)",
        "Programming Language :: Python :: 3",
        "Programming Language :: JavaScript",
        "Topic :: Scientific/Engineering :: Bio-Informatics",
    ],
    include_package_data=True,
    packages=find_packages(exclude=["tests", "tests.*"]),
    package_data={
        "session_manager": [
            "static/session_manager/*",
            "templates/session_manager/*",
        ],
    },
)

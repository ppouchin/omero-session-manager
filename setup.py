'''
[build-system]
requires = ["setuptools>=77.0.0"]
build-backend = "setuptools.build_meta"

[project]
name = "omero-session-manager"
dynamic = ["version"]
requires-python = ">=3.10"
dependencies = ["omero-web>=5.28"]
description = "OMERO web app to manage user sessions"
readme = "README.rst"
license = {text = "GPLv2+"}
license-files = ["LICENSE"]
authors = [{name = "Pierre Pouchin", email = "pierre.pouchin@uca.fr"}]
keywords = ["omero", "session", "webapp"]
classifiers = [
    "Development Status :: 4 - Beta",
    "Framework :: Django",
    "Intended Audience :: Developers",
    "Intended Audience :: Science/Research",
    "Intended Audience :: System Administrators",
    "License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)",
    "Programming Language :: Python :: 3",
    "Programming Language :: JavaScript",
    "Topic :: Scientific/Engineering :: Bio-Informatics",
]

[tool.setuptools.dynamic]
version = {attr = "session_manager.__version__"}

[tool.setuptools]
include-package-data = true

[tool.setuptools.packages.find]
exclude = ["tests", "tests.*"]
namespaces = false

[tool.setuptools.package-data]
session_manager = [
    "static/session_manager/*",
    "templates/session_manager/*",
]
'''

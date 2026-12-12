# !/bin/bash

Usage() {
    echo "Usage: $0 <OMEROHOST>"
    exit 1
}

if [ $# -ne 1 ]; then
    Usage
fi

host=$1
appdir=$(pwd)/src/session_manager
docker_appdir=/opt/omero/web/venv3/lib/python3.12/site-packages/session_manager
config=$(pwd)/config.omero
docker_config=/opt/omero/web/config/config.omero
docker run -it --rm -e OMEROHOST=$host -p 4080:4080 -v $appdir:$docker_appdir -v $config:$docker_config openmicroscopy/omero-web-standalone:latest
#!/usr/bin/env bash
# Compila l4t-display-monitor en la carpeta que le digas.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
SALIDA=${1:?Uso: compilar.sh CARPETA}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
wayland-scanner client-header zkde-screencast-unstable-v1.xml "$TMP/screencast.h"
wayland-scanner private-code zkde-screencast-unstable-v1.xml "$TMP/screencast.c"
mkdir -p "$SALIDA"
gcc -O2 -I"$TMP" monitor.c "$TMP/screencast.c" -o "$TMP/salida" $(pkg-config --cflags --libs wayland-client)
install -m755 "$TMP/salida" "$SALIDA/l4t-display-monitor"

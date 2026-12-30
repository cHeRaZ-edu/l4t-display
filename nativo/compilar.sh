#!/usr/bin/env bash
# Compila l4t-display-monitor en la carpeta que le digas.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
SALIDA=${1:?Uso: compilar.sh CARPETA}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
for p in zkde-screencast-unstable-v1:screencast fake-input:fake-input xdg-output-unstable-v1:xdg-output; do
    wayland-scanner client-header "${p%:*}.xml" "$TMP/${p#*:}.h"
    wayland-scanner private-code "${p%:*}.xml" "$TMP/${p#*:}.c"
done
mkdir -p "$SALIDA"
gcc -O2 ${CFLAGS_EXTRA:-} -I"$TMP" monitor.c "$TMP"/*.c -o "$TMP/salida" $(pkg-config --cflags --libs wayland-client)
install -m755 "$TMP/salida" "$SALIDA/l4t-display-monitor"

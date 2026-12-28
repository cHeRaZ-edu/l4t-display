#!/usr/bin/env bash
# Instala dependencias (CachyOS/Arch) y deja la app en el menú. Córrelo en tu PC.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
AQUI=$PWD

sudo pacman -S --needed krfb python-pyqt6 openssh

mkdir -p ~/.local/bin ~/.local/share/applications
cat > ~/.local/bin/l4t-display <<FIN
#!/usr/bin/env bash
export PYTHONPATH="$AQUI"
exec /usr/bin/python3 -m l4t_display "\$@"
FIN
chmod +x ~/.local/bin/l4t-display

cat > ~/.local/share/applications/l4t-display.desktop <<FIN
[Desktop Entry]
Type=Application
Name=L4T Display
Comment=Usa tu Switch con Linux como segundo monitor
Exec="$HOME/.local/bin/l4t-display"
Icon=video-display
Categories=Utility;
FIN

echo "Listo. Búscala en el menú como L4T Display, o corre ~/.local/bin/l4t-display"

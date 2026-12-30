#!/usr/bin/env bash
# Instala dependencias (CachyOS/Arch) y deja la app en el menú. Córrelo en tu PC.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
AQUI=$PWD

sudo pacman -S --needed krfb python-pyqt6 openssh \
    gstreamer gst-plugin-pipewire gst-plugins-base gst-plugins-good gst-plugins-bad gst-plugins-ugly gst-plugin-va \
    gcc pkgconf wayland kservice libpulse pipewire pipewire-pulse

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

# El monitor virtual del modo fluido. KWin solo le da permiso al ejecutable que diga este .desktop.
./nativo/compilar.sh ~/.local/bin
cat > ~/.local/share/applications/l4t-display-monitor.desktop <<FIN
[Desktop Entry]
Type=Application
Name=L4T Display (monitor virtual)
Exec=$(readlink -f ~/.local/bin/l4t-display-monitor)
NoDisplay=true
X-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1,org_kde_kwin_fake_input
FIN
kbuildsycoca6 >/dev/null 2>&1 || true

echo "Listo. Búscala en el menú como L4T Display, o corre ~/.local/bin/l4t-display"

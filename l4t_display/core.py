"""Configuración, comandos y mensajes de error. Aquí no hay nada de interfaz."""
import json
import os
import re
import secrets
import shlex
import socket
import string
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "l4t-display"
ARCHIVO = CONFIG / "dispositivos.json"
LLAVE = CONFIG / "llave_ssh"

RESOLUCIONES = ["1280x720", "1600x900", "1920x1080"]


@dataclass
class Dispositivo:
    nombre: str
    host: str
    usuario: str
    resolucion: str = "1280x720"

    def error(self):
        """Regresa qué dato está mal, o None si todo está bien."""
        if not self.nombre.strip():
            return "Ponle un nombre al dispositivo."
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.:_-]*", self.host):
            return "Revisa la IP. Ejemplo: 192.168.1.50"
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]*", self.usuario):
            return "Revisa el usuario. Es el que sale con whoami en la Switch."
        if not re.fullmatch(r"\d{3,4}x\d{3,4}", self.resolucion):
            return "La resolución va así: 1280x720"
        return None

    @property
    def monitor(self):
        # KWin recuerda la posición por nombre, por eso no cambia entre conexiones.
        return re.sub(r"[^A-Za-z0-9_-]+", "-", self.nombre).strip("-") or "switch"


def cargar():
    try:
        return [Dispositivo(**d) for d in json.loads(ARCHIVO.read_text())]
    except FileNotFoundError:
        return []


def guardar(dispositivos):
    CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporal = ARCHIVO.with_suffix(".tmp")
    temporal.write_text(json.dumps([asdict(d) for d in dispositivos], indent=2, ensure_ascii=False))
    temporal.replace(ARCHIVO)


def asegurar_llave():
    """Crea una llave SSH solo para esta app; no toca las de ~/.ssh."""
    if not LLAVE.exists():
        CONFIG.mkdir(parents=True, exist_ok=True, mode=0o700)
        subprocess.run(
            ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "l4t-display", "-f", str(LLAVE)],
            check=True, capture_output=True, text=True,
        )
    return LLAVE.with_name(LLAVE.name + ".pub").read_text().strip()


def clave_temporal():
    # VNC solo usa los primeros 8 caracteres.
    letras = string.ascii_letters + string.digits
    return "".join(secrets.choice(letras) for _ in range(8))


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def escuchando(puerto):
    """Ve si alguien ya abrió el puerto, sin conectarse a él."""
    for tabla in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lineas = Path(tabla).read_text().splitlines()[1:]
        except OSError:
            continue
        for linea in lineas:
            campos = linea.split()
            if campos[3] == "0A" and int(campos[1].rsplit(":", 1)[1], 16) == puerto:
                return True
    return False


SSH_COMUN = [
    "-T",
    "-o", "ConnectTimeout=8",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ServerAliveInterval=5",
    "-o", "ServerAliveCountMax=3",
]


def ssh_vincular(d):
    """SSH con contraseña, solo para dejar la llave en la Switch."""
    return [
        *SSH_COMUN,
        "-o", "PubkeyAuthentication=no",
        "-o", "PreferredAuthentications=password,keyboard-interactive",
        "-o", "NumberOfPasswordPrompts=1",
        "-l", d.usuario, "--", d.host, "bash -s",
    ]


def ssh_conectar(d, puerto_pc, puerto_switch):
    """SSH con llave y un túnel: el VNC viaja cifrado y no hay que abrir el firewall."""
    return [
        *SSH_COMUN,
        "-o", "BatchMode=yes",
        "-o", "IdentitiesOnly=yes",
        "-o", "ExitOnForwardFailure=yes",
        "-i", str(LLAVE),
        "-R", f"127.0.0.1:{puerto_switch}:127.0.0.1:{puerto_pc}",
        "-l", d.usuario, "--", d.host, "bash -s",
    ]


def script_vincular(publica):
    return f"""LLAVE={shlex.quote(publica)}
umask 077
mkdir -p ~/.ssh && touch ~/.ssh/authorized_keys || exit 1
if ! grep -qxF "$LLAVE" ~/.ssh/authorized_keys; then
  [ -s ~/.ssh/authorized_keys ] && [ -n "$(tail -c1 ~/.ssh/authorized_keys)" ] && echo >> ~/.ssh/authorized_keys
  echo "$LLAVE" >> ~/.ssh/authorized_keys || exit 1
fi
command -v xtigervncviewer >/dev/null || command -v vncviewer >/dev/null || echo FALTA_VISOR
echo VINCULADO
"""


def script_conectar(clave, puerto_switch):
    return f"""export VNC_PASSWORD={shlex.quote(clave)}
PUERTO={int(puerto_switch)}
""" + r"""VISOR=$(command -v xtigervncviewer || command -v vncviewer) || { echo FALTA_VISOR; exit 3; }
for p in plasmashell kwin_x11 gnome-shell xfce4-session cinnamon mate-session; do
  PID=$(pgrep -u "$(id -u)" -x "$p" | head -n1)
  [ -n "$PID" ] && break
done
[ -n "$PID" ] || { echo SIN_ESCRITORIO; exit 3; }
while IFS= read -r -d '' v; do
  case "$v" in
    DISPLAY=*|XAUTHORITY=*|DBUS_SESSION_BUS_ADDRESS=*|XDG_RUNTIME_DIR=*) export "$v" ;;
  esac
done < "/proc/$PID/environ"
[ -n "${DISPLAY:-}" ] || { echo SIN_ESCRITORIO; exit 3; }
# Evita que la pantalla se apague mientras se usa como monitor.
INHIBIR=
command -v kde-inhibit >/dev/null && INHIBIR="kde-inhibit --power --screenSaver"
echo VISOR
$INHIBIR "$VISOR" -FullScreen -ReconnectOnError=0 -AlertOnFatalError=0 "127.0.0.1::$PUERTO" </dev/null
"""


def explicar(texto):
    """Convierte la salida de ssh y compañía en algo que diga qué hacer."""
    casos = [
        ("FALTA_VISOR", "Falta el visor en la Switch. Ahí corre: sudo apt install tigervnc-viewer"),
        ("SIN_ESCRITORIO", "La Switch no tiene el escritorio abierto. Inicia sesión en ella y vuelve a intentar."),
        ("IDENTIFICATION HAS CHANGED", "Ese equipo ya no es el mismo de antes. Si reinstalaste la Switch, "
                                       "corre en tu PC: ssh-keygen -R LA_IP"),
        ("Permission denied", "La Switch no aceptó el acceso. Edita el dispositivo y pon otra vez la contraseña."),
        ("Connection refused", "La Switch está en la red, pero SSH está apagado. Ahí corre: "
                               "sudo systemctl enable --now ssh"),
        ("No route to host", "No encuentro la Switch. Revisa que esté despierta y que la IP sea la correcta."),
        ("timed out", "La Switch no contesta. Revisa que esté despierta y que la IP sea la correcta."),
        ("Could not resolve", "No encuentro ese nombre en la red. Prueba con la IP."),
        ("remote port forwarding failed", "La Switch no dejó abrir el túnel. Intenta conectar otra vez."),
    ]
    for pista, mensaje in casos:
        if pista in texto:
            return mensaje
    lineas = [l for l in texto.strip().splitlines() if l.strip()]
    return lineas[-1] if lineas else "Se cerró sin decir por qué."

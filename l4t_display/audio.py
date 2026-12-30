"""Manda el audio de la PC a la Switch y lo regresa al terminar.

La salida virtual la mantiene un pw-cli que muere junto con la app: si truena,
la salida desaparece y PipeWire vuelve solo a las bocinas.
"""
import subprocess


def _pactl(*args):
    try:
        r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


class Salida:
    def __init__(self, nombre):
        self.nombre = nombre
        self.anterior = None
        self.activa = False

    def crear(self, descripcion):
        """Lo que hay que escribirle a pw-cli para que cree la salida."""
        return (f'create-node adapter {{ factory.name=support.null-audio-sink media.class=Audio/Sink '
                f'node.name={self.nombre} node.description="{descripcion}" audio.position=[FL FR] '
                f'monitor.channel-volumes=true object.linger=false }}\n').encode()

    def existe(self):
        salidas = _pactl("list", "short", "sinks") or ""
        return self.nombre in [l.split("\t")[1] for l in salidas.splitlines() if "\t" in l]

    def activar(self):
        """La vuelve la salida principal: lo que ya suena se pasa solo."""
        actual = _pactl("get-default-sink")
        if actual != self.nombre:
            self.anterior = actual
        self.activa = _pactl("set-default-sink", self.nombre) is not None

    def regresar(self):
        # Si el usuario ya eligió otra salida a mano, se respeta.
        if self.activa and self.anterior and _pactl("get-default-sink") == self.nombre:
            _pactl("set-default-sink", self.anterior)
        self.activa = False

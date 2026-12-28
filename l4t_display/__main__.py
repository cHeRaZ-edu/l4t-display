import argparse
import signal
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

from . import core
from .gui import Ventana


def main():
    ap = argparse.ArgumentParser(prog="l4t-display", description="Usa tu Switch con Linux como segundo monitor.")
    ap.add_argument("--conectar", metavar="NOMBRE", help="conecta ese dispositivo al abrir")
    args = ap.parse_args()

    app = QApplication(sys.argv[:1])
    app.setApplicationName("L4T Display")
    app.setDesktopFileName("l4t-display")
    try:
        ventana = Ventana()
    except (ValueError, TypeError) as e:
        sys.exit(f"El archivo {core.ARCHIVO} está dañado: {e}")

    # Ctrl+C o kill también cierran bien el monitor. El timer deja que Python atienda la señal.
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: (ventana.close(), app.quit()))
    latido = QTimer(interval=300)
    latido.timeout.connect(lambda: None)
    latido.start()

    ventana.show()
    if args.conectar and not ventana.conectar(args.conectar):
        print(f"No tengo un dispositivo llamado {args.conectar}", file=sys.stderr)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())

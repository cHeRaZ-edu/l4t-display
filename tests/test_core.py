import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from l4t_display import core


class Pruebas(unittest.TestCase):
    def test_datos(self):
        self.assertIsNone(core.Dispositivo("Switch", "192.168.1.50", "edu").error())
        for malo in (("", "1.1.1.1", "edu"), ("S", "-oProxyCommand=x", "edu"), ("S", "", "edu"),
                     ("S", "1.1.1.1", "-x"), ("S", "1.1.1.1", "edu", "grande"),
                     ("S", "1.1.1.1", "edu", "1281x720"), ("S", "1.1.1.1", "edu", "1280x720", "otro")):
            self.assertIsNotNone(core.Dispositivo(*malo).error(), malo)

    def test_guardar_y_cargar(self):
        with tempfile.TemporaryDirectory() as t:
            core.CONFIG, core.ARCHIVO = Path(t) / "c", Path(t) / "c" / "d.json"
            self.assertEqual(core.cargar(), [])
            lista = [core.Dispositivo("Mi Switch", "1.1.1.1", "edu")]
            core.guardar(lista)
            self.assertEqual(core.cargar(), lista)

    def test_config_sin_modo_queda_en_fluido(self):
        d = core.Dispositivo(**{"nombre": "S", "host": "1.1.1.1", "usuario": "edu", "resolucion": "1280x720"})
        self.assertEqual(d.modo, core.FLUIDO)

    def test_escuchando(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            puerto = s.getsockname()[1]
            self.assertFalse(core.escuchando(puerto))
            s.listen()
            self.assertTrue(core.escuchando(puerto))

    def test_scripts_validos(self):
        for script in (core.script_vincular("ssh-ed25519 AAA l4t-display"), core.script_conectar("abc", 20001),
                       core.script_video(), core.script_video(audio=True)):
            subprocess.run(["bash", "-n"], input=script, text=True, check=True)

    def test_errores(self):
        self.assertIn("SSH está apagado", core.explicar("ssh: connect to host x port 22: Connection refused"))


if __name__ == "__main__":
    unittest.main()

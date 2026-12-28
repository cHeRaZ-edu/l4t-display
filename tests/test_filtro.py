import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from l4t_display.filtro import QuitaPuntero

SALUDO = b"RFB 003.008\n" + b"\x02" + b"r" * 16 + b"\x01"


def encodings(*e):
    return struct.pack(f">BxH{len(e)}i", 2, len(e), *e)


class Pruebas(unittest.TestCase):
    def test_quita_solo_el_puntero(self):
        tecla = b"\x04\x01\0\0\0\0\0a"
        raton = b"\x05\0\0\x01\0\x02"
        # El texto del portapapeles parece un SetEncodings y no se debe tocar.
        texto = encodings(-239)
        pegar = struct.pack(">B3xi", 6, len(texto)) + texto
        extendido = struct.pack(">B3xi", 6, -4) + b"\x01\0\0\0"
        fence = b"\xf8\0\0\0\0\0\0\0\x02ab"
        antes = SALUDO + encodings(7, -239, -314, -240, 0x574D5664, 0x574D5666, -232, -223) + \
            tecla + raton + pegar + extendido + fence
        despues = SALUDO + encodings(7, -223) + tecla + raton + pegar + extendido + fence
        self.assertEqual(QuitaPuntero().pasar(antes), despues)
        q = QuitaPuntero()  # igual, aunque llegue byte por byte
        self.assertEqual(b"".join(q.pasar(antes[i:i + 1]) for i in range(len(antes))), despues)

    def test_desconocido_pasa_igual(self):
        raro = SALUDO + b"\x63loquesea" + encodings(-239)
        self.assertEqual(QuitaPuntero().pasar(raro), raro)


if __name__ == "__main__":
    unittest.main()

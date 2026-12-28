"""Filtro entre el visor y krfb para que se vea el puntero de la PC.

El visor (TigerVNC) promete dibujar el puntero, pero no entiende el formato en que
krfb manda la posición, y nadie lo pinta. El filtro borra esa promesa del mensaje
SetEncodings. Entonces krfb pinta el puntero directo en la imagen.
"""
import struct

from PyQt6.QtCore import QObject
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QTcpServer, QTcpSocket

PUNTERO = {
    -239,        # Cursor
    -240,        # XCursor
    -232,        # PointerPos
    -314,        # CursorWithAlpha
    0x574D5664,  # VMwareCursor
    0x574D5666,  # VMwareCursorPosition
}


class QuitaPuntero:
    """Recibe lo que manda el visor, en pedazos de cualquier tamaño, y lo regresa filtrado."""

    def __init__(self):
        self.datos = bytearray()
        self.paso = "version"

    def pasar(self, nuevos):
        self.datos += nuevos
        salida = bytearray()
        while self.datos:
            if self.paso == "directo":
                salida += self.datos
                self.datos.clear()
                break
            largo = self._largo()
            if largo is None or len(self.datos) < largo:
                break  # falta que llegue el resto
            if largo == 0:  # algo desconocido: mejor sin puntero que romper la conexión
                self.paso = "directo"
                continue
            mensaje = bytes(self.datos[:largo])
            del self.datos[:largo]
            salida += self._revisar(mensaje)
        return bytes(salida)

    def _largo(self):
        """Tamaño del siguiente mensaje; None si aún no se sabe, 0 si no lo conocemos."""
        d = self.datos
        if self.paso != "mensajes":
            return {"version": 12, "seguridad": 1, "respuesta": 16, "inicio": 1}[self.paso]
        tipo = d[0]
        fijos = {0: 20, 3: 10, 4: 8, 5: 6, 150: 10}
        if tipo in fijos:
            return fijos[tipo]
        if tipo == 2:  # SetEncodings
            return 4 + 4 * struct.unpack_from(">H", d, 2)[0] if len(d) >= 4 else None
        if tipo == 6:  # portapapeles; negativo es el formato extendido
            return 8 + abs(struct.unpack_from(">i", d, 4)[0]) if len(d) >= 8 else None
        if tipo == 248:  # Fence
            return 9 + d[8] if len(d) >= 9 else None
        if tipo == 251:  # SetDesktopSize
            return 8 + 16 * d[6] if len(d) >= 7 else None
        if tipo == 255:  # teclas extendidas de QEMU
            if len(d) < 2:
                return None
            return 12 if d[1] == 0 else 0
        return 0

    def _revisar(self, m):
        if self.paso == "version":
            self.paso = "seguridad" if m >= b"RFB 003.007\n" else "directo"
        elif self.paso == "seguridad":
            self.paso = {1: "inicio", 2: "respuesta"}.get(m[0], "directo")
        elif self.paso == "respuesta":
            self.paso = "inicio"
        elif self.paso == "inicio":
            self.paso = "mensajes"
        elif m[0] == 2:
            n = (len(m) - 4) // 4
            quedan = [e for e in struct.unpack_from(f">{n}i", m, 4) if e not in PUNTERO]
            return struct.pack(f">BxH{len(quedan)}i", 2, len(quedan), *quedan)
        return m


class Filtro(QObject):
    """Escucha en 127.0.0.1 y pasa todo a krfb."""

    def __init__(self, puerto_krfb, padre=None):
        super().__init__(padre)
        self.puerto_krfb = puerto_krfb
        self.servidor = QTcpServer(self)
        self.servidor.newConnection.connect(self._nueva)

    def iniciar(self):
        """Regresa el puerto, o 0 si no pudo abrir uno."""
        return self.servidor.serverPort() if self.servidor.listen(QHostAddress("127.0.0.1"), 0) else 0

    def _nueva(self):
        while self.servidor.hasPendingConnections():
            visor = self.servidor.nextPendingConnection()
            krfb = QTcpSocket(visor)
            quita = QuitaPuntero()
            for s in (visor, krfb):
                s.setSocketOption(QAbstractSocket.SocketOption.LowDelayOption, 1)
            visor.readyRead.connect(lambda v=visor, k=krfb, q=quita: k.write(q.pasar(bytes(v.readAll()))))
            krfb.readyRead.connect(lambda v=visor, k=krfb: v.write(k.readAll()))
            krfb.disconnected.connect(visor.disconnectFromHost)
            krfb.errorOccurred.connect(lambda _e, v=visor: v.disconnectFromHost())
            visor.disconnected.connect(krfb.disconnectFromHost)
            visor.disconnected.connect(visor.deleteLater)
            krfb.connectToHost("127.0.0.1", self.puerto_krfb)

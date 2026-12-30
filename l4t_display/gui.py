from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QIcon
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMenu, QMessageBox, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from . import core
from .procesos import CERRANDO, CONECTADA, CONECTANDO, INACTIVA, Sesion, Vinculador


class DialogoDispositivo(QDialog):
    def __init__(self, padre=None, dispositivo=None, usados=()):
        super().__init__(padre)
        self.original = dispositivo
        self.usados = usados
        self.trabajo = None
        self.resultado = None
        self.setWindowTitle("Editar dispositivo" if dispositivo else "Agregar dispositivo")
        self.setMinimumWidth(420)

        d = dispositivo or core.Dispositivo("Switch", "", "")
        self.nombre = QLineEdit(d.nombre)
        self.host = QLineEdit(d.host, placeholderText="192.168.1.50")
        self.usuario = QLineEdit(d.usuario, placeholderText="el que sale con whoami")
        self.clave = QLineEdit(echoMode=QLineEdit.EchoMode.Password)
        if dispositivo:
            self.clave.setPlaceholderText("Vacía si no cambió el acceso")
        self.resolucion = QComboBox(editable=True)
        self.resolucion.addItems(core.RESOLUCIONES)
        self.resolucion.setCurrentText(d.resolucion)

        self.modo = QComboBox()
        self.modo.addItem("Fluido: video a 60 fps", core.FLUIDO)
        self.modo.addItem("Clásico: VNC, hasta 20 fps", core.CLASICO)
        self.modo.setCurrentIndex(max(0, self.modo.findData(d.modo)))
        self.audio = QCheckBox("Mandar todo el audio de la PC")
        self.audio.setChecked(d.audio)
        self.modo.currentIndexChanged.connect(self._segun_modo)
        self._segun_modo()

        nota = QLabel("La contraseña se usa una sola vez para dejar una llave SSH en la Switch. No se guarda.")
        nota.setWordWrap(True)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.hide()

        forma = QFormLayout()
        forma.addRow("Nombre", self.nombre)
        forma.addRow("IP", self.host)
        forma.addRow("Usuario", self.usuario)
        forma.addRow("Contraseña", self.clave)
        forma.addRow("Resolución", self.resolucion)
        forma.addRow("Modo", self.modo)
        forma.addRow("Audio", self.audio)

        self.botones = QDialogButtonBox()
        self.ok = self.botones.addButton("Guardar" if dispositivo else "Vincular",
                                         QDialogButtonBox.ButtonRole.AcceptRole)
        self.botones.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        self.botones.accepted.connect(self.aceptar)
        self.botones.rejected.connect(self.reject)

        caja = QVBoxLayout(self)
        caja.addLayout(forma)
        caja.addWidget(nota)
        caja.addWidget(self.aviso)
        caja.addWidget(self.botones)

    def _segun_modo(self):
        fluido = self.modo.currentData() == core.FLUIDO
        self.audio.setEnabled(fluido)
        self.audio.setToolTip("" if fluido else "Solo funciona en modo Fluido.")

    def avisar(self, texto):
        self.aviso.setText(texto)
        self.aviso.setVisible(bool(texto))

    def aceptar(self):
        d = core.Dispositivo(self.nombre.text().strip(), self.host.text().strip(),
                             self.usuario.text().strip(), self.resolucion.currentText().strip(),
                             self.modo.currentData(), self.audio.isChecked())
        error = d.error()
        if not error and d.nombre in self.usados:
            error = "Ya tienes un dispositivo con ese nombre."
        o = self.original
        mismo_acceso = o and (o.host, o.usuario) == (d.host, d.usuario)
        if not error and not self.clave.text() and not mismo_acceso:
            error = "Pon la contraseña de ese usuario en la Switch."
        if error:
            return self.avisar(error)
        self.resultado = d
        if not self.clave.text():
            return self.accept()
        self.ok.setEnabled(False)
        self.avisar("Vinculando…")
        self.trabajo = Vinculador(d, self.clave.text(), self)
        self.trabajo.termino.connect(self._vinculado)
        try:
            self.trabajo.iniciar()
        except (OSError, core.subprocess.CalledProcessError) as e:
            self._vinculado(False, f"No pude crear la llave SSH: {e}")

    def _vinculado(self, bien, mensaje):
        self.ok.setEnabled(True)
        if not bien:
            return self.avisar(mensaje)
        self.clave.clear()
        if mensaje:
            QMessageBox.information(self, "Ya quedó vinculada", mensaje)
        self.accept()

    def done(self, codigo):
        if self.trabajo:
            self.trabajo.termino.disconnect()
            if self.trabajo.p.state() != self.trabajo.p.ProcessState.NotRunning:
                self.trabajo.p.kill()
                self.trabajo.p.waitForFinished(1000)
            self.trabajo = None
        super().done(codigo)


class Fila(QFrame):
    def __init__(self, dispositivo, ventana):
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.d = dispositivo
        self.sesion = Sesion(dispositivo, self)
        self.sesion.cambio.connect(self.pintar)

        nombre = QLabel(dispositivo.nombre)
        letra = QFont(nombre.font())
        letra.setPointSizeF(letra.pointSizeF() * 1.25)
        letra.setBold(True)
        nombre.setFont(letra)
        datos = QLabel(f"{dispositivo.usuario}@{dispositivo.host}  ·  {dispositivo.resolucion}"
                       f"  ·  {'Fluido' if dispositivo.modo == core.FLUIDO else 'Clásico'}"
                       f"{'  ·  Con audio' if dispositivo.audio and dispositivo.modo == core.FLUIDO else ''}")
        datos.setWordWrap(True)
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        self.estado.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.boton = QPushButton()
        self.boton.setMinimumWidth(130)
        self.boton.clicked.connect(self.alternar)
        self.mas = QToolButton(text="Opciones")
        self.mas.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.mas)
        menu.addAction("Editar…", lambda: ventana.editar(self))
        menu.addAction("Quitar…", lambda: ventana.quitar(self))
        self.mas.setMenu(menu)

        arriba = QHBoxLayout()
        textos = QVBoxLayout()
        textos.addWidget(nombre)
        textos.addWidget(datos)
        arriba.addLayout(textos, 1)
        arriba.addWidget(self.mas)
        arriba.addWidget(self.boton)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(16, 14, 16, 14)
        caja.addLayout(arriba)
        caja.addWidget(self.estado)
        self.pintar(INACTIVA, "")

    def pintar(self, estado, mensaje):
        libre = estado == INACTIVA
        self.boton.setText({INACTIVA: "Conectar", CONECTANDO: "Cancelar",
                            CONECTADA: "Desconectar", CERRANDO: "Cerrando…"}[estado])
        self.boton.setEnabled(estado != CERRANDO)
        self.mas.setEnabled(libre)
        self.estado.setText(mensaje or {CONECTADA: "Conectada. Acomódala en Preferencias del sistema → Pantalla.",
                                        CERRANDO: "Cerrando…"}.get(estado, "Desconectada"))

    def alternar(self):
        if self.sesion.estado == INACTIVA:
            self.sesion.conectar()
        else:
            self.sesion.desconectar()


class Ventana(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("L4T Display")
        self.setWindowIcon(QIcon.fromTheme("video-display"))
        self.resize(640, 320)
        self.filas = []

        self.vacio = QLabel("Todavía no hay dispositivos.\nAgrega tu Switch para usarla como segundo monitor.")
        self.vacio.setAlignment(Qt.AlignmentFlag.AlignCenter)
        contenido = QWidget()
        self.lista = QVBoxLayout(contenido)
        self.lista.addWidget(self.vacio, 1)
        self.lista.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(contenido)
        agregar = QPushButton("Agregar dispositivo…")
        agregar.clicked.connect(self.agregar)
        caja = QVBoxLayout(self)
        caja.addWidget(area, 1)
        caja.addWidget(agregar, 0, Qt.AlignmentFlag.AlignRight)
        for d in core.cargar():
            self._poner_fila(d)

    def _poner_fila(self, d, indice=None):
        fila = Fila(d, self)
        indice = len(self.filas) if indice is None else indice
        self.filas.insert(indice, fila)
        self.lista.insertWidget(indice, fila)
        self.vacio.setVisible(False)
        return fila

    def _sacar_fila(self, fila):
        self.filas.remove(fila)
        self.lista.removeWidget(fila)
        fila.deleteLater()
        self.vacio.setVisible(not self.filas)

    def _guardar(self):
        try:
            core.guardar([f.d for f in self.filas])
        except OSError as e:
            QMessageBox.warning(self, "No se pudo guardar", str(e))

    def agregar(self):
        dialogo = DialogoDispositivo(self, usados=[f.d.nombre for f in self.filas])
        if dialogo.exec():
            self._poner_fila(dialogo.resultado)
            self._guardar()

    def editar(self, fila):
        dialogo = DialogoDispositivo(self, fila.d, [f.d.nombre for f in self.filas if f is not fila])
        if dialogo.exec():
            indice = self.filas.index(fila)
            self._sacar_fila(fila)
            self._poner_fila(dialogo.resultado, indice)
            self._guardar()

    def quitar(self, fila):
        r = QMessageBox.question(self, "Quitar dispositivo", f"¿Quitar {fila.d.nombre} de la lista?")
        if r == QMessageBox.StandardButton.Yes:
            self._sacar_fila(fila)
            self._guardar()

    def conectar(self, nombre):
        for f in self.filas:
            if f.d.nombre == nombre:
                f.sesion.conectar()
                return True
        return False

    def closeEvent(self, evento):
        for f in self.filas:
            f.sesion.cerrar_ya()
        evento.accept()

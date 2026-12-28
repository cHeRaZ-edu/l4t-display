"""Los dos procesos que maneja la app: vincular (una vez) y la sesión de pantalla."""
import os
import shutil
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

from . import core
from .filtro import Filtro

INACTIVA, CONECTANDO, CONECTADA, CERRANDO = "inactiva", "conectando", "conectada", "cerrando"


class Vinculador(QObject):
    """Entra con contraseña, deja la llave y olvida la contraseña."""
    termino = pyqtSignal(bool, str)

    def __init__(self, dispositivo, clave, padre=None):
        super().__init__(padre)
        self.dir = tempfile.TemporaryDirectory(prefix="l4t-display-")
        ayudante = Path(self.dir.name) / "clave.sh"
        ayudante.write_text("#!/bin/sh\nprintf '%s\\n' \"$PANTALLA_CLAVE\"\n")
        ayudante.chmod(0o700)

        entorno = QProcessEnvironment.systemEnvironment()
        entorno.insert("SSH_ASKPASS", str(ayudante))
        entorno.insert("SSH_ASKPASS_REQUIRE", "force")
        entorno.insert("PANTALLA_CLAVE", clave)
        entorno.insert("LC_ALL", "C")

        self.p = QProcess(self)
        self.p.setProcessEnvironment(entorno)
        self.p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.p.finished.connect(self._fin)
        self.p.errorOccurred.connect(self._no_arranco)
        self.dispositivo = dispositivo

    def iniciar(self):
        publica = core.asegurar_llave()
        self.p.start("ssh", core.ssh_vincular(self.dispositivo))
        self.p.write(core.script_vincular(publica).encode())
        self.p.closeWriteChannel()

    def _no_arranco(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.dir.cleanup()
            self.termino.emit(False, "Falta ssh en tu PC. Instálalo con: sudo pacman -S openssh")

    def _fin(self, *_):
        salida = bytes(self.p.readAll()).decode(errors="replace")
        self.dir.cleanup()
        if "VINCULADO" not in salida:
            if "Permission denied" in salida:
                self.termino.emit(False, "Usuario o contraseña incorrectos.")
            else:
                self.termino.emit(False, core.explicar(salida))
        elif "FALTA_VISOR" in salida:
            self.termino.emit(True, core.explicar("FALTA_VISOR"))
        else:
            self.termino.emit(True, "")


class Sesion(QObject):
    """Monitor virtual en la PC + túnel SSH + visor en la Switch."""
    cambio = pyqtSignal(str, str)  # estado, mensaje

    def __init__(self, dispositivo, padre=None):
        super().__init__(padre)
        self.d = dispositivo
        self.estado = INACTIVA
        self.mensaje = ""
        self.monitor = self.ssh = self.filtro = None
        self.reloj = QTimer(self, interval=150)
        self.reloj.timeout.connect(self._esperar_monitor)

    def _poner(self, estado, mensaje=""):
        self.estado, self.mensaje = estado, mensaje
        self.cambio.emit(estado, mensaje)

    def _proceso(self, al_leer, al_terminar):
        p = QProcess(self)
        entorno = QProcessEnvironment.systemEnvironment()
        entorno.insert("LC_ALL", "C.UTF-8")
        p.setProcessEnvironment(entorno)
        p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        p.readyRead.connect(al_leer)
        p.finished.connect(al_terminar)
        return p

    def conectar(self):
        if self.estado != INACTIVA:
            return
        if not shutil.which("krfb-virtualmonitor"):
            return self._poner(INACTIVA, "Falta krfb en tu PC. Instálalo con: sudo pacman -S krfb")
        if os.environ.get("XDG_SESSION_TYPE") != "wayland":
            return self._poner(INACTIVA, "El monitor virtual necesita Plasma en Wayland. Elígelo al iniciar sesión.")
        self.clave = core.clave_temporal()
        self.puerto = core.puerto_libre()
        self.log_monitor = self.log_ssh = ""
        self.intentos = 0
        self.monitor = self._proceso(self._leer_monitor, self._fin_monitor)
        self._poner(CONECTANDO, "Creando el monitor…")
        self.monitor.start("krfb-virtualmonitor", [
            "--resolution", self.d.resolucion, "--name", self.d.monitor,
            "--password", self.clave, "--port", str(self.puerto),
        ])
        self.reloj.start()

    def _esperar_monitor(self):
        self.intentos += 1
        if core.escuchando(self.puerto):
            self.reloj.stop()
            self._abrir_ssh()
        elif self.intentos > 100:  # 15 s
            self.desconectar("El monitor virtual no arrancó a tiempo.")

    def _abrir_ssh(self):
        self.filtro = Filtro(self.puerto, self)
        puerto_filtro = self.filtro.iniciar()
        if not puerto_filtro:
            return self.desconectar("No pude abrir un puerto local para la imagen.")
        # El puerto del lado de la Switch solo existe dentro del túnel.
        puerto_switch = 20000 + core.secrets.randbelow(10000)
        self._poner(CONECTANDO, "Abriendo la pantalla en la Switch…")
        self.ssh = self._proceso(self._leer_ssh, self._fin_ssh)
        self.ssh.start("ssh", core.ssh_conectar(self.d, puerto_filtro, puerto_switch))
        self.ssh.write(core.script_conectar(self.clave, puerto_switch).encode())
        self.ssh.closeWriteChannel()

    def _leer_monitor(self):
        self.log_monitor = (self.log_monitor + bytes(self.monitor.readAll()).decode(errors="replace"))[-4000:]

    def _leer_ssh(self):
        self.log_ssh = (self.log_ssh + bytes(self.ssh.readAll()).decode(errors="replace"))[-4000:]
        if self.estado == CONECTANDO and "VISOR\n" in self.log_ssh and "FALTA_VISOR" not in self.log_ssh:
            self._poner(CONECTADA)

    def _fin_monitor(self, *_):
        if self.estado in (CONECTANDO, CONECTADA):
            self.desconectar("Se cerró el monitor virtual. " + core.explicar(self.log_monitor))
        else:
            self._revisar_cierre()

    def _fin_ssh(self, codigo, _estado):
        self._leer_ssh()
        if self.estado == CERRANDO:
            self._revisar_cierre()
        elif self.estado == CONECTADA and codigo == 0:
            self.desconectar()  # cerraron el visor en la Switch
        elif self.estado == CONECTADA:
            self.desconectar("Se perdió la conexión con la Switch.")
        else:
            self.desconectar(core.explicar(self.log_ssh))

    def desconectar(self, mensaje=""):
        if self.estado in (INACTIVA, CERRANDO):
            return
        self.reloj.stop()
        self.motivo = mensaje
        self._poner(CERRANDO, mensaje)
        for p in (self.ssh, self.monitor):
            if p and p.state() != QProcess.ProcessState.NotRunning:
                p.terminate()
                limite = QTimer(p, interval=3000, singleShot=True)
                limite.timeout.connect(p.kill)
                limite.start()
        self._revisar_cierre()

    def _revisar_cierre(self):
        vivos = [p for p in (self.ssh, self.monitor) if p and p.state() != QProcess.ProcessState.NotRunning]
        if self.estado == CERRANDO and not vivos:
            for p in (self.ssh, self.monitor):
                if p:
                    p.deleteLater()
            if self.filtro:
                self.filtro.deleteLater()
            self.ssh = self.monitor = self.filtro = None
            self._poner(INACTIVA, self.motivo)

    def cerrar_ya(self):
        """Para cuando se cierra la app: no deja procesos sueltos."""
        self.desconectar()
        for p in (self.ssh, self.monitor):
            if p and not p.waitForFinished(3000):
                p.kill()
                p.waitForFinished(1000)

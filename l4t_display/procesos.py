"""Los dos procesos que maneja la app: vincular (una vez) y la sesión de pantalla."""
import os
import shutil
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, pyqtSignal

from . import audio, core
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
        elif self.dispositivo.modo == core.FLUIDO and "FALTA_MPV" in salida:
            self.termino.emit(True, core.explicar("FALTA_MPV"))
        elif self.dispositivo.modo == core.CLASICO and "FALTA_VISOR" in salida:
            self.termino.emit(True, core.explicar("FALTA_VISOR"))
        else:
            self.termino.emit(True, "")


class SesionBase(QObject):
    """Lo común a los dos modos: estados, procesos y cierre."""
    cambio = pyqtSignal(str, str)  # estado, mensaje

    def __init__(self, dispositivo, padre=None):
        super().__init__(padre)
        self.d = dispositivo
        self.estado = INACTIVA
        self.mensaje = self.motivo = ""
        self.procesos = {}
        self.logs = {}
        self.restos = {}
        self.limite = QTimer(self, singleShot=True)
        self.limite.timeout.connect(self._tardo)

    def _poner(self, estado, mensaje=""):
        self.estado, self.mensaje = estado, mensaje
        self.cambio.emit(estado, mensaje)

    def _preparar(self, nombre, separar=False):
        """separar: stdout lleva video, así que solo se lee stderr."""
        p = QProcess(self)
        entorno = QProcessEnvironment.systemEnvironment()
        entorno.insert("LC_ALL", "C.UTF-8")
        p.setProcessEnvironment(entorno)
        if not separar:
            p.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.procesos[nombre], self.logs[nombre], self.restos[nombre] = p, "", b""

        def leer():
            datos = p.readAllStandardError() if separar else p.readAll()
            *lineas, self.restos[nombre] = (self.restos[nombre] + bytes(datos)).split(b"\n")
            for linea in lineas:
                linea = linea.decode(errors="replace").strip()
                if self.estado in (CONECTANDO, CONECTADA) and self._linea(nombre, linea):
                    continue
                self.logs[nombre] = (self.logs[nombre] + linea + "\n")[-4000:]

        def fin(codigo, _estado=None):
            leer()
            self.logs[nombre] += self.restos[nombre].decode(errors="replace")
            if self.estado == CERRANDO:
                self._revisar_cierre()
            elif self.estado in (CONECTANDO, CONECTADA) and self.procesos.get(nombre) is p:
                self._termino(nombre, codigo)

        (p.readyReadStandardError if separar else p.readyRead).connect(leer)
        p.finished.connect(fin)
        p.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and self.desconectar(f"No pude abrir {p.program()}."))
        return p

    @staticmethod
    def _arrancar(p, programa, args):
        # Si la app muere de golpe, sus procesos mueren con ella: nada de audio secuestrado.
        p.start("setpriv", ["--pdeathsig", "TERM", programa, *args])

    def _termino_ssh(self, codigo):
        if self.estado == CONECTADA and codigo == 0:
            self.desconectar()  # cerraron el visor en la Switch
        elif self.estado == CONECTADA:
            self.desconectar("Se perdió la conexión con la Switch.")
        else:
            self.desconectar(core.explicar(self.logs["ssh"]))

    def _tardo(self):
        self.desconectar("La Switch tardó demasiado en mostrar la imagen. " + core.explicar(self.logs.get("ssh", "")))

    def conectar(self):
        if self.estado != INACTIVA:
            return
        if os.environ.get("XDG_SESSION_TYPE") != "wayland":
            return self._poner(INACTIVA, "El monitor virtual necesita Plasma en Wayland. Elígelo al iniciar sesión.")
        falta = self._falta()
        if falta:
            return self._poner(INACTIVA, falta)
        self._poner(CONECTANDO, "Creando el monitor…")
        self.limite.start(40000)
        self._iniciar()

    def desconectar(self, mensaje=""):
        if self.estado in (INACTIVA, CERRANDO):
            return
        self.limite.stop()
        self._antes_de_cerrar()
        self.motivo = mensaje
        self._poner(CERRANDO, mensaje)
        for p in list(self.procesos.values()):
            if p.state() != QProcess.ProcessState.NotRunning:
                limite = QTimer(p, interval=3000, singleShot=True)
                limite.timeout.connect(p.kill)
                limite.start()
                p.terminate()
        self._revisar_cierre()

    def _revisar_cierre(self):
        if self.estado != CERRANDO:
            return
        if any(p.state() != QProcess.ProcessState.NotRunning for p in self.procesos.values()):
            return
        for p in self.procesos.values():
            p.deleteLater()
        self.procesos = {}
        self._limpiar()
        self._poner(INACTIVA, self.motivo)

    def _antes_de_cerrar(self):
        pass

    def _limpiar(self):
        pass

    def cerrar_ya(self):
        """Para cuando se cierra la app: no deja procesos sueltos."""
        procesos = list(self.procesos.values())
        self.desconectar()
        for p in procesos:
            if not p.waitForFinished(3000):
                p.kill()
                p.waitForFinished(1000)


class SesionFluida(SesionBase):
    """Monitor virtual propio + captura en H.264 + mpv en la Switch."""
    salida = None
    codificador = None  # el que funcionó en esta PC; se recuerda mientras la app esté abierta

    def _falta(self):
        if not core.MONITOR.exists() or not shutil.which("gst-launch-1.0"):
            return "Falta instalar el modo fluido. En la carpeta de la app corre: ./instalar.sh"
        if self.d.audio and not (shutil.which("pactl") and shutil.which("pw-cli")):
            return "Faltan cosas para el audio. En la carpeta de la app corre: ./instalar.sh"
        return None

    def _iniciar(self):
        self.pendientes = list(core.CODIFICADORES)
        self.nodo = None
        self.salida = audio.Salida(self.d.salida_audio) if self.d.audio else None
        if SesionFluida.codificador:
            self._crear_monitor()
        else:
            self._probar_codificador()

    def _probar_codificador(self):
        p = self._preparar("prueba")
        self.logs["prueba"] = ""
        self._arrancar(p, "gst-launch-1.0", core.prueba_codificador(self.pendientes[0]))
        QTimer(p, singleShot=True, interval=8000, timeout=p.kill).start()

    def _crear_monitor(self):
        ancho, alto = self.d.resolucion.split("x")
        self._arrancar(self._preparar("monitor"), str(core.MONITOR), [self.d.monitor, ancho, alto])

    def _linea(self, nombre, linea):
        if nombre == "monitor" and linea.startswith("NODO ") and self.nodo is None:
            self.nodo = int(linea.split()[1])
            self._crear_salida() if self.salida else self._transmitir()
        elif nombre == "ssh" and linea == "IMAGEN" and self.estado == CONECTANDO:
            self.limite.stop()
            self._poner(CONECTADA)
            if self.d.audio:
                self.salida.activar()
        elif nombre == "ssh" and linea.startswith("T "):
            self.procesos["monitor"].write(linea[2:].encode() + b"\n")
        else:
            return False
        return True

    def _crear_salida(self):
        p = self._preparar("audio")
        self._arrancar(p, "pw-cli", [])
        p.write(self.salida.crear(self.d.monitor))
        self._esperar_salida(30)

    def _esperar_salida(self, intentos):
        if self.estado != CONECTANDO:
            return
        if self.salida.existe():
            self._transmitir()
        elif intentos:
            QTimer.singleShot(150, lambda: self._esperar_salida(intentos - 1))
        else:
            self.desconectar("No pude crear la salida de audio. Quita el audio en Opciones → Editar para seguir sin él.")

    def _antes_de_cerrar(self):
        if self.salida:
            self.salida.regresar()

    def _transmitir(self):
        self._poner(CONECTANDO, "Abriendo la pantalla en la Switch…")
        captura = self._preparar("captura", separar=True)
        ssh = self._preparar("ssh")
        captura.setStandardOutputProcess(ssh)
        self._arrancar(captura, "gst-launch-1.0", core.captura(self.nodo, SesionFluida.codificador, self.d))
        self._arrancar(ssh, "ssh", core.ssh_video(self.d))

    def _termino(self, nombre, codigo):
        if nombre == "prueba":
            if codigo == 0 and "ERROR" not in self.logs["prueba"]:
                SesionFluida.codificador = self.pendientes[0]
                return self._crear_monitor()
            self.pendientes.pop(0)
            if self.pendientes:
                return self._probar_codificador()
            self.desconectar("Tu PC no pudo codificar video. " + core.explicar(self.logs["prueba"]))
        elif nombre == "monitor":
            if "SIN_PERMISO" in self.logs["monitor"]:
                self.desconectar("KWin no le dio permiso a la app. Corre ./instalar.sh otra vez; "
                                 "si sigue igual, cierra sesión y vuelve a entrar.")
            else:
                self.desconectar("Se cerró el monitor virtual. " + core.explicar(self.logs["monitor"]))
        elif nombre == "ssh":
            self._termino_ssh(codigo)
        elif nombre == "audio":
            self.desconectar("Se cerró la salida de audio. " + core.explicar(self.logs["audio"]))
        elif nombre == "captura":
            # Si ssh se cayó primero, la captura muere por eso: que el motivo lo dé ssh.
            QTimer.singleShot(1500, lambda: self.desconectar(
                "Se detuvo la captura. " + core.explicar(self.logs.get("captura", ""))))


class SesionClasica(SesionBase):
    """krfb + túnel SSH + TigerVNC. Tope de 20 cuadros por segundo, fijo en krfb."""
    filtro = None

    def _falta(self):
        if not shutil.which("krfb-virtualmonitor"):
            return "Falta krfb en tu PC. Instálalo con: sudo pacman -S krfb"
        return None

    def _iniciar(self):
        self.clave = core.clave_temporal()
        self.puerto = core.puerto_libre()
        self._arrancar(self._preparar("monitor"), "krfb-virtualmonitor", [
            "--resolution", self.d.resolucion, "--name", self.d.monitor,
            "--password", self.clave, "--port", str(self.puerto),
        ])
        self.reloj = QTimer(self, interval=150)
        self.reloj.timeout.connect(self._esperar_monitor)
        self.reloj.start()

    def _esperar_monitor(self):
        if self.estado != CONECTANDO:
            self.reloj.stop()
        elif core.escuchando(self.puerto):
            self.reloj.stop()
            self._abrir_ssh()

    def _abrir_ssh(self):
        self.filtro = Filtro(self.puerto, self)
        puerto_filtro = self.filtro.iniciar()
        if not puerto_filtro:
            return self.desconectar("No pude abrir un puerto local para la imagen.")
        # El puerto del lado de la Switch solo existe dentro del túnel.
        puerto_switch = 20000 + core.secrets.randbelow(10000)
        self._poner(CONECTANDO, "Abriendo la pantalla en la Switch…")
        ssh = self._preparar("ssh")
        self._arrancar(ssh, "ssh", core.ssh_conectar(self.d, puerto_filtro, puerto_switch))
        ssh.write(core.script_conectar(self.clave, puerto_switch).encode())
        ssh.closeWriteChannel()

    def _linea(self, nombre, linea):
        if nombre == "ssh" and linea == "VISOR" and self.estado == CONECTANDO:
            self.limite.stop()
            self._poner(CONECTADA)
            return True
        return False

    def _termino(self, nombre, codigo):
        if nombre == "ssh":
            self._termino_ssh(codigo)
        else:
            self.desconectar("Se cerró el monitor virtual. " + core.explicar(self.logs["monitor"]))

    def _limpiar(self):
        self.reloj.stop()
        if self.filtro:
            self.filtro.deleteLater()
            self.filtro = None


def Sesion(dispositivo, padre=None):
    return (SesionFluida if dispositivo.modo == core.FLUIDO else SesionClasica)(dispositivo, padre)

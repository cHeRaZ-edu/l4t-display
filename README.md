# l4t-display

Usa una Nintendo Switch con Linux (L4T) como segundo monitor de tu PC, por WiFi.

## Qué necesitas

- **PC:** CachyOS o Arch con KDE Plasma en Wayland.
- **Switch:** Linux con el escritorio abierto, SSH encendido y los visores instalados:

  ```bash
  sudo apt install openssh-server mpv tigervnc-viewer
  sudo systemctl enable --now ssh
  ```

## Instalar en la PC

```bash
./instalar.sh
```

No muevas la carpeta después. Si la mueves, corre `instalar.sh` otra vez.

## Usar

1. Abre **L4T Display** y dale a **Agregar dispositivo**.
2. Pon la IP, el usuario y la contraseña de la Switch, y dale a **Vincular**.
3. Dale a **Conectar**.
4. Acomoda el monitor en Preferencias del sistema → Pantalla.

Para salir, dale a **Desconectar** en la PC. Si cierras la app, también se quita el monitor.

Para conectar directo desde un atajo:

```bash
l4t-display --conectar Switch
```

## Modos

Se elige en Opciones → Editar.

- **Fluido** (el normal): manda la pantalla como video H.264 a 60 fps. Solo muestra; no recibe toques.
- **Clásico:** VNC con `krfb`, que tiene un tope fijo de 20 fps. Sirve de respaldo. En la Switch, `F8` abre su menú.

## Cómo funciona

El modo fluido:

1. `l4t-display-monitor` le pide a KWin un monitor virtual con el cursor incluido.
2. GStreamer lo captura de PipeWire y lo codifica. Usa NVENC, VA-API o x264, el primero que funcione.
3. SSH lleva el video cifrado a la Switch, sin abrir puertos en el firewall.
4. `mpv` lo muestra. `fluido.lua` guarda unos cuadros para tapar los brincos del WiFi y acelera un poco si se atrasa.

El modo clásico usa `krfb-virtualmonitor`, un túnel SSH y TigerVNC. Un filtro local le pide a `krfb` que pinte el puntero en la imagen.

## Credenciales

- La contraseña de la Switch se usa una vez, al vincular, y no se guarda.
- La llave SSH vive en `~/.config/l4t-display/llave_ssh`, fuera del repo. No tiene frase de paso y da acceso a tu usuario de la Switch, así que no la compartas.
- Para quitar el acceso, borra en la Switch la línea que termina en `l4t-display` de `~/.ssh/authorized_keys`.

## Pruebas

```bash
python3 -m unittest discover tests
```

`nativo/zkde-screencast-unstable-v1.xml` viene de plasma-wayland-protocols (KDE, LGPL-2.1-or-later).

# l4t-display

Usa una Nintendo Switch con Linux (L4T) como segundo monitor de tu PC, por WiFi.

## Qué necesitas

- **PC:** CachyOS o Arch con KDE Plasma en Wayland.
- **Switch:** Linux con el escritorio abierto, SSH encendido y el visor instalado:

  ```bash
  sudo apt install openssh-server tigervnc-viewer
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

Para salir, dale a **Desconectar**, o en la Switch abre el menú con `F8`. Si cierras la app, también se quita el monitor.

Para conectar directo desde un atajo:

```bash
l4t-display --conectar Switch
```

## Cómo funciona

1. `krfb-virtualmonitor` crea el monitor virtual con una clave nueva en cada conexión.
2. SSH abre un túnel hacia la Switch, así que no hay que abrir puertos en el firewall.
3. Un filtro local le pide a `krfb` que pinte el puntero del mouse en la imagen; sin él no se ve en la Switch.
4. TigerVNC lo muestra en pantalla completa en la Switch.

## Credenciales

- La contraseña de la Switch se usa una vez, al vincular, y no se guarda.
- La llave SSH vive en `~/.config/l4t-display/llave_ssh`, fuera del repo. No tiene frase de paso y da acceso a tu usuario de la Switch, así que no la compartas.
- Para quitar el acceso, borra en la Switch la línea que termina en `l4t-display` de `~/.ssh/authorized_keys`.

## Pruebas

```bash
python3 -m unittest discover tests
```

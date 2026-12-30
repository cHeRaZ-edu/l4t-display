/* Crea un monitor virtual en KWin y dice en qué nodo de PipeWire sale su imagen.
 * Uso: l4t-display-monitor NOMBRE ANCHO ALTO
 * El monitor existe mientras este programa siga vivo.
 * Va en C porque KWin da permiso por ejecutable: así no se lo damos a todo Python. */
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <wayland-client.h>
#include "screencast.h"

static struct zkde_screencast_unstable_v1 *pantallas;
static int salida = -1;

static void global(void *d, struct wl_registry *r, uint32_t id, const char *interfaz, uint32_t version)
{
    if (!strcmp(interfaz, zkde_screencast_unstable_v1_interface.name) && version >= 2)
        pantallas = wl_registry_bind(r, id, &zkde_screencast_unstable_v1_interface, version < 4 ? version : 4);
}
static void global_fuera(void *d, struct wl_registry *r, uint32_t id) {}
static const struct wl_registry_listener registro = {global, global_fuera};

static void cerrado(void *d, struct zkde_screencast_stream_unstable_v1 *s)
{
    puts("CERRADO");
    salida = 0;
}
static void creado(void *d, struct zkde_screencast_stream_unstable_v1 *s, uint32_t nodo)
{
    printf("NODO %u\n", nodo);
    fflush(stdout);
}
static void fallo(void *d, struct zkde_screencast_stream_unstable_v1 *s, const char *error)
{
    printf("ERROR %s\n", error);
    salida = 1;
}
static const struct zkde_screencast_stream_unstable_v1_listener eventos = {
    .closed = cerrado, .created = creado, .failed = fallo,
};

int main(int argc, char **argv)
{
    if (argc != 4 || atoi(argv[2]) <= 0 || atoi(argv[3]) <= 0) {
        fprintf(stderr, "Uso: %s NOMBRE ANCHO ALTO\n", argv[0]);
        return 2;
    }
    prctl(PR_SET_PDEATHSIG, SIGTERM); /* si la app muere, el monitor también */

    struct wl_display *d = wl_display_connect(NULL);
    if (!d) {
        puts("SIN_WAYLAND");
        return 1;
    }
    struct wl_registry *r = wl_display_get_registry(d);
    wl_registry_add_listener(r, &registro, NULL);
    wl_display_roundtrip(d);
    if (!pantallas) {
        puts("SIN_PERMISO");
        return 1;
    }
    struct zkde_screencast_stream_unstable_v1 *s = zkde_screencast_unstable_v1_stream_virtual_output(
        pantallas, argv[1], atoi(argv[2]), atoi(argv[3]), wl_fixed_from_int(1),
        ZKDE_SCREENCAST_UNSTABLE_V1_POINTER_EMBEDDED);
    zkde_screencast_stream_unstable_v1_add_listener(s, &eventos, NULL);

    while (salida < 0 && wl_display_dispatch(d) >= 0) {}
    return salida < 0 ? 1 : salida;
}

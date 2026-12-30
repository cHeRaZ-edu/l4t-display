/* Crea un monitor virtual en KWin y dice en qué nodo de PipeWire sale su imagen.
 * También recibe por stdin los toques de la Switch y los pone solo en ese monitor.
 * Uso: l4t-display-monitor NOMBRE ANCHO ALTO
 *   stdin: "D x y" (toca), "M x y" (arrastra), "U" (suelta); x, y de 0 a 65535
 * El monitor existe mientras este programa siga vivo.
 * Va en C porque KWin da permiso por ejecutable: así no se lo damos a todo Python. */
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <sys/prctl.h>
#include <unistd.h>
#include <wayland-client.h>
#include "fake-input.h"
#include "screencast.h"
#include "xdg-output.h"

struct pantalla {
    struct pantalla *sig;
    uint32_t id;
    struct wl_output *wl;
    struct zxdg_output_v1 *xdg;
    char nombre[128];
    int x, y, ancho, alto;
};

static struct zkde_screencast_unstable_v1 *capturas;
static struct org_kde_kwin_fake_input *entrada;
static struct zxdg_output_manager_v1 *medidas;
static struct pantalla *pantallas;
static char nuestra[128];
static int salida = -1, tocando;

/* --- posición de cada pantalla: cambia si el usuario las reacomoda --- */
static void x_pos(void *d, struct zxdg_output_v1 *o, int32_t x, int32_t y)
{
    ((struct pantalla *)d)->x = x;
    ((struct pantalla *)d)->y = y;
}
static void x_tam(void *d, struct zxdg_output_v1 *o, int32_t ancho, int32_t alto)
{
    ((struct pantalla *)d)->ancho = ancho;
    ((struct pantalla *)d)->alto = alto;
}
static void x_nombre(void *d, struct zxdg_output_v1 *o, const char *n)
{
    snprintf(((struct pantalla *)d)->nombre, sizeof nuestra, "%s", n);
}
static void x_listo(void *d, struct zxdg_output_v1 *o) {}
static void x_desc(void *d, struct zxdg_output_v1 *o, const char *n) {}
static const struct zxdg_output_v1_listener de_xdg = {
    .logical_position = x_pos, .logical_size = x_tam, .done = x_listo, .name = x_nombre, .description = x_desc,
};

static void medir(struct pantalla *p)
{
    if (medidas && !p->xdg) {
        p->xdg = zxdg_output_manager_v1_get_xdg_output(medidas, p->wl);
        zxdg_output_v1_add_listener(p->xdg, &de_xdg, p);
    }
}

static void global(void *d, struct wl_registry *r, uint32_t id, const char *i, uint32_t v)
{
    if (!strcmp(i, zkde_screencast_unstable_v1_interface.name) && v >= 2) {
        capturas = wl_registry_bind(r, id, &zkde_screencast_unstable_v1_interface, v < 4 ? v : 4);
    } else if (!strcmp(i, org_kde_kwin_fake_input_interface.name) && v >= 2) {
        entrada = wl_registry_bind(r, id, &org_kde_kwin_fake_input_interface, 2);
        org_kde_kwin_fake_input_authenticate(entrada, "L4T Display", "Pasar los toques de la Switch a su monitor");
    } else if (!strcmp(i, zxdg_output_manager_v1_interface.name) && v >= 2) {
        medidas = wl_registry_bind(r, id, &zxdg_output_manager_v1_interface, 2);
        for (struct pantalla *p = pantallas; p; p = p->sig)
            medir(p);
    } else if (!strcmp(i, wl_output_interface.name)) {
        struct pantalla *p = calloc(1, sizeof *p);
        p->id = id;
        p->wl = wl_registry_bind(r, id, &wl_output_interface, 1);
        p->sig = pantallas;
        pantallas = p;
        medir(p);
    }
}
static void global_fuera(void *d, struct wl_registry *r, uint32_t id)
{
    for (struct pantalla **p = &pantallas; *p; p = &(*p)->sig) {
        if ((*p)->id == id) {
            struct pantalla *fuera = *p;
            *p = fuera->sig;
            if (fuera->xdg)
                zxdg_output_v1_destroy(fuera->xdg);
            wl_output_destroy(fuera->wl);
            free(fuera);
            return;
        }
    }
}
static const struct wl_registry_listener registro = {global, global_fuera};

/* --- imagen --- */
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

/* --- toques --- */
static void toque(const char *linea)
{
    char que = linea[0];
    int x = 0, y = 0;
    if (!entrada)
        return;
    if (que == 'U') {
        if (!tocando)
            return;
        tocando = 0;
        org_kde_kwin_fake_input_touch_up(entrada, 0);
        org_kde_kwin_fake_input_touch_frame(entrada);
        return;
    }
    if ((que != 'D' && que != 'M') || sscanf(linea + 1, "%d %d", &x, &y) != 2 || (que == 'M') != tocando)
        return;
    struct pantalla *p = pantallas;
    while (p && strcmp(p->nombre, nuestra))
        p = p->sig;
    if (!p || p->ancho <= 0 || p->alto <= 0)
        return; /* sin nuestra pantalla no hay toque: nunca cae en otra */
    x = x < 0 ? 0 : x > 65535 ? 65535 : x;
    y = y < 0 ? 0 : y > 65535 ? 65535 : y;
    wl_fixed_t fx = wl_fixed_from_double(p->x + x / 65536.0 * p->ancho);
    wl_fixed_t fy = wl_fixed_from_double(p->y + y / 65536.0 * p->alto);
    if (que == 'D')
        org_kde_kwin_fake_input_touch_down(entrada, 0, fx, fy);
    else
        org_kde_kwin_fake_input_touch_motion(entrada, 0, fx, fy);
    org_kde_kwin_fake_input_touch_frame(entrada);
    tocando = 1;
}

static int leer_toques(void)
{
    static char b[4096];
    static size_t n;
    ssize_t r = read(0, b + n, sizeof b - 1 - n);
    if (r <= 0)
        return 0;
    n += r;
    b[n] = 0;
    char *inicio = b, *fin;
    while ((fin = strchr(inicio, '\n'))) {
        *fin = 0;
        toque(inicio);
        inicio = fin + 1;
    }
    n = strlen(inicio);
    memmove(b, inicio, n);
    if (n == sizeof b - 1)
        n = 0;
    return 1;
}

int main(int argc, char **argv)
{
    if (argc != 4 || atoi(argv[2]) <= 0 || atoi(argv[3]) <= 0) {
        fprintf(stderr, "Uso: %s NOMBRE ANCHO ALTO\n", argv[0]);
        return 2;
    }
    prctl(PR_SET_PDEATHSIG, SIGTERM); /* si la app muere, el monitor también */
    snprintf(nuestra, sizeof nuestra, "Virtual-%s", argv[1]); /* así lo nombra KWin */

    struct wl_display *d = wl_display_connect(NULL);
    if (!d) {
        puts("SIN_WAYLAND");
        return 1;
    }
    wl_registry_add_listener(wl_display_get_registry(d), &registro, NULL);
    wl_display_roundtrip(d);
    if (!entrada)
        puts("SIN_TOUCH");
#ifndef SOLO_TOQUES /* para probar los toques donde KWin no puede capturar */
    if (!capturas) {
        puts("SIN_PERMISO");
        return 1;
    }
    struct zkde_screencast_stream_unstable_v1 *s = zkde_screencast_unstable_v1_stream_virtual_output(
        capturas, argv[1], atoi(argv[2]), atoi(argv[3]), wl_fixed_from_int(1),
        ZKDE_SCREENCAST_UNSTABLE_V1_POINTER_EMBEDDED);
    zkde_screencast_stream_unstable_v1_add_listener(s, &eventos, NULL);
#endif

    struct pollfd p[2] = {{wl_display_get_fd(d), POLLIN, 0}, {0, POLLIN, 0}};
    while (salida < 0) {
        while (wl_display_prepare_read(d) != 0)
            wl_display_dispatch_pending(d);
        wl_display_flush(d);
        if (salida >= 0 || (poll(p, 2, -1) < 0 && errno != EINTR)) {
            wl_display_cancel_read(d);
            break;
        }
        if (p[0].revents)
            wl_display_read_events(d);
        else
            wl_display_cancel_read(d);
        if (wl_display_dispatch_pending(d) < 0)
            break;
        if (p[1].revents && !leer_toques())
            p[1].fd = -1; /* se cerró stdin: seguimos solo con la imagen */
    }
    return salida < 0 ? 1 : salida;
}

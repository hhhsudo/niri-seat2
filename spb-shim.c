/* LD_PRELOAD shim that lets KWin run nested inside niri.
 * KWin requires wp_single_pixel_buffer_manager_v1 from its host, and niri does not have it
 * (https://github.com/niri-wm/niri/issues/619). The shim announces the protocol itself
 * and hands out a 1x1 wl_shm buffer in place of the single-pixel buffer.
 * Once niri supports the protocol, this file can go.
 *
 * Build: gcc -shared -fPIC -O2 -Wall -o spb-shim.so spb-shim.c
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>

#define FAKE_NAME 0xfffffff0u
#define SPB "wp_single_pixel_buffer_manager_v1"

static uint32_t shm_name;
static struct wl_proxy *manager; /* really a wl_shm */
static const struct wl_registry_listener *orig;

/* KWin's child processes do not need the shim. */
__attribute__((constructor)) static void init(void) { unsetenv("LD_PRELOAD"); }

static void on_global(void *data, struct wl_registry *reg, uint32_t name,
                      const char *iface, uint32_t version)
{
    orig->global(data, reg, name, iface, version);
    if (!shm_name && !strcmp(iface, "wl_shm")) {
        shm_name = name;
        orig->global(data, reg, FAKE_NAME, SPB, 1);
    }
}

static void on_remove(void *data, struct wl_registry *reg, uint32_t name)
{
    if (orig->global_remove)
        orig->global_remove(data, reg, name);
}

static const struct wl_registry_listener wrapped = { on_global, on_remove };

int wl_proxy_add_listener(struct wl_proxy *proxy, void (**impl)(void), void *data)
{
    static int (*real)(struct wl_proxy *, void (**)(void), void *);
    if (!real)
        real = dlsym(RTLD_NEXT, "wl_proxy_add_listener");
    /* The first registry in the process belongs to KWin's windowed backend. */
    if (!orig && !strcmp(wl_proxy_get_class(proxy), "wl_registry")) {
        orig = (const struct wl_registry_listener *)impl;
        impl = (void (**)(void))&wrapped;
    }
    return real(proxy, impl, data);
}

static struct wl_proxy *make_pixel(uint32_t r, uint32_t g, uint32_t b, uint32_t a)
{
    int fd = memfd_create("spb", MFD_CLOEXEC);
    uint32_t px = (a >> 24) << 24 | (r >> 24) << 16 | (g >> 24) << 8 | b >> 24;
    if (fd < 0 || write(fd, &px, 4) != 4)
        abort();
    struct wl_shm_pool *pool = wl_shm_create_pool((struct wl_shm *)manager, fd, 4);
    struct wl_buffer *buf = wl_shm_pool_create_buffer(pool, 0, 1, 1, 4, WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
    return (struct wl_proxy *)buf;
}

struct wl_proxy *wl_proxy_marshal_flags(struct wl_proxy *proxy, uint32_t opcode,
                                        const struct wl_interface *iface,
                                        uint32_t version, uint32_t flags, ...)
{
    union wl_argument args[20];
    int n = 0;
    va_list ap;
    va_start(ap, flags);

    /* Manager requests: 0 = destroy, 1 = create_u32_rgba_buffer.
     * wl_shm.create_pool (our own call in make_pixel) differs by interface. */
    if (manager && proxy == manager && iface != &wl_shm_pool_interface) {
        struct wl_proxy *res = NULL;
        if (opcode == 1) {
            (void)va_arg(ap, void *); /* new_id */
            uint32_t r = va_arg(ap, uint32_t), g = va_arg(ap, uint32_t);
            uint32_t b = va_arg(ap, uint32_t), a = va_arg(ap, uint32_t);
            res = make_pixel(r, g, b, a);
        } else {
            manager = NULL;
            wl_proxy_destroy(proxy);
        }
        va_end(ap);
        return res;
    }

    const char *sig = wl_proxy_get_interface(proxy)->methods[opcode].signature;
    for (; *sig; sig++) {
        switch (*sig) {
        case 'i': args[n++].i = va_arg(ap, int32_t); break;
        case 'u': args[n++].u = va_arg(ap, uint32_t); break;
        case 'f': args[n++].f = va_arg(ap, wl_fixed_t); break;
        case 's': args[n++].s = va_arg(ap, const char *); break;
        case 'o': args[n++].o = va_arg(ap, struct wl_object *); break;
        case 'n': args[n++].o = va_arg(ap, struct wl_object *); break;
        case 'a': args[n++].a = va_arg(ap, struct wl_array *); break;
        case 'h': args[n++].h = va_arg(ap, int32_t); break;
        }
    }
    va_end(ap);

    if (iface && !strcmp(iface->name, SPB) && args[0].u == FAKE_NAME) {
        args[0].u = shm_name;
        args[1].s = "wl_shm";
        args[2].u = 1;
        manager = wl_proxy_marshal_array_flags(proxy, opcode, &wl_shm_interface, 1, flags, args);
        return manager;
    }
    return wl_proxy_marshal_array_flags(proxy, opcode, iface, version, flags, args);
}

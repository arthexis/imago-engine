/* Optional Genesis-only SDL2 native foreground/controller power policy.
 * Built separately and loaded only into the pinned TV frontend by its launcher.
 * No synthetic input, global display settings, runtime shell, or new service.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>

enum {
    INIT_VIDEO=0x20, INIT_JOYSTICK=0x200, INIT_CONTROLLER=0x2000,
    WINDOW_SHOWN=0x04, WINDOW_HIDDEN=0x08, WINDOW_MINIMIZED=0x40,
    WINDOW_INPUT_FOCUS=0x200, MAX_PADS=16
};
typedef struct SDL_Window SDL_Window;
static void (*real_pump)(void), (*real_quit)(void);
static void (*real_quit_sub)(uint32_t);
static void (*real_destroy)(SDL_Window *);
static uint32_t (*was_init)(uint32_t), (*window_flags)(SDL_Window *);
static SDL_Window *(*focused)(void);
static int (*device_count)(void), (*is_controller)(int), (*is_virtual)(int);
static void (*inhibit)(void), (*release)(void);
static bool loaded, held;

static void resolve(void)
{
    if (loaded) return;
    loaded=true;
    real_pump=dlsym(RTLD_NEXT,"SDL_PumpEvents");
    real_quit=dlsym(RTLD_NEXT,"SDL_Quit");
    real_quit_sub=dlsym(RTLD_NEXT,"SDL_QuitSubSystem");
    real_destroy=dlsym(RTLD_NEXT,"SDL_DestroyWindow");
    was_init=dlsym(RTLD_NEXT,"SDL_WasInit");
    window_flags=dlsym(RTLD_NEXT,"SDL_GetWindowFlags");
    focused=dlsym(RTLD_NEXT,"SDL_GetKeyboardFocus");
    device_count=dlsym(RTLD_NEXT,"SDL_NumJoysticks");
    is_controller=dlsym(RTLD_NEXT,"SDL_IsGameController");
    is_virtual=dlsym(RTLD_NEXT,"SDL_JoystickIsVirtual");
    inhibit=dlsym(RTLD_NEXT,"SDL_DisableScreenSaver");
    release=dlsym(RTLD_NEXT,"SDL_EnableScreenSaver");
}

static bool eligible(void)
{
    if (!was_init || !window_flags || !focused || !device_count ||
        !is_controller || !is_virtual || !inhibit || !release) return false;
    if ((was_init(INIT_VIDEO|INIT_JOYSTICK)&(INIT_VIDEO|INIT_JOYSTICK)) !=
        (INIT_VIDEO|INIT_JOYSTICK)) return false;
    SDL_Window *win=focused();
    if (!win) return false;
    uint32_t f=window_flags(win);
    if ((f&(WINDOW_SHOWN|WINDOW_INPUT_FOCUS))!=(WINDOW_SHOWN|WINDOW_INPUT_FOCUS) ||
        f&(WINDOW_HIDDEN|WINDOW_MINIMIZED)) return false;
    int count=device_count();
    if (count<1 || count>MAX_PADS) return false;
    for (int i=0;i<count;i++)
        if (is_controller(i) && !is_virtual(i)) return true;
    return false;
}

static void set_hold(bool desired)
{
    if (held==desired) return;
    held=desired;
    if (held) inhibit();
    else release();
}

/* The pinned frontend calls this main-thread SDL API to refresh both window
 * focus and controller enumeration; don't poll from another thread. */
void SDL_PumpEvents(void)
{
    resolve();
    if (!real_pump) return;
    real_pump();
    set_hold(eligible());
}

void SDL_DestroyWindow(SDL_Window *win)
{
    resolve();
    if (held && focused && focused()==win) set_hold(false);
    if (real_destroy) real_destroy(win);
}

void SDL_QuitSubSystem(uint32_t components)
{
    resolve();
    if (components&(INIT_VIDEO|INIT_JOYSTICK|INIT_CONTROLLER)) set_hold(false);
    if (real_quit_sub) real_quit_sub(components);
}

void SDL_Quit(void)
{
    resolve();
    set_hold(false);
    if (real_quit) real_quit();
}

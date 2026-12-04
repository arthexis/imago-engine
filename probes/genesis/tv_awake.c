/* Optional Genesis-only SDL2 native foreground/controller power policy.
 * Built separately and loaded only into the pinned TV frontend by its launcher.
 * No synthetic input, global display settings, runtime shell, or new service.
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>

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
static int (*device_count)(void), (*is_controller)(int), (*is_virtual)(int), (*saver_enabled)(void);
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
    saver_enabled=dlsym(RTLD_NEXT,"SDL_IsScreenSaverEnabled");
}

/* Status is scoped to the private run directory supplied by the launcher.
 * Only transitions are written; diagnostic errors never change the policy. */
static void report(const char *state)
{
    static const char *last;
    const char *dst=getenv("IMAGO_TV_AWAKE_STATUS");
    if (!dst || dst[0]!='/' || (last && !strcmp(last,state))) return;
    char tmp[4096];
    int n=snprintf(tmp,sizeof tmp,"%s.tmp",dst);
    if (n<1 || (size_t)n>=sizeof tmp) return;
    int fd=open(tmp,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
    if (fd<0) return;
    size_t len=strlen(state);
    bool ok=write(fd,state,len)==(ssize_t)len;
    if (close(fd)!=0) ok=false;
    if (ok && rename(tmp,dst)==0) last=state;
    else unlink(tmp);
}

static const char *blocked_reason(void)
{
    if (!was_init || !window_flags || !focused || !device_count ||
        !is_controller || !is_virtual || !inhibit || !release) return "api-unavailable\n";
    if ((was_init(INIT_VIDEO|INIT_JOYSTICK)&(INIT_VIDEO|INIT_JOYSTICK)) !=
        (INIT_VIDEO|INIT_JOYSTICK)) return "subsystem-not-ready\n";
    SDL_Window *win=focused();
    if (!win) return "not-focused\n";
    uint32_t f=window_flags(win);
    if ((f&(WINDOW_SHOWN|WINDOW_INPUT_FOCUS))!=(WINDOW_SHOWN|WINDOW_INPUT_FOCUS) ||
        f&(WINDOW_HIDDEN|WINDOW_MINIMIZED)) return "not-focused\n";
    int count=device_count();
    if (count<1 || count>MAX_PADS) return "no-physical-pad\n";
    for (int i=0;i<count;i++)
        if (is_controller(i) && !is_virtual(i)) return NULL;
    return "no-physical-pad\n";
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
    const char *reason=blocked_reason();
    set_hold(reason==NULL);
    report(reason ? reason : saver_enabled && saver_enabled() ? "hold-mismatch\n" : "hold-requested\n");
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

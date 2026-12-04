/* The fake native library implements the same exported SDL2 ABI. The test
 * calls the real preloader hook through normal dynamic symbol resolution. */
#include <stdbool.h>
#include <stdint.h>
#ifdef FAKE_SDL
typedef struct SDL_Window {int value;} SDL_Window;
static SDL_Window w;
static uint32_t flags=0x204, initialized=0x220;
static int count, disabled, enabled, pumped;
static bool focus=true, virtual_pad, mapped=true;
void test_state(uint32_t f,uint32_t init,int n,bool is_real_focus,bool virtual,bool pad)
{flags=f;initialized=init;count=n;focus=is_real_focus;virtual_pad=virtual;mapped=pad;}
int test_count(int i){return i==0?disabled:i==1?enabled:pumped;}
SDL_Window *SDL_GetKeyboardFocus(void){return focus?&w:0;}
uint32_t SDL_GetWindowFlags(SDL_Window *p){return p==&w?flags:0;}
uint32_t SDL_WasInit(uint32_t fn){return initialized&fn;}
int SDL_NumJoysticks(void){return count;}
int SDL_IsGameController(int i){return i==0&&mapped;}
int SDL_JoystickIsVirtual(int i){return i==0&&virtual_pad;}
void SDL_PumpEvents(void){pumped++;}
void SDL_DisableScreenSaver(void){disabled++;}
void SDL_EnableScreenSaver(void){enabled++;}
void SDL_DestroyWindow(SDL_Window *p){if(p==&w)focus=false;}
void SDL_QuitSubSystem(uint32_t fn){initialized&=~fn;}
void SDL_Quit(void){initialized=0;}
#else
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct SDL_Window SDL_Window;
void test_state(uint32_t,uint32_t,int,bool,bool,bool);
int test_count(int);
SDL_Window *SDL_GetKeyboardFocus(void);
void SDL_PumpEvents(void),SDL_Quit(void),SDL_QuitSubSystem(uint32_t);
void SDL_DestroyWindow(SDL_Window*);
static void counters(int off,int on)
{assert(test_count(0)==off && test_count(1)==on);}
static void status_is(const char *want)
{
    const char *path=getenv("IMAGO_TV_AWAKE_STATUS");
    if (!path) return;
    char line[64];
    FILE *f=fopen(path,"r");assert(f);
    assert(fgets(line,sizeof line,f));fclose(f);
    assert(strcmp(line,want)==0);
}
int main(void)
{
    SDL_PumpEvents();counters(0,0);status_is("no-physical-pad\n"); /* no controller */
    test_state(0x204,0x220,1,true,true,true);SDL_PumpEvents();counters(0,0); /* virtual only */
    test_state(0x204,0x220,1,true,false,false);SDL_PumpEvents();counters(0,0); /* not mapped */
    test_state(0x204,0x220,1,true,false,true);SDL_PumpEvents();counters(1,0);status_is("hold-requested\n");
    for(int i=0;i<240;i++){SDL_PumpEvents();}counters(1,0); /* stationary */
    test_state(0x204,0x220,1,false,false,true);SDL_PumpEvents();counters(1,1);status_is("not-focused\n"); /* lost focus */
    test_state(0x244,0x220,1,true,false,true);SDL_PumpEvents();counters(1,1); /* minimized */
    test_state(0x204,0x220,1,true,false,true);SDL_PumpEvents();counters(2,1);
    test_state(0x204,0x220,0,true,false,true);SDL_PumpEvents();counters(2,2); /* disconnected */
    test_state(0x204,0x220,1,true,false,true);SDL_PumpEvents();counters(3,2);
    SDL_DestroyWindow(SDL_GetKeyboardFocus());counters(3,3);
    test_state(0x204,0x220,1,true,false,true);SDL_PumpEvents();counters(4,3);
    SDL_QuitSubSystem(0x20);counters(4,4); /* video shutdown */
    test_state(0x204,0x220,1,true,false,true);SDL_PumpEvents();counters(5,4);
    SDL_Quit();counters(5,5);
    assert(test_count(2)>240);
}
#endif

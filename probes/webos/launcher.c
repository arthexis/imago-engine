/* Private native target probe, not a network relay. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifndef HOLD_MS
#define HOLD_MS 12000
#endif
#ifndef WAIT_MS
#define WAIT_MS 20000
#endif
extern char **environ;
static volatile sig_atomic_t stopping;
static void stop(int signal) { (void)signal; stopping=1; }
static void die(const char *what) { perror(what); exit(1); }
static void path(char *out,const char *a,const char *b) {
    int n=snprintf(out,PATH_MAX,"%s/%s",a,b);
    if(n<0||n>=PATH_MAX||strchr(out,'"')||strchr(out,'\n')) {errno=EINVAL;die("path");}
}
static void directory(const char *p) {
    if(mkdir(p,0700)<0 && errno!=EEXIST)die(p);
    struct stat st;
    if(lstat(p,&st)<0||!S_ISDIR(st.st_mode)||st.st_uid!=getuid()||(st.st_mode&0077)){
        errno=EACCES;die(p);
    }
}
static long long now(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)<0)die("clock");
    return (long long)t.tv_sec*1000+t.tv_nsec/1000000;
}
static void pause_tick(void) {struct timespec t={0,50000000};nanosleep(&t,NULL);}
static int publish(const char *mailbox,const char *record) {
    char tmp[PATH_MAX],dst[PATH_MAX];
    path(tmp,mailbox,"command.XXXXXX");path(dst,mailbox,"command");
    int fd=mkstemp(tmp); if(fd<0)return -1;
    FILE *f=fdopen(fd,"wb");if(!f){close(fd);unlink(tmp);return -1;}
    int ok=fputs(record,f)>=0 && fflush(f)==0 && fsync(fd)==0;
    if(fclose(f)!=0)ok=0;
    if(ok && rename(tmp,dst)==0)return 0;
    unlink(tmp);return -1;
}
static int ack(const char *mailbox,const char *expected) {
    char p[PATH_MAX],buf[65];path(p,mailbox,"ack");
    int fd=open(p,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)return 0;
    struct stat st;
    if(fstat(fd,&st)<0||!S_ISREG(st.st_mode)){close(fd);return 0;}
    ssize_t n=read(fd,buf,sizeof buf);close(fd);
    return n==(ssize_t)strlen(expected)&&memcmp(buf,expected,(size_t)n)==0;
}
static int alive(pid_t child,int *status) {
    pid_t p=waitpid(child,status,WNOHANG);
    if(p<0&&errno==EINTR)return 1;
    return p==0;
}
static int wait_ack(pid_t child,int *status,const char *mailbox,const char *expected) {
    long long until=now()+WAIT_MS;
    while(!stopping&&now()<until){
        if(!alive(child,status))return -2;
        if(ack(mailbox,expected)){fprintf(stderr,"IMAGO TARGET ACK %s",expected);return 0;}
        pause_tick();
    }
    return -1;
}
static int hold(pid_t child,int *status) {
    long long until=now()+HOLD_MS;
    while(!stopping&&now()<until){
        if(!alive(child,status))return -2;
        pause_tick();
    }
    return stopping?-1:0;
}
int main(void) {
    umask(077);
    char app[PATH_MAX],root[PATH_MAX],run[PATH_MAX],saves[PATH_MAX],system[PATH_MAX],
         states[PATH_MAX],cfg[PATH_MAX],core[PATH_MAX],frontend[PATH_MAX],
         content[PATH_MAX],lib[PATH_MAX],mailbox[PATH_MAX],receipt[PATH_MAX];
    ssize_t n=readlink("/proc/self/exe",app,sizeof app-1);
    if(n<1||n>=PATH_MAX-1)die("app");
    app[n]=0;char *slash=strrchr(app,'/');if(!slash)die("app");*slash=0;
    const char *home=access("/media/internal",W_OK)==0?"/media/internal":getenv("HOME");
    if(!home||home[0]!='/'){errno=EINVAL;die("home");}
    path(root,home,".imago-p0-target");directory(root);
    /* Fresh per launch; no stale acknowledgement or other game's saves. */
    path(run,root,"run-XXXXXX");if(!mkdtemp(run))die("run");
    path(saves,run,"saves");directory(saves);path(system,run,"system");directory(system);
    path(states,run,"states");directory(states);
    path(cfg,run,"retroarch.cfg");path(core,app,"cores/mkxp-z_libretro.so");
    path(frontend,app,"retroarch");path(content,app,"Imago-Mailbox-Probe.mkxpz");
    path(lib,app,"lib");path(mailbox,saves,"mkxp-z/Saves/Imago Mailbox Probe-/ImagoMailbox");
    path(receipt,run,"receipt.txt");
    FILE *f=fopen(cfg,"wx");if(!f)die("config");
    if(fprintf(f,"system_directory = \"%s\"\nsavefile_directory = \"%s\"\nsavestate_directory = \"%s\"\nvideo_driver = \"gl\"\nvideo_fullscreen = \"true\"\nvideo_smooth = \"false\"\naudio_enable = \"false\"\nconfig_save_on_exit = \"false\"\nsort_savefiles_enable = \"false\"\nsort_savefiles_by_content_enable = \"false\"\nsavefiles_in_content_dir = \"false\"\nsavestates_in_content_dir = \"false\"\nsavestate_auto_load = \"false\"\nsavestate_auto_save = \"false\"\n",system,saves,states)<0||fclose(f)!=0)die("config");
    if(setenv("LD_LIBRARY_PATH",lib,1)<0||chdir(app)<0)die("environment");
    unsetenv("AEON_VOICE_FD");
    signal(SIGTERM,stop);signal(SIGINT,stop);
    char *const argv[]={frontend,"--config",cfg,"-L",core,content,NULL};
    pid_t child;int error=posix_spawn(&child,frontend,NULL,NULL,argv,environ);
    if(error){errno=error;die("spawn");}
    int status=0,rc=wait_ack(child,&status,mailbox,"IMAGO1 0 closed ready\n");
    if(!rc)rc=hold(child,&status);
    if(!rc&&publish(mailbox,"IMAGO1 1 open\n")<0)rc=-1;
    if(!rc)rc=wait_ack(child,&status,mailbox,"IMAGO1 1 open applied\n");
    if(!rc)rc=hold(child,&status);
    if(!rc&&publish(mailbox,"IMAGO1 2 closed\n")<0)rc=-1;
    if(!rc)rc=wait_ack(child,&status,mailbox,"IMAGO1 2 closed applied\n");
    int passed=rc==0;
    f=fopen(receipt,"wx");if(f){fprintf(f,"IMAGO_TARGET %s\n",passed?"PASS":"FAIL");fclose(f);}
    fprintf(stderr,"IMAGO_TARGET %s\n",passed?"PASS":"FAIL");
    if(passed)rc=hold(child,&status);
    if(rc!=-2&&alive(child,&status)){
        kill(child,SIGTERM);long long until=now()+3000;
        while(now()<until&&alive(child,&status))pause_tick();
        if(alive(child,&status)){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}}
    }
    return passed?0:1;
}

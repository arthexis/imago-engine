/* P0: loopback-only, per-launch capability, one fixed game and mailbox.
 * Reuse the proven native launcher helpers, never the scripted main.
 */
#define main imago_scripted_probe_main
#include "../webos/launcher.c"
#undef main
#include <arpa/inet.h>
#include <poll.h>
#include <sys/socket.h>
#include <netinet/in.h>

#ifndef RELAY_PORT
#define RELAY_PORT 37843
#endif
#ifndef LEASE_MS
#define LEASE_MS 300000
#endif
#define KEY_SIZE 32

static int random_key(char key[KEY_SIZE+1]) {
    unsigned char data[16];size_t used=0;
    int fd=open("/dev/urandom",O_RDONLY|O_CLOEXEC);if(fd<0)return -1;
    while(used<sizeof data){
        ssize_t n=read(fd,data+used,sizeof data-used);
        if(n<0&&errno==EINTR)continue;
        if(n<=0){close(fd);return -1;}used+=(size_t)n;
    }
    close(fd);
    for(size_t i=0;i<sizeof data;i++)snprintf(key+2*i,3,"%02x",data[i]);
    return 0;
}
static int equal_key(const char *a,const char *b) {
    unsigned diff=0;
    for(int i=0;i<KEY_SIZE;i++)diff|=(unsigned char)a[i]^(unsigned char)b[i];
    return diff==0;
}
static int listen_local(void) {
    int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)return -1;
    struct sockaddr_in addr={0};addr.sin_family=AF_INET;
    addr.sin_port=htons(RELAY_PORT);addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
    if(fcntl(fd,F_SETFD,FD_CLOEXEC)<0||bind(fd,(struct sockaddr*)&addr,sizeof addr)<0||listen(fd,4)<0){
        close(fd);return -1;
    }
    return fd;
}
/* Read at most 95 bytes, one complete request per connection, 1s hard budget.
 * No key, payload, or remote-supplied strings are written to logs.
 */
static int request(int fd,char buf[96]) {
    long long until=now()+1000;size_t n=0;
    while(n<95&&!stopping&&now()<until){
        struct pollfd p={fd,POLLIN,0};
        int timeout=(int)(until-now());if(timeout<=0)break;
        int r=poll(&p,1,timeout);if(r<0&&errno==EINTR)continue;if(r<=0)return 0;
        ssize_t k=recv(fd,buf+n,95-n,MSG_DONTWAIT);
        if(k<0&&(errno==EINTR||errno==EAGAIN))continue;
        if(k<=0)return 0;
        size_t end=n+(size_t)k;
        for(;n<end;n++){
            unsigned char c=(unsigned char)buf[n];
            if(c=='\n'){
                if(n+1!=end)return 0;
                buf[n]=0;return 1;
            }
            if(c<32||c>126)return 0;
        }
    }
    return 0;
}
static void reply(int fd,const char *message) {
    /* Small bounded reply; failure leaves the next STATUS as reconciliation. */
    (void)send(fd,message,strlen(message),MSG_NOSIGNAL|MSG_DONTWAIT);
}
static int parse_cast(const char *s,unsigned *rev,char door[7]) {
    if(strncmp(s,"CAST ",5))return 0;
    const char *n=s+5;
    if(*n<'0'||*n>'9')return 0;
    unsigned v=0;int digits=0;
    while(*n>='0'&&*n<='9'){
        if(++digits>9)return 0;
        v=v*10+(unsigned)(*n++-'0');
    }
    if(digits>1&&s[5]=='0')return 0;
    if(*n++!=' ')return 0;
    if(strcmp(n,"open")&&strcmp(n,"closed"))return 0;
    *rev=v;strcpy(door,n);return 1;
}
static int serve(int listener,pid_t child,int *status,const char *mailbox,const char *key) {
    unsigned revision=0;char door[7]="closed";unsigned failures=0;
    long long until=now()+LEASE_MS;
    while(!stopping&&now()<until){
        if(!alive(child,status))return -2;
        struct pollfd p={listener,POLLIN,0};
        int k=poll(&p,1,100);
        if(k<0&&errno==EINTR)continue;
        if(k<0)return -1;
        if(!k)continue;
        int fd=accept(listener,NULL,NULL);if(fd<0)continue;
        (void)fcntl(fd,F_SETFD,FD_CLOEXEC);
        char buf[96],out[96],desired[7];unsigned expected;
        if(!request(fd,buf)||strlen(buf)<40||strncmp(buf,"IMAGO1 ",7)||
           buf[39]!=' '||!equal_key(buf+7,key)){
            reply(fd,"IMAGO1 ERROR auth\n");close(fd);
            if(++failures>=8)return -1;
            continue;
        }
        const char *command=buf+40;
        if(!strcmp(command,"STATUS")){
            snprintf(out,sizeof out,"IMAGO1 %u %s ready\n",revision,door);reply(fd,out);
        }else if(!parse_cast(command,&expected,desired)){
            reply(fd,"IMAGO1 ERROR invalid\n");
        }else if(expected!=revision||revision>=999999999u){
            snprintf(out,sizeof out,"IMAGO1 %u %s stale\n",revision,door);reply(fd,out);
        }else{
            char record[64];
            snprintf(record,sizeof record,"IMAGO1 %u %s\n",revision+1,desired);
            snprintf(out,sizeof out,"IMAGO1 %u %s applied\n",revision+1,desired);
            if(publish(mailbox,record)<0){
                reply(fd,"IMAGO1 ERROR publish\n");close(fd);return -1;
            }
            int result=wait_ack(child,status,mailbox,out);
            if(result){
                reply(fd,"IMAGO1 ERROR uncertain\n");close(fd);return result;
            }
            revision++;strcpy(door,desired);reply(fd,out);
        }
        memset(buf,0,sizeof buf);close(fd);
    }
    return 0;
}
int main(void) {
    umask(077);
    char app[PATH_MAX],root[PATH_MAX],run[PATH_MAX],saves[PATH_MAX],system[PATH_MAX],
         states[PATH_MAX],cfg[PATH_MAX],core[PATH_MAX],frontend[PATH_MAX],content[PATH_MAX],
         lib[PATH_MAX],mailbox[PATH_MAX],part[PATH_MAX],part2[PATH_MAX],pairfile[PATH_MAX];
    char key[KEY_SIZE+1];
    ssize_t n=readlink("/proc/self/exe",app,sizeof app-1);
    if(n<1||n>=PATH_MAX-1)die("app");
    app[n]=0;char *slash=strrchr(app,'/');if(!slash)die("app");*slash=0;
#ifdef IMAGO_RELAY_HOST_TEST
    const char *home=getenv("HOME");
#else
    const char *home=access("/media/internal",W_OK)==0?"/media/internal":getenv("HOME");
#endif
    if(!home||home[0]!='/'){errno=EINVAL;die("home");}
    path(root,home,".imago-p0-relay");directory(root);
    path(run,root,"run-XXXXXX");if(!mkdtemp(run))die("run");
    path(saves,run,"saves");directory(saves);path(system,run,"system");directory(system);
    path(states,run,"states");directory(states);
    path(part,saves,"mkxp-z");directory(part);path(part2,part,"Saves");directory(part2);
    path(part,part2,"Imago Mailbox Probe-");directory(part);path(mailbox,part,"ImagoMailbox");directory(mailbox);
    if(random_key(key)<0)die("random");
    path(pairfile,mailbox,"pair");
    FILE *f=fopen(pairfile,"wx");if(!f)die("pair");
    if(fprintf(f,"%s\n",key)<0||fclose(f)!=0)die("pair");
    path(cfg,run,"retroarch.cfg");path(core,app,"cores/mkxp-z_libretro.so");
    path(frontend,app,"retroarch");path(content,app,"Imago-Mailbox-Probe.mkxpz");path(lib,app,"lib");
    f=fopen(cfg,"wx");if(!f)die("config");
    if(fprintf(f,"system_directory = \"%s\"\nsavefile_directory = \"%s\"\nsavestate_directory = \"%s\"\nvideo_driver = \"gl\"\nvideo_fullscreen = \"true\"\nvideo_smooth = \"false\"\naudio_enable = \"false\"\nconfig_save_on_exit = \"false\"\nsort_savefiles_enable = \"false\"\nsort_savefiles_by_content_enable = \"false\"\nsavefiles_in_content_dir = \"false\"\nsavestates_in_content_dir = \"false\"\nsavestate_auto_load = \"false\"\nsavestate_auto_save = \"false\"\n",system,saves,states)<0||fclose(f)!=0)die("config");
    int listener=listen_local();if(listener<0){unlink(pairfile);die("loopback relay");}
    if(setenv("LD_LIBRARY_PATH",lib,1)<0||chdir(app)<0)die("environment");
    unsetenv("AEON_VOICE_FD");
    signal(SIGTERM,stop);signal(SIGINT,stop);
    char *const argv[]={frontend,"--config",cfg,"-L",core,content,NULL};
    pid_t child;int error=posix_spawn(&child,frontend,NULL,NULL,argv,environ);
    if(error){unlink(pairfile);close(listener);errno=error;die("spawn");}
    int status=0,rc=wait_ack(child,&status,mailbox,"IMAGO1 0 closed ready\n");
    if(!rc)rc=serve(listener,child,&status,mailbox,key);
    close(listener);unlink(pairfile);memset(key,0,sizeof key);
    if(rc!=-2&&alive(child,&status)){
        kill(child,SIGTERM);long long until=now()+3000;
        while(now()<until&&alive(child,&status))pause_tick();
        if(alive(child,&status)){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}}
    }
    return rc<0&&rc!=-2?1:0;
}

/* SPDX-License-Identifier: GPL-2.0-only
 * Single approved lab launch. No automatic reconnect or action replay.
 */
#define main imago_scripted_probe_main
#include "../webos/launcher.c"
#undef main
#include "mongoose.h"

struct session {
    struct mg_connection *conn;
    struct mg_str ca;
    const char *name,*mailbox,*ident;
    unsigned sequence,lab_sequence,lab_ack;
    int approved,inflight,closed,failed;
    long long activity,deadline;
};
static int config_text(const char *p,char *out,size_t size){
    FILE *f=fopen(p,"rb");if(!f)return 0;
    size_t n=fread(out,1,size,f);int ok=!ferror(f)&&feof(f)&&n>1&&n<size&&out[n-1]=='\n';
    fclose(f);if(!ok)return 0;out[n-1]=0;
    for(size_t i=0;i<n-1;i++)if((unsigned char)out[i]<=32||(unsigned char)out[i]>=127)return 0;
    return 1;
}
static int write_record(const char *mailbox,const char *file,const char *data,size_t n){
    char tmp[PATH_MAX],dst[PATH_MAX];
    path(tmp,mailbox,"record.XXXXXX");path(dst,mailbox,file);
    int fd=mkstemp(tmp);if(fd<0)return -1;
    FILE *f=fdopen(fd,"wb");if(!f){close(fd);unlink(tmp);return -1;}
    int ok=fwrite(data,1,n,f)==n&&fflush(f)==0&&fsync(fd)==0;
    if(fclose(f)!=0)ok=0;
    if(ok&&rename(tmp,dst)==0)return 0;
    unlink(tmp);return -1;
}
static int read_record(const char *mailbox,const char *file,char *buf,size_t cap){
    char p[PATH_MAX];path(p,mailbox,file);
    int fd=open(p,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)return 0;
    struct stat st;
    if(fstat(fd,&st)<0||!S_ISREG(st.st_mode)||st.st_size<=0||st.st_size>=cap){close(fd);return 0;}
    ssize_t n=read(fd,buf,cap);close(fd);
    if(n<=0||n>=cap||buf[n-1]!='\n'||memchr(buf,0,n))return 0;
    buf[n]=0;return (int)n;
}
static void reject(struct mg_connection *c,struct session *s){s->failed=1;c->is_closing=1;}
static void event(struct mg_connection *c,int ev,void *data){
    struct session *s=c->fn_data;
    if(ev==MG_EV_CONNECT){
        struct mg_tls_opts opts={.ca=s->ca,.name=mg_str(s->name)};
        mg_tls_init(c,&opts);
    }else if(ev==MG_EV_WS_OPEN){
        s->activity=now();s->deadline=now()+125000;
        mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGOC-TV HELLO %s",s->ident);
    }else if(ev==MG_EV_WS_CTL){s->activity=now();}
    else if(ev==MG_EV_WS_MSG){
        struct mg_ws_message *m=data;char b[8193],expected[96];
        if((m->flags&15)!=WEBSOCKET_OP_TEXT||!m->data.len||m->data.len>=sizeof b||
            memchr(m->data.buf,0,m->data.len)){reject(c,s);return;}
        memcpy(b,m->data.buf,m->data.len);b[m->data.len]=0;s->activity=now();
        if(!s->approved){
            snprintf(expected,sizeof expected,"IMAGOC-TV READY %s",s->ident);
            if(strcmp(b,expected)||write_record(s->mailbox,"approved",s->ident,32)<0){reject(c,s);return;}
            s->approved=1;return;
        }
        if(!strncmp(b,"IMAGOC-TV INPUT ",16)){
            char ident[33],key[16],extra;unsigned seq,frames;
            if(sscanf(b,"IMAGOC-TV INPUT %32s %u %15s %u %c",ident,&seq,key,&frames,&extra)!=4||
               strcmp(ident,s->ident)||seq!=s->lab_sequence+1||s->lab_ack!=s->lab_sequence||
               frames<1||frames>30||
               (strcmp(key,"UP")&&strcmp(key,"DOWN")&&strcmp(key,"LEFT")&&strcmp(key,"RIGHT")&&
                strcmp(key,"X")&&strcmp(key,"Y")&&strcmp(key,"A")&&strcmp(key,"B")&&strcmp(key,"L3"))||
               b[m->data.len-1]!='\n'||write_record(s->mailbox,"lab-input",b,m->data.len)<0){
                reject(c,s);return;
            }
            s->lab_sequence=seq;return;
        }
        snprintf(expected,sizeof expected,"IMAGOC1 %s %u ",s->ident,s->sequence);
        if(!s->inflight||strncmp(b,expected,strlen(expected))||b[m->data.len-1]!='\n'||
            write_record(s->mailbox,"response",b,m->data.len)<0){reject(c,s);return;}
        s->inflight=0;
    }else if(ev==MG_EV_ERROR){reject(c,s);}
    else if(ev==MG_EV_CLOSE){s->closed=1;s->conn=NULL;}
}
static int transport(pid_t child,int *status,const char *app,const char *mailbox,const char *ident){
    char p[PATH_MAX],url[256],name[256],b[321],id[33];unsigned seq;
    path(p,app,"relay.url");
    int ok=config_text(p,url,sizeof url)&&!strncmp(url,"wss://",6)&&!strcmp(mg_url_uri(url),"/imago/genesis");
    path(p,app,"relay.name");ok=ok&&config_text(p,name,sizeof name);
    path(p,app,"relay.ca.pem");struct mg_str ca=mg_file_read(&mg_fs_posix,p);
    ok=ok&&ca.buf&&ca.len&&ca.len<=65536;
    if(!ok){free((void*)ca.buf);return -1;}
    struct session s={.ca=ca,.name=name,.mailbox=mailbox,.ident=ident,.deadline=now()+10000};
    struct mg_mgr mgr;mg_log_set(MG_LL_NONE);mg_mgr_init(&mgr);
    s.conn=mg_ws_connect(&mgr,url,event,&s,NULL);
    if(!s.conn)s.failed=1;
    int exited=0;
    char last_power[32]="";
    long long next_power=0;
    while(!stopping){
        if(!alive(child,status)){exited=1;break;}
        long long t=now();
        if(s.conn&&((!s.approved&&t>=s.deadline)||(s.approved&&t-s.activity>=30000)))reject(s.conn,&s);
        if(s.conn&&s.approved&&!s.inflight&&!s.failed){
            int n=read_record(mailbox,"request",b,sizeof b);
            if(n&&sscanf(b,"IMAGOC1 %32s %6u ",id,&seq)==2&&!strcmp(id,ident)&&seq==s.sequence+1){
                mg_ws_send(s.conn,b,n,WEBSOCKET_OP_TEXT);
                s.sequence=seq;s.inflight=1;
            }
        }
        if(s.conn&&s.approved&&!s.failed&&s.lab_ack<s.lab_sequence){
            int n=read_record(mailbox,"lab-receipt",b,sizeof b);
            unsigned ack;
            if(n&&sscanf(b,"IMAGOC-TV ACK %32s %u ",id,&ack)==2&&!strcmp(id,ident)&&ack==s.lab_sequence){
                mg_ws_send(s.conn,b,n,WEBSOCKET_OP_TEXT);s.lab_ack=ack;
            }
        }
        if(s.conn&&s.approved&&!s.failed&&t>=next_power){
            next_power=t+500;
            char power[32];
            if(read_record(mailbox,"awake-status",power,sizeof power)&&strcmp(power,last_power)&&
                (!strcmp(power,"api-unavailable\n")||!strcmp(power,"subsystem-not-ready\n")||
                 !strcmp(power,"not-focused\n")||!strcmp(power,"no-physical-pad\n")||
                 !strcmp(power,"hold-mismatch\n")||!strcmp(power,"hold-requested\n"))){
                mg_ws_printf(s.conn,WEBSOCKET_OP_TEXT,"IMAGOC-TV POWER %s %s",s.ident,power);
                snprintf(last_power,sizeof last_power,"%s",power);
            }
        }
        if(s.closed||s.failed){
            /* Never replace a connection or replay an uncertain action. The
               existing guest may display its last state, but further actions
               stay pending. New sessions require a fresh world and approval. */
            if(!s.closed&&s.conn)s.conn->is_closing=1;
            if(s.closed||!s.conn){
                if(!s.approved)write_record(mailbox,"unavailable","unavailable\n",12);
                while(!stopping&&alive(child,status))pause_tick();
                exited=!stopping;break;
            }
        }
        mg_mgr_poll(&mgr,25);
    }
    mg_mgr_free(&mgr);free((void*)ca.buf);
    return exited?-2:0;
}
int main(void){
    umask(077);
    char app[PATH_MAX],root[PATH_MAX],run[PATH_MAX],saves[PATH_MAX],system[PATH_MAX],
        states[PATH_MAX],cfg[PATH_MAX],core[PATH_MAX],frontend[PATH_MAX],content[PATH_MAX],
        lib[PATH_MAX],mailbox[PATH_MAX],part[PATH_MAX],part2[PATH_MAX],pairfile[PATH_MAX],ident[33];
    ssize_t n=readlink("/proc/self/exe",app,sizeof app-1);
    if(n<1||n>=PATH_MAX-1)die("app");
    app[n]=0;char *slash=strrchr(app,'/');if(!slash)die("app");*slash=0;
#ifdef IMAGO_OUTBOUND_HOST_TEST
    const char *home=getenv("HOME");
#else
    const char *home=access("/media/internal",W_OK)==0?"/media/internal":getenv("HOME");
#endif
    if(!home||home[0]!='/'){errno=EINVAL;die("home");}
    path(root,home,".imago-genesis-tv");directory(root);
    path(run,root,"run-XXXXXX");if(!mkdtemp(run))die("run");
    path(saves,run,"saves");directory(saves);path(system,run,"system");directory(system);
    path(states,run,"states");directory(states);
    path(part,saves,"mkxp-z");directory(part);path(part2,part,"Saves");directory(part2);
    path(part,part2,"Imago Apartment-");directory(part);path(mailbox,part,"ImagoContext");directory(mailbox);
    unsigned char rnd[16];if(!mg_random(rnd,sizeof rnd))die("random");
    for(unsigned i=0;i<sizeof rnd;i++)snprintf(ident+2*i,3,"%02x",rnd[i]);
    path(pairfile,mailbox,"runtime");
    FILE *f=fopen(pairfile,"wx");if(!f)die("session");
    if(fprintf(f,"%s\n",ident)<0||fclose(f)!=0)die("session");
    path(cfg,run,"retroarch.cfg");path(core,app,"cores/mkxp-z_libretro.so");
    path(frontend,app,"retroarch");path(content,app,"Imago-Apartment.mkxpz");path(lib,app,"lib");
    char awake[PATH_MAX],awake_status[PATH_MAX];
    path(awake,lib,"libimago-tv-awake.so");
    path(awake_status,mailbox,"awake-status");
    struct stat awake_stat;
    int awake_policy=lstat(awake,&awake_stat)==0 && S_ISREG(awake_stat.st_mode);
    f=fopen(cfg,"wx");if(!f)die("config");
    if(fprintf(f,"system_directory = \"%s\"\nsavefile_directory = \"%s\"\nsavestate_directory = \"%s\"\ninput_autodetect_enable = \"true\"\ninput_player1_joypad_index = \"0\"\nvideo_driver = \"gl\"\nvideo_fullscreen = \"true\"\nvideo_font_enable = \"false\"\nvideo_smooth = \"false\"\naudio_enable = \"true\"\nconfig_save_on_exit = \"false\"\nsort_savefiles_enable = \"false\"\nsort_savefiles_by_content_enable = \"false\"\nsavefiles_in_content_dir = \"false\"\nsavestates_in_content_dir = \"false\"\nsavestate_auto_load = \"false\"\nsavestate_auto_save = \"false\"\n",system,saves,states)<0)die("config");
    if(awake_policy&&fputs("suspend_screensaver_enable = \"false\"\n",f)==EOF)die("config");
    if(fclose(f)!=0)die("config");
    if(setenv("LD_LIBRARY_PATH",lib,1)<0||chdir(app)<0)die("environment");
    unsetenv("AEON_VOICE_FD");
    if(awake_policy&&(setenv("SDL_VIDEO_ALLOW_SCREENSAVER","1",1)<0||
                      setenv("IMAGO_TV_AWAKE_STATUS",awake_status,1)<0||
                      setenv("LD_PRELOAD",awake,1)<0))die("idle policy environment");
    signal(SIGTERM,stop);signal(SIGINT,stop);
    char *const argv[]={frontend,"--config",cfg,"-L",core,content,NULL};
    pid_t child;int error=posix_spawn(&child,frontend,NULL,NULL,argv,environ);
    if(awake_policy)unsetenv("LD_PRELOAD");
    if(error){unlink(pairfile);errno=error;die("spawn");}
    int status=0,rc=transport(child,&status,app,mailbox,ident);
    unlink(pairfile);
    if(rc!=-2&&alive(child,&status)){
        kill(child,SIGTERM);long long until=now()+3000;
        while(now()<until&&alive(child,&status))pause_tick();
        if(alive(child,&status)){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}}
    }
    return rc<0&&rc!=-2?1:0;
}

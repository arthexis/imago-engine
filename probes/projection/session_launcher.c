/* SPDX-License-Identifier: GPL-2.0-only
 * P1 reviewed session projections. P0 wire contract is unchanged.
 */
#define main imago_scripted_probe_main
#include "../webos/launcher.c"
#undef main
#include "mongoose.h"

struct session {
    struct mg_connection *conn;
    struct mg_str ca;
    const char *name,*mailbox;
    char ident[33],proof[33],world[33],last[128],expected[512],next[128];
    unsigned generation,sequence,revision,next_sequence,next_revision;
    int online,pending,blocked,closed;
    long long deadline,activity,pending_until;
};
static int hexstr(const char *p,size_t n){
    if(strlen(p)!=n)return 0;
    for(size_t i=0;i<n;i++)if(!strchr("0123456789abcdef",p[i]))return 0;
    return 1;
}
static int random_id(char *out){
    unsigned char rnd[16];if(!mg_random(rnd,sizeof rnd))return 0;
    for(unsigned i=0;i<sizeof rnd;i++)snprintf(out+2*i,3,"%02x",rnd[i]);
    return 1;
}
static int config_text(const char *p,char *out,size_t size){
    FILE *f=fopen(p,"rb");if(!f)return 0;
    size_t n=fread(out,1,size,f);int ok=!ferror(f)&&feof(f)&&n>1&&n<size&&out[n-1]=='\n';
    fclose(f);if(!ok)return 0;out[n-1]=0;
    for(size_t i=0;i<n-1;i++)if((unsigned char)out[i]<=32||(unsigned char)out[i]>=127)return 0;
    return 1;
}
static int exact_file(const char *mailbox,const char *file,const char *expected){
    char p[PATH_MAX],buf[513];path(p,mailbox,file);
    int fd=open(p,O_RDONLY|O_NOFOLLOW|O_NONBLOCK);if(fd<0)return 0;
    struct stat st;if(fstat(fd,&st)<0||!S_ISREG(st.st_mode)){close(fd);return 0;}
    ssize_t n=read(fd,buf,sizeof buf);close(fd);
    return n==(ssize_t)strlen(expected)&&memcmp(buf,expected,(size_t)n)==0;
}
static int wait_ready(pid_t child,int *status,const char *mailbox,const char *expected){
    long long until=now()+WAIT_MS;
    while(!stopping&&now()<until){
        if(!alive(child,status))return -2;
        if(exact_file(mailbox,"ready",expected))return 0;
        pause_tick();
    }
    return -1;
}
static int publish_projection(const char *mailbox,const char *record){
    char tmp[PATH_MAX],dst[PATH_MAX];
    path(tmp,mailbox,"projection.XXXXXX");path(dst,mailbox,"projection");
    int fd=mkstemp(tmp);if(fd<0)return -1;
    FILE *f=fdopen(fd,"wb");if(!f){close(fd);unlink(tmp);return -1;}
    int ok=fputs(record,f)>=0&&fflush(f)==0&&fsync(fd)==0;
    if(fclose(f)!=0)ok=0;
    if(ok&&rename(tmp,dst)==0)return 0;
    unlink(tmp);return -1;
}
static void reject(struct mg_connection *c){c->is_closing=1;}
static void event(struct mg_connection *c,int ev,void *data){
    struct session *s=c->fn_data;
    if(ev==MG_EV_CONNECT){
        struct mg_tls_opts opts={.ca=s->ca,.name=mg_str(s->name)};
        mg_tls_init(c,&opts);
    }else if(ev==MG_EV_WS_OPEN){
        s->activity=now();s->deadline=now()+125000;
        mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGOP2 HELLO %s %s %s",s->ident,s->proof,s->last[0]?s->last:"-");
    }else if(ev==MG_EV_WS_CTL){s->activity=now();}
    else if(ev==MG_EV_WS_MSG){
        struct mg_ws_message *m=data;
        if((m->flags&15)!=WEBSOCKET_OP_TEXT||m->data.len>=512){reject(c);return;}
        char msg[512],canonical[512],world[33],id[33],state[16],kind[16],condition[8],hash[65];
        unsigned g,seq,rev;
        memcpy(msg,m->data.buf,m->data.len);msg[m->data.len]=0;
        if(strlen(msg)!=m->data.len){reject(c);return;}
        s->activity=now();
        if(!s->online){
            if(sscanf(msg,"IMAGOP2 READY %32s %32s %9u %15s",world,id,&g,state)!=4||
               !hexstr(world,32)||strcmp(id,s->ident)||!g||
               (s->world[0]&&strcmp(s->world,world))||
               (strcmp(state,"ready")&&strcmp(state,"blocked"))){reject(c);return;}
            snprintf(canonical,sizeof canonical,"IMAGOP2 READY %s %s %u %s",world,id,g,state);
            if(strcmp(msg,canonical)){reject(c);return;}
            strcpy(s->world,world);s->generation=g;s->online=1;
            if(!strcmp(state,"blocked"))s->blocked=1;
            return;
        }
        if(s->pending||s->blocked||
           sscanf(msg,"IMAGOP2 FRAME %32s %32s %9u %9u %9u %15s %7s %64s",world,id,&g,&seq,&rev,kind,condition,hash)!=8||
           strcmp(world,s->world)||strcmp(id,s->ident)||g!=s->generation||!seq||!rev||
           (strcmp(kind,"snapshot")&&strcmp(kind,"delta"))||
           (strcmp(condition,"intact")&&strcmp(condition,"cracked"))||!hexstr(hash,64)){
            reject(c);return;
        }
        snprintf(canonical,sizeof canonical,"IMAGOP2 FRAME %s %s %u %u %u %s %s %s",world,id,g,seq,rev,kind,condition,hash);
        if(strcmp(msg,canonical)){reject(c);return;}
        char receipt[128];snprintf(receipt,sizeof receipt,"%u:%u:%s:%s",seq,rev,condition,hash);
        /* Exact duplicate is already manifested in this live process. */
        if(s->last[0]&&!strcmp(receipt,s->last)){
            if((seq==1&&strcmp(kind,"snapshot"))||(seq>1&&strcmp(kind,"delta"))){reject(c);return;}
            mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGOP2 ACK %s %s %u %s",s->world,s->ident,g,s->last);return;
        }
        if(seq!=s->sequence+1||rev<=s->revision||
           (!s->sequence&&strcmp(kind,"snapshot"))||
           (s->sequence&&(strcmp(kind,"delta")||strcmp(condition,"cracked")))){reject(c);return;}
        char record[512];
        snprintf(record,sizeof record,"IMAGOP2 %s %s %s %u %u %s %s\n",kind,world,id,seq,rev,condition,hash);
        snprintf(s->expected,sizeof s->expected,"IMAGOP2 APPLIED %s %s %u %u %s %s\n",world,id,seq,rev,condition,hash);
        strcpy(s->next,receipt);s->next_sequence=seq;s->next_revision=rev;
        if(publish_projection(s->mailbox,record)<0){s->blocked=1;reject(c);return;}
        s->pending=1;s->pending_until=now()+WAIT_MS;
    }else if(ev==MG_EV_ERROR){reject(c);}
    else if(ev==MG_EV_CLOSE){s->closed=1;s->online=0;s->conn=NULL;}
}
static int transport(pid_t child,int *status,const char *app,const char *mailbox,const char *ident){
    char p[PATH_MAX],url[256],name[256];
    path(p,app,"relay.url");
    int configured=config_text(p,url,sizeof url)&&!strncmp(url,"wss://",6)&&!strcmp(mg_url_uri(url),"/imago/projection");
    path(p,app,"relay.name");configured=configured&&config_text(p,name,sizeof name);
    path(p,app,"relay.ca.pem");struct mg_str ca=mg_file_read(&mg_fs_posix,p);
    configured=configured&&ca.buf&&ca.len&&ca.len<=65536;
    struct session s={.ca=ca,.name=name,.mailbox=mailbox};strcpy(s.ident,ident);
    configured=configured&&random_id(s.proof);
    if(!configured){free((void*)ca.buf);return -1;}
    struct mg_mgr mgr;mg_log_set(MG_LL_NONE);mg_mgr_init(&mgr);
    unsigned backoff=1000;long long next=0,healthy=0;int exited=0;
    while(!stopping){
        if(!alive(child,status)){exited=1;break;}
        long long t=now();
        if(s.pending&&exact_file(mailbox,"receipt",s.expected)){
            s.sequence=s.next_sequence;s.revision=s.next_revision;strcpy(s.last,s.next);s.pending=0;
            if(s.conn&&s.online)mg_ws_printf(s.conn,WEBSOCKET_OP_TEXT,"IMAGOP2 ACK %s %s %u %s",s.world,s.ident,s.generation,s.last);
        }
        if(s.pending&&t>=s.pending_until){
            /* Unknown outcome: no further connection/replay until explicit retirement. */
            fprintf(stderr,"IMAGOP2 receipt timeout at sequence %u revision %u\n",s.next_sequence,s.next_revision);
            s.blocked=1;s.pending=0;if(s.conn)reject(s.conn);
        }
        if(s.conn&&((!s.online&&t>=s.deadline)||(s.online&&t-s.activity>=30000)))reject(s.conn);
        if(s.online){if(!healthy)healthy=t;if(t-healthy>=10000)backoff=1000;}else healthy=0;
        if(s.closed){
            unsigned char jitter=0;(void)mg_random(&jitter,1);
            next=t+backoff+(jitter%(backoff/4+1));backoff=backoff>=15000?30000:backoff*2;s.closed=0;
        }
        if(!s.conn&&!s.pending&&!s.blocked&&t>=next){
            s.deadline=t+10000;s.conn=mg_ws_connect(&mgr,url,event,&s,NULL);if(!s.conn)s.closed=1;
        }
        mg_mgr_poll(&mgr,25);
    }
    mg_mgr_free(&mgr);free((void*)ca.buf);memset(s.proof,0,sizeof s.proof);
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
    path(root,home,".imago-p1-session");directory(root);
    path(run,root,"run-XXXXXX");if(!mkdtemp(run))die("run");
    path(saves,run,"saves");directory(saves);path(system,run,"system");directory(system);
    path(states,run,"states");directory(states);
    path(part,saves,"mkxp-z");directory(part);path(part2,part,"Saves");directory(part2);
    path(part,part2,"Imago Session Projection-");directory(part);path(mailbox,part,"ImagoSession");directory(mailbox);
    unsigned char rnd[16];if(!mg_random(rnd,sizeof rnd))die("random");
    for(unsigned i=0;i<sizeof rnd;i++)snprintf(ident+2*i,3,"%02x",rnd[i]);
    path(pairfile,mailbox,"runtime");
    FILE *f=fopen(pairfile,"wx");if(!f)die("session");
    if(fprintf(f,"%s\n",ident)<0||fclose(f)!=0)die("session");
    path(cfg,run,"retroarch.cfg");path(core,app,"cores/mkxp-z_libretro.so");
    path(frontend,app,"retroarch");path(content,app,"Imago-Session-Projection.mkxpz");path(lib,app,"lib");
    f=fopen(cfg,"wx");if(!f)die("config");
    if(fprintf(f,"system_directory = \"%s\"\nsavefile_directory = \"%s\"\nsavestate_directory = \"%s\"\nvideo_driver = \"gl\"\nvideo_fullscreen = \"false\"\nvideo_font_enable = \"false\"\nvideo_smooth = \"false\"\naudio_enable = \"false\"\nconfig_save_on_exit = \"false\"\nsort_savefiles_enable = \"false\"\nsort_savefiles_by_content_enable = \"false\"\nsavefiles_in_content_dir = \"false\"\nsavestates_in_content_dir = \"false\"\nsavestate_auto_load = \"false\"\nsavestate_auto_save = \"false\"\n",system,saves,states)<0||fclose(f)!=0)die("config");
    if(setenv("LD_LIBRARY_PATH",lib,1)<0||chdir(app)<0)die("environment");
    unsetenv("AEON_VOICE_FD");
    signal(SIGTERM,stop);signal(SIGINT,stop);
    char *const argv[]={frontend,"--config",cfg,"-L",core,content,NULL};
    pid_t child;int error=posix_spawn(&child,frontend,NULL,NULL,argv,environ);
    if(error){unlink(pairfile);errno=error;die("spawn");}
    char ready[80];snprintf(ready,sizeof ready,"IMAGOP2 READY %s\n",ident);
    int status=0,rc=wait_ready(child,&status,mailbox,ready);
    if(!rc)rc=transport(child,&status,app,mailbox,ident);
    unlink(pairfile);
    if(rc!=-2&&alive(child,&status)){
        kill(child,SIGTERM);long long until=now()+3000;
        while(now()<until&&alive(child,&status))pause_tick();
        if(alive(child,&status)){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}}
    }
    return rc<0&&rc!=-2?1:0;
}

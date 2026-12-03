/* SPDX-License-Identifier: GPL-2.0-only
 * Keep the guest running independently of the authenticated lab transport.
 */
#define main imago_scripted_probe_main
#include "../webos/launcher.c"
#undef main
#include "mongoose.h"

struct session {
    struct mg_connection *conn;
    struct mg_str ca;
    const char *name,*mailbox;
    char ident[33],proof[33],last[33],door[7],expected[64],next_door[7],request[33];
    unsigned revision,generation;
    int online,pending,blocked,closed;
    long long deadline,activity,pending_until;
};
static int hexid(const char *p){
    if(strlen(p)!=32)return 0;
    for(unsigned i=0;i<32;i++)if(!strchr("0123456789abcdef",p[i]))return 0;
    return 1;
}
static int random_id(char *out){
    unsigned char rnd[16];
    if(!mg_random(rnd,sizeof rnd))return 0;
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

static void reject(struct mg_connection *c){c->is_closing=1;}
static void event(struct mg_connection *c,int ev,void *data){
    struct session *s=c->fn_data;
    if(ev==MG_EV_CONNECT){
        struct mg_tls_opts opts={.ca=s->ca,.name=mg_str(s->name)};
        mg_tls_init(c,&opts);
    }else if(ev==MG_EV_WS_OPEN){
        s->activity=now();s->deadline=now()+125000;
        mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGO3 HELLO %s %s %u %s %s",
                     s->ident,s->proof,s->revision,s->last[0]?s->last:"-",s->door);
    }else if(ev==MG_EV_WS_CTL){
        s->activity=now();
    }else if(ev==MG_EV_WS_MSG){
        struct mg_ws_message *m=data;
        if((m->flags&15)!=WEBSOCKET_OP_TEXT||m->data.len>=256){reject(c);return;}
        char msg[256],id[33],request[33],door[7],state[16],canonical[256];
        unsigned g,rev;
        memcpy(msg,m->data.buf,m->data.len);msg[m->data.len]=0;
        if(strlen(msg)!=m->data.len){reject(c);return;}
        s->activity=now();
        if(!s->online){
            if(sscanf(msg,"IMAGO3 READY %32s %9u %15s",id,&g,state)!=3||strcmp(id,s->ident)||
               !g||(strcmp(state,"ready")&&strcmp(state,"retryable")&&strcmp(state,"blocked"))){
                reject(c);return;
            }
            snprintf(canonical,sizeof canonical,"IMAGO3 READY %s %u %s",id,g,state);
            if(strcmp(msg,canonical)){reject(c);return;}
            s->generation=g;s->online=1;
            if(!strcmp(state,"blocked"))s->blocked=1;
            return;
        }
        if(s->pending||s->blocked||s->revision>=999999999u||
           sscanf(msg,"IMAGO3 CAST %32s %9u %32s %9u %6s",id,&g,request,&rev,door)!=5||
           strcmp(id,s->ident)||g!=s->generation||!hexid(request)||rev!=s->revision+1||
           (strcmp(door,"open")&&strcmp(door,"closed"))){
            reject(c);return;
        }
        snprintf(canonical,sizeof canonical,"IMAGO3 CAST %s %u %s %u %s",id,g,request,rev,door);
        if(strcmp(msg,canonical)){reject(c);return;}
        char record[64];snprintf(record,sizeof record,"IMAGO1 %u %s\n",rev,door);
        snprintf(s->expected,sizeof s->expected,"IMAGO1 %u %s applied\n",rev,door);
        strcpy(s->request,request);strcpy(s->next_door,door);
        /* If publishing fails, never assert a known base state. */
        if(publish(s->mailbox,record)<0){s->blocked=1;reject(c);return;}
        s->pending=1;s->pending_until=now()+WAIT_MS;
    }else if(ev==MG_EV_ERROR){
        reject(c);
    }else if(ev==MG_EV_CLOSE){
        s->closed=1;s->online=0;s->conn=NULL;
    }
}
static int transport(pid_t child,int *status,const char *app,const char *mailbox,const char *ident){
    char p[PATH_MAX],url[256],name[256];
    path(p,app,"relay.url");
    int configured=config_text(p,url,sizeof url)&&!strncmp(url,"wss://",6)&&
        !strcmp(mg_url_uri(url),"/imago/continuous");
    path(p,app,"relay.name");configured=configured&&config_text(p,name,sizeof name);
    path(p,app,"relay.ca.pem");struct mg_str ca=mg_file_read(&mg_fs_posix,p);
    configured=configured&&ca.buf&&ca.len&&ca.len<=65536;
    struct session s={.ca=ca,.name=name,.mailbox=mailbox};
    strcpy(s.ident,ident);strcpy(s.door,"closed");
    configured=configured&&random_id(s.proof);
    struct mg_mgr mgr;mg_log_set(MG_LL_NONE);mg_mgr_init(&mgr);
    unsigned backoff=1000;
    long long next=0,healthy=0;
    int exited=0;
    while(!stopping){
        if(!alive(child,status)){exited=1;break;}
        long long t=now();
        if(s.pending&&ack(mailbox,s.expected)){
            s.revision++;strcpy(s.door,s.next_door);strcpy(s.last,s.request);s.pending=0;
            if(s.conn&&s.online)
                mg_ws_printf(s.conn,WEBSOCKET_OP_TEXT,"IMAGO3 ACK %s %u %s %u %s",
                             s.ident,s.generation,s.last,s.revision,s.door);
        }
        if(s.pending&&t>=s.pending_until){
            /* Cannot prove either outcome. Freeze casts but keep game alive. */
            s.blocked=1;s.pending=0;
            if(s.conn)reject(s.conn);
        }
        if(s.conn&&((!s.online&&t>=s.deadline)||(s.online&&t-s.activity>=30000)))
            reject(s.conn);
        if(s.online){
            if(!healthy)healthy=t;
            if(t-healthy>=10000)backoff=1000;
        }else healthy=0;
        if(s.closed){
            unsigned char jitter=0;(void)mg_random(&jitter,1);
            next=t+backoff+(jitter%(backoff/4+1));
            backoff=backoff>=15000?30000:backoff*2;
            s.closed=0;
        }
        if(configured&&!s.conn&&!s.pending&&!s.blocked&&t>=next){
            s.deadline=t+10000;
            s.conn=mg_ws_connect(&mgr,url,event,&s,NULL);
            if(!s.conn)s.closed=1;
        }
        mg_mgr_poll(&mgr,25);
    }
    mg_mgr_free(&mgr);free((void*)ca.buf);
    memset(s.proof,0,sizeof s.proof);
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
    path(root,home,".imago-p0-continuous");directory(root);
    path(run,root,"run-XXXXXX");if(!mkdtemp(run))die("run");
    path(saves,run,"saves");directory(saves);path(system,run,"system");directory(system);
    path(states,run,"states");directory(states);
    path(part,saves,"mkxp-z");directory(part);path(part2,part,"Saves");directory(part2);
    path(part,part2,"Imago Mailbox Probe-");directory(part);path(mailbox,part,"ImagoMailbox");directory(mailbox);
    unsigned char rnd[16];if(!mg_random(rnd,sizeof rnd))die("random");
    for(unsigned i=0;i<sizeof rnd;i++)snprintf(ident+2*i,3,"%02x",rnd[i]);
    path(pairfile,mailbox,"pair");
    FILE *f=fopen(pairfile,"wx");if(!f)die("session");
    if(fprintf(f,"%s\n",ident)<0||fclose(f)!=0)die("session");
    path(cfg,run,"retroarch.cfg");path(core,app,"cores/mkxp-z_libretro.so");
    path(frontend,app,"retroarch");path(content,app,"Imago-Mailbox-Probe.mkxpz");path(lib,app,"lib");
    f=fopen(cfg,"wx");if(!f)die("config");
    if(fprintf(f,"system_directory = \"%s\"\nsavefile_directory = \"%s\"\nsavestate_directory = \"%s\"\nvideo_driver = \"gl\"\nvideo_fullscreen = \"true\"\nvideo_smooth = \"false\"\naudio_enable = \"false\"\nconfig_save_on_exit = \"false\"\nsort_savefiles_enable = \"false\"\nsort_savefiles_by_content_enable = \"false\"\nsavefiles_in_content_dir = \"false\"\nsavestates_in_content_dir = \"false\"\nsavestate_auto_load = \"false\"\nsavestate_auto_save = \"false\"\n",system,saves,states)<0||fclose(f)!=0)die("config");
    if(setenv("LD_LIBRARY_PATH",lib,1)<0||chdir(app)<0)die("environment");
    unsetenv("AEON_VOICE_FD");
    signal(SIGTERM,stop);signal(SIGINT,stop);
    char *const argv[]={frontend,"--config",cfg,"-L",core,content,NULL};
    pid_t child;int error=posix_spawn(&child,frontend,NULL,NULL,argv,environ);
    if(error){unlink(pairfile);errno=error;die("spawn");}
    int status=0,rc=wait_ack(child,&status,mailbox,"IMAGO1 0 closed ready\n");
    if(!rc)rc=transport(child,&status,app,mailbox,ident);
    unlink(pairfile);
    if(rc!=-2&&alive(child,&status)){
        kill(child,SIGTERM);long long until=now()+3000;
        while(now()<until&&alive(child,&status))pause_tick();
        if(alive(child,&status)){kill(child,SIGKILL);while(waitpid(child,&status,0)<0&&errno==EINTR){}}
    }
    return rc<0&&rc!=-2?1:0;
}

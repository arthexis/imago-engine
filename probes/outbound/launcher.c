/* SPDX-License-Identifier: GPL-2.0-only
 * Standalone P0 native launcher. Mongoose TLS is pinned by CI.
 */
#define main imago_scripted_probe_main
#include "../webos/launcher.c"
#undef main
#include "mongoose.h"

struct session {
    struct mg_connection *conn;
    struct mg_str ca;
    const char *name,*mailbox;
    char ident[33],door[7],expected[64],next_door[7];
    unsigned revision;
    int approved,pending,done,failed;
    long long deadline,lease;
};

static void fail(struct session *s){s->failed=1;s->done=1;}
static int config_text(const char *p,char *out,size_t size){
    FILE *f=fopen(p,"rb");if(!f)return 0;
    size_t n=fread(out,1,size,f);int ok=!ferror(f)&&feof(f)&&n>1&&n<size&&out[n-1]=='\n';
    fclose(f);if(!ok)return 0;out[n-1]=0;
    for(size_t i=0;i<n-1;i++)if((unsigned char)out[i]<=32||(unsigned char)out[i]>=127)return 0;
    return 1;
}
static void event(struct mg_connection *c,int ev,void *data){
    struct session *s=c->fn_data;
    if(ev==MG_EV_CONNECT){
        struct mg_tls_opts opts={.ca=s->ca,.name=mg_str(s->name)};
        mg_tls_init(c,&opts);
    }else if(ev==MG_EV_WS_OPEN){
        mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGO2 HELLO %s",s->ident);
        s->deadline=now()+120000;
    }else if(ev==MG_EV_WS_MSG){
        struct mg_ws_message *m=data;
        if((m->flags&15)!=WEBSOCKET_OP_TEXT||m->data.len>=128){fail(s);return;}
        char msg[128],expected[128];memcpy(msg,m->data.buf,m->data.len);msg[m->data.len]=0;
        if(strlen(msg)!=m->data.len){fail(s);return;}
        if(!s->approved){
            snprintf(expected,sizeof expected,"IMAGO2 APPROVED %s",s->ident);
            if(strcmp(msg,expected)){fail(s);return;}
            s->approved=1;s->lease=now()+300000;
            mg_ws_printf(c,WEBSOCKET_OP_TEXT,"IMAGO2 READY %s 0 closed",s->ident);
            return;
        }
        if(s->pending||s->revision>=999999999u){fail(s);return;}
        snprintf(expected,sizeof expected,"IMAGO2 CAST %s %u open",s->ident,s->revision+1);
        if(!strcmp(msg,expected))strcpy(s->next_door,"open");
        else{
            snprintf(expected,sizeof expected,"IMAGO2 CAST %s %u closed",s->ident,s->revision+1);
            if(strcmp(msg,expected)){fail(s);return;}
            strcpy(s->next_door,"closed");
        }
        char record[64];snprintf(record,sizeof record,"IMAGO1 %u %s\n",s->revision+1,s->next_door);
        snprintf(s->expected,sizeof s->expected,"IMAGO1 %u %s applied\n",s->revision+1,s->next_door);
        if(publish(s->mailbox,record)<0){fail(s);return;}
        s->pending=1;s->deadline=now()+WAIT_MS;
    }else if(ev==MG_EV_ERROR||ev==MG_EV_CLOSE){
        if(!s->done)fail(s);
    }
}
static int transport(pid_t child,int *status,const char *app,const char *mailbox,const char *ident){
    char p[PATH_MAX],url[256],name[256];
    path(p,app,"relay.url");if(!config_text(p,url,sizeof url)||strncmp(url,"wss://",6)||strcmp(mg_url_uri(url),"/imago/p0"))return -1;
    path(p,app,"relay.name");if(!config_text(p,name,sizeof name))return -1;
    path(p,app,"relay.ca.pem");struct mg_str ca=mg_file_read(&mg_fs_posix,p);
    if(!ca.buf||!ca.len||ca.len>65536){free((void*)ca.buf);return -1;}
    struct session s={.ca=ca,.name=name,.mailbox=mailbox,.deadline=now()+10000};
    strcpy(s.ident,ident);strcpy(s.door,"closed");
    struct mg_mgr mgr;mg_log_set(MG_LL_NONE);mg_mgr_init(&mgr);
    s.conn=mg_ws_connect(&mgr,url,event,&s,NULL);if(!s.conn)fail(&s);
    int exited=0;
    while(!s.done&&!stopping){
        if(!alive(child,status)){exited=1;break;}
        long long t=now();
        if((!s.approved||s.pending)&&t>=s.deadline){fail(&s);break;}
        if(s.approved&&t>=s.lease)break;
        if(s.pending&&ack(mailbox,s.expected)){
            s.revision++;strcpy(s.door,s.next_door);s.pending=0;
            mg_ws_printf(s.conn,WEBSOCKET_OP_TEXT,"IMAGO2 ACK %s %u %s",s.ident,s.revision,s.door);
        }
        mg_mgr_poll(&mgr,25);
    }
    s.done=1;mg_mgr_free(&mgr);free((void*)ca.buf);
    return exited?-2:s.failed?-1:0;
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
    path(root,home,".imago-p0-outbound");directory(root);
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

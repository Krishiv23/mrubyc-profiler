/* Compile the production serializer here to probe its private guards as well
 * as the public application path. No copy of its formatting algorithm. */
#include "profile_report.c"
#include "profile_hooks.h"
#include "port.h"
#include "mrubyc.h"
#include <string.h>

static _Alignas(8) uint8_t arena[30720];
static FILE *raw, *index_file;
static unsigned sequence, accepted_lines, fail_at, handshake_fail;
static int tasks[10];
static profile_handle h;
static char token[33], plan[39];
static bool saw_end;
extern void start_mrubyc(void);
void Error_Handler(void) { abort(); }

static bool accept(void *arg, const char *s, unsigned length)
{
    (void)arg;
    CHECK(!mask && profile.phase == PROFILE_EMITTING);
    CHECK(length && length<=160 && s[length-1]=='\n' && !saw_end);
    CHECK(!profile_emit(h,accept,NULL) && !profile_release(h));
    profile_heartbeat();
    profile_register(&tasks[9],0,0);
    if (++accepted_lines == fail_at) return false;
    saw_end = !memcmp(s,"END ",4);
    CHECK(fwrite(s,1,length,raw)==length);
    return true;
}

bool profile_port_send(void *arg, const char *s, unsigned length)
{
    if (profile.phase==PROFILE_EMITTING) return accept(arg,s,length);
    CHECK(profile.phase==PROFILE_FREE && length==72 && !memcmp(s,"BUILD p",7));
    if (handshake_fail==1) return false;
    if (raw) CHECK(fwrite(s,1,length,raw)==length);
    return true;
}
bool profile_port_receive(char *s, unsigned n)
{
    CHECK(n==38 && profile.phase==PROFILE_FREE);
    if (handshake_fail==2) return false;
    memcpy(s,plan,n);
    return true;
}
static void make_plan(unsigned caps, char service)
{
    CHECK(snprintf(token,sizeof token,"%032x",++sequence)==32);
    CHECK(snprintf(plan,sizeof plan,"%s%04x%c\n",token,caps,service)==38);
}
static void open_raw(const char *name)
{
    char path[128];
    CHECK(snprintf(path,sizeof path,"%s.raw",name)<(int)sizeof path);
    raw=fopen(path,"wbx");
    CHECK(raw);
    accepted_lines=fail_at=0;
    saw_end=false;
    fprintf(index_file,"%s %s",name,plan);
}
static void begin(const char *name, unsigned caps, char service)
{
    mrbc_init_alloc(arena,sizeof arena);
    make_plan(caps,service);
    open_raw(name);
    h=profile_prepare(token,caps,service=='E'?PROFILE_EXTENDED:
                      service=='B'?PROFILE_BOUNDED:PROFILE_UNQUALIFIED);
    CHECK(h && profile_begin(h) && !profile_emit(h,accept,NULL));
    CHECK(profile.data.memory.pool==30720 && profile.data.memory.header==4 &&
          profile.data.memory.arena==30048);
}
static void finish(int result)
{
    CHECK(profile_finish(h,result));
    const struct profile_data before=*profile_snapshot(h);
    CHECK(!profile_emit(h,NULL,NULL) && !profile_emit(h+1,accept,NULL));
    CHECK(profile_emit(h,accept,NULL)==!fail_at);
    CHECK(saw_end==!fail_at && (!fail_at || accepted_lines==fail_at));
    CHECK(!memcmp(&before,&profile.data,sizeof before));
    CHECK(!profile_emit(h,accept,NULL) && profile_release(h));
    CHECK(!fclose(raw));
    raw=NULL;
}
static void populate(unsigned n)
{
    for (unsigned i=0;i<n;i++) {
        profile_register(tasks+i,TASKSTATE_READY,0);
        ticks+=i;
        profile_transition(tasks+i,TASKSTATE_RUNNING,0,PROF_MOVE,0,0);
        profile_enter(tasks+i);
        ticks+=5;
        profile_leave(tasks+i,1);
        profile_transition(tasks+i,TASKSTATE_DORMANT,0,PROF_MOVE,0,0);
    }
}
static void bounds(void)
{
    struct writer w = {0};
    for (unsigned i=0;i<160;i++) put(&w,'x');
    CHECK(!w.failed);
    send_line(&w,HEADER);
    CHECK(w.failed);
    w=(struct writer){.used=132};
    send_line(&w,ROW);
    CHECK(w.failed);
    w=(struct writer){.bytes=31488};
    send_line(&w,HEADER);
    CHECK(w.failed);
    w=(struct writer){.rows=224};
    send_line(&w,ROW);
    CHECK(w.failed);
    puts("PASS line, record, frame, and row caps before sink");
}
static void handshake(void)
{
    const void *names[]={tasks,tasks+1,tasks+2,tasks+3,tasks+4};
    make_plan(127,'B');
    for (handshake_fail=1;handshake_fail<=2;handshake_fail++)
        CHECK(!profile_application_prepare(names));
    handshake_fail=0;
    const unsigned pos[]={0,32,36,37};
    for (unsigned i=0;i<4;i++) {
        make_plan(127,'U');
        plan[pos[i]]='X';
        CHECK(!profile_application_prepare(names));
    }
    make_plan(11,'E');
    CHECK(!profile_application_prepare(names));
    make_plan(127,'E');
    CHECK(profile_release(profile_application_prepare(names)));
    CHECK(!profile_application_prepare(names));
    make_plan(3,'B');
    names[2]=names[1];
    CHECK(!profile_application_prepare(names) && profile.phase==PROFILE_FREE);
    puts("PASS handshake refusal, mask dependencies, immediate replay, duplicate bindings");
}
int main(void)
{
    bounds();
    handshake();
    index_file=fopen("index.txt","wx");
    CHECK(index_file);
    begin("minimal",3,'B'); finish(0);
    begin("zero",127,'E'); finish(0);
    begin("eight",127,'E'); populate(8); finish(0);
    begin("eight_repeat",127,'E'); populate(8); finish(0);
    begin("partial",127,'B'); populate(9); finish(0);
    begin("gap",127,'E'); populate(8); ticks+=PROFILE_EXT_GAP+1; profile_heartbeat(); finish(0);
    begin("unknown",127,'U'); populate(1); finish(0);
    begin("maximum",127,'E'); profile.data.clock.elapsed=UINT64_MAX; finish(0);
    begin("overflow",127,'E'); profile.data.clock.elapsed=UINT64_MAX; ++ticks; finish(0);
    begin("wide",127,'E');
    profile.data.memory.requested=UINT64_MAX;
    profile_commit(PROF_NEW,1,0,0);
    profile.data.loss=UINT32_MAX; profile_lost();
    finish(0);
    begin("cut",127,'B');
    profile_register(tasks, TASKSTATE_RUNNING, 0); profile_enter(tasks); ticks+=4; finish(3);
    begin("exception",127,'B');
    profile_register(tasks,TASKSTATE_RUNNING,0); profile_enter(tasks); profile_leave(tasks,2); finish(2);
    begin("full",127,'B'); CHECK(mrbc_raw_alloc(profile.data.memory.open.largest)); finish(0);
    begin("broken",127,'B'); profile.data.memory.live++; finish(0);
    begin("replace",127,'B'); mrbc_init_alloc(arena,sizeof arena); finish(0);
    begin("failed",127,'B'); populate(1); fail_at=6; finish(0);
    begin("tail_failed",3,'B'); fail_at=9; finish(0);
    for (unsigned caps=0;caps<128;caps++) {
        if (!PROFILE_VALID(caps)) continue;
        char name[16];
        snprintf(name,sizeof name,"effective%u",caps);
        begin(name,caps,'E'); populate(1); finish(0);
    }
    puts("PASS frozen production output, all effective masks and two sink failures");
    /* Real startup, workloads and scheduler, with the fake counter and UART. */
    make_plan(127,'B');
    open_raw("application");
    step=1;
    start_mrubyc();
    CHECK(saw_end && profile.phase==PROFILE_FREE && !profile.data.memory.errors);
    CHECK(!fclose(raw) && !fclose(index_file));
    puts("PASS application handoff, production frame with five real native workloads");
}

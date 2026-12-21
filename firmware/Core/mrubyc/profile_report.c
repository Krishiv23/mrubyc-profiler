/* M2 aggregate transport. One frozen session, one streaming attempt.
 * No libc formatter, full-frame storage, allocation or output from hooks. */
#include "profile_internal.h"
#if PROFILE_ENABLED
#include "../mrubyc_src/vm_config.h"

#define PROFILE_CATALOGUE "2050f564387d7e69ac4e1bdffa496e38b21291ce93eee4c2fa8fd8ba9be13c6b"
enum { LINE_MAX_BYTES=160, ROW_MAX_BYTES=132, FRAME_MAX_BYTES=36000,
       ROW_LIMIT=224, FRAME_BOUND=31488 };
_Static_assert(ROW_LIMIT*ROW_MAX_BYTES + (4+PROFILE_SLOTS)*LINE_MAX_BYTES <= FRAME_BOUND &&
               FRAME_BOUND <= FRAME_MAX_BYTES, "M2 envelope");
_Static_assert(24+20*PROFILE_SLOTS+4 <= ROW_LIMIT, "logical rows");

static char output_line[LINE_MAX_BYTES+1];
struct writer {
    profile_sink sink;
    void *argument;
    uint32_t crc;
    unsigned bytes, used, rows;
    bool failed;
};

static void put(struct writer *w, char c)
{
    if (w->used >= LINE_MAX_BYTES) w->failed = true;
    else output_line[w->used++] = c;
}

static void word(struct writer *w, const char *s)
{
    if (w->used) put(w, ' ');
    while (*s && !w->failed) put(w, *s++);
}

static void number(struct writer *w, uint64_t n)
{
    if (w->used) put(w,' ');
    unsigned first = w->used;
    do {
        put(w,(char)('0' + n % 10));
        n /= 10;
    } while (n && !w->failed);
    for (unsigned i=first, j=w->used; i < j && i < --j; ++i) {
        char c = output_line[i];
        output_line[i] = output_line[j];
        output_line[j] = c;
    }
}

static void hex(struct writer *w, uint32_t n, unsigned digits)
{
    if (w->used) put(w,' ');
    while (digits) put(w, "0123456789abcdef"[(n >> (4*--digits)) & 15]);
}

enum line_kind { HEADER, ROW, TRAILER };
static void send_line(struct writer *w, enum line_kind kind)
{
    put(w,'\n');
    if (w->failed || (kind == ROW && (w->used > ROW_MAX_BYTES || ++w->rows > ROW_LIMIT)) ||
        w->bytes > FRAME_BOUND - w->used) {
        w->failed = true;
        return;
    }
    output_line[w->used] = 0;
    if (!w->sink(w->argument, output_line, w->used)) {
        w->failed = true;
        return;
    }
    if (kind != TRAILER) {
        for (unsigned i=0; i<w->used; ++i) {
            w->crc ^= (uint8_t)output_line[i];
            for (unsigned bit=0; bit<8; ++bit)
                w->crc = (w->crc >> 1) ^ (0xedb88320u & (0u - (w->crc & 1u)));
        }
        w->bytes += w->used;
    }
    w->used = 0;
}

static const char *clock_status(enum tb_status state)
{
    switch (state) {
    case TB_CLOSED: return "ok";
    case TB_GAP: return "gap";
    case TB_RESET: return "reset";
    case TB_CLOCK: return "clock";
    case TB_HALT: return "halt";
    case TB_SLEEP: return "sleep";
    case TB_OVERFLOW: return "overflow";
    default: return "unknown";
    }
}

static void header(struct writer *w, const struct profile_data *d)
{
    static const char *const keys[] = {"unknown","arithmetic","control","method","yield","preempt"};
    word(w, "M2"); word(w, profile.token); word(w, PROFILE_CATALOGUE);
    send_line(w, HEADER);
    word(w, "P SUMMARY"); hex(w, MRBC_PROFILE_MASK, 4); hex(w, d->caps, 4);
    word(w, "scheduler-v1");
#ifdef MRBC_DEBUG
    number(w,1);
#else
    number(w,0);
#endif
#ifdef NDEBUG
    number(w,0);
#else
    number(w,1);
#endif
    number(w, d->clock.hz);
    word(w, d->service == PROFILE_EXTENDED ? "extended" : "bounded");
    number(w, d->clock.max_gap); number(w, d->memory.pool);
    number(w, d->memory.arena); number(w, d->memory.header);
    send_line(w, HEADER);
    word(w, "S 1");
    word(w, d->outcome == 0 ? "normal" : d->outcome == 2 ? "exception" : "other");
    word(w, clock_status(d->clock.state));
    number(w, d->loss); number(w, d->loss_overflow);
    send_line(w, HEADER);
    for (unsigned i=0; i<d->count; ++i) {
        unsigned key = d->task[i].key;
        if (key >= sizeof keys / sizeof *keys) { w->failed = true; return; }
        word(w,"T"); number(w,i+1); word(w,keys[key]);
        send_line(w, HEADER);
    }
}

enum quality { GOOD, EMPTY, OVERFLOW, GAP, INVALID, SUBSET, OMITTED, UNBUILT };
static void row(struct writer *w, const char *id, unsigned subject, const char *point,
                const char *unit, uint64_t value, enum quality q, unsigned seen, unsigned total)
{
    if (w->failed) return;
    word(w,"R"); word(w,id); number(w,subject);
    word(w,point); word(w,unit);
    switch (q) {
    case GOOD: word(w,"measured"); number(w,value); word(w,"- - -"); break;
    case SUBSET:
        if (!seen || seen >= total) { w->failed = true; return; }
        word(w,"partial"); number(w,value); word(w,"unmatched"); number(w,seen); number(w,total);
        break;
    case EMPTY: word(w,"unavailable - no_events - -"); break;
    case OVERFLOW: word(w,"invalid - overflow - -"); break;
    case GAP: word(w,"invalid - timebase - -"); break;
    case INVALID: word(w,"invalid - coverage - -"); break;
    case OMITTED: word(w,"disabled - request - -"); break;
    case UNBUILT: word(w,"disabled - compiled - -"); break;
    }
    send_line(w, ROW);
}

static void run(struct writer *w, const char *id, unsigned n, const char *unit,
                uint64_t value, enum quality q)
{
    row(w,id,n,"run",unit,value,q,0,0);
}

static enum quality cycles(enum quality q)
{
    return profile.data.clock.state == TB_CLOSED ? q :
           profile.data.clock.state == TB_OVERFLOW ? OVERFLOW : GAP;
}

static void window_rows(struct writer *w, const struct profile_data *d)
{
    const struct vm_record *v = &d->vm;
    unsigned bad = v->errors;
    enum quality q = (bad & BAD_ORDER) ? INVALID : GOOD;
    run(w,"app.cycles",0,"cycles",d->clock.elapsed,cycles(GOOD));
    run(w,"vm.dispatches",0,"count",v->dispatches,(bad & BAD_DISPATCHES) ? OVERFLOW : q);
    run(w,"vm.unmatched",0,"count",v->unmatched,(bad & BAD_MISSES) ? OVERFLOW : q);
    unsigned expected = v->dispatches ? v->dispatches-1 : 0;
    if (bad & (BAD_DISPATCHES|BAD_MISSES|BAD_CHANGES)) q = OVERFLOW;
    else if (!q && v->unmatched) q = v->pairs ? SUBSET : EMPTY;
    row(w,"vm.changes",0,"run","count",v->changes,q,v->pairs,expected);
    q = (bad & BAD_ORDER) ? INVALID : (bad & BAD_IDLE) ? OVERFLOW : GOOD;
    run(w,"sched.idle",0,"cycles",v->idle,(d->caps & PROFILE_STATE) ? cycles(q) :
         PROFILE_HAS(PROFILE_STATE) ? OMITTED : UNBUILT);
}

static void population(struct writer *w, unsigned n, const char *count_id,
                       const char *max_id, uint32_t count, uint64_t maximum,
                       enum quality q)
{
    run(w,count_id,n,"count",count,q);
    run(w,max_id,n,"cycles",maximum,cycles(q ? q : count ? GOOD : EMPTY));
}

static void task_rows(struct writer *w, const struct profile_data *d, unsigned n)
{
    static const char *const state_id[5] = {"task.ready","task.running","task.waiting",
                                           "task.suspended","task.dormant"};
    const struct task_record *t = &d->task[n-1];
    unsigned bad = t->errors;
    enum quality q = (d->vm.errors & BAD_ORDER) ? INVALID : GOOD;
    enum quality pair = (bad & CUT_CALL) ? INVALID : q;
    enum quality terminal = (bad & BAD_OUTCOME) ? INVALID : pair;
    run(w,"task.calls",n,"count",t->calls,(bad & BAD_CALLS) ? OVERFLOW : q);
    run(w,"task.cycles",n,"cycles",t->cycles,cycles((bad & BAD_CYCLES) ? OVERFLOW : pair));
    run(w,"task.completed",n,"count",t->completed,(bad & BAD_COMPLETED) ? OVERFLOW : terminal);
    run(w,"task.exceptions",n,"count",t->exceptions,(bad & BAD_EXCEPTIONS) ? OVERFLOW : terminal);
    if (bad & BAD_STATES) q = INVALID;
    if (d->caps & PROFILE_STATE) {
        for (unsigned i=0; i<5; ++i) run(w,state_id[i],n,"cycles",t->residence[i],cycles(q));
    }
    if (d->caps & PROFILE_LATENCY) {
        population(w,n,"task.ready_n","task.ready_max",t->ready_n,t->ready_max,
                   (bad & BAD_READY) ? OVERFLOW : q);
        population(w,n,"task.wake_n","task.wake_max",t->wake_n,t->wake_max,
                   (bad & BAD_WAKE) ? OVERFLOW : q);
        run(w,"task.censored",n,"count",t->censored,(bad & BAD_CENSORED) ? OVERFLOW : q);
        run(w,"task.late_ticks",n,"ticks",t->late_ticks,
            (bad & BAD_LATE) ? INVALID : q ? q : t->late_ticks ? GOOD : EMPTY);
    }
    if (d->caps & PROFILE_REQUEST) {
        run(w,"task.yields",n,"count",t->yields,(bad & BAD_YIELDS) ? OVERFLOW : q);
        run(w,"task.preempt",n,"count",t->preempt,(bad & BAD_PREEMPT) ? OVERFLOW : q);
        run(w,"task.slice",n,"count",t->slice,(bad & BAD_SLICE) ? OVERFLOW : q);
        population(w,n,"task.response_n","task.response_max",t->response_n,t->response_max,
                   (bad & BAD_RESPONSE) ? OVERFLOW : pair);
    }
}

static void heap_rows(struct writer *w, const struct pool_snapshot *s, const char *point,
                      enum quality q)
{
    row(w,"heap.live",0,point,"bytes",s->live,q,0,0);
    row(w,"heap.occupied",0,point,"bytes",s->occupied,q,0,0);
    row(w,"heap.free",0,point,"bytes",s->free_bytes,q,0,0);
    row(w,"heap.largest",0,point,"bytes",s->largest,q,0,0);
    row(w,"heap.holes",0,point,"count",s->holes,q,0,0);
    row(w,"heap.edges",0,point,"count",s->edges,q,0,0);
}

static void memory_rows(struct writer *w, const struct profile_data *d)
{
    const struct pool_record *m = &d->memory;
    if (d->caps & PROFILE_HEAP) {
        heap_rows(w,&m->open,"open",GOOD);
        heap_rows(w,&m->close,"close",m->close_valid ? GOOD : INVALID);
    }
    if (!(d->caps & PROFILE_ALLOC)) return;
    unsigned bad = m->overflow;
    enum quality q = m->changed ? INVALID : GOOD;
    run(w,"alloc.requested",0,"bytes",m->requested,(bad & BAD_TRAFFIC) ? OVERFLOW : q);
    run(w,"alloc.peak",0,"bytes",m->peak,(m->errors || !m->close_valid) ? INVALID : q);
    run(w,"alloc.new",0,"count",m->created,(bad & BAD_CREATED) ? OVERFLOW : q);
    run(w,"alloc.freed",0,"count",m->freed,(bad & BAD_FREED) ? OVERFLOW : q);
    run(w,"alloc.resizes",0,"count",m->resizes,(bad & BAD_RESIZES) ? OVERFLOW : q);
    run(w,"alloc.failures",0,"count",m->failures,(bad & BAD_FAILURES) ? OVERFLOW : q);
    run(w,"alloc.errors",0,"count",m->errors,(bad & BAD_ERRORS) ? OVERFLOW : GOOD);
}

bool profile_emit(profile_handle h, profile_sink sink, void *argument)
{
    if (!h || h != profile.generation || profile.phase != PROFILE_STOPPED || !sink)
        return false;
    profile.phase = PROFILE_EMITTING;
    struct writer w = {.sink=sink, .argument=argument, .crc=UINT32_MAX};
    const struct profile_data *d = &profile.data;
    if (d->count > PROFILE_SLOTS) w.failed = true;
    if (!w.failed) header(&w,d);
    if (!w.failed) window_rows(&w,d);
    for (unsigned n=1; !w.failed && n<=d->count; ++n) task_rows(&w,d,n);
    if (!w.failed) memory_rows(&w,d);
    if (!w.failed) {
        word(&w,"END"); word(&w,profile.token); number(&w,w.rows); number(&w,w.bytes);
        hex(&w,~w.crc,8);
        send_line(&w,TRAILER);
    }
    profile.phase = w.failed ? PROFILE_FAILED : PROFILE_REPORTED;
    return !w.failed;
}
#endif

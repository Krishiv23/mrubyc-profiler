/* Separate experiment binaries. Neither production OFF nor ordinary SUMMARY
 * links this code. No reset, arbitrary DWT writes or shared ownership. */
#include "profile_experiment.h"
#if defined(MRBC_EXPERIMENT_PAIR) || defined(MRBC_EXPERIMENT_QUALIFICATION)
#include "profile_internal.h"
#include "profile_hooks.h"
#include "main.h"
#include <string.h>

static bool result_line(const char *key, const char *token, uint32_t a, uint32_t b, uint32_t c)
{
    char line[80];
    size_t n = strlen(key);
    if (n > 16) return false;
    memcpy(line,key,n);
    line[n++]=' ';
    memcpy(line+n,token,32);
    n+=32;
    uint32_t values[3] = {a,b,c};
    for (unsigned i=0; i<3; ++i) {
        line[n++]=' ';
        for (unsigned j=8; j; --j)
            line[n++]="0123456789abcdef"[(values[i] >> (4*(j-1))) & 15];
    }
    line[n++]='\n';
    return profile_port_send(NULL,line,n);
}
#endif

#if defined(MRBC_EXPERIMENT_PAIR)
extern int mrbc_run(void);
static uint32_t bracket;
static enum tb_status status;

/* Identical outer read pair in both experiment binaries. The SUMMARY
 * session opens earlier and closes later, it never supplies the control. */
__attribute__((noinline)) int experiment_run(void)
{
    status = tb_observe().assurance;
    uint32_t first = DWT->CYCCNT;
    int rc = mrbc_run();
    bracket = DWT->CYCCNT - first;
    if (status == TB_OK) status = tb_observe().assurance;
    return rc;
}

void experiment_result(const char *token, int result)
{
    (void)result_line("PAIR",token,bracket,(uint32_t)result,status);
}

#ifdef MRBC_EXPERIMENT_PROBES
void experiment_costs(const char *token, const uint32_t values[6])
{
    if (result_line("SITE",token,values[0],values[1],values[2]))
        result_line("OUTPUT",token,values[3],values[4],values[5]);
}
#endif

#if !PROFILE_ENABLED
void experiment_off(void)
{
    char plan[38];
    if (!experiment_plan(plan) || memcmp(plan+32,"0000B\n",6)) return;
    uint32_t key = tb_lock();
    bool ok = profile_port_acquire();
    tb_unlock(key);
    if (!ok) return;
    int result = experiment_run();
    key = tb_lock();
    profile_port_release();
    tb_unlock(key);
    experiment_result(plan,result);
}
#endif
#endif

#if defined(MRBC_EXPERIMENT_QUALIFICATION)
/* One-shot diagnostic. Interrupt and hook timings include observation cost.
 * SysTick phase alone cannot distinguish a missed whole period. */
static struct {
    timebase clock;
    volatile bool calibrating, armed;
    bool report_lease, mask_live;
    volatile uint32_t services, wraps, max_gap, ticks, phase_max, mask_max;
    uint32_t mask_start, first, last, bytes_used, reporting;
    struct { uint32_t count, min, max; } sample[SITE_COUNT];
} trial;

void experiment_tick(void)
{
    if (trial.calibrating) {
        uint32_t previous = trial.clock.last;
        uint64_t elapsed;
        if (tb_read(&trial.clock,&elapsed) == TB_OK) {
            uint32_t gap = trial.clock.last - previous;
            if (gap > trial.max_gap) trial.max_gap = gap;
            if (trial.clock.last < previous) ++trial.wraps;
            ++trial.services;
        }
    } else if (trial.armed && profile.phase == PROFILE_ACTIVE) {
        uint32_t phase = SysTick->LOAD - SysTick->VAL;
        if (phase > trial.phase_max) trial.phase_max = phase;
        ++trial.ticks;
    }
}

uint32_t experiment_low(void)
{
    return trial.armed && profile.phase == PROFILE_ACTIVE ? DWT->CYCCNT : 0;
}

void experiment_sample(unsigned site, uint32_t first)
{
    if (!trial.armed || profile.phase != PROFILE_ACTIVE || site >= SITE_COUNT) return;
    uint32_t cost = DWT->CYCCNT - first;
    uint32_t saved = __get_PRIMASK();
    __disable_irq();
    if (!trial.sample[site].count || cost < trial.sample[site].min) trial.sample[site].min = cost;
    if (cost > trial.sample[site].max) trial.sample[site].max = cost;
    if (trial.sample[site].count != UINT32_MAX) ++trial.sample[site].count;
    __set_PRIMASK(saved);
}

void experiment_mask(bool begin)
{
    /* Both ends must be inside the same active lease. */
    if (begin) {
        trial.mask_live = trial.armed && profile.phase == PROFILE_ACTIVE;
        if (trial.mask_live) trial.mask_start = DWT->CYCCNT;
    } else if (trial.mask_live) {
        trial.mask_live = false;
        if (profile.phase != PROFILE_ACTIVE) return;
        uint32_t cycles = DWT->CYCCNT - trial.mask_start;
        if (cycles > trial.mask_max) trial.mask_max = cycles;
    }
}

/* Use a separately reserved MSP area only, leaving a guard below the live
 * frame. The linker reserves this space even in the presence of a heap. */
extern char _estack, _Min_Stack_Size;
static uintptr_t floor_mark, ceiling;
static const uint32_t paint=0xa5b63c29;
static bool mark_stack(void)
{
    uintptr_t top = (uintptr_t)&_estack, size = (uintptr_t)&_Min_Stack_Size;
    if (top != 0x20018000 || size != 8192 || (__get_CONTROL() & 3u)) return false;
    floor_mark = top-size;
    uint32_t saved = tb_lock();
    uintptr_t here = __get_MSP();
    bool safe = here <= top && here > floor_mark+256 && !(here & 3);
    if (safe) {
        ceiling = here-128;
        for (uintptr_t p=floor_mark; p<ceiling; p+=4) *(volatile uint32_t *)p = paint;
    }
    tb_unlock(saved);
    return safe;
}

bool experiment_setup(void)
{
    if (__get_PRIMASK() || SysTick->LOAD != PROFILE_HZ/1000-1) return false;
    uint32_t saved = tb_lock();
    bool owned = profile_port_acquire();
    trial.calibrating = owned && tb_begin(&trial.clock,PROFILE_HZ,PROFILE_EXT_GAP)==TB_OK;
    trial.first = trial.clock.last;
    tb_unlock(saved);
    if (!owned) return false;
    uint32_t start = HAL_GetTick();
    /* A full observed turn, bounded separately by HAL ticks and a spin cap. */
    uint64_t check=0;
    uint32_t previous=trial.first;
    for (uint32_t i=0; trial.calibrating && i<500000000u; ++i) {
        uint32_t now=DWT->CYCCNT;
        check+=(uint32_t)(now-previous);
        previous=now;
        if (check > UINT32_MAX + (uint64_t)(PROFILE_HZ/100) ||
            HAL_GetTick()-start > 65000) break;
    }
    saved=tb_lock();
    trial.calibrating=false;
    uint64_t elapsed=0;
    bool ok = tb_close(&trial.clock,&elapsed)==TB_OK;
    trial.last=trial.clock.last;
    check+=(uint32_t)(trial.last-previous);
    profile_port_release();
    tb_unlock(saved);
    if (!ok || elapsed!=check || elapsed<=UINT32_MAX || !trial.wraps ||
        !trial.services || !mark_stack()) return false;
    trial.armed=true;
    return true;
}

void experiment_disarm(void)
{
    trial.armed=false;
    /* New lease for report cost, never part of the scheduler window. */
    trial.report_lease=profile_port_acquire();
    if (trial.report_lease) trial.reporting=DWT->CYCCNT;
}

/* Post-run fault injection uses a second, local-only transaction. It never
 * touches a runtime queue, changes the application frame or sends synthetic
 * metrics. Exercise eight lifetime slots with a repeatedly reused address. */
static bool refuse(void *context, const char *bytes, unsigned length)
{
    (void)bytes;
    (void)length;
    unsigned *attempts = context;
    return ++*attempts == 1;
}

static bool self_check(const char *token)
{
    char local[33];
    memcpy(local,token,33);
    local[0] = local[0]=='1' ? '2' : '1';
    profile_handle h=profile_prepare(local,PROFILE_WINDOW|PROFILE_VM,PROFILE_UNQUALIFIED);
    if (!h || !profile_begin(h)) return false;
    unsigned attempts=0, initial=profile.data.count;
    for (unsigned n=initial; n<=PROFILE_SLOTS; ++n) {
        profile_register(&attempts,0,0);
        profile_retire(&attempts);
    }
    profile_invalidate(TB_RESET);
    if (!profile_finish(h,-1)) return false;
    bool ok=initial==5 && profile.data.count==PROFILE_SLOTS && profile.data.loss==1 &&
            profile.data.clock.state==TB_RESET && !profile_emit(h,refuse,&attempts) &&
            attempts==2 && profile.phase==PROFILE_FAILED;
    return profile_release(h) && ok &&
        result_line("BOUNDARY",token,profile.data.count,profile.data.loss,attempts);
}

void experiment_report(const char *session_id)
{
    if (!trial.report_lease) return;
    uint32_t duration=DWT->CYCCNT-trial.reporting;
    bool ok=tb_observe().assurance==TB_OK;
    profile_port_release();
    trial.report_lease=false;
    if (!session_id || !ok) return;
    char token[33];
    memcpy(token,session_id,33);
    uintptr_t p=floor_mark;
    while (p<ceiling && *(volatile uint32_t *)p==paint) p+=4;
    trial.bytes_used=(uintptr_t)&_estack-p;
    if (!result_line("TURN",token,trial.first,trial.last,trial.wraps) ||
        !result_line("SERVICE",token,trial.services,trial.max_gap,trial.clock.elapsed>>32) ||
        !result_line("TICK",token,trial.ticks,trial.phase_max,trial.mask_max)) return;
    const char *keys[SITE_COUNT]={"ENTER","RETURN","MOVE","COMMIT","HEARTBEAT","INTENT"};
    for (unsigned i=0;i<SITE_COUNT;++i)
        if (!result_line(keys[i],token,trial.sample[i].count,trial.sample[i].min,
                          trial.sample[i].max)) return;
    if (!self_check(token)) return;
    (void)result_line("DONE",token,trial.bytes_used,duration,(uint32_t)trial.clock.elapsed);
}
#endif

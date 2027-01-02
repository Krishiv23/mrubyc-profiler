#include "observe.h"
#if OBS_ENABLED
#include "profile_experiment.h"
#include <stdio.h>
#include <string.h>

#ifndef OBS_LIMIT
#define OBS_LIMIT 512
#endif
#ifndef OBS_PERIOD
#define OBS_PERIOD 1
#endif
#ifndef OBS_ID
#define STRING_(x) #x
#define STRING(x) STRING_(x)
#define OBS_ID STRING(MRBC_OBS_RECIPE)
#endif
_Static_assert(sizeof(OBS_ID)==65 && OBS_LIMIT>0 && OBS_LIMIT<=2048 &&
               OBS_PERIOD>0 && OBS_PERIOD<=65535, "invalid observation configuration");

extern int mrbc_run(void);
static struct { const void *task; uintptr_t base; uint32_t size; } images[5];
static unsigned tasks;
#ifdef MRBC_EXPERIMENT_PROBES
/* Separate diagnostic image. Include IRQ interference and the read bracket.
 * No probe counters or internal DWT reads enter ordinary PAIR comparisons. */
#include "main.h"
extern void experiment_costs(const char *token, const uint32_t values[6]);
static uint32_t costs[6];
static void site_cost(uint32_t begin)
{
    uint32_t elapsed = DWT->CYCCNT - begin;
    if (costs[0] == UINT32_MAX) return;
    if (!costs[0] || elapsed < costs[1]) costs[1] = elapsed;
    if (elapsed > costs[2]) costs[2] = elapsed;
    ++costs[0];
}
#endif
static volatile bool running;
static volatile uint32_t used, lost, outside, invalid;

void obs_bind(unsigned n, const void *task, const uint8_t *code)
{
    images[n].task = task;
    images[n].base = (uintptr_t)code;
    images[n].size = ((uint32_t)code[8]<<24) | ((uint32_t)code[9]<<16) |
                     ((uint32_t)code[10]<<8) | code[11];
    tasks = n + 1;
}

static unsigned task_id(const void *task)
{
    for (unsigned i=0; i<tasks; i++) if (images[i].task == task) return i+1;
    return 0;
}

static void increment(volatile uint32_t *value)
{
    if (*value != UINT32_MAX) ++*value;
    else invalid = UINT32_MAX;
}

#if MRBC_PROFILE_MODE == PROFILE_HOTSPOT
#define KIND "H"
#define RATE 1000
const uint8_t *volatile obs_pc;
static volatile unsigned owner;
static unsigned phase;
static struct { uintptr_t pc; unsigned task; } observations[OBS_LIMIT];

void obs_enter(const void *task) { obs_pc = NULL; owner = task_id(task); }

/* Only SysTick writes the buffer. Resolve addresses after the VM stops. */
static inline void sample(void)
{
    if (!running || ++phase < OBS_PERIOD) return;
    phase = 0;
    uintptr_t pc = (uintptr_t)obs_pc;
    if (!pc) { increment(&outside); return; }
    if (!owner) { increment(&invalid); return; }
    if (used == OBS_LIMIT) { increment(&lost); return; }
    observations[used].pc = pc;
    observations[used].task = owner;
    ++used;
}

void obs_tick(void)
{
#ifdef MRBC_EXPERIMENT_PROBES
    if (!running) return;
    uint32_t first = DWT->CYCCNT;
    sample();
    site_cost(first);
#else
    sample();
#endif
}
#else
#define KIND "T"
#define RATE PROFILE_HZ
static timebase epoch;
static struct { uint32_t time; uint8_t task, event; } observations[OBS_LIMIT];

static bool timestamp(uint64_t *t)
{
    if (tb_read(&epoch,t) == TB_OK && *t <= UINT32_MAX) return true;
    invalid = 1;
    return false;
}

void obs_tick(void)
{
    uint64_t t;
    if (running) timestamp(&t);
}

void obs_event_record(const void *task, enum obs_event event)
{
    if (!running) return;
    uint32_t key = tb_lock();
#ifdef MRBC_EXPERIMENT_PROBES
    uint32_t first = DWT->CYCCNT;
#endif
    uint64_t t;
    unsigned id = task_id(task);
    if (!id) invalid = 1;
    else if (used == OBS_LIMIT) increment(&lost);
    else if (timestamp(&t)) {
        observations[used].time = (uint32_t)t;
        observations[used].task = id;
        observations[used].event = event;
        ++used;
    }
#ifdef MRBC_EXPERIMENT_PROBES
    site_cost(first);
#endif
    tb_unlock(key);
}
#endif

/* CRC covers exact header and indexed rows, including LF. */
static uint32_t crc;
static bool send_line(char *line, int length)
{
    if (length <= 0 || length >= 160) return false;
    for (int i=0; i<length; ++i) {
        crc ^= (uint8_t)line[i];
        for (unsigned bit=0; bit<8; ++bit)
            crc = (crc>>1) ^ ((crc&1) ? 0xedb88320u : 0);
    }
#ifdef MRBC_EXPERIMENT_PROBES
    uint32_t first = DWT->CYCCNT;
    bool ok = profile_port_send(NULL,line,(unsigned)length);
    costs[5] += DWT->CYCCNT - first;
    return ok;
#else
    return profile_port_send(NULL,line,(unsigned)length);
#endif
}

static void emit(int rc)
{
    char line[160];
    crc = UINT32_MAX;
    if (!send_line(line,snprintf(line,sizeof line,
        "OBS1 " KIND " " OBS_ID " %u %u %u %lu %lu %lu %lu %lu %d\n",
        tasks,OBS_LIMIT,OBS_PERIOD,(unsigned long)RATE,(unsigned long)used,
        (unsigned long)lost,(unsigned long)outside,(unsigned long)invalid,rc))) return;
    for (unsigned i=0; i<used; i++) {
        unsigned subject = observations[i].task;
#if MRBC_PROFILE_MODE == PROFILE_HOTSPOT
        unsigned detail = 0;
        uint32_t value = 0;
        for (unsigned k=0; k<tasks; k++) {
            uintptr_t delta = observations[i].pc-images[k].base;
            if (delta < images[k].size) { detail=k+1; value=delta; break; }
        }
#else
        unsigned detail = observations[i].event;
        uint32_t value = observations[i].time;
#endif
        if (!send_line(line,snprintf(line,sizeof line,"O %u %u %u %lu\n",
                       i,subject,detail,(unsigned long)value))) return;
    }
    send_line(line,snprintf(line,sizeof line,"END1 %lu %08lx\n",(unsigned long)used,(unsigned long)~crc));
}

void obs_run(void)
{
#if defined(MRBC_EXPERIMENT_PAIR)
    char plan[38];
    if (!experiment_plan(plan) || memcmp(plan+32,"0000B\n",6)) return;
#endif
#if MRBC_PROFILE_MODE == PROFILE_TRACE || defined(MRBC_EXPERIMENT_PAIR)
    uint32_t key = tb_lock();
    bool ok = profile_port_acquire();
    tb_unlock(key);
    if (!ok) return;
#endif
#ifdef MRBC_EXPERIMENT_PROBES
    uint32_t prep = DWT->CYCCNT;
#endif
#if MRBC_PROFILE_MODE == PROFILE_TRACE
    if (tb_begin(&epoch, PROFILE_HZ, PROFILE_HZ) != TB_OK) {
        key = tb_lock();
        profile_port_release();
        tb_unlock(key);
        return;
    }
#endif
#if MRBC_PROFILE_MODE == PROFILE_HOTSPOT
    obs_pc = NULL; /* discard library initialization */
#endif
#ifdef MRBC_EXPERIMENT_PROBES
    costs[3] = DWT->CYCCNT - prep;
#endif
    running = true;
#ifdef MRBC_EXPERIMENT_PAIR
    int rc = experiment_run();
#else
    int rc = mrbc_run();
#endif
    running = false;
#ifdef MRBC_EXPERIMENT_PROBES
    uint32_t reporting = DWT->CYCCNT;
#endif
#if MRBC_PROFILE_MODE == PROFILE_TRACE
    uint64_t end;
    if (tb_close(&epoch,&end) != TB_OK || end > UINT32_MAX) invalid = 1;
#endif
#if MRBC_PROFILE_MODE == PROFILE_TRACE || defined(MRBC_EXPERIMENT_PAIR)
#ifdef MRBC_EXPERIMENT_PROBES
    emit(rc);
    costs[4] = DWT->CYCCNT - reporting - costs[5];
    bool valid = tb_observe().assurance == TB_OK;
#endif
    key = tb_lock();
    profile_port_release();
    tb_unlock(key);
#endif
#ifndef MRBC_EXPERIMENT_PROBES
    emit(rc);
#endif
#ifdef MRBC_EXPERIMENT_PAIR
    experiment_result(plan,rc);
#ifdef MRBC_EXPERIMENT_PROBES
    if (valid) experiment_costs(plan,costs);
#endif
#endif
}
#endif

/* CubeIDE retains the legacy linker option for CLI-selected workloads. */
#ifdef OBS_CUSTOM
struct VM;
extern int __real_mrbc_vm_run(struct VM *);
int __wrap_mrbc_vm_run(struct VM *vm) { return __real_mrbc_vm_run(vm); }
#endif

#ifndef MRBC_PROFILE_INTERNAL_H
#define MRBC_PROFILE_INTERNAL_H
#include "profile_session.h"
#include <stddef.h>
#if PROFILE_ENABLED

enum task_errors {
    BAD_CALLS=1, BAD_COMPLETED=2, BAD_EXCEPTIONS=4, BAD_CYCLES=8,
    BAD_OUTCOME=16, CUT_CALL=32, BAD_STATES=64, BAD_READY=128, BAD_WAKE=256,
    BAD_CENSORED=512, BAD_LATE=1024, BAD_YIELDS=2048, BAD_PREEMPT=4096,
    BAD_SLICE=8192, BAD_RESPONSE=16384
};
enum vm_errors { BAD_DISPATCHES=1, BAD_MISSES=2, BAD_CHANGES=4, BAD_ORDER=8, BAD_IDLE=16 };

struct task_record {
    uint64_t cycles, since, residence[5], ready_max, wake_max, response_max;
    uint32_t ready_n, wake_n, censored, late_ticks, yields, preempt, slice, response_n;
    bool seeded_ready, wake, deadline_known;
    uint32_t calls, completed, exceptions, errors;
    const void *tcb;
    uint8_t key, state, reason;
};

struct vm_record {
    uint64_t entered, request_at, idle, idle_since;
    bool requested, idling;
    const void *open;
    uint32_t dispatches, unmatched, changes, pairs, errors;
    uint8_t owner, previous;
};

enum pool_errors {
    BAD_TRAFFIC=1, BAD_CREATED=2, BAD_FREED=4, BAD_RESIZES=8, BAD_FAILURES=16, BAD_ERRORS=32
};
struct pool_snapshot {
    uint32_t live, occupied, free_bytes, largest, holes, edges;
};
struct pool_record {
    uint64_t requested;
    struct pool_snapshot open, close;
    uint32_t pool, arena, header, peak, live;
    uint32_t created, freed, resizes, failures, errors, overflow;
    bool changed, close_valid;
};
bool profile_geometry(struct pool_record *m);
bool profile_walk(struct pool_snapshot *out);
bool profile_memory_begin(void);
void profile_memory_finish(void);

struct profile_data {
    struct pool_record memory;
    struct task_record task[PROFILE_SLOTS];
    struct vm_record vm;
    uint8_t count;
    timebase clock;
    int outcome;
    uint32_t loss;
    uint8_t caps, service;
    bool loss_overflow;
};

struct profile_session {
    struct profile_data data;
    const void *workload[5];
    char token[33];
    profile_handle generation;
    volatile enum profile_phase phase;
};

extern struct profile_session profile;
bool profile_port_send(void *unused, const char *bytes, unsigned length);
bool profile_port_receive(char *bytes, unsigned length);
profile_handle profile_application_prepare(const void *const tasks[5]);
bool profile_port_acquire(void);
void profile_port_release(void);
uint64_t profile_now(void); /* under the outer lock, active session only */

/* Only called while disarmed. Setup is single-threaded. A tick during
 * traversal invalidates the inventory attempt. */
bool profile_inventory(void);
uint32_t profile_tick_epoch(void);
bool profile_seed(const void *tcb, uint8_t state, uint8_t reason);
void profile_close_tasks(uint64_t end);

static inline void profile_lost(void)
{
    if (profile.data.loss == UINT32_MAX) profile.data.loss_overflow = true;
    else ++profile.data.loss;
}
static inline void profile_inc(uint32_t *counter, uint32_t *errors, uint32_t bit)
{
    if (*counter == UINT32_MAX) *errors |= bit;
    else ++*counter;
}
static inline void profile_add(uint64_t *counter, uint64_t amount, uint32_t *errors, uint32_t bit)
{
    if (UINT64_MAX - *counter < amount) {
        *counter = UINT64_MAX;
        *errors |= bit;
    } else *counter += amount;
}

static inline bool profile_active(unsigned cap)
{
    return profile.phase == PROFILE_ACTIVE && (profile.data.caps & cap);
}
#endif
#endif

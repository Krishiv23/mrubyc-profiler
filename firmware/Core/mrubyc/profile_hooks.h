#ifndef MRBC_PROFILE_HOOKS_H
#define MRBC_PROFILE_HOOKS_H
#include "profile_config.h"
#include "profile_experiment.h"

/* No arguments (including side effects) survive removal. */
#if PROFILE_ENABLED
#include <stdint.h>
void profile_heartbeat(void);
void profile_pool_change(void);
void profile_register(const void *tcb, uint8_t state, uint8_t reason);
void profile_retire(const void *tcb);
void profile_enter(const void *tcb);
void profile_leave(const void *tcb, int result);
#define PROFILE_HOOK(fn, ...) fn(__VA_ARGS__)
#else
#define PROFILE_HOOK(...) ((void)0)
#endif
#if PROFILE_HAS(PROFILE_STATE)
#include "profile_clock.h"
enum profile_edge { PROF_MOVE, PROF_SLEEP, PROF_TIMER, PROF_WAKE, PROF_CLEAR };
enum profile_intent { PROF_YIELD, PROF_PREEMPT, PROF_SLICE };
void profile_transition(const void *task, uint8_t state, uint8_t reason,
                        enum profile_edge edge, uint32_t tick, uint32_t deadline);
void profile_request(const void *task, enum profile_intent kind);
void profile_idle(bool entering);
#define PROFILE_STATE_HOOK(fn, ...) EXPERIMENT_PROBE(SITE_MOVE,fn(__VA_ARGS__))
#else
#define PROFILE_STATE_HOOK(...) ((void)0)
#endif
#define PROFILE_MOVE(t) PROFILE_STATE_HOOK(profile_transition, (t), (t)->state, (t)->reason, PROF_MOVE, 0, 0)
#if PROFILE_HAS(PROFILE_REQUEST)
#define PROFILE_INTENT(t,k) EXPERIMENT_PROBE(SITE_INTENT,profile_request((t), (k)))
#else
#define PROFILE_INTENT(...) ((void)0)
#endif
#if PROFILE_HAS(PROFILE_ALLOC)
enum profile_op { PROF_NEW, PROF_FREE, PROF_RESIZE };
void profile_resize_attempt(void);
void profile_failure(void);
void profile_commit(enum profile_op op, uint32_t requested, uint32_t old_size, uint32_t new_size);
#define PROFILE_ALLOC_HOOK(fn, ...) EXPERIMENT_PROBE(SITE_COMMIT,fn(__VA_ARGS__))
#else
#define PROFILE_ALLOC_HOOK(...) ((void)0)
#endif
#endif

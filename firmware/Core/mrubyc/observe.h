#ifndef MRBC_OBSERVE_H
#define MRBC_OBSERVE_H
#include "profile_config.h"

#if OBS_ENABLED
#include <stdint.h>
#if defined(MRBC_NO_TIMER) || defined(__EMSCRIPTEN__)
#error "Observation requires the timer scheduler"
#endif
void obs_bind(unsigned n, const void *task, const uint8_t *code);
void obs_run(void);
void obs_tick(void);
#define OBS_TICK() obs_tick()
#else
#define OBS_TICK() ((void)0)
#endif

#if MRBC_PROFILE_MODE == PROFILE_TRACE
enum obs_event { DISPATCH, ENTER_VM, LEAVE_VM, YIELDING, REQUEST, SLICE, SLEEPING,
                 MUTEX_WAIT, JOIN_WAIT, SUSPEND, BLOCK, READY, DONE, TERMINATE, ERROR_STOP };
void obs_event_record(const void *task, enum obs_event event);
#define TRACE(t,e) obs_event_record(t,e)
#else
#define TRACE(t,e) ((void)0)
#endif
#if MRBC_PROFILE_MODE == PROFILE_HOTSPOT
extern const uint8_t *volatile obs_pc;
void obs_enter(const void *task);
#define OBS_ENTER(t) obs_enter(t)
#define OBS_LEAVE(t) (obs_pc = 0)
#else
#define OBS_ENTER(t) TRACE(t, ENTER_VM)
#define OBS_LEAVE(t) TRACE(t, LEAVE_VM)
#endif
#endif

#ifndef MRBC_PROFILE_SESSION_H
#define MRBC_PROFILE_SESSION_H
#include "profile_config.h"
#if PROFILE_ENABLED
#include "profile_clock.h"

#define PROFILE_EXT_GAP 84000000u

/* BOUNDED and EXTENDED require independent assurance for the run. */
enum profile_service { PROFILE_UNQUALIFIED, PROFILE_BOUNDED, PROFILE_EXTENDED };
enum profile_phase { PROFILE_FREE, PROFILE_PREPARED, PROFILE_ACTIVE,
                     PROFILE_CLOSING, PROFILE_STOPPED, PROFILE_EMITTING,
                     PROFILE_REPORTED, PROFILE_FAILED };
struct profile_data;
typedef uint32_t profile_handle;
typedef bool (*profile_sink)(void *argument, const char *bytes, unsigned length);

/* Privileged thread only, one coordinator. Zero is never a valid handle.
 * A token is exactly 32 lowercase hex digits plus NUL. The host owns uniqueness. */
profile_handle profile_prepare(const char *token, unsigned effective, enum profile_service service);
/* The selected five-workload application passes handles in creation order. */
bool profile_bind(profile_handle handle, const void *const workload[5]);
bool profile_begin(profile_handle handle);
bool profile_finish(profile_handle handle, int scheduler_result);
const struct profile_data *profile_snapshot(profile_handle handle);
bool profile_emit(profile_handle handle, profile_sink write, void *argument);
bool profile_release(profile_handle handle);
/* Notify before a discontinuity, including known tick-service loss. */
void profile_invalidate(enum tb_status reason);
void profile_heartbeat(void);
#endif
#endif

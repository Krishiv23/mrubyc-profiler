#include "profile_internal.h"
#if PROFILE_ENABLED
#include <string.h>

struct profile_session profile;

static bool valid_token(const char *s)
{
    bool nonzero = false;
    if (!s) return false;
    for (unsigned i = 0; i < 32; ++i) {
        if (!(('0' <= s[i] && s[i] <= '9') || ('a' <= s[i] && s[i] <= 'f'))) return false;
        nonzero |= s[i] != '0';
    }
    return nonzero && !s[32] && memcmp(s, profile.token, 32) != 0;
}

profile_handle profile_prepare(const char *token, unsigned caps, enum profile_service service)
{
    if (profile.phase != PROFILE_FREE || profile.generation == UINT32_MAX ||
        !PROFILE_VALID(caps) || (caps & ~MRBC_PROFILE_MASK) ||
        (unsigned)service > PROFILE_EXTENDED || !valid_token(token)) return 0;
    /* No producer may touch the payload until begin publishes ACTIVE. */
    memset(&profile.data, 0, sizeof profile.data);
    memset(profile.workload, 0, sizeof profile.workload);
    memcpy(profile.token, token, sizeof profile.token);
    profile.data.caps = (uint8_t)caps;
    profile.data.service = service;
    ++profile.generation;
    profile.phase = PROFILE_PREPARED;
    return profile.generation;
}

bool profile_bind(profile_handle h, const void *const tasks[5])
{
    if (profile.phase != PROFILE_PREPARED || h != profile.generation || !tasks) return false;
    for (unsigned i=0; i<5; ++i) {
        if (!tasks[i]) return false;
        for (unsigned j=0; j<i; ++j) if (tasks[i] == tasks[j]) return false;
    }
    memcpy(profile.workload, tasks, sizeof profile.workload);
    return true;
}

static void check_total(timebase *c)
{
    if (profile.data.service != PROFILE_EXTENDED && c->elapsed > UINT32_MAX)
        tb_invalidate(c, TB_GAP);
}

uint64_t profile_now(void)
{
    timebase *c = &profile.data.clock;
    uint64_t at = c->elapsed;
    if (tb_read(c, &at) == TB_OK) check_total(c);
    /* Internal monotone placeholder after failure. All cycle rows are invalid. */
    return at;
}

bool profile_begin(profile_handle h)
{
    if (profile.phase != PROFILE_PREPARED || profile.generation != h) return false;
    struct profile_data *d = &profile.data;
    if (!profile_memory_begin()) {
        profile.phase = PROFILE_FAILED;
        return false;
    }
    /* No application task or allocator mutation during setup. SysTick can
     * still wake a waiter. Retry the bounded inventory outside the lock. */
    uint32_t key;
    for (unsigned attempt=0;; ++attempt) {
        uint32_t tick = profile_tick_epoch();
        bool complete = profile_inventory();
        key = tb_lock();
        if (complete && tick == profile_tick_epoch()) break;
        tb_unlock(key);
        if (attempt == 2) {
            profile.phase = PROFILE_FAILED;
            return false;
        }
        memset(d->task, 0, sizeof d->task);
        d->count = d->loss = 0;
        d->loss_overflow = false;
    }
    bool owned = profile_port_acquire();
    bool ok = owned && tb_begin(&d->clock, PROFILE_HZ,
        d->service == PROFILE_EXTENDED ? PROFILE_EXT_GAP : UINT32_MAX) == TB_OK;
    if (!ok && owned) profile_port_release();
    profile.phase = ok ? PROFILE_ACTIVE : PROFILE_FAILED;
    tb_unlock(key);
    return ok;
}

void profile_heartbeat(void)
{
    if (profile.phase != PROFILE_ACTIVE || profile.data.service != PROFILE_EXTENDED) return;
    uint32_t key = tb_lock();
    if (profile.phase == PROFILE_ACTIVE) (void)profile_now();
    tb_unlock(key);
}

void profile_invalidate(enum tb_status reason)
{
    uint32_t key = tb_lock();
    if (profile.phase == PROFILE_ACTIVE) tb_invalidate(&profile.data.clock, reason);
    tb_unlock(key);
}

bool profile_finish(profile_handle h, int result)
{
    if (profile.phase != PROFILE_ACTIVE || profile.generation != h) return false;
    struct profile_data *d = &profile.data;
    uint32_t key = tb_lock();
    uint64_t end = d->clock.elapsed;
    if (tb_close(&d->clock, &end) == TB_OK) {
        if (d->service == PROFILE_UNQUALIFIED) d->clock.state = TB_DISCONTINUITY;
        else if (d->service == PROFILE_BOUNDED && end > UINT32_MAX) d->clock.state = TB_GAP;
    }
    profile.phase = PROFILE_CLOSING;
    profile_port_release();
    tb_unlock(key);
    /* No active writes after the atomic cut. Close clipped intervals off-lock. */
    profile_close_tasks(end);
    profile_memory_finish();
    d->outcome = result;
    profile.phase = PROFILE_STOPPED;
    return true;
}

const struct profile_data *profile_snapshot(profile_handle h)
{
    return h && profile.generation == h &&
        (profile.phase == PROFILE_STOPPED || profile.phase == PROFILE_REPORTED) ?
        &profile.data : NULL;
}

bool profile_release(profile_handle h)
{
    if (profile.generation != h || !(profile.phase == PROFILE_STOPPED ||
        profile.phase == PROFILE_PREPARED || profile.phase == PROFILE_REPORTED ||
        profile.phase == PROFILE_FAILED)) return false;
    profile.phase = PROFILE_FREE;
    return true;
}
#endif

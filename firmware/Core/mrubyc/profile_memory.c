#include "profile_internal.h"
#if PROFILE_ENABLED
#include "profile_hooks.h"

/* Thread allocator only. No interrupt path observes these fields until frozen. */
static void accounting_error(struct pool_record *m)
{
    profile_inc(&m->errors, &m->overflow, BAD_ERRORS);
}

bool profile_memory_begin(void)
{
    struct pool_record *m = &profile.data.memory;
    if (!profile_geometry(m)) return false;
#if PROFILE_HAS(PROFILE_HEAP)
    if (profile.data.caps & PROFILE_HEAP) {
        if (!profile_walk(&m->open)) return false;
        m->peak = m->live = m->open.live;
    }
#endif
    return true;
}

void profile_memory_finish(void)
{
#if PROFILE_HAS(PROFILE_HEAP)
    struct pool_record *m = &profile.data.memory;
    if (!(profile.data.caps & PROFILE_HEAP)) return;
    m->close_valid = !m->changed && profile_walk(&m->close);
    if ((profile.data.caps & PROFILE_ALLOC) && !m->changed &&
        (!m->close_valid || m->close.live != m->live)) accounting_error(m);
#endif
}

void profile_pool_change(void)
{
    struct pool_record *m = &profile.data.memory;
    if (profile_active(PROFILE_HEAP) && !m->changed) {
        m->changed = true;
        if (profile.data.caps & PROFILE_ALLOC) accounting_error(m);
    }
}

#if PROFILE_HAS(PROFILE_ALLOC)
void profile_resize_attempt(void)
{
    if (!profile_active(PROFILE_ALLOC)) return;
    struct pool_record *m = &profile.data.memory;
    if (!m->changed) profile_inc(&m->resizes, &m->overflow, BAD_RESIZES);
}

void profile_failure(void)
{
    if (!profile_active(PROFILE_ALLOC)) return;
    struct pool_record *m = &profile.data.memory;
    if (!m->changed) profile_inc(&m->failures, &m->overflow, BAD_FAILURES);
}

void profile_commit(enum profile_op op, uint32_t requested, uint32_t old_size, uint32_t new_size)
{
    if (!profile_active(PROFILE_ALLOC)) return;
    struct pool_record *m = &profile.data.memory;
    if (m->changed) return;
    if (op == PROF_NEW) profile_inc(&m->created, &m->overflow, BAD_CREATED);
    if (op == PROF_FREE) profile_inc(&m->freed, &m->overflow, BAD_FREED);
    else profile_add(&m->requested, requested, &m->overflow, BAD_TRAFFIC);
    if (old_size > m->live || m->live > m->arena ||
        new_size > m->arena - (m->live - old_size)) {
        accounting_error(m);
        return;
    }
    m->live = (m->live - old_size) + new_size;
    if (m->live > m->peak) m->peak = m->live;
}
#endif
#endif

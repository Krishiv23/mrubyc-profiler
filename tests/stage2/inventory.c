/* Synthetic event fixtures have no scheduler. Integration tests link rrt0.c. */
#include "profile_internal.h"
uint32_t synthetic_epoch, interrupts;
uint32_t profile_tick_epoch(void) { return synthetic_epoch; }
bool profile_inventory(void)
{
    if (interrupts) {
        synthetic_epoch++;
        interrupts--;
    }
    return true;
}
/* Non-allocator units only. Full workloads use alloc.c and its own geometry. */
#ifndef TEST_REAL_POOL
bool profile_geometry(struct pool_record *m)
{
    m->pool=30720; m->arena=30376; m->header=4;
    return true;
}
bool profile_walk(struct pool_snapshot *out) { (void)out; return false; }
#endif

#include "profile_internal.h"
#include "profile_experiment.h"
#if PROFILE_ENABLED || defined(MRBC_EXPERIMENT_PAIR)
#ifndef MRBC_PROFILE_TAG
#error "SUMMARY requires the isolated pre-link recipe identity"
#endif
#define PROFILE_STRING_(word) #word
#define PROFILE_STRING(word) PROFILE_STRING_(word)
static const char hello[] = "BUILD " PROFILE_STRING(MRBC_PROFILE_TAG) "\n";
_Static_assert(sizeof hello == 6+65+1+1, "profile tag must be p followed by a SHA-256");

/* One bounded transaction before timing. Reject partial input and never
 * substitute a target-generated session ID or an implicit service guarantee. */
bool experiment_plan(char plan[38])
{
    if (!profile_port_send(NULL, hello, sizeof hello-1) ||
        !profile_port_receive(plan, 38) || plan[37] != '\n') return 0;
    bool nonzero = false;
    for (unsigned i=0; i<32; ++i) {
        if (!(('0' <= plan[i] && plan[i] <= '9') || ('a' <= plan[i] && plan[i] <= 'f')))
            return false;
        nonzero |= plan[i] != '0';
    }
    return nonzero;
}
#endif

#if PROFILE_ENABLED
profile_handle profile_application_prepare(const void *const tasks[5])
{
    char plan[38];
    if (!experiment_plan(plan)) return 0;
#if defined(MRBC_EXPERIMENT_PAIR)
    if (plan[36] != 'B') return 0;
#endif
    unsigned caps = 0;
    for (unsigned i=32; i<36; ++i) {
        char c = plan[i];
        if ('0' <= c && c <= '9') caps = caps*16 + (unsigned)(c-'0');
        else if ('a' <= c && c <= 'f') caps = caps*16 + (unsigned)(c-'a'+10);
        else return 0;
    }
    enum profile_service service;
    switch (plan[36]) {
    case 'U': service = PROFILE_UNQUALIFIED; break;
    case 'B': service = PROFILE_BOUNDED; break;
    case 'E': service = PROFILE_EXTENDED; break;
    default: return 0;
    }
    plan[32] = 0;
    profile_handle h = profile_prepare(plan, caps, service);
    if (h && !profile_bind(h, tasks)) {
        profile_release(h);
        return 0;
    }
    return h;
}
#endif

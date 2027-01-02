/* One producer per image. No new switch preserves the legacy image. */
#ifndef MRBC_PROFILE_CONFIG_H
#define MRBC_PROFILE_CONFIG_H
#include "../mrubyc_src/profiler_config.h"

#define PROFILE_LEGACY (-1)
#define PROFILE_OFF 0
#define PROFILE_SUMMARY 1
#define PROFILE_HOTSPOT 2
#define PROFILE_TRACE 3
#define OBS_ENABLED (MRBC_PROFILE_MODE == PROFILE_HOTSPOT || MRBC_PROFILE_MODE == PROFILE_TRACE)
#define PROFILE_WINDOW   1u
#define PROFILE_VM       2u
#define PROFILE_STATE    4u
#define PROFILE_LATENCY  8u
#define PROFILE_REQUEST 16u
#define PROFILE_HEAP    32u
#define PROFILE_ALLOC   64u
#define PROFILE_ALL    127u

#define PROFILE_VALID(m) (((m) + 0ULL) <= PROFILE_ALL && \
    ((m) & (PROFILE_WINDOW|PROFILE_VM)) == (PROFILE_WINDOW|PROFILE_VM) && \
    (!((m) & (PROFILE_LATENCY|PROFILE_REQUEST)) || ((m) & PROFILE_STATE)) && \
    (!((m) & PROFILE_ALLOC) || ((m) & PROFILE_HEAP)))

#ifndef MRBC_PROFILE_MODE
#define MRBC_PROFILE_MODE PROFILE_LEGACY
#else
/* Also check C constant expressions. An unknown token must not become OFF. */
#if MRBC_PROFILE_MODE != PROFILE_OFF && MRBC_PROFILE_MODE != PROFILE_SUMMARY && !OBS_ENABLED
#error "unsupported profile mode"
#endif
typedef char profile_mode_check[(MRBC_PROFILE_MODE == PROFILE_OFF ||
                               MRBC_PROFILE_MODE == PROFILE_SUMMARY || OBS_ENABLED) ? 1 : -1];
#if defined(MRBC_USE_ALLOC_PROF) || MRBC_ENABLE_OPCODE_COUNTING || MRBC_ENABLE_OPCODE_CYCLE_PROFILING || \
    MRBC_ENABLE_TASK_PROFILING || MRBC_ENABLE_SCHEDULER_PROFILING || \
    MRBC_ENABLE_ALLOC_EVENT_PROFILING || MRBC_ENABLE_MEMORY_REPORT || \
    MRBC_ENABLE_MEMORY_VALIDATION
#error "new profile requires disabled legacy producers"
#endif
#endif
#ifndef MRBC_PROFILE_MASK
#if MRBC_PROFILE_MODE == PROFILE_SUMMARY
#define MRBC_PROFILE_MASK 127
#else
#define MRBC_PROFILE_MASK 0
#endif
#endif
#if MRBC_PROFILE_MODE == PROFILE_SUMMARY
#if !PROFILE_VALID(MRBC_PROFILE_MASK)
#error "invalid SUMMARY mask"
#endif
typedef char profile_mask_check[PROFILE_VALID(MRBC_PROFILE_MASK) ? 1 : -1];
#else
#if MRBC_PROFILE_MASK
#error "profile mask requires SUMMARY"
#endif
typedef char profile_mask_check[(MRBC_PROFILE_MASK == 0) ? 1 : -1];
#endif

#if OBS_ENABLED && !defined(OBS_ID) && !defined(MRBC_OBS_RECIPE)
#error "unsupported profile without observation identity"
#endif
#define PROFILE_ENABLED (MRBC_PROFILE_MODE == PROFILE_SUMMARY)
#define PROFILE_HAS(cap) (MRBC_PROFILE_MASK & (cap))
#define PROFILE_SLOTS 8
#define PROFILE_HZ 84000000u
#if defined(MRBC_EXPERIMENT_PAIR) && (defined(MRBC_EXPERIMENT_QUALIFICATION) || MRBC_PROFILE_MODE == PROFILE_LEGACY)
#error "pair measurement requires a separate profile image"
#endif
#if defined(MRBC_EXPERIMENT_QUALIFICATION) && (!PROFILE_ENABLED || MRBC_PROFILE_MASK != PROFILE_ALL)
#error "qualification requires full SUMMARY"
#endif
#endif

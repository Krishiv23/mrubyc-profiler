#include "opcode_cycle_profiler.h"

#if MRBC_ENABLE_OPCODE_CYCLE_PROFILING

uint32_t mrbc_opcode_cycle_count[256] = {0};
uint32_t mrbc_opcode_cycle_sample_count[256] = {0};

void mrbc_opcode_cycle_profiler_reset(void)
{
    for (int i = 0; i < 256; i++) {
        mrbc_opcode_cycle_count[i] = 0;
        mrbc_opcode_cycle_sample_count[i] = 0;
    }
}

#endif

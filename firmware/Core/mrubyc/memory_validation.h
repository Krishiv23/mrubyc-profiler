#ifndef MEMORY_VALIDATION_H
#define MEMORY_VALIDATION_H

#include "../mrubyc_src/profiler_config.h"

#if MRBC_ENABLE_MEMORY_VALIDATION

/* Returns the number of failed checks; zero means success. */
unsigned int mrbc_memory_validation_run(void);

#endif /* MRBC_ENABLE_MEMORY_VALIDATION */

#endif /* MEMORY_VALIDATION_H */

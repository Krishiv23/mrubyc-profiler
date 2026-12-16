
#include "main.h"

#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <limits.h>

#include "task_profiler.h"

#if MRBC_ENABLE_TASK_PROFILING

#define TASK_PROFILER_MAX_TASKS 8

typedef struct {
    mrbc_tcb *tcb;

    /* Execution statistics */
    uint32_t dispatch_count;
    uint64_t total_cycles;
    uint32_t min_cycles;
    uint32_t max_cycles;

    /* VM execution outcomes */
    uint32_t normal_stop_count;
    uint32_t exception_count;
    uint32_t ready_return_count;
    uint32_t external_termination_count;

    /* Blocking statistics */
    uint32_t sleep_wait_count;
    uint32_t mutex_wait_count;
    uint32_t join_wait_count;
    uint32_t unknown_wait_count;

    /* Other task states */
    uint32_t suspension_count;
    uint32_t other_state_count;

#if MRBC_ENABLE_SCHEDULER_PROFILING
    uint32_t voluntary_yield_count;
    uint32_t timeslice_expiration_count;
    uint32_t scheduler_preemption_count;
#endif

} task_stat_t;

static volatile uint32_t wrapper_entries = 0;
static volatile uint32_t wrapper_matches = 0;
static volatile uint32_t wrapper_unmatched = 0;

static volatile uintptr_t last_vm_argument = 0;
static volatile uintptr_t registered_tcb_address = 0;
static volatile uintptr_t registered_vm_address = 0;

static task_stat_t task_stats[TASK_PROFILER_MAX_TASKS];

static uint32_t registered_task_count = 0;
static uint32_t total_dispatches = 0;
static uint32_t task_handoffs = 0;
static int last_task_index = -1;


/* Original mruby/c function, provided by GNU ld --wrap. */
extern int __real_mrbc_vm_run(mrbc_vm *vm);


/* ---------------------------------------------------------
 * Initialization
 * --------------------------------------------------------- */

void mrbc_task_profiler_init(void)
{
    memset(task_stats, 0, sizeof(task_stats));

    wrapper_entries = 0;
    wrapper_matches = 0;
    wrapper_unmatched = 0;

    last_vm_argument = 0;
    registered_tcb_address = 0;
    registered_vm_address = 0;

    registered_task_count = 0;
    total_dispatches = 0;
    task_handoffs = 0;
    last_task_index = -1;
}


/* ---------------------------------------------------------
 * Register a task
 * --------------------------------------------------------- */

int mrbc_task_profiler_register(mrbc_tcb *tcb)
{
    if (tcb == NULL) {
        return -1;
    }

    /* Prevent duplicate registration. */
    for (uint32_t i = 0; i < registered_task_count; i++) {
        if (task_stats[i].tcb == tcb) {
            return (int)i;
        }
    }

    if (registered_task_count >= TASK_PROFILER_MAX_TASKS) {
        return -1;
    }

    uint32_t index = registered_task_count++;

    task_stats[index].tcb = tcb;
    task_stats[index].min_cycles = UINT32_MAX;

    return (int)index;
}


/* ---------------------------------------------------------
 * Find registered task by VM pointer
 * --------------------------------------------------------- */

static int find_task_index(mrbc_vm *vm)
{
    for (uint32_t i = 0; i < registered_task_count; i++) {
        if (&task_stats[i].tcb->vm == vm) {
            return (int)i;
        }
    }

    return -1;
}

#if MRBC_ENABLE_SCHEDULER_PROFILING

void mrbc_task_profiler_record_scheduler_event(
    mrbc_tcb *tcb,
    uint8_t event
)
{
    if (tcb == NULL) {
        return;
    }

    for (uint32_t i = 0; i < registered_task_count; i++) {

        if (task_stats[i].tcb != tcb) {
            continue;
        }

        switch (event) {

        case MRBC_PROFILE_EVENT_YIELD:
            task_stats[i].voluntary_yield_count++;
            break;

        case MRBC_PROFILE_EVENT_TIMESLICE:
            task_stats[i].timeslice_expiration_count++;
            break;

        case MRBC_PROFILE_EVENT_PREEMPTION:
            task_stats[i].scheduler_preemption_count++;
            break;

        default:
            break;
        }

        return;
    }
}

#endif /* MRBC_ENABLE_SCHEDULER_PROFILING */

/* ---------------------------------------------------------
 * Record execution outcome
 * --------------------------------------------------------- */

static void record_outcome(task_stat_t *stat, int result)
{
    mrbc_tcb *tcb = stat->tcb;

    /* Normal VM stop. */
    if (result == 1) {
        stat->normal_stop_count++;
        return;
    }

    /* Unhandled VM exception. */
    if (result == 2) {
        stat->exception_count++;
        return;
    }

    /*
     * result == 0:
     * Inspect the task state after VM execution.
     */

    switch (tcb->state) {

    case TASKSTATE_WAITING:

        if (tcb->reason & TASKREASON_SLEEP) {
            stat->sleep_wait_count++;
        }

        if (tcb->reason & TASKREASON_MUTEX) {
            stat->mutex_wait_count++;
        }

        if (tcb->reason & TASKREASON_JOIN) {
            stat->join_wait_count++;
        }

        if (!(tcb->reason &
              (TASKREASON_SLEEP |
               TASKREASON_MUTEX |
               TASKREASON_JOIN))) {
            stat->unknown_wait_count++;
        }

        break;

    case TASKSTATE_SUSPENDED:
        stat->suspension_count++;
        break;

    case TASKSTATE_DORMANT:
        /*
         * Explicit termination while VM execution
         * was still in progress.
         */
        stat->external_termination_count++;
        break;

    case TASKSTATE_RUNNING:
        /*
         * VM returned control while task was still
         * marked RUNNING. Scheduler will requeue it.
         *
         * Includes time-slice preemption and
         * explicit relinquishment.
         */
        stat->ready_return_count++;
        break;

    default:
        stat->other_state_count++;
        break;
    }
}


/* ---------------------------------------------------------
 * GNU linker wrapper for mrbc_vm_run()
 * --------------------------------------------------------- */

int __wrap_mrbc_vm_run(mrbc_vm *vm)
{
    wrapper_entries++;

    last_vm_argument = (uintptr_t)vm;

    if (registered_task_count > 0 &&
        task_stats[0].tcb != NULL) {

        registered_tcb_address =
            (uintptr_t)task_stats[0].tcb;

        registered_vm_address =
            (uintptr_t)&task_stats[0].tcb->vm;
    }

    int index = find_task_index(vm);

    if (index < 0) {
        wrapper_unmatched++;
        return __real_mrbc_vm_run(vm);
    }

    wrapper_matches++;

    task_stat_t *stat = &task_stats[index];
    /* existing wrapper unchanged. */

    /* Track changes between consecutive task owners. */
    if (last_task_index >= 0 &&
        last_task_index != index) {
        task_handoffs++;
    }

    last_task_index = index;

    /* Measure the original VM execution interval. */
    uint32_t start_cycles = DWT->CYCCNT;

    int result = __real_mrbc_vm_run(vm);

    uint32_t elapsed_cycles =
        DWT->CYCCNT - start_cycles;

    /* Update execution statistics. */
    stat->dispatch_count++;
    stat->total_cycles += (uint64_t)elapsed_cycles;

    if (elapsed_cycles < stat->min_cycles) {
        stat->min_cycles = elapsed_cycles;
    }

    if (elapsed_cycles > stat->max_cycles) {
        stat->max_cycles = elapsed_cycles;
    }

    total_dispatches++;

    /* Inspect the TCB after execution. */
    record_outcome(stat, result);

    return result;
}


/* ---------------------------------------------------------
 * Print uint64_t without relying on %llu support
 * --------------------------------------------------------- */

static void print_u64(uint64_t value)
{
    char buffer[21];
    int pos = 20;

    buffer[pos] = '\0';

    do {
        buffer[--pos] = '0' + (value % 10);
        value /= 10;

    } while (value > 0);

    printf("%s", &buffer[pos]);
}


/* ---------------------------------------------------------
 * Reporting
 * --------------------------------------------------------- */

void mrbc_task_profiler_report(uint32_t benchmark_cycles)
{
    uint64_t total_task_cycles = 0;

    for (uint32_t i = 0; i < registered_task_count; i++) {
        total_task_cycles += task_stats[i].total_cycles;
    }

    printf("\r\n");
    printf("========== TASK PERFORMANCE REPORT ==========\r\n");

    printf("Registered tasks: %lu\r\n",
           (unsigned long)registered_task_count);

    printf("\n--- WRAPPER DIAGNOSTICS ---\n");

    printf("Wrapper entries:       %lu\n",
           (unsigned long)wrapper_entries);

    printf("Successful matches:    %lu\n",
           (unsigned long)wrapper_matches);

    printf("Unmatched calls:       %lu\n",
           (unsigned long)wrapper_unmatched);

    printf("Last VM argument:      %p\n",
           (void *)last_vm_argument);

    printf("Registered TCB:        %p\n",
           (void *)registered_tcb_address);

    printf("Registered VM:         %p\n",
           (void *)registered_vm_address);

    /* Per-task report. */
    for (uint32_t i = 0; i < registered_task_count; i++) {

        task_stat_t *stat = &task_stats[i];

        char safe_name[MRBC_TASK_NAME_LEN + 1];

        memcpy(safe_name,
               stat->tcb->name,
               MRBC_TASK_NAME_LEN);

        safe_name[MRBC_TASK_NAME_LEN] = '\0';

        if (safe_name[0] == '\0') {
            snprintf(safe_name, sizeof(safe_name),
                     "Task %lu", (unsigned long)i);
        }

        printf("\r\nTASK %lu: %s\r\n",
               (unsigned long)i, safe_name);

        printf("----------------------------------------------\r\n");

        printf("EXECUTION STATISTICS\r\n");

        printf("Dispatches:          %lu\r\n",
               (unsigned long)stat->dispatch_count);

        printf("Total VM cycles:     ");
        print_u64(stat->total_cycles);
        printf("\r\n");

        printf("Average cycles:      ");

        if (stat->dispatch_count > 0) {
            print_u64(stat->total_cycles /
                      stat->dispatch_count);
        } else {
            printf("N/A");
        }

        printf("\r\n");

        printf("Minimum cycles:      ");

        if (stat->dispatch_count > 0) {
            printf("%lu", (unsigned long)stat->min_cycles);
        } else {
            printf("N/A");
        }

        printf("\r\n");

        printf("Maximum cycles:      ");

        if (stat->dispatch_count > 0) {
            printf("%lu", (unsigned long)stat->max_cycles);
        } else {
            printf("N/A");
        }

        printf("\r\n");

        printf("Tracked VM share:    ");

        if (total_task_cycles > 0) {
            uint64_t share_tenths =
                (stat->total_cycles * 1000ULL +
                 total_task_cycles / 2) /
                total_task_cycles;

            printf("%lu.%lu%%",
                   (unsigned long)(share_tenths / 10),
                   (unsigned long)(share_tenths % 10));
        } else {
            printf("N/A");
        }

        printf("\r\n");

        printf("Benchmark share:     ");

        if (benchmark_cycles > 0 &&
            total_task_cycles <= benchmark_cycles) {

            uint64_t benchmark_share_tenths =
                (stat->total_cycles * 1000ULL +
                 benchmark_cycles / 2) /
                benchmark_cycles;

            printf("%lu.%lu%%",
                   (unsigned long)(benchmark_share_tenths / 10),
                   (unsigned long)(benchmark_share_tenths % 10));
        } else {
            printf("N/A");
        }

        printf("\r\n");

        printf("\r\nEXECUTION OUTCOMES\r\n");

        printf("Normal VM stops:     %lu\r\n",
               (unsigned long)stat->normal_stop_count);

        printf("Unhandled exceptions:%lu\r\n",
               (unsigned long)stat->exception_count);

        printf("Ready/preemption returns: %lu\r\n",
               (unsigned long)stat->ready_return_count);

#if MRBC_ENABLE_SCHEDULER_PROFILING

        printf("Voluntary yield calls:     %lu\r\n",
               (unsigned long)stat->voluntary_yield_count);

        printf("Time-slice expirations:    %lu\r\n",
               (unsigned long)stat->timeslice_expiration_count);

        printf("Scheduler preemption requests: %lu\r\n",
               (unsigned long)stat->scheduler_preemption_count);

#endif

        printf("External terminations:    %lu\r\n",
               (unsigned long)stat->external_termination_count);

        printf("\r\nBLOCKING / LIFECYCLE\r\n");

        printf("Sleep waits:         %lu\r\n",
               (unsigned long)stat->sleep_wait_count);

        printf("Mutex waits:         %lu\r\n",
               (unsigned long)stat->mutex_wait_count);

        printf("Join waits:          %lu\r\n",
               (unsigned long)stat->join_wait_count);

        printf("Unknown waits:       %lu\r\n",
               (unsigned long)stat->unknown_wait_count);

        printf("Suspensions:         %lu\r\n",
               (unsigned long)stat->suspension_count);

        printf("Other state returns: %lu\r\n",
               (unsigned long)stat->other_state_count);
    }

    /* System-level summary. */
    printf("\r\n========== SYSTEM TASK SUMMARY ==========\r\n");

    printf("Registered tasks:       %lu\r\n",
           (unsigned long)registered_task_count);

    printf("Total dispatches:       %lu\r\n",
           (unsigned long)total_dispatches);

    printf("Task owner changes:     %lu\r\n",
           (unsigned long)task_handoffs);

    printf("Total task VM cycles:   ");
    print_u64(total_task_cycles);
    printf("\r\n");

    printf("Whole benchmark cycles: %lu\r\n",
           (unsigned long)benchmark_cycles);

    printf("Non-task residual:      ");

    if (total_task_cycles <= benchmark_cycles) {
        print_u64((uint64_t)benchmark_cycles -
                  total_task_cycles);
    } else {
        printf("Unavailable (counter wrap or accounting mismatch)");
    }

    printf("\r\n");
    printf("=========================================\r\n");
}

#endif /* MRBC_ENABLE_TASK_PROFILING */

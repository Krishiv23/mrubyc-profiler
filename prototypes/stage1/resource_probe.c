/* Layout hypothesis only. No hooks, linker placement or runtime. */
#include <stdint.h>
#include "timebase.h"

struct task_summary {
  uint64_t wide[9];   /* cycle metrics */
  uint64_t state_since, ready_since, entered, request_since;
  uint32_t narrow[11];
  const void *lookup;
  uint32_t wake_tick;
  uint8_t status_reason[20]; /* compact status+reason codes */
  uint8_t id, key_index, state, wait, flags;
};
struct session_state {
  timebase clock;
  uint64_t wide[3], idle_since;
  uint32_t narrow[9];
  uint32_t snapshots[2][6]; /* host computes ppm */
  uint32_t live, loss, generation, crc, length, hz, max_gap;
  uint16_t compiled, effective;
  uint8_t nonce[16], status_reason[24], flags[8];
  struct {
    uint32_t seen, expected;
    uint16_t row;
  } partial[8];
};
struct task_summary tasks[8];
struct session_state session;
char output_line[161];
_Static_assert(sizeof(struct task_summary) * 8 + sizeof(session) + sizeof(output_line) <= 2048,
               "revisit proposed SUMMARY budget");

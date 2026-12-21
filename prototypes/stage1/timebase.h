/* Stage 1 contract model. No dependency on the firmware or on a live DWT. */
#ifndef STAGE1_TIMEBASE_H
#define STAGE1_TIMEBASE_H
#include <stdint.h>
#include <stdbool.h>

enum tb_status {
  TB_IDLE, TB_OK, TB_CLOSED, TB_GAP, TB_RESET, TB_CLOCK, TB_HALT,
  TB_SLEEP, TB_DISCONTINUITY, TB_OVERFLOW, TB_CONFIG, TB_BUSY
};

typedef struct {
  uint64_t elapsed;
  uint32_t last, hz, max_gap;
  enum tb_status state;
} timebase;

typedef struct {
  uint32_t low, hz;
  /* TB_OK certifies continuity and a service bound independently of low. */
  enum tb_status assurance;
} observation;

/* Implemented by the port. Callers must not obtain samples before entering. */
uint32_t tb_lock(void);
void tb_unlock(uint32_t saved);
observation tb_observe(void);

enum tb_status tb_begin(timebase *c, uint32_t hz, uint32_t max_gap);
enum tb_status tb_read(timebase *c, uint64_t *out);
enum tb_status tb_close(timebase *c, uint64_t *out);
void tb_invalidate(timebase *c, enum tb_status reason);
#endif

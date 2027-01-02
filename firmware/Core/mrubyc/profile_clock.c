#include "profile_config.h"
#if PROFILE_ENABLED || MRBC_PROFILE_MODE == PROFILE_TRACE
#include "profile_clock.h"

static enum tb_status reason(enum tb_status s) {
  switch (s) {
    case TB_GAP: case TB_RESET: case TB_HALT: case TB_SLEEP:
    case TB_DISCONTINUITY: case TB_CLOCK: case TB_OVERFLOW: return s;
    default: return TB_CONFIG;
  }
}

static enum tb_status check(observation x, uint32_t hz) {
  if (x.assurance != TB_OK) return reason(x.assurance);
  return x.hz == hz ? TB_OK : TB_CLOCK;
}

enum tb_status tb_begin(timebase *c, uint32_t hz, uint32_t max_gap) {
  uint32_t key = tb_lock();
  enum tb_status result = TB_BUSY;
  if (c->reading) {
    c->state = TB_DISCONTINUITY;
  } else if (c->state != TB_OK) {
    if (!hz || !max_gap) {
      c->state = TB_CONFIG;
    } else {
      *c = (timebase){.reading = true, .hz = hz, .max_gap = max_gap};
      observation x = tb_observe();
      c->reading = false;
      c->last = x.low;
      if (c->state == TB_IDLE) c->state = check(x, hz);
    }
    result = c->state;
  }
  tb_unlock(key);
  return result;
}

static enum tb_status update(timebase *c, uint64_t *out, bool stop) {
  uint32_t key = tb_lock();
  if (c->reading) c->state = TB_DISCONTINUITY;
  if (c->state == TB_OK) {
    c->reading = true;
    observation x = tb_observe();
    c->reading = false;
    if (c->state == TB_OK) c->state = check(x, c->hz);
    uint32_t delta = x.low - c->last;
    if (c->state == TB_OK && delta > c->max_gap) c->state = TB_GAP;
    if (c->state == TB_OK) {
      if (UINT64_MAX - c->elapsed < delta) {
        c->state = TB_OVERFLOW;
      } else {
        c->elapsed += delta;
        c->last = x.low;
        *out = c->elapsed;
      }
    }
  }
  enum tb_status result = c->state;
  if (stop && result == TB_OK) c->state = TB_CLOSED;
  tb_unlock(key);
  return result;
}

enum tb_status tb_read(timebase *c, uint64_t *out) {
  return update(c, out, false);
}

enum tb_status tb_close(timebase *c, uint64_t *out) {
  return update(c, out, true);
}

void tb_invalidate(timebase *c, enum tb_status s) {
  uint32_t key = tb_lock();
  if (c->state == TB_OK) c->state = reason(s);
  tb_unlock(key);
}
#endif

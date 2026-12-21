#include <stdio.h>
#include <stdlib.h>
#include "timebase.h"

#define CHECK(expr) do { if (!(expr)) { fprintf(stderr, "line %d: %s\n", __LINE__, #expr); exit(1); } } while (0)
#define HZ 84000000U
static observation sample;
static timebase clock_state;
static uint32_t masked;
static bool request, pending;
static uint64_t irq_time;
static enum tb_status irq_status;

static void interrupt(void) {
  if (masked) { pending = true; return; }
  sample.low += 7;
  irq_status = tb_read(&clock_state, &irq_time);
}

uint32_t tb_lock(void) {
  uint32_t key = masked;
  masked = 1;
  return key;
}

void tb_unlock(uint32_t saved) {
  CHECK(masked);
  masked = saved;
  if (!masked && pending) {
    pending = false;
    interrupt();
  }
}

observation tb_observe(void) {
  CHECK(masked);
  if (request) {
    request = false;
    interrupt();
  }
  return sample;
}

static void start(uint32_t initial, uint32_t gap) {
  clock_state = (timebase){0};
  sample = (observation){initial, HZ, TB_OK};
  CHECK(tb_begin(&clock_state, HZ, gap) == TB_OK);
}

static void at(uint32_t low, uint64_t expected) {
  uint64_t out = UINT64_MAX;
  sample.low = low;
  CHECK(tb_read(&clock_state, &out) == TB_OK && out == expected);
}

int main(void) {
  timebase *c = &clock_state;
  uint64_t t = 42;
  CHECK(tb_read(c,&t) == TB_IDLE && t == 42);
  CHECK(tb_begin(c,0,1) == TB_CONFIG && tb_begin(c,HZ,0) == TB_CONFIG);
  start(10,HZ);
  CHECK(tb_begin(c,HZ,1) == TB_BUSY);
  at(10,0);
  at(19,9);
  CHECK(tb_close(c,&t) == TB_OK && t == 9);
  CHECK(tb_read(c,&t) == TB_CLOSED && tb_close(c,&t) == TB_CLOSED);
  CHECK(tb_begin(c,HZ,HZ) == TB_OK);
  at(19,0);
  puts("PASS lifecycle and zero");

  start(0,UINT32_MAX);
  at(UINT32_MAX,UINT32_MAX);
  at(0,1ULL<<32);
  start(4219554253U,UINT32_MAX);
  at(8586965U,84000008U);
  puts("PASS raw maximum, boundary and observed Stage 0 rollover vector");

  /* Oracle holds the full unwrapped value. The backend gets the low word only. */
  uint64_t true_time = 0;
  uint32_t rng = 5;
  start(0,HZ);
  for (int i=0;i<10000;i++) {
    rng = rng*1664525u + 1013904223u;
    true_time += rng % (HZ+1);
    at((uint32_t)true_time,true_time);
  }
  CHECK(true_time >> 32 > 80);
  printf("PASS 10000 observed deltas, %llu wraps\n",(unsigned long long)(true_time>>32));

  start(0,HZ);
  at(HZ,HZ);
  sample.low += HZ+1;
  t = 33;
  CHECK(tb_read(c,&t) == TB_GAP && t == 33);
  CHECK(tb_close(c,&t) == TB_GAP);
  start(99,HZ);
  sample.assurance = TB_GAP; /* external knowledge of missed service */
  CHECK(tb_read(c,&t) == TB_GAP);
  start(99,HZ);
  at((uint32_t)(99ULL + (2ULL<<32)),0); /* invisible if assurance is false */
  puts("PASS service limit, signalled gap and unobservable alias");

  for (int i=TB_RESET;i<=TB_DISCONTINUITY;i++) {
    start(30,HZ);
    sample.assurance=(enum tb_status)i;
    CHECK(tb_read(c,&t)==sample.assurance);
    tb_invalidate(c,TB_GAP);
    CHECK(tb_close(c,&t)==sample.assurance);
  }
  start(0,HZ);
  sample.hz--;
  CHECK(tb_read(c,&t)==TB_CLOCK);
  start(UINT32_MAX,HZ);
  tb_invalidate(c,TB_RESET);
  CHECK(tb_read(c,&t)==TB_RESET);
  start(0,HZ);
  tb_invalidate(c,TB_OK);
  CHECK(tb_read(c,&t)==TB_CONFIG);
  puts("PASS clock, halt, sleep, reset and discontinuity");

  start(0,HZ);
  c->elapsed=UINT64_MAX-2;
  at(2,UINT64_MAX);
  sample.low++;
  CHECK(tb_read(c,&t)==TB_OVERFLOW && c->elapsed==UINT64_MAX);
  puts("PASS 64-bit limit and overflow");

  start(UINT32_MAX-3,HZ);
  interrupt();
  CHECK(irq_status==TB_OK && irq_time==7);
  at(5,9);
  request = true;
  at(8,12);
  CHECK(irq_time==19 && c->elapsed==19 && !masked);
  masked=1;
  request=true;
  at(16,20);
  CHECK(masked && pending && irq_time==19);
  tb_unlock(0);
  CHECK(irq_time==27);
  request=true;
  CHECK(tb_close(c,&t)==TB_OK && t==27 && irq_status==TB_CLOSED);
  puts("PASS IRQ before, during, nested masking and close");
}

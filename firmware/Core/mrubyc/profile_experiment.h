/* Separately selected measurement controls and qualification images only. */
#ifndef MRBC_PROFILE_EXPERIMENT_H
#define MRBC_PROFILE_EXPERIMENT_H
#include "profile_config.h"
#if OBS_ENABLED || defined(MRBC_EXPERIMENT_PAIR) || defined(MRBC_EXPERIMENT_QUALIFICATION)
#include "profile_clock.h"
#include <stddef.h>
bool profile_port_acquire(void);
void profile_port_release(void);
bool profile_port_send(void *, const char *, unsigned);
bool profile_port_receive(char *, unsigned);
bool experiment_plan(char plan[38]);
#endif
#if defined(MRBC_EXPERIMENT_PAIR)
int experiment_run(void);
void experiment_off(void);
void experiment_result(const char *token, int result);
#endif
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
enum sample_site { SITE_ENTER, SITE_RETURN, SITE_MOVE, SITE_COMMIT, SITE_HEARTBEAT,
                   SITE_INTENT, SITE_COUNT };
bool experiment_setup(void);
void experiment_tick(void);
void experiment_disarm(void);
void experiment_report(const char *token);
void experiment_sample(unsigned site, uint32_t first);
uint32_t experiment_low(void);
void experiment_mask(bool begin);
#define EXPERIMENT_PROBE(site,call) do { uint32_t probe_start = experiment_low(); \
    call; experiment_sample((site),probe_start); } while (0)
#else
#define EXPERIMENT_PROBE(site,call) call
#endif
#endif

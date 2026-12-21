#ifndef TEST_PROFILE_PORT_H
#define TEST_PROFILE_PORT_H
#include "profile_internal.h"
#include <stdlib.h>
#include <stdio.h>
#define CHECK(expr) do { if (!(expr)) {fprintf(stderr,"%s:%d: %s\n", __FILE__, __LINE__, #expr); exit(1);} } while (0)
extern uint32_t ticks, step, mask, acquisitions, releases;
extern enum tb_status assurance;
extern bool refused, recurse;
extern uint32_t hz;
#define TOKEN "00000000000000000000000000000001"
#endif

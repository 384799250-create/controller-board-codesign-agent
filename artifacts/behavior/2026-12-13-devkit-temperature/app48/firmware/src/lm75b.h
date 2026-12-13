#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef enum { BUS_OK, BUS_ERROR, BUS_TIMEOUT } bus_result;
typedef bus_result (*reg_read)(void *ctx, uint8_t reg, uint8_t *bytes, size_t count);
typedef enum { SAMPLE_OK, PRIME, IO_ERROR, TIMEOUT, CONFIG_ERROR, OUT_OF_RANGE } result;
typedef struct { bool primed; int millidegrees; } sensor;

result sample(sensor *s, reg_read read, void *ctx);
void format_temperature(char *line, size_t size, int millidegrees);

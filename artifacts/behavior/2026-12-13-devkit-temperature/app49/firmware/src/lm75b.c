#include "lm75b.h"
#include <stdio.h>

static result fail(sensor *s, result error) {
    s->primed = false;
    s->millidegrees = 0;
    return error;
}

result sample(sensor *s, reg_read read, void *ctx) {
    uint8_t config = 0xff, bytes[2] = {0xff, 0xff};
    bus_result status = read(ctx, 1, &config, 1);
    if (status != BUS_OK) return fail(s, status == BUS_TIMEOUT ? TIMEOUT : IO_ERROR);
    // Standalone probe, no other writers; reject shutdown and non-default configuration.
    if (config != 0) return fail(s, CONFIG_ERROR);
    status = read(ctx, 0, bytes, 2);
    if (status != BUS_OK) return fail(s, status == BUS_TIMEOUT ? TIMEOUT : IO_ERROR);
    if (!s->primed) {
        // NXP LM75B Rev 6.1 §7.4.1: discard the first Temp read after power-up.
        s->primed = true;
        s->millidegrees = 0;
        return PRIME;
    }
    int code = ((int)bytes[0] << 3) | (bytes[1] >> 5);
    if (code & 0x400) code -= 0x800;
    if (code < -55 * 8 || code > 125 * 8) return fail(s, OUT_OF_RANGE);
    s->millidegrees = 125 * code;
    return SAMPLE_OK;
}

void format_temperature(char *line, size_t size, int millidegrees) {
    unsigned magnitude = millidegrees < 0 ? 0u - (unsigned)millidegrees : (unsigned)millidegrees;
    snprintf(line, size, "%s%u.%03u", millidegrees < 0 ? "-" : "", magnitude / 1000, magnitude % 1000);
}

#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "lm75b.h"

typedef struct {
    unsigned config, raw, calls;
    bus_result config_status, temp_status;
} fixture;

static bus_result read_word(void *ctx, uint8_t reg, uint8_t *bytes, size_t count) {
    fixture *f = ctx;
    if (f->calls++ == 0) {
        assert(reg == 1 && count == 1);
        *bytes = f->config;
        return f->config_status;
    }
    assert(f->calls == 2 && reg == 0 && count == 2);
    bytes[0] = f->raw >> 8;
    bytes[1] = f->raw;
    return f->temp_status;
}

static void check(sensor *s, fixture f, result expected, int mC) {
    assert(sample(s, read_word, &f) == expected);
    assert(f.calls == ((f.config_status || f.config) ? 1u : 2u));
    assert(s->primed == (expected == PRIME || expected == SAMPLE_OK));
    assert(s->millidegrees == mC);
}

int main(void) {
    sensor s = {0};
    check(&s, (fixture){.raw=0x5a00}, PRIME, 0);
    check(&s, (fixture){.raw=0x1900}, SAMPLE_OK, 25000);
    check(&s, (fixture){.temp_status=BUS_ERROR}, IO_ERROR, 0);
    check(&s, (fixture){.config_status=BUS_TIMEOUT}, TIMEOUT, 0);
    check(&s, (fixture){.config=1}, CONFIG_ERROR, 0);
    check(&s, (fixture){.raw=0xffff}, PRIME, 0);
    check(&s, (fixture){.raw=0xffe0}, SAMPLE_OK, -125);
    check(&s, (fixture){.temp_status=BUS_TIMEOUT}, TIMEOUT, 0);
    check(&s, (fixture){.config_status=BUS_ERROR}, IO_ERROR, 0);
    check(&s, (fixture){.config=0x80}, CONFIG_ERROR, 0);
    for (int i = -1024; i < 1024; ++i) {
        for (int low = 0; low < 32; ++low) {
            unsigned raw = ((unsigned)i & 0x7ffu) * 32u + low;
            bool valid = i >= -440 && i <= 1000;
            s.primed = true;
            check(&s, (fixture){.raw=raw}, valid ? SAMPLE_OK : OUT_OF_RANGE, valid ? i * 125 : 0);
        }
    }
    char text[16];
    format_temperature(text,sizeof(text),-125); assert(!strcmp(text,"-0.125"));
    format_temperature(text,sizeof(text),0); assert(!strcmp(text,"0.000"));
    format_temperature(text,sizeof(text),-55000); assert(!strcmp(text,"-55.000"));
    format_temperature(text,sizeof(text),125000); assert(!strcmp(text,"125.000"));
    puts("PASS 65536 raw frames, signed endpoints, config, first discard, faults, recovery and display");
    return 0;
}

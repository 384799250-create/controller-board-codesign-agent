// Host test only. Link the same lm75b.c and generated header as the target.
// No emulation of the ESP-IDF master, RTOS, flash image or physical wiring.
#include "board_config.h"
#include "lm75b.h"

__attribute__((import_module("bus"), import_name("transfer")))
extern int transfer(unsigned sda, unsigned scl, unsigned address, unsigned hz,
                    unsigned reg, uint8_t *bytes, size_t count);

static bus_result read_register(void *ctx, uint8_t reg, uint8_t *bytes, size_t count) {
    (void)ctx;
    return (bus_result)transfer(KIT_SDA, KIT_SCL, LM75B_ADDR, BUS_HZ, reg, bytes, count);
}

static sensor state;

__attribute__((export_name("poll")))
int poll_once(void) {
    return sample(&state, read_register, NULL);
}

__attribute__((export_name("value")))
int value(void) {
    return state.millidegrees;
}

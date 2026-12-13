// Project-local LM75B read path (NXP Rev 6.1 §§7.3, 7.4.1-3, 7.10).
// Not a thermostat model. Faults and first-read sentinel are test stimuli.
#include "wokwi-api.h"

typedef struct {
  pin_t vcc, gnd, a0, a1, a2;
  uint32_t temperature, fault;
  uint16_t converted, frame;
  uint8_t pointer, pos;
  bool powered, first, active, reading;
} sensor_t;

static bool power(sensor_t *s) {
  if (!pin_read(s->vcc) || pin_read(s->gnd)) {
    s->powered = s->active = false;
    return false;
  }
  if (!s->powered) {
    s->powered = s->first = true;
    s->converted = 0x8000;
    s->pointer = 0;
  }
  return true;
}

static void convert(void *data) {
  sensor_t *s = data;
  if (!power(s)) return;
  float t = attr_read_float(s->temperature);
  if (!(t >= -55 && t <= 125)) {
    s->converted = 0x7f00;
    return;
  }
  int eighths = (int)(t * 8 + (t < 0 ? -0.5f : 0.5f));
  s->converted = (uint16_t)(eighths * 32);
}

static bool address_match(void *data, uint32_t address, bool read) {
  sensor_t *s = data;
  s->active = false;
  if (!power(s)) return false;
  uint32_t own = 0x48 | (pin_read(s->a2) << 2) | (pin_read(s->a1) << 1) | pin_read(s->a0);
  float fault = attr_read_float(s->fault);
  if (address != own || fault == 1) return false;
  s->active = true;
  s->reading = read;
  s->pos = 0;
  // Freeze both bytes at the read address (including a repeated START).
  if (read) {
    if (s->pointer == 1) s->frame = fault == 2 ? 0x0100 : 0;
    else if (s->first) s->frame = 0x8000;
    else s->frame = fault == 3 ? 0x7f00 : s->converted;
  }
  return true;
}

static bool write_pointer(void *data, uint8_t byte) {
  sensor_t *s = data;
  // Reject unsupported register accesses, including configuration writes.
  if (!s->active || s->reading || s->pos || byte > 1) {
    s->active = false;
    return false;
  }
  s->pointer = byte;
  s->pos = 1;
  return true;
}

static uint8_t send_byte(void *data) {
  sensor_t *s = data;
  if (!s->active || !s->reading) return 0xff;
  if (s->pos == 0) {
    if (!s->pointer) s->first = false;
    s->pos = 1;
    return s->frame >> 8;
  }
  if (s->pos == 1 && !s->pointer) {
    s->pos = 2;
    return (uint8_t)s->frame;
  }
  return 0xff;
}

static void stop(void *data) {
  ((sensor_t *)data)->active = false;  // Pointer survives STOP.
}

void chip_init(void) {
  static sensor_t s;
  s.vcc = pin_init("VCC", INPUT);
  s.gnd = pin_init("GND", INPUT);
  s.a0 = pin_init("A0", INPUT);
  s.a1 = pin_init("A1", INPUT);
  s.a2 = pin_init("A2", INPUT);
  pin_init("OS", INPUT);  // Left open on this PCB; no OS output is simulated.
  s.temperature = attr_init_float("temperature", 23.625f);
  s.fault = attr_init_float("fault", 0);
  const i2c_config_t bus = {
    .user_data = &s, .address = 0,
    .scl = pin_init("SCL", INPUT), .sda = pin_init("SDA", INPUT),
    .connect = address_match, .write = write_pointer, .read = send_byte, .disconnect = stop,
  };
  i2c_init(&bus);
  const timer_config_t clock = {.user_data = &s, .callback = convert};
  timer_start(timer_init(&clock), 100000, true);
}

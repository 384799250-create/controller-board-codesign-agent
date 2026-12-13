/* Project-local UART acceptance instrument, NOT a sensor or load model. */
#include "wokwi-api.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
  uart_dev_t uart;
  pin_t channels[4], buttons[7];
  char rx[128], tx[96];
  unsigned used, step, passed;
  bool dropping, running, waiting, failed, ready;
  uint64_t started, deadline;
} fixture_t;

typedef struct { unsigned ms; const char *command, *reply, *levels; } vector_t;
static const vector_t vectors[] = {
  {0, "GET\n", "STATE 0000", "0000"},
  {500, "SET 1 1\n", "OK 1000", "1000"},
  {1000, "SET 4 1\n", "OK 1001", "1001"},
  {1500, "SET 5 1\n", "ERR 1001", "1001"},
  {2000, "ALL 0\n", "OK 0000", "0000"},
  {2500, "SET 2 1\n", "OK 0100", "0100"},
  {3000, "GET\n", "STATE 0100", "0100"},
  {8000, "GET\n", "STATE 0000", "0000"}
};
#define VECTOR_COUNT (sizeof(vectors) / sizeof(vectors[0]))

static uint64_t ms(void) { return get_sim_nanos() / 1000000; }
static void fail(fixture_t *s, const char *reason) {
  s->failed = true; s->running = false; s->waiting = false;
  printf("FIXTURE FAIL: %s\n", reason);
}
static void send(fixture_t *s, const char *command) {
  snprintf(s->tx, sizeof(s->tx), "%s", command);
  if (!uart_write(s->uart, (uint8_t *)s->tx, strlen(s->tx))) {
    fail(s, "UART transmitter busy");
  } else { printf("FIXTURE TX: %s", command); }
}
static void begin(fixture_t *s) {
  if (!s->ready) { printf("FIXTURE: wait for READY before RUN\n"); return; }
  if (s->running) return;
  s->step = s->passed = 0; s->waiting = s->failed = false;
  s->running = true; s->started = ms();
  printf("FIXTURE RUN: reset MCU first; starting 8 independent UART/GPIO vectors\n");
}
static void rx_data(void *data, uint8_t byte) {
  fixture_t *s = data;
  if (byte != '\n') {
    if (s->used + 1 < sizeof(s->rx) && !s->dropping) s->rx[s->used++] = byte;
    else s->dropping = true;
    return;
  }
  if (s->dropping) {
    s->dropping = false; s->used = 0;
    if (s->running) fail(s, "overlong DUT response");
    return;
  }
  if (s->used && s->rx[s->used - 1] == '\r') --s->used;
  s->rx[s->used] = 0;
  printf("FIXTURE RX: %s\n", s->rx);
  if (!strcmp(s->rx, "READY 0000")) s->ready = true;
  if (s->waiting && s->step < VECTOR_COUNT) {
    const vector_t *v = &vectors[s->step];
    if (!strcmp(s->rx, v->reply)) {
      for (unsigned i = 0; i < 4; ++i) {
        if (pin_read(s->channels[i]) != (unsigned)(v->levels[i] - '0')) {
          fail(s, "UART response disagrees with physical GPIO pins"); break;
        }
      }
      if (!s->failed) {
        printf("FIXTURE PASS %u: %s / GPIO %s\n", s->step + 1, v->reply, v->levels);
        s->waiting = false; ++s->step; ++s->passed;
        if (s->step == VECTOR_COUNT) {
          s->running = false;
          printf("FIXTURE COMPLETE: 8/8 UART/GPIO vectors; USER ACCEPTANCE STILL PENDING\n");
        }
      }
    } else { fail(s, "unexpected DUT response"); }
  }
  s->used = 0;
}
static void tick(void *data) {
  fixture_t *s = data;
  if (!s->running) return;
  if (s->waiting && ms() >= s->deadline) { fail(s, "DUT response timeout"); return; }
  if (!s->waiting && s->step < VECTOR_COUNT && ms() - s->started >= vectors[s->step].ms) {
    s->waiting = true; s->deadline = ms() + 400;
    send(s, vectors[s->step].command);
  }
}
static void button(void *data, pin_t pin, uint32_t value) {
  fixture_t *s = data;
  if (value != LOW) return;
  unsigned n;
  for (n = 0; n < 7 && s->buttons[n] != pin; ++n) {}
  if (n == 6) { begin(s); return; }
  if (s->running) { printf("FIXTURE: manual controls disabled during vector run\n"); return; }
  if (n < 4) {
    char command[16]; snprintf(command, sizeof(command), "SET %u 1\n", n + 1); send(s, command);
  } else if (n == 4) send(s, "ALL 0\n");
  else if (n == 5) send(s, "GET\n");
}
void chip_init(void) {
  fixture_t *s = calloc(1, sizeof(*s));
  const char *channels[] = {"CH1", "CH2", "CH3", "CH4"};
  const char *buttons[] = {"SET1", "SET2", "SET3", "SET4", "CLEAR", "QUERY", "RUN"};
  for (unsigned i = 0; i < 4; ++i) s->channels[i] = pin_init(channels[i], INPUT);
  for (unsigned i = 0; i < 7; ++i) {
    s->buttons[i] = pin_init(buttons[i], INPUT_PULLUP);
    const pin_watch_config_t watch = {.user_data = s, .edge = FALLING, .pin_change = button};
    pin_watch(s->buttons[i], &watch);
  }
  const uart_config_t config = {.user_data = s, .rx = pin_init("RX", INPUT),
    .tx = pin_init("TX", INPUT_PULLUP), .baud_rate = 115200, .rx_data = rx_data};
  s->uart = uart_init(&config);
  const timer_config_t timer = {.user_data = s, .callback = tick};
  timer_start(timer_init(&timer), 10000, true);
  printf("FIXTURE INIT: UART 115200 8N1, input-only GPIO probes; not a real peripheral model\n");
}

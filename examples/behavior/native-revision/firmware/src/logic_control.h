#ifndef LOGIC_CONTROL_H
#define LOGIC_CONTROL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define LOGIC_TIMEOUT_MS UINT64_C(5000)
#define LOGIC_LINE_CAPACITY 32

typedef enum { LOGIC_NONE, LOGIC_OK, LOGIC_STATE, LOGIC_ERROR } logic_response_t;
typedef struct {
    uint8_t outputs;
    uint64_t last_activity_ms;
    bool armed;
    char line[LOGIC_LINE_CAPACITY];
    size_t used;
    bool dropping;
} logic_control_t;

void logic_init(logic_control_t *control);
bool logic_tick(logic_control_t *control, uint64_t now_ms);
logic_response_t logic_feed(logic_control_t *control, unsigned char byte, uint64_t now_ms);
void logic_discard_input(logic_control_t *control);

#endif

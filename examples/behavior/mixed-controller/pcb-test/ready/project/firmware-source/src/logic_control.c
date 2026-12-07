#include "logic_control.h"
#include <string.h>

void logic_init(logic_control_t *control)
{
    memset(control, 0, sizeof(*control));
}

bool logic_tick(logic_control_t *control, uint64_t now_ms)
{
    if (!control->armed || now_ms < control->last_activity_ms ||
        now_ms - control->last_activity_ms < LOGIC_TIMEOUT_MS) {
        return false;
    }
    bool changed = control->outputs != 0;
    control->outputs = 0;
    control->armed = false;
    return changed;
}

void logic_discard_input(logic_control_t *control)
{
    control->used = 0;
    control->dropping = true; /* Resynchronize only at a complete line boundary. */
}

static logic_response_t execute(logic_control_t *control, size_t length, uint64_t now_ms)
{
    if (length == 3 && memcmp(control->line, "GET", 3) == 0) {
        return LOGIC_STATE; /* Read-only queries never extend the output lease. */
    }
    if (length == 7 && memcmp(control->line, "SET ", 4) == 0 &&
        control->line[4] >= '1' && control->line[4] <= '4' &&
        control->line[5] == ' ' && (control->line[6] == '0' || control->line[6] == '1')) {
        uint8_t bit = (uint8_t)(1U << (control->line[4] - '1'));
        if (control->line[6] == '1') {
            control->outputs |= bit;
        } else {
            control->outputs &= (uint8_t)~bit;
        }
    } else if (length == 5 && memcmp(control->line, "ALL 0", 5) == 0) {
        control->outputs = 0;
    } else if (!(length == 4 && memcmp(control->line, "PING", 4) == 0)) {
        return LOGIC_ERROR;
    }
    control->last_activity_ms = now_ms;
    control->armed = true;
    return LOGIC_OK;
}

logic_response_t logic_feed(logic_control_t *control, unsigned char byte, uint64_t now_ms)
{
    if (byte == '\n') {
        size_t length = control->used;
        if (length && control->line[length - 1] == '\r') {
            --length;
        }
        logic_response_t response = control->dropping ? LOGIC_ERROR : execute(control, length, now_ms);
        control->used = 0;
        control->dropping = false;
        return response;
    }
    if (control->dropping) {
        return LOGIC_NONE;
    }
    if ((byte < 0x20 && byte != '\r') || byte > 0x7e || control->used >= sizeof(control->line)) {
        logic_discard_input(control);
        return LOGIC_NONE;
    }
    control->line[control->used++] = (char)byte;
    return LOGIC_NONE;
}

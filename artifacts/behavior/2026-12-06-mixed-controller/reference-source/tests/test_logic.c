#include "logic_control.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static logic_response_t send(logic_control_t *c, const char *text, uint64_t time)
{
    logic_response_t result = LOGIC_NONE;
    while (*text) {
        result = logic_feed(c, (unsigned char)*text++, time);
    }
    return result;
}

int main(void)
{
    logic_control_t c;
    logic_init(&c);
    assert(c.outputs == 0 && !c.armed);
    assert(send(&c, "SET 1 1\n", 100) == LOGIC_OK && c.outputs == 1);
    assert(send(&c, "SET 4 1\r\n", 200) == LOGIC_OK && c.outputs == 9);
    assert(send(&c, "SET 2 1\n", 300) == LOGIC_OK && c.outputs == 11);
    assert(send(&c, "SET 3 1\n", 400) == LOGIC_OK && c.outputs == 15);
    assert(send(&c, "SET 1 0\n", 500) == LOGIC_OK && c.outputs == 14);
    const char *invalid[] = {"SET 0 1\n", "SET 5 1\n", "SET 1 2\n", "SET -1 0\n",
                            "set 1 1\n", "ALL 1\n", "SET 1 1 extra\n", " SET 1 1\n",
                            "PING \n", "GET\rX\n", "\n", "\r\n"};
    for (size_t i = 0; i < sizeof(invalid) / sizeof(invalid[0]); ++i) {
        assert(send(&c, invalid[i], 900) == LOGIC_ERROR);
        assert(c.outputs == 14 && c.last_activity_ms == 500);
    }
    assert(send(&c, "GET\n", 5499) == LOGIC_STATE && c.last_activity_ms == 500);
    assert(!logic_tick(&c, 5499));
    assert(logic_tick(&c, 5500) && c.outputs == 0);
    assert(!logic_tick(&c, 5501));
    assert(send(&c, "SET 2 1\n", 6000) == LOGIC_OK);
    assert(send(&c, "PING\n", 10000) == LOGIC_OK);
    assert(!logic_tick(&c, 14999) && c.outputs == 2);
    assert(logic_tick(&c, 15000) && c.outputs == 0);
    assert(send(&c, "SET 3", 16000) == LOGIC_NONE && c.outputs == 0);
    assert(send(&c, " 1\n", 16001) == LOGIC_OK && c.outputs == 4);
    for (unsigned i = 0; i < 10000; ++i) {
        assert(logic_feed(&c, 'X', 17000) == LOGIC_NONE);
    }
    assert(send(&c, "SET 1 1\n", 17000) == LOGIC_ERROR && c.outputs == 4);
    assert(send(&c, "SET 1 1\n", 17001) == LOGIC_OK && c.outputs == 5);
    assert(logic_feed(&c, 0, 18000) == LOGIC_NONE);
    assert(send(&c, "PING\n", 18000) == LOGIC_ERROR && c.last_activity_ms == 17001);
    logic_discard_input(&c);
    assert(send(&c, "SET 2 1\n", 19000) == LOGIC_ERROR && c.outputs == 5);
    assert(send(&c, "ALL 0\n", 20000) == LOGIC_OK && c.outputs == 0);
    assert(!logic_tick(&c, 25000) && !c.armed);
    puts("PASS: init, 4 channels, invalid commands, CRLF/fragmentation, heartbeat, lease boundary, oversized/binary frames, resync, all-off");
    return 0;
}

/* New case tests. SPDX-License-Identifier: CC0-1.0 */
#include "board_control.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct { unsigned calls; unsigned bits; int fail_channel; } fake_t;
static bool write_pin(unsigned channel, unsigned level, void *context)
{
    fake_t *fake = context;
    ++fake->calls;
    if ((int)channel == fake->fail_channel) return false;
    if (level) fake->bits |= 1u << channel;
    else fake->bits &= ~(1u << channel);
    return true;
}
static board_result_t run(board_control_t *board, int argc, const char *command, const char *channel, const char *level)
{
    char *argv[] = {(char *)command, (char *)channel, (char *)level, "extra"};
    return board_control_execute(board, argc, argv);
}
int main(void)
{
    board_control_t board;
    fake_t fake = {0, 0, -1};
    board_control_init(&board, write_pin, &fake);
    assert(board.commanded == 0 && fake.calls == 0); /* Driver init is separately target-built. */
    const char *channels[] = {"1", "2", "3", "4"};
    for (unsigned i=0; i<4; ++i) {
        assert(run(&board, 3, "board_set", channels[i], "1") == BOARD_OK);
        assert(board.commanded == (1u << (i+1))-1u && fake.bits == board.commanded);
    }
    assert(run(&board, 3, "board_set", "2", "0") == BOARD_OK && board.commanded == 13);
    unsigned before = fake.calls;
    assert(run(&board, 1, "board_status", NULL, NULL) == BOARD_OK && fake.calls == before);
    const char *bad[][2] = {{"0","1"},{"5","1"},{"01","1"},{"-1","1"},{"1x","1"},
                           {"1","2"},{"1","01"},{"1","-1"},{"","1"},{"1",""},
                           {NULL,"1"},{"1",NULL},{" 1","1"},{"1","1 "}};
    for (unsigned i=0; i<sizeof(bad)/sizeof(bad[0]); ++i)
        assert(run(&board, 3, "board_set", bad[i][0], bad[i][1]) == BOARD_USAGE);
    assert(run(&board, 2, "board_set", "1", NULL) == BOARD_USAGE);
    assert(run(&board, 4, "board_set", "1", "1") == BOARD_USAGE);
    assert(run(&board, 2, "board_clear", "extra", NULL) == BOARD_USAGE);
    assert(run(&board, 2, "board_status", "extra", NULL) == BOARD_USAGE);
    assert(run(&board, 1, "BOARD_CLEAR", NULL, NULL) == BOARD_USAGE);
    assert(board_control_execute(&board, 0, NULL) == BOARD_USAGE);
    assert(run(&board, 1, NULL, NULL, NULL) == BOARD_USAGE);
    assert(board.commanded == 13 && fake.calls == before && fake.bits == 13);
    fake.fail_channel = 1;
    assert(run(&board, 3, "board_set", "2", "1") == BOARD_IO_ERROR && board.commanded == 13);
    assert(run(&board, 1, "board_clear", NULL, NULL) == BOARD_IO_ERROR);
    assert(board.commanded == 12 && fake.bits == 12); /* channel 1 cleared, then channel 2 failed */
    fake.fail_channel = -1;
    assert(run(&board, 1, "board_clear", NULL, NULL) == BOARD_OK && board.commanded == 0 && fake.bits == 0);
    board_control_init(&board, NULL, NULL);
    assert(run(&board, 3, "board_set", "1", "1") == BOARD_IO_ERROR);
    assert(board.commanded == 0);
    puts("PASS: four channels, status read-only, malformed args cause no writes, driver failure, partial clear, recovery");
    return 0;
}

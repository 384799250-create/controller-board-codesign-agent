/* New case code. SPDX-License-Identifier: CC0-1.0 */
#include "board_control.h"
#include <stddef.h>
#include <string.h>

void board_control_init(board_control_t *board, board_write_fn write, void *context)
{
    board->commanded = 0;
    board->write = write;
    board->context = context;
}

static board_result_t set_channel(board_control_t *board, unsigned channel, unsigned level)
{
    if (!board->write || !board->write(channel, level, board->context)) return BOARD_IO_ERROR;
    const uint8_t bit = (uint8_t)(1u << channel);
    board->commanded = level ? (uint8_t)(board->commanded | bit) : (uint8_t)(board->commanded & ~bit);
    return BOARD_OK;
}

board_result_t board_control_execute(board_control_t *board, int argc, char **argv)
{
    if (!board || argc < 1 || !argv || !argv[0]) return BOARD_USAGE;
    if (strcmp(argv[0], "board_status") == 0) return argc == 1 ? BOARD_OK : BOARD_USAGE;
    if (strcmp(argv[0], "board_clear") == 0) {
        if (argc != 1) return BOARD_USAGE;
        for (unsigned i = 0; i < 4; ++i) {
            board_result_t result = set_channel(board, i, 0);
            if (result != BOARD_OK) return result;
        }
        return BOARD_OK;
    }
    if (strcmp(argv[0], "board_set") != 0 || argc != 3 || !argv[1] || !argv[2]) return BOARD_USAGE;
    if (strlen(argv[1]) != 1 || argv[1][0] < '1' || argv[1][0] > '4' ||
        strlen(argv[2]) != 1 || (argv[2][0] != '0' && argv[2][0] != '1')) return BOARD_USAGE;
    return set_channel(board, (unsigned)(argv[1][0] - '1'), (unsigned)(argv[2][0] - '0'));
}

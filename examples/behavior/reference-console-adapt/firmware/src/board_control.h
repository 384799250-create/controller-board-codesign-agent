/* New case code. SPDX-License-Identifier: CC0-1.0 */
#ifndef BOARD_CONTROL_H
#define BOARD_CONTROL_H
#include <stdbool.h>
#include <stdint.h>
typedef bool (*board_write_fn)(unsigned channel, unsigned level, void *context);
typedef struct { uint8_t commanded; board_write_fn write; void *context; } board_control_t;
typedef enum { BOARD_OK, BOARD_USAGE, BOARD_IO_ERROR } board_result_t;
void board_control_init(board_control_t *board, board_write_fn write, void *context);
/* argv is the SDK console tokenizer output, not a raw UART line. Single REPL owner. */
board_result_t board_control_execute(board_control_t *board, int argc, char **argv);
#endif

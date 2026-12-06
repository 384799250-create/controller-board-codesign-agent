/* New case code. SPDX-License-Identifier: CC0-1.0 */
#include "board_commands.h"
#include "board_control.h"
#include "board_config.h"
#include <stdio.h>
#include <string.h>
#include "driver/gpio.h"
#include "esp_console.h"
#include "esp_err.h"
#include "sdkconfig.h"
#if !CONFIG_IDF_TARGET_ESP32S3 || !CONFIG_ESP_CONSOLE_UART_DEFAULT || CONFIG_ESP_CONSOLE_UART_NUM != 0
#error This board adapter requires ESP32-S3 and the UART0 default console profile
#endif

static const gpio_num_t output_pins[] = { BOARD_OUTPUT_1_GPIO, BOARD_OUTPUT_2_GPIO,
                                         BOARD_OUTPUT_3_GPIO, BOARD_OUTPUT_4_GPIO };
static board_control_t board;

static bool write_gpio(unsigned channel, unsigned level, void *context)
{
    (void)context;
    return channel < 4 && gpio_set_level(output_pins[channel], level) == ESP_OK;
}

void board_io_initialize(void)
{
    uint64_t mask = 0;
    for (unsigned i = 0; i < 4; ++i) {
        ESP_ERROR_CHECK(gpio_reset_pin(output_pins[i]));
        ESP_ERROR_CHECK(gpio_set_level(output_pins[i], 0));
        mask |= UINT64_C(1) << output_pins[i];
    }
    const gpio_config_t config = { .pin_bit_mask = mask, .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE };
    ESP_ERROR_CHECK(gpio_config(&config));
    board_control_init(&board, write_gpio, NULL);
}

static int board_command(int argc, char **argv)
{
    board_result_t result = board_control_execute(&board, argc, argv);
    if (result == BOARD_USAGE) {
        puts("ERR usage: board_set <1..4> <0|1> | board_status | board_clear");
        return 1;
    }
    const char *prefix = result == BOARD_IO_ERROR ? "ERR_IO" :
                        strcmp(argv[0], "board_status") == 0 ? "STATE" : "OK";
    printf("%s %u%u%u%u (last successful commands, not measured levels)\n", prefix,
        (unsigned)(board.commanded & 1u), (unsigned)((board.commanded >> 1) & 1u),
        (unsigned)((board.commanded >> 2) & 1u), (unsigned)((board.commanded >> 3) & 1u));
    return result == BOARD_OK ? 0 : 1;
}

void register_board_commands(void)
{
    const esp_console_cmd_t commands[] = {
        { .command = "board_set", .help = "Set one measurement output: board_set <1..4> <0|1>", .func = board_command },
        { .command = "board_status", .help = "Show last successful commanded outputs; not physical readback", .func = board_command },
        { .command = "board_clear", .help = "Clear all outputs sequentially; no timeout or atomic transition", .func = board_command },
    };
    for (unsigned i = 0; i < sizeof(commands)/sizeof(commands[0]); ++i)
        ESP_ERROR_CHECK(esp_console_cmd_register(&commands[i]));
}

#include "board_config.h"
#include "logic_control.h"
#include <stdio.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_err.h"
#include "esp_psram.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const gpio_num_t output_pins[] = {
    BOARD_OUTPUT_1_GPIO, BOARD_OUTPUT_2_GPIO, BOARD_OUTPUT_3_GPIO, BOARD_OUTPUT_4_GPIO
};

static uint64_t now_ms(void)
{
    return (uint64_t)esp_timer_get_time() / UINT64_C(1000);
}

static void apply_outputs(uint8_t mask)
{
    for (unsigned i = 0; i < 4; ++i) {
        ESP_ERROR_CHECK(gpio_set_level(output_pins[i], (mask >> i) & 1U));
    }
}

static void reply(const char *prefix, uint8_t mask)
{
    char text[48];
    int length = snprintf(text, sizeof(text), "%s %u%u%u%u\n", prefix,
                          (unsigned)(mask & 1U), (unsigned)((mask >> 1) & 1U),
                          (unsigned)((mask >> 2) & 1U), (unsigned)((mask >> 3) & 1U));
    if (length > 0 && (size_t)length < sizeof(text)) {
        (void)uart_write_bytes(UART_NUM_0, text, (size_t)length);
    }
}

void app_main(void)
{
    /* Set each output latch low before enabling its driver. External 10k pulldowns
       bias the pins during reset; waveforms and loads still need board testing. */
    uint64_t pins = 0;
    for (unsigned i = 0; i < 4; ++i) {
        ESP_ERROR_CHECK(gpio_reset_pin(output_pins[i]));
        ESP_ERROR_CHECK(gpio_set_level(output_pins[i], 0));
        pins |= UINT64_C(1) << output_pins[i];
    }
    const gpio_config_t gpio = {
        .pin_bit_mask = pins, .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE, .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE
    };
    ESP_ERROR_CHECK(gpio_config(&gpio));
    apply_outputs(0);
    const uart_config_t uart = {
        .baud_rate = BOARD_UART_BAUD, .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE, .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE, .source_clk = UART_SCLK_DEFAULT
    };
    ESP_ERROR_CHECK(uart_param_config(UART_NUM_0, &uart));
    ESP_ERROR_CHECK(uart_set_pin(UART_NUM_0, BOARD_UART_TX_GPIO, BOARD_UART_RX_GPIO,
                               UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    QueueHandle_t uart_events;
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 1024, 0, 20, &uart_events, 0));
    logic_control_t control;
    logic_init(&control);
    reply("READY", 0);
    /* PSRAM is initialized by ESP-IDF before app_main. No large allocation is
       needed here; report detected capacity for later physical verification. */
    char memory[48];
    int length = snprintf(memory, sizeof(memory), "PSRAM %lu\n", (unsigned long)esp_psram_get_size());
    if (length > 0 && (size_t)length < sizeof(memory)) {
        (void)uart_write_bytes(UART_NUM_0, memory, (size_t)length);
    }
    for (;;) {
        uart_event_t event;
        for (unsigned serviced = 0; serviced < 20 && xQueueReceive(uart_events, &event, 0) == pdTRUE; ++serviced) {
            if (event.type == UART_FIFO_OVF || event.type == UART_BUFFER_FULL ||
                event.type == UART_FRAME_ERR || event.type == UART_PARITY_ERR) {
                ESP_ERROR_CHECK(uart_flush_input(UART_NUM_0));
                logic_discard_input(&control);
                reply("ERR", control.outputs);
            }
        }
        unsigned char input[64];
        int count = uart_read_bytes(UART_NUM_0, input, sizeof(input), pdMS_TO_TICKS(20));
        if (logic_tick(&control, now_ms())) {
            apply_outputs(0);
            reply("TIMEOUT", 0);
        }
        for (int i = 0; i < count; ++i) {
            uint64_t time = now_ms();
            if (logic_tick(&control, time)) {
                apply_outputs(0);
                reply("TIMEOUT", 0);
            }
            logic_response_t response = logic_feed(&control, input[i], time);
            if (response == LOGIC_NONE) {
                continue;
            }
            apply_outputs(control.outputs);
            reply(response == LOGIC_OK ? "OK" : response == LOGIC_STATE ? "STATE" : "ERR", control.outputs);
        }
    }
}

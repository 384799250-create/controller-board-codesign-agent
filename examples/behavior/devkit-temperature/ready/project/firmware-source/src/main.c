#include <inttypes.h>
#include <stdio.h>
#include "driver/i2c_master.h"
#include "esp_psram.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "board_config.h"
#include "lm75b.h"

// This linked table is both the driver input and the readback target in the ELF and BIN.
const volatile uint32_t i2c_profile[4] = {KIT_SDA, KIT_SCL, LM75B_ADDR, BUS_HZ};

static bus_result read_register(void *ctx, uint8_t reg, uint8_t *bytes, size_t count) {
    esp_err_t err = i2c_master_transmit_receive(ctx, &reg, 1, bytes, count, 35);
    if (err == ESP_ERR_TIMEOUT) return BUS_TIMEOUT;
    return err == ESP_OK ? BUS_OK : BUS_ERROR;
}

void app_main(void) {
    const i2c_master_bus_config_t config = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = i2c_profile[0], .scl_io_num = i2c_profile[1],
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = false
    };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&config, &bus));
    const i2c_device_config_t address = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = i2c_profile[2],
        .scl_speed_hz = i2c_profile[3], .flags.disable_ack_check = false
    };
    i2c_master_dev_handle_t dev;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &address, &dev));
    printf("KIT_TEMP SDA=%d SCL=%d ADDR=0x%02X HZ=%" PRIu32 " PSRAM=%u\n",
           config.sda_io_num, config.scl_io_num, address.device_address,
           address.scl_speed_hz, (unsigned)esp_psram_get_size());
    sensor s = {0};
    vTaskDelay(pdMS_TO_TICKS(SETTLE_MS));
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        result status = sample(&s, read_register, dev);
        if (status == SAMPLE_OK) {
            char text[16];
            format_temperature(text, sizeof(text), s.millidegrees);
            printf("TEMP %s C\n", text);
        } else {
            const char *messages[] = {"", "PRIME DISCARD", "ERR IO", "ERR TIMEOUT", "ERR CONFIG", "ERR RANGE"};
            puts(messages[status]);
        }
        vTaskDelayUntil(&last, pdMS_TO_TICKS(SAMPLE_MS));
    }
}

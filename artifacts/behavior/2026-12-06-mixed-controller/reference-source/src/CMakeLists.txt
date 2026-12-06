idf_component_register(SRCS "main.c" "logic_control.c"
                       INCLUDE_DIRS "."
                       REQUIRES esp_driver_gpio esp_driver_uart esp_timer esp_psram)

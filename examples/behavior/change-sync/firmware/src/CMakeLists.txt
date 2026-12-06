idf_component_register(SRCS "console_example_main.c" "board_commands.c" "board_control.c"
                    INCLUDE_DIRS "."
                    REQUIRES console nvs_flash fatfs cmd_system cmd_wifi cmd_nvs esp_driver_gpio)

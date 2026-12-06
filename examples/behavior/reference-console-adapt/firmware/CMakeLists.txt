cmake_minimum_required(VERSION 3.16)
# PlatformIO integration requires __pio_env. Local cmd_* copies retain upstream bytes.
set(COMPONENTS src cmd_system cmd_wifi cmd_nvs __pio_env)
set(PROJECT_VER "0.2.0")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(reference_console_adapt)

idf_component_register(SRCS "main.c"
                       INCLUDE_DIRS "."
                       REQUIRES coord pm_wire pm_net pm_espnow nvs_flash esp_timer esp_driver_gpio esp_system)

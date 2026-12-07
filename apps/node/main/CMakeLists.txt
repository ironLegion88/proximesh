idf_component_register(SRCS "main.c" "node_cfg.c" "host_link.c" "node_cli.c"
                       INCLUDE_DIRS "."
                       REQUIRES pm_wire pm_net pm_espnow nvs_flash esp_system esp_timer esp_driver_usb_serial_jtag)

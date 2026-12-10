# logic/ is plain C99 with host tests in tests/.
idf_component_register(SRCS "main.c" "node_cfg.c" "host_link.c" "node_cli.c" "estop.c" "../logic/node_estop.c"
                       INCLUDE_DIRS "." "../logic"
                       REQUIRES pm_wire pm_net pm_espnow nvs_flash esp_system esp_timer esp_driver_usb_serial_jtag
                                esp_driver_gpio)

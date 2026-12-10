# demo_registration.h (node IDs, zone, route lines) is shared with the car in apps/common.
idf_component_register(SRCS "main.c"
                       INCLUDE_DIRS "." "../../common"
                       REQUIRES coord pm_wire pm_net pm_espnow nvs_flash esp_timer esp_driver_gpio esp_driver_usb_serial_jtag esp_system)

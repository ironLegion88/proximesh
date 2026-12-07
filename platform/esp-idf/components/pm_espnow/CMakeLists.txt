# ESP-NOW radio adapter for pm_net: broadcast send, receive queue, NVS channel.
idf_component_register(SRCS "pm_espnow.c"
                       INCLUDE_DIRS "include"
                       REQUIRES esp_wifi esp_event esp_netif nvs_flash esp_timer freertos)

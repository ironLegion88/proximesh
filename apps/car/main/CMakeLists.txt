# core/loc is plain C99 with its own CMake project; its sources are compiled in here.
set(LOC_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../core/loc")
set(LOGIC_DIR "${CMAKE_CURRENT_LIST_DIR}/../logic")
idf_component_register(
    SRCS main.c motor.c encoder.c safety.c nav.c cli.c car_link_stub.c
         "${LOGIC_DIR}/car_sm.c" "${LOGIC_DIR}/speed_pi.c" "${LOGIC_DIR}/run_wd.c"
         "${LOC_DIR}/loc_route.c"
    INCLUDE_DIRS "." "${LOGIC_DIR}" "${LOC_DIR}" "../../common"
    REQUIRES driver esp_driver_gpio esp_driver_ledc esp_driver_pcnt esp_timer console
             esp_driver_usb_serial_jtag nvs_flash)

# The stub link is the only link until the mesh and coordinator client land; remove with car_link_stub.c.
target_compile_definitions(${COMPONENT_LIB} PRIVATE CAR_LINK_STUB=1)

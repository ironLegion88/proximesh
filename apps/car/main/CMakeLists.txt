# core/loc is plain C99 with its own CMake project; its sources are compiled in here.
set(LOC_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../core/loc")
set(LOGIC_DIR "${CMAKE_CURRENT_LIST_DIR}/../logic")
# Coordinator link: the ESP-NOW mesh link by default. `idf.py -DCAR_LINK_STUB=1` builds the
# CLI-driven stub instead, for bench tests without a coordinator (G15 run_enable expiry timing).
if(CAR_LINK_STUB)
    set(LINK_SRCS car_link_stub.c)
    set(LINK_REQUIRES)
else()
    set(LINK_SRCS car_link_mesh.c "${LOGIC_DIR}/car_coord.c")
    set(LINK_REQUIRES coord pm_wire pm_net pm_espnow esp_hw_support)
endif()
idf_component_register(
    SRCS main.c motor.c encoder.c safety.c power.c nav.c cli.c uwb.c cal.c ${LINK_SRCS}
         "${LOGIC_DIR}/car_sm.c" "${LOGIC_DIR}/speed_pi.c" "${LOGIC_DIR}/run_wd.c" "${LOGIC_DIR}/bu03_uart2.c"
         "${LOGIC_DIR}/drv8833.c" "${LOGIC_DIR}/wheel_enc.c" "${LOGIC_DIR}/car_power.c" "${LOGIC_DIR}/car_oper.c"
         "${LOC_DIR}/loc_route.c" "${LOC_DIR}/loc_route_cal.c"
    INCLUDE_DIRS "." "${LOGIC_DIR}" "${LOC_DIR}" "../../common"
    LDFRAGMENTS linker.lf
    REQUIRES driver esp_driver_gpio esp_driver_ledc esp_driver_uart esp_driver_pcnt esp_adc esp_timer console
             esp_driver_usb_serial_jtag nvs_flash ${LINK_REQUIRES})
if(CAR_LINK_STUB)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE CAR_LINK_STUB=1)
endif()
# `idf.py -DCAR_NO_WHEELS=1` builds the no-wheels bench image: the stall check is off, so the zone
# rehearsal runs on a bare Glyph S3 with no motors or encoders. Never fit that image to the car.
if(CAR_NO_WHEELS)
    target_compile_definitions(${COMPONENT_LIB} PRIVATE CAR_NO_WHEELS=1)
endif()

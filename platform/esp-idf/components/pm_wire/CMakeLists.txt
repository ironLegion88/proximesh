# Wraps the portable C99 codec in protocol/pm_wire as an ESP-IDF component.
set(PM_WIRE_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../../protocol/pm_wire")
idf_component_register(SRCS "${PM_WIRE_DIR}/src/pm_wire.c"
                       INCLUDE_DIRS "${PM_WIRE_DIR}/include")

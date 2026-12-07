# Wraps the portable mesh library in core/net as an ESP-IDF component.
set(PM_NET_DIR "${CMAKE_CURRENT_LIST_DIR}/../../../../core/net")
idf_component_register(SRCS "${PM_NET_DIR}/src/pm_net.c" "${PM_NET_DIR}/src/pm_net_bridge.c"
                       INCLUDE_DIRS "${PM_NET_DIR}/include"
                       REQUIRES pm_wire)

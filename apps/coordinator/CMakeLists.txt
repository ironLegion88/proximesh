cmake_minimum_required(VERSION 3.16)
# pm_wire, pm_net and pm_espnow from platform/esp-idf/components; the coordinator kernel is the
# component `coord` in core/coord.
set(EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/../../platform/esp-idf/components"
                         "${CMAKE_CURRENT_LIST_DIR}/../../core/coord")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(proximesh_coordinator)

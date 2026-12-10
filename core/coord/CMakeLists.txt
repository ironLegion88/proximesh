# core/coord: zone coordinator and vehicle client kernels and the COMMAND STOP receiver
# (C99, no allocation, no I/O).
# Under ESP-IDF this directory is the component `coord` (add it to EXTRA_COMPONENT_DIRS);
# on the host it builds the library `pm_coord` and its tests.
if(ESP_PLATFORM)
  idf_component_register(SRCS pm_zone.c pm_coord.c pm_client.c pm_stop.c
                         INCLUDE_DIRS .
                         REQUIRES pm_wire)
  return()
endif()

add_library(pm_coord STATIC pm_zone.c pm_coord.c pm_client.c pm_stop.c)
target_include_directories(pm_coord PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
target_link_libraries(pm_coord PUBLIC pm_wire)
set_target_properties(pm_coord PROPERTIES C_STANDARD 99 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
if(NOT MSVC)
  target_compile_options(pm_coord PRIVATE -Wall -Wextra -Werror -pedantic)
endif()

add_executable(test_coord tests/test_coord.c)
target_link_libraries(test_coord PRIVATE pm_coord)
set_target_properties(test_coord PROPERTIES C_STANDARD 99)
add_test(NAME coord_kernel COMMAND test_coord)

# Seeded random-walk explorer: 200 walks of 90 s simulated time per CTest run.
# Longer runs: coord_explore <walks> <seconds> <first seed> [-v]
add_executable(coord_explore tests/explore.c)
target_link_libraries(coord_explore PRIVATE pm_coord)
set_target_properties(coord_explore PROPERTIES C_STANDARD 99)
add_test(NAME coord_explore COMMAND coord_explore 200 90 1)

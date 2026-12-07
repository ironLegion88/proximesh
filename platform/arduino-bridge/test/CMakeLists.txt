# Host tests for the pure logic of the Arduino bridge library (no Arduino, no radio).
#   cmake -S platform/arduino-bridge/test -B build/arduino-bridge
#   cmake --build build/arduino-bridge
#   ctest --test-dir build/arduino-bridge --output-on-failure
cmake_minimum_required(VERSION 3.16)
project(proximesh_arduino_bridge_host C CXX)
enable_testing()

set(LIB_SRC "${CMAKE_CURRENT_SOURCE_DIR}/../src")
add_library(pm_wire_vendored STATIC "${LIB_SRC}/pm_wire.c")
target_include_directories(pm_wire_vendored PUBLIC "${LIB_SRC}")
set_target_properties(pm_wire_vendored PROPERTIES C_STANDARD 99 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
target_compile_options(pm_wire_vendored PRIVATE -Wall -Wextra -Werror)

add_library(pm_leaf STATIC "${LIB_SRC}/pm_leaf_core.cpp")
target_link_libraries(pm_leaf PUBLIC pm_wire_vendored)
# The Arduino-ESP32 2.x toolchain compiles C++ as gnu++11; keep the logic valid there.
set_target_properties(pm_leaf PROPERTIES CXX_STANDARD 11 CXX_STANDARD_REQUIRED ON CXX_EXTENSIONS ON)
target_compile_options(pm_leaf PRIVATE -Wall -Wextra -Werror)

add_executable(test_leaf test_leaf.cpp)
target_link_libraries(test_leaf PRIVATE pm_leaf)
set_target_properties(test_leaf PROPERTIES CXX_STANDARD 11 CXX_STANDARD_REQUIRED ON CXX_EXTENSIONS ON)
target_compile_options(test_leaf PRIVATE -Wall -Wextra -Werror)
add_test(NAME leaf_logic COMMAND test_leaf)

# The vendored codec must match protocol/pm_wire.
find_package(Python3 COMPONENTS Interpreter)
if(Python3_FOUND)
  add_test(NAME vendored_codec_in_sync
           COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/../tools/sync_pm_wire.py" --check)
endif()

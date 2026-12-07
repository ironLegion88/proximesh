add_library(pm_wire STATIC pm_wire/src/pm_wire.c)
target_include_directories(pm_wire PUBLIC pm_wire/include)
set_target_properties(pm_wire PROPERTIES C_STANDARD 99 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
target_compile_options(pm_wire PRIVATE -Wall -Wextra -Werror)

add_executable(test_pm_wire tests/test_pm_wire.c)
target_link_libraries(test_pm_wire PRIVATE pm_wire)
set_target_properties(test_pm_wire PROPERTIES C_STANDARD 99)
add_test(NAME pm_wire_vectors COMMAND test_pm_wire "${CMAKE_CURRENT_SOURCE_DIR}/vectors")

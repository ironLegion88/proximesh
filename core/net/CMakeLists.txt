# pm_net: portable mesh library and host tests. Linked by the node app, the
# coordinator, the car and the UGV link; also wrapped as an ESP-IDF component.
add_library(pm_net STATIC src/pm_net.c src/pm_net_bridge.c)
target_include_directories(pm_net PUBLIC include)
target_link_libraries(pm_net PUBLIC pm_wire)
set_target_properties(pm_net PROPERTIES C_STANDARD 99 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
target_compile_options(pm_net PRIVATE -Wall -Wextra -Werror)

add_executable(test_pm_net tests/test_net.c)
target_include_directories(test_pm_net PRIVATE tests)
target_link_libraries(test_pm_net PRIVATE pm_net)
set_target_properties(test_pm_net PROPERTIES C_STANDARD 99 C_EXTENSIONS OFF)
add_test(NAME pm_net COMMAND test_pm_net)

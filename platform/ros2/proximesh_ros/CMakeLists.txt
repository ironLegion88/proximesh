cmake_minimum_required(VERSION 3.16)
project(proximesh_ros C)
set(CMAKE_C_STANDARD 99)
set(CMAKE_C_STANDARD_REQUIRED ON)

# The positioning maths is the repository's C library (core/loc), loaded from Python through ctypes.
set(PM_LOC_DIR ${CMAKE_CURRENT_SOURCE_DIR}/../../../core/loc CACHE PATH "core/loc sources")
add_library(pmloc SHARED
  ${PM_LOC_DIR}/loc_ingest.c ${PM_LOC_DIR}/loc_solve2d.c ${PM_LOC_DIR}/loc_route.c src/pmloc_abi.c)
target_include_directories(pmloc PRIVATE ${PM_LOC_DIR})
set_target_properties(pmloc PROPERTIES PREFIX "lib" WINDOWS_EXPORT_ALL_SYMBOLS ON)
if(NOT MSVC)
  target_compile_options(pmloc PRIVATE -O2 -Wall -Wextra)
endif()
if(UNIX)
  target_link_libraries(pmloc PRIVATE m)
endif()

find_package(ament_cmake QUIET)
if(ament_cmake_FOUND)
  # ROS 2 build (colcon): the Python package, with the library installed next to its modules.
  find_package(ament_cmake_python REQUIRED)
  ament_python_install_package(${PROJECT_NAME})
  install(TARGETS pmloc
    LIBRARY DESTINATION ${PYTHON_INSTALL_DIR}/${PROJECT_NAME}
    RUNTIME DESTINATION ${PYTHON_INSTALL_DIR}/${PROJECT_NAME})
  install(PROGRAMS scripts/ugv_uwb_node DESTINATION lib/${PROJECT_NAME})
  install(DIRECTORY launch config DESTINATION share/${PROJECT_NAME})
  ament_package()
endif()
# Without ROS (bench, tests): build the library only and point PM_LOC_LIB at it.

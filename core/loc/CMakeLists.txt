cmake_minimum_required(VERSION 3.16)
project(proximesh_loc C)
set(CMAKE_C_STANDARD 99)
set(CMAKE_C_STANDARD_REQUIRED ON)

add_library(loc STATIC loc_ingest.c loc_solve2d.c loc_route.c loc_route_cal.c)
target_include_directories(loc PUBLIC ${CMAKE_CURRENT_SOURCE_DIR})
if(NOT MSVC)
  target_compile_options(loc PRIVATE -Wall -Wextra)
  target_link_libraries(loc PUBLIC m)
endif()

include(CTest)
if(BUILD_TESTING)
  add_executable(test_loc tests/test_loc.c)
  target_link_libraries(test_loc loc)
  add_test(NAME loc_unit COMMAND test_loc)
  add_executable(test_route_cal tests/test_route_cal.c)
  target_link_libraries(test_route_cal loc)
  add_test(NAME loc_route_cal COMMAND test_route_cal)

  find_package(Python3 COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    set(SYNTH ${CMAKE_CURRENT_SOURCE_DIR}/../../host/uwb/synth.py)
    add_test(NAME loc_synth_multilat
      COMMAND ${CMAKE_COMMAND} -DPY=${Python3_EXECUTABLE} -DSYNTH=${SYNTH}
              -DTEST=$<TARGET_FILE:test_loc> -DKIND=multilat -DOUT=${CMAKE_CURRENT_BINARY_DIR}/synth_multilat.csv
              -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/run_synth.cmake)
    add_test(NAME loc_synth_route
      COMMAND ${CMAKE_COMMAND} -DPY=${Python3_EXECUTABLE} -DSYNTH=${SYNTH}
              -DTEST=$<TARGET_FILE:test_loc> -DKIND=route -DOUT=${CMAKE_CURRENT_BINARY_DIR}/synth_route.csv
              -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/run_synth.cmake)
  endif()
endif()

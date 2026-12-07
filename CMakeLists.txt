# Host-side build for the portable core and its tests. Firmware images are built
# with ESP-IDF from apps/node (see protocol/README.md).
cmake_minimum_required(VERSION 3.16)
project(proximesh_host C)
enable_testing()
add_subdirectory(protocol)
add_subdirectory(core/net)
add_subdirectory(core/coord)

cmake_minimum_required(VERSION 3.28...3.30)

include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/common/bootstrap.cmake" NO_POLICY_SCOPE)
project(${_name} VERSION ${_version})

include(compilerconfig)
include(defaults)
include(helpers)

add_library(${CMAKE_PROJECT_NAME} MODULE)
find_package(libobs REQUIRED)
target_link_libraries(${CMAKE_PROJECT_NAME} PRIVATE OBS::libobs)

if(WIN32)
  target_link_libraries(${CMAKE_PROJECT_NAME} PRIVATE ws2_32)
endif()

target_compile_features(${CMAKE_PROJECT_NAME} PRIVATE cxx_std_17)
target_sources(${CMAKE_PROJECT_NAME} PRIVATE src/plugin-main.cpp)
set_target_properties_plugin(${CMAKE_PROJECT_NAME} PROPERTIES OUTPUT_NAME ${_name})

# Standalone clock regression: no OBS runtime or hardware required.
enable_testing()
add_executable(nikio-clock-test src/bridge_clock_test.cpp)
target_compile_features(nikio-clock-test PRIVATE cxx_std_17)
add_test(NAME nikio-clock-test COMMAND nikio-clock-test)

add_executable(nikio-health-test src/bridge_health_test.cpp)
target_compile_features(nikio-health-test PRIVATE cxx_std_17)
add_test(NAME nikio-health-test COMMAND nikio-health-test)

cmake_minimum_required(VERSION 3.20)
project(deco_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_library(deco_core
    src/generated_constants.cpp
    src/lookup.cpp
    src/physics.cpp
    src/replay.cpp
    src/tissue_model.cpp
)
target_include_directories(deco_core PUBLIC include)
if(NOT MSVC)
    target_compile_options(deco_core PRIVATE -Wall -Wextra -Wpedantic)
endif()

if(EMSCRIPTEN)
    # WebAssembly module for the web UI: emcmake cmake -S core -B core/build-wasm
    add_executable(deco_wasm wasm/bindings.cpp)
    target_link_libraries(deco_wasm PRIVATE deco_core)
    target_link_options(deco_wasm PRIVATE
        -lembind
        -sMODULARIZE=1
        -sEXPORT_ES6=1
        -sEXPORT_NAME=createDecoCore
        -sENVIRONMENT=web,worker,node
        -sALLOW_MEMORY_GROWTH=1
    )
    set_target_properties(deco_wasm PROPERTIES OUTPUT_NAME deco_core SUFFIX ".mjs")
else()
    add_executable(deco_cli cli/deco_cli.cpp)
    target_link_libraries(deco_cli PRIVATE deco_core)

    enable_testing()
    add_executable(deco_core_tests tests/core_tests.cpp)
    target_link_libraries(deco_core_tests PRIVATE deco_core)
    add_test(NAME deco_core_tests COMMAND deco_core_tests)
endif()

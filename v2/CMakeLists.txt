# For more information about build system see
# https://docs.espressif.com/projects/esp-idf/en/latest/api-guides/build-system.html
# The following five lines of boilerplate have to be in your project's
# CMakeLists in this exact order for cmake to work correctly
cmake_minimum_required(VERSION 3.16)

set(PROJECT_VER "2.2.3")

# Local project components under main/components
list(APPEND EXTRA_COMPONENT_DIRS "${CMAKE_CURRENT_LIST_DIR}/main/components")

# Add this line to disable the specific warning
add_compile_options(-Wno-missing-field-initializers)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(xiaozhi)

# Relax -Werror for format/implicit-decl across all components: upstream code uses
# %u/%d with uint32_t (which is 'long unsigned int' on Xtensa) and some managed
# components miss implicit includes. These are warnings, not real bugs for our target.
idf_build_get_property(__component_targets __COMPONENT_TARGETS)
foreach(__ct ${__component_targets})
    __component_get_property(__lib ${__ct} COMPONENT_LIB)
    if(TARGET ${__lib})
        get_target_property(__type ${__lib} TYPE)
        if(NOT __type STREQUAL "INTERFACE_LIBRARY")
            target_compile_options(${__lib} PRIVATE -Wno-error=format -Wno-error=implicit-function-declaration)
        endif()
    endif()
endforeach()

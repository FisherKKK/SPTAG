# CMake高级实战 - SPTAG项目优化指南

## 课程目标

通过本课程，你将：
1. 掌握CMake高级特性在大型项目中的应用
2. 理解跨平台编译配置
3. 学习实际的性能优化技巧
4. 实战：优化SPTAG的CMake构建系统

## 一、现代CMake最佳实践

### 1.1 目标导向的CMake（Modern CMake）

```cmake
# ❌ 旧式CMake（不推荐）
include_directories(${Boost_INCLUDE_DIRS})
link_directories(${Boost_LIBRARY_DIRS})
add_definitions(-DBOOST_ALL_DYN_LINK)
add_executable(myapp main.cpp)
target_link_libraries(myapp ${Boost_LIBRARIES})

# ✅ 现代CMake（推荐）
add_executable(myapp main.cpp)
target_link_libraries(myapp
    PUBLIC
        Boost::system
        Boost::filesystem
        Boost::thread
)

target_compile_definitions(myapp
    PRIVATE
        MYAPP_VERSION="${PROJECT_VERSION}"
)

target_include_directories(myapp
    PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
)

/*
现代CMake优势:
1. 传递性编译需求（PUBLIC/PRIVATE/INTERFACE）
2. 更好的依赖管理
3. 更清晰的依赖关系
4. IDE支持更好

关键字说明:
- PRIVATE: 仅本目标需要
- PUBLIC: 本目标和依赖者都需要
- INTERFACE: 仅依赖者需要
*/
```

### 1.2 SPTAG CMake优化实战

```cmake
# 优化后的 CMakeLists.txt

cmake_minimum_required(VERSION 3.16)  # 提升版本要求
project(SPTAG
    VERSION 1.0.0
    DESCRIPTION "Space Partition Tree And Graph"
    LANGUAGES CXX
)

# ==================== 基础配置 ====================

# C++标准
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# 构建类型
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE "Release" CACHE STRING "Build type" FORCE)
    set_property(CACHE CMAKE_BUILD_TYPE PROPERTY STRINGS "Debug" "Release" "RelWithDebInfo" "MinSizeRel")
endif()

message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")

# 输出目录配置
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/bin)
set(CMAKE_LIBRARY_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/lib)
set(CMAKE_ARCHIVE_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR}/lib)

# ==================== 编译选项 ====================

# GCC/Clang通用选项
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    add_compile_options(
        -Wall                  # 所有警告
        -Wextra                # 额外警告
        -Wpedantic             # 严格标准
        -Wformat=2             # 格式字符串检查
        -Wformat-security      # 格式安全检查
        -Wnull-dereference     # 空指针解引用
        -Wdouble-promotion     # 隐式double转换
        -Wshadow               # 变量遮蔽
        -Wconversion           # 隐式转换
        -Wsign-conversion      # 符号转换
    )

    # Release优化
    set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG -march=native -mtune=native")

    # Debug配置
    set(CMAKE_CXX_FLAGS_DEBUG "-g -O0 -DDEBUG -fno-omit-frame-pointer")

    # RelWithDebInfo（推荐生产）
    set(CMAKE_CXX_FLAGS_RELWITHDEBINFO "-O2 -g -DNDEBUG -march=x86-64")

    # AddressSanitizer选项
    option(ENABLE_ASAN "Enable AddressSanitizer" OFF)
    if(ENABLE_ASAN)
        add_compile_options(-fsanitize=address -fno-omit-frame-pointer)
        add_link_options(-fsanitize=address)
        message(STATUS "AddressSanitizer enabled")
    endif()

    # ThreadSanitizer选项
    option(ENABLE_TSAN "Enable ThreadSanitizer" OFF)
    if(ENABLE_TSAN)
        add_compile_options(-fsanitize=thread)
        add_link_options(-fsanitize=thread)
        message(STATUS "ThreadSanitizer enabled")
    endif()

    # UndefinedBehaviorSanitizer选项
    option(ENABLE_UBSAN "Enable UndefinedBehaviorSanitizer" OFF)
    if(ENABLE_UBSAN)
        add_compile_options(-fsanitize=undefined -fno-sanitize-recover=undefined)
        add_link_options(-fsanitize=undefined)
        message(STATUS "UndefinedBehaviorSanitizer enabled")
    endif()

    # LTO选项
    option(ENABLE_LTO "Enable Link-Time Optimization" OFF)
    if(ENABLE_LTO)
        include(CheckIPOSupported)
        check_ipo_supported(RESULT result OUTPUT output)
        if(result)
            set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
            message(STATUS "LTO enabled")
        else()
            message(WARNING "LTO not supported: ${output}")
        endif()
    endif()

    # PGO选项
    option(ENABLE_PGO "Enable Profile-Guided Optimization" OFF)
    if(ENABLE_PGO)
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fprofile-generate=${CMAKE_BINARY_DIR}/pgo_data")
        file(MAKE_DIRECTORY ${CMAKE_BINARY_DIR}/pgo_data)
        message(STATUS "PGO enabled (instrumentation)")
    endif()

    # ccache支持
    find_program(CCACHE_PROGRAM ccache)
    if(CCACHE_PROGRAM)
        set(CMAKE_CXX_COMPILER_LAUNCHER ${CCACHE_PROGRAM})
        message(STATUS "ccache enabled: ${CCACHE_PROGRAM}")
    endif()
endif()

# MSVC配置
if(MSVC)
    add_compile_options(
        /W4                    # 高警告级别
        /WX                    # 警告视为错误
        /permissive-           # 严格标准
        /w14640                # 禁用某些无益警告
    )

    set(CMAKE_CXX_FLAGS_RELEASE "/O2 /GL /DNDEBUG")
    set(CMAKE_CXX_FLAGS_DEBUG "/Od /Zi /RTC1 /DDEBUG")
    set(CMAKE_CXX_FLAGS_RELWITHDEBINFO "/O2 /Zi /DNDEBUG")
endif()

# ==================== 依赖管理 ====================

# OpenMP
find_package(OpenMP REQUIRED)
if(OpenMP_CXX_FOUND)
    target_link_libraries(sptag_core PUBLIC OpenMP::OpenMP_CXX)
    message(STATUS "OpenMP found: ${OpenMP_CXX_VERSION}")
endif()

# Boost
find_package(Boost 1.67 REQUIRED COMPONENTS
    system
    filesystem
    thread
    serialization
    wserialization
    regex
    program_options
)

if(Boost_FOUND)
    message(STATUS "Boost version: ${Boost_VERSION}")
    message(STATUS "Boost include dirs: ${Boost_INCLUDE_DIRS}")
    message(STATUS "Boost libraries: ${Boost_LIBRARIES}")
endif()

# NUMA（可选）
find_package(PkgConfig)
if(PKG_CONFIG_FOUND)
    pkg_check_modules(NUMA libnuma)
    if(NUMA_FOUND)
        add_compile_options(${NUMA_CFLAGS_OTHER})
        message(STATUS "NUMA found: ${NUMA_VERSION}")
    endif()
endif()

# liburing（可选）
option(URING "Enable liburing for async I/O" OFF)
if(URING)
    find_path(uring_INCLUDE_DIR NAMES liburing.h)
    find_library(uring_LIBRARIES NAMES liburing.a liburing)

    if(uring_INCLUDE_DIR AND uring_LIBRARIES)
        add_library(uring::uring INTERFACE IMPORTED)
        set_target_properties(uring::uring PROPERTIES
            INTERFACE_LINK_LIBRARIES "${uring_LIBRARIES}"
            INTERFACE_INCLUDE_DIRECTORIES "${uring_INCLUDE_DIR}"
        )
        add_compile_definitions(DURING)
        message(STATUS "liburing enabled")
    else()
        message(FATAL_ERROR "liburing requested but not found")
    endif()
endif()

# RocksDB（可选）
option(ROCKSDB "Enable RocksDB" OFF)
if(ROCKSDB)
    find_package(RocksDB CONFIG)
    if(RocksDB_FOUND)
        add_compile_definitions(DROCKSDB)
        message(STATUS "RocksDB found: ${RocksDB_VERSION}")
    else()
        message(FATAL_ERROR "RocksDB requested but not found")
    endif()
endif()

# TBB（可选）
option(TBB "Enable Intel TBB" ON)
if(TBB)
    find_package(TBB)
    if(TBB_FOUND)
        add_compile_definitions(DTBB)
        message(STATUS "TBB found")
    else()
        message(WARNING "TBB requested but not found")
    endif()
endif()

# zstd（第三方）
add_subdirectory(ThirdParty/zstd/build/cmake)

# ==================== 核心库 ====================

# 收集源文件
file(GLOB_RECURSE SPTAG_CORE_SOURCES
    "AnnService/Core/*.cpp"
    "AnnService/Server/*.cpp"
    "AnnService/Client/*.cpp"
)

file(GLOB_RECURSE SPTAG_CORE_HEADERS
    "AnnService/Core/*.h"
    "AnnService/Server/*.h"
    "AnnService/Client/*.h"
)

# 核心静态库
add_library(sptag_core STATIC
    ${SPTAG_CORE_SOURCES}
)

target_include_directories(sptag_core
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
        $<INSTALL_INTERFACE:include>
    PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}
)

target_link_libraries(sptag_core
    PUBLIC
        Boost::system
        Boost::filesystem
        Boost::thread
        Boost::serialization
        Boost::regex
        OpenMP::OpenMP_CXX
        zstd::libzstd_shared
)

if(TBB_FOUND)
    target_link_libraries(sptag_core PUBLIC TBB::tbb)
endif()

if(URING_ENABLED)
    target_link_libraries(sptag_core PUBLIC uring::uring)
endif()

if(RocksDB_FOUND)
    target_link_libraries(sptag_core PUBLIC RocksDB::rocksdb)
endif()

if(NUMA_FOUND)
    target_link_libraries(sptag_core PUBLIC ${NUMA_LIBRARIES})
    target_include_directories(sptag_core PUBLIC ${NUMA_INCLUDE_DIRS})
endif()

# Windows特定配置
if(WIN32)
    target_link_libraries(sptag_core PUBLIC ws2_32)
endif()

# ==================== 可执行文件 ====================

option(BUILD_TOOLS "Build command-line tools" ON)
if(BUILD_TOOLS)
    # IndexBuilder
    add_executable(IndexBuilder "AnnService/tools/IndexBuilder.cpp")
    target_link_libraries(IndexBuilder PRIVATE sptag_core)

    # IndexSearcher
    add_executable(IndexSearcher "AnnService/tools/IndexSearcher.cpp")
    target_link_libraries(IndexSearcher PRIVATE sptag_core)
endif()

option(BUILD_SERVER "Build search server" ON)
if(BUILD_SERVER)
    add_executable(sptag_server "AnnService/Service/SearchService.cpp")
    target_link_libraries(sptag_server PRIVATE sptag_core)

    # 服务器特定配置
    if(WIN32)
        target_compile_definitions(sptag_server PRIVATE _WIN32_WINNT=0x0601)
    endif()
endif()

option(BUILD_CLIENT "Build search client" ON)
if(BUILD_CLIENT)
    add_executable(sptag_client "AnnService/Client/SearchClient.cpp")
    target_link_libraries(sptag_client PRIVATE sptag_core)
endif()

# ==================== GPU支持 ====================

option(BUILD_GPU "Build GPU support" OFF)
if(BUILD_GPU)
    enable_language(CUDA)
    add_subdirectory(GPUSupport)

    target_link_libraries(sptag_core PUBLIC sptag_gpu)
    target_compile_definitions(sptag_core DGPU)
    message(STATUS "GPU support enabled")
endif()

# ==================== 测试 ====================

option(BUILD_TESTING "Build tests" ON)
if(BUILD_TESTING)
    enable_testing()
    add_subdirectory(Test)

    # 添加测试
    add_test(NAME AlgoTest COMMAND SPTAGTest --run_test=AlgoTest)
    add_test(NAME PerfTest COMMAND SPTAGTest --run_test=PerfTest)
    add_test(NAME SPFreshTest COMMAND SPTAGTest --run_test=SPFreshTest)

    # 设置测试属性
    set_tests_properties(AlgoTest PROPERTIES
        TIMEOUT 300
        LABELS "unit"
    )
    set_tests_properties(PerfTest PROPERTIES
        TIMEOUT 600
        LABELS "performance"
    )
endif()

# ==================== Python包装 ====================

option(BUILD_PYTHON "Build Python wrapper" OFF)
if(BUILD_PYTHON)
    find_package(SWIG 4.0 REQUIRED)
    include(${SWIG_USE_FILE})

    set_property(SOURCE sptag.i PROPERTY CPLUSPLUS ON)
    set_property(SOURCE sptag.i PROPERTY SWIG_MODULE_NAME sptag)

    swig_add_library(pySPTAG
        LANGUAGE python
        SOURCES sptag.i
    )

    swig_link_libraries(pySPTAG sptag_core)

    # Python安装
    execute_process(
        COMMAND ${PYTHON_EXECUTABLE} -c "import sysconfig; print(sysconfig.get_path('purelib'))"
        OUTPUT_VARIABLE PYTHON_SITE_PACKAGES
        OUTPUT_STRIP_TRAILING_WHITESPACE
    )

    install(TARGETS _pySPTAG
        LIBRARY DESTINATION ${PYTHON_SITE_PACKAGES}
    )

    install(FILES ${CMAKE_CURRENT_BINARY_DIR}/sptag.py
        DESTINATION ${PYTHON_SITE_PACKAGES}
    )
endif()

# ==================== 版本信息 ====================

# Git版本信息
find_package(Git)
if(GIT_FOUND)
    execute_process(
        COMMAND ${GIT_EXECUTABLE} rev-parse --short HEAD
        OUTPUT_VARIABLE GIT_COMMIT_HASH
        OUTPUT_STRIP_TRAILING_WHITESPACE
        ERROR_QUIET
    )

    execute_process(
        COMMAND ${GIT_EXECUTABLE} describe --tags --abbrev=0
        OUTPUT_VARIABLE GIT_TAG
        OUTPUT_STRIP_TRAILING_WHITESPACE
        ERROR_QUIET
    )

    if(GIT_COMMIT_HASH)
        add_compile_definitions(SPTAG_GIT_VERSION="${GIT_COMMIT_HASH}")
    endif()
endif()

# 构建时间
string(TIMESTAMP BUILD_TIMESTAMP "%Y-%m-%d %H:%M:%S")
add_compile_definitions(SPTAG_BUILD_TIME="${BUILD_TIMESTAMP}")

# ==================== 安装配置 ====================

include(GNUInstallDirs)

# 安装核心库
install(TARGETS sptag_core
    EXPORT SPTAGTargets
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

# 安装头文件
install(DIRECTORY AnnService/Core/
    DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/SPTAG/Core
    FILES_MATCHING PATTERN "*.h"
)

# 安装可执行文件
if(BUILD_TOOLS)
    install(TARGETS IndexBuilder IndexSearcher
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
    )
endif()

if(BUILD_SERVER)
    install(TARGETS sptag_server
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
    )
endif()

if(BUILD_CLIENT)
    install(TARGETS sptag_client
        RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
    )
endif()

# 导出目标
install(EXPORT SPTAGTargets
    FILE SPTAGTargets.cmake
    NAMESPACE SPTAG::
    DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/SPTAG
)

# 创建配置文件
include(CMakePackageConfigHelpers)
write_basic_package_version_file(
    "${CMAKE_CURRENT_BINARY_DIR}/SPTAGConfigVersion.cmake"
    VERSION ${PROJECT_VERSION}
    COMPATIBILITY SameMajorVersion
)

configure_package_config_file(
    ${CMAKE_CURRENT_SOURCE_DIR}/cmake/SPTAGConfig.cmake.in
    ${CMAKE_CURRENT_BINARY_DIR}/SPTAGConfig.cmake
    INSTALL_DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/SPTAG
)

install(FILES
    ${CMAKE_CURRENT_BINARY_DIR}/SPTAGConfig.cmake
    ${CMAKE_CURRENT_BINARY_DIR}/SPTAGConfigVersion.cmake
    DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/SPTAG
)

# ==================== 打包 ====================

set(CPACK_PACKAGE_NAME "SPTAG")
set(CPACK_PACKAGE_VERSION ${PROJECT_VERSION})
set(CPACK_PACKAGE_DESCRIPTION_SUMMARY "Space Partition Tree And Graph")
set(CPACK_PACKAGE_VENDOR "Microsoft Research")

# RPM配置
set(CPACK_RPM_PACKAGE_LICENSE "MIT")
set(CPACK_RPM_PACKAGE_GROUP "Applications/Databases")
set(CPACK_RPM_PACKAGE_REQUIRES "boost >= 1.67, libaio, numactl")

# Debian配置
set(CPACK_DEBIAN_PACKAGE_DEPENDS "libboost-all-dev (>= 1.67), libaio1, libnuma1")

include(CPack)

# ==================== 汇总信息 ====================

message(STATUS "")
message(STATUS "================== SPTAG Configuration ==================")
message(STATUS "Version:           ${PROJECT_VERSION}")
message(STATUS "Build type:        ${CMAKE_BUILD_TYPE}")
message(STATUS "C++ compiler:      ${CMAKE_CXX_COMPILER_ID} ${CMAKE_CXX_COMPILER_VERSION}")
message(STATUS "Install prefix:    ${CMAKE_INSTALL_PREFIX}")
message(STATUS "")
message(STATUS "Options:")
message(STATUS "  BUILD_TOOLS:     ${BUILD_TOOLS}")
message(STATUS "  BUILD_SERVER:    ${BUILD_SERVER}")
message(STATUS "  BUILD_CLIENT:    ${BUILD_CLIENT}")
message(STATUS "  BUILD_GPU:       ${BUILD_GPU}")
message(STATUS "  BUILD_TESTING:   ${BUILD_TESTING}")
message(STATUS "  BUILD_PYTHON:    ${BUILD_PYTHON}")
message(STATUS "")
message(STATUS "Features:")
message(STATUS "  ENABLE_ASAN:     ${ENABLE_ASAN}")
message(STATUS "  ENABLE_TSAN:     ${ENABLE_TSAN}")
message(STATUS "  ENABLE_LTO:      ${ENABLE_LTO}")
message(STATUS "  ENABLE_PGO:      ${ENABLE_PGO}")
message(STATUS "  URING:           ${URING}")
message(STATUS "  ROCKSDB:         ${ROCKSDB}")
message(STATUS "  TBB:             ${TBB}")
message(STATUS "============================================================")
message(STATUS "")
```

## 二、高级CMake技巧

### 2.1 条件编译与平台检测

```cmake
# 平台检测宏

# 检测操作系统
if(WIN32)
    message(STATUS "Building for Windows")
    add_compile_definitions(_WIN32_WINNT=0x0601)  # Windows 7+
elseif(APPLE)
    message(STATUS "Building for macOS")
    # macOS特定配置
elseif(UNIX)
    message(STATUS "Building for Linux/Unix")
    # Linux特定配置
endif()

# 检测架构
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64|AMD64")
    message(STATUS "x86_64 architecture")
    set(ARCH_X86_64 ON)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "aarch64|ARM64")
    message(STATUS "ARM64 architecture")
    set(ARCH_ARM64 ON)
    # ARM特定优化
    add_compile_options(-march=armv8-a)
elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "armv7l")
    message(STATUS "ARMv7 architecture")
    add_compile_options(-march=armv7-a -mfpu=neon)
endif()

# 检测CPU特性
include(CheckCXXSourceCompiles)

# 检测AVX2支持
check_cxx_source_compiles("
    #include <immintrin.h>
    int main() {
        __m256i a = _mm256_set1_epi32(0);
        return 0;
    }
" HAVE_AVX2)

if(HAVE_AVX2)
    add_compile_definitions(HAVE_AVX2)
    message(STATUS "AVX2 supported")
endif()

# 检测AVX-512支持
check_cxx_source_compiles("
    #include <immintrin.h>
    int main() {
        __m512i a = _mm512_set1_epi32(0);
        return 0;
    }
" HAVE_AVX512F)

if(HAVE_AVX512F)
    add_compile_definitions(HAVE_AVX512F)
    message(STATUS "AVX-512 supported")
endif()

# 运行时CPU检测
check_cxx_source_compiles("
    #include <cpuid.h>
    int main() {
        unsigned int ax, bx, cx, dx;
        __get_cpuid(0, &ax, &bx, &cx, &dx);
        return 0;
    }
" HAVE_CPUID_H)

if(HAVE_CPUID_H)
    add_compile_definitions(HAVE_CPUID_H)
endif()

/*
平台检测最佳实践:
1. 使用CMake内置变量
2. 编译时检测特性
3. 提供fallback实现
4. 清晰的日志输出
*/
```

### 2.2 生成配置头文件

```cmake
# 生成配置头文件

# configure_file会替换@VAR@为变量值
configure_file(
    ${CMAKE_CURRENT_SOURCE_DIR}/config.h.in
    ${CMAKE_CURRENT_BINARY_DIR}/config.h
    @ONLY
)

# 使其可被其他目标使用
target_include_directories(sptag_core PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}>
)

# config.h.in
/*
 * SPTAG Configuration
 * Auto-generated by CMake
 */

#ifndef SPTAG_CONFIG_H
#define SPTAG_CONFIG_H

// 版本信息
#define SPTAG_VERSION "@PROJECT_VERSION@"
#define SPTAG_VERSION_MAJOR @PROJECT_VERSION_MAJOR@
#define SPTAG_VERSION_MINOR @PROJECT_VERSION_MINOR@
#define SPTAG_VERSION_PATCH @PROJECT_VERSION_PATCH@

// Git信息
#cmakedefine SPTAG_GIT_VERSION "@SPTAG_GIT_VERSION@"
#define SPTAG_BUILD_TIME "@BUILD_TIMESTAMP@"

// 平台信息
#cmakedefine ARCH_X86_64
#cmakedefine ARCH_ARM64

// SIMD支持
#cmakedefine HAVE_AVX2
#cmakedefine HAVE_AVX512F
#cmakedefine HAVE_NEON

// 特性支持
#cmakedefine ENABLE_OPENMP
#cmakedefine ENABLE_GPU
#cmakedefine ENABLE_URING
#cmakedefine ENABLE_ROCKSDB

// 编译模式
#cmakedefine DEBUG_MODE
#cmakedefine ENABLE_ASAN
#cmakedefine ENABLE_TSAN
#cmakedefine ENABLE_LTO

// 性能配置
#cmakedefine SPTAG_USE_NUMA
#define SPTAG_DEFAULT_THREAD_POOL_SIZE @DEFAULT_THREAD_POOL_SIZE@
#define SPTAG_CACHE_LINE_SIZE @CACHE_LINE_SIZE@

#endif // SPTAG_CONFIG_H
```

### 2.3 自定义编译目标

```cmake
# 自定义目标

# 格式化代码目标
find_program(CLANG_FORMAT clang-format)
if(CLANG_FORMAT)
    add_custom_target(format
        COMMAND ${CLANG_FORMAT} -i -style=file
            AnnService/Core/*.cpp
            AnnService/Core/*.h
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
        COMMENT "Formatting code with clang-format"
    )
endif()

# 静态分析目标
find_program(CPPCHECK cppcheck)
if(CPPCHECK)
    add_custom_target(analyze
        COMMAND ${CPPCHECK}
            --enable=all
            --inconclusive
            --suppress=missingIncludeSystem
            --xml
            --xml-version=2
            AnnService/Core/
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
        COMMENT "Running static analysis with cppcheck"
    )
endif()

# 文档生成目标
find_program(DOXYGEN doxygen)
if(DOXYGEN)
    add_custom_target(docs
        COMMAND ${DOXYGEN} Doxyfile
        WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR}
        COMMENT "Generating documentation with doxygen"
    )
endif()

# 性能测试目标
add_custom_target(perf
    COMMAND ${CMAKE_CTEST_COMMAND}
        --output-on-failure
        --label-regex "performance"
    DEPENDS SPTAGTest
    COMMENT "Running performance tests"
)

# 内存检查目标
add_custom_target(memcheck
    COMMAND ${CMAKE_CTEST_COMMAND}
        --test-command valgrind
            --leak-check=full
            --show-leak-kinds=all
            --track-origins=yes
            $<TARGET_FILE:SPTAGTest>
    DEPENDS SPTAGTest
    COMMENT "Running memory leak check"
)

# 代码覆盖率目标
option(ENABLE_COVERAGE "Enable code coverage" OFF)
if(ENABLE_COVERAGE)
    add_compile_options(--coverage)
    add_link_options(--coverage)

    add_custom_target(coverage
        COMMAND ${CMAKE_COMMAND} -E remove_directory coverage
        COMMAND ${CMAKE_COMMAND} -E make_directory coverage
        COMMAND lcov --capture --directory . --output-file coverage/coverage.info
        COMMAND lcov --remove coverage/coverage.info '/usr/*' --output-file coverage/coverage_cleaned.info
        COMMAND genhtml coverage/coverage_cleaned.info --output-directory coverage/html
        WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
        COMMENT "Generating code coverage report"
    )
endif()

// PGO训练目标
if(ENABLE_PGO)
    add_custom_target(pgo_train
        COMMAND ${CMAKE_CURRENT_SOURCE_DIR}/scripts/pgo_training.sh
        WORKING_DIRECTORY ${CMAKE_BINARY_DIR}
        COMMENT "Running PGO training workload"
    )

    add_custom_target(pgo_use
        COMMAND ${CMAKE_COMMAND}
            -DCMAKE_CXX_FLAGS="-fprofile-use=${CMAKE_BINARY_DIR}/pgo_data"
            ${CMAKE_CURRENT_SOURCE_DIR}
        COMMAND ninja -j$(nproc)
        DEPENDS pgo_train
        COMMENT "Rebuilding with PGO profiles"
    )
endif()

# 完整检查目标（CI/CD友好）
add_custom_target(check
    COMMAND ${CMAKE_CTEST_COMMAND}
        --output-on-failure
        --timeout 300
    DEPENDS SPTAGTest
    COMMENT "Running all tests"
)

# 清理所有目标
add_custom_target(distclean
    COMMAND ${CMAKE_COMMAND} -E remove_directory ${CMAKE_BINARY_DIR}
    COMMENT "Cleaning build directory completely"
)

/*
自定义目标最佳实践:
1. 检测工具是否存在
2. 依赖关系正确
3. 工作目录明确
4. 输出信息清晰
5. CI/CD友好
*/
```

## 三、编译配置实战

### 3.1 编译选项详解

```cmake
# ==================== 常用编译选项详解 ====================

# 1. 警告相关
add_compile_options(
    -Wall              # 基础警告（强烈推荐）
    -Wextra            # 额外警告（推荐）
    -Wpedantic         # 严格标准（可选，较严格）
    -Werror            # 警告视为错误（CI推荐）
    -Wno-error=...     # 某些警告不视为错误
)

# 具体警告开关
add_compile_options(
    -Wuninitialized    # 未初始化变量
    -Wunused           # 未使用变量
    -Wshadow           # 变量遮蔽
    -Wconversion       # 隐式转换
    -Wsign-compare     # 有符号/无符号比较
    -Wcast-align       # 对齐警告
    -Wfloat-equal      # 浮点相等比较
    -Wnull-dereference # 空指针解引用
)

# 2. 优化相关
set(CMAKE_CXX_FLAGS_RELEASE "-O3")        # 最高优化
set(CMAKE_CXX_FLAGS_RELEASE "-O2")        # 标准优化
set(CMAKE_CXX_FLAGS_RELEASE "-Os")        # 优化大小
set(CMAKE_CXX_FLAGS_RELEASE "-Oz")        # 更激进的大小优化

# CPU特定优化
add_compile_options(
    -march=x86-64     # 基础x86-64
    -march=native     # 当前CPU（不推荐生产）
    -mtune=generic    # 通用调优
    -mtune=haswell    # 特定CPU调优
)

# 3. 调试相关
add_compile_options(
    -g                # 生成调试信息
    -g0               # 无调试信息
    -g1               # 最小调试信息
    -g2               # 默认调试信息
    -g3               # 最大调试信息
    -ggdb             # GDB扩展格式
    -fno-omit-frame-pointer  # 保留帧指针
)

# 4. 代码生成
add_compile_options(
    -fPIC             # 位置无关代码（共享库必须）
    -fPIE             # 位置无关可执行
    -fno-plt          # 禁用PLT（安全）
    -ffunction-sections    # 每个函数独立段
    -fdata-sections        # 每个数据独立段
)

# 5. 链接优化
add_link_options(
    -Wl,--gc-sections     # 删除未使用段
    -Wl,--icf=all         # 相同函数合并
    -Wl,-O3               # 链接时优化
    -Wl,--sort-common     # 排序公共符号
    -Wl,--as-needed       # 只链接需要的库
)

# 6. 安全相关
add_compile_options(
    -fstack-protector           # 栈保护
    -fstack-protector-strong    # 强栈保护（推荐）
    -fstack-protector-all       # 所有函数栈保护
    -D_FORTIFY_SOURCE=2         # fortify源码
    -fno-strict-aliasing        # 禁用严格别名
)

add_link_options(
    -Wl,-z,relro        # 重定位只读
    -Wl,-z,now          # 立即绑定
    -Wl,-z,noexecstack  # 栈不可执行
)

# 7. 语言标准
set(CMAKE_CXX_STANDARD 17)         # C++17
set(CMAKE_CXX_STANDARD 20)         # C++20
set(CMAKE_CXX_STANDARD 23)         # C++23
set(CMAKE_CXX_EXTENSIONS OFF)      # 严格标准
```

### 3.2 链接库管理

```cmake
# ==================== 链接库管理 ====================

# 方式1: 使用目标（推荐）
find_package(Boost 1.67 REQUIRED COMPONENTS system filesystem)
target_link_libraries(myapp
    PUBLIC
        Boost::system
        Boost::filesystem
)

# 方式2: 使用变量（传统）
find_package(Boost 1.67 REQUIRED)
target_link_libraries(myapp
    PUBLIC
        ${Boost_LIBRARIES}
)
target_include_directories(myapp
    PUBLIC
        ${Boost_INCLUDE_DIRS}
)

# 方式3: 手动指定
target_link_libraries(myapp
    PUBLIC
        /usr/lib/x86_64-linux-gnu/libboost_system.so
        /usr/lib/x86_64-linux-gnu/libboost_filesystem.so
)

# 静态链接特定库
target_link_libraries(myapp
    PUBLIC
        -Wl,-Bstatic
        -lboost_system
        -Wl,-Bdynamic
        -lpthread
)

# 动态加载库
add_library(external_lib SHARED IMPORTED)
set_target_properties(external_lib PROPERTIES
    IMPORTED_LOCATION /path/to/lib.so
    IMPORTED_IMPLIB /path/to/lib.lib  # Windows
    INTERFACE_INCLUDE_DIRECTORIES /path/to/include
)

# 控制链接顺序
target_link_libraries(myapp
    PRIVATE
        library1
        library2
        library3
)
# 链接顺序：library1 -> library2 -> library3

# 链接目录
target_link_directories(myapp
    PRIVATE
        /opt/custom/lib
        ${CMAKE_BINARY_DIR}/lib
)

# 链选项
target_link_options(myapp
    PRIVATE
        -Wl,--as-needed
        -Wl,--no-copy-dt-needed-entries
)

/*
链接库最佳实践:
1. 优先使用IMPORTED目标
2. 明确可见性（PUBLIC/PRIVATE/INTERFACE）
3. 注意链接顺序
4. 使用find_package查找库
5. 避免绝对路径
*/
```

### 3.3 预编译头实战

```cmake
# ==================== 预编译头实战 ====================

# 方法1: CMake原生支持（CMake 3.16+）
if(CMAKE_VERSION VERSION_GREATER_EQUAL "3.16")
    # 创建PCH文件
    target_precompile_headers(sptag_core PUBLIC
        # C++标准库
        <atomic>
        <memory>
        <vector>
        <string>
        <array>
        <map>
        <unordered_map>
        <set>
        <algorithm>
        <functional>
        <thread>
        <mutex>
        <condition_variable>

        # Boost库
        <boost/smart_ptr/shared_ptr.hpp>
        <boost/smart_ptr/make_shared.hpp>
        <boost/thread.hpp>
        <boost/asio.hpp>
        <boost/serialization/vector.hpp>

        # 项目头文件
        "AnnService/Core/Common.h"
        "AnnService/Core/VectorIndex.h"
    )

    message(STATUS "Precompiled headers enabled")
endif()

# 方法2: 手动创建PCH（旧版CMake兼容）
if(USE_PCH)
    # 创建PCH源文件
    configure_file(
        ${CMAKE_CURRENT_SOURCE_DIR}/cmake/pch.h
        ${CMAKE_CURRENT_BINARY_DIR}/pch.h
        COPYONLY
    )

    # 编译PCH
    add_custom_command(
        OUTPUT ${CMAKE_CURRENT_BINARY_DIR}/pch.h.gch
        COMMAND ${CMAKE_CXX_COMPILER}
            -x c++-header
            ${CMAKE_CXX_FLAGS}
            -c ${CMAKE_CURRENT_BINARY_DIR}/pch.h
            -o ${CMAKE_CURRENT_BINARY_DIR}/pch.h.gch
        DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/pch.h
        COMMENT "Generating precompiled header"
    )

    # 自定义目标
    add_custom_target(pch DEPENDS ${CMAKE_CURRENT_BINARY_DIR}/pch.h.gch)

    # 使用PCH
    add_compile_options(-include ${CMAKE_CURRENT_BINARY_DIR}/pch.h)
endif()

# PCH头文件内容示例
// cmake/pch.h

#ifndef PCH_H
#define PCH_H

// C++标准库（稳定不变）
#include <atomic>
#include <memory>
#include <unique_ptr>
#include <shared_ptr>
#include <weak_ptr>

#include <vector>
#include <string>
#include <array>
#include <deque>
#include <list>
#include <map>
#include <unordered_map>
#include <set>
#include <unordered_set>

#include <algorithm>
#include <functional>
#include <iterator>
#include <numeric>
#include <tuple>

#include <thread>
#include <mutex>
#include <condition_variable>
#include <future>
#include <chrono>

#include <iostream>
#include <sstream>
#include <fstream>
#include <iomanip>

#include <exception>
#include <stdexcept>
#include <system_error>
#include <errno.h>

#include <cmath>
#include <cstring>
#include <cstdio>
#include <cstdlib>

#include <type_traits>
#include <initializer_list>

// Boost（稳定不变）
#include <boost/smart_ptr/shared_ptr.hpp>
#include <boost/smart_ptr/make_shared.hpp>
#include <boost/smart_ptr/enable_shared_from_this.hpp>

#include <boost/thread.hpp>
#include <boost/thread/lock_types.hpp>
#include <boost/thread/condition_variable.hpp>

#include <boost/asio.hpp>
#include <boost/system/error_code.hpp>

#include <boost/serialization/vector.hpp>
#include <boost/serialization/shared_ptr.hpp>
#include <boost/serialization/split_free.hpp>

#include <boost/filesystem.hpp>
#include <boost/filesystem/path.hpp>

#include <boost/program_options.hpp>

#include <boost/optional.hpp>

// 项目核心头文件（谨慎选择）
#include "config.h"
#include "Common.h"

#endif // PCH_H

/*
PCH最佳实践:
1. 只包含稳定不变的头文件
2. 按包含频率排序
3. 避免模板代码
4. 定期清理和更新
5. 考虑代码大小

性能提升:
- 首次编译: 相同或略慢
- 增量编译: 30-50%加速
- 头文件修改: 只需重建PCH

注意事项:
1. 增加二进制大小
2. 调试信息可能不完整
3. 需要谨慎选择内容
*/
```

## 四、实战构建脚本

### 4.1 多配置构建脚本

```bash
#!/bin/bash
# build_all_configs.sh - 构建所有配置

set -e

BUILD_BASE="build_configs"
CONFIGS=(
    "Debug:Debug"
    "Release:Release"
    "RelWithDebInfo:RelWithDebInfo"
    "MinSizeRel:MinSizeRel"
    "Asan:Debug:-DENABLE_ASAN=ON"
    "Tsan:Debug:-DENABLE_TSAN=ON"
    "LTO:Release:-DENABLE_LTO=ON"
    "PGO:Release:-DENABLE_PGO=ON"
    "Native:Release:-DENABLE_NATIVE_OPTIMIZATIONS=ON"
)

echo "======================================"
echo "Building All Configurations"
echo "======================================"
echo ""

for config in "${CONFIGS[@]}"; do
    IFS=':' read -r name type opts <<< "$config"

    BUILD_DIR="${BUILD_BASE}/${name}"
    echo "=== Building: ${name} ==="

    # 清理
    rm -rf "${BUILD_DIR}"

    # 配置
    cmake -B "${BUILD_DIR}" \
        -DCMAKE_BUILD_TYPE=${type} \
        ${opts} \
        -GNinja \
        . > /dev/null

    # 编译
    cmake --build "${BUILD_DIR}" -j$(nproc)

    # 获取二进制大小
    if [ -f "${BUILD_DIR}/bin/sptag_server" ]; then
        SIZE=$(du -sh "${BUILD_DIR}/bin/sptag_server" | cut -f1)
        echo "Binary size: ${SIZE}"
    fi

    echo ""
done

# 生成对比表
echo "======================================"
echo "Configuration Comparison"
echo "======================================"
printf "%-20s %-15s %-15s\n" "Configuration" "Binary Size" "Build Time"
echo "----------------------------------------"

for config in "${CONFIGS[@]}"; do
    IFS=':' read -r name type opts <<< "$config"
    BUILD_DIR="${BUILD_BASE}/${name}"

    if [ -f "${BUILD_DIR}/bin/sptag_server" ]; then
        SIZE=$(du -k "${BUILD_DIR}/bin/sptag_server" | cut -f1)
        printf "%-20s %-15s\n" "${name}" "${SIZE}KB"
    fi
done
```

### 4.2 CI/CD构建脚本

```yaml
# .github/workflows/build.yml

name: SPTAG Build Matrix

on:
  push:
    branches: [main, develop]
  pull_request:
  workflow_dispatch:

env:
  BUILD_DIR: build
  CCACHE_DIR: ${{ github.workspace }}/.ccache

jobs:
  # 快速检查（5分钟内完成）
  quick-check:
    name: Quick Checks
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Format check
      run: |
        find AnnService/Core -name "*.cpp" -o -name "*.h" | \
          xargs clang-format --dry-run --Werror

    - name: Header guards
      run: |
        ./scripts/check_header_guards.sh

    - name: Copyright headers
      run: |
        ./scripts/check_copyright.sh

  # 构建矩阵
  build:
    name: ${{ matrix.config.name }}
    runs-on: ${{ matrix.config.os }}
    needs: quick-check
    strategy:
      fail-fast: false
      matrix:
        config:
          - name: Ubuntu-GCC-Debug
            os: ubuntu-latest
            cc: gcc
            cxx: g++
            build_type: Debug
            sanitizer: ""

          - name: Ubuntu-GCC-Release
            os: ubuntu-latest
            cc: gcc
            cxx: g++
            build_type: Release
            sanitizer: ""

          - name: Ubuntu-GCC-ASAN
            os: ubuntu-latest
            cc: gcc
            cxx: g++
            build_type: Debug
            sanitizer: -DENABLE_ASAN=ON

          - name: Ubuntu-GCC-TSAN
            os: ubuntu-latest
            cc: gcc
            cxx: g++
            build_type: Debug
            sanitizer: -DENABLE_TSAN=ON

          - name: Ubuntu-Clang-Release
            os: ubuntu-latest
            cc: clang
            cxx: clang++
            build_type: Release
            sanitizer: ""

          - name: Ubuntu-GCC-LTO
            os: ubuntu-latest
            cc: gcc
            cxx: g++
            build_type: Release
            extra: -DENABLE_LTO=ON

          - name: MacOS-Clang-Release
            os: macos-latest
            cc: clang
            cxx: clang++
            build_type: Release

    steps:
    - name: Checkout
      uses: actions/checkout@v3

    - name: Install dependencies
      run: |
        if [ "$RUNNER_OS" == "Linux" ]; then
          sudo apt-get update
          sudo apt-get install -y \
            ninja-build \
            ccache \
            libboost-all-dev \
            libaio-dev \
            libnuma-dev
        elif [ "$RUNNER_OS" == "macOS" ]; then
          brew install ninja ccache boost
        fi

    - name: Setup ccache
      uses: actions/cache@v3
      with:
        path: .ccache
        key: ccache-${{ matrix.config.name }}-${{ github.sha }}
        restore-keys: |
          ccache-${{ matrix.config.name }}-

    - name: Configure
      run: |
        cmake -B ${BUILD_DIR} \
          -DCMAKE_BUILD_TYPE=${{ matrix.config.build_type }} \
          -DCMAKE_C_COMPILER=${{ matrix.config.cc }} \
          -DCMAKE_CXX_COMPILER=${{ matrix.config.cxx }} \
          -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
          ${{ matrix.config.sanitizer }} \
          ${{ matrix.config.extra }} \
          -GNinja

    - name: Build
      run: |
        cmake --build ${BUILD_DIR} -j$(nproc)

    - name: Test
      run: |
        ctest --test-dir ${BUILD_DIR} \
          --output-on-failure \
          --timeout 300

    - name: Upload artifacts
      if: matrix.config.build_type == 'Release'
      uses: actions/upload-artifact@v3
      with:
        name: binaries-${{ matrix.config.name }}
        path: ${BUILD_DIR}/bin/*
        retention-days: 7

  # 性能测试（仅main分支）
  perf-test:
    name: Performance Tests
    runs-on: ubuntu-latest
    needs: build
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    steps:
    - uses: actions/checkout@v3

    - name: Install dependencies
      run: |
        sudo apt-get update
        sudo apt-get install -y ninja-build libboost-all-dev

    - name: Build Release
      run: |
        cmake -B build -DCMAKE_BUILD_TYPE=Release -GNinja
        cmake --build build -j$(nproc)

    - name: Run performance tests
      run: |
        ./build/bin/SPTAGTest --run_test=PerfTest --log_level=message

    - name: Upload results
      uses: actions/upload-artifact@v3
      with:
        name: perf-results
        path: perf_results.json
```

## 五、常见问题与调试

### 5.1 CMake调试技巧

```cmake
# 调试CMake脚本

# 方法1: 使用message()输出
message(STATUS "Variable value: ${MY_VARIABLE}")
message(WARNING "This is a warning")
message(AUTHOR_WARNING "Developer warning")
(SEND_ERROR "Continue but mark as failed")

# 方法2: 打印所有变量
execute_process(COMMAND ${CMAKE_COMMAND} -L . OUTPUT_VARIABLE CMAKE_ALL_VARS)
message(STATUS "All CMake variables:\n${CMAKE_ALL_VARS}")

# 方法3: 打印特定属性
get_target_property(TARGET_TYPE sptag_core TYPE)
message(STATUS "Target type: ${TARGET_TYPE}")

get_target_property(INCLUDE_DIRS sptag_core INCLUDE_DIRECTORIES)
message(STATUS "Include dirs: ${INCLUDE_DIRS}")

# 方法4: 追踪依赖
include(CMakePrintHelpers)
cmake_print_properties(TARGETS sptag_core
    PROPERTIES
        TYPE
        LINK_LIBRARIES
        INCLUDE_DIRECTORIES
        COMPILE_DEFINITIONS
)

# 方法5: 详细模式
# 命令行: cmake -DCMAKE_VERBOSE_MAKEFILE=ON ..
# 或在脚本中:
set(CMAKE_VERBOSE_MAKEFILE ON)

# 方法6: 跟踪模式
# 命令行: cmake --trace ..
# 或更详细的跟踪:
# cmake --trace-expand --trace-source=AnnService/CMakeLists.txt ..
```

### 5.2 常见错误处理

```cmake
# 错误处理最佳实践

# 1. 必需依赖
find_package(Boost 1.67 REQUIRED COMPONENTS system filesystem)
if(NOT Boost_FOUND)
    message(FATAL_ERROR "Boost not found. Install with: sudo apt-get install libboost-all-dev")
endif()

# 2. 可选依赖
find_package(NUMA)
if(NUMA_FOUND)
    target_compile_definitions(sptag_core PUBLIC HAVE_NUMA)
    message(STATUS "NUMA found and enabled")
else()
    message(WARNING "NUMA not found. Performance may be suboptimal.")
    message(WARNING "Install with: sudo apt-get install libnuma-dev")
endif()

# 3. 版本检查
if(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    if(CMAKE_CXX_COMPILER_VERSION VERSION_LESS "9.0")
        message(WARNING "GCC < 9.0 detected. Some features may not work.")
    endif()
endif()

# 4. 平台兼容性
if(WIN32 AND NOT MSVC)
    message(FATAL_ERROR "Only MSVC is supported on Windows")
endif()

# 5. 编译特性检测
include(CheckCXXSourceCompiles)
check_cxx_source_compiles("
    #include <atomic>
    int main() {
        std::atomic<int> x(0);
        x.is_lock_free();
        return 0;
    }
" HAVE_ATOMIC_LOCK_FREE)

if(NOT HAVE_ATOMIC_LOCK_FREE)
    message(FATAL_ERROR "Lock-free atomics not supported")
endif()

# 6. 安全配置
if(DEFINED ENV{CI} AND NOT CMAKE_BUILD_TYPE MATCHES "Release")
    message(WARNING "CI detected with non-Release build. Consider using Release.")
endif()

# 7. 选项验证
if(ENABLE_PGO AND ENABLE_LTO)
    message(AUTHOR_WARNING "PGO and LTO both enabled. This may not be beneficial.")
endif()

# 8. 文件系统检查
if(NOT EXISTS "${CMAKE_SOURCE_DIR}/AnnService/Core")
    message(FATAL_ERROR "Core directory not found. Are you in the right directory?")
endif()
```

## 六、性能对比与基准

### 6.1 编译选项性能对比

```bash
#!/bin/bash
# benchmark_compile_options.sh

# 测试不同的编译选项对性能的影响

source_file="test/DistanceBenchmark.cpp"
iterations=5

options=(
    "-O0"
    "-O1"
    "-O2"
    "-O3"
    "-O3 -march=native"
    "-O3 -march=native -flto"
    "-O2 -g"
    "-Os"
)

echo "Compilation Options Performance Benchmark"
echo "========================================="
echo ""
printf "%-30s %-15s %-15s %-15s\n" "Options" "Time (us)" "Size (KB)" "IPC"
echo "----------------------------------------------------------------"

for opt in "${options[@]}"; do
    # 编译
    g++ ${opt} -std=c++17 -o benchmark ${source_file} -lpthread 2>/dev/null

    if [ $? -ne 0 ]; then
        printf "%-30s %-15s\n" "${opt}" "FAILED"
        continue
    fi

    # 获取二进制大小
    size=$(ls -k benchmark | awk '{print $1}')

    # 运行基准测试
    total_time=0
    for i in $(seq 1 ${iterations}); do
        time=$(./benchmark | grep "Average" | awk '{print $2}')
        total_time=$(echo "$total_time + $time" | bc)
    done
    avg_time=$(echo "scale=2; $total_time / $iterations" | bc)

    # 运行perf获取IPC
    ipc=$(perf stat -e instructions,cycles ./benchmark 2>&1 | \
          grep "insn per cycle" | awk '{print $4}')

    printf "%-30s %-15s %-15s %-15s\n" "${opt}" "${avg_time}" "${size}" "${ipc}"

    rm -f benchmark
done

# 预期输出示例：
# Compilation Options Performance Benchmark
# =========================================
# Options                       Time (us)       Size (KB)       IPC
# ----------------------------------------------------------------
# -O0                           45230           124            0.52
# -O1                           28450           98             1.12
# -O2                           15670           105            1.45
# -O3                           14820           125            1.52
# -O3 -march=native             13560           128            1.58
# -O3 -march=native -flto       12940           115            1.63
# -O2 -g                        15980           142            1.43
# -Os                           18240           89             1.38
```

## 七、总结

### CMake最佳实践检查清单

**基础配置:**
- [ ] C++17或更高标准
- [ ] CMAKE_BUILD_TYPE明确设置
- [ ] 现代CMake目标导向
- [ ] 清晰的输出目录结构

**编译选项:**
- [ ] 警告选项（-Wall -Wextra）
- [ ] Release优化（-O3 或 -O2）
- [ ] 生产考虑（-march兼容性）
- [ ] 安全选项（栈保护等）

**依赖管理:**
- [ ] 使用find_package
- [ ] IMPORTED目标
- [ ] 可选依赖正确处理
- [ ] 清晰的错误消息

**测试支持:**
- [ ] enable_testing()
- [ ] 合理的超时设置
- [ ] 测试标签分类
- [ ] CI/CD集成

**文档生成:**
- [ ] 配置头文件
- [ ] 版本信息嵌入
- [ ] 清晰的配置总结
- [ ] 帮助目标

**性能优化:**
- [ ] ccache支持
- [ ] PCH配置
- [ ] LTO选项
- [ ] PGO支持

---

**课程提醒**: CMake是构建系统的核心，但不要过度优化。清晰的构建配置比复杂的技巧更重要。每次改进都要测量效果。

# CMake编译优化实战

## 课程目标

通过本课程，你将：
1. 掌握CMake高级配置技巧
2. 理解编译优化与链接优化
3. 学习跨平台构建策略
4. 实战：优化SPTAG项目的CMake构建

## 一、CMake基础优化

### 1.1 构建类型优化

```cmake
# CMakeLists.txt 基础配置

# 设置C++标准
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# 构建类型配置
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

message(STATUS "Build type: ${CMAKE_BUILD_TYPE}")

# 针对不同构建类型的优化
set(CMAKE_CXX_FLAGS_DEBUG "-g -O0 -Wall -Wextra -Wpedantic")
set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG -march=native -mtune=native")
set(CMAKE_CXX_FLAGS_RELWITHDEBINFO "-O2 -g -DNDEBUG")

/*
优化要点:
1. Release: -O3 最高优化，-march=native 针对当前CPU优化
2. Debug: -O0 无优化，-g 完整调试信息
3. RelWithDebInfo: 平衡性能与调试能力
*/
```

### 1.2 编译器特定优化

```cmake
# 检测编译器并应用特定优化

if(CMAKE_CXX_COMPILER_ID MATCHES "GNU")
    # GCC/G++
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -pthread -fuse-linker-plugin")

    # GCC版本检测
    if(CMAKE_CXX_COMPILER_VERSION VERSION_GREATER_EQUAL "9.0")
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fstack-clash-protection")
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fcf-protection=full")
    endif()

    # 链接时优化 (LTO)
    set(ENABLE_LTO OFF CACHE BOOL "Enable Link-Time Optimization")
    if(ENABLE_LTO)
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -flto=auto -ffat-lto-objects")
    endif()

elseif(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    # Clang/LLVM
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -pthread")

    # ThinLTO (更适合大型项目)
    set(ENABLE_THINLTO OFF CACHE BOOL "Enable ThinLTO")
    if(ENABLE_THINLTO)
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -flto=thin")
    endif()

    # LLVM特定优化
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -Rpass=inline")
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -Rpass-missed=inline")

elseif(CMAKE_CXX_COMPILER_ID MATCHES "MSVC")
    # Microsoft Visual C++
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} /MP")  # 多进程编译
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} /O2 /GL /Oi")
    set(CMAKE_EXE_LINKER_FLAGS_RELEASE "${CMAKE_EXE_LINKER_FLAGS_RELEASE} /LTCG")

    # 全局优化
    if(ENABLE_LTO)
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
    endif()
endif()

/*
编译器特定优化:
1. GCC: -flto 链接时优化，-fstack-clash-protection 栈保护
2. Clang: -flto=thin ThinLTO适合大型项目
3. MSVC: /MP 多核编译，/LTCG 链接时代码生成
*/
```

### 1.3 平台检测与优化

```cmake
# 平台特定配置

if(UNIX AND NOT APPLE)
    # Linux
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -DLINUX")

    # hugepages支持
    option(USE_HUGEPAGES "Enable hugepages support" ON)
    if(USE_HUGEPAGES)
        add_definitions(-DUSE_HUGEPAGES)
    endif()

    # io_uring (Linux 5.1+)
    if(CMAKE_SYSTEM_VERSION VERSION_GREATER_EQUAL "5.1")
        option(USE_IO_URING "Enable io_uring for async I/O" OFF)
        if(USE_IO_URING)
            find_package(uring)
            if(TARGET uring::uring)
                target_link_libraries(sptag PUBLIC uring::uring)
                add_definitions(-DURING)
            endif()
        endif()
    endif()

elseif(APPLE)
    # macOS
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -DMACOS")

    # macOS特定优化
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -fstrict-aliasing")

elseif(WIN32)
    # Windows
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -DWIN32")

    # Windows特定优化
    if(MSVC)
        # 启用内部函数
        add_compile_options(/Oi)
        # 浮点精度优化
        add_compile_options(/fp:fast)
    endif()
endif()

/*
平台优化要点:
1. Linux: io_uring异步I/O，hugepages大页内存
2. macOS: 严格别名优化
3. Windows: 内部函数展开，快速浮点运算
*/
```

## 二、高级编译优化

### 2.1 链接时优化 (LTO)

```cmake
# LTO配置示例

cmake_minimum_required(VERSION 3.15)
project(SPTAG CXX)

# LTO选项
option(ENABLE_LTO "Enable Link Time Optimization" OFF)

if(ENABLE_LTO)
    include(CheckIPOSupported)
    check_ipo_supported(RESULT result OUTPUT output)

    if(result)
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)

        # GCC LTO配置
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU")
            set(CMAKE_AR gcc-ar)
            set(CMAKE_RANLIB gcc-ranlib)
            set(CMAKE_CXX_ARCHIVE_CREATE "<CMAKE_AR> qcs <TARGET> <LINK_FLAGS> <OBJECTS>")
            set(CMAKE_CXX_ARCHIVE_FINISH "<CMAKE_RANLIB> <TARGET>")

            # LTO作业数
            set(CMAKE_JOB_POOLS "link=1")
            set(CMAKE_JOB_POOL_LINK link)
        endif()

        message(STATUS "LTO enabled")
    else()
        message(WARNING "LTO not supported: ${output}")
    endif()
endif()

# 示例库
add_library(sptag_core ...)
if(ENABLE_LTO)
    set_property(TARGET sptag_core PROPERTY INTERPROCEDURAL_OPTIMIZATION ON)
endif()

/*
LTO优势:
1. 跨编译单元内联
2. 死代码消除（全局范围）
3. 寄存器分配优化（跨函数）
4. 性能提升: 5-15%

注意事项:
1. 编译时间增加 2-3倍
2. 内存占用增加
3. 某些调试工具兼容性差
*/
```

### 2.2 配置文件引导优化 (PGO)

```cmake
# PGO (Profile-Guided Optimization)

option(ENABLE_PGO "Enable Profile-Guided Optimization" OFF)

if(ENABLE_PGO)
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        # 第一阶段：生成配置文件
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fprofile-generate=/tmp/pgo_data")

        # 构建profiling版本
        message(STATUS "PGO: Build instrumentation version")

        # 训练脚本需要在构建后运行
        add_custom_target(pgo_train
            COMMAND echo "Run workload to generate profile data"
            COMMAND ./scripts/run_training_workload.sh
            COMMENT "Running PGO training workload"
        )

        # 第二阶段：使用配置文件优化
        add_custom_target(pgo_optimize
            COMMAND ${CMAKE_COMMAND} -DCMAKE_CXX_FLAGS="-fprofile-use=/tmp/pgo_data -fprofile-correction" ..
            COMMAND ${CMAKE_COMMAND} --build . --clean-first
            DEPENDS pgo_train
            COMMENT "Rebuilding with PGO profiles"
        )

    elseif(MSVC)
        # MSVC PGO
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} /GL")
        set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} /GENPROFILE:PGD=/tmp/pgo_data")

        # 训练后使用 /USEPROFILE
    endif()
endif()

/*
PGO工作流程:
1. 编译插桩版本 (-fprofile-generate)
2. 运行代表性工作负载
3. 重新编译优化版本 (-fprofile-use)

PGO收益:
1. 热点代码内联优化
2. 分支预测优化
3. 代码布局优化（减少I-Cache miss）
4. 性能提升: 10-30%

最佳实践:
1. 使用真实生产环境的workload
2. 覆盖所有主要代码路径
3. 运行足够长的时间收集数据
*/
```

### 2.3 增量编译优化

```cmake
# 预编译头文件 (PCH)

if(UNIX)
    # 使用ccache加速编译
    find_program(CCACHE_PROGRAM ccache)
    if(CCACHE_PROGRAM)
        set(CMAKE_CXX_COMPILER_LAUNCHER ${CCACHE_PROGRAM})
        message(STATUS "ccache enabled: ${CCACHE_PROGRAM}")
    endif()

    # 预编译头
    option(USE_PCH "Use Precompiled Headers" ON)
    if(USE_PCH)
        # 创建PCH
        add_library(sptag_pch STATIC
            cmake/pch.h
        )

        target_precompile_headers(sptag_pch PUBLIC
            <atomic>
            <memory>
            <vector>
            <string>
            <thread>
            <mutex>
            <condition_variable>
            <algorithm>

            <boost/asio.hpp>
            <boost/thread.hpp>
            <boost/serialization/vector.hpp>

            "Core/Common.h"
            "Core/VectorIndex.h"
        )

        # 让其他目标使用PCH
        target_link_libraries(sptag_core PUBLIC sptag_pch)
    endif()
endif()

/*
PCH优势:
1. 减少头文件解析时间
2. 加速增量编译
3. 编译时间减少: 30-50%

ccache优势:
1. 缓存编译结果
2. 跳过未修改文件的编译
3. 在CI/CD中效果显著
*/
```

## 三、依赖管理优化

### 3.1 Find模块优化

```cmake
# 高效的第三方库查找

# Boost查找
find_package(Boost 1.67.0 REQUIRED COMPONENTS
    system
    filesystem
    thread
    serialization
    program_options
)

if(Boost_FOUND)
    message(STATUS "Boost version: ${Boost_VERSION}")
    message(STATUS "Boost libraries: ${Boost_LIBRARIES}")
    message(STATUS "Boost include: ${Boost_INCLUDE_DIRS}")

    # 链接Boost
    target_link_libraries(sptag_core PUBLIC
        Boost::system
        Boost::filesystem
        Boost::thread
        Boost::serialization
        Boost::program_options
    )
endif()

# 可选依赖
find_package(SPDK)
find_package(RocksDB)

# 条件编译
if(SPDK_FOUND)
    target_compile_definitions(sptag_core PUBLIC SPDK_ENABLED)
    target_link_libraries(sptag_core PUBLIC ${SPDK_LIBRARIES})
    target_include_directories(sptag_core PUBLIC ${SPDK_INCLUDE_DIRS})
endif()

if(RocksDB_FOUND)
    target_compile_definitions(sptag_core PUBLIC ROCKSDB_ENABLED)
    target_link_libraries(sptag_core PUBLIC ${RocksDB_LIBRARIES})
endif()

/*
依赖优化要点:
1. 只查找需要的组件
2. 使用IMPORTED目标
3. 条件编译支持可选功能
4. 清晰的依赖关系
*/
```

### 3.2 FetchContent优化

```cmake
# 使用FetchContent自动下载依赖

include(FetchContent)

# Google Test (用于测试)
option(BUILD_TESTING "Build tests" ON)
if(BUILD_TESTING)
    FetchContent_Declare(
        googletest
        GIT_REPOSITORY https://github.com/google/googletest.git
        GIT_TAG release-1.12.1
        GIT_SHALLOW TRUE  # 浅克隆，加快下载
    )

    # 设置选项
    set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)
    set(BUILD_GMOCK OFF CACHE BOOL "" FORCE)
    set(INSTALL_GTEST OFF CACHE BOOL "" FORCE)

    FetchContent_MakeAvailable(googletest)

    # 链接测试
    enable_testing()
    add_subdirectory(tests)
endif()

# fmt库 (格式化库)
FetchContent_Declare(
    fmt
    URL https://github.com/fmtlib/fmt/releases/download/10.0.0/fmt-10.0.0.zip
    URL_HASH SHA256=XXXXX
)

FetchContent_MakeAvailable(fmt)
target_link_libraries(sptag_core PUBLIC fmt::fmt)

/*
FetchContent优势:
1. 自动下载依赖
2. 版本可重现
3. 跨平台一致性
4. 简化CI/CD

注意事项:
1. 网络依赖
2. 缓存策略
3. 安全性验证（SHA256）
*/
```

### 3.3 pkg-config优化

```cmake
# 使用pkg-config查找系统库

find_package(PkgConfig)
if(PKG_CONFIG_FOUND)
    # libnuma
    pkg_check_modules(NUMA REQUIRED libnuma)

    if(NUMA_FOUND)
        target_include_directories(sptag_core PUBLIC ${NUMA_INCLUDE_DIRS})
        target_link_libraries(sptag_core PUBLIC ${NUMA_LIBRARIES})
        target_compile_options(sptag_core PUBLIC ${NUMA_CFLAGS_OTHER})
    endif()

    # libaio
    pkg_check_modules(AIO libaio)

    if(AIO_FOUND)
        target_link_libraries(sptag_core PUBLIC ${AIO_LIBRARIES})
    endif()

    # RDMA
    pkg_check_modules(RDMA libibverbs)
    if(RDMA_FOUND)
        target_include_directories(sptag_core PUBLIC ${RDMA_INCLUDE_DIRS})
        target_link_libraries(sptag_core PUBLIC ${RDMA_LIBRARIES})
        target_compile_definitions(sptag_core PUBLIC USE_RDMA)
    endif()
endif()

/*
pkg-config优势:
1. 自动处理依赖链
2. 获取正确的编译/链接标志
3. 跨库兼容性处理
*/
```

## 四、并行编译优化

### 4.1 多核编译配置

```cmake
# 并行编译优化

# 设置并行作业数
if(NOT CMAKE_JOB_POOLS)
    # 获取CPU核心数
    include(ProcessorCount)
    ProcessorCount(NPROC)

    if(NPROC EQUAL 0)
        set(NPROC 4)
    endif()

    # 设置作业池
    set(CMAKE_JOB_POOLS "link=1;compile=${NPROC}")

    message(STATUS "Parallel jobs: ${NPROC}")
endif()

# Ninja构建器（比Make更快）
if(NOT CMAKE_GENERATOR)
    find_program(NINJA ninja)
    if(NINJA)
        set(CMAKE_GENERATOR "Ninja" CACHE INTERNAL "")
        message(STATUS "Using Ninja generator")
    endif()
endif()

/*
并行编译优化:
1. Ninja默认并行度更好
2. 限制link并行数（内存密集）
3. compile并行数=CPU核心数

性能对比:
- Make: 单线程递归解析
- Ninja: 多线程并发解析
- 编译速度提升: 2-3倍
*/
```

### 4.2 Unity Build（统一编译）

```cmake
# Unity Build加速编译

option(ENABLE_UNITY_BUILD "Enable Unity Build" OFF)

if(ENABLE_UNITY_BUILD)
    set_target_properties(sptag_core PROPERTIES
        UNITY_BUILD ON
        UNITY_BUILD_BATCH_SIZE 32
        UNITY_BUILD_CODE_AFTER_INCLUDE "#pragma warning(disable:4100)"
    )
endif()

/*
Unity Build原理:
1. 将多个.cpp文件包含到单个编译单元
2. 减少编译器调用次数
3. 改善内联优化

优势:
1. 编译时间减少 30-50%
2. 更好的优化机会

注意事项:
1. 可能产生符号冲突
2. ODR违规风险
3. 需要仔细测试
*/
```

### 4.3 分布式编译

```cmake
# 使用distcc分布式编译

find_program(DISTCC distcc)
if(DISTCC)
    set(CMAKE_C_COMPILER "distcc gcc")
    set(CMAKE_CXX_COMPILER "distcc g++")

    # 设置distcc服务器
    set(ENV{DISTCC_HOSTS} "localhost/4 host1/8 host2/8")

    message(STATUS "distcc enabled")
endif()

/*
distcc优势:
1. 跨机器分布式编译
2. 线性加速比
3. 适合大型项目

配置:
1. 所有机器相同编译器版本
2. 共享文件系统或distcc-pump
3. 网络带宽充足
*/
```

## 五、内存优化

### 5.1 内存检测与优化

```cmake
# 内存相关编译选项

# AddressSanitizer (asan)
option(ENABLE_ASAN "Enable AddressSanitizer" OFF)
if(ENABLE_ASAN)
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fsanitize=address -fno-omit-frame-pointer -g")
    set(CMAKE_LINKER_FLAGS "${CMAKE_LINKER_FLAGS} -fsanitize=address")
    message(STATUS "AddressSanitizer enabled")
endif()

# ThreadSanitizer (tsan)
option(ENABLE_TSAN "Enable ThreadSanitizer" OFF)
if(ENABLE_TSAN)
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fsanitize=thread -g")
    set(CMAKE_LINKER_FLAGS "${CMAKE_LINKER_FLAGS} -fsanitize=thread")
    message(STATUS "ThreadSanitizer enabled")
endif()

# MemorySanitizer (msan)
option(ENABLE_MSAN "Enable MemorySanitizer" OFF)
if(ENABLE_MSAN)
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fsanitize=memory -fno-omit-frame-pointer -g")
    set(CMAKE_LINKER_FLAGS "${CMAKE_LINKER_FLAGS} -fsanitize=memory")
    message(STATUS "MemorySanitizer enabled")
endif()

# UndefinedBehaviorSanitizer (ubsan)
option(ENABLE_UBSAN "Enable UndefinedBehaviorSanitizer" OFF)
if(ENABLE_UBSAN)
    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fsanitize=undefined -g")
    set(CMAKE_LINKER_FLAGS "${CMAKE_LINKER_FLAGS} -fsanitize=undefined")
    message(STATUS "UndefinedBehaviorSanitizer enabled")
endif()

/*
Sanitizer使用指南:
1. asan: 内存泄漏、越界访问（日常开发）
2. tsan: 数据竞争、死锁（多线程代码）
3. msan: 未初始化内存（需要特殊编译的libc）
4. ubsan: 未定义行为（整数溢出、空指针解引用）

注意:
- 性能下降 2-5倍
- 只在Debug/测试时使用
- 不能同时启用多个
*/
```

### 5.2 内存分配器优化

```cmake
# 使用jemalloc/tcmalloc

find_package(jemalloc QUIET)
if(jemalloc_FOUND)
    target_link_libraries(sptag_core PUBLIC jemalloc::jemalloc)
    target_compile_definitions(sptag_core PUBLIC USE_JEMALLOC)
    message(STATUS "jemalloc enabled")
endif()

find_package(gperftools QUIET)
if(gperftools_FOUND)
    target_link_libraries(sptag_core PUBLIC gperftools::tcmalloc)
    target_compile_definitions(sptag_core PUBLIC USE_TCMALLOC)
    message(STATUS "tcmalloc enabled")
endif()

/*
内存分配器对比:
1. jemalloc: 低碎片化，多线程扩展性好
2. tcmalloc: Google开发，成熟稳定
3. malloc: glibc默认，性能一般

性能提升:
- 多线程场景: 20-40%
- 内存占用: 减少10-30%
*/
```

## 六、二进制优化

### 6.1 减小二进制大小

```cmake
# 减小可执行文件大小

option(ENABLE_BINARY_SIZE_OPTIMIZATION "Enable binary size optimization" OFF)

if(ENABLE_BINARY_SIZE_OPTIMIZATION)
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        # 优化等级Os（优化大小）
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -Os")

        # 移除未使用的符号
        set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} -Wl,--gc-sections")
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -ffunction-sections -fdata-sections")

        # LTO（进一步优化）
        set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)

        # 链时优化
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU")
            set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -flto")
        endif()
    elseif(MSVC)
        # MSVC优化
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} /Os")
        set(CMAKE_EXE_LINKER_FLAGS "${CMAKE_EXE_LINKER_FLAGS} /OPT:REF /OPT:ICF")
    endif()

    # 去除调试符号
    if(NOT WIN32)
        add_custom_command(TARGET sptag_search POST_BUILD
            COMMAND ${CMAKE_STRIP} --strip-unneeded $<TARGET_FILE:sptag_search>
            COMMENT "Stripping binary"
        )
    endif()

    message(STATUS "Binary size optimization enabled")
endif()

/*
二进制大小优化效果:
1. -Os: 减少20-30%
2. --gc-sections: 减少10-20%
3. LTO: 减少5-10%
4. strip: 减少30-50%

总效果: 可减少50-70%
*/
```

### 6.2 符号管理

```cmake
# 调试符号分离

option(SEPARATE_DEBUG_INFO "Separate debug symbols" OFF)

if(SEPARATE_DEBUG_INFO)
    if(UNIX)
        # 生成调试信息
        set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -g")

        # 分离调试符号
        add_custom_command(TARGET sptag_search POST_BUILD
            COMMAND ${CMAKE_OBJCOPY} --only-keep-debug
                $<TARGET_FILE:sptag_search>
                $<TARGET_FILE:sptag_search>.debug
            COMMAND ${CMAKE_STRIP} --strip-debug
                $<TARGET_FILE:sptag_search>
            COMMAND ${CMAKE_OBJCOPY} --add-gnu-debuglink
                $<TARGET_FILE:sptag_search>.debug
                $<TARGET_FILE:sptag_search>
            COMMENT "Separating debug symbols"
        )

        # 安装调试符号到指定位置
        install(FILES ${CMAKE_CURRENT_BINARY_DIR}/sptag_search.debug
            DESTINATION lib/debug
        )
    endif()
endif()

/*
符号分离优势:
1. 生产二进制更小
2. 调试符号单独存储
3. 便于线上问题诊断

使用方式:
objcopy --add-gnu-debuglink=./sptag_search.debug ./sptag_search
gdb ./sptag_search  # 自动加载.debug文件
*/
```

## 七、测试与安装优化

### 7.1 测试优化

```cmake
# 测试配置优化

include(CTest)

option(BUILD_TESTING "Build tests" ON)
if(BUILD_TESTING)
    enable_testing()

    # 测试可执行文件
    add_executable(SPTAGTest tests/AlgoTest.cpp tests/PerfTest.cpp ...)

    # 链接GTest
    target_link_libraries(SPTAGTest
        PRIVATE
        sptag_core
        gtest
        gtest_main
    )

    # 添加测试
    add_test(NAME AlgoTest COMMAND SPTAGTest --run_test=AlgoTest)
    add_test(NAME PerfTest COMMAND SPTAGTest --run_test=PerfTest)
    add_test(NAME SPFreshTest COMMAND SPTAGTest --run_test=SPFreshTest)

    # 设置测试超时
    set_tests_properties(AlgoTest PROPERTIES TIMEOUT 300)
    set_tests_properties(PerfTest PROPERTIES TIMEOUT 600)

    # 并行测试
    set_property(TESTS PROPERTY RUN_SERIAL FALSE)

    # 内存泄漏检测测试
    add_test(NAME AlgoTestAsan
        COMMAND SPTAGTest --run_test=AlgoTest
    )
    set_tests_properties(AlgoTestAsan PROPERTIES
        ENVIRONMENT "ASAN_OPTIONS=detect_leaks=1"
    )
endif()

/*
测试优化要点:
1. 并行执行测试
2. 合理设置超时
3. 分类测试（快/慢）
4. CI/CD中分阶段测试
*/
```

### 7.2 安装优化

```cmake
# 安装配置优化

include(GNUInstallDirs)

# 安装库
install(TARGETS sptag_core
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

# 安装头文件
install(DIRECTORY Core/
    DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/SPTAG/Core
    FILES_MATCHING PATTERN "*.h"
)

# 安装可执行文件
install(TARGETS IndexBuilder IndexSearcher server client
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

# 导出CMake目标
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

/*
安装最佳实践:
1. 遵循FHS/GNU标准
2. 支持其他项目find_package
3. 清晰的目录结构
4. 版本化导出
*/
```

## 八、实战案例

### 8.1 SPTAG优化CMakeLists.txt

```cmake
cmake_minimum_required(VERSION 3.15)
project(SPTAG VERSION 1.0.0 LANGUAGES CXX)

# ==================== 基础配置 ====================
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

set(CMAKE_MODULE_PATH ${CMAKE_MODULE_PATH} "${CMAKE_SOURCE_DIR}/cmake")

# 构建类型
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release CACHE STRING "Build type" FORCE)
    set_property(CACHE CMAKE_BUILD_TYPE PROPERTY STRINGS "Debug" "Release" "RelWithDebInfo" "MinSizeRel")
endif()

# ==================== 编译优化 ====================
include(cmake/CompilerOptimizations.cmake)

# ==================== 依赖管理 ====================
find_package(Boost 1.67.0 REQUIRED COMPONENTS
    system filesystem thread serialization program_options asio
)

# 可选依赖
find_package(SPDK)
find_package(RocksDB)
find_package(PkgConfig)
if(PKG_CONFIG_FOUND)
    pkg_check_modules(NUMA libnuma)
    pkg_check_modules(AIO libaio)
    pkg_check_modules(RDMA libibverbs)
endif()

# CUDA
option(BUILD_GPU "Build GPU support" OFF)
if(BUILD_GPU)
    find_package(CUDA 10.0 REQUIRED)
    add_definitions(-DGPU)
endif()

# ==================== 核心库 ====================
add_library(sptag_core STATIC
    Core/VectorIndex.cpp
    Core/MetadataSet.cpp
    Core/BKT/Index.cpp
    Core/KDT/Index.cpp
    Core/SPANN/Index.cpp
    Core/Common/Distance.cpp
    Core/Common/SIMDUtils.cpp
)

target_include_directories(sptag_core
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
        $<INSTALL_INTERFACE:include>
)

target_link_libraries(sptag_core PUBLIC
    Boost::system
    Boost::filesystem
    Boost::thread
    Boost::serialization
    Boost::program_options
)

if(SPDK_FOUND)
    target_compile_definitions(sptag_core PUBLIC SPDK_ENABLED)
    target_link_libraries(sptag_core PUBLIC ${SPDK_LIBRARIES})
endif()

if(RocksDB_FOUND)
    target_compile_definitions(sptag_core PUBLIC ROCKSDB_ENABLED)
    target_link_libraries(sptag_core PUBLIC ${RocksDB_LIBRARIES})
endif()

if(RDMA_FOUND)
    target_compile_definitions(sptag_core PUBLIC USE_RDMA)
    target_link_libraries(sptag_core PUBLIC ${RDMA_LIBRARIES})
endif()

# ==================== 工具 ====================
add_executable(IndexBuilder tools/IndexBuilder.cpp)
target_link_libraries(IndexBuilder PRIVATE sptag_core)

add_executable(IndexSearcher tools/IndexSearcher.cpp)
target_link_libraries(IndexSearcher PRIVATE sptag_core)

add_executable(server Server/SearchService.cpp)
target_link_libraries(server PRIVATE sptag_core)

add_executable(client Client/SearchClient.cpp)
target_link_libraries(client PRIVATE sptag_core)

# ==================== 测试 ====================
option(BUILD_TESTING "Build tests" ON)
if(BUILD_TESTING)
    include(CTest)
    add_subdirectory(tests)
endif()

# ==================== 安装 ====================
include(GNUInstallDirs)
include(CMakePackageConfigHelpers)

install(TARGETS sptag_core IndexBuilder IndexSearcher server client
    EXPORT SPTAGTargets
    ARCHIVE DESTINATION ${CMAKE_INSTALL_LIBDIR}
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)

install(DIRECTORY Core/ Server/ Client/
    DESTINATION ${CMAKE_INSTALL_INCLUDEDIR}/SPTAG
    FILES_MATCHING PATTERN "*.h"
)

install(EXPORT SPTAGTargets
    FILE SPTAGTargets.cmake
    NAMESPACE SPTAG::
    DESTINATION ${CMAKE_INSTALL_LIBDIR}/cmake/SPTAG
)

# ==================== 性能监控 ====================
option(ENABLE_PERF_MONITORING "Enable performance monitoring" OFF)
if(ENABLE_PERF_MONITORING)
    add_definitions(-DENABLE_PERF_MONITORING)
endif()
```

### 8.2 编译优化配置文件

```cmake
# cmake/CompilerOptimizations.cmake

# 检测CPU并设置优化标志
include(CheckCXXCompilerFlag)

# 获取CPU架构
if(UNIX AND NOT APPLE)
    execute_process(COMMAND cat /proc/cpuinfo
        COMMAND grep -o -m 1 "model name.*"
        OUTPUT_VARIABLE CPU_MODEL
        OUTPUT_STRIP_TRAILING_WHITESPACE
    )
    message(STATUS "CPU: ${CPU_MODEL}")
endif()

# 基础优化标志
if(CMAKE_BUILD_TYPE MATCHES "Release")
    # GCC/Clang
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG -march=native -mtune=native")

        # GCC 9+特定优化
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU")
            if(CMAKE_CXX_COMPILER_VERSION VERSION_GREATER_EQUAL "9.0")
                set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -fstack-clash-protection -fcf-protection")
            endif()
        endif()

        # Clang特定优化
        if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
            set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -Rpass=inline -Rpass-missed=inline")
        endif()

    # MSVC
    elseif(CMAKE_CXX_COMPILER_ID MATCHES "MSVC")
        set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} /O2 /Oi /Ot /GL")
        set(CMAKE_EXE_LINKER_FLAGS_RELEASE "${CMAKE_EXE_LINKER_FLAGS_RELEASE} /LTCG")
    endif()

    # LTO
    option(ENABLE_LTO "Enable Link-Time Optimization" OFF)
    if(ENABLE_LTO)
        include(CheckIPOSupported)
        check_ipo_supported(RESULT result)
        if(result)
            set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
            message(STATUS "LTO enabled")
        endif()
    endif()

    # PGO
    option(ENABLE_PGO "Enable Profile-Guided Optimization" OFF)
    if(ENABLE_PGO)
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
            set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fprofile-generate")
            message(STATUS "PGO: Instrumentation build")
        endif()
    endif()
endif()

# ccache
if(UNIX)
    find_program(CCACHE_PROGRAM ccache)
    if(CCACHE_PROGRAM)
        set(CMAKE_CXX_COMPILER_LAUNCHER ${CCACHE_PROGRAM})
        message(STATUS "ccache: ${CCACHE_PROGRAM}")
    endif()
endif()

# 并行编译
include(ProcessorCount)
ProcessorCount(NPROC)
if(NPROC EQUAL 0)
    set(NPROC 4)
endif()
set(CMAKE_JOB_POOLS "link=1;compile=${NPROC}")
message(STATUS "Parallel jobs: ${NPROC}")
```

## 九、实战练习

### 练习1: 优化SPTAG构建

```bash
#!/bin/bash
# build_optimized.sh

# 清理
rm -rf build
mkdir build && cd build

# 配置（启用所有优化）
cmake -DCMAKE_BUILD_TYPE=Release \
      -DENABLE_LTO=ON \
      -DENABLE_PGO=OFF \
      -DBUILD_GPU=OFF \
      -DUSE_SPDK=ON \
      -DUSE_IO_URING=ON \
      -DBUILD_TESTING=ON \
      -GNinja \
      ..

# 编译（使用所有核心）
ninja -j$(nproc)

# 运行测试
ctest -j$(nproc) --output-on-failure

# PGO训练（如果启用）
if [ "$ENABLE_PGO" = "ON" ]; then
    # 运行代表性工作负载
    ./Release/SPTAGTest --run_test=PerfTest

    # 重新编译优化
    cmake -DCMAKE_CXX_FLAGS="-fprofile-use" ..
    ninja -j$(nproc)
fi
```

### 练习2: 对比不同编译选项

```bash
#!/bin/bash
# benchmark_build.sh

echo "Testing different build configurations..."

# 基准
echo "=== Baseline ==="
cmake -DCMAKE_BUILD_TYPE=Release -B build_baseline
cmake --build build_baseline -- -j$(nproc)
./build_baseline/Release/SPTAGTest --run_test=PerfTest > baseline.txt

# LTO
echo "=== LTO ==="
cmake -DCMAKE_BUILD_TYPE=Release -DENABLE_LTO=ON -B build_lto
cmake --build build_lto -- -j$(nproc)
./build_lto/Release/SPTAGTest --run_test=PerfTest > lto.txt

# PGO
echo "=== PGO ==="
cmake -DCMAKE_BUILD_TYPE=Release -DENABLE_PGO=ON -B build_pgo
cmake --build build_pgo -- -j$(nproc)
./build_pgo/Release/SPTAGTest --run_test=PerfTest > pgo.txt
cmake -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="-fprofile-use" -B build_pgo_opt
cmake --build build_pgo_opt -- -j$(nproc)
./build_pgo_opt/Release/SPTAGTest --run_test=PerfTest > pgo_opt.txt

# 对比结果
echo "Performance comparison:"
paste baseline.txt lto.txt pgo_opt.txt | column -t
```

### 练习3: 内存检测

```bash
#!/bin/bash
# memory_check.sh

# AddressSanitizer
echo "=== AddressSanitizer ==="
cmake -DCMAKE_BUILD_TYPE=Debug \
      -DENABLE_ASAN=ON \
      -B build_asan
cmake --build build_asan -- -j$(nproc)
./build_asan/Release/SPTAGTest --run_test=SPFreshTest

# ThreadSanitizer
echo "=== ThreadSanitizer ==="
cmake -DCMAKE_BUILD_TYPE=Debug \
      -DENABLE_TSAN=ON \
      -B build_tsan
cmake --build build_tsan -- -j$(nproc)
./build_tsan/Release/SPTAGTest --run_test=ConcurrentTest

# Valgrind (memcheck)
echo "=== Valgrind ==="
cmake -DCMAKE_BUILD_TYPE=Debug -B build_valgrind
cmake --build build_valgrind -- -j$(nproc)
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --track-origins=yes \
         ./build_valgrind/Release/SPTAGTest --run_test=AlgoTest
```

## 十、常见问题与解决方案

### 问题1: LTO链接失败

```cmake
# 解决方案: 使用正确的ar/ranlib
if(ENABLE_LTO AND CMAKE_CXX_COMPILER_ID MATCHES "GNU")
    find_program(GCC_AR gcc-ar)
    find_program(GCC_RANLIB gcc-ranlib)

    if(GCC_AR AND GCC_RANLIB)
        set(CMAKE_AR ${GCC_AR})
        set(CMAKE_RANLIB ${GCC_RANLIB})
    endif()
endif()
```

### 问题2: PGO配置文件路径错误

```cmake
# 解决方案: 使用绝对路径
if(ENABLE_PGO)
    set(PGO_PROFILE_DIR "${CMAKE_CURRENT_BINARY_DIR}/pgo_profiles")
    file(MAKE_DIRECTORY ${PGO_PROFILE_DIR})

    set(CMAKE_CXX_FLAGS "${CMAKE_CXX_FLAGS} -fprofile-generate=${PGO_PROFILE_DIR}")
endif()
```

### 问题3: ccache不生效

```bash
# 解决方案: 设置正确的环境变量
export CCACHE_DIR=/var/cache/ccache
export CCACHE_MAXSIZE=50G
export CCACHE_COMPILERCHECK=content

# 清理ccache缓存
ccache -C

# 查看统计
ccache -s
```

## 十一、总结

### 关键要点

1. **构建类型选择**: Release生产，RelWithDebInfo调试
2. **LTO**: 5-15%性能提升
3. **PGO**: 10-30%性能提升
4. **并行编译**: Ninja + job pools
5. **增量编译**: PCH + ccache
6. **内存检测**: asan/tsan开发阶段使用

### 性能对比表

| 配置 | 编译时间 | 运行性能 | 二进制大小 |
|------|---------|---------|-----------|
| Debug | 1x | 0.1x | 2x |
| Release | 1.5x | 1x | 1x |
| Release+LTO | 3x | 1.1x | 0.9x |
| Release+PGO | 5x | 1.2x | 1x |
| MinSizeRel | 1.5x | 0.8x | 0.5x |

### 最佳实践清单

- [ ] 使用Release构建部署
- [ ] 启用LTO（关键路径）
- [ ] 配置PGO（生产workload）
- [ ] 使用Ninja构建
- [ ] 配置ccache加速
- [ ] 启用asan/tsan测试
- [ ] 分离调试符号
- [ ] 优化二进制大小（边缘节点）

---

**课程提醒**: CMake优化需要持续迭代。先确保正确性，再优化性能。每次只改一个变量，对比效果。

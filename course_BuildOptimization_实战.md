# 项目构建优化实战

## 课程目标

通过本课程，你将：
1. 掌握大型项目构建策略
2. 学习依赖管理与缓存优化
3. 理解CI/CD构建优化
4. 实战：优化SPTAG项目构建流程

## 一、构建系统选择

### 1.1 构建工具对比

```bash
# Make vs Ninja vs Bazel 对比

| 特性           | Make       | Ninja      | Bazel      |
|--------------|-----------|-----------|-----------|
| 构建速度        | 慢         | 快         | 极快       |
| 依赖分析        | 隐式规则    | 显式声明    | 自动       |
| 并行构建        | 支持        | 原生支持    | 分布式     |
| 增量编译        | 较弱        | 强         | 极强       |
| 跨平台          | 是          | 是         | 是         |
| 分布式构建      | 否(需要distcc)| 否       | 是         |
| 学习曲线        | 中等        | 简单       | 陡峭       |
| 适合项目规模    | 小-中       | 中-大      | 超大       |
| CMake集成       | 原生        | 推荐       | 不兼容     |

/*
性能对比（1000个文件的项目）:
- Make:  5-10分钟
- Ninja: 1-2分钟
- Bazel: 30秒-1分钟

选择建议:
- 个人/小团队: CMake + Ninja
- 中大型项目: CMake + Ninja + ccache
- 超大型/多语言: Bazel
*/
```

### 1.2 Ninja构建优化

```python
# build.ninja (简化版)

# 规则定义
rule cxx
  command = g++ -MMD -MF $out.d $cflags -c $in -o $out
  depfile = $out.d
  deps = gcc

rule link
  command = g++ $ldflags $in -o $out

# 构建文件
build Core/VectorIndex.o: cxx Core/VectorIndex.cpp
  cflags = -O3 -march=native -I.

build Core/Common/Distance.o: cxx Core/Common/Distance.cpp
  cflags = -O3 -march=native -I.

# 可执行文件
build sptag_search: link Core/VectorIndex.o Core/Common/Distance.o

# 默认目标
default sptag_search

/*
Ninja优势:
1. 并发处理构建规则
2. 最小化依赖扫描
3. 高效的增量构建
4. 智能并行调度

生成Ninja文件:
cmake -GNinja -B build
ninja -C build
*/
```

```bash
# Ninja并行构建优化

# 自动检测CPU核心数并并行构建
ninja -j$(nproc)

# 限制并行数（内存不足时）
ninja -j8

# 查看构建图
ninja -t graph build.ninja | dot -Tpng > graph.png

# 查询构建规则
ninja -t query build.ninja

# 清理构建产物（保留.ninja文件）
ninja -t clean

# 增量编译（只编译改变的文件）
ninja

/*
Ninja并行策略:
1. 默认: 所有核心并行
2. 内存受限: 减少并行数
3. 冷启动: 并行度高
4. 增量编译: 只构建必要部分

构建时间对比:
Make -j4:  5分钟
Ninja:     2分钟
Ninja -j16: 1分钟
*/
```

## 二、依赖管理优化

### 2.1 头文件依赖优化

```cmake
# CMake头文件优化

# 方式1: 使用target_sources（CMake 3.13+）
target_sources(sptag_core PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/Core/VectorIndex.h>
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/Core/Common/Distance.h>
)

# 方式2: 使用PUBLIC头文件目录
target_include_directories(sptag_core PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>
    $<INSTALL_INTERFACE:include>
)

# 方式3: 使用可视性设置
set_target_properties(sptag_core PROPERTIES
    VISIBILITY_INLINES_HIDDEN ON
    CXX_VISIBILITY_PRESET hidden
)

/*
头文件优化要点:
1. 减少全局头文件包含
2. 使用前置声明
3. PCH (预编译头)
4. Unity Build
*/
```

```cpp
// 头文件优化示例

// ❌ 不好: 包含过多头文件
// Core/VectorIndex.h
#include <vector>
#include <memory>
#include <string>
#include <map>
#include <algorithm>
#include <thread>
#include <mutex>
// ... 几十个头文件

class VectorIndex {
    // ...
};

// ✅ 好: 最小化包含
// Core/VectorIndex.h
#include <memory>
#include <size_t>

namespace SPTAG {

class VectorSet;
class MetadataSet;  // 前置声明

class VectorIndex {
public:
    virtual ~VectorIndex() = default;

    virtual bool BuildIndex(VectorSet& data, MetadataSet& metadata) = 0;
    virtual std::shared_ptr<VectorSet> SearchIndex(const float* query) = 0;

protected:
    size_t m_dimension;
};

} // namespace SPTAG

// Core/VectorIndex.cpp
#include "Core/VectorIndex.h"
#include "Core/VectorSet.h"
#include "Core/MetadataSet.h"
// 其他需要的头文件

/*
前置声明适用场景:
1. 类/结构体指针/引用
2. 函数参数（非按值传递）
3. 返回类型（非按值返回）

前置声明不适用场景:
1. 需要类的完整定义
2. 继承关系
3. 模板参数
*/
```

### 2.2 模板实例化优化

```cpp
// 模板编译优化

// ❌ 不好: 模板在头文件中定义（每次使用都重新编译）
// template_utils.h
template<typename T>
class TemplateUtils {
public:
    static T process(const T& value) {
        // 复杂的实现...
        T result = value;
        // ... 很多代码
        return result;
    }
};

// ✅ 好: 显式实例化
// template_utils.h
template<typename T>
class TemplateUtils {
public:
    static T process(const T& value);

private:
    // 实现在.cpp文件中
};

// template_utils.cpp
#include "template_utils.h"

template<typename T>
T TemplateUtils<T>::process(const T& value) {
    // 实现...
    return value;
}

// 显式实例化常用的类型
template class TemplateUtils<int>;
template class TemplateUtils<float>;
template class TemplateUtils<double>;
template class TemplateUtils<std::string>;

/*
显式实例化优势:
1. 减少编译时间（只编译一次）
2. 减少目标文件大小
3. 更清晰的编译错误

劣势:
1. 不支持所有类型
2. 需要手动维护实例化列表

适用场景:
1. 大型模板类
2. 已知常用类型
3. 减少编译时间优先
*/
```

### 2.3 外部依赖隔离

```cmake
# 依赖隔离策略

# 创建INTERFACE库
add_library(sptag_dependencies INTERFACE)

# 封装所有外部依赖
target_link_libraries(sptag_dependencies INTERFACE
    Boost::system
    Boost::filesystem
    Boost::thread
    Boost::serialization
)

target_include_directories(sptag_dependencies INTERFACE
    ${Boost_INCLUDE_DIRS}
)

target_compile_definitions(sptag_dependencies INTERFACE
    BOOST_ALL_NO_LIB
)

# 主目标只需要依赖一个库
target_link_libraries(sptag_core PUBLIC sptag_dependencies)

/*
依赖隔离优势:
1. 统一管理依赖版本
2. 减少编译命令长度
3. 易于切换依赖实现
4. 清晰的依赖关系
*/
```

```cmake
# FetchContent vs system包

option(USE_FETCH_CONTENT "Use FetchContent for dependencies" OFF)

if(USE_FETCH_CONTENT)
    # 自动下载依赖
    include(FetchContent)

    FetchContent_Declare(
        fmt
        GIT_REPOSITORY https://github.com/fmtlib/fmt.git
        GIT_TAG 10.0.0
    )

    FetchContent_MakeAvailable(fmt)
    set(FMT_TARGET fmt::fmt)
else()
    # 使用系统包
    find_package(fmt REQUIRED)
    set(FMT_TARGET fmt::fmt)
endif()

target_link_libraries(sptag_core PRIVATE ${FMT_TARGET})

/*
FetchContent优势:
1. 自动下载依赖
2. 版本固定
3. 无需系统安装
4. CI/CD友好

系统包优势:
1. 编译更快（已编译）
2. 磁盘占用小
3. 系统级更新
4. 安全审计容易

策略:
- 开发环境: 系统包
- CI/CD: FetchContent
- 生产: 容器化 + 系统包
*/
```

## 三、增量编译优化

### 3.1 物理设计优化

```cpp
// 文件组织优化

// ❌ 不好: 一个巨大的cpp文件
// Core/Everything.cpp (10000+ 行)
#include "Everything.h"

// 所有函数的实现...
// 函数1...
// 函数2...
// ... 函数500...

// ✅ 好: 拆分到多个文件
// Core/VectorIndex.h
class VectorIndex { /* ... */ };

// Core/VectorIndex.cpp
#include "Core/VectorIndex.h"
// VectorIndex的核心实现

// Core/VectorIndexBuilder.cpp
#include "Core/VectorIndex.h"
// BuildIndex相关实现

// Core/VectorIndexSearcher.cpp
#include "Core/VectorIndex.h"
// SearchIndex相关实现

/*
文件拆分原则:
1. 按功能模块拆分
2. 每个文件 < 1000行
3. 相关函数放一起
4. 减少文件间依赖

增量编译效果:
- 修改一个函数: 只重新编译一个cpp
- 编译时间: 从5分钟降到30秒
*/
```

```cmake
# 对象库（Object Library）

# 创建对象库（不生成归档文件）
add_library(sptag_core_objects OBJECT
    Core/VectorIndex.cpp
    Core/VectorIndexBuilder.cpp
    Core/VectorIndexSearcher.cpp
    Core/Common/Distance.cpp
    Core/Common/SIMDUtils.cpp
)

# 多个可执行文件共享对象
add_executable(IndexBuilder
    tools/IndexBuilder.cpp
    $<TARGET_OBJECTS:sptag_core_objects>
)

add_executable(IndexSearcher
    tools/IndexSearcher.cpp
    $<TARGET_OBJECTS:sptag_core_objects>
)

add_executable(server
    Server/SearchService.cpp
    $<TARGET_OBJECTS:sptag_core_objects>
)

/*
对象库优势:
1. 避免重复编译
2. 减少链接时间
3. 保持模块化

注意:
- 对象库不支持安装
- 对象库不能导出
- 适合内部使用
*/
```

### 3.2 Unity Build（统一编译）

```cmake
# Unity Build配置

option(ENABLE_UNITY_BUILD "Enable Unity Build" OFF)

if(ENABLE_UNITY_BUILD)
    # 为核心库启用Unity Build
    set_target_properties(sptag_core PROPERTIES
        UNITY_BUILD ON
        UNITY_BUILD_MODE BATCH
        UNITY_BUILD_BATCH_SIZE 32
        UNITY_BUILD_CODE_BEFORE_INCLUDE "#include \"pch.h\""
    )

    # 排除某些文件（可能有ODR问题）
    set_source_files_properties(
        Core/Common/SIMDUtils.cpp
        PROPERTIES UNITY_BUILD_EXCLUDED ON
    )
endif()

/*
Unity Build原理:
1. 将多个cpp文件合并成一个编译单元
2. 减少编译器调用次数
3. 改善内联优化

示例生成的unity文件:
// Core_UnityBuild.cpp
#include "Core/VectorIndex.cpp"
#include "Core/VectorIndexBuilder.cpp"
#include "Core/VectorIndexSearcher.cpp"
#include "Core/Common/Distance.cpp"

性能提升:
- 编译时间: 减少30-50%
- 内存占用: 增加约50%

注意事项:
1. ODR违规风险
2. 静态变量冲突
3. 需要仔细测试
*/
```

```cpp
// Unity Build兼容性修改

// ❌ 不兼容Unity Build
// file1.cpp
namespace {
    int g_helper_value = 0;  // 匿名命名空间，每个文件独立
}

void function1() {
    g_helper_value++;
}

// file2.cpp
namespace {
    int g_helper_value = 0;  // 同名变量！Unity Build会冲突
}

void function2() {
    g_helper_value++;
}

// ✅ 兼容Unity Build
// utils.cpp (新文件)
namespace {
    int g_helper_value1 = 0;
    int g_helper_value2 = 0;
}

void function1() {
    g_helper_value1++;
}

void function2() {
    g_helper_value2++;
}

/*
Unity Build修改要点:
1. 避免匿名命名空间中的同名符号
2. 使用静态函数改为内部链接
3. 统一命名规范
4. 或者使用UNITY_BUILD_EXCLUDED
*/
```

### 3.3 预编译头（PCH）

```cmake
# 预编译头配置

if(CMAKE_VERSION VERSION_GREATER_EQUAL "3.16")
    # 使用CMake原生PCH支持
    target_precompile_headers(sptag_core PUBLIC
        <atomic>
        <memory>
        <vector>
        <string>
        <thread>
        <mutex>
        <condition_variable>
        <algorithm>
        <functional>

        <boost/asio.hpp>
        <boost/thread.hpp>
        <boost/serialization/vector.hpp>
        <boost/serialization/shared_ptr.hpp>

        "Core/Common.h"
        "Core/VectorIndex.h"
    )
endif()

/*
PCH优势:
1. 减少头文件解析时间
2. 统一包含顺序
3. 加速增量编译

效果:
- 首次编译: 相同或略慢
- 增量编译: 快30-50%
- 头文件修改: 只需重建PCH
*/
```

```cpp
// pch.h - 预编译头文件

// C++标准库
#include <atomic>
#include <memory>
#include <vector>
#include <string>
#include <array>
#include <tuple>
#include <map>
#include <unordered_map>
#include <set>
#include <unordered_set>
#include <algorithm>
#include <functional>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <future>
#include <chrono>
#include <iostream>
#include <sstream>
#include <fstream>
#include <numeric>
#include <cmath>
#include <cstring>
#include <cstdint>

// Boost库
#include <boost/smart_ptr/shared_ptr.hpp>
#include <boost/smart_ptr/make_shared.hpp>
#include <boost/thread.hpp>
#include <boost/asio.hpp>
#include <boost/serialization/vector.hpp>
#include <boost/serialization/shared_ptr.hpp>
#include <boost/filesystem.hpp>
#include <boost/program_options.hpp>

// 项目核心头文件
#include "Core/Common.h"
#include "Core/VectorIndex.h"
#include "Core/VectorSet.h"
#include "Core/MetadataSet.h"

/*
PCH组织原则:
1. 稳定不变的头文件
2. 广泛使用的头文件
3. 顺序合理（避免宏冲突）
4. 不要PCH模板代码

不要放入PCH:
1. 经常修改的头文件
2. 配置文件（config.h）
3. 平台相关的头文件
*/
```

## 四、编译缓存优化

### 4.1 ccache配置

```bash
# ccache安装与配置

# 安装
sudo apt-get install ccache  # Ubuntu/Debian
sudo yum install ccache      # CentOS/RHEL
brew install ccache          # macOS

# 配置环境变量
export CCACHE_DIR=/var/cache/ccache
export CCACHE_MAXSIZE=50G
export CCACHE_COMPILERCHECK=content
export CCACHE_CPP2=true

# CMake集成
export CCACHE_SLOPPINESS=file_macro,time_macros

# CMakeLists.txt
find_program(CCACHE_PROGRAM ccache)
if(CCACHE_PROGRAM)
    set(CMAKE_CXX_COMPILER_LAUNCHER ${CCACHE_PROGRAM})
    message(STATUS "ccache enabled: ${CCACHE_PROGRAM}")
endif()

/*
ccache工作原理:
1. 计算源代码哈希
2. 查找缓存中的编译结果
3. 命中则直接使用，跳过编译
4. 未命中则正常编译并缓存

命中率因素:
1. 相同的源代码
2. 相同的编译选项
3. 相同的编译器版本

效果:
- 首次编译: 相同时间（或略慢5%）
- 缓存命中: 接近0秒
- CI/CD: 可减少50-80%时间
*/
```

```bash
# ccache管理命令

# 查看统计
ccache -s

# 示例输出:
# cache directory                     /var/cache/ccache
# primary config                      /etc/ccache.conf
# secondary config (readonly)         /home/dev/.ccache/ccache.conf
# cache hit (direct)                  45012
# cache hit (preprocessed)            8934
# cache miss                          12345
# cache hit rate                      80.24 %
# called for link                     234
# called for preprocessing            456
# compile time                        1234.5 sec
# preprocessor time                   234.5 sec
# cache size                          25.6 GB
# max cache size                      50.0 GB

# 清理缓存
ccache -C

# 限制缓存大小
ccache -M 100G

# 清理旧缓存（保留最近使用的）
ccache -c

# 调试模式
CCACHE_DEBUG=1 ccache g++ -c test.cpp

/*
ccache优化建议:
1. 足够的缓存空间（50G+）
2. 使用content模式检查编译器
3. CI/CD中分布式缓存
4. 定期清理旧缓存

缓存大小建议:
- 个人开发: 10-20G
- 小团队: 50-100G
- CI/CD: 200G+
*/
```

### 4.2 分布式编译缓存

```bash
# sccache（Rust实现的分布式编译缓存）

# 安装
cargo install sccache

# 或下载预编译版本
wget https://github.com/mozilla/sccache/releases/download/vX.Y.Z/sccache-vX.Y.Z-x86_64-unknown-linux-musl.tar.gz
tar xzf sccache-*.tar.gz
sudo cp sccache-*/sccache /usr/local/bin/

# 配置
export SCCACHE_CACHE_SIZE=100G
export SCCACHE_DIR=/var/cache/sccache

# 使用Redis后端
export SCCACHE_REDIS=redis://localhost:6379

# 使用S3后端
export SCCACHE_BUCKET=sccache-bucket
export SCCACHE_ENDPOINT=s3.amazonaws.com
export SCCACHE_REGION=us-east-1

# CMake集成
find_program(SCCACHE_PROGRAM sccache)
if(SCCACHE_PROGRAM)
    set(CMAKE_CXX_COMPILER_LAUNCHER ${SCCACHE_PROGRAM})
endif()

/*
sccache vs ccache:
1. 支持分布式存储
2. 跨机器共享缓存
3. 支持多种编译器（GCC, Clang, MSVC）
4. 云原生（支持S3, GCS, Azure）

适用场景:
- 多个开发者共享缓存
- CI/CD集群
- 容器化构建
- 多个项目共享

性能提升:
- 单机: 与ccache类似
- 分布式: 80-95%缓存命中率
- CI/CD: 可减少90%+编译时间
*/
```

### 4.3 远程编译

```bash
# distcc - 分布式编译

# 安装
sudo apt-get install distcc

# 配置服务器列表
echo "192.168.1.10/8" >> ~/.distcc/hosts
echo "192.168.1.11/8" >> ~/.distcc/hosts
echo "192.168.1.12/8,cpp,lzo" >> ~/.distcc/hosts  # 带压缩

# 配置编译器
export DISTCC_HOSTS="192.168.1.10/8 192.168.1.11/8 192.168.1.12/8"
export CC="distcc gcc"
export CXX="distcc g++"

# 查看状态
distccmon-text 2  # 每2秒刷新

/*
distcc工作原理:
1. 本机预处理
2. 发送预处理后的代码到远程
3. 远程编译成目标文件
4. 返回目标文件到本地
5. 本机链接

要求:
1. 所有机器相同编译器版本
2. 相同的库路径
3. 网络带宽充足（千兆+）
4. 共享文件系统或distcc-pump

性能提升:
- 2台机器: 约1.8x
- 4台机器: 约3.2x
- 8台机器: 约5.5x

边际效应:
- 机器越多，加速比越低
- 网络成为瓶颈
- 预处理和链接无法并行
*/
```

## 五、CI/CD构建优化

### 5.1 并行流水线

```yaml
# .github/workflows/build.yml

name: Build and Test

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

env:
  CCACHE_DIR: ${{ github.workspace }}/.ccache

jobs:
  # 并行构建多个配置
  build:
    name: ${{ matrix.config }}
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        config:
          - { name: "Debug-GCC",   cc: gcc,   cxx: g++,   build_type: Debug }
          - { name: "Release-GCC", cc: gcc,   cxx: g++,   build_type: Release }
          - { name: "Debug-Clang", cc: clang, cxx: clang++, build_type: Debug }
          - { name: "Release-Clang", cc: clang, cxx: clang++, build_type: Release }

    steps:
    - uses: actions/checkout@v3

    - name: Install ccache
      run: |
        sudo apt-get update
        sudo apt-get install -y ccache

    - name: Setup ccache
      uses: actions/cache@v3
      with:
        path: .ccache
        key: ccache-${{ matrix.config.name }}-${{ github.sha }}
        restore-keys: |
          ccache-${{ matrix.config.name }}-

    - name: Install dependencies
      run: |
        sudo apt-get install -y \
          libboost-all-dev \
          libaio-dev \
          libnuma-dev

    - name: Configure CMake
      run: |
        cmake -B build \
          -DCMAKE_BUILD_TYPE=${{ matrix.config.build_type }} \
          -DCMAKE_C_COMPILER=${{ matrix.config.cc }} \
          -DCMAKE_CXX_COMPILER=${{ matrix.config.cxx }} \
          -GNinja

    - name: Build
      run: cmake --build build -- -j$(nproc)

    - name: Test
      run: ctest --test-dir build -j$(nproc) --output-on-failure

    - name: Upload binaries
      uses: actions/upload-artifact@v3
      with:
        name: binaries-${{ matrix.config.name }}
        path: build/Release/*

/*
CI/CD优化要点:
1. 并行构建多个配置
2. ccache缓存
3. 依赖缓存
4. 增量构建
*/
```

### 5.2 分阶段构建

```yaml
# 分阶段构建：快速反馈

name: CI Pipeline

on: [push, pull_request]

jobs:
  # 阶段1: 快速检查（< 5分钟）
  quick-check:
    name: Quick Checks
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Format check
      run: |
        clang-format --dry-run --Werror \
          Core/*.cpp \
          Core/*.h

    - name: Lint
      run: |
        cpplint --recursive Core/

    - name: Compile one file
      run: |
        g++ -c -std=c++17 -Werror Core/VectorIndex.cpp

  # 阶段2: 单元测试（< 15分钟）
  unit-tests:
    name: Unit Tests
    needs: quick-check
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Build
      run: |
        cmake -B build -DCMAKE_BUILD_TYPE=Debug
        cmake --build build --target SPTAGTest

    - name: Run unit tests
      run: |
        ./build/Release/SPTAGTest --run_test=AlgoTest

  # 阶段3: 集成测试（< 30分钟）
  integration-tests:
    name: Integration Tests
    needs: unit-tests
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Build
      run: |
        cmake -B build -DCMAKE_BUILD_TYPE=Release
        cmake --build build

    - name: Run integration tests
      run: |
        ./scripts/integration_test.sh

  # 阶段4: 性能测试（< 1小时）
  perf-tests:
    name: Performance Tests
    needs: integration-tests
    runs-on: ubuntu-latest
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    steps:
    - uses: actions/checkout@v3

    - name: Build
      run: |
        cmake -B build -DCMAKE_BUILD_TYPE=Release
        cmake --build build

    - name: Run performance tests
      run: |
        ./scripts/perf_test.sh

/*
分阶段策略:
1. 快速失败（5分钟内）
2. 只在必要阶段运行
3. 性能测试仅main分支
4. 并行独立任务

时间节省:
- 全流程: 60分钟
- 快速失败: 5分钟
- 节省: 55分钟（92%）
*/
```

### 5.3 Docker构建缓存

```dockerfile
# Dockerfile优化

# ❌ 不好: 每次都重新编译
FROM ubuntu:22.04

RUN apt-get update && apt-get install -y build-essential cmake git boost
WORKDIR /app
COPY . .
RUN mkdir build && cd build && cmake .. && make -j$(nproc)

# ✅ 好: 利用Docker层缓存
FROM ubuntu:22.04 AS builder

# 安装依赖（这层很少变化，会被缓存）
RUN apt-get update && apt-get install -y \
    build-essential \
    cmake \
    ninja-build \
    git \
    libboost-all-dev \
    libaio-dev \
    libnuma-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 复制依赖描述文件（这层很少变化）
COPY CMakeLists.txt ./
COPY cmake/ ./cmake/
COPY ThirdParty/ ./ThirdParty/

# 配置（这层很少变化）
RUN mkdir build && cd build && \
    cmake -GNinja -DCMAKE_BUILD_TYPE=Release ..

# 复制源代码（这层经常变化）
COPY Core/ ./Core/
COPY Server/ ./Server/
COPY Client/ ./Client/

# 编译（只编译变化的文件）
RUN cd build && ninja

# 运行时镜像（更小）
FROM ubuntu:22.04
RUN apt-get update && apt-get install -y \
    libaio1 libnuma1 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /app/build/Release /usr/local/bin
ENTRYPOINT ["/usr/local/bin/server"]

/*
Docker缓存优化:
1. 依赖层优先
2. 配置层其次
3. 源码层最后
4. 多阶段构建减小镜像

效果:
- 无变化源码: 秒级启动
- 变化一个文件: 只重新编译一个
- 镜像大小: 减少50-70%
*/
```

```yaml
# Kaniko - Kubernetes原生构建

# kaniko-build.yaml
apiVersion: v1
kind: Pod
metadata:
  name: kaniko-build
spec:
  containers:
  - name: kaniko
    image: gcr.io/kaniko-project/executor:latest
    args:
    - --dockerfile=Dockerfile
    - --context=s3://my-bucket/source-code.tar.gz
    - --destination=my-registry/sptag:latest
    - --cache=true
    - --cache-dir=/cache
    - --cache-repo=my-registry/sptag:cache
    volumeMounts:
    - name: cache
      mountPath: /cache
  volumes:
  - name: cache
    emptyDir: {}

/*
Kaniko优势:
1. 无需Docker守护进程
2. 在Kubernetes中运行
3. 分布式缓存
4. 安全性更好

缓存策略:
- 层缓存命中: 秒级构建
- 缓存未命中: 正常构建
- 压推缓存: 加速下次构建
*/
```

## 六、性能监控

### 6.1 构建时间分析

```bash
# Ninja内置分析

# 生成构建日志
ninja -C build -j$(nproc) 2>&1 | tee build.log

# 使用ninja内置分析
ninja -C build -t browse

# 生成HTML报告
ninja -C build -t graph > graph.dot
dot -Tpng graph.dot -o graph.png

# 查看最慢的目标
ninja -C build -t commands | head -20

/*
输出示例:
[20/200] Building CXX object Core/CMakeFiles/sptag_core.dir/VectorIndex.cpp.o
[45/200] Building CXX object Core/CMakeFiles/sptag_core.dir/Common/SIMDUtils.cpp.o

最慢的编译:
1. Core/Common/SIMDUtils.cpp: 45s (大量SIMD代码)
2. Core/SPANN/Index.cpp: 38s (复杂模板)
3. Core/BKT/Index.cpp: 35s (优化密集）
*/
```

```bash
# 使用time命令统计

# 真实时间、用户时间、系统时间
time cmake --build build -j$(nproc)

# 输出:
# real    2m15.123s  # 实际经过时间
# user    15m32.450s # CPU用户态时间总和
# sys     1m23.780s  # CPU内核态时间总和

# 计算并行度
# 并行度 = (user + sys) / real
# 上例: (15m32 + 1m23) / 2m15 ≈ 7.6x

# CPU利用率
/usr/bin/time -v cmake --build build -j$(nproc) 2>&1 | grep -E "Percent|Elapsed"

/*
时间解读:
- real: 墙钟时间（优化目标）
- user: 所有CPU的用户态时间
- sys: 所有CPU的内核态时间
- 并行度: 理想值=CPU核心数
- CPU%: 理想值=100% * 并行度

瓶颈识别:
- user ≈ real: 单核瓶颈
- sys >> real: I/O瓶颈（链接）
-并行度 << 核心数: 依赖瓶颈
*/
```

### 6.2 构建性能分析工具

```python
#!/usr/bin/env python3
# analyze_build.py - 构建性能分析脚本

import subprocess
import json
import re
from collections import defaultdict
from pathlib import Path

def get_ninja_deps():
    """获取Ninja依赖图"""
    result = subprocess.run(
        ["ninja", "-t", "deps"],
        capture_output=True, text=True, check=True
    )
    return result.stdout

def parse_ninja_log(filename=".ninja_log"):
    """解析.ninja_log获取构建时间"""
    times = {}
    with open(filename) as f:
        in_log = False
        for line in f:
            if line.startswith("# ninja log"):
                in_log = True
                continue
            if not in_log:
                continue
            parts = line.strip().split()
            if len(parts) >= 5:
                start_time = int(parts[0])
                end_time = int(parts[1])
                target = parts[3]
                duration_ms = end_time - start_time
                times[target] = duration_ms
    return times

def analyze_build_times():
    """分析构建时间"""
    times = parse_ninja_log()

    # 排序
    sorted_times = sorted(times.items(), key=lambda x: x[1], reverse=True)

    print("Top 20 最慢的编译目标:")
    print("-" * 80)
    total_time = sum(times.values())
    for i, (target, duration) in enumerate(sorted_times[:20], 1):
        percentage = (duration / total_time) * 100
        print(f"{i:2}. {target:50} {duration:8}ms ({percentage:5.1f}%)")

    # 统计
    print("\n" + "=" * 80)
    print(f"总编译时间: {total_time/1000:.1f}s")
    print(f"编译目标数: {len(times)}")
    print(f"平均时间: {total_time/len(times):.1f}ms")

    # 按类型分组
    by_type = defaultdict(list)
    for target, duration in times.items():
        ext = Path(target).suffix
        by_type[ext].append(duration)

    print("\n按文件类型统计:")
    for ext, durations in sorted(by_type.items(), key=lambda x: sum(x[1]), reverse=True):
        total = sum(durations)
        count = len(durations)
        print(f"  {ext:10} {count:4} files, {total/1000:7.1f}s total, {total/count:7.1f}ms avg")

if __name__ == "__main__":
    analyze_build_times()

/*
输出示例:
Top 20 最慢的编译目标:
--------------------------------------------------------------------------------
 1. Core/SPANN/Index.cpp                     45234ms ( 18.2%)
 2. Core/BKT/Index.cpp                       38123ms ( 15.3%)
 3. Core/Common/SIMDUtils.cpp                34521ms ( 13.9%)
 4. Core/KDT/Index.cpp                       29876ms ( 12.0%)
...

================================================================================
总编译时间: 248.5s
编译目标数: 152
平均时间: 1634.5ms

按文件类型统计:
  .o        152 files,  248.5s total, 1634.5ms avg
  .cpp        0 files,    0.0s total,    0.0ms avg
*/
```

## 七、实战案例

### 7.1 SPTAG构建优化脚本

```bash
#!/bin/bash
# build_optimized.sh - SPTAG优化构建脚本

set -e

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# 检测CPU核心数
NPROC=$(nproc)
log_info "Detected ${NPROC} CPU cores"

# 检测内存
MEM_GB=$(free -g | awk '/^Mem:/{print $2}')
if [ $MEM_GB -lt 16 ]; then
    log_warn "Low memory detected (${MEM_GB}GB). Reducing parallel jobs."
    NJOBS=$((NPROC / 2))
else
    NJOBS=$NPROC
fi
log_info "Using ${NJOBS} parallel jobs"

# 清理旧构建
log_info "Cleaning old build..."
rm -rf build
mkdir build && cd build

# 配置CMake
log_info "Configuring CMake..."
cmake \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
    -DCMAKE_C_COMPILER_LAUNCHER=ccache \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    -DENABLE_LTO=ON \
    -GNinja \
    ..

# 编译
log_info "Building..."
time ninja -j${NJOBS}

# 运行测试
log_info "Running tests..."
ctest -j${NJOBS} --output-on-failure

# 显示编译统计
log_info "Build statistics:"
ninja -t commands | wc -l | xargs echo "  Total commands:"
du -sh . | xargs echo "  Build size:"
ccache -s | grep "cache hit rate"

# 显示二进制大小
log_info "Binary sizes:"
for bin in IndexBuilder IndexSearcher server client; do
    if [ -f Release/$bin ]; then
        ls -lh Release/$bin | awk '{print "  " $9 ": " $5}'
    fi
done

log_info "Build completed successfully!"
```

### 7.2 构建对比脚本

```bash
#!/bin/bash
# compare_builds.sh - 对比不同构建配置

BUILD_DIR_BASE="build_comparison"
CONFIGS=(
    "baseline:-O2:-march=x86-64:-flto=OFF"
    "lto:-O2:-march=x86-64:-flto=ON"
    "native:-O3:-march=native:-flto=ON"
    "pgo:-O3:-march=native:-flto=ON:-DENABLE_PGO=ON"
)

echo "Configuration Comparison"
echo "========================"

for config in "${CONFIGS[@]}"; do
    IFS=':' read -r name opt1 opt2 opt3 opt4 <<< "$config"

    BUILD_DIR="${BUILD_DIR_BASE}/${name}"
    mkdir -p "${BUILD_DIR}"
    cd "${BUILD_DIR}"

    echo ""
    echo "Configuration: $name"
    echo "Options: $opt1 $opt2 $opt3 $opt4"

    # 配置
    start_time=$(date +%s)
    cmake \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_CXX_FLAGS="${opt1} ${opt2} ${opt3}" \
        $opt4 \
        -GNinja \
        ../../.. > /dev/null 2>&1

    configure_time=$(($(date +%s) - start_time))

    # 编译
    start_time=$(date +%s)
    ninja -j$(nproc) > /dev/null 2>&1
    build_time=$(($(date +%s) - start_time))

    # 二进制大小
    binary_size=$(du -sh Release/sptag_search | cut -f1)

    # 运行性能测试
    start_time=$(date +%s)
    ./Release/SPTAGTest --run_test=PerfTest > /dev/null 2>&1
    perf_time=$(($(date +%s) - start_time))

    echo "  Configure time: ${configure_time}s"
    echo "  Build time:     ${build_time}s"
    echo "  Binary size:    ${binary_size}"
    echo "  Perf time:      ${perf_time}s"

    cd - > /dev/null
done

echo ""
echo "Summary:"
echo "========"
# 生成对比表格...
```

### 7.3 CI/CD集成

```yaml
# .github/workflows/optimized-build.yml

name: Optimized Build

on:
  push:
    branches: [main]
  pull_request:

env:
  BUILD_DIR: build
  CCACHE_DIR: ${{ github.workspace }}/.ccache

jobs:
  build-and-test:
    name: ${{ matrix.name }}
    runs-on: ${{ matrix.os }}
    strategy:
      fail-fast: false
      matrix:
        include:
          - name: Ubuntu-GCC
            os: ubuntu-latest
            cc: gcc
            cxx: g++
          - name: Ubuntu-Clang
            os: ubuntu-latest
            cc: clang
            cxx: clang++
          - name: MacOS
            os: macos-latest
            cc: clang
            cxx: clang++

    steps:
    - name: Checkout
      uses: actions/checkout@v3

    - name: Install dependencies
      run: |
        if [ "$RUNNER_OS" == "Linux" ]; then
          sudo apt-get update
          sudo apt-get install -y ccache ninja-build \
            libboost-all-dev libaio-dev libnuma-dev
        elif [ "$RUNNER_OS" == "macOS" ]; then
          brew install ccache ninja boost
        fi

    - name: Setup ccache
      uses: actions/cache@v3
      with:
        path: .ccache
        key: ccache-${{ matrix.name }}-${{ github.sha }}
        restore-keys: |
          ccache-${{ matrix.name }}-
          ccache-

    - name: Configure
      run: |
        cmake -B ${{ env.BUILD_DIR }} \
          -DCMAKE_BUILD_TYPE=Release \
          -DCMAKE_C_COMPILER=${{ matrix.cc }} \
          -DCMAKE_CXX_COMPILER=${{ matrix.cxx }} \
          -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
          -DCMAKE_C_COMPILER_LAUNCHER=ccache \
          -GNinja

    - name: Build
      run: |
        cmake --build ${{ env.BUILD_DIR }} -- -j$(nproc)

    - name: Test
      run: |
        ctest --test-dir ${{ env.BUILD_DIR }} \
          -j$(nproc) \
          --output-on-failure \
          --timeout 300

    - name: Upload artifacts
      uses: actions/upload-artifact@v3
      with:
        name: binaries-${{ matrix.name }}
        path: ${{ env.BUILD_DIR }}/Release/*
        retention-days: 7

    - name: Build summary
      run: |
        echo "## Build Summary" >> $GITHUB_STEP_SUMMARY
        echo "" >> $GITHUB_STEP_SUMMARY
        echo "- **OS**: ${{ matrix.os }}" >> $GITHUB_STEP_SUMMARY
        echo "- **Compiler**: ${{ matrix.cc }}" >> $GITHUB_STEP_SUMMARY
        ccache -s >> $GITHUB_STEP_SUMMARY
```

## 八、常见问题

### Q1: 构建太慢怎么办？

```bash
# 诊断步骤

# 1. 查看是否真的在并行编译
ninja -j$(nproc) --verbose 2>&1 | grep -c "Building CXX"
# 应该看到多个文件同时编译

# 2. 检查是否有串行瓶颈
time cmake --build build -j$(nproc)
# 如果 user+sys >> real * nproc, 说明有瓶颈

# 3. 分析最慢的目标
ninja -t browse

# 4. 检查链接时间
time g++ -o program *.o
# 如果链接时间 >> 编译时间，考虑LTO或拆分库

# 解决方案
# a) 减少并行度（内存不足时）
ninja -j8

# b) 使用ccache/sccache
export CCACHE_DIR=/fast/ssd/ccache

# c) 禁用某些优化
cmake -DENABLE_LTO=OFF -DENABLE_PGO=OFF

# d) 分布式编译
export DISTCC_HOSTS="host1/8 host2/8 host3/8"
```

### Q2: ccache不生效？

```bash
# 诊断

# 查看统计
ccache -s

# 如果cache hit rate很低:
# 1. 检查编译器检查方式
ccache -p | grep compiler_check

# 2. 设置为content模式
ccache -C  # 清理
export CCACHE_COMPILERCHECK=content

# 3. 检查路径问题
# ccache对绝对路径敏感
# 使用相对路径或--ccache-dir

# 4. 调试模式
CCACHE_DEBUG=1 ccache g++ -c test.cpp
# 查看.ccache/log

# 5. 检查环境变量
env | grep CCACHE
```

## 九、总结

### 构建优化检查清单

**基础优化:**
- [ ] 使用Ninja构建器
- [ ] 配置ccache
- [ ] 并行编译（-j$(nproc)）
- [ ] 预编译头（PCH）

**中级优化:**
- [ ] Unity Build
- [ ] 对象库
- [ ] 头文件优化
- [ ] 依赖隔离

**高级优化:**
- [ ] 分布式缓存（sccache）
- [ ] 分布式编译（distcc）
- [ ] CI/CD优化
- [ ] Docker层缓存

**监控:**
- [ ] 构建时间分析
- [ ] 瓶颈识别
- [ ] 持续优化

### 性能提升预期

| 优化技术 | 构建时间减少 | 实施难度 |
|---------|------------|---------|
| Ninja vs Make | 50-70% | 简单 |
| ccache | 70-90% (缓存命中) | 简单 |
| PCH | 20-40% | 中等 |
| Unity Build | 30-50% | 中等 |
| sccache (分布式) | 80-95% | 中等 |
| distcc | 50-80% | 困难 |
| 综合优化 | 80-95% | 复杂 |

---

**课程提醒**: 构建优化是持续过程。先测量，再优化，验证效果。每次只改一个变量，对比前后数据。

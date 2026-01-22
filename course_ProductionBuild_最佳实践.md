# 生产环境编译最佳实践

## 课程目标

通过本课程，你将：
1. 掌握生产级编译配置
2. 理解Release vs Debug策略
3. 学习符号管理与调试
4. 实战：构建生产级SPTAG二进制

## 一、生产编译配置

### 1.1 Release构建标准

```cmake
# 生产环境CMake配置

# CMakeLists.txt
cmake_minimum_required(VERSION 3.15)
project(SPTAG VERSION 1.0.0 LANGUAGES CXX)

# 生产构建配置
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT CMAKE_BUILD_TYPE)
    message(FATAL_ERROR "CMAKE_BUILD_TYPE must be set (Release/RelWithDebInfo)")
endif()

# 生产环境必须使用Release
if(CMAKE_BUILD_TYPE STREQUAL "Release")
    message(STATUS "=== Production Release Build ===")

    # 基础优化
    set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG")

    # CPU特定优化（注意兼容性）
    if(ENABLE_NATIVE_OPTIMIZATIONS)
        set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -march=native")
    else()
        # 兼容更多CPU
        set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -march=x86-64 -mtune=generic")
    endif()

    # 链接时优化
    option(PRODUCTION_ENABLE_LTO "Enable LTO for production" ON)
    if(PRODUCTION_ENABLE_LTO)
        include(CheckIPOSupported)
        check_ipo_supported(RESULT result)
        if(result)
            set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
            message(STATUS "LTO enabled for production")
        endif()
    endif()

    # 安全选项
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -fstack-protector-strong")
    set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -D_FORTIFY_SOURCE=2")
    set(CMAKE_EXE_LINKER_FLAGS_RELEASE "${CMAKE_EXE_LINKER_FLAGS_RELEASE} -Wl,-z,relro,-z,now")

    # Position Independent Executable
    set(CMAKE_POSITION_INDEPENDENT_CODE ON)

elseif(CMAKE_BUILD_TYPE STREQUAL "RelWithDebInfo")
    message(STATUS "=== Production Build with Debug Symbols ===")
    # 带调试信息的Release（推荐）
    set(CMAKE_CXX_FLAGS_RELWITHDEBINFO "-O2 -g -DNDEBUG")
    set(CMAKE_CXX_FLAGS_RELWITHDEBINFO "${CMAKE_CXX_FLAGS_RELWITHDEBINFO} -march=x86-64")
endif()

/*
生产构建要点:
1. 必须设置CMAKE_BUILD_TYPE
2. Release: 最大性能，最小体积
3. RelWithDebInfo: 性能+调试能力
4. 禁用assert（-DNDEBUG）
5. 启用安全选项
*/
```

```bash
# 生产构建脚本

#!/bin/bash
# build_production.sh

set -e

# 配置
BUILD_TYPE="${BUILD_TYPE:-RelWithDebInfo}"
ENABLE_LTO="${ENABLE_LTO:-ON}"
ENABLE_NATIVE="${ENABLE_NATIVE:-OFF}"  # 默认不启用，保证兼容性

echo "Production Build Configuration"
echo "================================"
echo "Build Type: $BUILD_TYPE"
echo "LTO: $ENABLE_LTO"
echo "Native Optimizations: $ENABLE_NATIVE"
echo ""

# 清理
rm -rf build_production
mkdir build_production && cd build_production

# 配置
cmake \
    -DCMAKE_BUILD_TYPE=$BUILD_TYPE \
    -DCMAKE_CXX_FLAGS="-Wall -Wextra" \
    -DPRODUCTION_ENABLE_LTO=$ENABLE_LTO \
    -DENABLE_NATIVE_OPTIMIZATIONS=$ENABLE_NATIVE \
    -DCMAKE_INSTALL_PREFIX=/opt/sptag \
    -GNinja \
    ..

# 编译
echo "Building..."
ninja -j$(nproc)

# 测试
echo "Testing..."
ctest -j$(nproc) --output-on-failure

# 检查二进制
echo "Binary information:"
for bin in sptag_search sptag_server sptag_client; do
    if [ -f Release/$bin ]; then
        echo "  $bin:"
        file Release/$bin
        ls -lh Release/$bin | awk '{print "    Size: " $5}'
    fi
done

# 符号检查
echo "Debug symbols:"
file Release/sptag_search | grep -q "not stripped" && echo "  Has symbols (will strip)" || echo "  No symbols"

echo ""
echo "Build completed successfully!"

/*
生产构建建议:
1. 默认使用RelWithDebInfo
2. 本地优化可选（-march=native）
3. LTO通常启用
4. 保留调试符号（后期分离）
*/
```

### 1.2 版本信息嵌入

```cpp
// 版本信息生成

// version.h.in（由CMake生成）
#pragma once

#define SPTAG_VERSION_MAJOR @PROJECT_VERSION_MAJOR@
#define SPTAG_VERSION_MINOR @PROJECT_VERSION_MINOR@
#define SPTAG_VERSION_PATCH @PROJECT_VERSION_PATCH@
#define SPTAG_VERSION "@PROJECT_VERSION@"
#define SPTAG_VERSION_STRING "@PROJECT_VERSION@ (@GIT_COMMIT_HASH@)"

#define SPTAG_BUILD_TIME "@BUILD_TIME@"
#define SPTAG_BUILD_HOST "@BUILD_HOST@"
#define SPTAG_COMPILER_ID "@CMAKE_CXX_COMPILER_ID@"
#define SPTAG_COMPILER_VERSION "@CMAKE_CXX_COMPILER_VERSION@"

namespace SPTAG {
    struct BuildInfo {
        static const char* Version() { return SPTAG_VERSION_STRING; }
        static const char* BuildTime() { return SPTAG_BUILD_TIME; }
        static const char* Compiler() { return SPTAG_COMPILER_ID " " SPTAG_COMPILER_VERSION; }

        static void PrintVersion() {
            std::cout << "SPTAG Version: " << Version() << "\n"
                      << "Build Time: " << BuildTime() << "\n"
                      << "Compiler: " << Compiler() << "\n";
        }
    };
}
```

```cmake
# CMakeLists.txt - 版本信息

# 获取Git commit hash
find_package(Git)
if(GIT_FOUND)
    execute_process(
        COMMAND ${GIT_EXECUTABLE} rev-parse --short HEAD
        OUTPUT_VARIABLE GIT_COMMIT_HASH
        OUTPUT_STRIP_TRAILING_WHITESPACE
        ERROR_QUIET
    )
else()
    set(GIT_COMMIT_HASH "unknown")
endif()

# 获取构建信息
string(TIMESTAMP BUILD_TIME "%Y-%m-%d %H:%M:%S")
site_name(BUILD_HOST)

# 配置version.h
configure_file(
    ${CMAKE_CURRENT_SOURCE_DIR}/version.h.in
    ${CMAKE_CURRENT_BINARY_DIR}/version.h
    @ONLY
)

# 使其可被其他目标使用
target_include_directories(sptag_core PUBLIC
    $<BUILD_INTERFACE:${CMAKE_CURRENT_BINARY_DIR}>
)

/*
版本嵌入优势:
1. 追踪生产版本
2. 快速定位问题
3. 自动化版本管理
4. 审计合规性

使用方式:
$ ./sptag_server --version
SPTAG Version: 1.0.0 (a1b2c3d)
Build Time: 2024-01-22 10:30:45
Compiler: GNU 11.4.0
*/
```

### 1.3 编译时断言

```cpp
// 编译时检查

#include <type_traits>

// 维度检查（编译时）
template<size_t Dimension>
class VectorIndex {
    static_assert(Dimension > 0, "Dimension must be positive");
    static_assert(Dimension <= 10000, "Dimension too large");

    // ...
};

// 类型特征检查
template<typename T>
class DistanceCalculator {
    static_assert(std::is_arithmetic<T>::value,
                  "DistanceCalculator requires arithmetic type");

    // ...
};

// 对齐检查
struct alignas(64) CacheLineAligned {
    float data[16];
};

static_assert(alignof(CacheLineAligned) == 64,
              "CacheLineAligned must be 64-byte aligned");

// 编译时配置验证
#ifdef PRODUCTION_BUILD
    static_assert(BOOST_VERSION >= 106700,
                  "Boost >= 1.67.0 required for production");
    static_assert(__cplusplus >= 201703L,
                  "C++17 required for production");
#endif

/*
编译时断言优势:
1. 早发现错误（编译期）
2. 零运行时开销
3. 自文档化代码
4. 类型安全保证

常见检查:
1. 类型特征
2. 数组大小
3. 对齐要求
4. 版本依赖
*/
```

## 二、符号管理

### 2.1 调试符号分离

```bash
# 符号分离策略

# 1. 带符号编译
g++ -O2 -g -o sptag_server \
    Core/Server.cpp \
    Core/SearchService.cpp \
    -lboost_system -lpthread

# 2. 提取调试符号
objcopy --only-keep-debug \
    sptag_server \
    sptag_server.debug

# 3. 去除原二进制符号（减小体积）
objcopy --strip-debug \
    --strip-unneeded \
    sptag_server \
    sptag_server_stripped

# 4. 添加调试链接
objcopy --add-gnu-debuglink \
    sptag_server.debug \
    sptag_server_stripped

# 5. 替换原二进制
mv sptag_server_stripped sptag_server

# 6. （可选）压缩调试符号
gzip -c sptag_server.debug > sptag_server.debug.gz

/*
效果对比:
原始:       50MB (含符号)
分离后:    15MB (二进制) + 35MB (符号)
压缩符号:  15MB (二进制) + 8MB (符号.gz)
节省:      50%+

使用调试符号:
gdb ./sptag_server  # 自动加载sptag_server.debug
或
gdb -s ./sptag_server.debug ./sptag_server
*/
```

```cmake
# CMake符号分离配置

option(SEPARATE_DEBUG_SYMBOLS "Separate debug symbols" ON)

if(SEPARATE_DEBUG_SYMBOLS)
    # 确保有调试信息
    if(NOT CMAKE_BUILD_TYPE MATCHES "RelWithDebInfo|Debug")
        message(WARNING "Debug symbols may be incomplete in Release build")
    endif()

    # 安装后处理
    install(TARGETS sptag_server sptag_search
        RUNTIME DESTINATION bin
    )

    # 分离调试符号
    foreach(target sptag_server sptag_search)
        install(CODE "
            execute_process(COMMAND
                ${CMAKE_OBJCOPY} --only-keep-debug
                \$ENV{DESTDIR}\${CMAKE_INSTALL_PREFIX}/bin/${target}
                \$ENV{DESTDIR}\${CMAKE_INSTALL_PREFIX}/lib/debug/${target}.debug
            )
            execute_process(COMMAND
                ${CMAKE_OBJCOPY} --strip-debug
                \$ENV{DESTDIR}\${CMAKE_INSTALL_PREFIX}/bin/${target}
            )
            execute_process(COMMAND
                ${CMAKE_OBJCOPY} --add-gnu-debuglink
                \$ENV{DESTDIR}\${CMAKE_INSTALL_PREFIX}/lib/debug/${target}.debug
                \$ENV{DESTDIR}\${CMAKE_INSTALL_PREFIX}/bin/${target}
            )
        ")
    endforeach()
endif()

/*
符号存储位置:
FHS标准:
/bin/program          # 二进制
/lib/debug/program.debug  # 符号

Debian/Ubuntu:
/usr/bin/program
/usr/lib/debug/.build-id/xx/xxxxx.debug

推荐:
/opt/app/bin/program
/opt/app/lib/debug/program.debug
*/
```

### 2.2 符号服务器

```bash
# 符号服务器搭建（使用symstore）

# 安装
sudo apt-get install breakpad

# 生成符号文件
dump_syms -n sptag_server -v 1.0.0 \
    sptag_server > sptag_server.sym

# 目录结构
symbols/
└── sptag_server/
    └── A1B2C3D4E5F6G7H8/
        └── sptag_server.sym

# 存储到符号服务器
curl -X POST \
    -F "file=@sptag_server.sym" \
    -F "version=1.0.0" \
    -F "module=sptag_server" \
    https://symbol-server.example.com/upload

/*
符号服务器优势:
1. 集中管理所有版本符号
2. 自动版本匹配
3. 支持崩溃转储分析
4. 便于远程调试

使用场景:
- Windows minidump分析
- Linux core dump分析
- 崩溃报告处理

工具:
- Breakpad (Google)
- Crashpad (Chrome)
- elfutils (Linux)
*/
```

```bash
# Core文件分析

# 启用core dump
ulimit -c unlimited
echo "/tmp/core.%e.%p.%h.%t" > /proc/sys/kernel/core_pattern

# 发生崩溃时自动生成core文件
# $ ./sptag_server
# Segmentation fault (core dumped)

# 分析core文件
gdb ./sptag_server /tmp/core.sptag_server.1234

# GDB命令
(gdb) bt full        # 完整回溯
(gdb) info threads    # 所有线程
(gdb) thread apply all bt  # 所有线程回溯
(gdb) info locals    # 局部变量
(gdb) print variable # 打印变量

# 自动化脚本
#!/bin/bash
# analyze_core.sh

CORE_FILE=$1
BINARY=$2

gdb ${BINARY} ${CORE_FILE} <<EOF
set pagination off
bt full
thread apply all bt
info registers
quit
EOF

/*
Core文件分析要点:
1. 确认匹配的二进制版本
2. 加载正确的调试符号
3. 查看崩溃堆栈
4. 分析寄存器状态
5. 定位问题代码
*/
```

## 三、二进制验证

### 3.1 完整性校验

```bash
# 二进制校验和

#!/bin/bash
# generate_checksums.sh

BUILD_DIR="build_production"
CHECKSUM_FILE="SHA256SUMS"

echo "Generating checksums..."

# 生成所有二进制的校验和
cd ${BUILD_DIR}/Release
sha256sum sptag_server sptag_search sptag_client \
    > ../../${CHECKSUM_FILE}

# 签名校验和文件（可选）
if command -v gpg &> /dev/null; then
    gpg --default-key <your-key> --detach-sign --armor ${CHECKSUM_FILE}
    echo "Checksums signed: ${CHECKSUM_FILE}.asc"
fi

echo "Checksums saved to ${CHECKSUM_FILE}"

# 验证
echo ""
echo "To verify:"
echo "  sha256sum -c ${CHECKSUM_FILE}"
echo "  gpg --verify ${CHECKSUM_FILE}.asc"

/*
校验和用途:
1. 确保传输完整性
2. 检测文件损坏
3. 安全验证（签名）
4. 版本一致性

最佳实践:
- 每次构建生成
- 包含在发布包中
- 存储在审计日志
- 使用签名增强安全性
*/
```

```bash
# 运行时校验

// runtime_verification.cpp

#include <openssl/sha.h>
#include <fstream>

namespace SPTAG {

std::string ComputeSHA256(const std::string& filepath) {
    std::ifstream file(filepath, std::ios::binary);
    SHA256_CTX sha256;
    SHA256_Init(&sha256);

    char buffer[4096];
    while (file.read(buffer, sizeof(buffer))) {
        SHA256_Update(&sha256, buffer, file.gcount());
    }
    if (file.gcount() > 0) {
        SHA256_Update(&sha256, buffer, file.gcount());
    }

    unsigned char hash[SHA256_DIGEST_LENGTH];
    SHA256_Final(hash, &sha256);

    std::stringstream ss;
    for (int i = 0; i < SHA256_DIGEST_LENGTH; i++) {
        ss << std::hex << std::setw(2) << std::setfill('0')
           << static_cast<int>(hash[i]);
    }
    return ss.str();
}

bool VerifyBinaryIntegrity() {
    // 检查关键库文件
    std::vector<std::string> critical_files = {
        "/opt/sptag/lib/libsptag_core.so",
        "/opt/sptag/bin/sptag_server"
    };

    for (const auto& file : critical_files) {
        auto current_hash = ComputeSHA256(file);
        auto expected_hash = GetExpectedHash(file);  // 从配置加载

        if (current_hash != expected_hash) {
            std::cerr << "Integrity check failed for: " << file << "\n";
            return false;
        }
    }

    return true;
}

} // namespace SPTAG

/*
运行时校验场景:
1. 防止被篡改
2. 检测磁盘损坏
3. 安装验证
4. 更新验证

注意事项:
1. 启动时检查（性能影响）
2. 定期后台检查
3. 异常处理
4. 日志记录
*/
```

### 3.2 ABI兼容性检查

```bash
# ABI版本检查

# 1. 使用abi-compliance-checker
# 安装
sudo apt-get install abi-compliance-checker abi-dumper

# 生成当前ABI描述
abi-dumper -l lib -public-headers ./Core \
    -o abi-current.xml \
    -build "make clean && make -j$(nproc)"

# 对比基准ABI
# 第一次创建基准
abi-compliance-checker -l lib -baseline abi-baseline.xml -new abi-current.xml

# 后续对比
abi-compliance-checker -l lib -baseline abi-v1.0.xml -new abi-current.xml

/*
ABI兼容性检查用途:
1. 版本升级验证
2. API变更检测
3. 库依赖管理
4. 二进制兼容性保证

重要检查项:
- 函数签名变化
- 虚函数表变化
- 类布局变化
- 数据类型变化
*/
```

```cpp
// 版本化符号（ABI控制）

// 使用符号版本控制（GCC）
namespace SPTAG {
    class VectorIndex {
    public:
        // v1.0 API
        [[deprecated("Use BuildIndexEx instead")]]
        bool BuildIndex(VectorSet& data);

        // v2.0 API
        bool BuildIndexEx(VectorSet& data, const BuildOptions& opts);
    };
}

// 编译器属性控制可见性
#define SPTAG_EXPORT __attribute__((visibility("default")))
#define SPTAG_LOCAL __attribute__((visibility("hidden)))

namespace SPTAG {
    // 导出的类
    class SPTAG_EXPORT PublicAPI {
        // ...
    };

    // 内部实现（不导出）
    namespace detail {
        class SPTAG_LOCAL InternalHelper {
            // ...
        };
    }
}

/*
ABI兼容性原则:
1. 只添加，不删除
2. 虚函数谨慎添加
3. 数据成员谨慎添加
4. 使用版本化API

破坏性变更处理:
1. 增加主版本号
2. 并行安装
3. 提供适配层
4. 文档说明
*/
```

## 四、部署优化

### 4.1 静态链接 vs 动态链接

```bash
# 链接策略对比

# 静态链接（推荐用于容器化）
g++ -O2 -static-libgcc -static-libstdc++ \
    -o sptag_server \
    Core/Server.cpp \
    -Wl,-Bstatic \
    -lboost_system -lboost_thread -lboost_serialization \
    -Wl,-Bdynamic \
    -lpthread -laio

# 完全静态（不推荐，有兼容性问题）
g++ -O2 -static \
    -o sptag_server \
    Core/Server.cpp \
    -lboost_system -lboost_thread

# 动态链接（推荐传统部署）
g++ -O2 \
    -o sptag_server \
    Core/Server.cpp \
    -lboost_system -lboost_thread

/*
静态链接优势:
1. 无依赖问题
2. 简化部署
3. 版本固定
4. 容器友好

劣势:
1. 二进制较大
2. 无法共享库
3. 安全更新困难
4. 某些功能不可用（如dlopen）

动态链接优势:
1. 二进制较小
2. 内存共享
3. 独立更新
4. 系统集成

劣势:
1. 依赖管理复杂
2. 版本冲突
3. 部署复杂
*/
```

```dockerfile
# 容器化部署最佳实践

# 阶段1: 构建
FROM ubuntu:22.04 AS builder

RUN apt-get update && apt-get install -y \
    build-essential cmake ninja-build \
    libboost-all-dev libaio-dev libnuma-dev

WORKDIR /build
COPY . .

# 静态链接关键库
RUN mkdir build && cd build && \
    cmake -DCMAKE_BUILD_TYPE=RelWithDebInfo \
          -DBUILD_SHARED_LIBS=OFF \
          -GNinja .. && \
    ninja

# 阶段2: 运行时（最小化）
FROM ubuntu:22.04

RUN apt-get update && apt-get install -y \
    libaio1 libnuma1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /build/build/Release/sptag_server /usr/local/bin/
COPY --from=builder /build/build/Release/sptag_search /usr/local/bin/

# 非root用户
RUN useradd -r -s /bin/false sptag
USER sptag

EXPOSE 8000

ENTRYPOINT ["/usr/local/bin/sptag_server"]

/*
容器化最佳实践:
1. 多阶段构建
2. 最小化镜像
3. 非root用户
4. 静态链接或复制库
5. 健康检查

镜像大小对比:
- 基础镜像 + 工具: 500MB+
- 多阶段 + 运行时: 200MB
- alpine基础: 100MB（但可能不兼容）
*/
```

### 4.2 打包与分发

```bash
# 打包脚本

#!/bin/bash
# package.sh

VERSION="1.0.0"
BUILD_DIR="build_production"
PACKAGE_NAME="sptag-${VERSION}-linux-x86_64"

echo "Creating package: ${PACKAGE_NAME}"

# 创建包目录
PKG_DIR="${PACKAGE_NAME}"
rm -rf ${PKG_DIR}
mkdir -p ${PKG_DIR}/{bin,lib,config,scripts}

# 复制二进制
cp ${BUILD_DIR}/Release/sptag_server ${PKG_DIR}/bin/
cp ${BUILD_DIR}/Release/sptag_search ${PKG_DIR}/bin/
cp ${BUILD_DIR}/Release/sptag_client ${PKG_DIR}/bin/

# 复制库（如果动态链接）
if [ -d ${BUILD_DIR}/Release/lib ]; then
    cp -r ${BUILD_DIR}/Release/lib/* ${PKG_DIR}/lib/
fi

# 调试符号（可选）
if [ -f ${BUILD_DIR}/Release/sptag_server.debug ]; then
    mkdir -p ${PKG_DIR}/debug
    cp ${BUILD_DIR}/Release/*.debug ${PKG_DIR}/debug/
fi

# 配置文件
cat > ${PKG_DIR}/config/sptag.conf << 'EOF'
# SPTAG Configuration
ListenPort=8000
ThreadPoolSize=16
IndexFilePath=/var/lib/sptag/index
LogLevel=INFO
EOF

# 启动脚本
cat > ${PKG_DIR}/scripts/start.sh << 'EOF'
#!/bin/bash
cd /opt/sptag
./bin/sptag_server --config config/sptag.conf
EOF
chmod +x ${PKG_DIR}/scripts/start.sh

# 安装脚本
cat > ${PKG_DIR}/install.sh << 'EOF'
#!/bin/bash
PREFIX="/opt/sptag"

# 创建目录
mkdir -p ${PREFIX}/{bin,lib,config}

# 复制文件
cp -r bin/* ${PREFIX}/bin/
cp -r lib/* ${PREFIX}/lib/ 2>/dev/null || true
cp -r config/* ${PREFIX}/config/

# 创建符号链接
ln -sf ${PREFIX}/bin/sptag_server /usr/local/bin/sptag_server

echo "SPTAG installed to ${PREFIX}"
EOF
chmod +x ${PKG_DIR}/install.sh

# 生成校验和
cd ${PKG_DIR}
sha256sum bin/* lib/* > SHA256SUMS

# 创建tar包
cd ..
tar czf ${PACKAGE_NAME}.tar.gz ${PKG_DIR}

# 计算最终校验和
sha256sum ${PACKAGE_NAME}.tar.gz > ${PACKAGE_NAME}.tar.gz.sha256

echo "Package created: ${PACKAGE_NAME}.tar.gz"
ls -lh ${PACKAGE_NAME}.tar.gz

/*
包内容结构:
sptag-1.0.0-linux-x86_64/
├── bin/
│   ├── sptag_server
│   ├── sptag_search
│   └── sptag_client
├── lib/
│   └── libsptag_core.so
├── config/
│   └── sptag.conf
├── scripts/
│   └── start.sh
├── debug/ (可选)
└── install.sh

检查清单:
- [ ] 二进制文件
- [ ] 依赖库
- [ ] 配置模板
- [ ] 启动脚本
- [ ] 安装脚本
- [ ] 校验和
- [ ] README/CHANGELOG
*/
```

## 五、监控与诊断

### 5.1 性能监控内置

```cpp
// 性能监控

#include <atomic>
#include <chrono>

namespace SPTAG {

class PerformanceMonitor {
public:
    static PerformanceMonitor& Instance() {
        static PerformanceMonitor instance;
        return instance;
    }

    void RecordSearch(uint64_t latency_ns) {
        search_count_.fetch_add(1, std::memory_order_relaxed);

        // 更新统计
        uint64_t current_max = max_latency_ns_.load(std::memory_order_relaxed);
        while (latency_ns > current_max &&
               !max_latency_ns_.compare_exchange_weak(current_max, latency_ns)) {
            // retry
        }

        total_latency_ns_.fetch_add(latency_ns, std::memory_order_relaxed);
    }

    struct Statistics {
        uint64_t count;
        uint64_t max_latency_ns;
        uint64_t avg_latency_ns;
        double qps;
    };

    Statistics GetStats() const {
        Statistics stats;
        stats.count = search_count_.load(std::memory_order_relaxed);
        stats.max_latency_ns = max_latency_ns_.load(std::memory_order_relaxed);

        if (stats.count > 0) {
            stats.avg_latency_ns = total_latency_ns_.load(std::memory_order_relaxed) / stats.count;
        }

        auto now = std::chrono::steady_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::seconds>(now - start_time_).count();
        if (duration > 0) {
            stats.qps = static_cast<double>(stats.count) / duration;
        }

        return stats;
    }

    void PrintStats() const {
        auto stats = GetStats();
        std::cout << "Performance Statistics:\n"
                  << "  Searches: " << stats.count << "\n"
                  << "  QPS: " << stats.qps << "\n"
                  << "  Avg Latency: " << stats.avg_latency_ns / 1000 << " us\n"
                  << "  Max Latency: " << stats.max_latency_ns / 1000 << " us\n";
    }

private:
    PerformanceMonitor()
        : start_time_(std::chrono::steady_clock::now()) {}

    std::atomic<uint64_t> search_count_{0};
    std::atomic<uint64_t> max_latency_ns_{0};
    std::atomic<uint64_t> total_latency_ns_{0};
    std::chrono::steady_clock::time_point start_time_;
};

// RAII计时器
class ScopedTimer {
public:
    explicit ScopedTimer(std::function<void(uint64_t)> callback)
        : callback_(std::move(callback))
        , start_(std::chrono::high_resolution_clock::now()) {}

    ~ScopedTimer() {
        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::nanoseconds>(end - start_);
        callback_(duration.count());
    }

private:
    std::function<void(uint64_t)> callback_;
    std::chrono::high_resolution_clock::time_point start_;
};

} // namespace SPTAG

// 使用示例
std::shared_ptr<VectorSet> SearchIndex(const float* query) {
    SPTAG::ScopedTimer timer([](uint64_t ns) {
        SPTAG::PerformanceMonitor::Instance().RecordSearch(ns);
    });

    // 实际搜索逻辑...
    return results;
}
```

### 5.2 崩溃诊断

```cpp
// 崩溃处理

#include <signal.h>
#include <execinfo.h>
#include <unistd.h>

namespace SPTAG {

void CrashHandler(int sig) {
    // 保存堆栈
    void* array[64];
    size_t size = backtrace(array, 64);

    // 写入日志
    std::ofstream crash_log("/var/log/sptag/crash.log",
                           std::ios::app);
    if (crash_log) {
        crash_log << "=== Crash Detected ===\n"
                  << "Signal: " << strsignal(sig) << "\n"
                  << "PID: " << getpid() << "\n"
                  << "Time: " << std::time(nullptr) << "\n"
                  << "Stack trace:\n";

        char** symbols = backtrace_symbols(array, size);
        for (size_t i = 0; i < size; i++) {
            crash_log << "  " << symbols[i] << "\n";
        }
        free(symbols);

        crash_log << "\n";
    }

    // 生成core dump
    signal(sig, SIG_DFL);
    raise(sig);
}

void InstallCrashHandler() {
    signal(SIGABRT, CrashHandler);
    signal(SIGBUS, CrashHandler);
    signal(SIGFPE, CrashHandler);
    signal(SIGILL, CrashHandler);
    signal(SIGSEGV, CrashHandler);
}

} // namespace SPTAG

// main.cpp
int main(int argc, char* argv[]) {
    SPTAG::InstallCrashHandler();

    // 正常启动...
}

/*
崩溃处理要点:
1. 捕获致命信号
2. 记录堆栈信息
3. 生成core dump
4. 通知监控系统

增强功能:
1. 符号化堆栈（addr2line）
2. 上下文信息（内存、线程）
3. 自动上报
4. minidump生成
*/
```

## 六、实战案例

### 6.1 生产发布流程

```bash
#!/bin/bash
# release.sh - 生产发布流程

set -e

VERSION=$1
if [ -z "$VERSION" ]; then
    echo "Usage: $0 <version>"
    exit 1
fi

echo "======================================"
echo "SPTAG Release Process: v${VERSION}"
echo "======================================"

# 阶段1: 代码检查
echo ""
echo "=== Stage 1: Code Quality Checks ==="

# 格式检查
echo "Checking code format..."
git diff --name-only origin/main | grep -E '\.(cpp|h)$' | \
    xargs clang-format --dry-run --Werror || true

# 静态分析（可选）
echo "Running static analysis..."
# cppcheck Core/ --enable=all --inconclusive || true

# 阶段2: 构建
echo ""
echo "=== Stage 2: Production Build ==="

# 清理
rm -rf build_release
mkdir build_release && cd build_release

# 配置
cmake \
    -DCMAKE_BUILD_TYPE=RelWithDebInfo \
    -DCMAKE_INSTALL_PREFIX=/opt/sptag-${VERSION} \
    -DPRODUCTION_ENABLE_LTO=ON \
    -DENABLE_NATIVE_OPTIMIZATIONS=OFF \
    -DBUILD_TESTING=ON \
    -GNinja \
    ..

# 编译
echo "Compiling..."
ninja -j$(nproc)

# 测试
echo "Running tests..."
ctest -j$(nproc) --output-on-failure --timeout 600

# 阶段3: 打包
echo ""
echo "=== Stage 3: Packaging ==="

cd ..

# 符号分离
echo "Separating debug symbols..."
for bin in build_release/Release/sptag_*; do
    objcopy --only-keep-debug $bin ${bin}.debug
    objcopy --strip-debug --strip-unneeded $bin
    objcopy --add-gnu-debuglink=${bin}.debug $bin
done

# 创建包
bash scripts/package.sh ${VERSION}

# 阶段4: 验证
echo ""
echo "=== Stage 4: Verification ==="

# 安装测试
INSTALL_DIR="/tmp/sptag-test-install"
mkdir -p ${INSTALL_DIR}
sptag-${VERSION}-linux-x86_64/install.sh

# 运行测试
echo "Running smoke tests..."
${INSTALL_DIR}/bin/sptag_search --version

# 清理测试
rm -rf ${INSTALL_DIR}

# 阶段5: 发布
echo ""
echo "=== Stage 5: Release ==="

# 创建Git标签
git tag -a v${VERSION} -m "Release v${VERSION}"
git push origin v${VERSION}

# 上传到仓库（示例）
# aws s3 cp sptag-${VERSION}-linux-x86_64.tar.gz \
#     s3://releases/sptag/${VERSION}/

echo ""
echo "======================================"
echo "Release v${VERSION} completed!"
echo "======================================"
echo "Package: sptag-${VERSION}-linux-x86_64.tar.gz"
echo "Checksum: $(cat sptag-${VERSION}-linux-x86_64.tar.gz.sha256)"
echo ""
echo "Next steps:"
echo "1. Upload package to release server"
echo "2. Update documentation"
echo "3. Deploy to staging"
echo "4. Monitor for issues"
```

### 6.2 A/B测试部署

```yaml
# kubernetes-deployment.yaml

apiVersion: apps/v1
kind: Deployment
metadata:
  name: sptag-search
  namespace: production
spec:
  replicas: 100
  selector:
    matchLabels:
      app: sptag-search
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 10%        # 最多10个额外pod
      maxUnavailable: 0    # 不允许不可用
  template:
    metadata:
      labels:
        app: sptag-search
        version: v1.0.0     # 版本标签
    spec:
      affinity:
        podAntiAffinity:   # 分散到不同节点
          preferredDuringSchedulingIgnoredDuringExecution:
          - weight: 100
            podAffinityTerm:
              labelSelector:
                matchExpressions:
                - key: app
                  operator: In
                  values:
                  - sptag-search
              topologyKey: kubernetes.io/hostname
      containers:
      - name: sptag
        image: registry.internal/sptag:v1.0.0
        ports:
        - containerPort: 8000
          name: grpc
        resources:
          requests:
            cpu: "8"
            memory: "32Gi"
          limits:
            cpu: "16"
            memory: "64Gi"
        env:
        - name: SPTAG_CONFIG
          value: "/etc/sptag/config.yaml"
        - name: SPTAG_VERSION
          value: "v1.0.0"
        - name: ENABLE_PROFILING
          value: "false"
        volumeMounts:
        - name: config
          mountPath: /etc/sptag
          readOnly: true
        - name: data
          mountPath: /data
        - name: logs
          mountPath: /var/log/sptag
        livenessProbe:
          httpGet:
            path: /health
            port: 8001
          initialDelaySeconds: 30
          periodSeconds: 10
          failureThreshold: 3
        readinessProbe:
          httpGet:
            path: /ready
            port: 8001
          initialDelaySeconds: 10
          periodSeconds: 5
          failureThreshold: 1
      volumes:
      - name: config
        configMap:
          name: sptag-config
      - name: data
        persistentVolumeClaim:
          claimName: sptag-data-pvc
      - name: logs
        emptyDir: {}

---
# A/B测试：金丝雀发布
apiVersion: flagger.app/v1beta1
kind: Canary
metadata:
  name: sptag-search
  namespace: production
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sptag-search
  service: sptag-search
  analysis:
    interval: 1m
    threshold: 5
    maxWeight: 50
    stepWeight: 10
    metrics:
    - name: request-success-rate
      thresholdRange:
        min: 99
      interval: 1m
    - name: request-duration
      thresholdRange:
        max: 100
      interval: 1m

/*
金丝雀发布流程:
1. 初始: 100% v1.0.0
2. 第1步: 10% v1.1.0 (新版本)
3. 等待1分钟，观察指标
4. 第2步: 20% v1.1.0
5. 逐步增加到50%
6. 验证通过：100% v1.1.0
7. 失败：自动回滚

监控指标:
1. 成功率 > 99%
2. P99延迟 < 100ms
3. 错误率稳定
4. CPU/内存正常
*/
```

## 七、总结

### 生产编译检查清单

**编译配置:**
- [ ] CMAKE_BUILD_TYPE=RelWithDebInfo
- [ ] -DNDEBUG已定义
- [ ] 安全选项启用
- [ ] 版本信息嵌入
- [ ] 编译时断言

**符号管理:**
- [ ] 调试符号分离
- [ ] 符号服务器配置
- [ ] Core文件启用
- [ ] 崩溃处理程序

**验证:**
- [ ] 完整性校验
- [ ] ABI兼容性检查
- [ ] 安全扫描
- [ ] 性能测试

**部署:**
- [ ] 打包脚本
- [ ] 安装脚本
- [ ] 配置模板
- [ ] 文档完整

**监控:**
- [ ] 性能监控
- [ ] 崩溃诊断
- [ ] 日志收集
- [ ] 告警配置

### 发布流程

```markdown
## 发布检查清单

### Pre-Release
- [ ] 所有测试通过
- [ ] 代码审查完成
- [ ] 文档更新
- [ ] CHANGELOG更新
- [ ] 版本号更新

### Build
- [ ] 清理环境
- [ ] 生产配置
- [ ] 编译通过
- [ ] 测试通过
- [ ] 性能达标

### Package
- [ ] 二进制打包
- [ ] 符号分离
- [ ] 校验和生成
- [ ] 签名（可选）

### Deploy
- [ ] Staging部署
- [ ] Smoke测试
- [ ] 金丝雀发布
- [ ] 监控确认

### Post-Release
- [ ] 监控告警
- [ ] 问题追踪
- [ ] 用户通知
- [ ] 文档归档
```

---

**课程提醒**: 生产环境编译关乎系统稳定性。宁可多花时间验证，不要匆忙上线。每个环节都要有回滚方案。

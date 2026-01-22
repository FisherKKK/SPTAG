#!/bin/bash
# SPTAG实战练习集锦
# 一键运行所有课程的练习脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PRACTICES_DIR="$SCRIPT_DIR/practice_scripts"

echo "=========================================="
echo "SPTAG实战练习集锦"
echo "=========================================="
echo ""

# 创建练习目录
mkdir -p "$PRACTICES_DIR"

# ============================================================
# 练习1: GDB基础
# ============================================================
cat > "$PRACTICES_DIR/practice_01_gdb.sh" << 'EOF'
#!/bin/bash
# GDB基础练习

echo "=== GDB基础练习 ==="
echo ""

# 创建崩溃程序
cat > crash_demo.cpp << 'CPP'
#include <iostream>
#include <string>

void crash_function() {
    int* ptr = nullptr;
    *ptr = 42;  // 崩溃！
}

int main() {
    std::cout << "Before crash" << std::endl;
    crash_function();
    std::cout << "After crash (never reached)" << std::endl;
    return 0;
}
CPP

# 编译
echo "编译程序..."
g++ -g -O0 crash_demo.cpp -o crash_demo

# 运行（会崩溃）
echo "运行程序（会崩溃）..."
ulimit -c unlimited
./crash_demo || true

# 使用GDB分析
echo ""
echo "使用GDB分析Core Dump:"
echo ""
gdb -batch -q crash_demo core* 2>/dev/null << 'GDB'
bt
info registers
quit
GDB

echo ""
echo "练习任务:"
echo "1. 手动运行: gdb crash_demo core*"
echo "2. 查看堆栈: (gdb) bt"
echo "3. 查看局部变量: (gdb) info locals"
echo "4. 查看寄存器: (gdb) info registers"
echo "5. 查看周围代码: (gdb) list"

# 清理
rm -f crash_demo crash_demo.cpp core*
EOF

chmod +x "$PRACTICES_DIR/practice_01_gdb.sh"

# ============================================================
# 练习2: 内存泄漏检测
# ============================================================
cat > "$PRACTICES_DIR/practice_02_leak.sh" << 'EOF'
#!/bin/bash
# 内存泄漏检测练习

echo "=== 内存泄漏检测练习 ==="
echo ""

# 创建泄漏程序
cat > leak_demo.cpp << 'CPP'
#include <iostream>
#include <vector>

void memory_leak() {
    int* data = new int[1000];
    std::cout << "Allocated 1000 ints" << std::endl;
    // 忘记 delete[] data
}

void no_leak() {
    int* data = new int[1000];
    std::cout << "Allocated 1000 ints" << std::endl;
    delete[] data;
}

int main() {
    for (int i = 0; i < 100; ++i) {
        memory_leak();
        no_leak();
    }
    return 0;
}
CPP

# 编译
echo "编译程序..."
g++ -g -O0 leak_demo.cpp -o leak_demo

# 使用Valgrind
echo ""
echo "使用Valgrind检测..."
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --log-file=valgrind_leak.log \
         ./leak_demo 2>&1 | tail -20

echo ""
echo "Valgrind报告已保存到 valgrind_leak.log"
echo ""
echo "练习任务:"
echo "1. 查看 valgrind_leak.log"
echo "2. 找到 'definitely lost' 的内存"
echo "3. 修复内存泄漏问题"
echo "4. 重新运行验证"

# 清理
rm -f leak_demo leak_demo.cpp valgrind_leak.log
EOF

chmod +x "$PRACTICES_DIR/practice_02_leak.sh"

# ============================================================
# 练习3: 性能分析
# ============================================================
cat > "$PRACTICES_DIR/practice_03_perf.sh" << 'EOF'
#!/bin/bash
# 性能分析练习

echo "=== 性能分析练习 ==="
echo ""

# 创建性能测试程序
cat > perf_demo.cpp << 'CPP'
#include <iostream>
#include <vector>
#include <algorithm>
#include <random>

// 慢函数：未优化的距离计算
double slow_distance(const double* a, const double* b, size_t dim) {
    double sum = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        double diff = a[i] - b[i];
        sum += std::sqrt(diff * diff);
    }
    return sum;
}

// 快函数：优化的距离计算
double fast_distance(const double* a, const double* b, size_t dim) {
    double sum = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        double diff = a[i] - b[i];
        sum += diff * diff;
    }
    return std::sqrt(sum);
}

int main() {
    const size_t DIM = 128;
    const size_t COUNT = 10000;

    std::vector<double> vec1(DIM), vec2(DIM);
    for (size_t i = 0; i < DIM; ++i) {
        vec1[i] = static_cast<double>(i);
        vec2[i] = static_cast<double>(i * 2);
    }

    // 测试慢函数
    double total1 = 0.0;
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < COUNT; ++i) {
        total1 += slow_distance(vec1.data(), vec2.data(), DIM);
    }
    auto end = std::chrono::high_resolution_clock::now();
    auto duration1 = std::chrono::duration_cast<std::chrono::milliseconds>(end - start);

    std::cout << "Slow function time: " << duration1.count() << " ms" << std::endl;
    std::cout << "Total distance: " << total1 << std::endl;

    // 测试快函数
    double total2 = 0.0;
    start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < COUNT; ++i) {
        total2 += fast_distance(vec1.data(), vec2.data(), DIM);
    }
    end = std::chrono::high_resolution_clock::now();
    auto duration2 = std::chrono::duration_cast<std::chrono::milliseconds>(end - start);

    std::cout << "Fast function time: " << duration2.count() << " ms" << std::endl;
    std::cout << "Total distance: " << total2 << std::endl;
    std::cout << "Speedup: " << (double)duration1.count() / duration2.count() << "x" << std::endl;

    return 0;
}
CPP

# 编译
echo "编译程序..."
g++ -O2 -g perf_demo.cpp -o perf_demo -lpthread

# perf分析
echo ""
echo "使用perf分析..."
perf record -F 99 -g ./perf_demo

echo ""
echo "生成报告..."
perf report --stdio | head -30

echo ""
echo "练习任务:"
echo "1. 查看热点函数: perf report"
echo "2. 生成火焰图:"
echo "   perf script | FlameGraph/stackcollapse-perf.pl > out.folded"
echo "   FlameGraph/flamegraph.pl out.folded > flamegraph.svg"
echo "3. 优化慢函数"
echo "4. 对比优化前后的性能"

# 清理
rm -f perf_demo perf_demo.cpp perf.data out.folded flamegraph.svg
EOF

chmod +x "$PRACTICES_DIR/practice_03_perf.sh"

# ============================================================
# 练习4: CMake构建
# ============================================================
cat > "$PRACTICES_DIR/practice_04_cmake.sh" << 'EOF'
#!/bin/bash
# CMake构建练习

echo "=== CMake构建练习 ==="
echo ""

mkdir -p cmake_practice
cd cmake_practice

# 创建项目结构
mkdir -p src include

# 创建头文件
cat > include/math.hpp << 'CPP'
#pragma once

double add(double a, double b);
double multiply(double a, double b);
CPP

# 创建源文件
cat > src/math.cpp << 'CPP'
#include "math.hpp"

double add(double a, double b) {
    return a + b;
}

double multiply(double a, double b) {
    return a * b;
}
CPP

# 创建main
cat > src/main.cpp << 'CPP'
#include <iostream>
#include "math.hpp"

int main() {
    std::cout << "3 + 4 = " << add(3, 4) << std::endl;
    std::cout << "3 * 4 = " << multiply(3, 4) << std::endl;
    return 0;
}
CPP

# 创建CMakeLists.txt
cat > CMakeLists.txt << 'CMAKE'
cmake_minimum_required(VERSION 3.16)
project(MathPractice VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

add_library(mathlib STATIC src/math.cpp)
target_include_directories(mathlib PUBLIC include)

add_executable(mathapp src/main.cpp)
target_link_libraries(mathapp PRIVATE mathlib)

enable_testing()
add_subdirectory(tests OPTIONAL)
CMAKE

# 创建测试目录
mkdir -p tests
cat > tests/test_math.cpp << 'CPP'
#include <cassert>
#include "../include/math.hpp"

int main() {
    assert(add(2, 3) == 5);
    assert(multiply(2, 3) == 6);
    return 0;
}
CMAKE

cat > tests/CMakeLists.txt << 'CMAKE'
add_executable(test_math test_math.cpp)
target_link_libraries(test_math PRIVATE mathlib)
add_test(NAME test_math COMMAND test_math)
CMAKE

# 构建项目
echo ""
echo "构建项目..."
mkdir -p build
cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
make

# 运行
echo ""
echo "运行程序..."
./mathapp

# 运行测试
echo ""
echo "运行测试..."
ctest --output-on-failure || echo "测试目录不存在，跳过"

echo ""
echo "练习任务:"
echo "1. 修改CMakeLists.txt，添加警告选项"
echo "2. 添加安装规则"
echo "3. 尝试不同的构建类型（Debug/Release)"
echo "4. 添加自定义目标（format, analyze等）"

# 清理
cd ..
rm -rf cmake_practice
EOF

chmod +x "$PRACTICES_DIR/practice_04_cmake.sh"

# ============================================================
# 主菜单
# ============================================================
cat > "$PRACTICES_DIR/run_practices.sh" << 'EOF'
#!/bin/bash
# 运行所有练习的主菜单

echo "=========================================="
echo "SPTAG实战练习集锦"
echo "=========================================="
echo ""
echo "选择练习:"
echo "  1) GDB调试基础"
echo "  2) 内存泄漏检测"
echo "  3) 性能分析"
echo "  4) CMake构建"
echo "  5) 运行所有练习"
echo "  q) 退出"
echo ""

read -p "请选择 (1-5或q): " choice

case $choice in
    1)
        bash "$(dirname "$0")/practice_01_gdb.sh"
        ;;
    2)
        bash "$(dirname "$0")/practice_02_leak.sh"
        ;;
    3)
        bash "$(dirname "$0")/practice_03_perf.sh"
        ;;
    4)
        bash "$(dirname "$0")/practice_04_cmake.sh"
        ;;
    5)
        echo "运行所有练习..."
        bash "$(dirname "$0")/practice_01_gdb.sh"
        bash "$(dirname "$0")/practice_02_leak.sh"
        bash "$(dirname "$0")/practice_03_perf.sh"
        bash "$(dirname "$0")/practice_04_cmake.sh"
        ;;
    q|Q)
        echo "退出"
        ;;
    *)
        echo "无效选择"
        exit 1
        ;;
esac
EOF

chmod +x "$PRACTICES_DIR/run_practices.sh"

echo ""
echo "=========================================="
echo "练习脚本已创建在: $PRACTICES_DIR"
echo ""
echo "运行主菜单:"
echo "  bash $PRACTICES_DIR/run_practices.sh"
echo ""
echo "或单独运行某个练习:"
echo "  bash $PRACTICES_DIR/practice_01_gdb.sh"
echo "  bash $PRACTICES_DIR/practice_02_leak.sh"
echo "  bash $PRACTICES_DIR/practice_03_perf.sh"
echo "  bash $PRACTICES_DIR/practice_04_cmake.sh"
echo "=========================================="

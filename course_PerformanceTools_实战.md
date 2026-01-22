# 性能分析工具实战指南

## 课程目标

通过本课程，你将：
1. 掌握Linux性能分析工具链
2. 学习识别性能瓶颈的方法
3. 理解CPU、内存、I/O性能指标
4. 实战：优化SPTAG搜索性能

## 一、perf工具详解

### 1.1 perf基础使用

```bash
#!/bin/bash
# perf_basics.sh

echo "Performance Analysis with perf"
echo "==============================="
echo ""

# 创建测试程序
cat > perf_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <cmath>
#include <random>
#include <chrono>

// CPU密集型任务
void cpu_intensive(int iterations) {
    double result = 0.0;
    for (int i = 0; i < iterations; ++i) {
        result += std::sqrt(i) * std::sin(i);
    }
}

// 内存密集型任务
void memory_intensive(size_t size) {
    std::vector<int> data(size);
    for (size_t i = 0; i < size; ++i) {
        data[i] = static_cast<int>(i);
    }

    long long sum = 0;
    for (size_t i = 0; i < size; i += 16) {  // 跳跃访问
        sum += data[i];
    }
}

// 分支预测测试
bool branch_test(int x) {
    if (x % 2 == 0) {
        return true;
    } else {
        return false;
    }
}

void branch_prediction_test(int iterations) {
    int count = 0;
    for (int i = 0; i < iterations; ++i) {
        if (branch_test(i)) {
            count++;
        }
    }
}

// Cache miss测试
void cache_miss_test() {
    const size_t SIZE = 1024 * 1024;  // 4MB
    std::vector<int> data(SIZE);

    // 顺序访问（cache friendly）
    auto start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < SIZE; ++i) {
        data[i] *= 2;
    }
    auto end = std::chrono::high_resolution_clock::now();
    auto sequential = std::chrono::duration_cast<std::chrono::microseconds>(end - start);

    // 随机访问（cache unfriendly）
    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_int_distribution<size_t> dist(0, SIZE - 1);

    start = std::chrono::high_resolution_clock::now();
    for (size_t i = 0; i < SIZE; ++i) {
        data[dist(gen)] *= 2;
    }
    end = std::chrono::high_resolution_clock::now();
    auto random = std::chrono::duration_cast<std::chrono::microseconds>(end - start);

    std::cout << "Sequential access: " << sequential.count() << " us\n";
    std::cout << "Random access: " << random.count() << " us\n";
}

int main() {
    const int ITERATIONS = 10000000;

    std::cout << "CPU intensive test...\n";
    cpu_intensive(ITERATIONS);

    std::cout << "Memory intensive test...\n";
    memory_intensive(1024 * 1024);

    std::cout << "Branch prediction test...\n";
    branch_prediction_test(ITERATIONS);

    std::cout << "Cache miss test...\n";
    cache_miss_test();

    return 0;
}
EOF

# 编译
echo "Compiling..."
g++ -O2 -std=c++17 perf_test.cpp -o perf_test

echo ""
echo "=== Test 1: Basic statistics ==="
echo "Command: perf stat ./perf_test"
echo ""
perf stat ./perf_test

/*
预期输出示例:

Performance counter stats for 'perf_test':

  15234.53 msec task-clock                #    1.000 CPUs utilized
        23      context-switches          #    0.002 K/sec
         0      cpu-migrations            #    0.000 K/sec
       876      page-faults               #    0.057 K/sec
 45,234,567,890      cycles                    #    2.970 GHz
 38,456,234,123      instructions              #    0.85  insn per cycle
  7,234,567,890      branches                  #  474.826 M/sec
    234,567,890      branch-misses             #    3.24% of all branches
  2,345,678,901      L1-dcache-loads           #  153.986 M/sec
    123,456,789      L1-dcache-load-misses     #    5.27% of all L1-dcache hits
     45,678,234      LLC-loads                 #    2.998 M/sec
      8,901,234      LLC-load-misses           #   19.50% of all LLC hits

      15.236 +/- 0.045 seconds time elapsed

关键指标说明:
1. task-clock: 实际执行时间
2. cycles: CPU周期数
3. instructions: 指令数
4. IPC (insn per cycle): 每周期指令数（越高越好，>1表示超标量）
5. branches: 分支指令数
6. branch-misses: 分支预测失败率（<5%为好）
7. L1-dcache-load-misses: L1 cache miss率（<5%为好）
8. LLC-load-misses: Last Level Cache miss率（<10%为好）
*/

echo ""
echo "=== Test 2: CPU cycles profiling ==="
echo "Command: perf record -g ./perf_test"
echo ""
perf record -g ./perf_test

echo ""
echo "Generating report..."
perf report --stdio --sort=overhead --percent-limit=5 | head -50

/*
预期输出示例:

# Overhead  Command  Shared Object        Symbol
# ........  .......  ...............  .............................
#
    35.23%  perf_test  perf_test          [.] cpu_intensive
    25.67%  perf_test  perf_test          [.] memory_intensive
    15.42%  perf_test  perf_test          [.] cache_miss_test
    10.23%  perf_test  libc-2.31.so       [.] random
     8.45%  perf_test  perf_test          [.] branch_prediction_test
     3.12%  perf_test  [kernel]           [k] page_fault_handler
     1.88%  perf_test  libc-2.31.so       [.] __printf_chk

解读:
- cpu_intensive占用35%的时间，是热点
- memory_intensive占25%，需要优化内存访问
- cache_miss_test占15%，说明cache miss严重
*/

echo ""
echo "=== Test 3: Cache analysis ==="
echo "Command: perf stat -e cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses ./perf_test"
echo ""
perf stat -e cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses ./perf_test

/*
预期输出示例:

 4,567,890,123      cache-references              #  299.876 M/sec
   234,567,890      cache-misses                 #    5.14% of all cache references
 2,345,678,901      L1-dcache-loads              #  153.986 M/sec
   123,456,789      L1-dcache-load-misses        #    5.27% of all L1-dcache hits

分析:
- 总体cache miss率: 5.14% (正常范围)
- L1 dcache miss率: 5.27% (可接受)

优化方向:
1. 改善数据局部性
2. 使用结构体数组的数组（SoA）代替数组结构体（AoS）
3. 预取数据
*/

echo ""
echo "=== Test 4: Branch prediction ==="
echo "Command: perf stat -e branches,branch-misses ./perf_test"
echo ""
perf stat -e branches,branch-misses ./perf_test

/*
预期输出示例:

 7,234,567,890      branches                  #  474.826 M/sec
   234,567,890      branch-misses             #    3.24% of all branches

分析:
- 分支预测失败率: 3.24% (良好，<5%为正常)
- 如果>10%，说明分支预测不好

优化方向:
1. 使用likely/unlikely宏
2. 重新组织条件判断
3. 使用查表法替代复杂分支
4. 使用无分支代码（位操作）
*/

# 清理
rm -f perf_test perf.data*
```

### 1.2 perf高级技巧

```bash
#!/bin/bash
# perf_advanced.sh

echo "Advanced perf Techniques"
echo "========================="
echo ""

# 创建更复杂的测试程序
cat > perf_advanced.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <algorithm>
#include <random>

// 示例: 距离计算（SPTAG核心场景）
struct Point {
    float x, y, z;

    float distance_to(const Point& other) const {
        float dx = x - other.x;
        float dy = y - other.y;
        float dz = z - other.z;
        return std::sqrt(dx*dx + dy*dy + dz*dz);
    }
};

void find_nearest_naive(const Point* query,
                        const Point* points,
                        size_t count,
                        size_t& nearest_idx) {
    float min_dist = std::numeric_limits<float>::max();
    nearest_idx = 0;

    for (size_t i = 0; i < count; ++i) {
        float dist = query->distance_to(points[i]);
        if (dist < min_dist) {
            min_dist = dist;
            nearest_idx = i;
        }
    }
}

// 优化版本: 预取
void find_nearest_prefetch(const Point* query,
                          const Point* points,
                          size_t count,
                          size_t& nearest_idx) {
    float min_dist = std::numeric_limits<float>::max();
    nearest_idx = 0;

    const size_t PREFETCH_DISTANCE = 16;

    for (size_t i = 0; i < count; ++i) {
        // 预取未来的数据
        if (i + PREFETCH_DISTANCE < count) {
            __builtin_prefetch(&points[i + PREFETCH_DISTANCE], 0, 3);
        }

        float dist = query->distance_to(points[i]);
        if (dist < min_dist) {
            min_dist = dist;
            nearest_idx = i;
        }
    }
}

// 优化版本: 展开循环
void find_nearest_unrolled(const Point* query,
                          const Point* points,
                          size_t count,
                          size_t& nearest_idx) {
    float min_dist = std::numeric_limits<float>::max();
    nearest_idx = 0;

    size_t i = 0;
    // 8路展开
    for (; i + 8 <= count; i += 8) {
        float dists[8];
        for (size_t j = 0; j < 8; ++j) {
            dists[j] = query->distance_to(points[i + j]);
        }

        for (size_t j = 0; j < 8; ++j) {
            if (dists[j] < min_dist) {
                min_dist = dists[j];
                nearest_idx = i + j;
            }
        }
    }

    // 处理剩余
    for (; i < count; ++i) {
        float dist = query->distance_to(points[i]);
        if (dist < min_dist) {
            min_dist = dist;
            nearest_idx = i;
        }
    }
}

int main() {
    const size_t COUNT = 100000;
    std::vector<Point> points(COUNT);

    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_real_distribution<float> dist(0.0f, 100.0f);

    for (auto& p : points) {
        p.x = dist(gen);
        p.y = dist(gen);
        p.z = dist(gen);
    }

    Point query{50.0f, 50.0f, 50.0f};

    const int ITERATIONS = 100;

    volatile size_t result;
    for (int i = 0; i < ITERATIONS; ++i) {
        find_nearest_naive(&query, points.data(), COUNT, result);
    }

    return 0;
}
EOF

echo "=== Flame Graph Generation ==="
echo ""

# 编译
g++ -O2 -g -std=c++17 perf_advanced.cpp -o perf_advanced

# 记录性能数据
echo "Recording performance data..."
perf record -F 99 -g -- perf_advanced > /dev/null 2>&1

# 生成折叠的调用栈
echo "Generating folded stacks..."
perf script | StackCollapse- perf-urgent.pl > out.perf-folded 2>/dev/null || \
    perf script | ./FlameGraph/stackcollapse-perf.pl > out.perf-folded

# 生成火焰图
if [ -f "FlameGraph/flamegraph.pl" ]; then
    ./FlameGraph/flamegraph.pl out.perf-folded > flamegraph.svg
    echo "Flame graph generated: flamegraph.svg"
    echo "Open in browser to view"
else
    echo "FlameGraph not found. Installing..."
    git clone https://github.com/brendangregg/FlameGraph.git
    ./FlameGraph/flamegraph.pl out.perf-folded > flamegraph.svg
    echo "Flame graph generated: flamegraph.svg"
fi

# 热点分析
echo ""
echo "=== Hotspot Analysis ==="
perf report --stdio --sort=overhead --percent-limit=1 | head -30

/*
火焰图解读:
- 横轴: 样本数量（越宽占用时间越多）
- 纵轴: 调用栈深度
- 颜色: 随机（用于区分不同函数）
- 点击: 可以交互查看详细信息

使用方法:
1. 用浏览器打开flamegraph.svg
2. 找最宽的栈（热点）
3. 优化这些函数
*/

echo ""
echo "=== Annotate Source Code ==="
echo "Showing perf annotate for hotspot functions..."
perf annotate --stdio | head -100

/*
perf annotate输出示例:
  Percent |      Source code & Disassembly of perf_advanced
---------------------------------------------------------------
         :
         :      void find_nearest_naive(const Point* query,
         :                                const Point* points,
         :                                size_t count,
         :                                size_t& nearest_idx) {
    8.54   :      float min_dist = std::numeric_limits<float>::max();
         :      nearest_idx = 0;
         :
         :      for (size_t i = 0; i < count; ++i) {
   15.23  :          float dist = query->distance_to(points[i]);
    7.89  :          if (dist < min_dist) {
    3.45  :              min_dist = dist;
    2.34  :              nearest_idx = i;
         :          }
         :      }
         :  }

解读:
- 每行前面的百分比表示该行占用的时间
- 15.23%的时间花在distance_to调用上
- 说明distance_to是热点，需要优化

优化建议:
1. 内联distance_to
2. 使用SIMD
3. 减少函数调用开销
*/

# 清理
rm -f perf_advanced perf.data out.perf-folded flamegraph.svg
```

## 二、valgrind工具集

### 2.1 memcheck - 内存错误检测

```bash
#!/bin/bash
# valgrind_memcheck.sh

echo "Valgrind Memcheck - Memory Error Detection"
echo "=========================================="
echo ""

cat > memcheck_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <cstring>

// 错误1: 内存泄漏
void memory_leak() {
    int* data = new int[100];
    // 忘记 delete[] data
}

// 错误2: 数组越界
void array_out_of_bounds() {
    int data[10];
    data[10] = 42;  // 越界访问
}

// 错误3: 使用未初始化内存
void uninitialized_memory() {
    int data[10];
    // 未初始化
    if (data[5] > 100) {  // 未定义行为
        std::cout << "Uninitialized" << std::endl;
    }
}

// 错误4: 野指针
void wild_pointer() {
    int* ptr = nullptr;
    delete ptr;  // 删除null指针（undefined）
    ptr = new int;
    delete ptr;
    *ptr = 42;  // 使用已删除的指针
}

// 错误5: 内存重复释放
void double_free() {
    int* ptr = new int(42);
    delete ptr;
    delete ptr;  // 重复释放
}

// 正确示例
void correct_usage() {
    std::vector<int> data(100);
    for (size_t i = 0; i < data.size(); ++i) {
        data[i] = static_cast<int>(i);
    }
}

int main() {
    std::cout << "Testing memory errors...\n";

    // 注释掉某些测试以继续执行
    // memory_leak();
    // array_out_of_bounds();
    // uninitialized_memory();
    // wild_pointer();
    // double_free();

    correct_usage();

    return 0;
}
EOF

echo "Compiling with debug symbols..."
g++ -g -O0 -std=c++17 memcheck_test.cpp -o memcheck_test

echo ""
echo "=== Running valgrind memcheck ==="
echo "Command: valgrind --leak-check=full --show-leak-kinds=all ./memcheck_test"
echo ""

valgrind --leak-check=full \
         --show-leak-kinds=all \
         --track-origins=yes \
         --verbose \
         --log-file=valgrind-output.txt \
         ./memcheck_test

echo ""
echo "Valgrind output:"
cat valgrind-output.txt | head -100

/*
预期输出示例:

==12345== Memcheck, a memory error detector
==12345== Copyright (C) 2002-2017, and GNU GPL'd, by Julian Seward et al.
==12345== Using Valgrind-3.15.0 and LibVEX; rerun with -h for copyright info
==12345== Command: ./memcheck_test
==12345==
Testing memory errors...
==12345==
==12345== Invalid write of size 4
==12345==    at 0x4011E2: array_out_of_bounds() (memcheck_test.cpp:14)
==12345==    by 0x401291: main (memcheck_test.cpp:44)
==12345==  Address 0x5205068 is 0 bytes after a block of size 40 alloc'd
==12345==    at 0x483BE63: operator new(unsigned long) (vg_replace_malloc.c:342)
==12345==    by 0x4011D3: array_out_of_bounds() (memcheck_test.cpp:12)
==12345==    by 0x401291: main (memcheck_test.cpp:44)
==12345==
==12345== Conditional jump or move depends on uninitialised value(s)
==12345==    at 0x40120B: uninitialized_memory() (memcheck_test.cpp:20)
==12345==    by 0x40129A: main (memcheck_test.cpp:45)
==12345==  Uninitialised value was created by a stack allocation
==12345==    at 0x4011F6: uninitialized_memory() (memcheck_test.cpp:17)
==12345==
==12345== Invalid free() / delete / delete[] / realloc()
==12345==    at 0x483CA3F: operator delete(void*) (vg_replace_malloc.c:586)
==12345==    by 0x401245: wild_pointer() (memcheck_test.cpp:32)
==12345==    by 0x40129D: main (memcheck_test.cpp:46)
==12345==  Address 0x0 is not stack'd, malloc'd or (recently) freed
==12345==
==12345== Invalid free() / delete / delete[] / realloc()
==12345==    at 0x483CA3F: operator delete(void*) (vg_replace_malloc.c:586)
==12345==    by 0x401260: double_free() (memcheck_test.cpp:38)
==12345==    by 0x4012A0: main (memcheck_test.cpp:47)
==12345==  Address 0x4d2f050 is 0 bytes inside a block of size 4 free'd
==12345==    at 0x483CA3F: operator delete(void*) (vg_replace_malloc.c:586)
==12345==    by 0x40125C: double_free() (memcheck_test.cpp:37)
==12345==    by 0x4012A0: main (memcheck_test.cpp:47)
==12345==  Block was alloc'd at
==12345==    at 0x483BE63: operator new(unsigned long) (vg_replace_malloc.c:342)
==12345==    by 0x401255: double_free() (memcheck_test.cpp:36)
==12345==    by 0x4012A0: main (memcheck_test.cpp:47)
==12345==
==12345==
==12345== HEAP SUMMARY:
==12345==     in use at exit: 400 bytes in 1 blocks
==12345==   total heap usage: 2 allocs, 2 frees, 1,424 bytes allocated
==12345==
==12345== 400 bytes in 1 blocks are definitely lost in loss record 1 of 1
==12345==    at 0x483BE63: operator new(unsigned long) (vg_replace_malloc.c:342)
==12345==    by 0x4011C6: memory_leak() (memcheck_test.cpp:7)
==12345==    by 0x401288: main (memcheck_test.cpp:43)
==12345==
==12345== LEAK SUMMARY:
==12345==    definitely lost: 400 bytes in 1 blocks
==12345==    indirectly lost: 0 bytes in 0 blocks
==12345==      possibly lost: 0 bytes in 0 blocks
==12345==    still reachable: 0 bytes in 0 blocks
==12345==         suppressed: 0 bytes in 0 blocks
==12345==
==12345== For lists of detected and suppressed errors, rerun with: -s
==12345== ERROR SUMMARY: 5 errors from 5 contexts (suppressed: 0 from 0)

常见错误类型:
1. Invalid write: 数组越界
2. Conditional jump depends on uninitialised value: 未初始化内存
3. Invalid free: 野指针或重复释放
4. definitely lost: 内存泄漏

使用建议:
- 开发阶段: 定期运行valgrind
- CI/CD: 集成到测试流程
- 性能影响: 程序慢10-100倍，仅用于调试
*/

# 清理
rm -f memcheck_test valgrind-output.txt
```

### 2.2 cachegrind - cache性能分析

```bash
#!/bin/bash
# valgrind_cachegrind.sh

echo "Valgrind Cachegrind - Cache Performance"
echo "======================================="
echo ""

cat > cachegrind_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <algorithm>

// Cache友好: 顺序访问
void cache_friendly_access(int* data, size_t size) {
    for (size_t i = 0; i < size; ++i) {
        data[i] *= 2;
    }
}

// Cache不友好: 跳跃访问
void cache_unfriendly_access(int* data, size_t size, size_t stride) {
    for (size_t i = 0; i < size; i += stride) {
        data[i] *= 2;
    }
}

// 结构体数组（AoS）vs 数组结构体（SoA）
struct PointAoS {
    float x, y, z;
};

struct PointSoA {
    std::vector<float> x, y, z;
    PointSoA(size_t n) : x(n), y(n), z(n) {}
};

void test_aos(const std::vector<PointAoS>& points) {
    float sum = 0;
    for (const auto& p : points) {
        sum += p.x + p.y + p.z;  // 可能cache miss
    }
}

void test_soa(const PointSoA& points) {
    float sum = 0;
    for (size_t i = 0; i < points.x.size(); ++i) {
        sum += points.x[i] + points.y[i] + points.z[i];  // cache友好
    }
}

int main() {
    const size_t SIZE = 1024 * 1024;  // 4MB
    std::vector<int> data(SIZE);

    // 测试cache友好访问
    cache_friendly_access(data.data(), SIZE);

    // 测试cache不友好访问
    cache_unfriendly_access(data.data(), SIZE, 64);

    // 测试AoS vs SoA
    std::vector<PointAoS> aos_points(SIZE);
    for (size_t i = 0; i < SIZE; ++i) {
        aos_points[i] = {1.0f, 2.0f, 3.0f};
    }

    PointSoA soa_points(SIZE);
    test_aos(aos_points);
    test_soa(soa_points);

    return 0;
}
EOF

echo "Compiling..."
g++ -O2 -g -std=c++17 cachegrind_test.cpp -o cachegrind_test

echo ""
echo "=== Running cachegrind ==="
valgrind --tool=cachegrind \
         --cache-sim=yes \
         --branch-sim=yes \
         ./cachegrind_test

echo ""
echo "=== Cachegrind annotation ==="
cg_annotate cachegrind.out.<pid> | head -100

/*
预期输出示例:

==34567== Cachegrind, a cache and branch-prediction profiler
==34567== Copyright (C) 2002-2017, and GNU GPL'd, for...
==34567== Using Valgrind-3.15.0 and LibVEX; rerun with -h for copyright info
==34567== Command: ./cachegrind_test
==34567==
--34567--
--34567-- I   refs:      2,345,678,901
--34567-- I1  misses:       23,456,789 (1.00%)
--34567-- LLi misses:       12,345,678 (0.53%)
--34567-- I1  miss rate:        1.00% (    1.00%   )
--34567-- LLi miss rate:        0.53% (    0.53%   )
--34567--
--34567-- D   refs:      1,234,567,890 (  987,654,321 rd   +   246,913,569 wr)
--34567-- D1  misses:       45,678,901 (  34,567,890 rd   +    11,111,011 wr)
--34567-- LLd misses:       23,456,789 (  18,765,432 rd   +     4,691,357 wr)
--34567-- D1  miss rate:         3.7% (     3.5%   +       4.5%)
--34567-- LLd miss rate:         1.9% (     1.9%   +       1.9%)
--34567--
--34567-- LL misses:       35,802,467 (  31,111,110 rd   +     4,691,357 wr)
--34567-- LL miss rate:          1.5% (     1.6%   +       1.9%)
--34567==
--34567-- Branches:        567,890,123
--34567-- Mispredicts:      12,345,678 ( 2.2%)

指标说明:
I: Instruction cache (指令缓存)
D: Data cache (数据缓存)
I1: L1 instruction cache
D1: L1 data cache
LL: Last Level cache (L3)

关键指标:
- I1 miss rate: < 1% 为好
- D1 miss rate: < 5% 为好
- LL miss rate: < 2% 为好
- Branch mispredict: < 5% 为好

优化建议:
1. AoS → SoA: 减少cache miss
2. 顺序访问: 提高cache命中率
3. 数据对齐: alignas(64)
4. 循环分块: 提高局部性
*/

echo ""
echo "=== Comparing AoS vs SoA ==="

# 测试AoS
echo "Testing AoS..."
valgrind --tool=cachegrind --branch-sim=yes ./cachegrind_test 2>&1 | \
    grep "D1  miss rate" | tail -1

# 测试SoA（需要修改程序分别测试）

/*
AoS vs SoA性能对比:

AoS (Array of Structures):
struct Point { float x, y, z; };
std::vector<Point> points;

访问模式:
- points[i].x
- points[i].y
- points[i].z

Cache行为:
- 每次访问可能cache miss
- 访问x, y, z可能跨越cache line
- D1 miss率: ~5%

SoA (Structure of Arrays):
struct Points {
    std::vector<float> x, y, z;
};

访问模式:
- points.x[i]
- points.y[i]
- points.z[i]

Cache行为:
- 顺序访问，cache命中率高
- 向量化友好（SIMD）
- D1 miss率: ~2%

推荐:
- 计算密集: SoA
- 内存受限: SoA
- 代码简洁: AoS
*/

# 清理
rm -f cachegrind_test cachegrind.out.*
```

## 三、火焰图与可视化

### 3.1 火焰图生成完整流程

```bash
#!/bin/bash
# flamegraph_setup.sh

echo "Flame Graph Setup and Generation"
echo "================================="
echo ""

# 检查依赖
echo "Checking dependencies..."

# 1. perf
if ! command -v perf &> /dev/null; then
    echo "perf not found. Installing..."
    sudo apt-get install -y linux-tools-common linux-tools-generic
fi

# 2. FlameGraph
if [ ! -d "FlameGraph" ]; then
    echo "Cloning FlameGraph..."
    git clone https://github.com/brendangregg/FlameGraph.git
fi

# 创建性能测试程序
cat > flamegraph_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <algorithm>
#include <random>
#include <thread>
#include <chrono>

void compute_intensive(int n) {
    double result = 0;
    for (int i = 0; i < n; ++i) {
        result += std::sqrt(i) * std::sin(i);
    }
}

void memory_access(size_t size) {
    std::vector<int> data(size);
    for (size_t i = 0; i < size; ++i) {
        data[i] = static_cast<int>(i);
    }

    long long sum = 0;
    for (size_t i = 0; i < size; i += 16) {
        sum += data[i];
    }
}

void sort_data(size_t size) {
    std::vector<int> data(size);
    std::random_device rd;
    std::mt19937 gen(rd());
    std::uniform_int_distribution<> dist(1, 1000);

    for (auto& x : data) {
        x = dist(gen);
    }

    std::sort(data.begin(), data.end());
}

void worker_thread(int id) {
    for (int i = 0; i < 10; ++i) {
        compute_intensive(1000000);
        memory_access(1024 * 1024);
    }
}

int main() {
    const int NUM_THREADS = 4;
    std::vector<std::thread> threads;

    for (int i = 0; i < NUM_THREADS; ++i) {
        threads.emplace_back(worker_thread, i);
    }

    for (auto& t : threads) {
        t.join();
    }

    // 主线程也做一些工作
    for (int i = 0; i < 100; ++i) {
        sort_data(10000);
    }

    return 0;
}
EOF

echo ""
echo "Compiling test program..."
g++ -O2 -g -pthread -std=c++17 flamegraph_test.cpp -o flamegraph_test

echo ""
echo "=== Generating Flame Graph ==="
echo ""

# 记录性能数据（60秒）
echo "Recording performance data for 60 seconds..."
perf record -F 99 -a -g -- \
    timeout 60 ./flamegraph_test

# 转换perf数据为折叠格式
echo "Converting perf data..."
perf script | ./FlameGraph/stackcollapse-perf.pl > out.perf-folded

# 生成火焰图
echo "Generating flame graph..."
./FlameGraph/flamegraph.pl out.perf-folded > flamegraph.svg

# 生成反火焰图（用于看off-CPU活动）
./FlameGraph/flamegraph.pl --name="offcpu" --colors=blue out.perf-folded > flamegraph-offcpu.svg

echo ""
echo "Flame graphs generated:"
echo "  - flamegraph.svg (on-CPU activity)"
echo "  - flamegraph-offcpu.svg (off-CPU activity)"
echo ""
echo "Open in browser to view:"
echo "  xdg-open flamegraph.svg"

/*
火焰图使用指南:

1. 识别热点:
   - 找最宽的栈帧
   - 这些是占用时间最多的函数

2. 分析调用栈:
   - 从下往上: 从main()到热点函数
   - 找优化机会

3. 比较前后:
   - 优化前生成火焰图
   - 优化后再生成
   - 对比查看效果

4. 多线程:
   - 查看所有线程的活动
   - 识别线程瓶颈

火焰图颜色说明:
- 随机颜色，仅用于区分
- 不表示热度或类型
- 暖色调版本可用: --colors=java

交互功能:
- 点击: 放大查看
- 搜索: Ctrl+F 搜索函数名
- 悬停: 查看详细信息
*/

# 生成差异火焰图（比较两个版本）
cat > flamegraph_diff.cpp << 'EOF'
// 优化前版本
void compute_slow() {
    double result = 0;
    for (int i = 0; i < 1000000; ++i) {
        result += std::sqrt(i) * std::sin(i);  // 慢
    }
}

// 优化后版本
void compute_fast() {
    double result = 0;
    const int BATCH = 4;
    for (int i = 0; i < 1000000; i += BATCH) {  // 展开循环
        result += std::sqrt(i) * std::sin(i);
        result += std::sqrt(i+1) * std::sin(i+1);
        result += std::sqrt(i+2) * std::sin(i+2);
        result += std::sqrt(i+3) * std::sin(i+3);
    }
}
EOF

echo ""
echo "=== Differential Flame Graph ==="
echo "To compare two versions:"
echo "1. Record before: perf record -g ./version_before"
echo "2. Record after:  perf record -g ./version_after"
echo "3. Generate:"
echo "   perf script -i perf.data.before | stackcollapse-perf.pl > before.folded"
echo "   perf script -i perf.data.after  | stackcollapse-perf.pl > after.folded"
echo "   difffolded.pl before.folded after.folded | flamegraph.pl > diff.svg"

# 清理
rm -f flamegraph_test out.perf-folded
```

## 四、perf + 火焰图实战案例

### 4.1 SPTAG搜索性能分析

```bash
#!/bin/bash
# sptag_performance_analysis.sh

echo "SPTAG Performance Analysis with perf"
echo "====================================="
echo ""

# 假设SPTAG已经编译好
if [ ! -f "Release/sptag_search" ]; then
    echo "SPTAG not found. Please build first."
    exit 1
fi

# 创建测试数据
cat > generate_test_data.py << 'EOF'
import random
import struct

DIM = 128
COUNT = 100000

# 生成随机向量
with open('test_vectors.bin', 'wb') as f:
    for _ in range(COUNT):
        vec = [random.random() for _ in range(DIM)]
        f.write(struct.pack(f'{DIM}f', *vec))

print(f"Generated {COUNT} vectors of dimension {DIM}")
EOF

python3 generate_test_data.py

echo ""
echo "=== Recording SPTAG performance ==="
echo "Running sptag_search with perf..."
echo ""

# 记录性能
perf record -F 99 -g \
    --call-graph dwarf \
    ./Release/sptag_search \
    --index test_index \
    --query test_query.bin \
    --K 10 \
    2>&1 | tee perf_output.log

echo ""
echo "=== Performance Report ==="
perf report --stdio --sort=overhead | head -50

echo ""
echo "=== Generating Flame Graph ==="
perf script | ./FlameGraph/stackcollapse-perf.pl > sptag.folded
./FlameGraph/flamegraph.pl sptag.folded > sptag_flamegraph.svg

echo "Flamegraph saved to sptag_flamegraph.svg"

/*
SPTAG热点分析（示例）:

# Overhead  Command        Symbol
# ........  .......        .............................
#
    35.67%  sptag_search   [.] ComputeDistance
    25.43%  sptag_search   [.] SearchIndex
    15.23%  sptag_search   [.] LoadVector
    10.12%  sptag_search   [.] PriorityQueue::push
     5.67%  sptag_search   [.] std::sqrt
     3.45%  sptag_search   [.] memcpy

优化建议:
1. ComputeDistance占35% → 使用SIMD优化
2. SearchIndex占25% → 优化搜索算法
3. LoadVector占15% → 预取数据
4. sqrt占5% → 使用快速近似sqrt
*/
```

## 五、总结

### 性能分析工具选择指南

```markdown
| 工具              | 用途                | 开销      | 输出          |
|-----------------|-------------------|---------|-------------|
| perf stat       | 整体统计            | 低       | 统计数据      |
| perf record     | 热点分析            | 中       | 火焰图/报告    |
| perf top        | 实时热点            | 低       | 动态热点      |
| valgrind/memcheck | 内存错误           | 高(100x) | 错误报告      |
| valgrind/cachegrind | Cache性能       | 高(50x)  | Cache统计    |
| flamegraph      | 可视化调用栈         | -       | SVG图        |
| strace          | 系统调用跟踪         | 高       | 系统调用日志  |
| ltrace          | 库函数跟踪           | 高       | 库调用日志    |
*/
```

### 典型性能优化流程

```
1. 基准测试
   perf stat ./program
   → 获取整体性能指标

2. 识别热点
   perf record -g ./program
   perf report
   → 找到占用时间最多的函数

3. 深入分析
   perf annotate <function>
   → 查看具体哪一行代码慢

4. 可视化
   生成火焰图
   → 直观查看调用栈

5. Cache分析
   valgrind --tool=cachegrind ./program
   → 检查cache miss率

6. 内存分析
   valgrind --tool=massif ./program
   → 检查内存使用

7. 优化代码
   根据分析结果优化

8. 验证效果
   重新运行perf
   → 对比性能提升
```

---

**课程提醒**: 性能分析是循环过程。测量 → 分析 → 优化 → 验证 → 再测量。不要猜测，要用数据说话。

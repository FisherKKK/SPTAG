# G++编译器优化实战

## 课程目标

通过本课程，你将：
1. 理解GCC优化选项体系
2. 掌握性能调优技巧
3. 学习汇编分析与优化
4. 实战：优化SPTAG核心代码

## 一、GCC优化等级

### 1.1 优化等级详解

```bash
# -O0: 无优化（默认）
g++ -O0 -S -o-O0.s test.cpp
/*
特点:
1. 编译速度最快
2. 调试体验最好（变量映射准确）
3. 代码未优化，性能最差
4. 每条语句都生成对应的汇编

适用场景:
- 开发调试阶段
- 使用asan/tsan等sanitizer
*/
```

```bash
# -O1: 基础优化
g++ -O1 -S -o-O1.s test.cpp
/*
优化内容:
1. -fauto-inc-dec: 递增/递减优化
2. -fcrossjumping: 交叉跳转
3. -fmerge-constants: 常量合并
4. -fthread-jumps: 线程跳转
5. -fdefer-pop: 延迟pop操作

性能提升: 约30-50%
编译时间: 约增加20%
*/
```

```bash
# -O2: 推荐优化（生产环境）
g++ -O2 -S -o-O2.s test.cpp
/*
在-O1基础上增加:
1. -falign-functions: 函数对齐
2. -falign-loops: 循环对齐
3. -falign-jumps: 跳转对齐
4. -fcaller-saves: 调用者保存
5. -fcse-follow-jumps: 跳转后的公共子表达式消除
6. -fcrossjumping: 跨基本块合并
7. -fdelete-null-pointer-checks: 删除空指针检查
8. -fdevirtualize: 去虚拟化
9. -fexpensive-optimizations: 昂贵的优化
10. -fgcse: 全局公共子表达式消除
11. -finline-functions: 函数内联
12. -fipa-sra: 标量替换聚合
13. -foptimize-sibling-calls: 尾调用优化
14. -fpartial-inlining: 部分内联
15. -fpeephole2: 孔优化
16. -freorder-blocks: 块重排
17. -freorder-functions: 函数重排
18. -frerun-cse-after-loop: 循环后重跑CSE
19. -fsched-interblock: 跨块调度
20. -fsched-spec: 投机调度
21. -fschedule-insns: 指令调度

性能提升: 约50-100%
编译时间: 约增加50-60%
内存占用: 约增加30-40%

适用场景:
- 生产环境默认选择
- 性能与编译时间的平衡
*/
```

```bash
# -O3: 激进优化
g++ -O3 -S -o-O3.s test.cpp
/*
在-O2基础上增加:
1. -fgcse-after-reload: 重载后GCSE
2. -finline-functions: 更激进的内联
3. -fipa-cp-clone: 克隆以实现常量传播
4. -fvect-cost-model: 向量化成本模型
5. -ftree-loop-vectorize: 循环向量化
6. -ftree-loop-distribution: 循环分布
7. -ftree-loop-distribute-patterns: 循环模式分布
8. -ftree-slp-vectorize: SLP向量化
9. -funswitch-loops: 循环条件切换
10. -fvect-cost-model=very-cheap: 向量化成本模型

性能提升: 约60-120% (相比-O0)
编译时间: 约增加100-150%
内存占用: 约增加50-100%

适用场景:
- 对性能极其敏感的代码
- 可接受更长的编译时间
- 非热路径代码不推荐

风险:
1. 代码体积增大
2. 指令缓存miss可能增加
3. 某些场景性能反而下降
*/
```

```bash
# -Os: 优化代码大小
g++ -Os -S -o-Os.s test.cpp
/*
优化目标: 最小化代码大小

在-O2基础上禁用:
1. 取消对齐优化
2. 减少内联
3. 减少循环展开

启用:
1. -finline-functions-called-once: 只调用一次的函数内联
2. -fomit-frame-pointer: 省略帧指针

效果:
1. 代码大小减少30-50%
2. 性能比-O2略差(10-20%)
3. 适合嵌入式、边缘计算

适用场景:
- 内存受限环境
- 缓存小的系统
- I-Cache受限的场景
*/
```

```bash
# -Og: 调试优化（GCC 4.8+）
g++ -Og -S -o-Og.s test.cpp
/*
优化目标: 优化但保持可调试性

特点:
1. 禁用破坏调试信息的优化
2. 保持变量生命周期
3. 优化循环但保持结构
4. 适合日常开发

性能: 约-O1水平
调试体验: 接近-O0

适用场景:
- 日常开发
- 需要一定性能但保持调试
*/
```

### 1.2 优化等级选择策略

```cpp
// test_optimization_levels.cpp

#include <iostream>
#include <vector>
#include <chrono>

// 计算密集型函数
double compute_sum(const std::vector<double>& data) {
    double sum = 0.0;
    for (size_t i = 0; i < data.size(); ++i) {
        sum += data[i] * data[i];
    }
    return sum;
}

int main() {
    std::vector<double> data(1000000);
    for (size_t i = 0; i < data.size(); ++i) {
        data[i] = static_cast<double>(i);
    }

    auto start = std::chrono::high_resolution_clock::now();
    double result = compute_sum(data);
    auto end = std::chrono::high_resolution_clock::now();

    auto duration = std::chrono::duration_cast<std::chrono::microseconds>(end - start);

    std::cout << "Result: " << result << std::endl;
    std::cout << "Time: " << duration.count() << " us" << std::endl;

    return 0;
}
```

```bash
# 编译并测试不同优化等级
#!/bin/bash
# benchmark_levels.sh

echo "Optimization Level Benchmark"

for level in O0 O1 O2 O3 Os Og; do
    echo "=== -$level ==="
    g++ -${level} -std=c++17 test_optimization_levels.cpp -o test_${level}

    # 运行5次取平均
    total=0
    for i in {1..5}; do
        time=$(./test_${level} | grep "Time:" | awk '{print $2}')
        total=$((total + time))
    done
    avg=$((total / 5))
    echo "Average time: ${avg} us"

    # 查看二进制大小
    size=$(ls -lh test_${level} | awk '{print $5}')
    echo "Binary size: ${size}"
    echo ""
done

# 预期输出（示例）
# === -O0 ===
# Average time: 45000 us
# Binary size: 45K
#
# === -O1 ===
# Average time: 28000 us
# Binary size: 38K
#
# === -O2 ===
# Average time: 15000 us
# Binary size: 40K
#
# === -O3 ===
# Average time: 13500 us
# Binary size: 52K
#
# === -Os ===
# Average time: 18000 us
# Binary size: 32K
#
# === -Og ===
# Average time: 26000 us
# Binary size: 36K
```

## 二、特定优化选项

### 2.1 函数内联优化

```cpp
// inline_example.cpp

// 小函数适合内联
inline int add(int a, int b) {
    return a + b;
}

// 虚函数通常不适合内联
class Base {
public:
    virtual void process() = 0;
};

// 热路径上的函数适合内联
inline double distance(const double* a, const double* b, size_t dim) {
    double sum = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        double diff = a[i] - b[i];
        sum += diff * diff;
    }
    return std::sqrt(sum);
}
```

```bash
# 内联相关选项

# -finline-functions: 自动内联小函数
g++ -O2 -finline-functions example.cpp

# -finline-limit=N: 设置内联限制（GCC 4.x）
# 默认值: 600
g++ -O2 -finline-limit=1000 example.cpp  # 更激进的内联

# -fno-inline: 禁止内联
g++ -O2 -fno-inline example.cpp

# --param inline-unit-growth=500: 控制内联后的代码增长
g++ -O2 --param inline-unit-growth=500 example.cpp

# -fno-early-inlining: 禁用早期内联（利于后续优化）
g++ -O2 -fno-early-inlining example.cpp

/*
内联决策因素:
1. 函数大小（指令数）
2. 调用次数（热路径）
3. 代码增长率
4. 是否有副作用

显式控制:
1. inline: 提示编译器内联
2. __attribute__((always_inline)): 强制内联
3. __attribute__((noinline)): 禁止内联
*/
```

```cpp
// 强制内联示例
namespace SPTAG {
    // 距离计算：热路径，强制内联
    __attribute__((always_inline))
    inline float ComputeL2Distance(const float* p1, const float* p2, size_t dim) {
        float sum = 0.0f;
        for (size_t i = 0; i < dim; ++i) {
            float diff = p1[i] - p2[i];
            sum += diff * diff;
        }
        return sum;
    }

    // 调试函数：禁止内联
    __attribute__((noinline))
    void DebugLog(const char* msg) {
        std::cerr << "[DEBUG] " << msg << std::endl;
    }

    // 复杂函数：让编译器决定
    void BuildIndex(VectorSet& vectors, size_t sampleSize) {
        // 复杂逻辑...
    }
}
```

### 2.2 循环优化

```cpp
// loop_optimization.cpp

// 示例1: 循环展开
void vector_add(float* dst, const float* src1, const float* src2, size_t n) {
    // 编译器会自动展开为4路或8路
    for (size_t i = 0; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// 手动展开（必要时）
void vector_add_unrolled(float* dst, const float* src1, const float* src2, size_t n) {
    size_t i = 0;
    // 8路展开
    for (; i + 8 <= n; i += 8) {
        dst[i] = src1[i] + src2[i];
        dst[i+1] = src1[i+1] + src2[i+1];
        dst[i+2] = src1[i+2] + src2[i+2];
        dst[i+3] = src1[i+3] + src2[i+3];
        dst[i+4] = src1[i+4] + src2[i+4];
        dst[i+5] = src1[i+5] + src2[i+5];
        dst[i+6] = src1[i+6] + src2[i+6];
        dst[i+7] = src1[i+7] + src2[i+7];
    }
    // 处理剩余元素
    for (; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}
```

```bash
# 循环优化选项

# -funroll-loops: 循环展开
g++ -O3 -funroll-loops loop_example.cpp

# -fprefetch-loop-arrays: 数组预取
g++ -O3 -fprefetch-loop-arrays loop_example.cpp

# -ffast-math: 快速浮点运算（可能降低精度）
g++ -O3 -ffast-math loop_example.cpp

# -fno-strict-aliasing: 禁用严格别名（利于某些指针操作）
g++ -O2 -fno-strict-aliasing pointer_example.cpp

# -funsafe-math-optimizations: 不安全的数学优化
g++ -O3 -funsafe-math-optimizations -ffast-math math_example.cpp

/*
循环优化技术:
1. 循环展开: 减少分支开销
2. 循环不变代码外提
3. 循环交换: 优化cache访问
4. 循环融合: 减少遍历次数
5. 循环分块: 提高cache局部性
6. 软件预取: 隐藏内存延迟
*/
```

```cpp
// 高级循环优化示例

// 1. 循环交换
void matrix_multiply_naive(double* C, const double* A, const double* B, size_t N) {
    for (size_t i = 0; i < N; ++i) {
        for (size_t j = 0; j < N; ++j) {
            for (size_t k = 0; k < N; ++k) {
                C[i * N + j] += A[i * N + k] * B[k * N + j];
            }
        }
    }
}

// 优化后：交换循环顺序以改善cache局部性
void matrix_multiply_optimized(double* C, const double* A, const double* B, size_t N) {
    for (size_t i = 0; i < N; ++i) {
        for (size_t k = 0; k < N; ++k) {
            double temp = A[i * N + k];
            for (size_t j = 0; j < N; ++j) {
                C[i * N + j] += temp * B[k * N + j];
            }
        }
    }
}

// 2. 循环分块（Blocking/Tiling）
void matrix_multiply_blocked(double* C, const double* A, const double* B, size_t N) {
    const size_t BLOCK_SIZE = 32;  // 适合L1 cache

    for (size_t ii = 0; ii < N; ii += BLOCK_SIZE) {
        for (size_t jj = 0; jj < N; jj += BLOCK_SIZE) {
            for (size_t kk = 0; kk < N; kk += BLOCK_SIZE) {
                // 处理一个块
                for (size_t i = ii; i < std::min(ii + BLOCK_SIZE, N); ++i) {
                    for (size_t k = kk; k < std::min(kk + BLOCK_SIZE, N); ++k) {
                        double temp = A[i * N + k];
                        for (size_t j = jj; j < std::min(jj + BLOCK_SIZE, N); ++j) {
                            C[i * N + j] += temp * B[k * N + j];
                        }
                    }
                }
            }
        }
    }
}
```

### 2.3 SIMD优化

```cpp
// simd_example.cpp

#include <immintrin.h>

// 标量版本
void add_arrays_scalar(float* dst, const float* src1, const float* src2, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// SSE手动向量化（128位，4个float）
void add_arrays_sse(float* dst, const float* src1, const float* src2, size_t n) {
    size_t i = 0;
    // 4路SIMD
    for (; i + 4 <= n; i += 4) {
        __m128 a = _mm_loadu_ps(src1 + i);  // 加载4个float
        __m128 b = _mm_loadu_ps(src2 + i);
        __m128 c = _mm_add_ps(a, b);        // 向量加法
        _mm_storeu_ps(dst + i, c);          // 存储4个float
    }
    // 处理剩余元素
    for (; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// AVX2向量化（256位，8个float）
void add_arrays_avx2(float* dst, const float* src1, const float* src2, size_t n) {
    size_t i = 0;
    // 8路SIMD
    for (; i + 8 <= n; i += 8) {
        __m256 a = _mm256_loadu_ps(src1 + i);  // 加载8个float
        __m256 b = _mm256_loadu_ps(src2 + i);
        __m256 c = _mm256_add_ps(a, b);        // 向量加法
        _mm256_storeu_ps(dst + i, c);          // 存储8个float
    }
    // 处理剩余元素
    for (; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// AVX-512向量化（512位，16个float）
#ifdef __AVX512F__
void add_arrays_avx512(float* dst, const float* src1, const float* src2, size_t n) {
    size_t i = 0;
    // 16路SIMD
    for (; i + 16 <= n; i += 16) {
        __m512 a = _mm512_loadu_ps(src1 + i);  // 加载16个float
        __m512 b = _mm512_loadu_ps(src2 + i);
        __m512 c = _mm512_add_ps(a, b);        // 向量加法
        _mm512_storeu_ps(dst + i, c);          // 存储16个float
    }
    // 处理剩余元素
    for (; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}
#endif
```

```bash
# SIMD相关选项

# -march=native: 启用当前CPU的所有SIMD指令
g++ -O3 -march=native simd_example.cpp -o simd_opt

# -mavx2: 启用AVX2
g++ -O3 -mavx2 simd_example.cpp -o simd_avx2

# -mavx512f: 启用AVX-512基础指令集
g++ -O3 -mavx512f simd_example.cpp -o simd_avx512

# -ftree-vectorize: 自动向量化（-O3默认启用）
g++ -O2 -ftree-vectorize simd_example.cpp

# -fno-tree-vectorize: 禁止自动向量化
g++ -O3 -fno-tree-vectorize simd_example.cpp

# -fopt-info-vec: 显示向量化信息
g++ -O3 -march=native -fopt-info-vec simd_example.cpp 2>&1 | grep vect

# -fopt-info-vec-missed: 显示未向量化的原因
g++ -O3 -march=native -fopt-info-vec-missed simd_example.cpp

/*
自动向量化条件:
1. 循环次数已知
2. 无数据依赖
3. 简单的操作
4. 对齐的内存访问（对性能有利）

阻碍向量化的因素:
1. 函数调用
2. 复杂的控制流
3. 指针别名
4. 未知的循环边界
5. 数据依赖（如a[i] = a[i-1] + 1）
*/
```

```cpp
// 辅助编译器向量化的技巧

// 1. 使用restrict关键字消除别名顾虑
void vector_multiply(float* __restrict__ dst,
                     const float* __restrict__ src1,
                     const float* __restrict__ src2,
                     size_t n) {
    for (size_t i = 0; i < n; ++i) {
        dst[i] = src1[i] * src2[i];
    }
}

// 2. 使用OpenMP SIMD指令
#pragma omp simd
void vector_add_omp(float* dst, const float* src1, const float* src2, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// 3. 使用GCC向量扩展
typedef float v8sf __attribute__((vector_size(32)));  // 8个float (256位)

void vector_add_gcc(float* dst, const float* src1, const float* src2, size_t n) {
    size_t i = 0;
    for (; i + 8 <= n; i += 8) {
        v8sf a = *(v8sf*)(src1 + i);
        v8sf b = *(v8sf*)(src2 + i);
        v8sf c = a + b;
        *(v8sf*)(dst + i) = c;
    }
    // 处理剩余...
}
```

### 2.4 链接时优化(LTO)

```bash
# LTO编译流程

# 方式1: 单步编译
g++ -O3 -flto -o program main.cpp file1.cpp file2.cpp

# 方式2: 分步编译
# 编译
g++ -O3 -flto -c main.cpp -o main.o
g++ -O3 -flto -c file1.cpp -o file1.o
g++ -O3 -flto -c file2.cpp -o file2.o

# 链接
g++ -O3 -flto -o program main.o file1.o file2.o

# 方式3: 使用Make/CMake
# Makefile
CXXFLAGS += -flto
LDFLAGS += -flto

# CMakeLists.txt
set(ENABLE_LTO ON)
if(ENABLE_LTO)
    set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
endif()

/*
LTO工作原理:
1. 编译时生成GIMPLE字节码而非机器码
2. 链接时所有单元一起优化
3. 跨文件内联、死代码消除

LTO优势:
1. 内联跨编译单元的函数
2. 全局死代码消除
3. 更好的寄存器分配
4. 常量传播跨文件

LTO劣势:
1. 编译时间增加2-3倍
2. 内存占用增加3-5倍
3. 某些调试工具不兼容

性能提升: 5-15%
*/
```

```cpp
// lto_example.cpp

// file1.cpp
double compute_distance(const double* a, const double* b, size_t dim) {
    double sum = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        double diff = a[i] - b[i];
        sum += diff * diff;
    }
    return std::sqrt(sum);
}

// file2.cpp
void find_nearest(const double* query, const double* data,
                  size_t dim, size_t count, size_t& nearest_idx) {
    double min_dist = std::numeric_limits<double>::max();
    nearest_idx = 0;

    for (size_t i = 0; i < count; ++i) {
        // 这个函数可以被LTO内联
        double dist = compute_distance(query, data + i * dim, dim);
        if (dist < min_dist) {
            min_dist = dist;
            nearest_idx = i;
        }
    }
}

/*
无LTO:
- compute_distance是函数调用
- 每次调用都有开销

有LTO:
- compute_distance被内联到find_nearest
- 循环内无函数调用开销
- 编译器可以进行更多优化
*/
```

### 2.5 配置文件引导优化(PGO)

```bash
# PGO三步走

# 步骤1: 生成插桩版本
g++ -O3 -fprofile-generate=/path/to/pgo_data \
    -o program_instrumented \
    main.cpp file1.cpp file2.cpp

# 步骤2: 运行代表性工作负载
./program_instrumented --workload production_dataset.txt
# 生成: /path/to/pgo_data/*.gcda

# 步骤3: 使用配置文件重新编译
g++ -O3 -fprofile-use=/path/to/pgo_data \
    -o program_optimized \
    main.cpp file1.cpp file2.cpp

# PGO相关选项
g++ -O3 -fprofile-generate -fprofile-dir=pgo_data \
    -fprofile-update=single \  # 单线程写入
    program.cpp

# PGO + 修正（允许配置文件不匹配）
g++ -O3 -fprofile-use=pgo_data -fprofile-correction program.cpp

/*
PGO优化内容:
1. 基本块重排（热路径连续）
2. 冷热代码分离
3. 内联决策优化
4. 分支预测优化
5. 寄存器分配优化

PGO收益:
1. I-Cache命中率提高
2. 指令TLB命中率提高
3. 分支预测准确率提高

性能提升: 10-30%
*/
```

```cpp
// pgo_example.cpp

// PGO能优化分支预测的例子
void process_data(int* data, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        if (data[i] > 0) {  // PGO知道这个分支概率
            // 热路径
            data[i] = sqrt(data[i]);
        } else {
            // 冷路径
            data[i] = 0;
        }
    }
}

// PGO能优化布局的例子
void multi_path_algorithm(int input) {
    // 根据PGO数据，编译器会重新排列基本块
    // 使热路径连续存放

    if (input < 10) {  // 假设80%的情况
        // 路径A（热）
        process_common_case();
    } else if (input < 100) {
        // 路径B（温）
        process_less_common();
    } else {
        // 路径C（冷）
        process_rare_case();
    }
}

/*
优化后布局（示意）:
- 路径A的代码连续存放
- 路径B的代码在附近
- 路径C的代码移到远处
- 减少分支跳转开销
*/
```

## 三、CPU特定优化

### 3.1 架构相关选项

```bash
# -march选项详解

# generic: 通用x86_64，最大兼容性
g++ -O2 -march=x86-64 -o program program.cpp

# native: 当前CPU的所有指令集
g++ -O3 -march=native -o program program.cpp

# 特定架构：Intel Haswell (AVX2)
g++ -O3 -march=haswell -o program program.cpp

# 特定架构：AMD Zen3 (AVX2)
g++ -O3 -march=znver3 -o program program.cpp

# 特定架构：Intel Skylake (AVX-512)
g++ -O3 -march=skylake-avx512 -o program program.cpp

/*
常用march值:
Intel:
- nehalem: SSE4.2
- sandybridge: AVX
- haswell: AVX2
- skylake: AVX2 + BDW
- skylake-avx512: AVX-512F/CD/BW/DQ/VL
- icelake-client: AVX-512 + VBMI/VNNI
- tigerlake: AVX-512 + VPCLMULQDQ

AMD:
- bdver1: Bulldozer (AVX/XOP)
- znver1: Zen (AVX2)
- znver2: Zen 2 (AVX2)
- znver3: Zen 3 (AVX2)
- znver4: Zen 4 (AVX-512)

性能差异:
march=native vs x86-64: 10-40% (取决于代码特征)
*/
```

### 3.2 -mtune选项

```bash
# -mtune: 调度优化，不改变指令集

# 代码在AMD Zen3上运行最好
g++ -O2 -march=x86-64 -mtune=znver3 program.cpp

# 兼容旧CPU，但在新CPU上调度优化
g++ -O2 -march=x86-64 -mtune=generic program.cpp

# 生成兼容所有x86-64的代码，但针对Haswell调度
g++ -O2 -march=x86-64 -mtune=haswell program.cpp

/*
march vs mtune:
- march: 启用特定指令集（改变ISA）
- mtune: 指令调度优化（不改变ISA）

组合策略:
1. 构建通用二进制: -march=x86-64 -mtune=generic
2. 构建本地优化: -march=native
3. 云环境: -march=haswell -mtune=haswell (广泛支持AVX2)
*/
```

### 3.3 分发优化

```bash
# 函数多版本（FMV）

// fmv_example.cpp
#include <immintrin.h>

// 目标属性：自动生成多个版本
__attribute__((target("default")))
void compute(float* data, size_t n) {
    // 默认版本（无SIMD）
    for (size_t i = 0; i < n; ++i) {
        data[i] = data[i] * 2.0f + 1.0f;
    }
}

__attribute__((target("avx2")))
void compute(float* data, size_t n) {
    // AVX2版本
    size_t i = 0;
    __m256 factor = _mm256_set1_ps(2.0f);
    __m256 addend = _mm256_set1_ps(1.0f);

    for (; i + 8 <= n; i += 8) {
        __m256 v = _mm256_loadu_ps(data + i);
        v = _mm256_fmadd_ps(v, factor, addend);
        _mm256_storeu_ps(data + i, v);
    }

    // 处理剩余
    for (; i < n; ++i) {
        data[i] = data[i] * 2.0f + 1.0f;
    }
}

__attribute__((target("avx512f,avx512dq")))
void compute(float* data, size_t n) {
    // AVX-512版本
    size_t i = 0;
    __m512 factor = _mm512_set1_ps(2.0f);
    __m512 addend = _mm512_set1_ps(1.0f);

    for (; i + 16 <= n; i += 16) {
        __m512 v = _mm512_loadu_ps(data + i);
        v = _mm512_fmadd_ps(v, factor, addend);
        _mm512_storeu_ps(data + i, v);
    }

    // 处理剩余
    for (; i < n; ++i) {
        data[i] = data[i] * 2.0f + 1.0f;
    }
}

// 运行时自动选择最佳版本
int main() {
    const size_t n = 1024;
    float data[n];
    for (size_t i = 0; i < n; ++i) data[i] = (float)i;

    // ifunc会在运行时选择最佳实现
    compute(data, n);

    return 0;
}
```

```bash
# 编译多版本函数
g++ -O3 -march=x86-64 -fPIC -shared fmv_example.cpp -o libfmv.so

/*
生成多个版本:
1. 默认版本（SSE2）
2. AVX2版本
3. AVX-512版本

运行时选择:
- CPU支持AVX-512 → 使用AVX-512版本
- CPU支持AVX2 → 使用AVX2版本
- 否则 → 使用默认版本

优势:
1. 单个二进制支持多CPU
2. 自动选择最快版本
3. 无需运行时检测
*/
```

## 四、汇编分析

### 4.1 生成汇编代码

```bash
# 生成汇编代码
g++ -O3 -S -o output.s input.cpp

# 生成Intel语法的汇编
g++ -O3 -S -masm=intel -o output.s input.cpp

# 生成带源代码注释的汇编
g++ -O3 -S -fverbose-asm -o output.s input.cpp

# 仅预处理（查看宏展开）
g++ -E -o output.i input.cpp
```

```asm
; output.s 示例（AT&T语法）

    .file   "example.cpp"
    .text
    .globl  compute_sum
    .type   compute_sum, @function
compute_sum:
.LFB0:
    .cfi_startproc
    pushq   %rbp            ; 保存旧基址指针
    .cfi_def_cfa_offset 16
    .cfi_offset 6, -16
    movq    %rsp, %rbp      ; 设置新基址指针
    .cfi_def_cfa_register 6
    movq    %rdi, -24(%rbp) ; 保存参数
    movq    %rsi, -32(%rbp)
    movl    $0, -4(%rbp)    ; sum = 0
    movl    $0, -8(%rbp)    ; i = 0
    jmp     .L2             ; 跳到循环条件检查
.L3:
    movl    -8(%rbp), %eax  ; 加载i
    cltq
    leaq    0(,%rax,4), %rdx; 计算偏移
    movq    -24(%rbp), %rax ; 加载数组地址
    movl    (%rdx,%rax), %eax; 加载data[i]
    addl    %eax, -4(%rbp)  ; sum += data[i]
    addl    $1, -8(%rbp)    ; i++
.L2:
    movl    -8(%rbp), %eax  ; 加载i
    movq    -32(%rbp), %rdx ; 加载n
    cmpq    %rdx, %rax      ; 比较 i < n
    jb      .L3             ; 如果i < n，跳回循环体
    movl    -4(%rbp), %eax  ; 返回值 = sum
    popq    %rbp            ; 恢复基址指针
    .cfi_restore 5
    .cfi_def_cfa_offset 8
    ret
    .cfi_endproc
.LFE0:
    .size   compute_sum, .-compute_sum
```

### 4.2 分析优化效果

```bash
# 查看生成的汇编代码
g++ -O3 -S -fverbose-asm -o opt.s example.cpp

# 使用objdump分析
g++ -O3 -o opt example.cpp
objdump -d -M intel opt | grep -A 30 "<main>"

# 比较不同优化级别的汇编
g++ -O0 -S -o O0.s example.cpp
g++ -O2 -S -o O2.s example.cpp
g++ -O3 -S -o O3.s example.cpp

# 使用diff比较
diff -y O2.s O3.s | less

# 统计指令数
g++ -O3 -S example.cpp
grep -E "^\s+[0-9a-f]+:" example.s | wc -l
```

```bash
# 性能分析脚本
#!/bin/bash
# analyze_asm.sh

function count_instructions() {
    local file=$1
    local func=$2
    objdump -d "$file" | \
        awk "/<$func>/{flag=1; next} /ret/{flag=0} flag" | \
        grep -E "^\s+[0-9a-f]+:" | wc -l
}

function count_calls() {
    local file=$1
    local func=$2
    objdump -d "$file" | \
        awk "/<$func>/{flag=1; next} /ret/{flag=0} flag" | \
        grep -E "call" | wc -l
}

# 编译不同版本
g++ -O2 -o opt_O2 example.cpp
g++ -O3 -o opt_O3 example.cpp
g++ -O3 -march=native -o opt_native example.cpp
g++ -O3 -flto -o opt_lto example.cpp

echo "=== Instruction Count ==="
echo "O2:     $(count_instructions opt_O2 main)"
echo "O3:     $(count_instructions opt_O3 main)"
echo "Native: $(count_instructions opt_native main)"
echo "LTO:    $(count_instructions opt_lto main)"

echo ""
echo "=== Function Calls ==="
echo "O2:     $(count_calls opt_O2 main)"
echo "O3:     $(count_calls opt_O3 main)"
echo "Native: $(count_calls opt_native main)"
echo "LTO:    $(count_calls opt_lto main)"
```

### 4.3 使用perf分析

```bash
# 安装perf
sudo apt-get install linux-tools-common linux-tools-generic

# 记录性能事件
perf record -g ./program

# 查看报告
perf report

# 查看热点函数
perf report --stdio --sort=overhead --percent-limit=1

# 统计指令数
perf stat -e instructions:u,cycles:u ./program

# Cache miss分析
perf stat -e cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses ./program

# 分支预测分析
perf stat -e branches,branch-misses ./program

/*
重要指标:
1. IPC: instructions per cycle (越高越好，理想>1)
2. Cache miss率 (越低越好，L1 < 5%, L3 < 10%)
3. Branch miss率 (越低越好，< 5%)
4. CPI: cycles per instruction (越低越好，理想< 1)
*/
```

## 五、实战案例

### 5.1 SPTAG距离函数优化

```cpp
// Core/Common/Distance.h

namespace SPTAG {
    // 原始版本
    float ComputeL2Distance(const float* p1, const float* p2, size_t dim) {
        float sum = 0.0f;
        for (size_t i = 0; i < dim; ++i) {
            float diff = p1[i] - p2[i];
            sum += diff * diff;
        }
        return std::sqrt(sum);
    }

    // 优化版本1: 展开并添加restrict
    float ComputeL2Distance_Opt1(float* __restrict__ dst,
                                  const float* __restrict__ p1,
                                  const float* __restrict__ p2,
                                  size_t dim) {
        float sum = 0.0f;
        size_t i = 0;

        // 8路展开
        for (; i + 8 <= dim; i += 8) {
            float d0 = p1[i+0] - p2[i+0];
            float d1 = p1[i+1] - p2[i+1];
            float d2 = p1[i+2] - p2[i+2];
            float d3 = p1[i+3] - p2[i+3];
            float d4 = p1[i+4] - p2[i+4];
            float d5 = p1[i+5] - p2[i+5];
            float d6 = p1[i+6] - p2[i+6];
            float d7 = p1[i+7] - p2[i+7];

            sum += d0*d0 + d1*d1 + d2*d2 + d3*d3 +
                   d4*d4 + d5*d5 + d6*d6 + d7*d7;
        }

        // 处理剩余
        for (; i < dim; ++i) {
            float diff = p1[i] - p2[i];
            sum += diff * diff;
        }

        return std::sqrt(sum);
    }

    // 优化版本2: SSE intrinsics
    float ComputeL2Distance_SSE(const float* p1, const float* p2, size_t dim) {
        __m128 sum = _mm_setzero_ps();
        size_t i = 0;

        for (; i + 4 <= dim; i += 4) {
            __m128 v1 = _mm_loadu_ps(p1 + i);
            __m128 v2 = _mm_loadu_ps(p2 + i);
            __m128 diff = _mm_sub_ps(v1, v2);
            sum = _mm_add_ps(sum, _mm_mul_ps(diff, diff));
        }

        // 水平求和
        sum = _mm_hadd_ps(sum, sum);
        sum = _mm_hadd_ps(sum, sum);
        float result;
        _mm_store_ss(&result, sum);

        // 处理剩余
        for (; i < dim; ++i) {
            float diff = p1[i] - p2[i];
            result += diff * diff;
        }

        return std::sqrt(result);
    }

    // 优化版本3: AVX2 intrinsics
    float ComputeL2Distance_AVX2(const float* p1, const float* p2, size_t dim) {
        __m256 sum = _mm256_setzero_ps();
        size_t i = 0;

        for (; i + 8 <= dim; i += 8) {
            __m256 v1 = _mm256_loadu_ps(p1 + i);
            __m256 v2 = _mm256_loadu_ps(p2 + i);
            __m256 diff = _mm256_sub_ps(v1, v2);
            sum = _mm256_add_ps(sum, _mm256_mul_ps(diff, diff));
        }

        // 水平求和
        __m128 sum_low = _mm256_castps256_ps128(sum);
        __m128 sum_high = _mm256_extractf128_ps(sum, 1);
        __m128 sum128 = _mm_add_ps(sum_low, sum_high);
        sum128 = _mm_hadd_ps(sum128, sum128);
        sum128 = _mm_hadd_ps(sum128, sum128);
        float result;
        _mm_store_ss(&result, sum128);

        // 处理剩余
        for (; i < dim; ++i) {
            float diff = p1[i] - p2[i];
            result += diff * diff;
        }

        return std::sqrt(result);
    }
}
```

```bash
# 编译并测试
g++ -O3 -march=native -o distance_test \
    Core/Common/Distance.cpp \
    test/distance_benchmark.cpp \
    -I .

# 运行基准测试
./distance_test

# 预期结果（128维向量）:
# Original: 100 ns
# Opt1:     80 ns (1.25x)
# SSE:      40 ns (2.5x)
# AVX2:     25 ns (4x)
```

### 5.2 内联汇编优化

```cpp
// 内联汇编示例（必要时使用）

// 位操作：计算前导零（GCC内置函数）
inline int count_leading_zeros(uint32_t x) {
    if (x == 0) return 32;
    return __builtin_clz(x);
}

// 等价于：
// int count_leading_zeros_asm(uint32_t x) {
//     int result;
//     __asm__("lzcntl %1, %0"
//             : "=r"(result)
//             : "r"(x));
//     return result;
// }

// CPUID：获取CPU信息
void get_cpu_id(int* eax, int* ebx, int* ecx, int* edx) {
    int a, b, c, d;
    __asm__("cpuid"
            : "=a"(a), "=b"(b), "=c"(c), "=d"(d)
            : "a"(0));
    if (eax) *eax = a;
    if (ebx) *ebx = b;
    if (ecx) *ecx = c;
    if (edx) *edx = d;
}

// RDTSC：读取时间戳计数器
inline uint64_t rdtsc() {
    uint32_t lo, hi;
    __asm__ __volatile__("rdtsc" : "=a"(lo), "=d"(hi));
    return ((uint64_t)hi << 32) | lo;
}

/*
使用内联汇编的场景:
1. 访问特定硬件指令
2. 极度性能关键的代码
3. 编译器无法优化的模式

注意事项:
1. 优先使用内置函数（__builtin_*）
2. 考虑可移植性
3. 充分测试
4. 添加详细注释
*/
```

## 六、实战练习

### 练习1: 优化向量距离计算

```cpp
// exercise1.cpp

// TODO: 优化这个函数
float cosine_similarity(const float* a, const float* b, size_t dim) {
    float dot_product = 0.0f;
    float norm_a = 0.0f;
    float norm_b = 0.0f;

    for (size_t i = 0; i < dim; ++i) {
        dot_product += a[i] * b[i];
        norm_a += a[i] * a[i];
        norm_b += b[i] * b[i];
    }

    return dot_product / (std::sqrt(norm_a) * std::sqrt(norm_b));
}

// 提示:
// 1. 使用restrict消除别名
// 2. 循环展开
// 3. SIMD intrinsics
// 4. FMA (Fused Multiply-Add)
```

### 练习2: 汇编分析

```bash
# 对比不同编译选项的汇编输出

for opt in O0 O1 O2 O3; do
    echo "=== -$opt ==="
    g++ -${opt} -S -march=native -fverbose-asm \
        -o ${opt}.s distance_test.cpp

    # 统计指令数
    instructions=$(grep -c "^\s\+[0-9a-f]\+:" ${opt}.s)
    echo "Instructions: $instructions"

    # 查找SIMD指令
    simd=$(grep -E "(vmovups|vaddps|vmulps|vfmadd)" ${opt}.s | wc -l)
    echo "SIMD instructions: $simd"
    echo ""
done
```

### 练习3: 性能对比

```cpp
// benchmark.cpp

#include <benchmark/benchmark.h>

static void BM_Original(benchmark::State& state) {
    float a[128], b[128];
    for (auto _ : state) {
        benchmark::DoNotOptimize(cosine_similarity(a, b, 128));
    }
}
BENCHMARK(BM_Original);

static void BM_Optimized(benchmark::State& state) {
    float a[128], b[128];
    for (auto _ : state) {
        benchmark::DoNotOptimize(cosine_similarity_optimized(a, b, 128));
    }
}
BENCHMARK(BM_Optimized);

BENCHMARK_MAIN();
```

```bash
# 编译并运行
g++ -O3 -march=native -o benchmark \
    benchmark.cpp -lbenchmark -lpthread

./benchmark --benchmark_min_time=5
```

## 七、常见问题

### Q1: 为什么-O3比-O2慢？

```bash
# 原因分析
1. 代码体积增大 → I-Cache miss增加
2. 激进内联 → 寄存器压力增大
3. 过度优化 → 分支预测错误

解决方案:
1. 使用-O2 + 特定优化
2. PGO指导优化
3. 只对热路径使用-O3
4. 函数属性__attribute__((hot))
```

### Q2: SIMD加速不明显？

```bash
# 原因分析
1. 内存带宽瓶颈
2. 数据未对齐
3. 循环开销太大
4. Amdahl定律限制

解决方案:
1. 预取数据（-fprefetch-loop-arrays）
2. 对齐分配（alignas(32)）
3. 增大循环粒度
4. 使用profiler找到真正的瓶颈
```

### Q3: LTO链接失败？

```bash
# 常见错误
/usr/bin/ld: /tmp/ccXXX.lto.o: plugin wrote to stdout

# 解决方案
export AR=gcc-ar
export RANLIB=gcc-ranlib
export NM=gcc-nm

g++ -O3 -flto -o program main.cpp file.cpp
```

## 八、总结

### GCC优化检查清单

**基础优化:**
- [ ] 使用-O2 (生产) 或 -Og (开发)
- [ ] -march=native (x86_64)
- [ ] -flto (链接时优化)

**高级优化:**
- [ ] PGO (配置文件引导优化)
- [ ] -fprofile-use + -fprofile-generate
- [ ] 热路径函数__attribute__((hot))

**SIMD优化:**
- [ ] -march=native (自动向量化)
- [ ] -fopt-info-vec (检查向量化)
- [ ] Intrinsics (手动向量化)
- [ ] restrict关键字

**调试优化:**
- [ ] -fverbose-asm (汇编注释)
- [ ] -fopt-info (优化信息)
- [ ] -save-temps (保留中间文件)
- [ ] perf分析

### 性能提升预期

| 优化技术 | 性能提升 | 编译时间增加 |
|---------|---------|------------|
| -O2 vs -O0 | 3-5x | 1.5x |
| -O3 vs -O2 | 0-20% | 1.5x |
| -march=native | 10-40% | 0 |
| LTO | 5-15% | 2-3x |
| PGO | 10-30% | 5-10x |
| SIMD | 2-8x | 0 |
| 综合优化 | 5-10x | 10-20x |

---

**课程提醒**: GCC优化是深度迭代过程。测量-分析-优化-验证，循环往复。过早优化是万恶之源，数据驱动优化才是正道。

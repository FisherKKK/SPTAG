# 编译器指令实战对比与调优

## 课程目标

通过本课程，你将：
1. 深入理解各种编译器标志的实际效果
2. 掌握性能调优的实战技巧
3. 学习如何选择合适的编译选项
4. 实战：优化SPTAG的编译配置

## 一、编译优化标志详解

### 1.1 优化等级深度对比

```cpp
// benchmark_optimization_levels.cpp
// 用于测试不同优化等级的效果

#include <iostream>
#include <vector>
#include <chrono>
#include <cmath>
#include <algorithm>

// 测试1: 简单循环计算
double simple_loop_sum(const std::vector<double>& data) {
    double sum = 0.0;
    for (size_t i = 0; i < data.size(); ++i) {
        sum += data[i];
    }
    return sum;
}

// 测试2: 数学计算
double math_operations(const std::vector<double>& data) {
    double result = 0.0;
    for (size_t i = 0; i < data.size(); ++i) {
        result += std::sqrt(data[i]) * std::sin(data[i]);
    }
    return result;
}

// 测试3: 复杂逻辑
void complex_logic(std::vector<int>& data) {
    for (size_t i = 1; i < data.size(); ++i) {
        if (data[i] < data[i-1]) {
            std::swap(data[i], data[i-1]);
        }
        if (data[i] % 2 == 0) {
            data[i] *= 2;
        } else {
            data[i] += 1;
        }
    }
}

// 测试4: 向量操作（SIMD友好的代码）
void vector_add(std::vector<float>& dst,
                const std::vector<float>& src1,
                const std::vector<float>& src2) {
    for (size_t i = 0; i < dst.size(); ++i) {
        dst[i] = src1[i] + src2[i];
    }
}

// 测试5: 距离计算（SPTAG典型场景）
float euclidean_distance(const float* a, const float* b, size_t dim) {
    float sum = 0.0f;
    for (size_t i = 0; i < dim; ++i) {
        float diff = a[i] - b[i];
        sum += diff * diff;
    }
    return std::sqrt(sum);
}

// 基准测试框架
template<typename Func, typename... Args>
double benchmark(const char* name, Func func, Args&&... args, int iterations = 100) {
    // 预热
    for (int i = 0; i < 10; ++i) {
        func(std::forward<Args>(args)...);
    }

    // 测试
    auto start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < iterations; ++i) {
        func(std::forward<Args>(args)...);
    }
    auto end = std::chrono::high_resolution_clock::now();

    auto duration = std::chrono::duration_cast<std::chrono::microseconds>(end - start);
    return static_cast<double>(duration.count()) / iterations;
}

int main() {
    const size_t DATA_SIZE = 10000;
    const int DIM = 128;

    // 准备测试数据
    std::vector<double> data(DATA_SIZE);
    std::vector<int> int_data(DATA_SIZE);
    std::vector<float> float_data(DATA_SIZE);
    std::vector<float> float_data2(DATA_SIZE);
    std::vector<float> float_data3(DATA_SIZE);

    for (size_t i = 0; i < DATA_SIZE; ++i) {
        data[i] = static_cast<double>(i);
        int_data[i] = static_cast<int>(i);
        float_data[i] = static_cast<float>(i);
        float_data2[i] = static_cast<float>(i * 2);
        float_data3[i] = 0.0f;
    }

    float a[DIM], b[DIM];
    for (int i = 0; i < DIM; ++i) {
        a[i] = static_cast<float>(i);
        b[i] = static_cast<float>(i * 0.5);
    }

    std::cout << "Compiler Optimization Benchmark\n";
    std::cout << "=================================\n\n";

    // 运行所有基准测试
    std::cout << "Simple Loop Sum: "
              << benchmark("simple_loop", simple_loop_sum, data) << " us\n";

    std::cout << "Math Operations: "
              << benchmark("math", math_operations, data) << " us\n";

    std::cout << "Complex Logic: "
              << benchmark("complex", complex_logic, int_data) << " us\n";

    std::cout << "Vector Add: "
              << benchmark("vector_add", vector_add,
                          std::ref(float_data3),
                          std::cref(float_data),
                          std::cref(float_data2)) << " us\n";

    std::cout << "Euclidean Distance (128D): "
              << benchmark("distance", euclidean_distance, a, b, DIM) << " us\n";

    return 0;
}
```

```bash
#!/bin/bash
# test_optimization_levels.sh
# 对比不同优化等级的实际效果

echo "Compiler Optimization Levels Benchmark"
echo "======================================"
echo ""

# 编译并测试不同优化等级
for level in O0 O1 O2 O3 Os Og; do
    echo "=== -$level ==="

    # 编译
    g++ -${level} -std=c++17 benchmark_optimization_levels.cpp -o benchmark_${level}

    # 运行
    ./benchmark_${level}

    # 获取二进制大小
    size=$(ls -lh benchmark_${level} | awk '{print $5}')
    echo "Binary size: $size"

    # 获取汇编大小
    asm_size=$(g++ -${level} -S -std=c++17 benchmark_optimization_levels.cpp -o - | wc -l)
    echo "Assembly lines: $asm_size"

    echo ""
done

# 预期输出示例：
# === -O0 ===
# Simple Loop Sum: 45230 us
# Math Operations: 38120 us
# Complex Logic: 52140 us
# Vector Add: 18230 us
# Euclidean Distance (128D): 2450 us
# Binary size: 45K
# Assembly lines: 15843
#
# === -O2 ===
# Simple Loop Sum: 15230 us (3.0x faster)
# Math Operations: 12450 us (3.1x faster)
# Complex Logic: 18920 us (2.8x faster)
# Vector Add: 4230 us (4.3x faster)
# Euclidean Distance (128D): 850 us (2.9x faster)
# Binary size: 52K
# Assembly lines: 8234
```

### 1.2 特定优化标志效果

```bash
# 测试特定编译标志的效果

#!/bin/bash
# test_specific_flags.sh

baseline_flags="-O2 -march=x86-64"

test_flags=(
    "-ftree-vectorize"           # 自动向量化
    "-funroll-loops"             # 循环展开
    "-fprefetch-loop-arrays"     # 数组预取
    "-ffast-math"                # 快速数学
    "-finline-functions"         # 函数内联
    "-fomit-frame-pointer"       # 省略帧指针
    "-fstrict-aliasing"          # 严格别名
    "-fno-strict-aliasing"       # 禁用严格别名
)

echo "Testing specific optimization flags"
echo "==================================="
echo ""

# 基准测试
echo "Baseline: ${baseline_flags}"
g++ ${baseline_flags} -std=c++17 benchmark.cpp -o baseline
baseline_time=$(./baseline | grep "Euclidean" | awk '{print $4}')
echo "Time: ${baseline_time} us"
echo ""

# 测试每个标志
for flag in "${test_flags[@]}"; do
    echo "Testing: ${flag}"

    g++ ${baseline_flags} ${flag} -std=c++17 benchmark.cpp -o test
    time=$(./test | grep "Euclidean" | awk '{print $4}')

    speedup=$(echo "scale=2; ${baseline_time} / ${time}" | bc)
    echo "Time: ${time} us (speedup: ${speedup}x)"
    echo ""
done

/*
预期结果（示例）:
Baseline: -O2 -march=x86-64
Time: 850 us

Testing: -ftree-vectorize
Time: 420 us (speedup: 2.02x)  // SIMD效果显著

Testing: -funroll-loops
Time: 780 us (speedup: 1.09x)  // 轻微改善

Testing: -fprefetch-loop-arrays
Time: 620 us (speedup: 1.37x)  // 预取有帮助

Testing: -ffast-math
Time: 810 us (speedup: 1.05x)  // 轻微改善（但可能降低精度）

Testing: -finline-functions
Time: 790 us (speedup: 1.08x)  // 内联有帮助

Testing: -fomit-frame-pointer
Time: 835 us (speedup: 1.02x)  // 轻微改善

Testing: -fno-strict-aliasing
Time: 845 us (speedup: 1.01x)  // 几乎无影响
*/
```

## 二、march与mtune详解

### 2.1 CPU架构优化对比

```bash
#!/bin/bash
# test_march_options.sh

# 测试不同march选项的效果

arch_options=(
    "x86-64"              # 通用x86-64
    "nehalem"             # Intel Core i7 1st gen (2008)
    "sandybridge"         # Intel Core 2nd gen (2011)
    "haswell"             # Intel Core 4th gen (2013)
    "skylake"             # Intel Core 6th gen (2015)
    "icelake-client"      # Intel Core 10th gen (2019)
    "znver1"              # AMD Zen (2017)
    "znver2"              # AMD Zen 2 (2019)
    "znver3"              # AMD Zen 3 (2020)
    "native"              # 当前CPU
)

echo "Testing -march options"
echo "======================"
echo ""

# 检测当前CPU
echo "Current CPU:"
lscpu | grep "Model name"
echo ""

# 测试每个march选项
for arch in "${arch_options[@]}"; do
    echo "=== -march=${arch} ==="

    # 编译
    g++ -O3 -march=${arch} -std=c++17 benchmark.cpp -o benchmark_${arch} 2>&1 | \
        grep -i "warning\|error" || true

    if [ -f benchmark_${arch} ]; then
        # 运行
        time=$(./benchmark_${arch} | grep "Euclidean" | awk '{print $4}')

        # 二进制大小
        size=$(ls -k benchmark_${arch} | awk '{print $1}')

        # SIMD指令检查
        simd=$(objdump -d benchmark_${arch} | \
               grep -E "vaddps|vmulps|vfmadd" | wc -l)

        echo "Time: ${time} us"
        echo "Size: ${size} KB"
        echo "SIMD instructions: ${simd}"

        # 检查支持的指令集
        if [ "${arch}" == "native" ]; then
            echo ""
            echo "Supported instruction sets:"
            if objdump -d benchmark_${arch} | grep -q "vaddps"; then
                echo "  - AVX/AVX2 detected"
            fi
            if objdump -d benchmark_${arch} | grep -q "vaddpd.*y"; then
                echo "  - AVX-256 detected"
            fi
            if objdump -d benchmark_${arch} | grep -Eq "vmovups.*\(zmm"; then
                echo "  - AVX-512 detected"
            fi
        fi
    else
        echo "Compilation failed (CPU may not support this arch)"
    fi

    echo ""
done

/*
预期结果（在Intel Haswell CPU上）:
=== -march=x86-64 ===
Time: 1250 us
Size: 52 KB
SIMD instructions: 0    // 无AVX

=== -march=haswell ===
Time: 620 us           // 2.0x faster
Size: 58 KB
SIMD instructions: 234 // 大量AVX2指令

=== -march=native ===
Time: 615 us
Size: 58 KB
SIMD instructions: 238

关键结论:
1. march=x86-64: 兼容性最好，性能最差
2. march=haswell: 性能提升显著（2x）
3. march=native: 与march=haswell相同（当前CPU）
4. march=icelake: 可能无法运行或回退到SSE
*/
```

### 2.2 生产环境march策略

```bash
#!/bin/bash
# production_march_strategy.sh

echo "Production -march Strategy"
echo "=========================="
echo ""

# 场景1: 通用Linux发行版
echo "Scenario 1: General Linux Distribution"
echo "  Target: Any x86_64 CPU (2007+)"
echo "  Recommendation: -march=x86-64 -mtune=generic"
echo "  Pros: Maximum compatibility"
echo "  Cons: Suboptimal performance (30-50% slower)"
echo ""

# 场景2: 云服务提供商
echo "Scenario 2: Cloud Provider (AWS/GCP/Azure)"
echo "  Target: Specific instance type"
echo ""
echo "  AWS:"
echo "    - c5/c5d (Skylake): -march=skylake"
echo "    - c5n (Cascade Lake): -march=skylake-avx512"
echo "    - m5 (Haswell): -march=haswell"
echo ""
echo "  GCP:"
echo "    - n2-standard (Cascade Lake): -march=skylake-avx512"
echo "    - n2d (AMD Rome): -march=znver2"
echo ""
echo "  Azure:"
echo "    - Dsv3 (Skylake): -march=skylake"
echo ""

# 场景3: 本地私有云
echo "Scenario 3: Private Cloud (Homogeneous Hardware)"
echo "  Target: All servers have same CPU"
echo "  Recommendation: -march=native (on build server)"
echo "  Pros: Maximum performance"
echo "  Cons: No portability"
echo ""

# 场景4: 多架构支持
echo "Scenario 4: Multiple Architectures"
echo "  Solution: Function Multi-Versioning (FMV)"
echo ""

# 创建FMV示例代码
cat > fmv_example.cpp << 'EOF'
// Function Multi-Versioning Example

#include <iostream>
#include <immintrin.h>
#include <chrono>

// 默认版本（SSE2）
__attribute__((target("default")))
float compute_sum(float* data, size_t n) {
    float sum = 0.0f;
    for (size_t i = 0; i < n; ++i) {
        sum += data[i];
    }
    return sum;
}

// SSE4.2版本
__attribute__((target("sse4.2")))
float compute_sum(float* data, size_t n) {
    float sum = 0.0f;
    for (size_t i = 0; i < n; ++i) {
        sum += data[i];
    }
    return sum;
}

// AVX2版本
__attribute__((target("avx2")))
float compute_sum(float* data, size_t n) {
    __m256 sum = _mm256_setzero_ps();
    size_t i = 0;

    for (; i + 8 <= n; i += 8) {
        __m256 v = _mm256_loadu_ps(data + i);
        sum = _mm256_add_ps(sum, v);
    }

    // 水平求和
    float result[8];
    _mm256_storeu_ps(result, sum);
    float total = result[0] + result[1] + result[2] + result[3] +
                  result[4] + result[5] + result[6] + result[7];

    // 处理剩余
    for (; i < n; ++i) {
        total += data[i];
    }

    return total;
}

// AVX-512版本
__attribute__((target("avx512f")))
float compute_sum(float* data, size_t n) {
    __m512 sum = _mm512_setzero_ps();
    size_t i = 0;

    for (; i + 16 <= n; i += 16) {
        __m512 v = _mm512_loadu_ps(data + i);
        sum = _mm512_add_ps(sum, v);
    }

    float total = _mm512_reduce_add_ps(sum);

    for (; i < n; ++i) {
        total += data[i];
    }

    return total;
}

int main() {
    const size_t n = 10000;
    float data[n];
    for (size_t i = 0; i < n; ++i) data[i] = static_cast<float>(i);

    auto start = std::chrono::high_resolution_clock::now();
    float result = compute_sum(data, n);
    auto end = std::chrono::high_resolution_clock::now();

    auto duration = std::chrono::duration_cast<std::chrono::microseconds>(end - start);

    std::cout << "Result: " << result << "\n";
    std::cout << "Time: " << duration.count() << " us\n";
    std::cout << "CPUID: ";

    // 检测CPU特性
    if (__builtin_cpu_supports("avx512f")) {
        std::cout << "Using AVX-512 version\n";
    } else if (__builtin_cpu_supports("avx2")) {
        std::cout << "Using AVX2 version\n";
    } else if (__builtin_cpu_supports("sse4.2")) {
        std::cout << "Using SSE4.2 version\n";
    } else {
        std::cout << "Using default version\n";
    }

    return 0;
}
EOF

echo "Compiling FMV example..."
g++ -O3 -march=x86-64 -std=c++17 fmv_example.cpp -o fmv_example
echo ""
echo "FMV allows single binary to support multiple CPUs!"
echo "./fmv_example will automatically use the best version"
echo ""

/*
生产环境march选择建议:
1. 通用发布: -march=x86-64 -mtune=generic
2. 已知硬件: -march=haswell (或相应架构)
3. 混合环境: FMV (Function Multi-Versioning)
4. 容器化: -march=x86-64 (最安全)
5. 私有云: -march=native (如果硬件统一)

性能差异（以x86-64为基准）:
- x86-64: 1.0x (baseline)
- nehalem: 1.2x
- sandybridge: 1.4x
- haswell: 2.0x (AVX2)
- skylake: 2.1x
- icelake: 2.8x (AVX-512)
*/
```

## 三、链接优化详解

### 3.1 LTO实战对比

```bash
#!/bin/bash
# lto_benchmark.sh

echo "Link-Time Optimization (LTO) Benchmark"
echo "======================================="
echo ""

# 创建测试程序
cat > lto_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <cmath>

// 文件1: 数学函数
namespace Math {
    double sqrt_approx(double x) {
        if (x < 0) return 0;
        double result = x;
        for (int i = 0; i < 10; ++i) {
            result = 0.5 * (result + x / result);
        }
        return result;
    }

    double compute_distance(const std::vector<double>& a,
                           const std::vector<double>& b) {
        double sum = 0;
        for (size_t i = 0; i < a.size(); ++i) {
            double diff = a[i] - b[i];
            sum += diff * diff;
        }
        return sqrt_approx(sum);
    }
}

// 文件2: 处理函数
namespace Process {
    std::vector<double> normalize(const std::vector<double>& v) {
        double sum = 0;
        for (double x : v) sum += x;
        double mean = sum / v.size();

        std::vector<double> result(v.size());
        for (size_t i = 0; i < v.size(); ++i) {
            result[i] = v[i] - mean;
        }
        return result;
    }
}

// 文件3: 主逻辑
int main() {
    const size_t N = 1000;
    std::vector<double> data1(N), data2(N);

    for (size_t i = 0; i < N; ++i) {
        data1[i] = static_cast<double>(i);
        data2[i] = static_cast<double>(i * 2);
    }

    auto norm1 = Process::normalize(data1);
    auto norm2 = Process::normalize(data2);

    double dist = Math::compute_distance(norm1, norm2);

    std::cout << "Distance: " << dist << std::endl;
    return 0;
}
EOF

# 测试场景
scenarios=(
    "No LTO:-O2:-flto=off"
    "LTO:-O2:-flto=auto"
    "LTO Full:-O2:-flto=full"
    "LTO Thin:-O2:-flto=thin"
    "LTO+PGO:-O2:-flto=auto:-fprofile-use"
)

printf "%-15s %-12s %-12s %-12s %-15s\n" \
    "Scenario" "Time (us)" "Binary (KB)" "Compile (s)" "Speedup"
echo "-------------------------------------------------------------------------"

baseline_time=""
for scenario in "${scenarios[@]}"; do
    IFS=':' read -r name opts lto pgo <<< "$scenario"

    # 编译
    start_time=$(date +%s)
    g++ ${opts} ${lto} ${pgo} -std=c++17 lto_test.cpp -o lto_test 2>/dev/null

    if [ $? -ne 0 ]; then
        printf "%-15s %-12s\n" "${name}" "FAILED"
        continue
    fi

    end_time=$(date +%s)
    compile_time=$((end_time - start_time))

    # 运行
    start=$(date +%s%N)
    for i in {1..100}; do
        ./lto_test > /dev/null
    done
    end=$(date +%s%N)
    runtime=$(( (end - start) / 100000 ))  # 微秒

    # 二进制大小
    size=$(ls -k lto_test | awk '{print $1}')

    # 计算加速比
    if [ -z "${baseline_time}" ]; then
        baseline_time=${runtime}
        speedup="1.00x"
    else
        speedup=$(echo "scale=2; ${baseline_time} / ${runtime}" | bc)
        speedup="${speedup}x"
    fi

    printf "%-15s %-12s %-12s %-12s %-15s\n" \
        "${name}" "${runtime}" "${size}" "${compile_time}" "${speedup}"

    rm -f lto_test
done

/*
预期结果:
Scenario         Time (us)     Binary (KB)   Compile (s)   Speedup
-------------------------------------------------------------------------
No LTO           15230         45            2             1.00x
LTO              13240         42            6             1.15x
LTO Full         12980         40            7             1.17x
LTO Thin         13150         41            5             1.16x
LTO+PGO          11850         38            15            1.28x

LTO优势:
1. 跨编译单元内联（sqrt_approx被内联到compute_distance）
2. 死代码消除
3. 更好的寄存器分配
4. 性能提升: 10-20%

LTO劣势:
1. 编译时间增加2-3倍
2. 内存占用增加3-5倍
3. 某些调试工具不兼容
4. 链接时间显著增加

建议:
- 开发环境: 不使用LTO（快速编译）
- CI/CD: 使用LTO（性能重要）
- Release: 使用LTO+PGO（最佳性能）
*/
```

### 3.2 链接顺序与优化

```bash
#!/bin/bash
# link_order_test.sh

echo "Link Order Optimization"
echo "======================="
echo ""

# 创建测试库和程序
cat > lib1.cpp << 'EOF'
#include <iostream>
extern void lib2_func();
extern void lib3_func();

void lib1_func() {
    std::cout << "Lib1" << std::endl;
    lib2_func();
}
EOF

cat > lib2.cpp << 'EOF'
#include <iostream>
extern void lib3_func();

void lib2_func() {
    std::cout << "Lib2" << std::endl;
    lib3_func();
}
EOF

cat > lib3.cpp << 'EOF'
#include <iostream>

void lib3_func() {
    std::cout << "Lib3" << std::endl;
}
EOF

cat > main.cpp << 'EOF'
extern void lib1_func();

int main() {
    lib1_func();
    return 0;
}
EOF

# 编译库
g++ -c lib1.cpp lib2.cpp lib3.cpp -O2
ar rcs liblib1.a lib1.o
ar rcs liblib2.a lib2.o
ar rcs liblib3.a lib3.o

# 测试不同的链接顺序
echo "Test 1: Correct order (dependencies before dependents)"
g++ -o test1 main.cpp -L. -llib1 -llib2 -llib3
if [ $? -eq 0 ]; then
    echo "  ✓ Success"
    ./test1
else
    echo "  ✗ Failed"
fi

echo ""
echo "Test 2: Reverse order (will fail)"
g++ -o test2 main.cpp -L. -llib3 -llib2 -llib1 2>&1 | grep "undefined reference"
if [ $? -ne 0 ]; then
    echo "  ✗ Failed with undefined references"
else
    echo "  ✓ Success (unexpected)"
fi

echo ""
echo "Test 3: Using --start-group and --end-group"
g++ -o test3 main.cpp -Wl,--start-group -L. -llib1 -llib2 -llib3 -Wl,--end-group
if [ $? -eq 0 ]; then
    echo "  ✓ Success (any order works)"
    ./test3
else
    echo "  ✗ Failed"
fi

echo ""
echo "Test 4: Link-time optimization with --as-needed"
g++ -o test4 main.cpp -L. -Wl,--as-needed -llib1 -llib2 -llib3
echo "  Size: $(ls -k test4 | awk '{print $1}') KB"

echo ""
echo "Test 5: Without --as-needed"
g++ -o test5 main.cpp -L. -Wl,--no-as-needed -llib1 -llib2 -llib3
echo "  Size: $(ls -k test5 | awk '{print $1}') KB"

/*
链接顺序规则:
1. 从左到右扫描
2. 记录未定义的符号
3. 当遇到库时，解析未定义符号
4. 已扫描的库不会回溯

解决方案:
1. 正确顺序: -llib1 -llib2 -llib3 (依赖在右边)
2. --start-group/--end-group: 多次扫描
3. --as-needed: 只链接需要的符号

--as-needed效果:
- 减小二进制大小
- 加快链接速度
- 可能破坏某些代码（如全局构造函数）
*/
```

## 四、调试与分析标志

### 4.1 调试信息优化

```bash
#!/bin/bash
# debug_info_test.sh

echo "Debug Information Levels"
echo "========================="
echo ""

cat > debug_test.cpp << 'EOF'
#include <iostream>
#include <vector>

int main() {
    std::vector<int> data(100);
    for (int i = 0; i < 100; ++i) {
        data[i] = i * i;
    }

    int sum = 0;
    for (int x : data) {
        sum += x;
    }

    std::cout << "Sum: " << sum << std::endl;
    return 42;
}
EOF

debug_levels=(
    "g0:No debug"
    "g1:Minimal"
    "g2:Default"
    "g3:Maximum"
)

printf "%-10s %-12s %-12s %-12s\n" "Level" "Size (KB)" "Symbols" "GDB?"
echo "------------------------------------------------"

for level in "${debug_levels[@]}"; do
    IFS=':' read -r flag desc <<< "$level"

    # 编译
    g++ -${flag} -O0 debug_test.cpp -o debug_test

    # 大小
    size=$(ls -k debug_test | awk '{print $1}')

    # 符号数
    symbols=$(nm debug_test | wc -l)

    # GDB支持
    gdb_support="Yes"
    if [ "${flag}" == "g0" ]; then
        gdb_support="No"
    fi

    printf "%-10s %-12s %-12s %-12s\n" "${flag}" "${size}" "${symbols}" "${gdb_support}"

    rm -f debug_test
done

/*
预期结果:
Level      Size (KB)    Symbols      GDB?
------------------------------------------------
g0         28           45           No
g1         32           156          Yes
g2         48           234          Yes
g3         52           289          Yes

调试级别建议:
- g0: 不需要调试（生产部署）
- g1: 基本调试（嵌入式）
- g2: 默认调试（开发）
- g3: 完整调试（复杂问题）

额外选项:
-ggdb: GDB扩展格式
-gstabs: STABS格式（旧）
-gdwarf-4: DWARF 4格式
-gdwarf-5: DWARF 5格式（最新）
*/
```

### 4.2 性能分析标志

```bash
#!/bin/bash
# profiling_flags_test.sh

echo "Profiling and Analysis Flags"
echo "============================"
echo "

cat > prof_test.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <random>

int main() {
    std::vector<int> data(1000000);
    std::mt19937 rng(42);
    std::uniform_int_distribution<int> dist(1, 100);

    for (auto& x : data) {
        x = dist(rng);
    }

    long long sum = 0;
    for (int x : data) {
        sum += x;
    }

    std::cout << "Sum: " << sum << std::endl;
    return 0;
}
EOF

# 测试性能分析标志
prof_flags=(
    "pg:-pg"
    "fprofile-arcs:-fprofile-arcs"
    "fprofile-generate:-fprofile-generate"
)

echo "Effect of profiling flags on binary size and performance"
echo ""

for flag_pair in "${prof_flags[@]}"; do
    IFS=':' read -r name flag <<< "$flag_pair"

    echo "=== ${flag} ==="

    # 生成阶段
    if [ "${flag}" == "-fprofile-generate" ]; then
        echo "Step 1: Build with instrumentation"
        g++ -O2 ${flag} prof_test.cpp -o prof_test
        size1=$(ls -k prof_test | awk '{print $1}')
        echo "  Binary size: ${size1} KB"

        echo "Step 2: Run to generate profile data"
        ./prof_test > /dev/null

        echo "Step 3: Rebuild with profile data"
        g++ -O2 -fprofile-use prof_test.cpp -o prof_test
        size2=$(ls -k prof_test | awk '{print $1}')
        echo "  Binary size: ${size2} KB"

        # 性能测试
        start=$(date +%s%N)
        for i in {1..100}; do
            ./prof_test > /dev/null
        done
        end=$(date +%s%N)
        time=$(( (end - start) / 1000000 ))
        echo "  Time: ${time} ms"

        rm -f *.gcda
    else
        g++ -O2 ${flag} prof_test.cpp -o prof_test
        size=$(ls -k prof_test | awk '{print $1}')
        echo "  Binary size: ${size} KB"

        start=$(date +%s%N)
        for i in {1..100}; do
            ./prof_test > /dev/null
        done
        end=$(date +%s%N)
        time=$(( (end - start) / 1000000 ))
        echo "  Time: ${time} ms"
    fi

    # 检查生成的文件
    echo "  Generated files:"
    ls -lh gmon.out *.gcda *.gcno 2>/dev/null || echo "    None"

    rm -f prof_test gmon.out *.gcda *.gcno
    echo ""
done

/*
性能分析标志说明:

1. -pg (gprof):
   - 生成gmon.out文件
   - 运行时开销: ~20%
   - 使用: gprof prof_test gmon.out

2. -fprofile-arcs (gcov):
   - 生成.gcda和.gcno文件
   - 运行时开销: ~30%
   - 使用: gcov prof_test.cpp

3. -fprofile-generate (PGO):
   - 生成profile数据
   - 第一步: -fprofile-generate
   - 第二步: -fprofile-use
   - 性能提升: 10-30%

选择建议:
- 开发: 不使用（太慢）
- 性能分析: -fprofile-arcs
- 生产优化: -fprofile-generate/use
*/
```

## 五、实战案例：SPTAG编译优化

### 5.1 SPTAG最佳编译配置

```bash
#!/bin/bash
# sptag_optimal_build.sh

set -e

echo "======================================"
echo "SPTAG Optimal Build Configuration"
echo "======================================"
echo ""

# 检测CPU
CPU_VENDOR=$(cat /proc/cpuinfo | grep "vendor_id" | head -1 | awk '{print $3}')
CPU_MODEL=$(cat /proc/cpuinfo | grep "model name" | head -1 | cut -d: -f2 | xargs)

echo "Detected CPU:"
echo "  Vendor: ${CPU_VENDOR}"
echo "  Model: ${CPU_MODEL}"
echo ""

# 推荐的march设置
if [[ "${CPU_MODEL}" =~ "AMD" ]]; then
    if [[ "${CPU_MODEL}" =~ "Zen 3" ]]; then
        ARCH="-march=znver3"
    elif [[ "${CPU_MODEL}" =~ "Zen 2" ]]; then
        ARCH="-march=znver2"
    else
        ARCH="-march=znver1"
    fi
elif [[ "${CPU_VENDOR}" == "GenuineIntel" ]]; then
    # Intel CPU
    if [[ "${CPU_MODEL}" =~ "Xeon" ]]; then
        # Xeon处理器
        if [[ "${CPU_MODEL}" =~ "Gold" ]]; then
            ARCH="-march=skylake-avx512"  # 现代Xeon
        else
            ARCH="-march=haswell"
        fi
    elif [[ "${CPU_MODEL}" =~ "Core" ]]; then
        # Core处理器
        if [[ "${CPU_MODEL}" =~ "1[0-9]-[0-9]{3}" ]]; then
            ARCH="-march=icelake-client"  # 10代+
        elif [[ "${CPU_MODEL}" =~ "[6-9]-[0-9]{3}" ]]; then
            ARCH="-march=skylake"  # 6-9代
        else
            ARCH="-march=haswell"  # 4-5代
        fi
    else
        ARCH="-march=x86-64"  # 保守选择
    fi
else
    ARCH="-march=x86-64"
fi

echo "Recommended -march: ${ARCH}"
echo ""

# 构建选项
BUILD_TYPE="RelWithDebInfo"  # 生产推荐
LTO="ON"
USE_LTO=""
if [ "${LTO}" == "ON" ]; then
    USE_LTO="-DENABLE_LTO=ON"
fi

# 清理
rm -rf build_optimal
mkdir build_optimal && cd build_optimal

# 配置
echo "Configuring..."
cmake \
    -DCMAKE_BUILD_TYPE=${BUILD_TYPE} \
    -DCMAKE_CXX_FLAGS="-O3 ${ARCH}" \
    -DCMAKE_CXX_FLAGS_RELEASE="-O3 -DNDEBUG ${ARCH}" \
    -DCMAKE_CXX_FLAGS_RELWITHDEBINFO="-O2 -g -DNDEBUG ${ARCH}" \
    ${USE_LTO} \
    -DURING=OFF \
    -DROCKSDB=OFF \
    -DGPU=OFF \
    -DBUILD_TESTING=ON \
    -GNinja \
    ..

# 编译
echo ""
echo "Building..."
time ninja -j$(nproc)

# 运行测试
echo ""
echo "Running tests..."
ctest -j$(nproc) --output-on-failure --timeout 600

# 二进制分析
echo ""
echo "Binary Analysis:"
for bin in Release/sptag_*; do
    if [ -f "${bin}" ]; then
        name=$(basename ${bin})
        size=$(ls -lh ${bin} | awk '{print $5}')
        echo "  ${name}: ${size}"

        # 检查优化
        if nm ${bin} | grep -q "sqrt"; then
            echo "    - Contains sqrt (good for math operations)"
        fi

        # 检查SIMD
        if objdump -d ${bin} | grep -q "vaddps\|vmulps"; then
            echo "    - Uses SIMD (AVX/AVX2)"
        fi
        if objdump -d ${bin} | grep -Eq "vmovups.*\(zmm"; then
            echo "    - Uses AVX-512"
        fi
    fi
done

# 性能测试
echo ""
echo "Performance Test:"
if [ -f Release/SPTAGTest ]; then
    echo "  Running PerfTest..."
    timeout 120 ./Release/SPTAGTest --run_test=PerfTest --log_level=message || true
fi

echo ""
echo "======================================"
echo "Build completed successfully!"
echo "======================================"
```

### 5.2 不同场景的编译配置

```bash
#!/bin/bash
# sptag_scenario_builds.sh

echo "SPTAG Build Configurations for Different Scenarios"
echo "=================================================="
echo ""

scenarios=(
    "Development:-O0:-DDEBUG:-DBUILD_TESTING=ON"
    "DebugOptimized:-Og:-g:-DBUILD_TESTING=ON"
    "Release:-O3:-march=native:-DNDEBUG:-DENABLE_LTO=ON"
    "Production:-O2:-g:-march=x86-64:-DNDEBUG:-DENABLE_LTO=ON"
    "Profile:-O2:-fprofile-generate=/tmp/pgo:-DNDEBUG"
    "ASAN:-O0:-g:-DENABLE_ASAN=ON:-DBUILD_TESTING=ON"
    "TSAN:-O0:-g:-DENABLE_TSAN=ON:-DBUILD_TESTING=ON"
)

for scenario in "${scenarios[@]}"; do
    IFS=':' read -r name opts <<< "$scenario"

    echo "=== Scenario: ${name} ==="
    echo "Options: ${opts}"
    echo ""

    BUILD_DIR="build_${name,,}"  # 转小写
    rm -rf ${BUILD_DIR}
    mkdir ${BUILD_DIR} && cd ${BUILD_DIR}

    # 配置
    cmake ${opts} -GNinja .. > /dev/null 2>&1

    if [ $? -ne 0 ]; then
        echo "Configuration failed!"
        cd ..
        continue
    fi

    # 编译
    start_time=$(date +%s)
    ninja -j$(nproc) > /dev/null 2>&1
    compile_time=$(($(date +%s) - start_time))

    # 结果
    if [ -f Release/sptag_server ]; then
        size=$(ls -k Release/sptag_server | awk '{print $1}')
        echo "  Success!"
        echo "  Compile time: ${compile_time}s"
        echo "  Binary size: ${size} KB"
    else
        echo "  Build failed!"
    fi

    cd ..
    echo ""
done

/*
场景推荐:

1. Development (日常开发):
   -O0 -DDEBUG
   ✓ 编译快
   ✓ 调试体验好
   ✗ 性能差

2. DebugOptimized (需要性能但保持调试):
   -Og -g
   ✓ 性能适中
   ✓ 调试友好
   ✗ 非生产级别

3. Release (本地性能测试):
   -O3 -march=native -DNDEBUG
   ✓ 最大性能
   ✗ 不可移植
   ✗ 无调试信息

4. Production (生产部署):
   -O2 -g -march=x86-64 -DNDEBUG
   ✓ 性能好
   ✓ 可移植
   ✓ 有调试信息
   ✗ 非最优性能

5. Profile (PGO准备):
   -fprofile-generate
   第一步: 收集profile
   第二步: -fprofile-use
   ✓ 最佳性能
   ✗ 构建复杂

6. ASAN (内存调试):
   -DENABLE_ASAN=ON
   ✓ 内存错误检测
   ✗ 慢2-5倍

7. TSAN (线程调试):
   -DENABLE_TSAN=ON
   ✓ 数据竞争检测
   ✗ 慢5-10倍
*/
```

## 六、编译警告处理

### 6.1 常见警告解读

```bash
#!/bin/bash
# warning_examples.sh

cat > warning_examples.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <string>

// 警告1: 未使用的变量
void warning1() {
    int unused = 42;  // -Wunused-variable
    std::cout << "Hello" << std::endl;
}

// 警告2: 隐式类型转换
void warning2() {
    int x = 100000;
    short y = x;  // -Wconversion
    std::cout << y << std::endl;
}

// 警告3: 有符号/无符号比较
void warning3() {
    int signed_val = -1;
    size_t unsigned_val = 10;
    if (signed_val < unsigned_val) {  // -Wsign-compare
        std::cout << "Less" << std::endl;
    }
}

// 警告4: 变量遮蔽
void warning4() {
    int x = 1;
    {
        int x = 2;  // -Wshadow
        std::cout << x << std::endl;
    }
}

// 警告5: 格式字符串
void warning5() {
    std::string s = "Hello";
    printf(s);  // -Wformat-security
    printf("%s\n", s.c_str());  // 正确
}

// 警告6: 严格别名
void warning6() {
    int x = 42;
    float* fp = reinterpret_cast<float*>(&x);  // -Wstrict-aliasing
    *fp = 1.0f;
    std::cout << x << std::endl;
}

// 警告7: 未初始化变量
void warning7() {
    int x;  // -Wuninitialized
    std::cout << x << std::endl;
}

// 警告8: 比较浮点数
void warning8() {
    float a = 0.1f;
    float b = 0.2f;
    if (a + b == 0.3f) {  // -Wfloat-equal
        std::cout << "Equal" << std::endl;
    }
}

int main() {
    return 0;
}
EOF

echo "Testing Compiler Warnings"
echo "========================="
echo ""

# 测试不同的警告级别
for level in Wall Wextra pedantic; do
    echo "=== -W${level} ==="
    g++ -W${level} -std=c++17 warning_examples.cpp -o warning_examples 2>&1 | \
        grep "warning:" | head -20
    echo ""
done

/*
常见警告说明:

1. -Wunused-variable:
   未使用的变量
   修复: 删除变量或使用 [[maybe_unused]]

2. -Wconversion:
   隐式类型转换可能丢失数据
   修复: 显式转换 static_cast<short>()

3. -Wsign-compare:
   有符号与无符号比较
   修复: 使用相同符号类型或static_cast

4. -Wshadow:
   变量遮蔽外层作用域
   修复: 重命名变量

5. -Wformat-security:
   格式字符串不是字面量（安全风险）
   修复: 使用 printf("%s", s.c_str())

6. -Wstrict-aliasing:
   违反严格别名规则
   修复: 使用 union 或 memcpy

7. -Wuninitialized:
   使用未初始化变量
   修复: 初始化变量

8. -Wfloat-equal:
   浮点数精确比较
   修复: 使用近似比较 fabs(a-b) < epsilon

建议:
- 开发: -Wall -Wextra
- 严格: -Wall -Wextra -Wpedantic
- CI/CD: -Wall -Wextra -Werror
*/
```

## 七、总结

### 编译标志选择决策树

```
开始
  |
  ├─ 开发环境?
  |   ├─ Yes → -Og -g -DBUILD_TESTING=ON
  |   └─ No → 继续
  |
  ├─ 需要调试?
  |   ├─ Yes → -O2 -g
  |   └─ No → 继续
  |
  ├─ 目标CPU?
  |   ├─ 已知/统一 → -march=native
  |   ├─ 云环境 → -march=haswell (或相应架构)
  |   └─ 未知/混合 → -march=x86-64 -mtune=generic
  |
  ├─ 追求极致性能?
  |   ├─ Yes → -O3 -march=native -flto (可选PGO)
  |   └─ No → -O2 -march=x86-64
  |
  ├─ 生产环境?
  |   ├─ Yes → -DNDEBUG -fstack-protector-strong
  |   └─ No → 继续
  |
  └─ 需要内存/线程调试?
      ├─ Yes → -fsanitize=address 或 -fsanitize=thread
      └─ No → 完成
```

### 快速参考

```bash
# 日常开发
g++ -Og -g -Wall -Wextra -std=c++17

# Release构建（本地）
g++ -O3 -march=native -flto -DNDEBUG -std=c++17

# Release构建（生产）
g++ -O2 -g -march=x86-64 -flto -DNDEBUG \
    -fstack-protector-strong -std=c++17

# 性能分析（第一步）
g++ -O2 -fprofile-generate=/tmp/pgo -std=c++17
# 运行代表性workload
# 性能分析（第二步）
g++ -O2 -fprofile-use=/tmp/pgo -std=c++17

# 内存调试
g++ -O0 -g -fsanitize=address -fno-omit-frame-pointer \
    -std=c++17

# 线程调试
g++ -O0 -g -fsanitize=thread -std=c++17
```

---

**课程提醒**: 编译标志优化是持续过程。每次只改一个变量，测量效果。生产环境优先考虑稳定性和可调试性，而不是极致性能。

# 编译器优化技术 - 从代码到机器码

## 课程目标

通过本课程，你将：
1. 理解编译器优化原理
2. 掌握常用优化技巧
3. 学习模板元编程
4. 实战：编写高性能C++代码

## 一、编译器优化级别

### 1.1 GCC/Clang优化选项

```bash
# 基础优化级别
-O0    # 无优化 (默认，用于调试)
-O1    # 基础优化
-O2    # 推荐的优化级别 (性能最佳)
-O3    # 激进优化 (可能增加代码大小)
-Os    # 优化代码大小
-Oz    # 更激进的大小优化 (Clang)

# 特定优化
-Ofast # 不符合标准的快速优化
-g     # 保留调试信息
-fPIC  # 位置无关代码

# 链接时优化 (LTO)
-flto  # 链接时优化，跨编译单元优化

# 示例编译命令
g++ -O3 -march=native -flto -o app app.cpp
```

### 1.2 SPTAG的CMakeLists优化

```cmake
# AnnService/CMakeLists.txt

# Release模式
set(CMAKE_BUILD_TYPE Release)

# 优化标志
set(CMAKE_CXX_FLAGS_RELEASE "${CMAKE_CXX_FLAGS_RELEASE} -O3 -march=native -DNDEBUG")

# 启用链接时优化
set(CMAKE_INTERPROCEDURAL_OPTIMIZATION TRUE)

# 特定优化
if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(SPTAG PRIVATE
        -Wall                # 所有警告
        -Wextra              # 额外警告
        -Werror              # 警告视为错误
        -ffast-math          # 快速数学运算
        -funroll-loops       # 循环展开
        -finline-functions   # 函数内联
        -fomit-frame-pointer # 省略帧指针
    )
endif()

# 特定指令集
if(CMAKE_SYSTEM_PROCESSOR MATCHES "x86_64")
    target_compile_options(SPTAG PRIVATE
        -mavx2               # AVX2
        -mfma                # FMA
        -mavx512f            # AVX-512 (如果支持)
    )
endif()
```

## 二、内联函数

### 2.1 内联的优势

```cpp
// 非内联函数
float ComputeDistance(const float* a, const float* b, int dim) {
    float sum = 0.0f;
    for (int i = 0; i < dim; i++) {
        float diff = a[i] - b[i];
        sum += diff * diff;
    }
    return sum;
}

// 调用 (有函数调用开销)
void Query1() {
    float dist = ComputeDistance(query, vector, 128);
}

// 内联函数 (关键字: inline)
inline float ComputeDistanceInline(const float* a, const float* b, int dim) {
    float sum = 0.0f;
    for (int i = 0; i < dim; i++) {
        float diff = a[i] - b[i];
        sum += diff * diff;
    }
    return sum;
}

// 调用 (无函数调用开销)
void Query2() {
    float dist = ComputeDistanceInline(query, vector, 128);
    // 编译器直接展开函数体，避免调用开销
}

// 性能对比:
// - 非内联: ~100ns (包含调用开销)
// - 内联: ~90ns (避免调用开销)
// - 编译器-O2优化后自动内联: ~85ns
```

### 2.2 内联决策

**何时使用内联**：

```cpp
// ✅ 适合内联
inline float Square(float x) {
    return x * x;
}

inline float L2DistanceSimple(const float* a, const float* b) {
    float diff = a[0] - b[0];
    return diff * diff;
}

// ❌ 不适合内联 (大函数)
inline void ProcessLargeArray(float* data, int size) {
    for (int i = 0; i < size; i++) {
        // 复杂处理...
    }
    // 函数体太大，内联会增加代码大小
}

// 编译器会自动决定是否内联
// 可以使用__attribute__((always_inline))强制内联
__attribute__((always_inline))
float ForceInline(float x) {
    return x * x;
}
```

## 三、循环优化

### 3.1 循环展开

```cpp
// 原始循环
void SumArray(const float* a, const float* b, float* result, int n) {
    for (int i = 0; i < n; i++) {
        result[i] = a[i] + b[i];
    }
}

// 手动展开 (4x)
void SumArrayUnrolled(const float* a, const float* b, float* result, int n) {
    int i = 0;
    int n4 = n & ~3;  // 对齐到4的倍数

    // 4个元素一组
    for (; i < n4; i += 4) {
        result[i + 0] = a[i + 0] + b[i + 0];
        result[i + 1] = a[i + 1] + b[i + 1];
        result[i + 2] = a[i + 2] + b[i + 2];
        result[i + 3] = a[i + 3] + b[i + 3];
    }

    // 处理剩余元素
    for (; i < n; i++) {
        result[i] = a[i] + b[i];
    }

    // 优势:
    // - 减少循环控制开销 (分支预测)
    // - 增加指令级并行
    // - 提升性能 ~10-20%
}

// 编译器自动展开
// g++ -O3 -funroll-loops
```

### 3.2 循环交换

```cpp
// 矩阵乘法: C = A × B
void MatrixMultiplyNaive(float** C, float** A, float** B, int N) {
    for (int i = 0; i < N; i++) {          // 行
        for (int j = 0; j < N; j++) {      // 列
            float sum = 0.0f;
            for (int k = 0; k < N; k++) {  // 累加
                sum += A[i][k] * B[k][j];
            }
            C[i][j] = sum;
        }
    }
    // 问题: 访问B[k][j]时跳跃内存访问
    // Cache效率低
}

// 优化: 交换j和k循环
void MatrixMultiplyOptimized(float** C, float** A, float** B, int N) {
    for (int i = 0; i < N; i++) {
        for (int k = 0; k < N; k++) {  // 交换
            float temp = A[i][k];
            for (int j = 0; j < N; j++) {
                C[i][j] += temp * B[k][j];  // 顺序访问B[k][j]
            }
        }
    }
    // 优势: 提升Cache效率
    // 性能提升: 2-3x
}
```

### 3.3 循环融合

```cpp
// 原始: 多次遍历数组
void ProcessArrays(float* data, int n) {
    // 第一次遍历
    for (int i = 0; i < n; i++) {
        data[i] *= 2.0f;
    }

    // 第二次遍历
    for (int i = 0; i < n; i++) {
        data[i] += 1.0f;
    }

    // 第三次遍历
    for (int i = 0; i < n; i++) {
        data[i] = sqrtf(data[i]);
    }
    // 问题: 3次遍历，Cache利用率低
}

// 优化: 融合为一次遍历
void ProcessArraysFused(float* data, int n) {
    for (int i = 0; i < n; i++) {
        data[i] *= 2.0f;
        data[i] += 1.0f;
        data[i] = sqrtf(data[i]);
    }
    // 优势: 只需1次遍历
    // 性能提升: 3x (减少内存访问)
}
```

## 四、模板元编程

### 4.1 编译期计算

```cpp
// 编译期计算阶乘
template<int N>
struct Factorial {
    static const int value = N * Factorial<N - 1>::value;
};

template<>
struct Factorial<0> {
    static const int value = 1;
};

// 使用
int x = Factorial<5>::value;  // 编译期计算为120
// 生成的代码等同于: int x = 120;

// 运行时计算 (慢)
int FactorialRuntime(int n) {
    if (n == 0) return 1;
    return n * FactorialRuntime(n - 1);
}

// 性能对比:
// - 模板版本: 0ns (编译期完成)
// - 运行时版本: ~100ns
```

### 4.2 编译期分支

```cpp
// 编译期选择优化路径
template<typename T>
struct TypeInfo {
    static const bool is_float = std::is_floating_point<T>::value;
    static const bool is_int = std::is_integral<T>::value;
};

template<typename T>
T Process(T value) {
    if constexpr (TypeInfo<T>::is_float) {
        // 浮点数优化路径
        return value * 2.0f + sqrtf(value);
    } else if constexpr (TypeInfo<T>::is_int) {
        // 整数优化路径
        return value * 2 + (value >> 1);
    } else {
        return value;
    }
    // if constexpr在编译期选择分支
    // 生成的代码只包含选中的分支
}

// 对比运行时分支
template<typename T>
T ProcessRuntime(T value) {
    if (std::is_floating_point<T>::value) {
        return value * 2.0f + sqrtf(value);
    } else {
        return value * 2;
    }
    // 两个分支都会编译，运行时选择
}

// 性能:
// - if constexpr: 无分支预测开销
// - 运行时if: 有分支预测开销
```

### 4.3 SPTAG中的模板优化

```cpp
// 距离计算的模板特化
template<typename T>
struct Distance {
    static float Compute(const T* a, const T* b, int dim) {
        float sum = 0.0f;
        for (int i = 0; i < dim; i++) {
            float diff = (float)(a[i] - b[i]);
            sum += diff * diff;
        }
        return sum;
    }
};

// float特化: SIMD优化
template<>
struct Distance<float> {
    static float Compute(const float* a, const float* b, int dim) {
        // 使用AVX2
        __m256 sum = _mm256_setzero_ps();
        int i = 0;
        int dim8 = dim & ~7;

        for (; i < dim8; i += 8) {
            __m256 va = _mm256_loadu_ps(a + i);
            __m256 vb = _mm256_loadu_ps(b + i);
            __m256 diff = _mm256_sub_ps(va, vb);
            sum = _mm256_add_ps(sum, _mm256_mul_ps(diff, diff));
        }

        float result = hsum_ps_scalar(sum);
        for (; i < dim; i++) {
            float diff = a[i] - b[i];
            result += diff * diff;
        }

        return result;
    }
};

// int8_t特化: 专用优化
template<>
struct Distance<int8_t> {
    static float Compute(const int8_t* a, const int8_t* b, int dim) {
        int sum = 0;
        for (int i = 0; i < dim; i++) {
            int diff = a[i] - b[i];
            sum += diff * diff;
        }
        return (float)sum;
    }
};

// 使用
template<typename T>
void SearchDataset(const T* dataset, const T* query, int n, int dim) {
    // 编译期选择最优实现
    for (int i = 0; i < n; i++) {
        float dist = Distance<T>::Compute(query, dataset + i * dim, dim);
        // ...
    }
}
```

## 五、内存优化

### 5.1 对象池优化

```cpp
// 频繁分配的小对象
struct SmallObject {
    int data[16];
};

// 频繁分配/释放 (慢)
void FrequentAllocationBad() {
    for (int i = 0; i < 1000000; i++) {
        SmallObject* obj = new SmallObject();
        // 使用obj...
        delete obj;
    }
    // 问题: 频繁malloc/free
}

// 对象池优化 (快)
class ObjectPool {
private:
    std::vector<std::unique_ptr<SmallObject>> m_pool;
    std::vector<SmallObject*> m_free_list;

public:
    ObjectPool(size_t pool_size) {
        m_pool.reserve(pool_size);
        m_free_list.reserve(pool_size);

        for (size_t i = 0; i < pool_size; i++) {
            auto obj = std::make_unique<SmallObject>();
            m_free_list.push_back(obj.get());
            m_pool.push_back(std::move(obj));
        }
    }

    SmallObject* Allocate() {
        if (m_free_list.empty()) {
            return new SmallObject();  // Fallback
        }

        auto obj = m_free_list.back();
        m_free_list.pop_back();
        return obj;
    }

    void Free(SmallObject* obj) {
        m_free_list.push_back(obj);
    }
};

void FrequentAllocationGood() {
    ObjectPool pool(1000);

    for (int i = 0; i < 1000000; i++) {
        SmallObject* obj = pool.Allocate();
        // 使用obj...
        pool.Free(obj);
    }
    // 性能提升: ~10x
}
```

### 5.2 SOA优化

```cpp
// AoS (Array of Structures)
struct ParticleAoS {
    float x, y, z;
    float vx, vy, vz;
    float mass;

    void Update(float dt) {
        x += vx * dt;
        y += vy * dt;
        z += vz * dt;
    }
};

std::vector<ParticleAoS> particles;

// SOA (Structure of Arrays)
struct ParticleSoA {
    std::vector<float> x, y, z;
    std::vector<float> vx, vy, vz;
    std::vector<float> mass;

    void Update(float dt) {
        for (size_t i = 0; i < x.size(); i++) {
            x[i] += vx[i] * dt;
            y[i] += vy[i] * dt;
            z[i] += vz[i] * dt;
        }
    }
};

// SOA优势: SIMD友好
void UpdateSIMD(ParticleSoA& particles, float dt) {
    __m256 dt_vec = _mm256_set1_ps(dt);

    size_t i = 0;
    size_t n = particles.x.size() & ~7;

    for (; i < n; i += 8) {
        __m256 x = _mm256_loadu_ps(particles.x.data() + i);
        __m256 vx = _mm256_loadu_ps(particles.vx.data() + i);

        x = _mm256_add_ps(x, _mm256_mul_ps(vx, dt_vec));

        _mm256_storeu_ps(particles.x.data() + i, x);

        // 对y和z做同样操作
    }
}
```

## 六、实战技巧

### 6.1 性能分析驱动优化

```bash
# 1. 编译带调信息的Release版本
g++ -O3 -g -o app app.cpp

# 2. 使用perf分析
perf record ./app
perf report

# 3. 查看热点函数
perf report --stdio | head -30

# 4. 针对性优化热点函数
```

### 6.2 编译器优化报告

```bash
# Clang优化报告
clang++ -O3 -Rpass=loop-vectorize -Rpass=inline -o app app.cpp

# GCC优化报告
g++ -O3 -fopt-info -o app app.cpp

# 查看生成的汇编
g++ -O3 -S -o app.s app.cpp
cat app.s | grep -A 20 "ComputeDistance"
```

## 七、实战练习

### 练习1: 优化距离计算

```cpp
// 优化前的版本
float ComputeDistanceSlow(const float* a, const float* b, int dim) {
    float sum = 0.0f;
    for (int i = 0; i < dim; i++) {
        float diff = a[i] - b[i];
        sum += diff * diff;
    }
    return sum;
}

// TODO: 优化
// 1. 使用SIMD
// 2. 循环展开
// 3. 内联函数
```

### 练习2: 模板元编程

```cpp
// 编译期计算斐波那契数列
template<int N>
struct Fibonacci {
    static const int value = /* TODO */;
};

// 测试
static_assert(Fibonacci<10>::value == 55);
```

### 练习3: 对比优化效果

```bash
#!/bin/bash
# benchmark.sh

for opt in "-O0" "-O1" "-O2" "-O3" "-Ofast"; do
    echo "Testing optimization: $opt"

    g++ $opt -o benchmark benchmark.cpp
    ./benchmark

    echo "---"
done
```

## 八、总结

### 关键要点

1. **编译器优化**是性能的基础
2. **内联**避免函数调用开销
3. **循环优化**提升指令级并行
4. **模板元编程**编译期计算
5. **数据布局**影响Cache效率

### 优化检查清单

```markdown
## 优化检查清单

### 编译选项:
- [ ] 使用-O2或-O3
- [ ] 启用-march=native
- [ ] 启用-flto (LTO)
- [ ] 测试-Ofast (非标准)

### 代码优化:
- [ ] 关键函数标记inline
- [ ] 循环展开
- [ ] 循环交换/融合
- [ ] 使用模板特化

### 内存优化:
- [ ] 使用对象池
- [ ] SOA布局
- [ ] 内存对齐
- [ ] 避免false sharing
```

### 扩展资源

- [GCC Optimization Options](https://gcc.gnu.org/onlinedocs/gcc/Optimize-Options.html)
- [Clang Optimization Guide](https://clang.llvm.org/docs/UsersManual.html#optimization-flags)

---

**课程提醒**: 编译器优化是高性能编程的基础。理解编译器能做什么和不能做什么，才能写出真正高效的代码。

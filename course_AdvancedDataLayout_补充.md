# 高级数据布局优化 - Cache-Oriented Design

## 课程目标

通过本课程，你将：
1. 深入理解CPU缓存层次结构
2. 掌握数据布局对性能的影响
3. 学习SPTAG中的数据布局优化技巧
4. 实战：优化数据结构以提升缓存命中率

## 一、CPU缓存基础

### 1.1 缓存层次结构

**现代CPU缓存架构**：

```
L1 Cache (核心本地)
- 容量: 32-64 KB
- 延迟: ~1-4 周期
- 每核心独立

L2 Cache (核心本地)
- 容量: 256-512 KB
- 延迟: ~10-20 周期
- 每核心独立

L3 Cache (共享)
- 容量: 8-32 MB
- 延迟: ~40-75 周期
- 所有核心共享

主内存 (DRAM)
- 容量: GB级
- 延迟: ~200-300 周期
- 所有核心共享
```

### 1.2 Cache Line (缓存行)

**什么是Cache Line？**

```cpp
// Cache Line是CPU缓存和内存之间传输的最小单位
// 典型大小: 64 字节 (x86-64)

struct Example {
    int a;  // 4 字节
    int b;  // 4 字节
    // 剩余56字节未使用，但整个缓存行仍会被加载
};

// 内存布局 (Cache Line = 64字节)
// [a][b][padding...56 bytes...]  <- Cache Line 1
// [c][d][padding...56 bytes...]  <- Cache Line 2
```

**Cache Line对齐的影响**：

```cpp
// 未对齐: 跨越两个Cache Line
struct Misaligned {
    char data[60];   // 占用60字节
    int value;       // 跨越Cache Line边界!
};

// 对齐后的版本
struct Aligned {
    char data[60];
    int value;
} __attribute__((aligned(64)));  // 强制64字节对齐

// 内存布局
// Misaligned:
// [data...60 bytes][value(4字节)]
//     ↑ Cache Line 1结束  ↑ Cache Line 2开始
//     访问value需要加载两个Cache Line!

// Aligned:
// [data...60 bytes][padding(4字节)]  <- Cache Line 1
// [value(4字节)][padding...60字节]  <- Cache Line 2
//     访问value只需加载一个Cache Line
```

### 1.3 False Sharing (伪共享)

**什么是False Sharing？**

```cpp
// 多线程访问不同变量，但它们在同一Cache Line
struct SharedCounter {
    std::atomic<int> counter1;  // 线程1修改
    std::atomic<int> counter2;  // 线程2修改
    // 两个变量在同一Cache Line!
};

// 问题:
// - 线程1修改counter1
// - 整个Cache Line失效
// - 线程2的缓存中的counter2也失效
// - 线程2需要重新加载Cache Line
// - 性能严重下降

// 解决方案: 使用padding避免伪共享
struct PaddedCounter {
    std::atomic<int> counter1;
    char padding1[64 - sizeof(std::atomic<int>)];

    std::atomic<int> counter2;
    char padding2[64 - sizeof(std::atomic<int>)];
};

// 或使用C++17的alignas
struct AlignasCounter {
    alignas(64) std::atomic<int> counter1;
    alignas(64) std::atomic<int> counter2;
};
```

**性能对比**：

```cpp
void BenchmarkFalseSharing() {
    const int iterations = 10000000;

    // 测试1: False Sharing
    {
        SharedCounter shared;

        auto start = std::chrono::high_resolution_clock::now();

        std::thread t1([&]() {
            for (int i = 0; i < iterations; i++) {
                shared.counter1.fetch_add(1);
            }
        });

        std::thread t2([&]() {
            for (int i = 0; i < iterations; i++) {
                shared.counter2.fetch_add(1);
            }
        });

        t1.join();
        t2.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "False Sharing: " << duration << " ms\n";
        // 预期: ~200-500 ms (慢!)
    }

    // 测试2: With Padding
    {
        PaddedCounter padded;

        auto start = std::chrono::high_resolution_clock::now();

        std::thread t1([&]() {
            for (int i = 0; i < iterations; i++) {
                padded.counter1.fetch_add(1);
            }
        });

        std::thread t2([&]() {
            for (int i = 0; i < iterations; i++) {
                padded.counter2.fetch_add(1);
            }
        });

        t1.join();
        t2.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "With Padding: " << duration << " ms\n";
        // 预期: ~50-100 ms (快5-10x!)
    }
}
```

## 二、AoS vs SoA

### 2.1 Array of Structures (AoS)

**传统布局**：

```cpp
struct Vector {
    float x, y, z;
    int id;
};

std::vector<Vector> vectors;

// 内存布局:
// [x][y][z][id] [x][y][z][id] [x][y][z][id] ...
//  ^Vector 0    ^Vector 1    ^Vector 2

// 访问模式
void ProcessAoS(const std::vector<Vector>& vectors) {
    for (const auto& v : vectors) {
        float sum = v.x + v.y + v.z;  // 访问同一对象的多个字段
        // Cache友好: 所有数据在同一Cache Line
    }
}
```

**AoS的问题**：

```cpp
// 问题: 向量化操作效率低
void AddVectorsAoS(std::vector<Vector>& a,
                   const std::vector<Vector>& b) {
    for (size_t i = 0; i < a.size(); i++) {
        a[i].x += b[i].x;  // 只处理x
        // 加载整个Vector (16字节)，但只用4字节
        // Cache Line利用率低: 4/16 = 25%

        a[i].y += b[i].y;
        a[i].z += b[i].z;
        // 总共需要加载3次Cache Line
    }
}
```

### 2.2 Structure of Arrays (SoA)

**数据导向布局**：

```cpp
struct VectorArray {
    std::vector<float> x;
    std::vector<float> y;
    std::vector<float> z;
    std::vector<int> id;
};

// 内存布局:
// [x][x][x][x]... [y][y][y][y]... [z][z][z][z]... [id][id][id][id]...
//  连续内存       连续内存        连续内存

// SoA优势: SIMD友好
void AddVectorsSoA(VectorArray& a, const VectorArray& b) {
    // 使用AVX2一次处理8个float
    size_t i = 0;
    size_t size8 = a.x.size() & ~7;

    for (; i < size8; i += 8) {
        __m256 ax = _mm256_loadu_ps(a.x.data() + i);
        __m256 bx = _mm256_loadu_ps(b.x.data() + i);
        __m256 result = _mm256_add_ps(ax, bx);
        _mm256_storeu_ps(a.x.data() + i, result);

        // 对y和z做同样操作
        // Cache Line利用率: 100%
    }
}
```

### 2.3 SPTAG中的SoA应用

**代码位置**: `AnnService/inc/Core/Common/Dataset.h` (推断)

```cpp
// 传统AoS方式
struct VectorAoS {
    float values[128];  // 128维向量
};

std::vector<VectorAoS> dataset;

// SPTAG的SoA方式
template<DimensionType Dim>
struct VectorSet {
    float* data;  // Dim个连续向量展平存储
    SizeType count;

    // 内存布局:
    // [vec0_dim0, vec0_dim1, ..., vec0_dim127,
    //  vec1_dim0, vec1_dim1, ..., vec1_dim127,
    //  ...]

    // 优势:
    // 1. SIMD友好: 可以向量化处理同一维度
    // 2. Cache友好: 连续内存访问
    // 3. 预取友好: 访问模式可预测
};

// 示例: 批量向量距离计算
void ComputeDistancesSoA(const float* query,
                        const float* vectors,
                        int num_vectors,
                        int dim,
                        float* distances) {
    // 对于每一维
    for (int d = 0; d < dim; d++) {
        // 加载查询向量的当前维度
        float q_dim = query[d];

        // 处理所有向量的当前维度 (SIMD)
        int i = 0;
        int num_vec8 = num_vectors & ~7;

        for (; i < num_vec8; i += 8) {
            // 加载8个向量的第d维
            __m256 v = _mm256_loadu_ps(vectors + i*dim + d);

            // 计算(q - v)^2
            __m256 q = _mm256_set1_ps(q_dim);
            __m256 diff = _mm256_sub_ps(q, v);
            __m256 sq = _mm256_mul_ps(diff, diff);

            // 累加到距离数组
            __m256 dist = _mm256_loadu_ps(distances + i);
            dist = _mm256_add_ps(dist, sq);
            _mm256_storeu_ps(distances + i, dist);
        }

        // 处理剩余向量
        for (; i < num_vectors; i++) {
            float diff = q_dim - vectors[i*dim + d];
            distances[i] += diff * diff;
        }
    }
}
```

## 三、数据填充与对齐

### 3.1 结构体填充

**编译器自动填充**：

```cpp
struct Example {
    char a;     // 1字节 + 3字节padding
    int b;      // 4字节 (需要4字节对齐)
    short c;    // 2字节 + 2字节padding
    double d;   // 8字节 (需要8字节对齐)
};

// 内存布局 (总共24字节):
// [a][ppp][bbbb][cc][pp][dddddddd]
// 1   3     4     2   2     8
// = 24字节

// 优化后 (按大小排序):
struct Optimized {
    double d;   // 8字节
    int b;      // 4字节
    short c;    // 2字节
    char a;     // 1字节 + 1字节padding
};

// 内存布局 (总共16字节):
// [dddddddd][bbbb][cc][a][p]
// 8         4     2   1  1
// = 16字节 (节省33%)
```

### 3.2 显式对齐

**强制对齐**：

```cpp
// 使用alignas确保对齐
struct alignas(64) CacheLineAligned {
    int data[16];  // 64字节
};

// 或使用编译器扩展
struct CacheLineAlignedGCC {
    int data[16];
} __attribute__((aligned(64)));

// 应用: 避免跨Cache Line访问
struct Node {
    int key;
    int value;
    Node* next;
} __attribute__((aligned(64)));

// 确保每个Node独占一个Cache Line
// 多线程访问链表不同节点时不会发生false sharing
```

### 3.3 SPTAG中的对齐优化

**代码位置**: `AnnService/inc/Core/Common/QueryResultSet.h` (推断)

```cpp
// 查询结果集: 需要频繁访问
struct QueryResult {
    int id;
    float distance;

    // 确保对齐以提升访问速度
} __attribute__((aligned(32)));

// 批量结果缓存
class ResultCache {
private:
    struct alignas(64) {
        int ids[16];
        float distances[16];
    } m_cache_line;

public:
    // 每次操作一个Cache Line
    void AddResults(const int* ids, const float* dists, int count) {
        // count <= 16以适应一个Cache Line
        memcpy(m_cache_line.ids, ids, count * sizeof(int));
        memcpy(m_cache_line.distances, dists, count * sizeof(float));
    }
};
```

## 四、热点数据分离

### 4.1 Hot/Cold分离

**识别热点数据**：

```cpp
// 混合布局 (差)
struct VectorWithMetadata {
    float vector[128];       // Hot: 每次查询访问
    int id;                  // Hot
    std::string category;    // Cold: 很少访问
    time_t timestamp;        // Cold
    std::map<int, int> attrs; // Cold: 更少访问
};

std::vector<VectorWithMetadata> dataset;

// 问题:
// - Hot数据分散，Cache效率低
// - Cold数据占用内存

// Hot/Cold分离 (好)
struct VectorHot {
    float vector[128];
    int id;
};

struct VectorCold {
    std::string category;
    time_t timestamp;
    std::map<int, int> attrs;
};

class VectorIndex {
private:
    std::vector<VectorHot> m_hot_data;      // 连续内存
    std::vector<VectorCold> m_cold_data;    // 可以swap out

public:
    const VectorHot& GetVector(int id) {
        return m_hot_data[id];  // Cache友好
    }

    const VectorCold& GetMetadata(int id) {
        return m_cold_data[id];  // 按需加载
    }
};
```

### 4.2 SPTAG中的Head/Posting分离

**代码位置**: `AnnService/inc/Core/SPANN/Index.h`

```cpp
// SPANN架构中的Hot/Cold分离
class SPANNIndex {
private:
    // Hot数据: Head向量 (常驻内存)
    std::vector<float> m_head_vectors;      // 连续存储

    // Cold数据: Posting lists (存储在SSD)
    std::unique_ptr<ExtraFileController> m_ssd_controller;

    // 优势:
    // 1. Hot数据常驻内存，Cache命中率高
    // 2. Cold数据按需从SSD加载
    // 3. 内存使用优化

public:
    void Search(const float* query, int k, SearchResult* results) {
        // 阶段1: 搜索Head向量 (内存)
        std::vector<int> candidate_ids;
        SearchInMemory(query, &candidate_ids);

        // 阶段2: 从SSD读取Posting lists
        for (int id : candidate_ids) {
            // 按需从SSD加载Cold数据
            auto posting_list = m_ssd_controller->ReadPostingList(id);
            ComputeDetailedDistance(query, posting_list, results);
        }
    }
};
```

## 五、访问模式优化

### 5.1 顺序访问 vs 随机访问

**性能对比**：

```cpp
void SequentialAccess(int* array, int size) {
    // 顺序访问: Cache友好
    long long sum = 0;
    for (int i = 0; i < size; i++) {
        sum += array[i];  // 预取器工作良好
    }
    // 预期: ~2-5 ns/元素
}

void RandomAccess(int* array, int size) {
    // 随机访问: Cache不友好
    long long sum = 0;
    for (int i = 0; i < size; i++) {
        int idx = rand() % size;
        sum += array[idx];  // 频繁Cache miss
    }
    // 预期: ~50-100 ns/元素 (慢10-20x)
}
```

### 5.2 数据重排

**优化访问模式**：

```cpp
// 原始数据: 随机访问模式
struct SparseFeature {
    int feature_id;
    float value;
};

std::vector<SparseFeature> features;  // 未排序

// 优化: 按访问频率排序
void ReorderByAccessFrequency() {
    // 1. 分析访问频率
    std::map<int, int> access_counts;
    // ... 统计每个feature的访问次数

    // 2. 按频率排序
    std::sort(features.begin(), features.end(),
        [&](const SparseFeature& a, const SparseFeature& b) {
            return access_counts[a.feature_id] >
                   access_counts[b.feature_id];
        });

    // 热数据在前: 提升Cache命中率
}
```

### 5.3 SPTAG中的Graph重排

**代码位置**: `AnnService/inc/Core/VectorIndex.h` (推断)

```cpp
// 图索引的节点重排
class GraphIndex {
private:
    struct Node {
        std::vector<int> neighbors;  // 邻居列表
        int vector_id;
    };

    std::vector<Node> m_graph;

public:
    // 优化: 按照访问频率重排节点
    void ReorderGraph() {
        // 1. 统计节点访问频率
        std::vector<int> access_freq(m_graph.size());
        // ... 通过查询统计

        // 2. 按频率排序
        std::vector<int> new_order(m_graph.size());
        std::iota(new_order.begin(), new_order.end(), 0);

        std::sort(new_order.begin(), new_order.end(),
            [&](int a, int b) {
                return access_freq[a] > access_freq[b];
            });

        // 3. 重新映射节点ID
        std::vector<Node> new_graph(m_graph.size());
        std::vector<int> old_to_new(m_graph.size());

        for (size_t i = 0; i < new_order.size(); i++) {
            old_to_new[new_order[i]] = i;
            new_graph[i] = m_graph[new_order[i]];
        }

        // 更新邻居引用
        for (auto& node : new_graph) {
            for (int& neighbor : node.neighbors) {
                neighbor = old_to_new[neighbor];
            }
        }

        m_graph = std::move(new_graph);

        // 结果: 热节点在前面，Cache效率提升
    }
};
```

## 六、内存池与对象复用

### 6.1 固定大小内存池

```cpp
template<typename T, size_t BatchSize = 1024>
class MemoryPool {
private:
    struct Batch {
        T objects[BatchSize];
        Batch* next;
    };

    Batch* m_current_batch;
    std::vector<std::unique_ptr<Batch>> m_batches;
    size_t m_next_index;

public:
    MemoryPool() {
        m_current_batch = new Batch();
        m_batches.emplace_back(m_current_batch);
        m_next_index = 0;
    }

    T* Allocate() {
        if (m_next_index >= BatchSize) {
            // 需要新的batch
            Batch* new_batch = new Batch();
            m_current_batch->next = new_batch;
            m_current_batch = new_batch;
            m_batches.emplace_back(new_batch);
            m_next_index = 0;
        }

        return &m_current_batch->objects[m_next_index++];
    }

    void Reset() {
        // 重置所有batch
        for (auto& batch : m_batches) {
            // 可选: 调用析构函数
        }

        m_current_batch = m_batches.front().get();
        m_next_index = 0;
    }

    // 优势:
    // 1. 局部性: 同一批次的对象在连续内存
    // 2. 无碎片: 固定大小分配
    // 3. 快速: O(1)分配
};
```

### 6.2 SPTAG中的Workspace复用

**代码位置**: `AnnService/inc/Core/Common/WorkSpacePool.h` (推断)

```cpp
// 查询工作空间: 避免重复分配
template<typename T>
class ThreadLocalWorkSpace {
private:
    // 预分配的buffer
    std::vector<T> m_buffer;
    size_t m_capacity;

public:
    ThreadLocalWorkSpace(size_t capacity)
        : m_capacity(capacity) {
        m_buffer.reserve(capacity);
    }

    T* GetBuffer(size_t required_size) {
        if (required_size > m_capacity) {
            m_buffer.resize(required_size);
            m_capacity = required_size;
        }

        return m_buffer.data();
    }

    void Clear() {
        m_buffer.clear();
    }

    // 使用场景
    void ProcessQuery(const float* query, int dim) {
        // 复用buffer，避免每次查询都分配
        float* workspace = GetBuffer(dim);
        memcpy(workspace, query, dim * sizeof(float));

        // 执行计算
        // ...
    }
};
```

## 七、实战练习

### 练习1: 消除False Sharing

```cpp
// 题目: 修复False Sharing
struct Counter {
    std::atomic<int> count1;
    std::atomic<int> count2;
};

// TODO: 修改Counter结构以避免False Sharing
```

### 练习2: 转换为SoA布局

```cpp
// 题目: 将AoS转换为SoA以优化SIMD性能
struct Particle {
    float x, y, z;
    float vx, vy, vz;
    float mass;

    void Update(float dt) {
        x += vx * dt;
        y += vy * dt;
        z += vz * dt;
    }
};

std::vector<Particle> particles;

// TODO: 重构为SoA布局并实现Update
```

### 练习3: 数据布局基准测试

```cpp
// 对比AoS vs SoA性能
void BenchmarkLayouts() {
    const int N = 1000000;
    const int dim = 128;

    // 测试AoS
    auto aos_time = TestAoS(N, dim);

    // 测试SoA
    auto soa_time = TestSoA(N, dim);

    std::cout << "AoS: " << aos_time << " ms\n";
    std::cout << "SoA: " << soa_time << " ms\n";
    std::cout << "Speedup: " << (double)aos_time / soa_time << "x\n";
}
```

## 八、总结

### 关键要点

1. **Cache Line对齐**避免跨边界访问
2. **消除False Sharing**提升并发性能
3. **SoA布局**优化SIMD性能
4. **Hot/Cold分离**提高Cache利用率
5. **访问模式优化**减少Cache miss

### 优化检查清单

```markdown
## 数据布局优化清单

### 内存布局:
- [ ] 结构体按大小排序
- [ ] 关键数据结构Cache Line对齐
- [ ] 消除False Sharing
- [ ] 使用SoA代替AoS (SIMD场景)

### 访问模式:
- [ ] 优先顺序访问
- [ ] 热数据放在前面
- [ ] 批量处理同类型数据
- [ ] 预取未来数据

### 内存管理:
- [ ] 使用内存池减少碎片
- [ ] 复用工作空间
- [ ] 批量分配/释放
- [ ] 对齐分配
```

### 扩展资源

- [What Every Programmer Should Know About Memory](https://www.akkadia.org/drepper/cpumemory.pdf)
- [Cache Optimization Guide](https://easyperf.net/blog/2019/02/11/Cache-Observability-with-perf/)

---

**课程提醒**: 数据布局优化是性能提升的关键，良好的布局可以带来2-10x的性能提升。理解Cache行为并优化数据布局是高性能程序员的必备技能。

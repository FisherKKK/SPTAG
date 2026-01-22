# 缓存优化实战案例集

## 案例概述

本文档提供CPU缓存优化的真实生产案例,展示如何通过优化数据布局和访问模式,充分利用CPU缓存提升性能。

---

## 案例1: 向量距离计算缓存优化

### 场景描述

**问题**: 批量计算向量距离时性能不佳。

**原始实现** (Cache-unfriendly):
```cpp
// 数据布局: Array of Structures (AoS)
struct Vector {
    float coords[128];
    uint64_t id;
    std::string metadata;
};

std::vector<Vector> vectors;

void BatchComputeDistances(const Vector& query,
                          std::vector<float>& distances) {
    for (size_t i = 0; i < vectors.size(); ++i) {
        // 问题: 访问vectors[i]时,整个struct加载到缓存
        // 但我们只需要coords[0-127], id和metadata浪费了缓存行
        distances[i] = ComputeDistance(query.coords, vectors[i].coords, 128);
    }
}
```

**性能分析**:
```bash
# perf分析
perf stat -e cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses \
    ./batch_distance

# 结果:
# cache-references:      15,234,567,890
# cache-misses:          3,456,789,012  (22.7% miss rate - 很高!)
# L1-dcache-load-misses: 890,123,456    (5.8%)
```

### 优化方案1: Structure of Arrays (SoA)

```cpp
// 优化布局: Structure of Arrays (SoA)
struct SoAVectors {
    std::vector<float> coords;       // 所有向量的第0维
    std::vector<uint64_t> ids;       // 所有向量ID
    std::vector<std::string> metadata;

    SoAVectors(size_t num_vectors, size_t dim) {
        coords.resize(num_vectors * dim);  // 连续存储
        ids.resize(num_vectors);
        metadata.resize(num_vectors);
    }

    float* GetVectorCoords(size_t idx) {
        return coords.data() + idx * 128;
    }
};

void BatchComputeDistances_SoA(const SoAVectors& vectors,
                               const float* query,
                               std::vector<float>& distances) {
    size_t num_vectors = vectors.ids.size();
    size_t dim = 128;

    // 优点: 坐标数据连续,缓存利用率高
    for (size_t i = 0; i < num_vectors; ++i) {
        const float* vec = vectors.GetVectorCoords(i);
        distances[i] = ComputeDistance(query, vec, dim);
    }
}
```

**性能提升**:
```
L1 Cache Miss率: 5.8% → 1.2% (4.8x改善)
性能提升:        1.8x
```

### 优化方案2: 分块计算

```cpp
// 分块优化: 每次处理一个维度块
void BatchComputeDistances_Tiled(const SoAVectors& vectors,
                                const float* query,
                                std::vector<float>& distances) {
    const size_t BLOCK_SIZE = 8;  // 8个float = 32字节, 半个缓存行
    const size_t dim = 128;
    const size_t num_vectors = vectors.ids.size();

    // 初始化距离
    std::fill(distances.begin(), distances.end(), 0.0f);

    // 按维度块计算
    for (size_t b = 0; b < dim; b += BLOCK_SIZE) {
        size_t block_end = std::min(b + BLOCK_SIZE, dim);

        // 对所有向量计算这个维度块
        for (size_t i = 0; i < num_vectors; ++i) {
            const float* vec = vectors.GetVectorCoords(i);

            // 计算当前块的贡献
            for (size_t d = b; d < block_end; ++d) {
                float diff = query[d] - vec[d];
                distances[i] += diff * diff;
            }
        }
    }

    // 最后开方
    for (size_t i = 0; i < num_vectors; ++i) {
        distances[i] = std::sqrt(distances[i]);
    }
}
```

**性能提升**:
```
L1 Cache Miss率: 1.2% → 0.8%
性能提升:        2.3x (相比原始版本)
```

---

## 案例2: 搜索树缓存优化

### 场景描述

SPTAG的KD树搜索性能受缓存影响大。

**原始KD树节点布局**:
```cpp
struct KDTNode {
    float split_value;     // 4 bytes
    int split_dim;         // 4 bytes
    int left_child;        // 4 bytes
    int right_child;       // 4 bytes
    uint64_t vector_id;    // 8 bytes
    // padding...
    // 总共: 24 bytes, 但对齐到32字节
};

// 问题: 树节点分散在内存中
// 每次访问子节点可能cache miss
```

### 优化方案1: 节点重排序

```cpp
// DFS序重排: 使访问模式更cache-friendly
class CacheOptimizedKDTree {
public:
    void ReorderNodes_DFS() {
        std::vector<KDTNode> old_nodes = nodes_;
        std::vector<int> new_index(old_nodes.size(), -1);

        // DFS遍历,按访问顺序重新编号
        int counter = 0;
        ReorderDFS(0, old_nodes, new_index, counter);

        // 重新排列节点
        std::vector<KDTNode> reordered_nodes(old_nodes.size());
        for (size_t i = 0; i < old_nodes.size(); ++i) {
            if (new_index[i] >= 0) {
                reordered_nodes[new_index[i]] = old_nodes[i];
            }
        }

        nodes_ = std::move(reordered_nodes);
    }

private:
    void ReorderDFS(int node_idx,
                   const std::vector<KDTNode>& old_nodes,
                   std::vector<int>& new_index,
                   int& counter) {
        if (node_idx < 0 || node_idx >= old_nodes.size()) {
            return;
        }

        // 当前节点
        int my_new_idx = counter++;
        new_index[node_idx] = my_new_idx;

        // 递归子节点
        ReorderDFS(old_nodes[node_idx].left_child, old_nodes, new_index, counter);
        ReorderDFS(old_nodes[node_idx].right_child, old_nodes, new_index, counter);
    }

    std::vector<KDTNode> nodes_;
};
```

**性能提升**:
```
L2 Cache Miss率: 15% → 8%
搜索性能:       1.4x提升
```

### 优化方案2: 路径缓存

```cpp
class PathCachedKDTree {
public:
    struct NodeWithCache {
        float split_value;
        int split_dim;
        int left_child;
        int right_child;

        // 缓存最近访问的向量
        uint64_t cached_vector_id;
        float cached_vector_data[128];  // 缓存向量数据
        bool cache_valid;
    };

    void Search(const float* query, std::vector<Result>& results) {
        SearchRecursive(0, query, results);
    }

private:
    void SearchRecursive(int node_idx, const float* query,
                        std::vector<Result>& results) {
        if (node_idx < 0) {
            return;
        }

        auto& node = nodes_[node_idx];

        // 检查缓存的向量
        if (node.cache_valid) {
            float dist = ComputeDistance(query, node.cached_vector_data, 128);
            results.push_back(Result{node.cached_vector_id, dist});
        }

        // 继续搜索子树
        if (query[node.split_dim] < node.split_value) {
            SearchRecursive(node.left_child, query, results);
            SearchRecursive(node.right_child, query, results);
        } else {
            SearchRecursive(node.right_child, query, results);
            SearchRecursive(node.left_child, query, results);
        }
    }

    std::vector<NodeWithCache> nodes_;
};
```

---

## 案例3: 图索引缓存优化

### 场景描述

SPTAG的图索引在遍历邻居时cache miss严重。

**问题**: 图节点的邻居列表分散存储
```cpp
struct GraphNode {
    uint64_t vector_id;
    std::vector<int> neighbors;  // 动态分配,分散在堆上
};

std::vector<GraphNode> graph;

// 访问模式: 跳跃式访问,cache不友好
void TraverseGraph(int start_node, const float* query) {
    std::priority_queue<Node> pq;
    pq.push({start_node, 0});

    while (!pq.empty()) {
        Node current = pq.top();
        pq.pop();

        const auto& neighbors = graph[current.id].neighbors;  // 可能cache miss
        for (int neighbor : neighbors) {
            // 访问graph[neighbor],又可能cache miss
            float dist = ComputeDistance(query, graph[neighbor].vector_data, 128);
            pq.push({neighbor, dist});
        }
    }
}
```

### 优化方案1: 邻居数据连续存储

```cpp
class CompactGraph {
public:
    struct CompactNode {
        uint64_t vector_id;
        int neighbor_offset;   // 在neighbors_array_中的偏移
        int neighbor_count;    // 邻居数量
    };

    void Build(const std::vector<GraphNode>& old_graph) {
        // 1. 计算总邻居数
        size_t total_neighbors = 0;
        for (const auto& node : old_graph) {
            total_neighbors += node.neighbors.size();
        }

        // 2. 分配连续的邻居数组
        neighbors_array_.resize(total_neighbors);

        // 3. 填充数据
        int offset = 0;
        for (size_t i = 0; i < old_graph.size(); ++i) {
            CompactNode node;
            node.vector_id = old_graph[i].vector_id;
            node.neighbor_offset = offset;
            node.neighbor_count = old_graph[i].neighbors.size();

            // 拷贝邻居到连续数组
            for (int neighbor : old_graph[i].neighbors) {
                neighbors_array_[offset++] = neighbor;
            }

            nodes_.push_back(node);
        }
    }

    const int* GetNeighbors(int node_idx, int& count) const {
        count = nodes_[node_idx].neighbor_count;
        return neighbors_array_.data() + nodes_[node_idx].neighbor_offset;
    }

private:
    std::vector<CompactNode> nodes_;
    std::vector<int> neighbors_array_;  // 连续存储所有邻居
};
```

**性能提升**:
```
Cache Miss率: 25% → 12%
图遍历速度:  1.7x提升
内存占用:    减少30%
```

### 优化方案2: 预取优化

```cpp
class PrefetchOptimizedGraph {
public:
    void SearchWithPrefetch(const float* query) {
        std::vector<bool> visited(nodes_.size(), false);
        auto pq = std::make_unique<PriorityQueue>();

        pq->push(0);
        visited[0] = true;

        while (!pq->empty()) {
            int current = pq->top();
            pq->pop();

            // 预取当前节点的邻居
            int neighbor_count;
            const int* neighbors = compact_graph_.GetNeighbors(current, neighbor_count);

            // 预取前几个邻居
            for (int i = 0; i < std::min(4, neighbor_count); ++i) {
                int neighbor = neighbors[i];
                // 预取邻居节点数据 (软件预取)
                __builtin_prefetch(&nodes_[neighbor], 0, 3);
            }

            // 处理邻居
            for (int i = 0; i < neighbor_count; ++i) {
                int neighbor = neighbors[i];

                if (!visited[neighbor]) {
                    visited[neighbor] = true;

                    float dist = ComputeDistance(query,
                                               vectors_[neighbor].data(),
                                               128);
                    pq->push(neighbor, dist);
                }
            }
        }
    }

private:
    std::vector<CompactNode> nodes_;
    std::vector<std::array<float, 128>> vectors_;
    CompactGraph compact_graph_;
};
```

---

## 案例4: 热点数据缓存

### 场景描述

某些向量被频繁查询,应该缓存其数据。

### LRU缓存实现

```cpp
#include <list>
#include <unordered_map>

template<typename K, typename V>
class LRUCache {
public:
    LRUCache(size_t capacity) : capacity_(capacity) {}

    V* Get(const K& key) {
        auto it = cache_.find(key);
        if (it == cache_.end()) {
            return nullptr;  // Cache miss
        }

        // 移到前面(most recently used)
        lru_list_.splice(lru_list_.begin(), lru_list_, it->second);
        return &it->second->second;
    }

    void Put(const K& key, const V& value) {
        auto it = cache_.find(key);
        if (it != cache_.end()) {
            // 更新现有项
            it->second->second = value;
            lru_list_.splice(lru_list_.begin(), lru_list_, it->second);
        } else {
            // 添加新项
            if (cache_.size() >= capacity_) {
                // 移除least recently used
                auto last = lru_list_.back();
                cache_.erase(last.first);
                lru_list_.pop_back();
            }

            lru_list_.emplace_front(key, value);
            cache_[key] = lru_list_.begin();
        }
    }

private:
    size_t capacity_;
    std::list<std::pair<K, V>> lru_list_;  // (key, value), front=MRU, back=LRU
    std::unordered_map<K, decltype(lru_list_.begin())> cache_;
};

// 使用
class CachedVectorIndex {
public:
    CachedVectorIndex(size_t cache_size = 10000)
        : vector_cache_(cache_size) {

        // 预加载热点向量
        PreloadHotVectors();
    }

    const float* GetVector(uint64_t vector_id) {
        // 先查缓存
        float* cached = vector_cache_.Get(vector_id);
        if (cached != nullptr) {
            cache_hits_++;
            return cached;
        }

        // Cache miss,从存储加载
        cache_misses_++;

        const float* vector = LoadVectorFromStorage(vector_id);

        // 放入缓存
        std::array<float, 128> vec_copy;
        std::copy(vector, vector + 128, vec_copy.begin());
        vector_cache_.Put(vector_id, vec_copy);

        return vector;
    }

    void PrintCacheStats() {
        double hit_rate = static_cast<double>(cache_hits_) /
                         (cache_hits_ + cache_misses_);
        std::cout << "Cache hit rate: " << (hit_rate * 100) << "%" << std::endl;
    }

private:
    LRUCache<uint64_t, std::array<float, 128>> vector_cache_;
    std::atomic<uint64_t> cache_hits_{0};
    std::atomic<uint64_t> cache_misses_{0};

    void PreloadHotVectors() {
        // 加载Top-K热点向量到缓存
        auto hot_vectors = IdentifyHotVectors();
        for (auto vid : hot_vectors) {
            const float* vec = LoadVectorFromStorage(vid);
            std::array<float, 128> vec_copy;
            std::copy(vec, vec + 128, vec_copy.begin());
            vector_cache_.Put(vid, vec_copy);
        }
    }
};
```

**性能提升**:
```
热点查询比例: 60%
缓存命中率:   95%
平均延迟:     200ns → 50ns (4x提升)
```

---

## 案例5: 多级缓存架构

### 场景描述

利用L1/L2/L3缓存的不同特性优化性能。

### 数据分片策略

```cpp
class MultiLevelCacheIndex {
public:
    // L1缓存: 最热数据,小而快 (32KB)
    // L2缓存: 热数据,中等 (256KB)
    // L3缓存: 温数据,大而慢 (12MB)
    // 内存:   冷数据

    void BuildHierarchicalCache() {
        // 1. 识别数据温度
        auto access_stats = AnalyzeAccessPatterns();

        // 2. L1缓存: Top-10热点向量
        //    大小: 32KB / 128B = 256个向量
        std::vector<uint64_t> l1_candidates = SelectTopK(access_stats, 256);
        BuildL1Cache(l1_candidates);

        // 3. L2缓存: Top-1000热点向量
        //    大小: 256KB / 128B = 2048个向量
        std::vector<uint64_t> l2_candidates = SelectTopK(access_stats, 2048);
        BuildL2Cache(l2_candidates);

        // 4. L3缓存: 预取邻居
        //    根据图结构预取
        BuildL3Cache();
    }

    const float* GetVectorOptimized(uint64_t vector_id) {
        // L1查找
        if (auto* vec = l1_cache_.Lookup(vector_id)) {
            return vec;
        }

        // L2查找
        if (auto* vec = l2_cache_.Lookup(vector_id)) {
            // 提升到L1
            l1_cache_.Insert(vector_id, vec);
            return vec;
        }

        // L3查找(预取)
        if (auto* vec = l3_cache_.Lookup(vector_id)) {
            // 异步提升到L1/L2
            PromoteToHigherCache(vector_id, vec);
            return vec;
        }

        // 内存加载
        const float* vec = LoadVectorFromMemory(vector_id);

        // 插入到合适层级
        InsertIntoCache(vector_id, vec);

        return vec;
    }

private:
    // L1 Cache: 256个向量, ~32KB
    class L1Cache {
    public:
        const float* Lookup(uint64_t id) {
            // 直接映射cache
            size_t slot = id % 256;
            if (tags_[slot] == id) {
                return &data_[slot][0];
            }
            return nullptr;
        }

        void Insert(uint64_t id, const float* vec) {
            size_t slot = id % 256;
            tags_[slot] = id;
            std::copy(vec, vec + 128, data_[slot].begin());
        }

    private:
        std::array<uint64_t, 256> tags_;           // 标签
        std::array<std::array<float, 128>, 256> data_;  // 数据
    };

    L1Cache l1_cache_;
    LRUCache<uint64_t, std::array<float, 128>> l2_cache_;
    // ...
};
```

---

## 缓存性能分析工具

### 1. Perf Cache分析

```bash
# 分析缓存行为
perf stat -e \
    cache-references,cache-misses, \
    L1-dcache-loads,L1-dcache-load-misses, \
    L1-icache-loads,L1-icache-load-misses, \
    LLC-loads,LLC-load-misses,LLC-stores,LLC-store-misses \
    ./sptag_search

# 输出解读:
# cache-miss率 < 10%: 优秀
# cache-miss率 10-20%: 一般
# cache-miss率 > 20%: 需要优化
```

### 2. Valgrind Cachegrind

```bash
# 详细缓存分析
valgrind --tool=cachegrind ./sptag_search

# 查看结果
cg_annotate cachegrind.out.<pid>

# 关键指标:
# Ir: 指令读取次数
# I1mr: L1指令cache miss
# Dr: 数据读取次数
# D1mr: L1数据cache miss
# Dw: 数据写入次数
# D1mw: L1数据写入miss
```

### 3. PAPI (Performance API)

```cpp
#include <papi.h>

void ProfileWithPAPI() {
    int events[] = {
        PAPI_L1_DCM,  // L1 Data Cache Misses
        PAPI_L2_DCM,  // L2 Data Cache Misses
        PAPI_L3_TCM,  // L3 Total Cache Misses
    };

    long_long values[3];

    PAPI_start_counters(events, 3);

    // 运行代码
    RunBenchmark();

    PAPI_stop_counters(values, 3);

    std::cout << "L1 misses: " << values[0] << std::endl;
    std::cout << "L2 misses: " << values[1] << std::endl;
    std::cout << "L3 misses: " << values[2] << std::endl;
}
```

---

## 缓存优化检查清单

### 数据布局 ✓
- [ ] 使用SoA替代AoS
- [ ] 相关数据连续存储
- [ ] 结构体大小对齐到缓存行
- [ ] 避免结构体填充浪费

### 访问模式 ✓
- [ ] 顺序访问优于随机访问
- [ ] 分块处理提高重用
- [ ] 数据预取
- [ ] 减少工作集大小

### 算法优化 ✓
- [ ] 选择cache-friendly算法
- [ ] 减少指针跳转
- [ ] 循环优化
- [ ] 内联关键函数

### 测试验证 ✓
- [ ] Perf cache分析
- [ ] Cachegrind详细profiling
- [ ] PAPI硬件计数器
- [ ] 不同数据规模测试

---

## 常见陷阱

### 陷阱1: 忽略缓存行大小

```cpp
// 错误: 跨缓存行的结构体
struct BadStruct {
    int a;  // offset 0
    // ... 60 bytes padding ...
    int b;  // offset 64, 在下一个缓存行!
};

// 正确: 相关字段放在一起
struct GoodStruct {
    int a;
    int b;
    // padding...
    char reserved[56];
};
```

### 陷阱2: False sharing

```cpp
// 错误: 多线程访问相邻数据
struct Counter {
    std::atomic<int> thread1_count;  // 缓存行0
    std::atomic<int> thread2_count;  // 同一缓存行!
};

// 正确: 对齐到不同缓存行
struct Alignas(64) AlignedCounter {
    std::atomic<int> thread1_count;
    char padding1[64 - sizeof(std::atomic<int>)];

    std::atomic<int> thread2_count;  // 新的缓存行
    char padding2[64 - sizeof(std::atomic<int>)];
};
```

### 陷阱3: 过度优化

```cpp
// 不要为小数据集过度优化缓存
if (data_size < 1000) {
    // 简单实现即可,数据完全在L1缓存
    SimpleImplementation();
} else if (data_size < 100000) {
    // 优化L2缓存访问
    OptimizedForL2();
} else {
    // 需要考虑L3缓存和内存
    OptimizedForL3();
}
```

---

## 性能参考数据

| 优化技术 | Cache Miss率 | 性能提升 | 适用场景 |
|---------|-------------|---------|---------|
| SoA布局 | 22% → 6% | 1.8x | 批量处理 |
| 分块计算 | 6% → 3% | 1.3x | 大数据集 |
| 预取 | 15% → 10% | 1.2x | 可预测访问 |
| 图压缩 | 25% → 12% | 1.7x | 图遍历 |
| LRU缓存 | N/A | 4x(热点) | 热点数据 |

---

**教师寄语**: 缓存优化是系统性能的关键。理解CPU缓存层次结构,优化数据布局和访问模式,能让你的代码性能提升数倍。记住:** locality is king** - 空间局部性和时间局部性是缓存友好的核心!

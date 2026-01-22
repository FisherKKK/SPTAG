# 图索引算法深度解析 - 从NSW到HNSW

## 课程目标

通过本课程，你将：
1. 深入理解图索引的演进历程
2. 掌握NSW和HNSW算法原理
3. 学习SPTAG中的图索引实现
4. 实战：构建高性能图索引

## 一、图索引基础

### 1.1 为什么需要图索引？

**暴力搜索的问题**：

```cpp
// 暴力搜索：线性扫描
class LinearScan {
private:
    std::vector<float*> m_vectors;
    int m_dimension;

public:
    void Search(float* query, int k, std::vector<std::pair<int, float>>& results) {
        std::priority_queue<std::pair<float, int>,
                           std::vector<std::pair<float, int>>,
                           std::greater<>> pq;  // 最小堆

        // 线性扫描所有向量
        for (size_t i = 0; i < m_vectors.size(); i++) {
            float dist = ComputeDistance(query, m_vectors[i], m_dimension);
            pq.push({dist, i});

            if (pq.size() > k) {
                pq.pop();
            }
        }

        // 提取结果
        while (!pq.empty()) {
            results.push_back({pq.top().second, pq.top().first});
            pq.pop();
        }
    }

    // 复杂度: O(N*d)
    // N = 向量数量, d = 维度
    // 对于1亿向量，128维，需要计算12.8亿次距离
};
```

**KD-Tree的局限**：

```cpp
// KD-Tree在低维度有效
// 高维度时性能急剧下降（维度灾难）

class KDTree {
    // 在128维空间中：
    // - 分裂边界几乎无效
    // - 回溯访问大量节点
    // - 性能退化为线性扫描

    // 维度与性能关系:
    // 2维:  O(log N)
    // 10维: O(log N * 2^10) = O(log N * 1024)
    // 128维: O(log N * 2^128) = O(N)
};
```

**图索引的优势**：

```
图索引原理:
- 每个向量是一个节点
- 相似的向量之间有边连接
- 搜索时通过贪心跳转

优势:
- 对高维度有效
- 搜索速度: O(log N)
- 内存占用适中
```

### 1.2 NSW (Navigable Small World)

**NSW特性**：

```
NSW结构:
┌─────────────────────────────────────────┐
│  Small World Property:                  │
│  - 大部分节点有少量连接                  │
│  - 少数节点有大量连接 (hub节点)         │
│  - 平均路径短 (O(log N))                │
│  - 易于导航                             │
└─────────────────────────────────────────┘

示例图 (2D投影):

        Hub1
       / | \
      /  |  \
     A   B   Hub2
          / | \
         C  D  E
            |
            F

搜索过程:
1. 从随机入口点开始 (如A)
2. 贪心跳转到更近的邻居 (A -> Hub1)
3. 通过Hub快速到达目标区域 (Hub1 -> Hub2)
4. 在局部精细搜索 (Hub2 -> D -> F)

跳转次数: O(log N)
```

**NSW算法实现**：

```cpp
namespace SPTAG {
    namespace COMMON {
        class NSWIndex {
        private:
            struct Node {
                int id;
                float* vector;
                std::vector<int> neighbors;  // 连接的邻居

                // NSW特性: 每个节点连接固定数量的最近邻
                static const int MAX_NEIGHBORS = 32;
            };

            std::vector<Node> m_nodes;
            int m_dimension;
            int m_m;  // 每个节点的连接数

        public:
            NSWIndex(int dimension, int m) : m_dimension(dimension), m_m(m) {}

            // 添加节点
            void AddNode(float* vector, int id) {
                Node new_node;
                new_node.id = id;
                new_node.vector = vector;

                if (m_nodes.empty()) {
                    // 第一个节点
                    m_nodes.push_back(new_node);
                    return;
                }

                // 1. 搜索最近的邻居
                std::vector<int> closest = SearchKNN(vector, m_m + 1);

                // 2. 建立双向连接
                for (int neighbor_id : closest) {
                    if (neighbor_id == id) continue;

                    // 添加到新节点的邻居列表
                    new_node.neighbors.push_back(neighbor_id);

                    // 添加反向连接
                    m_nodes[neighbor_id].neighbors.push_back(id);
                }

                m_nodes.push_back(new_node);
            }

            // KNN搜索 (贪婪搜索)
            std::vector<int> SearchKNN(float* query, int k) {
                // 1. 选择入口点（随机或固定）
                int entry_point = rand() % m_nodes.size();

                // 2. 贪心搜索
                std::priority_queue<std::pair<float, int>,
                                   std::vector<std::pair<float, int>>,
                                   std::greater<>> visited;  // 最小堆
                std::unordered_set<int> visited_set;

                visited.push({ComputeDistance(query, m_nodes[entry_point].vector,
                                             m_dimension), entry_point});
                visited_set.insert(entry_point);

                float min_dist = visited.top().first;
                int current = entry_point;

                while (true) {
                    // 在当前节点的邻居中找更近的
                    bool improved = false;

                    for (int neighbor_id : m_nodes[current].neighbors) {
                        if (visited_set.count(neighbor_id)) continue;

                        float dist = ComputeDistance(query,
                                                    m_nodes[neighbor_id].vector,
                                                    m_dimension);

                        if (dist < min_dist) {
                            min_dist = dist;
                            current = neighbor_id;
                            improved = true;
                        }

                        visited.push({dist, neighbor_id});
                        visited_set.insert(neighbor_id);
                    }

                    // 无法再改进，结束
                    if (!improved) break;
                }

                // 3. 提取top-k
                std::vector<int> results;
                while (!visited.empty() && results.size() < k) {
                    results.push_back(visited.top().second);
                    visited.pop();
                }

                return results;
            }

        private:
            float ComputeDistance(float* a, float* b, int dim) {
                float sum = 0.0f;
                for (int i = 0; i < dim; i++) {
                    float diff = a[i] - b[i];
                    sum += diff * diff;
                }
                return sum;
            }
        };
    }
}
```

### 1.3 NSW的问题

**NSW的局限性**：

```cpp
// NSW的问题:
// 1. 早期插入的节点容易成为hub，导致局部拥挤
// 2. 搜索早期可能陷入局部最优
// 3. 没有层次结构，搜索效率不稳定

// 示例: 插入顺序影响
void NSWInsertionOrderProblem() {
    NSWIndex index(128, 32);

    // 场景1: 随机插入
    for (int i = 0; i < 10000; i++) {
        float* vec = GenerateRandomVector(128);
        index.AddNode(vec, i);
    }
    // 结果: 图结构相对均匀

    // 场景2: 按类别插入
    for (int c = 0; c < 10; c++) {  // 10个类别
        for (int i = 0; i < 1000; i++) {
            float* vec = GenerateClassVector(c, 128);
            index.AddNode(vec, c * 1000 + i);
        }
    }
    // 结果: 每个类别的第一个节点成为hub
    //       跨类别搜索需要多次跳转
}
```

## 二、HNSW (Hierarchical Navigable Small World)

### 2.1 HNSW原理

**层次结构**：

```
HNSW多层结构:

Layer 2:   [入口点]
             |
             v
Layer 1:   ─── [Hub节点] ───
             |    |    |
             v    v    v
Layer 0:   ───── [详细图] ─────

每一层的特性:
- Layer 2: 稀疏，快速缩小搜索范围
- Layer 1: 中等密度，快速定位区域
- Layer 0: 密集，精细搜索

搜索过程 (从上到下):
1. Layer 2 → Layer 1: 粗略定位
2. Layer 1 → Layer 0: 精确搜索
3. Layer 0: 返回最近邻

复杂度: O(log N)
```

**HNSW构造算法**：

```cpp
namespace SPTAG {
    namespace COMMON {
        class HNSWIndex {
        private:
            struct Node {
                int id;
                float* vector;
                std::vector<std::vector<int>> layers;  // 每层的邻居

                Node(int num_layers) : layers(num_layers) {}
            };

            std::vector<Node> m_nodes;
            int m_dimension;
            int m_max_m;      // 最大连接数 (layer 0)
            int m_max_m0;     // layer 0的连接数
            double m_ml;      // 层数控制参数
            int m_max_layer;  // 最大层数

        public:
            HNSWIndex(int dimension, int max_m = 16, int max_m0 = 32,
                     double ml = 1.0 / log(2.0))
                : m_dimension(dimension), m_max_m(max_m),
                  m_max_m0(max_m0), m_ml(ml), m_max_layer(0) {}

            // 随机确定新节点的层数
            int RandomLayer() {
                std::uniform_real_distribution<double> dist(0.0, 1.0);
                double level = -log(dist(random_engine)) * m_ml;
                return static_cast<int>(level);
            }

            // 添加节点
            void AddNode(float* vector, int id) {
                // 1. 确定节点层数
                int node_layer = RandomLayer();
                if (node_layer > m_max_layer) {
                    m_max_layer = node_layer;
                }

                Node new_node(node_layer + 1);
                new_node.id = id;
                new_node.vector = vector;

                // 2. 从顶层开始插入
                int entry_point = m_nodes.empty() ? -1 : 0;

                // 从顶层向下处理
                for (int layer = m_max_layer; layer >= 0; layer--) {
                    // 在当前层搜索最近邻
                    if (layer > node_layer) {
                        // 节点不在此层，只需更新entry_point
                        if (entry_point >= 0) {
                            entry_point = SearchLayerOne(vector, entry_point,
                                                        1, layer);
                        }
                    } else {
                        // 节点在此层，需要建立连接
                        int max_neighbors = (layer == 0) ? m_max_m0 : m_max_m;

                        // 搜索最近的邻居
                        std::vector<int> closest = SearchLayer(
                            vector, entry_point, max_neighbors, layer);

                        // 建立连接
                        for (int neighbor_id : closest) {
                            new_node.layers[layer].push_back(neighbor_id);

                            // 选择性添加反向连接
                            if (m_nodes[neighbor_id].layers[layer].size()
                                < max_neighbors) {
                                m_nodes[neighbor_id].layers[layer].push_back(id);
                            } else {
                                // 邻居已满，需要pruning
                                MaintainConnectivity(neighbor_id, id, layer);
                            }
                        }

                        // 更新entry_point为当前层最近的点
                        entry_point = closest.empty() ? entry_point : closest[0];
                    }
                }

                m_nodes.push_back(new_node);
            }

            // 在特定层搜索k个最近邻
            std::vector<int> SearchLayer(float* query, int entry_point,
                                         int k, int layer) {
                if (entry_point < 0) return {};

                std::priority_queue<std::pair<float, int>,
                                   std::vector<std::pair<float, int>>,
                                   std::greater<>> candidates;  // 最小堆
                std::priority_queue<std::pair<float, int>> w;   // 最大堆

                std::unordered_set<int> visited;

                // 初始化
                float dist = ComputeDistance(query,
                                            m_nodes[entry_point].vector,
                                            m_dimension);
                candidates.push({dist, entry_point});
                w.push({dist, entry_point});
                visited.insert(entry_point);

                while (!candidates.empty()) {
                    auto current = candidates.top();
                    candidates.pop();

                    // 检查是否可以改进
                    if (current.first > w.top().first) {
                        break;  // 无法再改进
                    }

                    // 检查邻居
                    for (int neighbor_id : m_nodes[current.second].layers[layer]) {
                        if (visited.count(neighbor_id)) continue;
                        visited.insert(neighbor_id);

                        float neighbor_dist = ComputeDistance(query,
                            m_nodes[neighbor_id].vector, m_dimension);

                        // 如果可以改进top-k
                        if (w.size() < k || neighbor_dist < w.top().first) {
                            candidates.push({neighbor_dist, neighbor_id});
                            w.push({neighbor_dist, neighbor_id});

                            if (w.size() > k) {
                                w.pop();
                            }
                        }
                    }
                }

                // 提取结果
                std::vector<int> results;
                while (!w.empty()) {
                    results.push_back(w.top().second);
                    w.pop();
                }
                std::reverse(results.begin(), results.end());
                return results;
            }

            // KNN搜索 (多层)
            std::vector<int> SearchKNN(float* query, int k) {
                if (m_nodes.empty()) return {};

                // 从顶层开始
                int entry_point = 0;

                // 在高层快速定位
                for (int layer = m_max_layer; layer > 0; layer--) {
                    entry_point = SearchLayerOne(query, entry_point, 1, layer);
                }

                // 在layer 0精细搜索
                return SearchLayer(query, entry_point, k, 0);
            }

        private:
            int SearchLayerOne(float* query, int entry_point, int k, int layer) {
                auto results = SearchLayer(query, entry_point, k, layer);
                return results.empty() ? entry_point : results[0];
            }

            void MaintainConnectivity(int node_id, int new_neighbor, int layer) {
                // 选择性连接: 替换较远的邻居
                auto& neighbors = m_nodes[node_id].layers[layer];

                float farthest_dist = 0;
                int farthest_idx = -1;

                for (size_t i = 0; i < neighbors.size(); i++) {
                    float dist = ComputeDistance(m_nodes[node_id].vector,
                                                m_nodes[neighbors[i]].vector,
                                                m_dimension);
                    if (dist > farthest_dist) {
                        farthest_dist = dist;
                        farthest_idx = i;
                    }
                }

                // 如果新邻居更近，替换
                float new_dist = ComputeDistance(m_nodes[node_id].vector,
                                                m_nodes[new_neighbor].vector,
                                                m_dimension);
                if (new_dist < farthest_dist) {
                    neighbors[farthest_idx] = new_neighbor;
                }
            }

            float ComputeDistance(float* a, float* b, int dim) {
                float sum = 0.0f;
                for (int i = 0; i < dim; i++) {
                    float diff = a[i] - b[i];
                    sum += diff * diff;
                }
                return sum;
            }
        };
    }
}
```

### 2.2 HNSW vs NSW

**性能对比**：

```cpp
void BenchmarkHNSWvsNSW() {
    int num_vectors = 1000000;
    int dimension = 128;
    int num_queries = 1000;

    // 生成数据
    std::vector<float*> vectors;
    for (int i = 0; i < num_vectors; i++) {
        vectors.push_back(GenerateRandomVector(dimension));
    }

    // 测试NSW
    {
        NSWIndex nsw(dimension, 32);

        auto build_start = std::chrono::high_resolution_clock::now();
        for (int i = 0; i < num_vectors; i++) {
            nsw.AddNode(vectors[i], i);
        }
        auto build_time = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - build_start).count();

        // 搜索
        auto search_start = std::chrono::high_resolution_clock::now();
        for (int q = 0; q < num_queries; q++) {
            float* query = GenerateRandomVector(dimension);
            auto results = nsw.SearchKNN(query, 10);
        }
        auto search_time = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - search_start).count();

        std::cout << "NSW:\n";
        std::cout << "  Build: " << build_time << " ms\n";
        std::cout << "  Search: " << search_time << " ms\n";
    }

    // 测试HNSW
    {
        HNSWIndex hnsw(dimension, 16, 32);

        auto build_start = std::chrono::high_resolution_clock::now();
        for (int i = 0; i < num_vectors; i++) {
            hnsw.AddNode(vectors[i], i);
        }
        auto build_time = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - build_start).count();

        // 搜索
        auto search_start = std::chrono::high_resolution_clock::now();
        for (int q = 0; q < num_queries; q++) {
            float* query = GenerateRandomVector(dimension);
            auto results = hnsw.SearchKNN(query, 10);
        }
        auto search_time = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - search_start).count();

        std::cout << "HNSW:\n";
        std::cout << "  Build: " << build_time << " ms\n";
        std::cout << "  Search: " << search_time << " ms\n";
    }

    // 预期结果:
    // NSW Build: 5000 ms
    // NSW Search: 2000 ms
    // HNSW Build: 8000 ms (慢，因为需要多层)
    // HNSW Search: 200 ms (10x快!)
}
```

## 三、SPTAG中的图索引实现

### 3.1 优化的HNSW

**代码位置**: `AnnService/inc/Core/VectorIndex.h`

```cpp
namespace SPTAG {
    namespace COMMON {
        // SPTAG优化的HNSW实现
        class OptimizedHNSW {
        private:
            // 紧凑的节点表示
            struct CompactNode {
                std::vector<std::vector<uint32_t>> neighbors;  // 使用uint32_t节省内存

                // SIMD优化的距离计算
                float ComputeDistanceSIMD(const float* query, const float* vec) {
                    // 使用AVX2
                    __m256 sum = _mm256_setzero_ps();
                    int i = 0;
                    int dim8 = m_dimension & ~7;

                    for (; i < dim8; i += 8) {
                        __m256 a = _mm256_loadu_ps(query + i);
                        __m256 b = _mm256_loadu_ps(vec + i);
                        __m256 diff = _mm256_sub_ps(a, b);
                        sum = _mm256_add_ps(sum, _mm256_mul_ps(diff, diff));
                    }

                    float result = hsum_ps_scalar(sum);
                    for (; i < m_dimension; i++) {
                        float diff = query[i] - vec[i];
                        result += diff * diff;
                    }

                    return result;
                }
            };

        public:
            // 并发构建
            void BuildConcurrent(const std::vector<float*>& vectors,
                                int num_threads) {
                ThreadPool pool(num_threads);

                // 分批插入
                const int batch_size = 1000;
                for (size_t i = 0; i < vectors.size(); i += batch_size) {
                    int end = std::min(i + batch_size, vectors.size());

                    // 并发插入一个batch
                    std::vector<std::future<void>> futures;
                    for (int j = i; j < end; j++) {
                        futures.push_back(pool.Enqueue([this, &vectors, j]() {
                            this->AddNode(vectors[j], j);
                        }));
                    }

                    // 等待batch完成
                    for (auto& f : futures) {
                        f.wait();
                    }
                }
            }

            // 动态调整连接数
            void AdjustConnectivity() {
                // 根据图密度调整max_m
                double avg_neighbors = 0;
                for (const auto& node : m_nodes) {
                    avg_neighbors += node.neighbors[0].size();
                }
                avg_neighbors /= m_nodes.size();

                if (avg_neighbors < m_max_m0 * 0.5) {
                    // 图太稀疏，增加连接
                    m_max_m0 = std::min(m_max_m0 + 4, 64);
                } else if (avg_neighbors > m_max_m0 * 1.5) {
                    // 图太密集，减少连接
                    m_max_m0 = std::max(m_max_m0 - 4, 16);
                }
            }
        };
    }
}
```

### 3.2 动态更新

**在线插入**：

```cpp
namespace SPTAG {
    namespace COMMON {
        class DynamicHNSW {
        public:
            // 在线插入新向量
            void InsertOnline(float* vector, int id) {
                // 1. 确定层数
                int node_layer = RandomLayer();

                // 2. 插入节点（不锁定整个图）
                InsertNodeNonBlocking(vector, id, node_layer);

                // 3. 更新统计信息
                m_total_inserts++;
                if (m_total_inserts % 10000 == 0) {
                    // 定期优化图结构
                    OptimizeGraph();
                }
            }

            // 删除节点（软删除）
            void Delete(int id) {
                // 标记为删除，而不是物理删除
                m_deleted[id] = true;

                // 定期清理
                if (m_deleted.size() > 10000) {
                    CleanupDeleted();
                }
            }

        private:
            void OptimizeGraph() {
                // 重新连接受影响的区域
                // 平衡节点的连接数
            }

            void CleanupDeleted() {
                // 物理删除标记的节点
                // 重建受影响的连接
            }
        };
    }
}
```

## 四、高级优化技巧

### 4.1 PQ加速的图搜索

**Product Quantization + Graph**：

```cpp
// 使用PQ代码作为graph的节点表示
class PQAcceleratedGraph {
private:
    PQCodec m_pq_codec;  // PQ编码器
    std::vector<std::vector<uint8_t>> m_pq_codes;  // PQ代码

public:
    // 快速距离估算
    float EstimateDistance(int node_id, const float* query) {
        // 使用PQ查找表快速估算距离
        // 避免完整向量比较
        return m_pq_codec.LookupDistance(m_pq_codes[node_id], query);
    }

    // 混合搜索
    std::vector<int> SearchHybrid(const float* query, int k) {
        // 阶段1: 使用PQ快速粗略搜索
        std::vector<int> candidates = SearchWithPQ(query, k * 10);

        // 阶段2: 对候选进行精确距离计算
        std::priority_queue<std::pair<float, int>> results;
        for (int id : candidates) {
            float dist = ComputeExactDistance(query, m_vectors[id]);
            results.push({dist, id});
            if (results.size() > k) {
                results.pop();
            }
        }

        // 提取结果
        std::vector<int> final_results;
        while (!results.empty()) {
            final_results.push_back(results.top().second);
            results.pop();
        }
        return final_results;
    }
};
```

### 4.2 增量搜索

**early termination**：

```cpp
class IncrementalSearch {
public:
    // 支持early termination的搜索
    std::vector<int> SearchWithEarlyStop(float* query, int k,
                                         float threshold) {
        std::priority_queue<std::pair<float, int>,
                           std::vector<std::pair<float, int>>,
                           std::greater<>> candidates;

        std::unordered_set<int> visited;
        int current = entry_point;

        float best_dist = std::numeric_limits<float>::max();

        while (true) {
            // 检查邻居
            for (int neighbor_id : m_nodes[current].neighbors) {
                if (visited.count(neighbor_id)) continue;
                visited.insert(neighbor_id);

                float dist = ComputeDistance(query, m_nodes[neighbor_id].vector);

                if (dist < best_dist) {
                    best_dist = dist;
                    current = neighbor_id;

                    // Early stop
                    if (best_dist < threshold) {
                        goto done;
                    }
                }

                candidates.push({dist, neighbor_id});
            }

            // 检查是否可以改进
            if (candidates.empty() ||
                candidates.top().first >= best_dist) {
                break;
            }

            current = candidates.top().second;
            candidates.pop();
        }

    done:
        // 返回结果
        std::vector<int> results;
        // ...
        return results;
    }
};
```

## 五、实战练习

### 练习1: 实现简化版NSW

```cpp
class SimpleNSW {
public:
    void Insert(float* vector, int id);
    std::vector<int> Search(float* query, int k);

private:
    struct Node {
        float* vector;
        std::vector<int> neighbors;
    };
    std::vector<Node> m_nodes;
};
```

### 练习2: 实现HNSW的层数控制

```cpp
// 实现动态调整max_m的算法
void AdjustMaxM(HNSWIndex& index) {
    // 根据图的统计特性调整
    // TODO: 实现
}
```

### 练习3: 性能测试

```bash
#!/bin/bash
# benchmark_graph.sh

# 测试不同数据规模
for size in 10000 100000 1000000 10000000; do
    echo "Testing size: $size"

    # NSW
    python build_nsw.py --size $size
    python search_nsw.py --size $size

    # HNSW
    python build_hnsw.py --size $size
    python search_hnsw.py --size $size
done
```

## 六、总结

### 关键要点

1. **NSW**是HNSW的基础
2. **HNSW**的层次结构显著提升搜索速度
3. **动态更新**需要特别处理
4. **PQ加速**可以进一步提升性能
5. **SIMD优化**距离计算

### 算法选择

```markdown
## 图索引选择指南

数据规模 < 10万:
→ 使用NSW (简单)

数据规模 >= 10万:
→ 使用HNSW

需要频繁更新:
→ 使用动态HNSW

内存受限:
→ 使用PQ+HNSW混合
```

### 扩展资源

- [HNSW Paper](https://arxiv.org/abs/1603.09320)
- [NSW Paper](https://publications.pik-potsdam.de/pubman/item/escidoc:1501679)
- [SPTAG Graph Implementation](AnnService/inc/Core/VectorIndex.h)

---

**课程提醒**: 图索引是现代近似最近邻搜索的核心技术。掌握HNSW的原理和实现，将让你能够构建高性能的向量搜索引擎。

# 实时索引更新 - 在线增量构建与动态维护

## 课程目标

通过本课程，你将：
1. 理解在线索引更新的挑战
2. 掌握增量构建算法
3. 学习SPFresh的深入实现
4. 实战：构建实时更新的向量索引

## 一、在线更新的挑战

### 1.1 静态 vs 动态索引

**静态索引的问题**：

```cpp
// 传统静态索引构建
class StaticIndex {
public:
    void Build(const std::vector<float*>& vectors) {
        // 1. 批量构建
        for (size_t i = 0; i < vectors.size(); i++) {
            InsertNode(vectors[i], i);
        }

        // 2. 构建图结构
        BuildGraph();

        // 3. 优化图结构
        OptimizeGraph();

        // 问题:
        // - 构建完成后，索引结构固定
        // - 新增向量需要重建整个索引
        // - 删除向量困难
    }

    void Search(const float* query, int k) {
        // 搜索
    }
};

// 使用场景问题:
void UsageProblem() {
    StaticIndex index;

    // 初始构建100万向量
    std::vector<float*> initial_vectors;
    // ... 加载初始数据
    index.Build(initial_vectors);

    // 每天新增1万向量
    for (int day = 0; day < 100; day++) {
        std::vector<float*> new_vectors = GetNewVectors();  // 1万个

        // 问题: 如何添加到索引?
        // 方案1: 重建整个索引 (慢，数小时)
        // 方案2: 简单插入 (导致性能下降)

        index.Rebuild();  // 不现实!
    }
}
```

**动态索引的需求**：

```
实时场景:
┌─────────────────────────────────────┐
│  社交媒体推荐 (抖音/TikTok)         │
│  - 每秒数万新视频                   │
│  - 需要实时推荐                     │
│  - 旧内容逐渐失效                   │
└─────────────────────────────────────┘

需求:
1. 快速插入 (< 10ms)
2. 保持搜索性能
3. 支持删除/更新
4. 索引结构不退化
```

### 1.2 SPFresh核心思想

**分层索引**：

```cpp
namespace SPTAG {
    namespace SPFresh {

        // SPFresh: 分层新鲜度管理
        class SPFreshIndex {
        private:
            // 三层索引
            std::unique_ptr<StaticGraphIndex> m_static_index;   // 静态层 (冷数据)
            std::unique_ptr<DynamicGraphIndex> m_dynamic_index; // 动态层 (热数据)
            std::unique_ptr<BufferLayer> m_buffer;             // 缓冲层 (最新)

            // 阈值
            size_t m_buffer_size = 10000;        // 缓冲区大小
            size_t m_dynamic_size = 100000;      // 动态层大小
            size_t m_trigger_threshold = 50000;  // 触发合并阈值

        public:
            SPFreshIndex() {
                m_static_index = std::make_unique<StaticGraphIndex>();
                m_dynamic_index = std::make_unique<DynamicGraphIndex>();
                m_buffer = std::make_unique<BufferLayer>(m_buffer_size);
            }

            // 插入新向量 (实时)
            void Insert(float* vector, int vector_id) {
                // 1. 先插入缓冲层 (最快)
                m_buffer->Add(vector, vector_id);

                // 2. 检查是否需要flush到动态层
                if (m_buffer->Size() >= m_buffer_size) {
                    FlushBufferToDynamic();
                }

                // 3. 检查是否需要合并
                if (m_dynamic_index->Size() >= m_trigger_threshold) {
                    MergeDynamicToStatic();
                }
            }

            // 搜索 (跨层)
            std::vector<int> Search(float* query, int k) {
                std::priority_queue<std::pair<float, int>,
                                   std::vector<std::pair<float, int>>,
                                   std::greater<>> candidates;

                // 1. 搜索静态层 (大量数据)
                auto static_results = m_static_index->Search(query, k);
                for (int id : static_results) {
                    float dist = ComputeDistance(query, GetVector(id));
                    candidates.push({dist, id});
                }

                // 2. 搜索动态层 (中等数据)
                auto dynamic_results = m_dynamic_index->Search(query, k);
                for (int id : dynamic_results) {
                    float dist = ComputeDistance(query, GetVector(id));
                    candidates.push({dist, id});
                }

                // 3. 搜索缓冲层 (少量数据)
                auto buffer_results = m_buffer->Search(query, k);
                for (int id : buffer_results) {
                    float dist = ComputeDistance(query, GetVector(id));
                    candidates.push({dist, id});
                }

                // 4. 合并结果
                return ExtractTopK(candidates, k);
            }

        private:
            void FlushBufferToDynamic() {
                std::cout << "Flushing buffer to dynamic layer...\n";

                auto vectors = m_buffer->GetAll();
                m_buffer->Clear();

                for (auto& vec : vectors) {
                    m_dynamic_index->Insert(vec.data, vec.id);
                }

                std::cout << "Flushed " << vectors.size() << " vectors\n";
            }

            void MergeDynamicToStatic() {
                std::cout << "Merging dynamic to static layer...\n";

                // 1. 获取动态层所有向量
                auto vectors = m_dynamic_index->GetAll();

                // 2. 合并到静态层
                for (auto& vec : vectors) {
                    m_static_index->Insert(vec.data, vec.id);
                }

                // 3. 清空动态层
                m_dynamic_index->Clear();

                // 4. 优化静态层
                m_static_index->Optimize();

                std::cout << "Merged " << vectors.size() << " vectors\n";
            }
        };

    }
}
```

## 二、增量构建算法

### 2.1 图增量更新

```cpp
namespace SPTAG {
    namespace Incremental {

        // 增量图更新
        class IncrementalGraphIndex {
        private:
            struct Node {
                float* vector;
                std::vector<int> neighbors;
                int id;
                int degree;
            };

            std::vector<Node> m_nodes;
            int m_max_degree = 32;

        public:
            // 插入新节点
            void Insert(float* vector, int vector_id) {
                Node new_node;
                new_node.vector = vector;
                new_node.id = vector_id;
                new_node.degree = 0;

                // 1. 搜索最近的邻居
                auto candidates = SearchKNN(vector, m_max_degree);

                // 2. 建立连接
                for (int neighbor_id : candidates) {
                    if (neighbor_id == vector_id) continue;

                    // 添加到新节点的邻居列表
                    if (new_node.neighbors.size() < m_max_degree) {
                        new_node.neighbors.push_back(neighbor_id);
                        new_node.degree++;
                    }

                    // 添加反向连接
                    if (m_nodes[neighbor_id].neighbors.size() < m_max_degree) {
                        m_nodes[neighbor_id].neighbors.push_back(vector_id);
                        m_nodes[neighbor_id].degree++;
                    } else {
                        // 邻居已满，选择性替换
                        MaintainConnectivity(neighbor_id, vector_id);
                    }
                }

                // 3. 添加到索引
                m_nodes.push_back(new_node);

                // 4. 定期优化图结构
                if (m_nodes.size() % 10000 == 0) {
                    OptimizeGraphLocally(vector_id);
                }
            }

            // 删除节点
            void Delete(int vector_id) {
                // 软删除: 标记为删除
                m_nodes[vector_id].vector = nullptr;

                // 重建受影响的连接
                RebuildConnections(vector_id);
            }

            // 更新节点
            void Update(int vector_id, float* new_vector) {
                // 1. 删除旧向量
                Delete(vector_id);

                // 2. 插入新向量
                Insert(new_vector, vector_id);
            }

        private:
            std::vector<int> SearchKNN(float* query, int k) {
                // 简化的搜索实现
                // 实际使用完整的HNSW搜索
                std::vector<int> results;

                for (const auto& node : m_nodes) {
                    if (node.vector == nullptr) continue;

                    float dist = ComputeDistance(query, node.vector);

                    // 维护top-k
                    // ...
                }

                return results;
            }

            void MaintainConnectivity(int node_id, int new_neighbor) {
                auto& node = m_nodes[node_id];

                // 找到最远的邻居
                float farthest_dist = 0.0f;
                int farthest_idx = -1;

                for (size_t i = 0; i < node.neighbors.size(); i++) {
                    int neighbor_id = node.neighbors[i];
                    float dist = ComputeDistance(
                        m_nodes[node_id].vector,
                        m_nodes[neighbor_id].vector
                    );

                    if (dist > farthest_dist) {
                        farthest_dist = dist;
                        farthest_idx = i;
                    }
                }

                // 如果新邻居更近，替换
                float new_dist = ComputeDistance(
                    m_nodes[node_id].vector,
                    m_nodes[new_neighbor].vector
                );

                if (new_dist < farthest_dist) {
                    node.neighbors[farthest_idx] = new_neighbor;
                }
            }

            void RebuildConnections(int deleted_id) {
                // 为被删除节点的邻居重建连接
                auto& deleted_node = m_nodes[deleted_id];

                for (int neighbor_id : deleted_node.neighbors) {
                    // 删除连接
                    auto& neighbors = m_nodes[neighbor_id].neighbors;
                    neighbors.erase(
                        std::remove(neighbors.begin(), neighbors.end(), deleted_id),
                        neighbors.end()
                    );

                    // 寻找替代节点
                    auto alternatives = SearchKNN(
                        m_nodes[neighbor_id].vector,
                        10
                    );

                    for (int alt_id : alternatives) {
                        if (alt_id != deleted_id &&
                            m_nodes[alt_id].vector != nullptr) {
                            neighbors.push_back(alt_id);
                            break;
                        }
                    }
                }
            }

            void OptimizeGraphLocally(int center_id) {
                // 优化中心节点周围的图结构
                int radius = 10;
                auto local_nodes = GetLocalNodes(center_id, radius);

                // 重新建立连接
                for (int node_id : local_nodes) {
                    auto& node = m_nodes[node_id];

                    // 重新计算k-nn
                    auto new_neighbors = SearchKNN(node.vector, m_max_degree);

                    // 更新连接
                    node.neighbors = new_neighbors;
                }
            }

            std::vector<int> GetLocalNodes(int center_id, int radius) {
                // 获取中心节点周围的节点
                // BFS遍历
                std::unordered_set<int> visited;
                std::queue<int> queue;

                queue.push(center_id);
                visited.insert(center_id);

                for (int r = 0; r < radius && !queue.empty(); r++) {
                    int size = queue.size();

                    for (int i = 0; i < size; i++) {
                        int current = queue.front();
                        queue.pop();

                        for (int neighbor : m_nodes[current].neighbors) {
                            if (visited.find(neighbor) == visited.end()) {
                                visited.insert(neighbor);
                                queue.push(neighbor);
                            }
                        }
                    }
                }

                return std::vector<int>(visited.begin(), visited.end());
            }

            float ComputeDistance(float* a, float* b) {
                // 简化实现
                return 0.0f;
            }
        };

    }
}
```

### 2.2 并发插入

```cpp
namespace SPTAG {
    namespace Concurrent {

        // 支持并发插入的索引
        class ConcurrentIndex {
        private:
            struct Node {
                std::atomic<float*> vector;
                std::vector<int> neighbors;
                std::shared_mutex neighbor_mutex;
                int id;
            };

            std::vector<Node> m_nodes;
            std::shared_mutex m_global_mutex;

        public:
            bool Insert(float* vector, int vector_id) {
                // 1. 加锁 (读锁，允许多个插入并发)
                std::unique_lock<std::shared_mutex> lock(m_global_mutex);

                // 2. 添加节点
                if (vector_id >= m_nodes.size()) {
                    m_nodes.resize(vector_id + 1);
                }

                m_nodes[vector_id].vector.store(vector, std::memory_order_release);
                m_nodes[vector_id].id = vector_id;

                // 3. 搜索邻居 (可以并行)
                auto candidates = SearchKNNConcurrent(vector, 32);

                // 4. 建立连接 (需要写锁)
                for (int neighbor_id : candidates) {
                    if (neighbor_id == vector_id) continue;

                    // 锁定邻居节点
                    std::unique_lock<std::shared_mutex> neighbor_lock(
                        m_nodes[neighbor_id].neighbor_mutex
                    );

                    // 添加连接
                    if (m_nodes[neighbor_id].neighbors.size() < 32) {
                        m_nodes[neighbor_id].neighbors.push_back(vector_id);
                    }
                }

                return true;
            }

            // 并发搜索
            std::vector<int> Search(float* query, int k) {
                // 共享锁 (允许多个搜索并发)
                std::shared_lock<std::shared_mutex> lock(m_global_mutex);

                // 执行搜索
                std::priority_queue<std::pair<float, int>> pq;

                // 从随机入口开始
                int current = rand() % m_nodes.size();

                while (m_nodes[current].vector.load(std::memory_order_acquire) != nullptr) {
                    float* current_vec = m_nodes[current].vector.load(std::memory_order_acquire);
                    float current_dist = ComputeDistance(query, current_vec);

                    // 检查邻居
                    for (int neighbor_id : m_nodes[current].neighbors) {
                        float* neighbor_vec = m_nodes[neighbor_id].vector.load(std::memory_order_acquire);
                        if (neighbor_vec == nullptr) continue;

                        float dist = ComputeDistance(query, neighbor_vec);

                        if (dist < current_dist) {
                            current_dist = dist;
                            current = neighbor_id;
                        }
                    }

                    pq.push({current_dist, current});

                    if (pq.size() > k) {
                        pq.pop();
                    }
                }

                // 提取结果
                std::vector<int> results;
                while (!pq.empty()) {
                    results.push_back(pq.top().second);
                    pq.pop();
                }

                return results;
            }

        private:
            std::vector<int> SearchKNNConcurrent(float* query, int k) {
                // 并发搜索实现
                // ...
                return {};
            }

            float ComputeDistance(float* a, float* b) {
                // 简化实现
                return 0.0f;
            }
        };

    }
}
```

## 三、删除与更新策略

### 3.1 软删除机制

```cpp
namespace SPTAG {
    namespace Deletion {

        // 软删除 + 定期清理
        class SoftDeleteIndex {
        private:
            struct Node {
                float* vector;
                std::vector<int> neighbors;
                bool deleted;
                uint64_t delete_time;
            };

            std::vector<Node> m_nodes;
            std::atomic<uint64_t> m_deleted_count{0};
            uint64_t m_cleanup_threshold = 10000;

        public:
            void Delete(int vector_id) {
                // 软删除: 标记为删除
                m_nodes[vector_id].deleted = true;
                m_nodes[vector_id].delete_time = GetTimestamp();
                m_deleted_count.fetch_add(1, std::memory_order_relaxed);

                // 检查是否需要清理
                if (m_deleted_count.load(std::memory_order_relaxed) >=
                    m_cleanup_threshold) {
                    CleanupDeleted();
                }
            }

        private:
            void CleanupDeleted() {
                std::cout << "Cleaning up deleted nodes...\n";

                uint64_t current_time = GetTimestamp();
                std::vector<int> to_delete;

                // 1. 找出长时间删除的节点
                for (size_t i = 0; i < m_nodes.size(); i++) {
                    if (m_nodes[i].deleted &&
                        (current_time - m_nodes[i].delete_time > 3600)) {  // 1小时
                        to_delete.push_back(i);
                    }
                }

                // 2. 真正删除这些节点
                for (int id : to_delete) {
                    // 重建邻居连接
                    RebuildNeighbors(id);

                    // 释放内存
                    delete[] m_nodes[id].vector;
                    m_nodes[id].vector = nullptr;

                    m_deleted_count.fetch_sub(1, std::memory_order_relaxed);
                }

                std::cout << "Cleaned up " << to_delete.size() << " nodes\n";
            }

            void RebuildNeighbors(int deleted_id) {
                // 为删除节点的邻居重建连接
                auto& deleted_node = m_nodes[deleted_id];

                for (int neighbor_id : deleted_node.neighbors) {
                    auto& neighbors = m_nodes[neighbor_id].neighbors;

                    // 删除到删除节点的连接
                    neighbors.erase(
                        std::remove(neighbors.begin(), neighbors.end(), deleted_id),
                        neighbors.end()
                    );

                    // 寻找替代节点
                    auto alternatives = SearchKNN(
                        m_nodes[neighbor_id].vector,
                        10
                    );

                    for (int alt_id : alternatives) {
                        if (!m_nodes[alt_id].deleted && alt_id != deleted_id) {
                            neighbors.push_back(alt_id);
                            break;
                        }
                    }
                }
            }

            uint64_t GetTimestamp() {
                return std::chrono::duration_cast<std::chrono::seconds>(
                    std::chrono::system_clock::now().time_since_epoch()
                ).count();
            }
        };

    }
}
```

### 3.2 版本管理

```cpp
namespace SPTAG {
    namespace Versioning {

        // 版本化的向量索引
        class VersionedIndex {
        private:
            struct VectorVersion {
                float* data;
                uint64_t version;
                bool active;
            };

            std::unordered_map<int, VectorVersion> m_vectors;
            std::atomic<uint64_t> m_current_version{0};

        public:
            // 更新向量 (创建新版本)
            void Update(int vector_id, float* new_data) {
                uint64_t new_version = m_current_version.fetch_add(1, std::memory_order_relaxed);

                // 创建新版本
                VectorVersion new_v;
                new_v.data = new_data;
                new_v.version = new_version;
                new_v.active = true;

                // 标记旧版本为不活跃
                if (m_vectors.find(vector_id) != m_vectors.end()) {
                    m_vectors[vector_id].active = false;
                }

                // 插入新版本
                m_vectors[vector_id] = new_v;

                // 定期清理旧版本
                if (new_version % 1000 == 0) {
                    CleanupOldVersions();
                }
            }

            // 读取向量 (读取最新版本)
            float* Get(int vector_id) {
                auto it = m_vectors.find(vector_id);
                if (it != m_vectors.end() && it->second.active) {
                    return it->second.data;
                }
                return nullptr;
            }

            // 快照读取 (读取特定版本)
            std::vector<float*> GetSnapshot(uint64_t version) {
                std::vector<float*> snapshot;

                for (auto& kv : m_vectors) {
                    if (kv.second.version <= version && kv.second.active) {
                        snapshot.push_back(kv.second.data);
                    }
                }

                return snapshot;
            }

        private:
            void CleanupOldVersions() {
                uint64_t min_version = m_current_version.load(std::memory_order_relaxed) - 10;

                for (auto it = m_vectors.begin(); it != m_vectors.end();) {
                    if (!it->second.active &&
                        it->second.version < min_version) {
                        // 删除旧版本
                        delete[] it->second.data;
                        it = m_vectors.erase(it);
                    } else {
                        ++it;
                    }
                }
            }
        };

    }
}
```

## 四、性能优化

### 4.1 批量插入

```cpp
// 批量插入优化
class BatchInsertOptimizer {
public:
    void BatchInsert(const std::vector<float*>& vectors,
                    const std::vector<int>& ids) {

        const size_t batch_size = 1000;

        for (size_t i = 0; i < vectors.size(); i += batch_size) {
            size_t end = std::min(i + batch_size, vectors.size());

            // 并行插入batch
            std::vector<std::future<void>> futures;

            for (size_t j = i; j < end; j++) {
                auto future = std::async(std::launch::async, [this, &vectors, &ids, j]() {
                    this->Insert(vectors[j], ids[j]);
                });
                futures.push_back(std::move(future));
            }

            // 等待batch完成
            for (auto& future : futures) {
                future.wait();
            }

            // 批次完成后，优化图结构
            OptimizeGraphLocal(i, end);
        }
    }

private:
    void OptimizeGraphLocal(size_t start, size_t end) {
        // 优化新插入节点周围的图结构
        // ...
    }
};
```

## 五、实战练习

### 练习1: 实现简单的增量索引

```cpp
class SimpleIncrementalIndex {
public:
    void Insert(float* vector, int id);
    void Delete(int id);
    std::vector<int> Search(float* query, int k);

private:
    // TODO: 实现
};
```

### 练习2: 实现缓冲层flush机制

```cpp
class BufferLayer {
public:
    void Add(float* vector, int id);
    bool Flush();  // 返回是否成功flush
    size_t Size();
};
```

### 练习3: 性能测试

```bash
# 对比静态索引 vs 动态索引
python benchmark_incremental.py \
    --insert-interval 100 \
    --total-inserts 100000 \
    --queries-per-interval 1000
```

## 六、总结

### 关键要点

1. **分层索引**平衡性能与更新
2. **软删除**避免立即重建
3. **并发控制**支持多线程更新
4. **批量操作**减少开销
5. **定期优化**防止性能退化

### 策略选择

```markdown
## 更新策略选择

少量更新 (< 0.1%/天):
→ 直接插入 + 定期重建

中等更新 (0.1%-1%/天):
→ SPFresh分层策略

大量更新 (> 1%/天):
→ 动态图 + 并发插入
```

### 扩展资源

- [Dynamic Index Structures](https://arxiv.org/abs/2005.10254)
- [SPFresh Implementation](AnnService/inc/Core/SPFresh/)

---

**课程提醒**: 实时索引更新是生产环境的关键需求。掌握增量更新技术，你的系统就能支持持续的数据流入。

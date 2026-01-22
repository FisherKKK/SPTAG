# 图索引算法实战案例集

## 案例概述

本文档提供图索引算法的实战案例，展示SPTAG中RNG(Relative Neighborhood Graph)和NSW(Navigable Small World)图的生产实践。

---

## 案例1: 图索引构建性能优化

### 场景描述

**问题**: 构建十亿级向量索引耗时过长。

**原始实现**:
```cpp
// 朴素构建: O(n²)复杂度
class NaiveGraphBuilder {
public:
    void BuildGraph(const std::vector<float*>& vectors, size_t dim) {
        size_t n = vectors.size();

        // 为每个点找所有邻居
        for (size_t i = 0; i < n; ++i) {
            std::vector<std::pair<float, size_t>> distances;

            // 计算到所有其他点的距离
            for (size_t j = 0; j < n; ++j) {
                if (i == j) continue;

                float dist = ComputeDistance(vectors[i], vectors[j], dim);
                distances.emplace_back(dist, j);
            }

            // 排序选择Top-K
            std::partial_sort(distances.begin(),
                            distances.begin() + K,
                            distances.end());

            // 添加边
            for (size_t k = 0; k < K; ++k) {
                graph_[i].push_back(distances[k].second);
            }

            if (i % 10000 == 0) {
                std::cout << "Processed " << i << " nodes" << std::endl;
            }
        }
    }

private:
    std::vector<std::vector<size_t>> graph_;
    const size_t K = 32;  // 每个节点的邻居数
};
```

**性能问题**:
```
数据量: 100万向量
构建时间: 约15小时 (O(n²))
内存峰值: 80 GB
```

### 优化方案1: 分批构建

```cpp
class BatchGraphBuilder {
public:
    void BuildGraph(const std::vector<float*>& vectors, size_t dim) {
        size_t n = vectors.size();
        const size_t BATCH_SIZE = 10000;

        // 1. 分批处理
        for (size_t batch_start = 0; batch_start < n; batch_start += BATCH_SIZE) {
            size_t batch_end = std::min(batch_start + BATCH_SIZE, n);

            // 2. 为当前批次找邻居
            #pragma omp parallel for
            for (size_t i = batch_start; i < batch_end; ++i) {
                auto neighbors = FindNeighbors(vectors[i], vectors, dim);
                graph_[i] = neighbors;
            }

            std::cout << "Batch " << (batch_start / BATCH_SIZE)
                     << " completed" << std::endl;
        }

        // 3. 添加反向边
        AddReverseEdges();
    }

private:
    std::vector<std::vector<size_t>> FindNeighbors(
        float* query,
        const std::vector<float*>& vectors,
        size_t dim) {

        // 使用候选集而不是全量扫描
        std::vector<std::pair<float, size_t>> candidates;

        // 策略1: 随机采样
        size_t sample_size = std::min(vectors.size(), size_t(1000));
        std::vector<size_t> sampled = RandomSample(vectors.size(), sample_size);

        for (size_t idx : sampled) {
            float dist = ComputeDistance(query, vectors[idx], dim);
            candidates.emplace_back(dist, idx);
        }

        // 策略2: 使用已有图的邻居
        // 如果已经有一些边,从邻居的邻居中找
        // ...

        // 选择Top-K
        std::partial_sort(candidates.begin(),
                        candidates.begin() + K,
                        candidates.end());

        std::vector<size_t> neighbors;
        for (size_t i = 0; i < std::min(K, candidates.size()); ++i) {
            neighbors.push_back(candidates[i].second);
        }

        return neighbors;
    }

    void AddReverseEdges() {
        // 添加反向边使图无向
        for (size_t i = 0; i < graph_.size(); ++i) {
            for (size_t neighbor : graph_[i]) {
                // 如果反向边不存在,添加
                if (std::find(graph_[neighbor].begin(),
                             graph_[neighbor].end(),
                             i) == graph_[neighbor].end()) {
                    graph_[neighbor].push_back(i);
                }
            }
        }
    }

    const size_t K = 32;
};
```

**性能提升**:
```
构建时间: 15小时 → 2小时 (7.5x提升)
内存峰值: 80 GB → 12 GB
```

### 优化方案2: 增量构建

```cpp
class IncrementalGraphBuilder {
public:
    void BuildIncremental(const std::vector<float*>& vectors, size_t dim) {
        size_t n = vectors.size();

        // 从一个小种子集开始
        const size_t SEED_SIZE = 1000;

        // 1. 构建初始种子图
        std::cout << "Building seed graph..." << std::endl;
        for (size_t i = 0; i < SEED_SIZE; ++i) {
            for (size_t j = i + 1; j < SEED_SIZE; ++j) {
                float dist = ComputeDistance(vectors[i], vectors[j], dim);
                if (dist < threshold_) {
                    AddEdge(i, j);
                }
            }
        }

        // 2. 逐个添加剩余点
        for (size_t i = SEED_SIZE; i < n; ++i) {
            InsertNode(vectors[i], i, dim);

            if (i % 10000 == 0) {
                std::cout << "Inserted " << i << " nodes" << std::endl;
            }
        }

        // 3. 图精化
        std::cout << "Refining graph..." << std::endl;
        RefineGraph(vectors, dim);
    }

private:
    void InsertNode(float* vector, size_t node_id, size_t dim) {
        // 1. 使用贪婪搜索找到近邻
        auto neighbors = GreedySearch(vector, dim);

        // 2. 连接到最近的K个邻居
        for (size_t neighbor_id : neighbors) {
            AddEdge(node_id, neighbor_id);
        }

        // 3. 动态剪枝: 如果邻居数超过K,删除最远的边
        PruneEdges(node_id, vector, dim);
    }

    std::vector<size_t> GreedySearch(float* query, size_t dim) {
        std::unordered_set<size_t> visited;
        auto pq = std::make_unique<PriorityQueue>();

        // 从随机入口点开始
        size_t entry = RandomEntry();
        pq->Push(entry, 0.0);

        std::vector<size_t> result;

        while (!pq->Empty() && result.size() < K) {
            auto current = pq->Pop();

            if (visited.count(current.id) > 0) continue;
            visited.insert(current.id);

            result.push_back(current.id);

            // 检查邻居
            for (size_t neighbor : graph_[current.id]) {
                if (visited.count(neighbor) == 0) {
                    float dist = ComputeDistance(query,
                                               vectors_[neighbor],
                                               dim);
                    pq->Push(neighbor, dist);
                }
            }
        }

        return result;
    }

    void PruneEdges(size_t node_id, float* vector, size_t dim) {
        if (graph_[node_id].size() <= K) return;

        // 计算到所有邻居的距离
        std::vector<std::pair<float, size_t>> distances;
        for (size_t neighbor : graph_[node_id]) {
            float dist = ComputeDistance(vector, vectors_[neighbor], dim);
            distances.emplace_back(dist, neighbor);
        }

        // 排序并保留最近的K个
        std::sort(distances.begin(), distances.end());
        graph_[node_id].clear();
        for (size_t i = 0; i < K; ++i) {
            graph_[node_id].push_back(distances[i].second);
        }
    }

    void RefineGraph(const std::vector<float*>& vectors, size_t dim) {
        // 通过迭代精化提高图质量
        const int ITERATIONS = 3;

        for (int iter = 0; iter < ITERATIONS; ++iter) {
            // 为每个节点重新找更好的邻居
            #pragma omp parallel for
            for (size_t i = 0; i < graph_.size(); ++i) {
                auto better_neighbors = FindBetterNeighbors(i, vectors, dim);
                graph_[i] = better_neighbors;
            }
        }
    }

    std::vector<std::vector<size_t>> graph_;
    std::vector<float*> vectors_;
    const size_t K = 32;
    float threshold_ = 0.5;
};
```

**性能提升**:
```
构建时间: 2小时 → 30分钟 (4x提升)
图质量: 召回率提升5%
```

---

## 案例2: 图搜索算法优化

### 场景描述

**问题**: 大规模图搜索延迟过高。

**基础搜索实现**:
```cpp
std::vector<Result> GraphSearch(const float* query, size_t top_k) {
    std::unordered_set<size_t> visited;
    auto pq = std::make_unique<PriorityQueue>();  // 最大堆

    // 从随机入口点开始
    size_t entry = RandomEntryPoint();
    float entry_dist = ComputeDistance(query, vectors_[entry], dim_);
    pq->Push(entry, entry_dist);

    while (!pq->Empty()) {
        auto current = pq->Pop();

        if (visited.count(current.id) > 0) continue;
        visited.insert(current.id);

        // 找到足够的候选就停止
        if (visited.size() >= ef_search_) {
            break;
        }

        // 检查所有邻居
        for (size_t neighbor : graph_[current.id]) {
            if (visited.count(neighbor) == 0) {
                float dist = ComputeDistance(query, vectors_[neighbor], dim_);
                pq->Push(neighbor, dist);
            }
        }
    }

    // 返回Top-K
    std::vector<Result> results(visited.begin(), visited.end());
    std::partial_sort(results.begin(), results.begin() + top_k, results.end());
    results.resize(top_k);

    return results;
}
```

**性能问题**:
```
P99延迟: 250ms (过高)
吞吐量: 400 QPS
```

### 优化方案1: 动态停止条件

```cpp
class OptimizedGraphSearch {
public:
    std::vector<Result> Search(const float* query, size_t top_k) {
        std::unordered_set<size_t> visited;
        std::priority_queue<Result, std::vector<Result>, std::greater<Result>> candidate_pq;  // 最小堆
        std::priority_queue<Result> result_pq;  // 最大堆

        // 从多个入口点开始
        auto entry_points = GetEntryPoints(query);
        for (size_t entry : entry_points) {
            float dist = ComputeDistance(query, vectors_[entry], dim_);
            candidate_pq.push(Result{entry, dist});
        }

        float threshold = std::numeric_limits<float>::max();

        while (!candidate_pq.empty()) {
            auto current = candidate_pq.top();
            candidate_pq.pop();

            // 动态剪枝: 如果当前候选已经比结果集最差的还差,停止
            if (current.distance > threshold) {
                break;
            }

            if (visited.count(current.id) > 0) continue;
            visited.insert(current.id);

            // 更新结果集
            if (result_pq.size() < top_k) {
                result_pq.push(current);
                if (result_pq.size() == top_k) {
                    threshold = result_pq.top().distance;
                }
            } else if (current.distance < threshold) {
                result_pq.pop();
                result_pq.push(current);
                threshold = result_pq.top().distance;
            }

            // 检查邻居
            for (size_t neighbor : graph_[current.id]) {
                if (visited.count(neighbor) == 0) {
                    float dist = ComputeDistance(query, vectors_[neighbor], dim_);

                    // 剪枝: 只有可能改善结果的才加入
                    if (dist < threshold) {
                        candidate_pq.push(Result{neighbor, dist});
                    }
                }
            }
        }

        // 提取结果
        std::vector<Result> results;
        while (!result_pq.empty()) {
            results.push_back(result_pq.top());
            result_pq.pop();
        }
        std::reverse(results.begin(), results.end());

        return results;
    }

private:
    std::vector<size_t> GetEntryPoints(const float* query) {
        // 使用预计算的质心找到最近的几个入口点
        std::vector<std::pair<float, size_t>> centroid_distances;

        for (size_t i = 0; i < centroids_.size(); ++i) {
            float dist = ComputeDistance(query, centroids_[i], dim_);
            centroid_distances.emplace_back(dist, i);
        }

        std::sort(centroid_distances.begin(), centroid_distances.end());

        // 返回最近的几个质心对应的入口点
        std::vector<size_t> entries;
        for (size_t i = 0; i < std::min(size_t(3), centroid_distances.size()); ++i) {
            entries.push_back(centroid_entry_points_[centroid_distances[i].second]);
        }

        return entries;
    }

    std::vector<std::vector<size_t>> graph_;
    std::vector<float*> vectors_;
    std::vector<float*> centroids_;
    std::vector<size_t> centroid_entry_points_;
    size_t dim_;
    size_t ef_search_ = 50;
};
```

**性能提升**:
```
P99延迟: 250ms → 45ms (5.6x提升)
吞吐量: 400 QPS → 2200 QPS (5.5x提升)
召回率: 98% → 97% (轻微下降)
```

### 优化方案2: SIMD加速距离计算

```cpp
class SIMDGraphSearch : public OptimizedGraphSearch {
protected:
    float ComputeDistance(const float* a, const float* b, size_t dim) override {
        // 使用AVX2计算L2距离
        return ComputeL2Distance_AVX2(a, b, dim);
    }

private:
    float ComputeL2Distance_AVX2(const float* a, const float* b, size_t dim) {
        __m256 sum = _mm256_setzero_ps();

        size_t i = 0;
        for (; i + 8 <= dim; i += 8) {
            __m256 va = _mm256_loadu_ps(a + i);
            __m256 vb = _mm256_loadu_ps(b + i);
            __m256 diff = _mm256_sub_ps(va, vb);
            __m256 squared = _mm256_mul_ps(diff, diff);
            sum = _mm256_add_ps(sum, squared);
        }

        // 水平求和
        float result[8];
        _mm256_storeu_ps(result, sum);
        float total = result[0] + result[1] + result[2] + result[3] +
                     result[4] + result[5] + result[6] + result[7];

        // 处理剩余
        for (; i < dim; ++i) {
            float diff = a[i] - b[i];
            total += diff * diff;
        }

        return std::sqrt(total);
    }
};
```

**性能提升**:
```
P99延迟: 45ms → 15ms (3x提升)
吞吐量: 2200 QPS → 6600 QPS (3x提升)
```

---

## 案例3: 图压缩与存储优化

### 场景描述

**问题**: 图索引占用内存过大，10亿向量需要200+GB内存。

### 压缩方案1: 差分编码

```cpp
class CompressedGraph {
public:
    struct CompressedNode {
        uint32_t base_offset;      // 邻居列表的基准偏移
        uint16_t neighbor_count;   // 邻居数量

        // 邻居ID使用差分编码存储
        // 例如: [100, 101, 105, 110] → [100, +1, +4, +5]
        std::vector<uint16_t> neighbor_deltas;
    };

    void Compress(const std::vector<std::vector<size_t>>& original_graph) {
        compressed_nodes_.resize(original_graph.size());

        for (size_t i = 0; i < original_graph.size(); ++i) {
            CompressNode(i, original_graph[i]);
        }
    }

    std::vector<size_t> GetNeighbors(size_t node_id) const {
        const auto& node = compressed_nodes_[node_id];
        std::vector<size_t> neighbors;

        size_t current = 0;
        for (uint16_t delta : node.neighbor_deltas) {
            current += delta;
            neighbors.push_back(current);
        }

        return neighbors;
    }

private:
    void CompressNode(size_t node_id, const std::vector<size_t>& neighbors) {
        auto& node = compressed_nodes_[node_id];

        node.neighbor_count = neighbors.size();

        if (neighbors.empty()) return;

        // 差分编码
        size_t prev = 0;
        for (size_t neighbor : neighbors) {
            uint16_t delta = static_cast<uint16_t>(neighbor - prev);
            node.neighbor_deltas.push_back(delta);
            prev = neighbor;
        }
    }

    std::vector<CompressedNode> compressed_nodes_;
};
```

**压缩效果**:
```
原始大小: 200 GB (每个ID 8字节)
压缩后:  80 GB (差分编码平均3字节/边)
压缩率:  2.5x
```

### 压缩方案2: 图分割

```cpp
class ShardedGraph {
public:
    void Build(const std::vector<std::vector<size_t>>& original_graph,
              size_t num_shards) {
        // 1. 根据节点ID范围分片
        size_t nodes_per_shard = (original_graph.size() + num_shards - 1) / num_shards;

        for (size_t shard_id = 0; shard_id < num_shards; ++shard_id) {
            size_t start = shard_id * nodes_per_shard;
            size_t end = std::min(start + nodes_per_shard, original_graph.size());

            shards_.emplace_back();
            for (size_t i = start; i < end; ++i) {
                shards_.back().AddNode(i, original_graph[i]);
            }
        }

        // 2. 压缩每个分片
        for (auto& shard : shards_) {
            shard.Compress();
        }
    }

    std::vector<size_t> GetNeighbors(size_t node_id) const {
        size_t shard_id = node_id / nodes_per_shard_;
        return shards_[shard_id].GetNeighbors(node_id);
    }

private:
    struct GraphShard {
        void AddNode(size_t node_id, const std::vector<size_t>& neighbors) {
            nodes_[node_id] = neighbors;
        }

        void Compress() {
            // 压缩本地节点
            compressor_.Compress(nodes_);
        }

        std::vector<size_t> GetNeighbors(size_t node_id) const {
            return compressor_.GetNeighbors(node_id);
        }

        std::unordered_map<size_t, std::vector<size_t>> nodes_;
        CompressedGraph compressor_;
    };

    std::vector<GraphShard> shards_;
    size_t nodes_per_shard_;
};
```

**优势**:
- 更好的缓存局部性
- 支持并行访问
- 易于分布式部署

---

## 案例4: 图质量评估与改进

### 评估指标

```cpp
class GraphQualityEvaluator {
public:
    struct Metrics {
        double avg_degree;           // 平均度数
        double max_degree;           // 最大度数
        double diameter;             // 图直径
        double clustering_coeff;     // 聚类系数
        double avg_shortest_path;    // 平均最短路径
    };

    Metrics Evaluate(const std::vector<std::vector<size_t>>& graph) {
        Metrics m;

        m.avg_degree = CalculateAvgDegree(graph);
        m.max_degree = CalculateMaxDegree(graph);
        m.diameter = CalculateDiameter(graph);
        m.clustering_coeff = CalculateClusteringCoefficient(graph);
        m.avg_shortest_path = CalculateAvgShortestPath(graph);

        return m;
    }

    void PrintReport(const Metrics& m) {
        std::cout << "=== Graph Quality Report ===" << std::endl;
        std::cout << "Average degree: " << m.avg_degree << std::endl;
        std::cout << "Max degree: " << m.max_degree << std::endl;
        std::cout << "Diameter: " << m.diameter << std::endl;
        std::cout << "Clustering coefficient: " << m.clustering_coeff << std::endl;
        std::cout << "Average shortest path: " << m.avg_shortest_path << std::endl;

        // 质量评分
        double score = CalculateQualityScore(m);
        std::cout << "\nQuality score: " << score << "/100" << std::endl;

        if (score > 80) {
            std::cout << "Rating: Excellent" << std::endl;
        } else if (score > 60) {
            std::cout << "Rating: Good" << std::endl;
        } else {
            std::cout << "Rating: Needs improvement" << std::endl;
        }
    }

private:
    double CalculateAvgDegree(const std::vector<std::vector<size_t>>& graph) {
        size_t total = 0;
        for (const auto& neighbors : graph) {
            total += neighbors.size();
        }
        return static_cast<double>(total) / graph.size();
    }

    double CalculateMaxDegree(const std::vector<std::vector<size_t>>& graph) {
        size_t max = 0;
        for (const auto& neighbors : graph) {
            max = std::max(max, neighbors.size());
        }
        return static_cast<double>(max);
    }

    double CalculateDiameter(const std::vector<std::vector<size_t>>& graph) {
        // 使用BFS计算直径
        size_t diameter = 0;

        // 采样部分节点进行BFS
        const size_t SAMPLE_SIZE = 100;
        std::vector<size_t> samples = RandomSample(graph.size(), SAMPLE_SIZE);

        for (size_t start : samples) {
            auto distances = BFS(graph, start);
            size_t max_dist = *std::max_element(distances.begin(), distances.end());
            diameter = std::max(diameter, max_dist);
        }

        return static_cast<double>(diameter);
    }

    std::vector<size_t> BFS(const std::vector<std::vector<size_t>>& graph,
                           size_t start) {
        std::vector<size_t> distances(graph.size(), std::numeric_limits<size_t>::max());
        std::queue<size_t> q;

        distances[start] = 0;
        q.push(start);

        while (!q.empty()) {
            size_t current = q.front();
            q.pop();

            for (size_t neighbor : graph[current]) {
                if (distances[neighbor] == std::numeric_limits<size_t>::max()) {
                    distances[neighbor] = distances[current] + 1;
                    q.push(neighbor);
                }
            }
        }

        return distances;
    }

    double CalculateClusteringCoefficient(const std::vector<std::vector<size_t>>& graph) {
        // TODO: 实现聚类系数计算
        return 0.0;
    }

    double CalculateAvgShortestPath(const std::vector<std::vector<size_t>>& graph) {
        // TODO: 实现平均最短路径计算
        return 0.0;
    }

    double CalculateQualityScore(const Metrics& m) {
        // 简单的评分函数
        double score = 0.0;

        // 平均度数 (理想值: 32-64)
        if (m.avg_degree >= 32 && m.avg_degree <= 64) {
            score += 25;
        } else {
            score += 25 * (1 - std::abs(m.avg_degree - 48) / 48);
        }

        // 直径 (越小越好)
        score += 25 * std::exp(-m.diameter / 10.0);

        // 聚类系数
        score += 25 * m.clustering_coeff;

        // 最短路径
        score += 25 * std::exp(-m.avg_shortest_path / 5.0);

        return score;
    }
};
```

---

## 案例5: 生产环境图搜索监控

### 性能监控

```cpp
class GraphSearchMonitor {
public:
    struct SearchStats {
        size_t total_searches;
        size_t total_nodes_visited;
        double avg_nodes_per_search;
        double p50_nodes_visited;
        double p99_nodes_visited;
        double avg_search_time_ms;
    };

    void RecordSearch(size_t nodes_visited, double time_ms) {
        std::lock_guard<std::mutex> lock(mutex_);

        total_searches_++;
        total_nodes_visited_ += nodes_visited;
        search_times_.push_back(time_ms);
        nodes_visited_.push_back(nodes_visited);

        // 保持最近的10000次记录
        if (search_times_.size() > 10000) {
            search_times_.pop_front();
            nodes_visited_.pop_front();
        }
    }

    SearchStats GetStats() const {
        SearchStats stats;
        stats.total_searches = total_searches_;
        stats.total_nodes_visited = total_nodes_visited_;
        stats.avg_nodes_per_search = static_cast<double>(total_nodes_visited_) / total_searches_;

        // 计算百分位数
        auto sorted_times = std::vector<double>(search_times_.begin(), search_times_.end());
        std::sort(sorted_times.begin(), sorted_times.end());

        if (!sorted_times.empty()) {
            stats.p50_nodes_visited = sorted_times[sorted_times.size() * 0.5];
            stats.p99_nodes_visited = sorted_times[sorted_times.size() * 0.99];
            stats.avg_search_time_ms = std::accumulate(sorted_times.begin(), sorted_times.end(), 0.0) / sorted_times.size();
        }

        return stats;
    }

    void PrintReport() {
        auto stats = GetStats();

        std::cout << "=== Graph Search Statistics ===" << std::endl;
        std::cout << "Total searches: " << stats.total_searches << std::endl;
        std::cout << "Avg nodes visited: " << stats.avg_nodes_per_search << std::endl;
        std::cout << "P50 nodes visited: " << stats.p50_nodes_visited << std::endl;
        std::cout << "P99 nodes visited: " << stats.p99_nodes_visited << std::endl;
        std::cout << "Avg search time: " << stats.avg_search_time_ms << " ms" << std::endl;
    }

private:
    mutable std::mutex mutex_;
    size_t total_searches_ = 0;
    size_t total_nodes_visited_ = 0;
    std::deque<double> search_times_;
    std::deque<size_t> nodes_visited_;
};

// 使用
class MonitoredGraphSearch {
public:
    std::vector<Result> Search(const float* query, size_t top_k) {
        auto start = std::chrono::high_resolution_clock::now();

        auto results = graph_search_->Search(query, top_k);

        auto end = std::chrono::high_resolution_clock::now();
        double time_ms = std::chrono::duration<double, std::milli>(end - start).count();

        size_t nodes_visited = graph_search_->GetNodesVisited();
        monitor_.RecordSearch(nodes_visited, time_ms);

        return results;
    }

    void PrintStats() {
        monitor_.PrintReport();
    }

private:
    std::unique_ptr<OptimizedGraphSearch> graph_search_;
    GraphSearchMonitor monitor_;
};
```

---

## 图索引优化检查清单

### 构建优化 ✓
- [ ] 使用增量构建而非全量构建
- [ ] 实现批量处理减少I/O
- [ ] 动态剪枝控制图大小
- [ ] 图精化提高质量

### 搜索优化 ✓
- [ ] 实现动态停止条件
- [ ] 多入口点策略
- [ ] SIMD加速距离计算
- [ ] 预取优化

### 存储优化 ✓
- [ ] 差分编码压缩
- [ ] 图分割提高局部性
- [ ] 混合存储(内存+SSD)
- [ ] 序列化格式优化

### 监控验证 ✓
- [ ] 图质量评估
- [ ] 搜索性能监控
- [ ] 召回率验证
- [ ] 压力测试

---

## 性能参考数据

| 优化技术 | 构建时间 | 搜索延迟 | 召回率 | 内存占用 |
|---------|---------|---------|--------|---------|
| 朴素构建 | 15h | 250ms | 98% | 200 GB |
| 分批构建 | 2h | 250ms | 98% | 200 GB |
| 增量构建 | 30min | 250ms | 98% | 200 GB |
| 优化搜索 | 30min | 45ms | 97% | 200 GB |
| SIMD加速 | 30min | 15ms | 97% | 200 GB |
| 图压缩 | 30min | 15ms | 97% | 80 GB |

---

**教师寄语**: 图索引是ANN搜索的核心技术。记住:**构建质量决定搜索效果,搜索效率决定系统性能**。平衡质量和效率,才能生产可用!

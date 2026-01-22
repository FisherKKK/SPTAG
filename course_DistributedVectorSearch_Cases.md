# 分布式向量搜索实战案例集

## 案例概述

本文档提供分布式向量索引的生产实践案例，展示如何构建大规模、高可用的向量搜索集群。

---

## 案例1: 分片策略设计

### 场景描述

**需求**: 10亿向量，单机内存无法容纳，需要分布式部署。

**集群配置**:
```
节点数: 20台
每台配置: 256GB RAM, 48核
总向量: 10亿
向量维度: 128维
总数据量: ~500GB
```

### 方案1: 哈希分片

```cpp
class HashShardingStrategy {
public:
    // 初始化分片映射
    void Initialize(const std::vector<std::string>& shard_addresses) {
        shards_ = shard_addresses;
        num_shards_ = shard_addresses.size();
    }

    // 计算向量所属分片
    size_t GetShard(const float* vector, size_t dim) const {
        // 使用向量ID或内容哈希
        uint64_t hash = ComputeVectorHash(vector, dim);
        return hash % num_shards_;
    }

    // 插入向量
    void InsertVector(const float* vector, size_t dim, uint64_t vector_id) {
        size_t shard_id = GetShard(vector, dim);

        // 发送到对应分片
        SendToShard(shard_id, "INSERT", vector, dim, vector_id);
    }

    // 搜索向量
    std::vector<Result> Search(const float* query, size_t dim, size_t k) {
        // 方案A: 广播到所有分片
        std::vector<std::future<std::vector<Result>>> futures;

        for (size_t shard_id = 0; shard_id < num_shards_; ++shard_id) {
            futures.push_back(thread_pool_.submit([this, shard_id, query, dim, k]() {
                return SearchShard(shard_id, query, dim, k);
            }));
        }

        // 收集结果
        std::vector<Result> all_results;
        for (auto& f : futures) {
            auto results = f.get();
            all_results.insert(all_results.end(), results.begin(), results.end());
        }

        // 全局Top-K
        std::partial_sort(all_results.begin(),
                        all_results.begin() + k,
                        all_results.end());
        all_results.resize(k);

        return all_results;
    }

private:
    std::vector<std::string> shards_;
    size_t num_shards_;
    ThreadPool thread_pool_;

    uint64_t ComputeVectorHash(const float* vector, size_t dim) {
        // 使用std::hash
        std::hash<std::string> hasher;
        std::string str(reinterpret_cast<const char*>(vector), dim * sizeof(float));
        return hasher(str);
    }

    std::vector<Result> SearchShard(size_t shard_id,
                                   const float* query,
                                   size_t dim,
                                   size_t k) {
        // RPC调用到分片
        // ...
        return {};
    }

    void SendToShard(size_t shard_id,
                    const std::string& action,
                    const float* vector,
                    size_t dim,
                    uint64_t vector_id) {
        // RPC调用
        // ...
    }
};
```

**优势**:
- ✓ 实现简单
- ✓ 数据分布均匀

**劣势**:
- ✗ 搜索需要广播到所有分片
- ✗ 网络开销大

### 方案2: 空间分片 (K-means)

```cpp
class SpatialShardingStrategy {
public:
    // 训练分片: 使用K-means聚类
    void TrainShards(const std::vector<float*>& vectors,
                    size_t dim,
                    size_t num_shards) {

        std::cout << "Training shard centroids..." << std::endl;

        // 1. 初始化质心
        InitializeCentroids(vectors, dim, num_shards);

        // 2. K-means迭代
        const int MAX_ITERATIONS = 100;
        for (int iter = 0; iter < MAX_ITERATIONS; ++iter) {
            // 2.1 分配向量到最近的质心
            AssignVectorsToShards(vectors, dim);

            // 2.2 更新质心
            UpdateCentroids(vectors, dim);

            // 2.3 检查收敛
            if (HasConverged()) {
                std::cout << "Converged at iteration " << iter << std::endl;
                break;
            }
        }

        // 3. 将向量发送到对应分片
        RedistributeVectors(vectors, dim);
    }

    // 搜索: 只搜索最近的几个分片
    std::vector<Result> Search(const float* query, size_t dim, size_t k) {
        // 1. 找到最近的质心(分片)
        auto nearest_shards = FindNearestShards(query, dim, 3);  // 只搜索最近的3个分片

        // 2. 并行搜索这些分片
        std::vector<std::future<std::vector<Result>>> futures;

        for (size_t shard_id : nearest_shards) {
            futures.push_back(thread_pool_.submit([this, shard_id, query, dim, k]() {
                return SearchShard(shard_id, query, dim, k);
            }));
        }

        // 3. 收集并合并结果
        std::vector<Result> all_results;
        for (auto& f : futures) {
            auto results = f.get();
            all_results.insert(all_results.end(), results.begin(), results.end());
        }

        std::partial_sort(all_results.begin(),
                        all_results.begin() + k,
                        all_results.end());
        all_results.resize(k);

        return all_results;
    }

private:
    std::vector<std::vector<float>> centroids_;  // 每个分片的质心
    std::vector<std::string> shard_addresses_;
    ThreadPool thread_pool_;

    void InitializeCentroids(const std::vector<float*>& vectors,
                           size_t dim,
                           size_t num_shards) {
        // 随机选择初始质心
        std::random_device rd;
        std::mt19937 gen(rd());
        std::uniform_int_distribution<size_t> dis(0, vectors.size() - 1);

        centroids_.resize(num_shards);
        for (size_t i = 0; i < num_shards; ++i) {
            size_t idx = dis(gen);
            centroids_[i].assign(vectors[idx], vectors[idx] + dim);
        }
    }

    void AssignVectorsToShards(const std::vector<float*>& vectors, size_t dim) {
        // 计算每个向量到质心的距离
        // 分配到最近的质心
        // ...
    }

    void UpdateCentroids(const std::vector<float*>& vectors, size_t dim) {
        // 重新计算每个分片的质心
        // ...
    }

    bool HasConverged() {
        // 检查质心是否变化很小
        // ...
        return false;
    }

    void RedistributeVectors(const std::vector<float*>& vectors, size_t dim) {
        // 将向量发送到对应分片
        // ...
    }

    std::vector<size_t> FindNearestShards(const float* query,
                                         size_t dim,
                                         size_t num_shards) {
        std::vector<std::pair<float, size_t>> distances;

        for (size_t i = 0; i < centroids_.size(); ++i) {
            float dist = ComputeDistance(query, centroids_[i].data(), dim);
            distances.emplace_back(dist, i);
        }

        std::partial_sort(distances.begin(),
                        distances.begin() + num_shards,
                        distances.end());

        std::vector<size_t> shard_ids;
        for (size_t i = 0; i < num_shards; ++i) {
            shard_ids.push_back(distances[i].second);
        }

        return shard_ids;
    }
};
```

**优势**:
- ✓ 搜索只需访问部分分片
- ✓ 减少网络开销
- ✓ 更好的空间局部性

**劣势**:
- ✗ 需要训练阶段
- ✗ 数据分布可能不均

---

## 案例2: 分布式聚合器设计

### 架构设计

```cpp
class DistributedAggregator {
public:
    struct AggregatorConfig {
        std::vector<std::string> shard_addresses;
        size_t num_shards;
        size_t search_parallelism;  // 并行搜索的分片数
        size_t top_k;
        size_t timeout_ms;
    };

    void Initialize(const AggregatorConfig& config) {
        config_ = config;

        // 初始化连接池
        for (const auto& addr : config_.shard_addresses) {
            connection_pools_[addr] = std::make_unique<RPCClientPool>(addr, 10);
        }

        // 启动后台线程处理搜索
        worker_threads_.reserve(config_.search_parallelism);
        for (size_t i = 0; i < config_.search_parallelism; ++i) {
            worker_threads_.emplace_back([this]() {
                WorkerLoop();
            });
        }
    }

    std::vector<Result> Search(const float* query, size_t dim) {
        // 1. 确定要搜索的分片
        std::vector<size_t> target_shards = SelectTargetShards(query, dim);

        // 2. 创建搜索任务
        auto task = std::make_shared<SearchTask>();
        task->query_id = next_query_id_++;
        task->query.assign(query, query + dim);
        task->dim = dim;
        task->target_shards = target_shards;
        task->responses.resize(target_shards.size());
        task->completed_count = 0;

        {
            std::lock_guard<std::mutex> lock(tasks_mutex_);
            tasks_[task->query_id] = task;
        }

        // 3. 并行发送到所有目标分片
        for (size_t i = 0; i < target_shards.size(); ++i) {
            size_t shard_id = target_shards[i];
            const std::string& addr = config_.shard_addresses[shard_id];

            thread_pool_.submit([this, task, i, addr]() {
                auto results = SearchShardRPC(addr, task);
                task->responses[i] = results;
                task->completed_count++;
            });
        }

        // 4. 等待所有响应
        {
            std::unique_lock<std::mutex> lock(task->mutex);
            task->cv.wait(lock, [task]() {
                return task->completed_count == task->target_shards.size();
            });
        }

        // 5. 聚合结果
        return AggregateResults(task);
    }

private:
    struct SearchTask {
        uint64_t query_id;
        std::vector<float> query;
        size_t dim;
        std::vector<size_t> target_shards;
        std::vector<std::vector<Result>> responses;
        std::atomic<size_t> completed_count;
        std::mutex mutex;
        std::condition_variable cv;
    };

    std::vector<size_t> SelectTargetShards(const float* query, size_t dim) {
        // 根据分片策略选择目标分片
        // 如果是哈希分片,选择所有分片
        // 如果是空间分片,选择最近的几个分片

        std::vector<size_t> all_shards(config_.num_shards);
        std::iota(all_shards.begin(), all_shards.end(), 0);
        return all_shards;
    }

    std::vector<Result> SearchShardRPC(const std::string& addr,
                                      std::shared_ptr<SearchTask> task) {
        // RPC调用到分片
        auto client = connection_pools_[addr]->GetClient();

        SearchRequest req;
        req.query = task->query;
        req.dim = task->dim;
        req.k = config_.top_k * 2;  // 获取更多候选

        SearchResponse resp;
        client->Search(req, resp);

        return resp.results;
    }

    std::vector<Result> AggregateResults(std::shared_ptr<SearchTask> task) {
        // 合并所有分片的结果
        std::vector<Result> all_results;

        for (const auto& shard_results : task->responses) {
            all_results.insert(all_results.end(),
                             shard_results.begin(),
                             shard_results.end());
        }

        // 全局排序并取Top-K
        std::partial_sort(all_results.begin(),
                        all_results.begin() + config_.top_k,
                        all_results.end());
        all_results.resize(config_.top_k);

        return all_results;
    }

    void WorkerLoop() {
        // 工作线程处理搜索任务
        while (running_) {
            // 从队列取任务
            // ...
        }
    }

    AggregatorConfig config_;
    std::unordered_map<std::string, std::unique_ptr<RPCClientPool>> connection_pools_;
    ThreadPool thread_pool_;
    std::vector<std::thread> worker_threads_;

    std::unordered_map<uint64_t, std::shared_ptr<SearchTask>> tasks_;
    std::mutex tasks_mutex_;
    std::atomic<uint64_t> next_query_id_{1};
    std::atomic<bool> running_{true};
};
```

---

## 案例3: 容错与高可用设计

### 故障检测

```cpp
class ShardHealthMonitor {
public:
    struct ShardStatus {
        std::string address;
        bool is_healthy;
        std::chrono::system_clock::time_point last_heartbeat;
        double avg_latency_ms;
        size_t failed_requests;
        size_t successful_requests;
    };

    void StartMonitoring(const std::vector<std::string>& shards) {
        // 初始化所有分片状态
        for (const auto& addr : shards) {
            ShardStatus status;
            status.address = addr;
            status.is_healthy = true;
            status.last_heartbeat = std::chrono::system_clock::now();
            status.avg_latency_ms = 0.0;
            status.failed_requests = 0;
            status.successful_requests = 0;

            shard_status_[addr] = status;
        }

        // 启动监控线程
        monitor_thread_ = std::thread([this]() {
            MonitorLoop();
        });
    }

    bool IsShardHealthy(const std::string& addr) {
        std::lock_guard<std::mutex> lock(mutex_);
        auto it = shard_status_.find(addr);
        if (it == shard_status_.end()) return false;

        return it->second.is_healthy;
    }

    std::vector<std::string> GetHealthyShards() {
        std::lock_guard<std::mutex> lock(mutex_);

        std::vector<std::string> healthy;
        for (const auto& [addr, status] : shard_status_) {
            if (status.is_healthy) {
                healthy.push_back(addr);
            }
        }

        return healthy;
    }

private:
    void MonitorLoop() {
        while (running_) {
            // 定期心跳检查
            for (auto& [addr, status] : shard_status_) {
                bool is_alive = SendHeartbeat(addr);

                std::lock_guard<std::mutex> lock(mutex_);
                if (is_alive) {
                    status.is_healthy = true;
                    status.last_heartbeat = std::chrono::system_clock::now();
                } else {
                    status.is_healthy = false;
                    status.failed_requests++;

                    std::cout << "Shard " << addr << " is unhealthy" << std::endl;

                    // 触发告警
                    AlertUnhealthyShard(addr);
                }
            }

            std::this_thread::sleep_for(std::chrono::seconds(5));
        }
    }

    bool SendHeartbeat(const std::string& addr) {
        try {
            // RPC心跳
            auto start = std::chrono::high_resolution_clock::now();

            // 发送ping请求
            // ...

            auto end = std::chrono::high_resolution_clock::now();
            double latency = std::chrono::duration<double, std::milli>(end - start).count();

            // 更新延迟统计
            shard_status_[addr].avg_latency_ms = latency;

            return true;
        } catch (...) {
            return false;
        }
    }

    void AlertUnhealthyShard(const std::string& addr) {
        // 发送告警
        // ...
    }

    std::unordered_map<std::string, ShardStatus> shard_status_;
    std::mutex mutex_;
    std::thread monitor_thread_;
    std::atomic<bool> running_{true};
};
```

### 故障恢复

```cpp
class ShardFailoverManager {
public:
    void HandleShardFailure(const std::string& failed_shard) {
        std::cout << "Handling failure of shard: " << failed_shard << std::endl;

        // 1. 标记分片为不可用
        health_monitor_->MarkUnhealthy(failed_shard);

        // 2. 启动副本分片(如果有)
        if (HasReplica(failed_shard)) {
            PromoteReplicaToPrimary(failed_shard);
        } else {
            // 3. 从其他分片重建数据
            RebuildShardFromReplicas(failed_shard);
        }

        // 4. 更新路由表
        UpdateRoutingTable();
    }

private:
    bool HasReplica(const std::string& shard) {
        // 检查是否有副本
        return replica_map_.count(shard) > 0;
    }

    void PromoteReplicaToPrimary(const std::string& failed_shard) {
        std::string replica = replica_map_[failed_shard];

        std::cout << "Promoting replica " << replica
                 << " to primary" << std::endl;

        // 更新配置
        // ...
    }

    void RebuildShardFromReplicas(const std::string& failed_shard) {
        std::cout << "Rebuilding shard from replicas..." << std::endl;

        // 1. 从其他分片获取数据
        auto data = CollectDataFromShards();

        // 2. 在新节点上重建索引
        std::string new_shard = ProvisionNewShard();

        // 3. 加载数据
        LoadDataToShard(new_shard, data);

        // 4. 更新映射
        shard_mapping_[failed_shard] = new_shard;
    }

    std::string ProvisionNewShard() {
        // 启动新的分片实例
        // ...
        return "new_shard_address";
    }

    void LoadDataToShard(const std::string& shard,
                        const std::vector<float*>& data) {
        // 加载数据到分片
        // ...
    }

    void UpdateRoutingTable() {
        // 通知聚合器更新路由
        // ...
    }

    std::unique_ptr<ShardHealthMonitor> health_monitor_;
    std::unordered_map<std::string, std::string> replica_map_;
    std::unordered_map<std::string, std::string> shard_mapping_;
};
```

---

## 案例4: 负载均衡

### 请求分发策略

```cpp
class LoadBalancer {
public:
    enum class Strategy {
        ROUND_ROBIN,
        LEAST_CONNECTIONS,
        WEIGHTED_RESPONSE_TIME,
        CONSISTENT_HASH
    };

    void Initialize(Strategy strategy, const std::vector<std::string>& shards) {
        strategy_ = strategy;
        shards_ = shards;

        // 初始化统计
        for (const auto& shard : shards_) {
            ShardStats stats;
            stats.active_connections = 0;
            stats.total_requests = 0;
            stats.avg_response_time_ms = 0.0;
            shard_stats_[shard] = stats;
        }
    }

    std::string SelectShard(const float* query, size_t dim) {
        switch (strategy_) {
            case Strategy::ROUND_ROBIN:
                return SelectRoundRobin();

            case Strategy::LEAST_CONNECTIONS:
                return SelectLeastConnections();

            case Strategy::WEIGHTED_RESPONSE_TIME:
                return SelectWeightedByResponseTime();

            case Strategy::CONSISTENT_HASH:
                return SelectConsistentHash(query, dim);

            default:
                return shards_[0];
        }
    }

    void RecordRequest(const std::string& shard, double response_time_ms) {
        std::lock_guard<std::mutex> lock(mutex_);

        auto& stats = shard_stats_[shard];
        stats.total_requests++;
        stats.avg_response_time_ms =
            (stats.avg_response_time_ms * (stats.total_requests - 1) + response_time_ms) /
            stats.total_requests;
    }

    void IncrementConnections(const std::string& shard) {
        std::lock_guard<std::mutex> lock(mutex_);
        shard_stats_[shard].active_connections++;
    }

    void DecrementConnections(const std::string& shard) {
        std::lock_guard<std::mutex> lock(mutex_);
        shard_stats_[shard].active_connections--;
    }

private:
    struct ShardStats {
        size_t active_connections;
        size_t total_requests;
        double avg_response_time_ms;
    };

    std::string SelectRoundRobin() {
        size_t shard_id = round_robin_counter_++ % shards_.size();
        return shards_[shard_id];
    }

    std::string SelectLeastConnections() {
        std::lock_guard<std::mutex> lock(mutex_);

        std::string min_shard = shards_[0];
        size_t min_conn = shard_stats_[min_shard].active_connections;

        for (const auto& shard : shards_) {
            size_t conn = shard_stats_[shard].active_connections;
            if (conn < min_conn) {
                min_conn = conn;
                min_shard = shard;
            }
        }

        return min_shard;
    }

    std::string SelectWeightedByResponseTime() {
        std::lock_guard<std::mutex> lock(mutex_);

        // 计算权重: 1 / (响应时间 * 活跃连接数)
        std::vector<std::pair<double, std::string>> weights;

        for (const auto& shard : shards_) {
            const auto& stats = shard_stats_[shard];

            double response_time = std::max(stats.avg_response_time_ms, 1.0);
            double connections = std::max(stats.active_connections, size_t(1));

            double weight = 1.0 / (response_time * connections);
            weights.emplace_back(weight, shard);
        }

        // 加权随机选择
        double total_weight = 0.0;
        for (const auto& [w, _] : weights) {
            total_weight += w;
        }

        double r = (double)rand() / RAND_MAX * total_weight;
        double sum = 0.0;

        for (const auto& [w, shard] : weights) {
            sum += w;
            if (sum >= r) {
                return shard;
            }
        }

        return shards_[0];
    }

    std::string SelectConsistentHash(const float* query, size_t dim) {
        // 一致性哈希
        uint64_t hash = ComputeVectorHash(query, dim);

        // 在哈希环上查找分片
        auto it = hash_ring_.lower_bound(hash);
        if (it == hash_ring_.end()) {
            it = hash_ring_.begin();
        }

        return it->second;
    }

    Strategy strategy_;
    std::vector<std::string> shards_;
    std::unordered_map<std::string, ShardStats> shard_stats_;
    std::map<uint64_t, std::string> hash_ring_;
    std::mutex mutex_;
    size_t round_robin_counter_ = 0;
};
```

---

## 案例5: 性能监控与调优

### 分布式性能监控

```cpp
class DistributedPerformanceMonitor {
public:
    struct ClusterMetrics {
        double avg_search_latency_ms;
        double p50_search_latency_ms;
        double p99_search_latency_ms;
        double throughput_qps;
        size_t total_searches;
        std::unordered_map<std::string, ShardMetrics> shard_metrics;
    };

    ClusterMetrics CollectMetrics() {
        ClusterMetrics cluster;

        // 1. 收集聚合器指标
        auto agg_metrics = aggregator_metrics_.GetSnapshot();
        cluster.avg_search_latency_ms = agg_metrics.avg_latency_ms;
        cluster.p50_search_latency_ms = agg_metrics.p50_latency_ms;
        cluster.p99_search_latency_ms = agg_metrics.p99_latency_ms;
        cluster.throughput_qps = agg_metrics.qps;
        cluster.total_searches = agg_metrics.total_requests;

        // 2. 收集各分片指标
        for (const auto& shard_addr : shard_addresses_) {
            auto shard_metrics = CollectShardMetrics(shard_addr);
            cluster.shard_metrics[shard_addr] = shard_metrics;
        }

        return cluster;
    }

    void PrintReport() {
        auto metrics = CollectMetrics();

        std::cout << "=== Distributed Search Performance Report ===" << std::endl;
        std::cout << "\nCluster Level:" << std::endl;
        std::cout << "  Throughput: " << metrics.throughput_qps << " QPS" << std::endl;
        std::cout << "  Avg Latency: " << metrics.avg_search_latency_ms << " ms" << std::endl;
        std::cout << "  P50 Latency: " << metrics.p50_search_latency_ms << " ms" << std::endl;
        std::cout << "  P99 Latency: " << metrics.p99_search_latency_ms << " ms" << std::endl;
        std::cout << "  Total Searches: " << metrics.total_searches << std::endl;

        std::cout << "\nPer-Shard:" << std::endl;
        for (const auto& [addr, shard_metrics] : metrics.shard_metrics) {
            std::cout << "  " << addr << ":" << std::endl;
            std::cout << "    QPS: " << shard_metrics.qps << std::endl;
            std::cout << "    Latency: " << shard_metrics.avg_latency_ms << " ms" << std::endl;
            std::cout << "    CPU: " << shard_metrics.cpu_usage_percent << "%" << std::endl;
            std::cout << "    Memory: " << shard_metrics.memory_usage_gb << " GB" << std::endl;
        }
    }

private:
    struct ShardMetrics {
        double qps;
        double avg_latency_ms;
        double cpu_usage_percent;
        double memory_usage_gb;
    };

    ShardMetrics CollectShardMetrics(const std::string& addr) {
        // RPC调用获取分片指标
        // ...
        return {};
    }

    std::vector<std::string> shard_addresses_;
    MetricsCollector aggregator_metrics_;
};
```

---

## 分布式部署最佳实践

### 部署架构

```
                    ┌─────────────┐
                    │   Client    │
                    └──────┬──────┘
                           │
                    ┌──────▼──────┐
                    │  LoadBalancer│
                    └──────┬──────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
  ┌─────▼─────┐     ┌─────▼─────┐     ┌─────▼─────┐
  │Aggregator 1│     │Aggregator 2│     │Aggregator 3│
  └─────┬─────┘     └─────┬─────┘     └─────┬─────┘
        │                 │                 │
        └─────────┬───────┴─────────┬───────┘
                  │                 │
    ┌─────────────▼─────────────────▼─────────────┐
    │              Shard Cluster                   │
    │  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐           │
    │  │Shard│ │Shard│ │Shard│ │Shard│  ...      │
    │  │  0  │ │  1  │ │  2  │ │  3  │           │
    │  └─────┘ └─────┘ └─────┘ └─────┘           │
    └──────────────────────────────────────────────┘
```

### 配置参数

```yaml
# distributed_config.yaml
cluster:
  num_shards: 20
  num_replicas: 2
  num_aggregators: 3

shard:
  vector_dim: 128
  vectors_per_shard: 50000000  # 5000万/分片
  index_type: "SPANN"
  search_ef: 50

aggregator:
  search_parallelism: 10  # 并行搜索的分片数
  timeout_ms: 500
  top_k: 100

load_balancer:
  strategy: "least_connections"
  health_check_interval_sec: 5

monitoring:
  enable_metrics: true
  metrics_export_interval_sec: 60
  prometheus_port: 9090
```

---

## 分布式优化检查清单

### 分片策略 ✓
- [ ] 选择合适的分片算法(哈希/空间)
- [ ] 数据分布均匀性验证
- [ ] 分片数量合理性评估
- [ ] 负载均衡策略

### 高可用设计 ✓
- [ ] 副本机制
- [ ] 故障检测
- [ ] 自动故障转移
- [ ] 数据恢复流程

### 性能优化 ✓
- [ ] 并行搜索优化
- [ ] 结果聚合算法
- [ ] 网络通信优化
- [ ] 缓存策略

### 监控告警 ✓
- [ ] 集群级别监控
- [ ] 分片级别监控
- [ ] 性能指标收集
- [ ] 异常告警设置

---

**教师寄语**: 分布式系统是大规模向量搜索的必经之路。记住:**CAP定理告诉你不可能三者兼得,根据业务场景权衡**。一般选择CP(一致性+分区容错),牺牲部分可用性换取数据准确性!

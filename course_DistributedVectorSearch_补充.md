# 分布式向量搜索 - 构建十亿级向量搜索引擎

## 课程目标

通过本课程，你将：
1. 理解分布式向量搜索的架构设计
2. 掌握数据分片与负载均衡策略
3. 学习分布式一致性与容错机制
4. 实战：构建分布式向量搜索系统

## 一、分布式架构设计

### 1.1 为什么需要分布式？

**单机限制**：

```cpp
// 单机系统的瓶颈
struct SingleMachineLimits {
    // 内存限制
    size_t max_memory = 1 * 1024 * 1024 * 1024 * 1024;  // 1TB

    // 可存储的向量数 (128维float32)
    // 每个向量: 128 * 4 = 512字节
    // 假设索引开销2x
    size_t vectors_per_tb = 1024 * 1024 * 1024 / (512 * 2);
    // 约10亿向量

    // 但实际中:
    // - 需要存储原始向量
    // - 需要图索引结构
    // - 需要缓存
    // 实际只能支持约1-2亿向量

    // QPS限制
    int max_qps = 100000;  // 10万QPS

    // 延迟限制
    float max_latency_ms = 100.0f;  // 100ms

    // 单机无法满足:
    // - 十亿级向量
    // - 百万级QPS
    // - 毫秒级延迟
};
```

**分布式解决方案**：

```
单机架构:
┌─────────────────────┐
│  Search Service     │
│  ┌───────────────┐  │
│  │ Vector Index  │  │
│  │ - 1亿向量    │  │
│  └───────────────┘  │
└─────────────────────┘
QPS: 10万
容量: 1亿向量

分布式架构:
┌──────────────────────────────────────────┐
│         Load Balancer                    │
└──────────────┬───────────────────────────┘
               │
    ┌──────────┼──────────┐
    │          │          │
┌───▼───┐ ┌───▼───┐ ┌───▼───┐
│ Shard0│ │ Shard1│ │ Shard2│
│ 3亿   │ │ 3亿   │ │ 3亿   │
└───────┘ └───────┘ └───────┘

QPS: 30万 (3x)
容量: 9亿向量 (9x)
```

### 1.2 数据分片策略

**ID范围分片**：

```cpp
namespace SPTAG {
    namespace Distributed {

        // 基于ID范围分片
        class RangeSharding {
        private:
            struct ShardRange {
                int start_id;
                int end_id;
                std::string endpoint;
            };

            std::vector<ShardRange> m_shards;

        public:
            RangeSharding() {
                // 配置分片范围
                m_shards = {
                    {0,          100000000, "shard0:8000"},
                    {100000001,  200000000, "shard1:8000"},
                    {200000001,  300000000, "shard2:8000"},
                    {300000001,  400000000, "shard3:8000"}
                };
            }

            std::string GetShard(int vector_id) {
                for (const auto& shard : m_shards) {
                    if (vector_id >= shard.start_id && vector_id <= shard.end_id) {
                        return shard.endpoint;
                    }
                }
                throw std::runtime_error("Invalid vector ID");
            }

            // 优势:
            // - 简单易实现
            // - 范围查询高效
            //
            // 劣势:
            // - 数据分布不均
            // - 热点问题
            // - 扩容困难
        };

        // 哈希分片
        class HashSharding {
        private:
            std::vector<std::string> m_shards;
            std::hash<int> m_hasher;

        public:
            HashSharding(const std::vector<std::string>& shards)
                : m_shards(shards) {}

            std::string GetShard(int vector_id) {
                size_t hash = m_hasher(vector_id);
                int shard_id = hash % m_shards.size();
                return m_shards[shard_id];
            }

            // 优势:
            // - 数据分布均匀
            // - 无热点问题
            //
            // 劣势:
            // - 范围查询需要广播
            // - 扩容需要重新分片
        };

        // 一致性哈希分片
        class ConsistentHashSharding {
        private:
            struct VirtualNode {
                int shard_id;
                size_t hash;
            };

            std::vector<VirtualNode> m_ring;
            std::vector<std::string> m_shards;
            int m_virtual_nodes_per_shard = 100;

        public:
            ConsistentHashSharding(const std::vector<std::string>& shards)
                : m_shards(shards) {

                // 为每个物理节点创建多个虚拟节点
                for (size_t shard_id = 0; shard_id < shards.size(); shard_id++) {
                    for (int v = 0; v < m_virtual_nodes_per_shard; v++) {
                        std::string key = shards[shard_id] + "#" + std::to_string(v);
                        size_t hash = std::hash<std::string>{}(key);

                        VirtualNode vnode;
                        vnode.shard_id = shard_id;
                        vnode.hash = hash;

                        m_ring.push_back(vnode);
                    }
                }

                // 按hash值排序
                std::sort(m_ring.begin(), m_ring.end(),
                    [](const VirtualNode& a, const VirtualNode& b) {
                        return a.hash < b.hash;
                    });
            }

            std::string GetShard(int vector_id) {
                size_t hash = std::hash<int>{}(vector_id);

                // 在环上查找第一个 >= hash的节点
                for (const auto& vnode : m_ring) {
                    if (vnode.hash >= hash) {
                        return m_shards[vnode.shard_id];
                    }
                }

                // 环形，返回第一个节点
                return m_shards[m_ring[0].shard_id];
            }

            void AddShard(const std::string& new_shard) {
                // 添加新物理节点
                int new_shard_id = m_shards.size();
                m_shards.push_back(new_shard);

                // 添加虚拟节点到环
                for (int v = 0; v < m_virtual_nodes_per_shard; v++) {
                    std::string key = new_shard + "#" + std::to_string(v);
                    size_t hash = std::hash<std::string>{}(key);

                    VirtualNode vnode;
                    vnode.shard_id = new_shard_id;
                    vnode.hash = hash;

                    m_ring.push_back(vnode);
                }

                // 重新排序环
                std::sort(m_ring.begin(), m_ring.end(),
                    [](const VirtualNode& a, const VirtualNode& b) {
                        return a.hash < b.hash;
                    });

                // 只有1/(N+1)的数据需要迁移
                // N是原节点数
            }

            // 优势:
            // - 最小化数据迁移
            // - 平衡负载
            // - 易于扩容
        };

    }
}
```

### 1.3 负载均衡

**查询路由**：

```cpp
namespace SPTAG {
    namespace Distributed {

        // 智能路由器
        class QueryRouter {
        private:
            struct ShardStats {
                std::string endpoint;
                std::atomic<uint64_t> current_qps{0};
                std::atomic<uint64_t> total_requests{0};
                std::atomic<double> avg_latency_ms{0};
                std::atomic<bool> healthy{true};
            };

            std::vector<ShardStats> m_shards;
            std::shared_mutex m_mutex;

        public:
            QueryRouter(const std::vector<std::string>& endpoints) {
                m_shards.resize(endpoints.size());
                for (size_t i = 0; i < endpoints.size(); i++) {
                    m_shards[i].endpoint = endpoints[i];
                }
            }

            // 选择最优shard
            std::string SelectShard() {
                // 策略1: 最少连接
                int best_shard = 0;
                uint64_t min_connections = UINT64_MAX;

                for (size_t i = 0; i < m_shards.size(); i++) {
                    if (!m_shards[i].healthy.load()) continue;

                    uint64_t conns = m_shards[i].current_qps.load(std::memory_order_relaxed);
                    if (conns < min_connections) {
                        min_connections = conns;
                        best_shard = i;
                    }
                }

                m_shards[best_shard].current_qps.fetch_add(1, std::memory_order_relaxed);
                m_shards[best_shard].total_requests.fetch_add(1, std::memory_order_relaxed);

                return m_shards[best_shard].endpoint;
            }

            void ReleaseShard(const std::string& endpoint, double latency_ms) {
                for (auto& shard : m_shards) {
                    if (shard.endpoint == endpoint) {
                        shard.current_qps.fetch_sub(1, std::memory_order_relaxed);

                        // 更新平均延迟 (指数移动平均)
                        double old_avg = shard.avg_latency_ms.load(std::memory_order_relaxed);
                        double new_avg = 0.9 * old_avg + 0.1 * latency_ms;
                        shard.avg_latency_ms.store(new_avg, std::memory_order_relaxed);

                        // 健康检查
                        if (latency_ms > 1000) {  // 1秒
                            shard.healthy.store(false, std::memory_order_relaxed);
                        }

                        break;
                    }
                }
            }

            // 定期健康检查
            void HealthCheck() {
                for (auto& shard : m_shards) {
                    std::thread([&]() {
                        try {
                            // 发送健康检查请求
                            auto start = std::chrono::high_resolution_clock::now();

                            // 这里实际发送HTTP/gRPC请求
                            bool is_healthy = CheckHealth(shard.endpoint);

                            auto end = std::chrono::high_resolution_clock::now();
                            double latency = std::chrono::duration<double>(
                                end - start).count() * 1000;

                            if (is_healthy) {
                                shard.healthy.store(true, std::memory_order_relaxed);
                            }
                        } catch (...) {
                            shard.healthy.store(false, std::memory_order_relaxed);
                        }
                    }).detach();
                }
            }

        private:
            bool CheckHealth(const std::string& endpoint) {
                // 实现健康检查逻辑
                // 可以是简单的ping或更复杂的检查
                return true;
            }
        };

    }
}
```

## 二、分布式搜索实现

### 2.1 分布式搜索流程

```cpp
namespace SPTAG {
    namespace Distributed {

        class DistributedSearchEngine {
        private:
            std::unique_ptr<QueryRouter> m_router;
            std::unique_ptr<ShardingStrategy> m_sharding;
            std::shared_ptr<grpc::Channel> m_channel;

        public:
            DistributedSearchEngine(const std::vector<std::string>& shard_endpoints) {
                m_router = std::make_unique<QueryRouter>(shard_endpoints);
                m_sharding = std::make_unique<ConsistentHashSharding>(shard_endpoints);
            }

            // 分布式搜索
            std::vector<std::pair<int, float>> Search(
                const float* query,
                int dimension,
                int top_k) {

                // 策略1: 广播到所有shards
                return BroadcastSearch(query, dimension, top_k);

                // 策略2: 只搜索部分shards (减少延迟)
                // return PartialSearch(query, dimension, top_k);
            }

        private:
            // 广播搜索
            std::vector<std::pair<int, float>> BroadcastSearch(
                const float* query,
                int dimension,
                int top_k) {

                // 1. 并行发送到所有shards
                std::vector<std::future<std::vector<std::pair<int, float>>>> futures;

                for (const auto& shard_endpoint : m_sharding->GetAllShards()) {
                    auto future = std::async(std::launch::async, [=]() {
                        return SearchShard(shard_endpoint, query, dimension, top_k);
                    });
                    futures.push_back(std::move(future));
                }

                // 2. 等待所有shards返回
                std::vector<std::vector<std::pair<int, float>>> all_results;
                for (auto& future : futures) {
                    try {
                        auto results = future.get();
                        all_results.push_back(results);
                    } catch (const std::exception& e) {
                        // 某个shard失败，继续处理其他shards
                        std::cerr << "Shard error: " << e.what() << "\n";
                    }
                }

                // 3. 合并结果 (k-way merge)
                return MergeResults(all_results, top_k);
            }

            // k-way合并
            std::vector<std::pair<int, float>> MergeResults(
                const std::vector<std::vector<std::pair<int, float>>>& all_results,
                int top_k) {

                // 使用优先队列进行k-way合并
                std::priority_queue<
                    std::pair<float, int>,
                    std::vector<std::pair<float, int>>,
                    std::greater<>
                > min_heap;

                for (const auto& results : all_results) {
                    for (const auto& result : results) {
                        min_heap.push({result.second, result.first});

                        if (min_heap.size() > top_k) {
                            min_heap.pop();
                        }
                    }
                }

                // 提取结果
                std::vector<std::pair<int, float>> merged;
                while (!min_heap.empty()) {
                    auto& top = min_heap.top();
                    merged.emplace_back(top.second, top.first);
                    min_heap.pop();
                }

                std::reverse(merged.begin(), merged.end());
                return merged;
            }

            // 搜索单个shard
            std::vector<std::pair<int, float>> SearchShard(
                const std::string& endpoint,
                const float* query,
                int dimension,
                int top_k) {

                auto start = std::chrono::high_resolution_clock::now();

                // 创建gRPC连接 (使用连接池)
                auto stub = CreateStub(endpoint);

                // 构造请求
                sptag::SearchRequest request;
                for (int i = 0; i < dimension; i++) {
                    request.add_query(query[i]);
                }
                request.set_top_k(top_k);

                // RPC调用
                grpc::ClientContext context;
                context.set_deadline(
                    std::chrono::system_clock::now() + std::chrono::milliseconds(500)
                );

                sptag::SearchResponse response;
                grpc::Status status = stub->Search(&context, request, &response);

                auto end = std::chrono::high_resolution_clock::now();
                double latency = std::chrono::duration<double>(
                    end - start).count() * 1000;

                // 更新路由器统计
                m_router->ReleaseShard(endpoint, latency);

                if (!status.ok()) {
                    throw std::runtime_error(status.error_message());
                }

                // 解析结果
                std::vector<std::pair<int, float>> results;
                for (const auto& r : response.results()) {
                    results.emplace_back(r.id(), r.distance());
                }

                return results;
            }

            std::unique_ptr<sptag::SearchService::Stub> CreateStub(
                const std::string& endpoint) {
                // 从连接池获取或创建新连接
                // 这里简化为直接创建
                auto channel = grpc::CreateChannel(endpoint,
                    grpc::InsecureChannelCredentials());
                return sptag::SearchService::NewStub(channel);
            }
        };

    }
}
```

### 2.2 容错与重试

```cpp
namespace SPTAG {
    namespace Distributed {

        // 带重试的搜索
        class RetryableSearch {
        private:
            int m_max_retries = 3;
            std::chrono::milliseconds m_retry_delay{10};

        public:
            template<typename Func>
            auto ExecuteWithRetry(Func&& func) -> decltype(func()) {
                int attempt = 0;
                std::exception_ptr last_exception;

                while (attempt < m_max_retries) {
                    try {
                        return func();
                    } catch (const std::exception& e) {
                        last_exception = std::current_exception();
                        attempt++;

                        if (attempt < m_max_retries) {
                            std::this_thread::sleep_for(m_retry_delay);

                            // 指数退避
                            m_retry_delay *= 2;
                        }
                    }
                }

                std::rethrow_exception(last_exception);
            }

            // 使用示例
            std::vector<std::pair<int, float>> SafeSearch(
                const std::string& endpoint,
                const float* query,
                int dimension,
                int top_k) {

                return ExecuteWithRetry([&]() {
                    return SearchShard(endpoint, query, dimension, top_k);
                });
            }
        };

        // 断路器模式
        class CircuitBreaker {
        private:
            enum State {
                CLOSED,    // 正常工作
                OPEN,      // 断路 (请求失败)
                HALF_OPEN  // 半开 (尝试恢复)
            };

            State m_state = CLOSED;
            int m_failure_count = 0;
            int m_failure_threshold = 5;
            std::chrono::seconds m_timeout{60};

            std::chrono::system_clock::time_point m_last_failure_time;

        public:
            bool AllowRequest() {
                if (m_state == CLOSED) {
                    return true;
                }

                if (m_state == OPEN) {
                    // 检查是否超时，进入半开状态
                    auto now = std::chrono::system_clock::now();
                    if (now - m_last_failure_time >= m_timeout) {
                        m_state = HALF_OPEN;
                        return true;
                    }
                    return false;
                }

                // HALF_OPEN状态，允许尝试
                return true;
            }

            void RecordSuccess() {
                m_failure_count = 0;

                if (m_state == HALF_OPEN) {
                    m_state = CLOSED;
                }
            }

            void RecordFailure() {
                m_failure_count++;
                m_last_failure_time = std::chrono::system_clock::now();

                if (m_failure_count >= m_failure_threshold) {
                    m_state = OPEN;
                }
            }
        };

    }
}
```

## 三、数据一致性与复制

### 3.1 副本机制

```cpp
namespace SPTAG {
    namespace Distributed {

        // 向量副本管理
        class VectorReplication {
        private:
            struct ReplicationFactor {
                int total_replicas;      // 总副本数
                int sync_replicas;       // 同步副本数
                int async_replicas;      // 异步副本数
            };

            ReplicationFactor m_config;
            ConsistentHashSharding m_sharding;

        public:
            VectorReplication(int total_replicas = 3,
                            int sync_replicas = 2)
                : m_config{total_replicas, sync_replicas,
                          total_replicas - sync_replicas} {}

            // 添加向量（带副本）
            bool AddVectorWithReplication(int vector_id,
                                        const float* vector,
                                        int dimension) {
                // 1. 选择主节点
                std::string primary = m_sharding.GetShard(vector_id);

                // 2. 同步复制到sync_replicas个节点
                std::vector<std::string> sync_replicas_nodes =
                    GetReplicaNodes(primary, m_config.sync_replicas - 1);

                std::vector<std::future<bool>> sync_futures;

                // 发送到主节点
                sync_futures.push_back(
                    std::async(std::launch::async, [=]() {
                        return AddVectorToNode(primary, vector_id, vector, dimension);
                    })
                );

                // 发送到同步副本
                for (const auto& replica : sync_replicas_nodes) {
                    sync_futures.push_back(
                        std::async(std::launch::async, [=]() {
                            return AddVectorToNode(replica, vector_id, vector, dimension);
                        })
                    );
                }

                // 等待同步副本完成
                bool all_success = true;
                for (auto& future : sync_futures) {
                    if (!future.get()) {
                        all_success = false;
                    }
                }

                if (!all_success) {
                    return false;  // 同步复制失败
                }

                // 3. 异步复制到剩余副本
                std::vector<std::string> async_replicas_nodes =
                    GetReplicaNodes(primary, m_config.async_replicas);

                for (const auto& replica : async_replicas_nodes) {
                    std::async(std::launch::async, [=]() {
                        AddVectorToNode(replica, vector_id, vector, dimension);
                    });
                }

                return true;
            }

            // 故障转移
            std::string Failover(int vector_id) {
                // 查找副本节点
                std::vector<std::string> replicas = GetAllReplicas(vector_id);

                // 检查每个副本的健康状态
                for (const auto& replica : replicas) {
                    if (IsHealthy(replica)) {
                        return replica;  // 返回健康的副本
                    }
                }

                throw std::runtime_error("No healthy replica available");
            }

        private:
            std::vector<std::string> GetReplicaNodes(
                const std::string& primary, int count) {

                // 在一致性哈希环上找到后续的count个节点
                // 确保副本分布在不同物理机上
                // ...
                return {};
            }

            std::vector<std::string> GetAllReplicas(int vector_id) {
                // 获取所有副本节点
                // ...
                return {};
            }

            bool AddVectorToNode(const std::string& endpoint,
                                int vector_id,
                                const float* vector,
                                int dimension) {
                // 实现gRPC调用添加向量
                return true;
            }

            bool IsHealthy(const std::string& endpoint) {
                // 健康检查
                return true;
            }
        };

    }
}
```

### 3.2 一致性保证

```cpp
namespace SPTAG {
    namespace Distributed {

        enum class ConsistencyLevel {
            ONE,           // 至少一个副本确认
            QUORUM,        // 多数副本确认 (N/2 + 1)
            ALL            // 所有副本确认
        };

        class ConsistentWrite {
        public:
            bool Write(int vector_id,
                      const float* vector,
                      int dimension,
                      ConsistencyLevel level) {

                std::vector<std::string> replicas = GetReplicas(vector_id);
                int required_acks = GetRequiredAcks(replicas.size(), level);

                std::vector<std::future<bool>> futures;

                for (const auto& replica : replicas) {
                    futures.push_back(
                        std::async(std::launch::async, [=]() {
                            return WriteToReplica(replica, vector_id, vector, dimension);
                        })
                    );
                }

                // 等待足够的确认
                int acks = 0;
                for (auto& future : futures) {
                    if (future.get()) {
                        acks++;
                        if (acks >= required_acks) {
                            return true;  // 已达到一致性级别
                        }
                    }
                }

                return acks >= required_acks;
            }

        private:
            int GetRequiredAcks(int total_replicas, ConsistencyLevel level) {
                switch (level) {
                    case ConsistencyLevel::ONE:
                        return 1;
                    case ConsistencyLevel::QUORUM:
                        return total_replicas / 2 + 1;
                    case ConsistencyLevel::ALL:
                        return total_replicas;
                    default:
                        return 1;
                }
            }

            std::vector<std::string> GetReplicas(int vector_id) {
                // 获取副本列表
                return {};
            }

            bool WriteToReplica(const std::string& endpoint,
                               int vector_id,
                               const float* vector,
                               int dimension) {
                // 写入副本
                return true;
            }
        };

    }
}
```

## 四、扩缩容机制

### 4.1 在线扩容

```cpp
namespace SPTAG {
    namespace Distributed {

        class ClusterScaler {
        public:
            // 添加新节点
            void AddNode(const std::string& new_node_endpoint) {
                std::cout << "Adding new node: " << new_node_endpoint << "\n";

                // 1. 将新节点添加到哈希环
                m_sharding->AddShard(new_node_endpoint);

                // 2. 触发数据迁移
                MigrateData(new_node_endpoint);

                // 3. 更新路由表
                BroadcastNewRoute();
            }

            // 移除节点
            void RemoveNode(const std::string& node_endpoint) {
                std::cout << "Removing node: " << node_endpoint << "\n";

                // 1. 将数据迁移到其他节点
                MigrateDataAway(node_endpoint);

                // 2. 从哈希环移除
                m_sharding->RemoveShard(node_endpoint);

                // 3. 更新路由表
                BroadcastNewRoute();
            }

        private:
            void MigrateData(const std::string& new_node) {
                // 找到需要迁移的数据范围
                auto affected_range = GetMigrationRange(new_node);

                // 从旧节点读取数据
                for (int vector_id : affected_range) {
                    auto vector_data = ReadVector(vector_id);

                    // 写入新节点
                    WriteVector(new_node, vector_id, vector_data);

                    // 验证
                    if (VerifyVector(new_node, vector_id)) {
                        // 删除旧数据（可选）
                        // DeleteVector(old_node, vector_id);
                    }
                }
            }

            std::vector<int> GetMigrationRange(const std::string& node) {
                // 计算需要迁移的数据范围
                return {};
            }

            void BroadcastNewRoute() {
                // 通知所有客户端更新路由表
            }

            std::shared_ptr<ConsistentHashSharding> m_sharding;
        };

    }
}
```

## 五、实战练习

### 练习1: 实现简单的分布式搜索

```cpp
class SimpleDistributedSearch {
public:
    void Initialize(const std::vector<std::string>& nodes);
    std::vector<int> Search(const float* query, int k);

private:
    std::vector<std::string> m_nodes;
};
```

### 练习2: 实现一致性哈希

```cpp
class MyConsistentHash {
public:
    void AddNode(const std::string& node);
    void RemoveNode(const std::string& node);
    std::string GetNode(const std::string& key);

private:
    std::map<size_t, std::string> m_ring;
};
```

### 练习3: 实现故障转移

```cpp
class FailoverClient {
public:
    std::string SearchWithFailover(const float* query);

private:
    std::vector<std::string> m_replicas;
    CircuitBreaker m_breaker;
};
```

## 六、总结

### 关键要点

1. **数据分片**是分布式的基础
2. **一致性哈希**优化扩容
3. **副本机制**提供容错
4. **负载均衡**提升性能
5. **故障转移**保证可用性

### 架构演进

```markdown
## 分布式架构演进路径

单机 (1亿向量)
→ 分片 (10亿向量)
→ 副本 (高可用)
→ 自动扩缩容 (云原生)
→ 多地域 (全球部署)
```

### 扩展资源

- [Amazon Neptune Vector Search](https://aws.amazon.com/neptune/)
- [Google Vertex AI Vector Search](https://cloud.google.com/vertex-ai)

---

**课程提醒**: 分布式系统是处理大规模数据的必经之路。理解分布式原理，你就能构建可扩展的向量搜索引擎。

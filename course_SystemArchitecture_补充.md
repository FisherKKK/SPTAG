# 系统架构设计模式 - 从单体到微服务

## 课程目标

通过本课程，你将：
1. 掌握向量搜索系统的架构设计
2. 学习常见架构模式
3. 理解CAP理论与权衡
4. 实战：设计生产级系统架构

## 一、架构演进

### 1.1 单体架构

```cpp
// 单体应用: 所有功能在一个进程

class MonolithicVectorSearch {
private:
    // 所有组件
    std::unique_ptr<VectorIndex> m_index;
    std::unique_ptr<HTTPServer> m_http_server;
    std::unique_ptr<ThreadPool> m_thread_pool;
    std::unique_ptr<CacheLayer> m_cache;
    std::unique_ptr<StorageLayer> m_storage;

public:
    void Start() {
        // 1. 加载索引
        m_index = std::make_unique<HNSWIndex>();
        m_index->Build("vectors.bin");

        // 2. 启动HTTP服务
        m_http_server = std::make_unique<HTTPServer>(8000);
        m_http_server->RegisterHandler("/search", [this](const Request& req) {
            return this->HandleSearch(req);
        });

        m_http_server->Start();
    }

    Response HandleSearch(const Request& req) {
        // 解析请求
        auto query = ParseQuery(req.body);
        int k = req.GetParam("k", 10);

        // 搜索
        auto results = m_index->Search(query.data, k);

        // 返回结果
        return FormatResults(results);
    }

    /*
    优点:
    - 简单易开发
    - 无网络开销
    - 容易调试

    缺点:
    - 难以扩展
    - 单点故障
    - 技术栈固定
    - 难以团队协作

    适用场景:
    - 小规模 (< 1亿向量)
    - 低QPS (< 1万)
    - 快速原型
    */
};
```

### 1.2 分层架构

```
┌─────────────────────────────────────┐
│         Load Balancer              │
└──────────────┬──────────────────────┘
               │
┌──────────────────────────────────────┐
│      API Gateway (统一入口)          │
│  - 认证授权                          │
│  - 限流                              │
│  - 路由                              │
└──────────────┬───────────────────────┘
               │
┌──────────────────────────────────────┐
│         Service Layer               │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ │
│  │ Search  │ │ Insert  │ │ Delete  │ │
│  │ Service │ │ Service │ │ Service │ │
│  └─────────┘ └─────────┘ └─────────┘ │
└──────────────┬───────────────────────┘
               │
┌──────────────────────────────────────┐
│         Index Layer                 │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ │
│  │  HNSW   │ │  PQ     │ │  Cache  │ │
│  │  Index  │ │  Codec  │ │  Layer  │ │
│  └─────────┘ └─────────┘ └─────────┘ │
└──────────────┬───────────────────────┘
               │
┌──────────────────────────────────────┐
│         Storage Layer               │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐ │
│  │  SSD    │ │  HDD    │ │   S3    │ │
│  └─────────┘ └─────────┘ └─────────┘ │
└──────────────────────────────────────┘
```

```cpp
// 分层架构实现

namespace LayeredArchitecture {

    // 服务层
    class SearchService {
    private:
        std::shared_ptr<IndexLayer> m_index_layer;

    public:
        SearchService(std::shared_ptr<IndexLayer> index_layer)
            : m_index_layer(index_layer) {}

        SearchResult HandleSearch(const SearchRequest& req) {
            // 1. 验证请求
            ValidateRequest(req);

            // 2. 查询索引层
            auto results = m_index_layer->Search(req.query, req.k);

            // 3. 后处理
            return PostProcess(results);
        }
    };

    // 索引层
    class IndexLayer {
    private:
        std::shared_ptr<VectorIndex> m_index;
        std::shared_ptr<CacheLayer> m_cache;

    public:
        std::vector<int> Search(const float* query, int k) {
            // 1. 尝试缓存
            auto cached = m_cache->Get(query);
            if (cached && cached->size() >= k) {
                return std::vector<int>(cached->begin(), cached->begin() + k);
            }

            // 2. 查询索引
            auto results = m_index->Search(query, k * 2);  // 多查一些

            // 3. 更新缓存
            m_cache->Set(query, results);

            return results;
        }
    };

    // 缓存层
    class CacheLayer {
    private:
        LRUCache<std::vector<float>, std::vector<int>> m_lru;

    public:
        void Set(const float* query, const std::vector<int>& results) {
            std::vector<float> key(query, query + 128);
            m_lru.Put(key, results);
        }

        std::optional<std::vector<int>> Get(const float* query) {
            std::vector<float> key(query, query + 128);
            std::vector<int> results;
            if (m_lru.Get(key, &results)) {
                return results;
            }
            return std::nullopt;
        }
    };

}
```

## 二、微服务架构

### 2.1 服务拆分

```cpp
// 微服务架构

namespace Microservices {

    // 搜索服务
    class SearchService : public ServiceBase {
    public:
        void Start() override {
            // 注册服务
            RegisterService("search", "0.0.0.0:8001");

            // 实现gRPC接口
            m_server->RegisterHandler([&](const SearchRequest& req) {
                return Search(req);
            });

            m_server->Start();
        }

    private:
        SearchResponse Search(const SearchRequest& req) {
            // 调用索引服务
            auto index_client = GetServiceClient("index");
            return index_client->Call<SearchResponse>("Search", req);
        }
    };

    // 索引服务
    class IndexService : public ServiceBase {
    private:
        std::unique_ptr<HNSWIndex> m_index;

    public:
        void Start() override {
            RegisterService("index", "0.0.0.0:8002");
            m_index->Load("index.bin");
            m_server->Start();
        }

    private:
        SearchResponse Search(const SearchRequest& req) {
            auto results = m_index->Search(req.query.data(), req.k);

            SearchResponse resp;
            for (auto& r : results) {
                resp.add_results(r);
            }
            return resp;
        }
    };

    // 向量服务 (管理原始向量)
    class VectorService : public ServiceBase {
    private:
        std::unordered_map<int, std::vector<float>> m_vectors;

    public:
        void Start() override {
            RegisterService("vector", "0.0.0.0:8003");
            LoadVectors();
            m_server->Start();
        }

        VectorResponse GetVector(const VectorRequest& req) {
            VectorResponse resp;

            auto it = m_vectors.find(req.vector_id);
            if (it != m_vectors.end()) {
                resp.set_data(it->second);
            }

            return resp;
        }
    };

}
```

### 2.2 服务发现

```cpp
namespace ServiceDiscovery {

    // 服务注册中心
    class ServiceRegistry {
    private:
        struct ServiceInstance {
            std::string service_name;
            std::string address;
            std::chrono::system_clock::time_point last_heartbeat;
        };

        std::unordered_map<std::string, std::vector<ServiceInstance>> m_services;
        std::shared_mutex m_mutex;

    public:
        void Register(const std::string& service_name,
                     const std::string& address) {

            std::unique_lock<std::shared_mutex> lock(m_mutex);

            ServiceInstance instance;
            instance.service_name = service_name;
            instance.address = address;
            instance.last_heartbeat = std::chrono::system_clock::now();

            m_services[service_name].push_back(instance);

            std::cout << "Registered: " << service_name
                      << " @ " << address << "\n";
        }

        void Heartbeat(const std::string& service_name,
                       const std::string& address) {

            std::unique_lock<std::shared_mutex> lock(m_mutex);

            for (auto& instance : m_services[service_name]) {
                if (instance.address == address) {
                    instance.last_heartbeat = std::chrono::system_clock::now();
                    break;
                }
            }
        }

        std::vector<std::string> Discover(const std::string& service_name) {
            std::shared_lock<std::shared_mutex> lock(m_mutex);

            std::vector<std::string> addresses;

            auto it = m_services.find(service_name);
            if (it != m_services.end()) {
                for (const auto& instance : it->second) {
                    // 检查是否过期
                    auto now = std::chrono::system_clock::now();
                    auto age = std::chrono::duration_cast<std::chrono::seconds>(
                        now - instance.last_heartbeat).count();

                    if (age < 30) {  // 30秒内心跳
                        addresses.push_back(instance.address);
                    }
                }
            }

            return addresses;
        }
    };

}
```

### 2.3 API网关

```cpp
namespace APIGateway {

    class Gateway {
    private:
        struct Route {
            std::string path;
            std::string target_service;
            std::function<bool(const Request&)> predicate;
        };

        std::vector<Route> m_routes;
        std::unique_ptr<ServiceRegistry> m_registry;

    public:
        void AddRoute(const std::string& path,
                     const std::string& target_service) {

        Route route;
        route.path = path;
        route.target_service = target_service;

        m_routes.push_back(route);
    }

    Response HandleRequest(const Request& req) {
        // 1. 认证
        if (!Authenticate(req)) {
            return Response(401, "Unauthorized");
        }

        // 2. 限流
        if (!RateLimit(req)) {
            return Response(429, "Too Many Requests");
        }

        // 3. 路由
        for (const auto& route : m_routes) {
            if (req.path.find(route.path) == 0) {
                // 查找服务实例
                auto instances = m_registry->Discover(route.target_service);

                if (instances.empty()) {
                    return Response(503, "Service Unavailable");
                }

                // 负载均衡
                std::string target = LoadBalance(instances);

                // 转发请求
                return ForwardRequest(target, req);
            }
        }

        return Response(404, "Not Found");
    }

    private:
        bool Authenticate(const Request& req) {
            // JWT验证
            auto token = req.GetHeader("Authorization");
            // ...
            return true;
        }

        bool RateLimit(const Request& req) {
            // 令牌桶算法
            // ...
            return true;
        }

        std::string LoadBalance(const std::vector<std::string>& instances) {
            // 轮询
            static std::atomic<size_t> counter{0};
            size_t idx = counter.fetch_add(1) % instances.size();
            return instances[idx];
        }

        Response ForwardRequest(const std::string& target,
                               const Request& req) {
            // HTTP客户端发送请求
            // ...
            return Response(200, "OK");
        }
    };

}
```

## 三、CAP理论与权衡

### 3.1 CAP定理

```cpp
/*
CAP定理:
分布式系统最多只能同时满足以下三个属性中的两个:

C - Consistency (一致性)
    - 所有节点在同一时间看到相同的数据
    - 强一致性: ACID事务

A - Availability (可用性)
    - 每个请求都得到响应 (成功或失败)
    - 无单点故障

P - Partition Tolerance (分区容错)
    - 系统在网络分区时仍能运行
    - 消息丢失/重复

不可能三角:
CA - RDBMS (单机数据库)
AP - NoSQL (Cassandra, DynamoDB)
CP - HBase, MongoDB
*/

// CA系统: 牺牲分区容错
class CASystem {
private:
    std::unique_ptr<VectorIndex> m_index;

public:
    SearchResponse Search(const SearchRequest& req) {
        // 强一致性: 直接查询
        auto results = m_index->Search(req.query, req.k);
        return FormatResults(results);
    }

    /*
    特点:
    - 数据始终一致
    - 单点故障风险
    - 网络分区时不可用

    适用: 单机、小规模
    */
};

// AP系统: 牺牲强一致性
class APSystem {
private:
    std::vector<std::unique_ptr<VectorIndex>> m_shards;
    std::unique_ptr<EventualConsistency> m_ec;

public:
    SearchResponse Search(const SearchRequest& req) {
        // 最终一致性: 从任意节点读取
        int shard_id = GetShard(req.query);
        auto results = m_shards[shard_id]->Search(req.query, req.k);

        // 后台异步同步
        m_ec->BackgroundSync();

        return FormatResults(results);
    }

    /*
    特点:
    - 始终可用
    - 数据可能短暂不一致
    - 分区容错

    适用: 高可用、读多写少
    */
};

// CP系统: 牺牲可用性
class CPSystem {
private:
    std::vector<std::unique_ptr<VectorIndex>> m_replicas;

public:
    SearchResponse Search(const SearchRequest& req) {
        // 强一致性: 需要quorum确认
        std::vector<int> results;
        int acks = 0;
        int required = m_replicas.size() / 2 + 1;

        for (auto& replica : m_replicas) {
            try {
                auto r = replica->Search(req.query, req.k);
                results.insert(results.end(), r.begin(), r.end());
                acks++;

                if (acks >= required) break;
            } catch (...) {
                // 节点不可用，跳过
            }
        }

        if (acks < required) {
            throw std::runtime_error("Cannot achieve consistency");
        }

        return FormatResults(results);
    }

    /*
    特点:
    - 强一致性
    - 分区时部分不可用
    - 写入延迟高

    适用: 金融、支付系统
    */
};
```

### 3.2 一致性模型

```cpp
namespace Consistency {

    // 强一致性
    class StrongConsistency {
    public:
        void Write(int key, const std::vector<float>& value) {
            // 1. 写入主节点
            m_primary[key] = value;

            // 2. 同步复制到所有副本
            for (auto& replica : m_replicas) {
                replica[key] = value;
            }

            // 3. 确认写入完成
        }

        std::vector<float> Read(int key) {
            // 直接读取主节点
            return m_primary[key];
        }
    };

    // 最终一致性
    class EventualConsistency {
    public:
        void Write(int key, const std::vector<float>& value) {
            // 1. 写入本地
            m_local[key] = value;

            // 2. 异步复制到副本
            std::async([this, key, value]() {
                for (auto& replica : m_replicas) {
                    replica[key] = value;
                }
            });
        }

        std::vector<float> Read(int key) {
            // 读取本地 (可能不是最新)
            if (m_local.find(key) != m_local.end()) {
                return m_local[key];
            }

            // 本地没有，从副本读取
            return ReadRepair(key);
        }

    private:
        std::vector<float> ReadRepair(int key) {
            // 从所有副本读取
            std::vector<std::vector<float>> values;

            for (auto& replica : m_replicas) {
                if (replica.find(key) != replica.end()) {
                    values.push_back(replica[key]);
                }
            }

            // 选择最新版本 (version vector)
            auto latest = SelectLatest(values);

            // 修复本地
            m_local[key] = latest;

            return latest;
        }
    };

}
```

## 四、Lambda架构

### 4.1 实时+批处理

```
Lambda架构:
┌─────────────────────────────────────┐
│         Query Layer                │
│  ┌─────────────────────────────┐   │
│  │  Serving Layer (实时视图)   │   │
│  │  - 最新数据                 │   │
│  │  - HNSW Index               │   │
│  └─────────────────────────────┘   │
└──────────────┬──────────────────────┘
               │
     ┌─────────┴─────────┐
     │                   │
┌────▼─────┐      ┌──────▼──────┐
│  Speed   │      │   Batch     │
│  Layer   │      │   Layer     │
│ (实时处理)│      │ (批处理)   │
└──────────┘      └─────────────┘
     │                   │
     └─────────┬─────────┘
               │
┌──────────────▼─────────────────────┐
│         Master Dataset             │
│  - 不可变数据                      │
│  - 全量历史                        │
└────────────────────────────────────┘
```

```cpp
namespace LambdaArchitecture {

    // 批处理层
    class BatchLayer {
    private:
        std::unique_ptr<VectorIndex> m_batch_index;

    public:
        void RunBatchJob(const std::vector<VectorData>& new_data) {
            std::cout << "Running batch job...\n";

            // 1. 加载master dataset
            auto master = LoadMasterDataset();

            // 2. 合并新数据
            master.insert(master.end(), new_data.begin(), new_data.end());

            // 3. 重建索引 (离线)
            m_batch_index = std::make_unique<HNSWIndex>();
            m_batch_index->Build(master);

            // 4. 保存serving layer
            SaveServingView(m_batch_index);

            std::cout << "Batch job completed. Index size: "
                      << master.size() << "\n";
        }

        // 每天运行一次
        void ScheduleDaily() {
            while (true) {
                // 等待到凌晨3点
                WaitForTime("03:00");

                // 运行批处理
                auto new_data = GetNewData();
                RunBatchJob(new_data);
            }
        }
    };

    // 实时层
    class SpeedLayer {
    private:
        std::unique_ptr<IncrementalIndex> m_realtime_index;

    public:
        void ProcessStream(const std::vector<VectorData>& stream) {
            for (const auto& data : stream) {
                if (data.is_delete) {
                    m_realtime_index->Delete(data.id);
                } else {
                    m_realtime_index->Insert(data.vector, data.id);
                }
            }
        }

        std::vector<int> Search(const float* query, int k) {
            return m_realtime_index->Search(query, k);
        }
    };

    // 合并查询
    class QueryLayer {
    private:
        std::shared_ptr<BatchLayer> m_batch_layer;
        std::shared_ptr<SpeedLayer> m_speed_layer;

    public:
        std::vector<int> Search(const float* query, int k) {
            // 1. 查询serving layer (批处理层结果)
            auto batch_results = m_batch_layer->GetServingIndex()->Search(query, k);

            // 2. 查询speed layer (实时数据)
            auto speed_results = m_speed_layer->Search(query, k);

            // 3. 合并结果 (去重)
            std::unordered_set<int> seen;
            std::vector<int> merged;

            for (int id : batch_results) {
                if (seen.insert(id).second) {
                    merged.push_back(id);
                }
            }

            for (int id : speed_results) {
                if (seen.insert(id).second) {
                    merged.push_back(id);
                }
            }

            // 4. 排序并返回top-k
            std::sort(merged.begin(), merged.end(),
                [&](int a, int b) {
                    return ComputeDistance(query, a) < ComputeDistance(query, b);
                });

            if (merged.size() > k) {
                merged.resize(k);
            }

            return merged;
        }
    };

}
```

## 五、CQRS模式

### 5.1 命令查询分离

```cpp
namespace CQRS {

    // 命令: 写操作
    class InsertCommand {
    private:
        std::shared_ptr<WriteStore> m_write_store;

    public:
        void Execute(const InsertRequest& req) {
            // 1. 写入write store
            m_write_store->Insert(req.vector_id, req.vector);

            // 2. 发布事件
            m_event_bus->Publish(VectorInsertedEvent{
                .vector_id = req.vector_id,
                .timestamp = Now()
            });
        }
    };

    // 查询: 读操作
    class SearchQuery {
    private:
        std::shared_ptr<ReadStore> m_read_store;

    public:
        std::vector<int> Execute(const SearchRequest& req) {
            // 从read store读取 (优化的读模型)
            return m_read_store->Search(req.query, req.k);
        }
    };

    // 事件处理器: 更新read store
    class VectorInsertedHandler : public EventHandler<VectorInsertedEvent> {
    private:
        std::shared_ptr<ReadStore> m_read_store;

    public:
        void Handle(const VectorInsertedEvent& event) {
            // 异步更新read store
            std::async([this, event]() {
                m_read_store->AddVector(event.vector_id);
            });
        }
    };

}
```

## 六、实战：设计生产架构

### 6.1 完整架构设计

```cpp
// 生产级向量搜索系统架构

namespace ProductionArchitecture {

    class ProductionSystem {
    public:
        void Initialize() {
            // 1. 配置中心
            auto config = LoadConfig();

            // 2. 服务注册
            m_service_registry = std::make_shared<ServiceRegistry>();
            m_service_registry->Register("vector-search", config.listen_addr);

            // 3. 启动组件
            StartSearchService(config);
            StartIndexService(config);
            StartVectorService(config);

            // 4. 启动监控
            StartMetrics(config);
            StartTracing(config);

            // 5. 启动健康检查
            StartHealthCheck(config);
        }

    private:
        void StartSearchService(const Config& config) {
            m_search_service = std::make_shared<SearchService>();

            // gRPC服务器
            grpc::ServerBuilder builder;
            builder.AddListeningPort(config.search_port,
                                   grpc::InsecureServerCredentials());
            builder.RegisterService(m_search_service.get());

            m_search_server = builder.BuildAndStart();
        }

        void StartIndexService(const Config& config) {
            m_index_service = std::make_shared<IndexService>();

            // 加载索引
            m_index_service->LoadIndex(config.index_path);

            // 后台任务: 定期优化
            m_index_optimization_thread = std::thread([this]() {
                while (m_running) {
                    std::this_thread::sleep_for(std::chrono::hours(6));
                    m_index_service->Optimize();
                }
            });
        }

        void StartMetrics(const Config& config) {
            // Prometheus metrics
            m_metrics_server = std::make_shared<prometheus::Server>();
            m_metrics_server->Start(config.metrics_port);

            // 自定义metrics
            m_search_qps = prometheus::BuildCounter()
                .Name("search_qps_total")
                .Register(*m_registry)
                .Add({});

            m_search_latency = prometheus::BuildHistogram()
                .Name("search_latency_seconds")
                .Register(*m_registry)
                .Add({});
        }

        std::shared_ptr<ServiceRegistry> m_service_registry;
        std::shared_ptr<SearchService> m_search_service;
        std::shared_ptr<IndexService> m_index_service;
        std::unique_ptr<grpc::Server> m_search_server;
        std::shared_ptr<prometheus::Registry> m_registry;
        std::thread m_index_optimization_thread;
        bool m_running = true;
    };

}
```

## 七、实战练习

### 练习1: 设计微服务架构

```cpp
// 设计一个支持1000万向量、10万QPS的系统
class HighScaleSystem {
public:
    void Design();

    // 要求:
    // - 微服务架构
    // - 服务发现
    // - API网关
    // - 负载均衡
    // - 监控告警
};
```

### 练习2: 实现服务发现

```cpp
class ServiceDiscovery {
public:
    void Register(const std::string& service, const std::string& addr);
    std::vector<std::string> Discover(const std::string& service);
    void Heartbeat(const std::string& service, const std::string& addr);
};
```

### 练习3: 架构图绘制

```
使用Mermaid或C4 Model绘制:
1. 系统架构图
2. 服务交互图
3. 数据流图
```

## 八、总结

### 关键要点

1. **单体**适合快速原型
2. **分层**是演进的第一步
3. **微服务**提升可扩展性
4. **CAP**需要权衡
5. **Lambda**适合大数据

### 架构演进路径

```markdown
## 架构演进

Phase 1: 单体应用 (QPS < 1K)
Phase 2: 分层架构 (QPS < 10K)
Phase 3: 微服务 (QPS < 100K)
Phase 4: 分布式 (QPS > 100K)
Phase 5: 云原生 (弹性伸缩)
```

### 扩展资源

- [Designing Data-Intensive Applications](https://dataintensive.net/)
- [Microservices Patterns](https://microservices.io/patterns/)

---

**课程提醒**: 架构设计是系统的蓝图。好的架构可以支撑系统长期演进，差的架构会成为技术负债。

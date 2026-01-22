# 网络服务优化 - 构建高性能API服务

## 课程目标

通过本课程，你将：
1. 掌握gRPC/HTTP性能优化
2. 学习连接池和复用技术
3. 理解零拷贝网络传输
4. 实战：构建高QPS向量搜索服务

## 一、网络协议选择

### 1.1 gRPC vs HTTP REST

**性能对比**：

```cpp
// HTTP REST (JSON)
{
  "query": [0.1, 0.2, 0.3, ...],  // 128维向量
  "top_k": 10
}

// 特点:
// - 文本格式，可读性好
// - 序列化/反序列化慢
// - 数据量大 (约2KB)

// gRPC (Protobuf)
message SearchRequest {
  repeated float query = 1;  // 128维向量
  int32 top_k = 2;
}

// 特点:
// - 二进制格式，紧凑
// - 序列化/反序列化快
// - 数据量小 (约512字节)
```

**基准测试**：

```bash
# HTTP REST性能
wrk -t 4 -c 100 -d 30s http://localhost:8000/api/search
# QPS: ~5,000
# Latency P99: ~50ms

# gRPC性能
ghz -n 100000 -c 100 --call SearchService.Search
# QPS: ~50,000
# Latency P99: ~5ms

# 结论: gRPC约10x性能优势
```

### 1.2 SPTAG中的gRPC实现

**protobuf定义**：

```protobuf
// AnnService/proto/search.proto

syntax = "proto3";

package sptag;

service SearchService {
    // 搜索
    rpc Search(SearchRequest) returns (SearchResponse);

    // 批量搜索
    rpc BatchSearch(BatchSearchRequest) returns (BatchSearchResponse);

    // 在线添加
    rpc Add(AddRequest) returns (AddResponse);

    // 在线删除
    rpc Delete(DeleteRequest) returns (DeleteResponse);
}

message SearchRequest {
    repeated float query = 1;   // 查询向量
    int32 top_k = 2;            // 返回top-k结果
    string index_name = 3;      // 索引名称
}

message SearchResponse {
    message Result {
        int32 id = 1;           // 向量ID
        float distance = 2;     // 距离
        bytes metadata = 3;     // 元数据
    }

    repeated Result results = 1;
    bool success = 2;
    string error = 3;
}

message BatchSearchRequest {
    repeated float queries = 1; // 展平的多个查询向量
    int32 num_queries = 2;      // 查询数量
    int32 dimension = 3;        // 维度
    int32 top_k = 4;
    string index_name = 5;
}

message BatchSearchResponse {
    repeated SearchResponse responses = 1;
}
```

**服务实现**：

```cpp
// AnnService/src/Server/SearchServiceImpl.h

#include <grpcpp/grpcpp.h>
#include "search.pb.h"

namespace SPTAG {
    namespace Server {

        class SearchServiceImpl final : public sptag::SearchService::Service {
        private:
            std::shared_ptr<VectorIndex> m_index;

        public:
            SearchServiceImpl(std::shared_ptr<VectorIndex> index)
                : m_index(index) {}

            grpc::Status Search(grpc::ServerContext* context,
                              const sptag::SearchRequest* request,
                              sptag::SearchResponse* response) override {

                // 提取查询向量
                const auto& query = request->query();
                int top_k = request->top_k();

                // 搜索
                std::vector<std::pair<int, float>> results;
                bool success = m_index->SearchIndex(query.data(), top_k, results);

                if (!success) {
                    response->set_success(false);
                    response->set_error("Search failed");
                    return grpc::Status(grpc::StatusCode::INTERNAL, "Search failed");
                }

                // 填充结果
                for (const auto& result : results) {
                    auto* r = response->add_results();
                    r->set_id(result.first);
                    r->set_distance(result.second);
                }

                response->set_success(true);
                return grpc::Status::OK;
            }

            grpc::Status BatchSearch(grpc::ServerContext* context,
                                   const sptag::BatchSearchRequest* request,
                                   sptag::BatchSearchResponse* response) override {
                // 提取参数
                const auto& queries = request->queries();
                int num_queries = request->num_queries();
                int dimension = request->dimension();
                int top_k = request->top_k();

                // 批量搜索 (并行)
                std::vector<std::future<std::vector<std::pair<int, float>>>> futures;

                for (int q = 0; q < num_queries; q++) {
                    const float* query = queries.data() + q * dimension;

                    auto future = m_thread_pool->Enqueue([this, query, top_k]() {
                        std::vector<std::pair<int, float>> results;
                        m_index->SearchIndex(query, top_k, results);
                        return results;
                    });

                    futures.push_back(std::move(future));
                }

                // 收集结果
                for (auto& future : futures) {
                    auto results = future.get();

                    auto* resp = response->add_responses();
                    resp->set_success(true);

                    for (const auto& result : results) {
                        auto* r = resp->add_results();
                        r->set_id(result.first);
                        r->set_distance(result.second);
                    }
                }

                return grpc::Status::OK;
            }
        };

    }
}
```

## 二、连接池优化

### 2.1 gRPC连接池

```cpp
namespace SPTAG {
    namespace Server {

        // gRPC连接池
        class GRPCConnectionPool {
        private:
            struct Connection {
                std::shared_ptr<grpc::Channel> channel;
                std::unique_ptr<sptag::SearchService::Stub> stub;
            };

            std::vector<Connection> m_connections;
            std::atomic<uint64_t> m_next_index{0};

        public:
            GRPCConnectionPool(const std::string& server_address,
                              size_t pool_size) {
                m_connections.reserve(pool_size);

                for (size_t i = 0; i < pool_size; i++) {
                    // 创建channel
                    grpc::ChannelArguments args;
                    args.SetMaxReceiveMessageSize(INT_MAX);  // 大消息支持
                    args.SetMaxSendMessageSize(INT_MAX);

                    auto channel = grpc::CreateCustomChannel(
                        server_address,
                        grpc::InsecureChannelCredentials()
                    );

                    // 创建stub
                    auto stub = sptag::SearchService::NewStub(channel);

                    m_connections.push_back({channel, std::move(stub)});
                }
            }

            sptag::SearchService::Stub* GetStub() {
                // 轮询选择连接
                uint64_t idx = m_next_index.fetch_add(1, std::memory_order_relaxed)
                              % m_connections.size();
                return m_connections[idx].stub.get();
            }

            // 搜索
            std::vector<std::pair<int, float>> Search(const float* query,
                                                    int dim,
                                                    int top_k) {
                auto* stub = GetStub();

                // 构造请求
                sptag::SearchRequest request;
                for (int i = 0; i < dim; i++) {
                    request.add_query(query[i]);
                }
                request.set_top_k(top_k);

                // RPC调用
                grpc::ClientContext context;
                context.set_deadline(
                    std::chrono::system_clock::now() + std::chrono::milliseconds(100)
                );

                sptag::SearchResponse response;
                grpc::Status status = stub->Search(&context, request, &response);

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
        };

    }
}
```

### 2.2 HTTP连接池

```cpp
#include <curl/curl.h>

namespace SPTAG {
    namespace Server {

        class HTTPConnectionPool {
        private:
            struct Connection {
                CURL* curl;
                bool in_use;
            };

            std::vector<Connection> m_pool;
            std::mutex m_mutex;

        public:
            HTTPConnectionPool(size_t pool_size) {
                m_pool.reserve(pool_size);

                for (size_t i = 0; i < pool_size; i++) {
                    CURL* curl = curl_easy_init();

                    // 配置选项
                    curl_easy_setopt(curl, CURLOPT_TCP_KEEPALIVE, 1L);
                    curl_easy_setopt(curl, CURLOPT_TCP_KEEPIDLE, 60L);
                    curl_easy_setopt(curl, CURLOPT_TCP_KEEPINTVL, 30L);

                    // 启用HTTP/2
                    curl_easy_setopt(curl, CURLOPT_HTTP_VERSION, CURL_HTTP_VERSION_2_0);

                    m_pool.push_back({curl, false});
                }
            }

            ~HTTPConnectionPool() {
                for (auto& conn : m_pool) {
                    curl_easy_cleanup(conn.curl);
                }
            }

            Connection* GetConnection() {
                // 查找空闲连接
                {
                    std::lock_guard<std::mutex> lock(m_mutex);

                    for (auto& conn : m_pool) {
                        if (!conn.in_use) {
                            conn.in_use = true;
                            return &conn;
                        }
                    }
                }

                // 没有空闲连接，创建新的
                CURL* curl = curl_easy_init();
                return &m_pool.emplace_back(Connection{curl, true});
            }

            void ReleaseConnection(Connection* conn) {
                conn->in_use = false;
            }

            // POST请求
            std::string Post(const std::string& url,
                           const std::string& json_data) {
                Connection* conn = GetConnection();

                // 设置URL
                curl_easy_setopt(conn->curl, CURLOPT_URL, url.c_str());

                // 设置POST数据
                curl_easy_setopt(conn->curl, CURLOPT_POSTFIELDS, json_data.c_str());

                // 设置回调
                std::string response;
                curl_easy_setopt(conn->curl, CURLOPT_WRITEFUNCTION,
                               WriteCallback);
                curl_easy_setopt(conn->curl, CURLOPT_WRITEDATA, &response);

                // 执行请求
                CURLcode res = curl_easy_perform(conn->curl);

                ReleaseConnection(conn);

                if (res != CURLE_OK) {
                    throw std::runtime_error(curl_easy_strerror(res));
                }

                return response;
            }

        private:
            static size_t WriteCallback(void* contents, size_t size, size_t nmemb,
                                       void* userp) {
                size_t total_size = size * nmemb;
                ((std::string*)userp)->append((char*)contents, total_size);
                return total_size;
            }
        };

    }
}
```

## 三、零拷贝优化

### 3.1 sendfile零拷贝

```cpp
// 直接从SSD发送到网络，避免用户空间拷贝
ssize_t SendFile(int sockfd, int filefd, off_t* offset, size_t size) {
    // sendfile是内核实现，零拷贝
    // 数据路径: SSD → 内核buffer → 网卡
    // 无需经过用户空间

    return sendfile(sockfd, filefd, offset, size);
}

// 使用示例
void ServePostingList(int client_fd, int posting_id) {
    // 从SSD读取Posting List文件
    std::string file_path = GetPostingListPath(posting_id);
    int filefd = open(file_path.c_str(), O_RDONLY);

    // 获取文件大小
    struct stat st;
    fstat(filefd, &st);
    size_t size = st.st_size;

    // 直接发送到客户端
    off_t offset = 0;
    ssize_t sent = sendfile(client_fd, filefd, &offset, size);

    close(filefd);

    if (sent != size) {
        // 处理错误
    }
}

// 对比传统方法
void ServePostingListTraditional(int client_fd, int posting_id) {
    // 1. 从SSD读取到用户空间
    std::string file_path = GetPostingListPath(posting_id);

    FILE* file = fopen(file_path.c_str(), "rb");
    fseek(file, 0, SEEK_END);
    size_t size = ftell(file);
    fseek(file, 0, SEEK_SET);

    std::vector<char> buffer(size);
    fread(buffer.data(), 1, size, file);  // 1次拷贝: SSD → 用户空间

    fclose(file);

    // 2. 从用户空间发送到网络
    send(client_fd, buffer.data(), size, 0);  // 2次拷贝: 用户空间 → 内核 → 网卡

    // 传统方法: 2次内存拷贝
    // sendfile: 0次用户空间拷贝
}
```

### 3.2 RDMA零拷贝

```cpp
#include <rdma/rdma_cma.h>

namespace SPTAG {
    namespace Server {

        // RDMA零拷贝传输
        class RDMATransfer {
        private:
            struct rdma_cm_id* m_cm_id;
            struct ibv_mr* m_mr;  // Memory Region
            void* m_buffer;
            size_t m_buffer_size;

        public:
            bool Initialize(const char* server_addr, int port) {
                // 1. 创建RDMA CM ID
                if (rdma_create_id(&m_cm_id, NULL, NULL, RDMA_PS_TCP)) {
                    return false;
                }

                // 2. 解析地址
                struct addrinfo *addr;
                if (getaddrinfo(server_addr, std::to_string(port).c_str(),
                               NULL, &addr)) {
                    return false;
                }

                // 3. 连接服务器
                if (rdma_resolve_addr(m_cm_id, NULL, addr->ai_addr, 2000)) {
                    return false;
                }

                // 4. 等待地址解析完成
                // ...

                // 5. 创建资源
                // ...

                // 6. 注册内存区域
                m_buffer = malloc(m_buffer_size);
                m_mr = ibv_reg_mr(
                    m_cm_id->pd,
                    m_buffer,
                    m_buffer_size,
                    IBV_ACCESS_LOCAL_WRITE |
                    IBV_ACCESS_REMOTE_WRITE |
                    IBV_ACCESS_REMOTE_READ
                );

                return true;
            }

            // RDMA读 (直接从远程内存到本地内存)
            void Read(void* local_addr, size_t length,
                     uint64_t remote_addr, uint32_t rkey) {
                struct ibv_send_wr wr;
                struct ibv_sge sge;
                struct ibv_send_wr *bad_wr;

                memset(&wr, 0, sizeof(wr));
                wr.wr_id = 0;
                wr.opcode = IBV_WR_RDMA_READ;
                wr.wr.rdma.remote_addr = remote_addr;
                wr.wr.rdma.rkey = rkey;
                wr.sg_list = &sge;
                wr.num_sge = 1;
                wr.send_flags = IBV_SEND_SIGNALED;

                sge.addr = (uint64_t)local_addr;
                sge.length = length;
                sge.lkey = m_mr->lkey;

                // 提交RDMA读请求
                if (ibv_post_send(m_cm_id->qp, &wr, &bad_wr)) {
                    throw std::runtime_error("RDMA read failed");
                }

                // 等待完成
                // ...

                // 数据直接从远程DMA到本地内存，无需CPU参与
            }

            // 发送向量数据 (RDMA写)
            void SendVector(const float* vector, int dimension,
                           void* remote_addr, uint32_t rkey) {
                // RDMA写: 直接从本地内存到远程内存
                struct ibv_send_wr wr;
                struct ibv_sge sge;
                struct ibv_send_wr *bad_wr;

                memset(&wr, 0, sizeof(wr));
                wr.wr_id = 0;
                wr.opcode = IBV_WR_RDMA_WRITE;
                wr.wr.rdma.remote_addr = (uint64_t)remote_addr;
                wr.wr.rdma.rkey = rkey;
                wr.sg_list = &sge;
                wr.num_sge = 1;
                wr.send_flags = IBV_SEND_SIGNALED;

                sge.addr = (uint64_t)vector;
                sge.length = dimension * sizeof(float);
                sge.lkey = m_mr->lkey;

                if (ibv_post_send(m_cm_id->qp, &wr, &bad_wr)) {
                    throw std::runtime_error("RDMA write failed");
                }

                // 等待完成
                // ...
            }

            ~RDMATransfer() {
                if (m_mr) {
                    ibv_dereg_mr(m_mr);
                }
                if (m_cm_id) {
                    rdma_destroy_id(m_cm_id);
                }
                if (m_buffer) {
                    free(m_buffer);
                }
            }
        };

    }
}
```

## 四、服务端优化

### 4.1 线程模型

```cpp
namespace SPTAG {
    namespace Server {

        // gRPC线程池优化
        class OptimizedServer {
        public:
            void Start() {
                // 1. 创建服务
                SearchServiceImpl service(m_index);

                // 2. 配置Server
                grpc::ServerBuilder builder;

                // 设置消息大小限制
                SetMaxMessageSize(builder, 1024 * 1024 * 1024);  // 1GB

                // 配置线程池
                // - GRPC接收线程
                builder.AddChannelArgument(GRPC_ARG_MAX_RECEIVE_MESSAGE_SIZE,
                                          (int)1024 * 1024 * 1024);

                // 设置最小和最大工作线程
                builder.SetSyncServerOption(
                    grpc::ServerSyncServerOption::NUM_CQS,  // Completion Queue数量
                    std::thread::hardware_concurrency()
                );

                builder.SetSyncServerOption(
                    grpc::ServerSyncServerOption::MIN_POLLERS,  // 最小poller数
                    std::thread::hardware_concurrency()
                );

                builder.SetSyncServerOption(
                    grpc::ServerSyncServerOption::MAX_POLLERS,  // 最大poller数
                    std::thread::hardware_concurrency() * 2
                );

                // 3. 绑定端口
                std::string server_address("0.0.0.0:50051");
                builder.AddListeningPort(server_address,
                                       grpc::InsecureServerCredentials());

                // 4. 注册服务
                builder.RegisterService(&service);

                // 5. 启动Server
                std::unique_ptr<grpc::Server> server(builder.BuildAndStart());
                std::cout << "Server listening on " << server_address << std::endl;

                // 6. 等待退出
                server->Wait();
            }

        private:
            std::shared_ptr<VectorIndex> m_index;
        };

    }
}
```

### 4.2 批处理优化

```cpp
namespace SPTAG {
    namespace Server {

        // 批处理请求以提升吞吐量
        class BatchProcessor {
        private:
            struct BatchRequest {
                grpc::ServerContext* context;
                const sptag::SearchRequest* request;
                sptag::SearchResponse* response;
                grpc::ServerAsyncResponseWriter<sptag::SearchResponse> responder;
                std::promise<void> done;
            };

            std::queue<BatchRequest> m_pending_requests;
            std::mutex m_mutex;
            std::condition_variable m_cv;

            std::thread m_batch_thread;
            bool m_running = true;

            size_t m_batch_size = 100;
            std::chrono::milliseconds m_max_wait_time{10};

        public:
            BatchProcessor() {
                m_batch_thread = std::thread([this]() {
                    BatchProcessLoop();
                });
            }

            ~BatchProcessor() {
                m_running = false;
                m_cv.notify_all();
                m_batch_thread.join();
            }

            // 添加请求到批处理队列
            void AddRequest(BatchRequest req) {
                {
                    std::lock_guard<std::mutex> lock(m_mutex);
                    m_pending_requests.push(std::move(req));
                }
                m_cv.notify_one();
            }

        private:
            void BatchProcessLoop() {
                while (m_running) {
                    std::vector<BatchRequest> batch;

                    {
                        std::unique_lock<std::mutex> lock(m_mutex);

                        // 等待请求或超时
                        m_cv.wait_for(lock, m_max_wait_time, [this] {
                            return !m_pending_requests.empty() || !m_running;
                        });

                        // 收集批处理请求
                        while (!m_pending_requests.empty() && batch.size() < m_batch_size) {
                            batch.push_back(std::move(m_pending_requests.front()));
                            m_pending_requests.pop();
                        }
                    }

                    if (batch.empty()) continue;

                    // 批量处理
                    ProcessBatch(batch);
                }
            }

            void ProcessBatch(std::vector<BatchRequest>& batch) {
                // 1. 提取所有查询向量
                std::vector<const float*> queries;
                for (const auto& req : batch) {
                    queries.push_back(req.request->query().data());
                }

                // 2. 批量搜索 (并行)
                std::vector<std::vector<std::pair<int, float>>> results(batch.size());

                #pragma omp parallel for
                for (size_t i = 0; i < batch.size(); i++) {
                    int top_k = batch[i].request->top_k();
                    m_index->SearchIndex(queries[i], top_k, results[i]);
                }

                // 3. 填充响应
                for (size_t i = 0; i < batch.size(); i++) {
                    auto& resp = batch[i].response;

                    for (const auto& r : results[i]) {
                        auto* result = resp->add_results();
                        result->set_id(r.first);
                        result->set_distance(r.second);
                    }

                    resp->set_success(true);

                    // 发送响应
                    batch[i].responder.Finish(*resp, grpc::Status::OK);
                    batch[i].done.set_value();
                }
            }

            std::shared_ptr<VectorIndex> m_index;
        };

    }
}
```

## 五、实战练习

### 练习1: 实现gRPC服务

```cpp
// 实现一个简单的gRPC搜索服务
class SimpleSearchService {
public:
    void Start(const std::string& address);
    void Stop();

private:
    grpc::Server* m_server;
};
```

### 练习2: 性能测试

```bash
#!/bin/bash
# benchmark_grpc.sh

# 使用ghz进行gRPC压测
ghz -insecure \
    --call SearchService.Search \
    -d '{"query":[0.1,0.2,...],"top_k":10}' \
    -n 100000 \
    -c 100 \
    localhost:50051

# 输出QPS、延迟分布等
```

### 练习3: 监控指标

```cpp
// 添加Prometheus监控
class MetricsCollector {
public:
    void RecordRequest(double latency_ms);
    void RecordError(const std::string& error_type);

    void ExposeMetrics(int port);

private:
    prometheus::Counter& m_request_counter;
    prometheus::Histogram& m_latency_histogram;
    prometheus::Counter& m_error_counter;
};
```

## 六、总结

### 关键要点

1. **gRPC**比HTTP REST性能高
2. **连接池**减少连接开销
3. **零拷贝**提升数据传输效率
4. **批处理**提升吞吐量
5. **监控**确保服务稳定

### 优化清单

```markdown
## 网络服务优化清单

### 协议:
- [ ] 使用gRPC (替代REST)
- [ ] 启用HTTP/2
- [ ] 压缩大数据

### 连接:
- [ ] 使用连接池
- [ ] 启用Keep-Alive
- [ ] 调整超时

### 传输:
- [ ] 零拷贝 (sendfile)
- [ ] RDMA (低延迟场景)
- [ ] 批处理

### 服务:
- [ ] 线程池优化
- [ ] 请求合并
- [ ] 指标监控
```

### 扩展资源

- [gRPC Performance](https://grpc.io/docs/guides/performance/)
- [libuv High Performance](https://libuv.org/)

---

**课程提醒**: 网络服务优化是系统性能的最后一环。优化网络层可以让你的高性能算法真正发挥作用。

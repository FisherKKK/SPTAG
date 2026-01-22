# RDMA高性能网络 - 零拷贝网络通信

## 课程目标

通过本课程，你将：
1. 理解RDMA技术原理
2. 掌握零拷贝网络编程
3. 学习分布式向量搜索优化
4. 实战：构建RDMA加速的分布式系统

## 一、RDMA基础

### 1.1 传统网络 vs RDMA

```cpp
/*
传统TCP/IP网络栈:

Application → [系统调用] → Kernel → [协议栈] → Driver → NIC
                                                           ↓
                        数据拷贝: 4次                       发送
                        上下文切换: 2次
                        CPU开销: 高

延迟分解:
- 应用到内核: 0.5μs (系统调用)
- 内核处理: 2μs (协议栈)
- DMA到网卡: 1μs
- 网络传输: 1μs (本地回环)
总延迟: ~4.5μs (理想情况)

RDMA (Remote Direct Memory Access):

Application → [直接访问] → NIC → 发送
                                   ↓
               零拷贝: 1次          零拷贝传输
               绕过内核: 无系统调用
               CPU开销: 极低

延迟分解:
- 驱动注册: 0.1μs
- DMA传输: 1μs
总延迟: ~1.1μs

RDMA优势:
1. 零拷贝: 数据直接从应用内存到网卡
2. 绕过内核: 无系统调用开销
3. CPU卸载: 网卡处理传输协议
4. 低延迟: 亚微秒级延迟
5. 高吞吐: 接近线速 (100Gbps+)
*/
```

### 1.2 RDMA操作类型

```cpp
namespace RDMA {

    // RDMA三种操作模式
    enum class RDMAMode {
        Send_Receive,    // 发送-接收 (类似TCP)
        Read_Write,      // 读取-写入 (远程内存访问)
        Atomic           // 原子操作 (CAS, Fetch-Add)
    };

    class RDMABasics {
    public:
        /*
        ------------------------------------------------
        RDMA操作详解:
        ------------------------------------------------

        1. Send/Receive:
        - Send: 发送数据到远端Queue Pair (QP)
        - Receive: 预先发布接收缓冲区
        - 类似TCP，但零拷贝
        - 适用: 消息传递、RPC

        2. Read/Write:
        - Read: 远程读取内存
        - Write: 远程写入内存
        - 远端CPU不参与，完全由网卡处理
        - 适用: 分布式共享内存、数据迁移

        3. Atomic:
        - Compare-and-Swap (CAS)
        - Fetch-and-Add
        - 原子操作，无需锁
        - 适用: 分布式锁、计数器

        RDMA Verbs (API):
        - ibv_open_device: 打开RDMA设备
        - ibv_alloc_pd: 分配保护域 (Protection Domain)
        - ibv_create_cq: 创建完成队列 (Completion Queue)
        - ibv_create_qp: 创建队列对 (Queue Pair)
        - ibv_reg_mr: 注册内存区域 (Memory Region)
        - ibv_post_send/ibv_post_recv: 发送/接收请求
        */

        // RDMA网络适配器
        struct RDMANicInfo {
            std::string device_name;
            int max_sge;           // 最大 scatter-gather 元素
            int max_qp;            // 最大队列对数
            int max_cqe;           // 最大完成队列条目
            int max_mr_size;       // 最大内存区域大小
            float max_bw_gbps;     // 最大带宽 (Gbps)
            float latency_us;      // 延迟 (微秒)
        };

        // 主流RDMA网卡
        std::vector<RDMANicInfo> GetPopularNICs() {
            return {
                // Mellanox ConnectX-6
                {"Mellanox ConnectX-6", 32, 65536, 65536,
                 1 << 31, 200.0f, 0.6f},

                // Mellanox ConnectX-7
                {"Mellanox ConnectX-7", 32, 65536, 65536,
                 1 << 31, 400.0f, 0.5f},

                // Intel E810
                {"Intel E810", 16, 32768, 32768,
                 1 << 30, 100.0f, 0.8f}
            };
        }
    };

}
```

## 二、RDMA编程

### 2.1 基础RDMA操作

```cpp
namespace RDMA {

    // RDMA基础封装
    class RDMASocket {
    public:
        RDMASocket() {
            // 1. 打开设备
            struct ibv_device** devices;
            int num_devices = ibv_get_device_list(&devices);

            context_ = ibv_open_device(devices[0]);
            if (!context_) {
                throw std::runtime_error("Failed to open RDMA device");
            }

            // 2. 分配保护域
            pd_ = ibv_alloc_pd(context_);
            if (!pd_) {
                throw std::runtime_error("Failed to allocate PD");
            }

            // 3. 创建完成队列
            cq_ = ibv_create_cq(context_, 128, nullptr, nullptr, 0);
            if (!cq_) {
                throw std::runtime_error("Failed to create CQ");
            }

            // 4. 创建队列对
            struct ibv_qp_init_attr qp_attr = {};
            qp_attr.send_cq = cq_;
            qp_attr.recv_cq = cq_;
            qp_attr.qp_type = IBV_QPT_RC;  // Reliable Connected
            qp_attr.cap.max_send_wr = 128;
            qp_attr.cap.max_recv_wr = 128;
            qp_attr.cap.max_send_sge = 4;
            qp_attr.cap.max_recv_sge = 4;

            qp_ = ibv_create_qp(pd_, &qp_attr);
            if (!qp_) {
                throw std::runtime_error("Failed to create QP");
            }

            // 5. 修改QP状态 (Reset → Init → RTR → RTS)
            // ... (省略详细步骤)
        }

        // 注册内存区域
        void RegisterMemory(void* addr, size_t size) {
            struct ibv_mr* mr = ibv_reg_mr(
                pd_,
                addr,
                size,
                IBV_ACCESS_LOCAL_WRITE |
                IBV_ACCESS_REMOTE_WRITE |
                IBV_ACCESS_REMOTE_READ
            );

            if (!mr) {
                throw std::runtime_error("Failed to register memory");
            }

            memory_regions_.push_back(mr);
        }

        // RDMA Write (远程写入)
        void RDMAWrite(void* local_data, size_t size,
                      uint32_t remote_key, uint64_t remote_addr) {
            struct ibv_sge sge = {};
            sge.addr = reinterpret_cast<uint64_t>(local_data);
            sge.length = size;
            sge.lkey = memory_regions_[0]->lkey;

            struct ibv_send_wr wr = {};
            wr.wr_id = 0;
            wr.sg_list = &sge;
            wr.num_sge = 1;
            wr.opcode = IBV_WR_RDMA_WRITE;
            wr.wr.rdma.remote_addr = remote_addr;
            wr.wr.rdma.rkey = remote_key;

            struct ibv_send_wr* bad_wr = nullptr;
            int ret = ibv_post_send(qp_, &wr, &bad_wr);
            if (ret) {
                throw std::runtime_error("Failed to post RDMA write");
            }

            // 等待完成
            WaitForCompletion();
        }

        // RDMA Read (远程读取)
        void RDMARead(void* local_data, size_t size,
                     uint32_t remote_key, uint64_t remote_addr) {
            struct ibv_sge sge = {};
            sge.addr = reinterpret_cast<uint64_t>(local_data);
            sge.length = size;
            sge.lkey = memory_regions_[0]->lkey;

            struct ibv_send_wr wr = {};
            wr.wr_id = 0;
            wr.sg_list = &sge;
            wr.num_sge = 1;
            wr.opcode = IBV_WR_RDMA_READ;
            wr.wr.rdma.remote_addr = remote_addr;
            wr.wr.rdma.rkey = remote_key;

            struct ibv_send_wr* bad_wr = nullptr;
            int ret = ibv_post_send(qp_, &wr, &bad_wr);
            if (ret) {
                throw std::runtime_error("Failed to post RDMA read");
            }

            WaitForCompletion();
        }

        // Send (发送消息)
        void Send(void* data, size_t size) {
            struct ibv_sge sge = {};
            sge.addr = reinterpret_cast<uint64_t>(data);
            sge.length = size;
            sge.lkey = memory_regions_[0]->lkey;

            struct ibv_send_wr wr = {};
            wr.wr_id = 0;
            wr.sg_list = &sge;
            wr.num_sge = 1;
            wr.opcode = IBV_WR_SEND;

            struct ibv_send_wr* bad_wr = nullptr;
            int ret = ibv_post_send(qp_, &wr, &bad_wr);
            if (ret) {
                throw std::runtime_error("Failed to post send");
            }

            WaitForCompletion();
        }

        // Receive (接收消息)
        void Receive(void* data, size_t size) {
            struct ibv_sge sge = {};
            sge.addr = reinterpret_cast<uint64_t>(data);
            sge.length = size;
            sge.lkey = memory_regions_[0]->lkey;

            struct ibv_recv_wr wr = {};
            wr.wr_id = 0;
            wr.sg_list = &sge;
            wr.num_sge = 1;

            struct ibv_recv_wr* bad_wr = nullptr;
            int ret = ibv_post_recv(qp_, &wr, &bad_wr);
            if (ret) {
                throw std::runtime_error("Failed to post receive");
            }

            WaitForCompletion();
        }

    private:
        void WaitForCompletion() {
            struct ibv_wc wc;
            while (true) {
                int ne = ibv_poll_cq(cq_, 1, &wc);
                if (ne < 0) {
                    throw std::runtime_error("Failed to poll CQ");
                }
                if (ne == 1) {
                    if (wc.status != IBV_WC_SUCCESS) {
                        throw std::runtime_error("Work request failed");
                    }
                    break;
                }
            }
        }

        struct ibv_context* context_;
        struct ibv_pd* pd_;
        struct ibv_cq* cq_;
        struct ibv_qp* qp_;
        std::vector<struct ibv_mr*> memory_regions_;
    };

}
```

### 2.2 分布式向量搜索

```cpp
namespace RDMA {

    // 使用RDMA的分布式向量搜索
    class RDMAVectorSearchCluster {
    public:
        struct NodeInfo {
            int node_id;
            std::string ip_address;
            uint32_t remote_key;
            uint64_t vector_base_addr;
            uint64_t index_base_addr;
        };

        // 初始化集群
        void InitializeCluster(const std::vector<NodeInfo>& nodes) {
            nodes_ = nodes;

            // 连接到所有节点
            for (const auto& node : nodes) {
                if (node.node_id != local_node_id_) {
                    ConnectToNode(node);
                }
            }

            // 交换内存区域信息
            ExchangeMemoryRegions();
        }

        // 跨节点搜索
        std::vector<Result> DistributedSearch(
            const std::vector<float>& query,
            int top_k) {

            // 1. 本地搜索
            auto local_results = local_index_->SearchIndex(query, top_k);

            // 2. 并行搜索远程节点
            std::vector<std::future<std::vector<Result>>> remote_futures;

            for (const auto& node : nodes_) {
                if (node.node_id == local_node_id_) continue;

                remote_futures.push_back(
                    std::async(std::launch::async, [this, &query, top_k, &node]() {
                        return RemoteSearch(node, query, top_k);
                    })
                );
            }

            // 3. 聚合结果
            std::vector<Result> all_results = local_results;

            for (auto& future : remote_futures) {
                auto remote_results = future.get();
                all_results.insert(all_results.end(),
                                  remote_results.begin(),
                                  remote_results.end());
            }

            // 4. 全局排序
            std::sort(all_results.begin(), all_results.end(),
                     [](const Result& a, const Result& b) {
                         return a.Dist < b.Dist;
                     });

            all_results.resize(top_k);
            return all_results;
        }

    private:
        std::vector<Result> RemoteSearch(
            const NodeInfo& node,
            const std::vector<float>& query,
            int top_k) {

            // 方法1: 使用RDMA Read获取候选向量
            // - 优点: 简单
            // - 缺点: 多次往返

            // 方法2: 发送查询到远端，远端计算后RDMA Write回来
            // - 优点: 减少往返次数
            // - 缺点: 远端CPU参与

            // 实现方法2:
            RDMASocket& sock = connections_[node.node_id];

            // 1. 发送查询
            SearchRequest req;
            req.query_dim = query.size();
            req.top_k = top_k;
            std::memcpy(req.query_data, query.data(),
                       query.size() * sizeof(float));

            sock.Send(&req, sizeof(req));

            // 2. 准备接收缓冲区
            SearchResponse resp;
            sock.Receive(&resp, sizeof(resp));

            // 3. 转换结果
            std::vector<Result> results;
            for (int i = 0; i < resp.num_results; i++) {
                results.push_back(resp.results[i]);
            }

            return results;
        }

        void ConnectToNode(const NodeInfo& node) {
            RDMASocket sock;
            // ... 连接到远程节点
            connections_[node.node_id] = std::move(sock);
        }

        void ExchangeMemoryRegions() {
            // 使用RDMA广播或点对点交换
            // 内存区域信息: remote_key, base_addr
        }

        int local_node_id_;
        std::vector<NodeInfo> nodes_;
        std::map<int, RDMASocket> connections_;
        std::shared_ptr<VectorIndex> local_index_;
    };

}
```

### 2.3 RDMA优化技巧

```cpp
namespace RDMA {
namespace Optimization {

    // RDMA性能优化
    class RDMAOptimizer {
    public:
        // 优化1: 批量操作
        void BatchOperations() {
            /*
            单次操作 vs 批量操作:

            单次:
            - 发送1个向量 (512字节)
            - 每次1μs开销
            - 总计: N * 1μs

            批量:
            - 发送100个向量 (51KB)
            - 每次10μs开销
            - 总计: N/100 * 10μs = N * 0.1μs
            - 加速: 10x
            */

            // 使用Scatter-Gather List (SGL)
            struct ibv_sge sg_list[32];
            struct ibv_send_wr wr_list[32];

            // 准备多个发送请求
            for (int i = 0; i < 32; i++) {
                sg_list[i].addr = reinterpret_cast<uint64_t>(buffers_[i]);
                sg_list[i].length = buffer_sizes_[i];
                sg_list[i].lkey = mr_->lkey;

                wr_list[i].wr_id = i;
                wr_list[i].sg_list = &sg_list[i];
                wr_list[i].num_sge = 1;
                wr_list[i].opcode = IBV_WR_SEND;
                wr_list[i].next = (i < 31) ? &wr_list[i + 1] : nullptr;
            }

            // 一次性提交
            struct ibv_send_wr* bad_wr = nullptr;
            ibv_post_send(qp_, &wr_list[0], &bad_wr);
        }

        // 优化2: 零拷贝接收
        void ZeroCopyReceive() {
            /*
            传统TCP接收:
            1. 网卡 → 内核sk_buff
            2. 内核 → 用户空间 (拷贝)
            3. 用户空间处理
            总计: 2次拷贝

            RDMA接收:
            1. 应用预注册缓冲区
            2. 网卡直接DMA到应用内存
            3. 应用直接处理
            总计: 0次拷贝
            */

            // 注册大的接收缓冲区
            const size_t RECV_BUF_SIZE = 1024 * 1024;  // 1MB
            void* recv_buf = aligned_alloc(4096, RECV_BUF_SIZE);

            struct ibv_mr* mr = ibv_reg_mr(
                pd_,
                recv_buf,
                RECV_BUF_SIZE,
                IBV_ACCESS_LOCAL_WRITE | IBV_ACCESS_REMOTE_WRITE
            );

            // 发布接收请求
            for (int i = 0; i < 128; i++) {
                struct ibv_sge sge = {};
                sge.addr = reinterpret_cast<uint64_t>(recv_buf) + i * 8192;
                sge.length = 8192;
                sge.lkey = mr->lkey;

                struct ibv_recv_wr wr = {};
                wr.wr_id = i;
                wr.sg_list = &sge;
                wr.num_sge = 1;
                wr.next = nullptr;

                struct ibv_recv_wr* bad_wr = nullptr;
                ibv_post_recv(qp_, &wr, &bad_wr);
            }

            // 网卡会直接填充这些缓冲区
        }

        // 优化3: 内存注册池
        class MemoryRegistryPool {
        public:
            void* Allocate(size_t size) {
                // 内存注册开销大 (~10μs)
                // 预注册内存池，快速分配

                // 从预注册的内存池分配
                void* ptr = memory_pool_.Allocate(size);

                return ptr;
            }

            void Free(void* ptr) {
                memory_pool_.Free(ptr);
            }

        private:
            // 预注册一大块内存
            void* pre_registered_memory_;
            size_t pool_size_ = 1024 * 1024 * 1024;  // 1GB

            // 内部管理: buddy system 或 slab allocator
            MemoryPool memory_pool_;
        };

        // 优化4: 轮询 vs 中断
        void PollingMode() {
            /*
            中断模式:
            - CPU空闲，等待硬件中断
            - 延迟: ~10μs
            - 适合: 低QPS场景

            轮询模式:
            - CPU持续轮询完成队列
            - 延迟: ~0.5μs
            - 适合: 高QPS场景

            混合模式:
            - 优先轮询 ( busy-wait一小段时间)
            - 超时后切换到中断
            - 平衡延迟和CPU使用
            */

            // 轮询模式
            while (true) {
                struct ibv_wc wc;
                int ne = ibv_poll_cq(cq_, 1, &wc);

                if (ne > 0) {
                    // 处理完成
                    ProcessCompletion(wc);
                }
                else if (ne < 0) {
                    // 错误
                    HandleError();
                }

                // 可选: 添加CPU放松指令
                _mm_pause();  // x86 PAUSE指令
            }
        }

        // 优化5: 并发队列
        void ConcurrentQueues() {
            /*
            多QP并行:

            QP1: 处理发送
            QP2: 处理接收
            QP3: 处理RDMA Write
            QP4: 处理RDMA Read

            避免单QP成为瓶颈
            */

            // 创建多个QP
            struct ibv_qp* qp_send = CreateQP();
            struct ibv_qp* qp_recv = CreateQP();
            struct ibv_qp* qp_write = CreateQP();
            struct ibv_qp* qp_read = CreateQP();

            // 分配到不同的CPU核心
            // 使用CPU亲和性
        }
    };

}
}
```

## 三、高级应用

### 3.1 RDMA一致性协议

```cpp
namespace RDMA {
namespace Consensus {

    // 基于RDMA的分布式一致性
    class RDMARaft {
    public:
        // Raft状态
        struct RaftState {
            int current_term;
            int voted_for;
            LogEntry* log;
            int commit_index;
            int last_applied;
        };

        // 使用RDMA优化Raft
        void RDMAAppendEntries() {
            /*
            传统Raft (基于TCP):
            Leader → Follower: 复制日志
            - 系统调用: send()
            - 拷贝: 内核到网卡
            - 延迟: ~10μs

            RDMA-optimized Raft:
            Leader → Follower: RDMA Write
            - 零拷贝
            - 绕过内核
            - 延迟: ~1μs
            - 加速: 10x
            */

            // Leader侧
            for (int follower : followers_) {
                // 直接写入Follower的日志
                RDMARemoteWrite(
                    follower,
                    log_buffer_,
                    log_size_,
                    follower_log_key_,
                    follower_log_addr_
                );
            }

            // 等待大多数确认
            // 使用RDMA Atomic实现快速确认
        }

        // RDMA-based 快速选举
        void FastElection() {
            /*
            选举优化:
            1. 候选人RDMA Write投票请求到所有节点
            2. 节点使用RDMA Atomic更新投票计数器
            3. 候选人RDMA Read计数器检查是否获胜
            4. 避免消息往返
            */
        }

    private:
        std::vector<int> followers_;
        void* log_buffer_;
        size_t log_size_;
    };

}
}
```

### 3.2 分布式缓存

```cpp
namespace RDMA {
namespace Cache {

    // RDMA分布式缓存
    class RDMACache {
    public:
        struct CacheEntry {
            uint64_t key;
            std::vector<float> value;
            uint64_t timestamp;
            bool valid;
        };

        // 获取缓存项
        std::optional<std::vector<float>> Get(uint64_t key) {
            // 1. 检查本地缓存
            if (auto local = local_cache_.Get(key)) {
                return local;
            }

            // 2. 计算远程节点
            int node_id = key % num_nodes_;

            // 3. RDMA Read远程缓存
            uint64_t remote_addr = remote_base_addrs_[node_id] +
                                  (key % cache_per_node_) * sizeof(CacheEntry);

            CacheEntry entry;
            rdma_read_[node_id]->Read(
                &entry,
                sizeof(CacheEntry),
                remote_keys_[node_id],
                remote_addr
            );

            if (entry.valid) {
                // 4. 更新本地缓存
                local_cache_.Put(key, entry.value);
                return entry.value;
            }

            return std::nullopt;
        }

        // 设置缓存项
        void Put(uint64_t key, const std::vector<float>& value) {
            // 1. 写入本地缓存
            local_cache_.Put(key, value);

            // 2. 异步复制到远程节点
            int node_id = key % num_nodes_;

            CacheEntry entry;
            entry.key = key;
            entry.value = value;
            entry.timestamp = GetCurrentTimestamp();
            entry.valid = true;

            uint64_t remote_addr = remote_base_addrs_[node_id] +
                                  (key % cache_per_node_) * sizeof(CacheEntry);

            rdma_write_[node_id]->Write(
                &entry,
                sizeof(CacheEntry),
                remote_keys_[node_id],
                remote_addr
            );
        }

    private:
        LocalCache local_cache_;
        int num_nodes_;
        int cache_per_node_;
        std::vector<uint64_t> remote_base_addrs_;
        std::vector<uint32_t> remote_keys_;
        std::vector<std::unique_ptr<RDMASocket>> rdma_read_;
        std::vector<std::unique_ptr<RDMASocket>> rdma_write_;
    };

}
}
```

## 四、性能测试

### 4.1 延迟测试

```cpp
namespace RDMA {
namespace Benchmark {

    // RDMA延迟基准测试
    class LatencyBenchmark {
    public:
        struct LatencyResult {
            float min_us;
            float max_us;
            float avg_us;
            float p50_us;
            float p99_us;
            float p999_us;
        };

        LatencyResult MeasureRoundTripLatency(
            RDMASocket& sock,
            int iterations = 10000) {

            std::vector<float> latencies;
            latencies.reserve(iterations);

            // 预热
            for (int i = 0; i < 1000; i++) {
                sock.Send(&dummy_, sizeof(dummy_));
                sock.Receive(&dummy_, sizeof(dummy_));
            }

            // 测量
            for (int i = 0; i < iterations; i++) {
                auto start = std::chrono::high_resolution_clock::now();

                sock.Send(&dummy_, sizeof(dummy_));
                sock.Receive(&dummy_, sizeof(dummy_));

                auto end = std::chrono::high_resolution_clock::now();

                float latency_us = std::chrono::duration<
                    float, std::micro>(end - start).count();

                latencies.push_back(latency_us);
            }

            // 统计
            LatencyResult result;
            std::sort(latencies.begin(), latencies.end());

            result.min_us = latencies.front();
            result.max_us = latencies.back();
            result.avg_us = std::accumulate(
                latencies.begin(), latencies.end(), 0.0f) / latencies.size();
            result.p50_us = latencies[latencies.size() * 0.5];
            result.p99_us = latencies[latencies.size() * 0.99];
            result.p999_us = latencies[latencies.size() * 0.999];

            return result;
        }

        // 典型结果 (同一机架, 100Gbps RDMA):
        // - min: 0.8μs
        // - avg: 1.0μs
        // - p99: 1.5μs
        // - p999: 2.0μs

        // 对比TCP:
        // - min: 5μs
        // - avg: 10μs
        // - p99: 20μs
        // - p999: 50μs
        // 加速: ~10x

    private:
        char dummy_ = 0;
    };

}
}
```

### 4.2 吞吐量测试

```cpp
namespace RDMA {
namespace Benchmark {

    // RDMA吞吐量基准测试
    class ThroughputBenchmark {
    public:
        struct ThroughputResult {
            float gbps;
            float million_pps;  // 百万包/秒
            float cpu_utilization;
        };

        ThroughputResult MeasureThroughput(
            RDMASocket& sock,
            size_t message_size) {

            // 准备缓冲区
            size_t buffer_size = 1024 * 1024;  // 1MB
            void* send_buf = aligned_alloc(4096, buffer_size);
            void* recv_buf = aligned_alloc(4096, buffer_size);

            sock.RegisterMemory(send_buf, buffer_size);
            sock.RegisterMemory(recv_buf, buffer_size);

            // 预发布接收请求
            const int num_recv = 128;
            for (int i = 0; i < num_recv; i++) {
                // ibv_post_recv(...)
            }

            // 测量发送吞吐量
            auto start = std::chrono::high_resolution_clock::now();

            int iterations = 100000;
            size_t total_bytes = 0;

            for (int i = 0; i < iterations; i++) {
                // 批量发送
                for (int j = 0; j < num_recv; j++) {
                    sock.Send(
                        static_cast<char*>(send_buf) + j * message_size,
                        message_size
                    );
                    total_bytes += message_size;
                }

                // 等待完成
                // ibv_poll_cq(...)
            }

            auto end = std::chrono::high_resolution_clock::now();

            float seconds = std::chrono::duration<float>(end - start).count();
            float gbps = (total_bytes * 8) / (1e9 * seconds);

            ThroughputResult result;
            result.gbps = gbps;
            result.million_pps = (iterations * num_recv) / (1e6 * seconds);

            return result;
        }

        // 典型结果 (100Gbps RDMA):
        // - 小包 (64B): ~20M pps (线速)
        // - 大包 (1500B): ~80 Gbps
        // - 巨包 (64KB): ~95 Gbps

        // 对比TCP:
        // - 小包: ~5M pps (单核)
        // - 大包: ~40 Gbps
        // - 巨包: ~60 Gbps
        // 加速: ~2-4x

    };

}
}
```

## 五、课程总结

### 关键要点

1. **RDMA优势**: 零拷贝、绕过内核、低延迟
2. **操作模式**: Send/Recv, Read/Write, Atomic
3. **优化技巧**: 批量、预注册、轮询、多QP
4. **分布式应用**: Raft、缓存、向量搜索
5. **性能提升**: 延迟降低10x、吞吐量提升2-4x

### RDMA vs 对比

| 特性 | TCP/IP | RDMA | 提升 |
|------|--------|------|------|
| 往返延迟 | 10μs | 1μs | 10x |
| 吞吐量 (小包) | 5M pps | 20M pps | 4x |
| 吞吐量 (大包) | 40 Gbps | 95 Gbps | 2.4x |
| CPU使用率 | 高 | 低 | - |
| 拷贝次数 | 4次 | 0次 | - |

### 扩展资源

- [libverbs Documentation](https://www.rdmamojo.com/)
- [RDMA Aware Networks Programming User Manual](https://www.cor microscopic.com/)
- [Mellanox OFED](https://www.mellanox.com/products/adapter-software/rdma-roe-converged-ethernet)
- [rsocket API](https://linux.die.net/man/7/rsocket)

---

**课程提醒**: RDMA需要专用硬件，但在低延迟、高吞吐场景下优势明显。适合: 高频交易、分布式数据库、HPC、AI训练集群。对于普通应用，TCP/IP可能已足够。

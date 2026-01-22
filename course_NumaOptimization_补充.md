# NUMA优化专项指南 - 从理论到实战

## 课程目标

通过本课程，你将：
1. 理解NUMA架构的硬件特性
2. 掌握NUMA感知的编程技巧
3. 学习SPTAG中的NUMA优化实现
4. 实战：NUMA优化的完整案例

## 一、NUMA架构基础

### 1.1 什么是NUMA？

**UMA (Uniform Memory Access) vs NUMA (Non-Uniform Memory Access)**

```
UMA架构:
┌────────────────────────────────────┐
│           所有CPU                    │
│      ┌───────────────┐              │
│      │   共享内存    │              │
│      └───────────────┘              │
│                                      │
│  所有CPU访问内存的延迟相同            │
└─────────────────────────────────────┘

NUMA架构:
┌────────────┐  ┌────────────┐
│ Node 0     │  │ Node 1     │
│            │  │            │
│ ┌────────┐ │  │ ┌────────┐ │
│ │CPU0-7  │ │  │ │CPU8-15 │ │
│ └────────┘ │  │ └────────┘ │
│ ┌────────┐ │  │ ┌────────┐ │
│ │Memory │ │  │ │Memory │ │
│ │64GB   │ │  │ │64GB   │ │
│ └────────┘ │  │ └────────┘ │
└────────────┘  └────────────┘
      │ QPI互联 │
      └──────────┘

本地访问延迟: ~50ns
跨NUMA访问延迟: ~100ns (2x慢)
```

### 1.2 NUMA的影响

**性能差异测试**：

```cpp
#include <numa.h>
#include <chrono>
#include <iostream>

void TestNUMAAccess() {
    const size_t size = 1024 * 1024 * 1024;  // 1GB

    // 在Node 0分配内存
    numa_set_preferred(0);
    void* mem_node0 = numa_alloc_local(size, 0);

    // 在Node 1分配内存
    numa_set_preferred(1);
    void* mem_node1 = numa_alloc_local(size, 1);

    // 从Node 0访问
    numa_set_preferred(0);
    auto start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < 10000; i++) {
        volatile float* ptr = (float*)mem_node0;
        float sum = 0;
        for (int j = 0; j < 1024; j++) {
            sum += ptr[j];
        }
    }
    auto local_time = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    // 从Node 0访问Node 1的内存
    start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < 10000; i++) {
        volatile float* ptr = (float*)mem_node1;
        float sum = 0;
        for (int j = 0; j < 1024; j++) {
            sum += ptr[j];
        }
    }
    auto remote_time = std::chrono::duration_cast<std::chrono::microseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    std::cout << "本地访问: " << local_time << " us\n";
    std::cout << "远程访问: " << remote_time << " us\n";
    std::cout << "性能损失: " << (double)remote_time / local_time << "x\n";

    numa_free(mem_node0, 0);
    numa_free(mem_node1, 1);
}
```

**预期结果**：
```
本地访问:  50,000 us
远程访问: 100,000 us
性能损失: 2.0x
```

## 二、NUMA感知的数据结构

### 2.1 NUMA本地化策略

**策略1: 数据分区**

```cpp
class NUMAPartitionedVectorSet {
private:
    struct NodePartition {
        void* data;
        size_t start_idx;
        size_t end_idx;
        int numa_node;
    };

    std::vector<NodePartition> partitions;

public:
    void Initialize(size_t total_vectors, size_t vector_size, int num_numa_nodes) {
        size_t vectors_per_node = (total_vectors + num_numa_nodes - 1) / num_numa_nodes;

        for (int node = 0; node < num_numa_nodes; node++) {
            partitions[node].numa_node = node;
            partitions[node].start_idx = node * vectors_per_node;
            partitions[node].end_idx = std::min((node + 1) * vectors_per_node,
                                               total_vectors);

            // 在本地NUMA节点分配内存
            numa_set_preferred(node);
            partitions[node].data = numa_alloc_local(
                vectors_per_node * vector_size,
                node
            );
        }
    }

    const float* GetVector(size_t idx) {
        // 找到对应的分区
        for (const auto& p : partitions) {
            if (idx >= p.start_idx && idx < p.end_idx) {
                size_t local_idx = idx - p.start_idx;
                return (float*)p.data + local_idx;
            }
        }
        return nullptr;
    }
};
```

### 2.2 NUMA本地化的队列

```cpp
template<typename T>
class NUMALocalQueue {
private:
    struct NodeQueue {
        std::vector<T> data;
        int numa_node;

        NodeQueue(int node) : numa_node(node) {
            numa_set_preferred(node);
            data.reserve(10000);
        }
    };

    std::vector<NodeQueue> queues;

public:
    NUMALocalQueue(int num_numa_nodes) {
        queues.reserve(num_numa_nodes);
        for (int i = 0; i < num_numa_nodes; i++) {
            queues.emplace_back(i);
        }
    }

    void Push(const T& item, int numa_node) {
        queues[numa_node].data.push_back(item);
    }

    T Pop(int numa_node) {
        auto& queue = queues[numa_node];
        if (queue.data.empty()) {
            return T();  // 或从其他节点steal
        }
        T item = queue.data.back();
        queue.data.pop_back();
        return item;
    }
};
```

## 三、SPTAG中的NUMA优化

### 3.1 线程NUMA绑定

**代码位置**: `AnnService/inc/Helper/ConcurrentSet.h` (推断)

```cpp
enum class NumaStrategy {
    LOCAL,    // 本地优先
    SCATTER,  // 分散到所有NUMA节点
    INTERLEAVE  // 交错分配
};

enum class OrderStrategy {
    ASC,      // 递增
    DESC,     // 递减
    RANDOM    // 随机
};

void SetThreadAffinity(int threadID, std::thread& thread,
                       NumaStrategy socketStrategy = NumaStrategy::LOCAL,
                       OrderStrategy idStrategy = OrderStrategy::ASC) {
    // 1. 获取CPU核心数
    int num_cores = std::thread::hardware_concurrency();

    // 2. 确定目标CPU核心
    int target_cpu;
    if (idStrategy == OrderStrategy::ASC) {
        target_cpu = threadID % num_cores;
    } else if (idStrategy == OrderStrategy::DESC) {
        target_cpu = num_cores - 1 - (threadID % num_cores);
    } else {  // RANDOM
        target_cpu = rand() % num_cores;
    }

    // 3. 设置CPU亲和性
    cpu_set_t cpuset;
    CPU_ZERO(&cpuset);
    CPU_SET(target_cpu, &cpuset);
    pthread_setaffinity_np(thread.native_handle(), sizeof(cpuset), &cpuset);

    // 4. 确定NUMA节点 (每个socket一个NUMA节点)
    int numa_node = target_cpu / (num_cores / 2);  // 假设2个socket
    numa_set_preferred(numa_node);

    // 5. 分配本地内存
    // (后续的内存分配会自动在本地NUMA节点)
}
```

### 3.2 NUMA感知的工作空间池

**代码位置**: `AnnService/inc/Core/Common/WorkSpacePool.h` (推断)

```cpp
template<typename T>
class NUMAWorkSpaceFactory : public IWorkSpaceFactory<T> {
private:
    struct NUMAWorkSpace {
        T workspace;
        int numa_node;
    };

    std::vector<NUMAWorkSpace> m_workSpaces;

public:
    NUMAWorkSpaceFactory(int num_numa_nodes, int workspaces_per_node) {
        int total_workspaces = num_numa_nodes * workspaces_per_node;

        for (int node = 0; node < num_numa_nodes; node++) {
            numa_set_preferred(node);

            for (int i = 0; i < workspaces_per_node; i++) {
                NUMAWorkSpace ws;
                ws.numa_node = node;
                // 初始化workspace
                ws.workspace.Initialize(/* ... */);

                m_workSpaces.push_back(ws);
            }
        }
    }

    T* GetWorkSpace() override {
        int current_node = numa_preferred();
        int thread_id = GetThreadID();

        // 返回本地NUMA节点的workspace
        int ws_idx = (thread_id / m_workSpaces.size()) * m_workSpaces.size() +
                     (thread_id % m_workSpaces.size());

        return &(m_workSpaces[ws_idx].workspace);
    }
};
```

### 3.3 NUMA感知的内存分配

```cpp
class NUMAAllocator {
private:
    struct NUMAPool {
        void* base;
        size_t size;
        int numa_node;
        size_t offset;
    };

    std::vector<NUMAPool> pools;

public:
    void Initialize(size_t pool_size_per_node, int num_numa_nodes) {
        for (int node = 0; node < num_numa_nodes; node++) {
            numa_set_preferred(node);

            void* ptr = numa_alloc_local(pool_size_per_node, node);

            pools[node].base = ptr;
            pools[node].size = pool_size_per_node;
            pools[node].numa_node = node;
            pools[node].offset = 0;
        }
    }

    void* Allocate(size_t size, int preferred_numa_node = -1) {
        if (preferred_numa_node == -1) {
            preferred_numa_node = numa_preferred();
        }

        NUMAPool& pool = pools[preferred_numa_node];

        // 检查是否有足够空间
        if (pool.offset + size > pool.size) {
            // 需要扩展或分配新池
            pool.offset = 0;
        }

        void* ptr = (char*)pool.base + pool.offset;
        pool.offset += size;

        return ptr;
    }

    void Free(void* ptr) {
        // NUMA内存通常不立即释放，而是回收到池中
        // 以便后续复用
    }
};
```

## 四、NUMA优化实战案例

### 4.1 案例：并行向量搜索优化

**问题**：多线程并行搜索时，所有线程共享同一块内存，导致跨NUMA访问

**优化前**：

```cpp
// 差的：所有线程共享同一块内存
class SharedMemorySearcher {
private:
    float* m_vectors;  // 在Node 0分配
    int m_num_vectors;
    int m_dim;

public:
    SharedMemorySearcher(int num_vectors, int dim)
        : m_num_vectors(num_vectors), m_dim(dim) {
        // 所有内存在Node 0分配
        numa_set_preferred(0);
        m_vectors = new float[num_vectors * dim];
    }

    void ParallelSearch(float* query, int* results, int k, int num_threads) {
        #pragma omp parallel for num_threads(num_threads)
        for (int i = 0; i < m_num_vectors; i++) {
            float dist = ComputeDistance(query, m_vectors + i * m_dim, m_dim);
            // ... 更新结果
        }
    }
};
```

**优化后**：

```cpp
// 好的：每个线程访问本地NUMA节点的内存
class NUMAOptimizedSearcher {
private:
    struct NodeVectors {
        float* vectors;
        int start_idx;
        int end_idx;
        int numa_node;
    };

    std::vector<NodeVectors> m_nodeVectors;

public:
    void Initialize(int total_vectors, int dim, int num_numa_nodes) {
        int vectors_per_node = (total_vectors + num_numa_nodes - 1) / num_numa_nodes;

        for (int node = 0; node < num_numa_nodes; node++) {
            numa_set_preferred(node);

            m_nodeVectors[node].numa_node = node;
            m_nodeVectors[node].start_idx = node * vectors_per_node;
            m_nodeVectors[node].end_idx = std::min((node + 1) * vectors_per_node,
                                                 total_vectors);

            // 在本地NUMA节点分配内存
            m_nodeVectors[node].vectors = (float*)numa_alloc_local(
                vectors_per_node * dim * sizeof(float),
                node
            );
        }
    }

    void ParallelSearch(float* query, int* results, int k, int num_threads) {
        std::vector<std::thread> threads;

        for (int t = 0; t < num_threads; t++) {
            threads.emplace_back([&, t, query, results, k]() {
                // 绑定到NUMA节点
                int numa_node = t % m_nodeVectors.size();
                numa_set_preferred(numa_node);

                // 处理本地节点的向量
                NodeVectors& nv = m_nodeVectors[numa_node];

                for (int i = nv.start_idx; i < nv.end_idx; i++) {
                    float dist = ComputeDistance(
                        query,
                        nv.vectors + (i - nv.start_idx) * m_dim,
                        m_dim
                    );
                    // ... 更新结果
                }
            });
        }

        for (auto& t : threads) {
            t.join();
        }
    }
};
```

### 4.2 案例：多级缓存的NUMA优化

```cpp
class NUMAOptimizedCache {
private:
    struct NodeCache {
        LRUCache lru_cache;
        int numa_node;
    };

    std::vector<NodeCache> m_nodeCaches;

public:
    void Get(SizeType key, void* value) {
        // 1. 确定数据的NUMA节点
        int numa_node = GetNUMANodeForKey(key);

        // 2. 访问本地缓存
        NodeCache& cache = m_nodeCaches[numa_node];

        // 确保在本地NUMA节点运行
        int current_node = numa_preferred();
        if (current_node != numa_node) {
            // 需要跨NUMA访问
            return RemoteGet(key, value);
        }

        return cache.lru_cache.get(key, value);
    }

private:
    int GetNUMANodeForKey(SizeType key) {
        // 基于key的哈希决定NUMA节点
        return key % m_nodeCaches.size();
    }

    ErrorCode RemoteGet(SizeType key, void* value) {
        // 从其他NUMA节点获取数据
        // 通常通过消息传递或共享内存
        return ErrorCode::Success;
    }
};
```

## 五、NUMA性能分析

### 5.1 NUMA性能测试

```cpp
#include <numa.h>
#include <benchmark/benchmark.h>

class NUMABenchmark {
public:
    static void BM_LocalAccess(benchmark::State& state) {
        numa_set_preferred(0);
        void* mem = numa_alloc_local(1024 * 1024, 0);

        for (auto _ : state) {
            // 本地访问
            volatile float* ptr = (float*)mem;
            float sum = 0;
            for (int i = 0; i < 1024; i++) {
                sum += ptr[i];
            }
            benchmark::DoNotOptimize(sum);
        }

        numa_free(mem, 0);
    }

    static void BM_RemoteAccess(benchmark::State& state) {
        numa_set_preferred(0);
        void* mem = numa_alloc_local(1024 * 1024, 1);

        // 从Node 0访问Node 1的内存
        for (auto _ : state) {
            volatile float* ptr = (float*)mem;
            float sum = 0;
            for (int i = 0; i < 1024; i++) {
                sum += ptr[i];
            }
            benchmark::DoNotOptimize(sum);
        }

        numa_free(mem, 1);
    }

    static void BM_InterleavedAccess(benchmark::State& state) {
        const size_t size = 1024 * 1024;

        // 交错分配在两个NUMA节点
        void* mem0 = numa_alloc_local(size / 2, 0);
        void* mem1 = numa_alloc_local(size / 2, 1);

        for (auto _ : state) {
            volatile float* ptr0 = (float*)mem0;
            volatile float* ptr1 = (float*)mem1;

            float sum = 0;
            for (int i = 0; i < 1024; i++) {
                sum += ptr0[i];   // Node 0
                sum += ptr1[i];   // Node 1 (跨NUMA)
            }
            benchmark::DoNotOptimize(sum);
        }

        numa_free(mem0, 0);
        numa_free(mem1, 1);
    }
};

BENCHMARK(BM_LocalAccess);
BENCHMARK(BM_RemoteAccess);
BENCHMARK(BM_InterleavedAccess);
BENCHMARK_MAIN();
```

### 5.2 NUMA监控

```cpp
class NUMAMonitor {
private:
    struct NUMAStats {
        uint64_t local_accesses;
        uint64_t remote_accesses;
        uint64_t local_bytes;
        uint64_t remote_bytes;
    };

    std::vector<NUMAStats> m_stats;

public:
    void RecordAccess(int numa_node, bool is_local, size_t bytes) {
        if (is_local) {
            m_stats[numa_node].local_accesses++;
            m_stats[numa_node].local_bytes += bytes;
        } else {
            m_stats[numa_node].remote_accesses++;
            m_stats[numa_node].remote_bytes += bytes;
        }
    }

    void PrintStats() {
        std::cout << "NUMA Statistics:\n";
        for (size_t node = 0; node < m_stats.size(); node++) {
            const auto& stat = m_stats[node];
            uint64_t total = stat.local_accesses + stat.remote_accesses;

            std::cout << "  Node " << node << ":\n";
            std::cout << "    Local accesses: " << stat.local_accesss << "\n";
            std::cout << "    Remote accesses: " << stat.remote_accesses << "\n";

            if (total > 0) {
                double locality = (double)stat.local_accesses / total;
                std::cout << "    Locality: " << (locality * 100) << "%\n";
            }

            std::cout << "    Local bytes: " << (stat.local_bytes >> 20) << " MB\n";
            std::cout << "    Remote bytes: " << (stat.remote_bytes >> 20) << " MB\n";
        }
    }
};
```

## 六、NUMA调试技巧

### 6.1 检查NUMA拓扑

```bash
# 查看NUMA拓扑结构
numactl --hardware

# 输出示例:
available: 2 nodes (0-1)
node 0 cpus: 0 1 2 3 4 5 6 7
node 1 cpus: 8 9 10 11 12 13 14 15
node 0 size: 66036144 MB
node 0 free: 65763388 MB
node 1 size: 66036144 MB
node 1 free: 65801672 MB
```

### 6.2 内存策略设置

```cpp
// 设置NUMA内存分配策略
void SetNUMAMemoryPolicy() {
    // 策略1: 本地优先
    numa_set_membind(NODEBIND);

    // 策略2: 交错分配
    // numa_set_interleave_mask(0x3);  // 在Node 0和1之间交错

    // 策略3: 手动绑定
    // 在分配时指定numa_node
}

// 示例：交错分配
void* AllocateInterleaved(size_t size) {
    // 在多个NUMA节点间交错分配
    return numa_alloc_interleaved(size);
}
```

### 6.3 常见陷阱

**陷阱1: false sharing跨NUMA**

```cpp
// 错误: 在Node 0分配的数据结构，被Node 1的线程访问
struct BadExample {
    std::atomic<int> counter;  // 可能在Node 0
};

void Thread1() {
    numa_set_preferred(0);
    BadExample* data = new BadExample();  // 在Node 0分配
    data->counter++;
}

void Thread2() {
    numa_set_preferred(1);
    data->counter++;  // 跨NUMA访问!
}

// 正确: 每个NUMA节点独立的数据结构
struct GoodExample {
    alignas(64) std::atomic<int> counter;
};

GoodExample* CreateLocalData() {
    int node = numa_preferred();
    numa_set_preferred(node);
    GoodExample* data = new GoodExample();
    return data;
}
```

**陷阱2: 忘略忘记恢复**

```cpp
void Process() {
    // 错误: 设置了preferred但没有恢复
    numa_set_preferred(1);

    DoSomeWork();

    // 后续代码仍然使用Node 1的内存！
    // 正确: 使用RAII模式
}

class NUMAGuard {
private:
    int m_saved_node;

public:
    NUMAGuard(int target_node) {
        m_saved_node = numa_preferred();
        numa_set_preferred(target_node);
    }

    ~NUMAGuard() {
        numa_set_preferred(m_saved_node);
    }
};

void Process() {
    NUMAGuard guard(1);  // 自动切换到Node 1
    DoSomeWork();
    // 自动恢复到原节点
}
```

## 七、实践练习

### 练习1: NUMA感知的向量搜索

```cpp
class NUMAVectorSearch {
public:
    void SearchParallel(float* query,
                      int num_vectors,
                      float* vectors,
                      int dim,
                      float* distances,
                      int num_threads) {
        // TODO: 实现NUMA优化的并行搜索
        // 提示:
        // 1. 将向量分区到不同NUMA节点
        // 2. 每个线程处理本地节点的向量
        // 3. 收集结果时注意跨NUMA通信
    }
};
```

### 练习2: NUMA感知的缓存

```cpp
class NUMAAwareCache {
public:
    struct CacheShard {
        LRUCache cache;
        int numa_node;
        std::mutex mutex;
    };

    std::vector<CacheShard> shards;

    void Initialize(int num_shards) {
        shards.reserve(num_shards);
        for (int s = 0; s < num_shards; s++) {
            shards[s].numa_node = s % 2;  // 假设2个NUMA节点
            numa_set_preferred(shards[s].numa_node);
            // 初始化缓存...
        }
    }

    bool Get(int key, std::string& value) {
        int shard_id = key % shards.size();
        CacheShard& shard = shards[shard_id];

        // 确保在本地NUMA节点
        int current_node = numa_preferred();
        if (current_node != shard.numa_node) {
            return RemoteGet(shard_id, key, value);
        }

        std::lock_guard<std::mutex> lock(shard.mutex);
        return shard.cache.get(key, value.data(), value.size());
    }
};
```

### 练习3: NUMA性能测试

```cpp
// 对比三种访问模式
void TestNUMAAccessPatterns() {
    const int NUM_ITERATIONS = 1000000;
    const size_t DATA_SIZE = 1024 * 1024;

    // 模式1: 本地访问
    auto local_time = TestAccessPattern(NUM_ITERATIONS, DATA_SIZE,
                                      AccessPattern::LOCAL_ONLY);

    // 模式2: 远程访问
    auto remote_time = TestAccessPattern(NUM_ITERATIONS, DATA_SIZE,
                                       AccessPattern::REMOTE_ONLY);

    // 模式3: 交错访问
    auto interleave_time = TestAccessPattern(NUM_ITERATIONS, DATA_SIZE,
                                            AccessPattern::INTERLEAVED);

    std::cout << "本地访问: " << local_time << " us\n";
    stdcout << "远程访问: " << remote_time << " us\n";
    std::cout << "交错访问: " << interleave_time << " us\n";
}
```

## 八、总结与最佳实践

### 关键要点

1. **本地访问是关键** - NUMA本地访问比远程访问快2倍
2. **数据分区** - 将数据均匀分配到各个NUMA节点
3. **线程绑定** - 将线程绑定到特定NUMA节点
4. **内存本地分配** - 使用numa_alloc_local
5. **监控调优** - 监控NUMA访问模式

### NUMA优化检查清单

```markdown
## NUMA优化检查清单

### 1. 检测NUMA拓扑
- [ ] 运行numactl --hardware确认拓扑
- [ ] 确认NUMA节点数和CPU分布

### 2. 线程绑定
- [ ] 设置CPU亲和性
- [ ] 绑定到特定NUMA节点
- [ ] 考虑hyperthreading

### 3. 内存分配
- [ ] 使用numa_alloc_local分配本地内存
- [ ] 数据均匀分布到各NUMA节点
- [ ] 大数据分片存储

### 4. 缓存优化
- [ ] 缓存分片到各NUMA节点
- [ ] 避免跨NUMA的锁竞争
- [ ] 使用本地锁

### 5. 监控验证
- [ ] 监控本地/远程访问比例
- [ ] 检查NUMA节点负载均衡
- [ ] 性能测试验证
```

### 进阶资源

- [Linux NUMA API](https://linux.die.net/man/7/set_mempolicy.html)
- [numactl man page](https://linux.die.net/man/2/numactl)
- [Intel NUMA Optimization Guide](https://www.intel.com/content/www/us/en/articles/articles/066868/hpc-numa-optimization.html)

---

**课程提醒**: NUMA优化是多核服务器的必备技能，掌握NUMA感知编程将让你的系统在多路CPU服务器上发挥最佳性能。

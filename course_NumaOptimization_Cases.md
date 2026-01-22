# NUMA优化实战案例集

## 案例概述

本文档提供NUMA(Non-Uniform Memory Access)优化的真实生产案例,展示如何在多路服务器上优化SPTAG性能。

---

## 案例1: 内存分配优化

### 场景描述

**问题症状**:
在双路服务器(2×Intel Xeon Gold 6248, 每节点384GB RAM)上部署SPTAG,性能远低于单路服务器。

**测试环境**:
```bash
# 查看NUMA拓扑
lscpu | grep NUMA

# 输出:
NUMA node(s):          2
NUMA node0 CPU(s):     0-47
NUMA node1 CPU(s):     48-95
NUMA node0 size:       384 GB
NUMA node1 size:       384 GB
```

**性能测试**:
```
单路服务器 (48核):  4500 QPS
双路服务器 (96核):  4900 QPS  (只有9%提升!)
```

### 根因分析

```bash
# 使用numastat查看内存访问分布
numastat

# 输出:
                           node0           node1
numa_hit               14238321        1208342
numa_miss                 234121        45238123  ← 大量跨节点访问!
numa_foreign              45238123         234121
interleave_hit              12345           12345
local_node               14238321        1208342
other_node                 234121        45238123  ← 问题所在!
```

**问题**: 内存分配在node0,但CPU运行在node1,导致跨节点内存访问,延迟增加3-5倍。

### 解决方案1: NUMA-aware内存分配

```cpp
#include <numa.h>

class NumaAwareAllocator {
public:
    NumaAwareAllocator() {
        if (numa_available() < 0) {
            std::cerr << "NUMA not available" << std::endl;
            return;
        }

        // 获取当前线程绑定的NUMA节点
        node_ = numa_preferred();
        std::cout << "Allocating on NUMA node: " << node_ << std::endl;
    }

    void* Allocate(size_t size) {
        // 在本地NUMA节点分配内存
        return numa_alloc_onnode(size, node_);
    }

    void Deallocate(void* ptr, size_t size) {
        numa_free(ptr, size);
    }

private:
    int node_ = 0;
};

// 使用示例
class VectorIndex {
public:
    void LoadIndex(const std::string& path) {
        NumaAwareAllocator allocator;

        // 读取索引大小
        size_t index_size = GetIndexSize(path);

        // 在本地NUMA节点分配内存
        void* index_data = allocator.Allocate(index_size);

        // 加载索引数据
        LoadIndexData(path, index_data);

        index_data_.reset(index_data, [index_size, &allocator](void* p) {
            allocator.Deallocate(p, index_size);
        });
    }

private:
    std::unique_ptr<void, std::function<void(void*)>> index_data_;
};
```

**性能提升**:
```
优化前: 4900 QPS
优化后: 8500 QPS
提升:   73%
```

### 解决方案2: 线程与内存绑定

```cpp
#include <pthread.h>
#include <numa.h>

class NumaBindHelper {
public:
    // 绑定当前线程到指定NUMA节点
    static void BindToNode(int node) {
        numa_set_preferred(node);

        // 获取该节点的CPU列表
        struct bitmask* cpumask = numa_allocate_cpumask();
        numa_node_to_cpus(node, cpumask);

        // 绑定到这些CPU
        pthread_t thread = pthread_self();
        pthread_setaffinity_np(thread, sizeof(cpu_set_t),
                              (cpu_set_t*)cpumask->maskp);

        numa_free_cpumask(cpumask);
    }

    // 创建NUMA本地线程
    static std::thread CreateThreadOnNode(
        int node,
        std::function<void()> func) {

        return std::thread([node, func]() {
            BindToNode(node);
            func();
        });
    }
};

// 使用示例
class MultiNodeSearchEngine {
public:
    void Initialize() {
        int num_nodes = numa_num_configured_nodes();

        for (int node = 0; node < num_nodes; ++node) {
            // 为每个NUMA节点创建工作线程
            workers_.emplace_back(
                NumaBindHelper::CreateThreadOnNode(node, [this, node]() {
                    WorkerLoop(node);
                })
            );
        }
    }

private:
    void WorkerLoop(int node) {
        // 这个线程运行在指定NUMA节点
        // 访问的数据也应该在该节点分配
        while (running_) {
            Task task = GetTask();
            ProcessTask(task, node);  // 使用本地内存
        }
    }

    std::vector<std::thread> workers_;
};
```

---

## 案例2: SPTAG多实例部署

### 场景描述

在双路服务器上部署SPTAG,充分利用NUMA架构。

### 部署架构

```bash
#!/bin/bash
# deploy_sptag_numa.sh

NODE0_CPUS="0-47"
NODE1_CPUS="48-95"
INDEX_DIR="/data/sptag_index"

# Node 0实例
numactl --cpunodebind=0 --membind=0 \
    ./sptag_server \
        --port=8001 \
        --index=$INDEX_DIR \
        --threads=48 \
        --log=sptag_node0.log &

# Node 1实例
numactl --cpunodebind=1 --membind=1 \
    ./sptag_server \
        --port=8002 \
        --index=$INDEX_DIR \
        --threads=48 \
        --log=sptag_node1.log &

echo "两个SPTAG实例已启动"
echo "Node 0: 端口8001, CPU 0-47"
echo "Node 1: 端口8002, CPU 48-95"

# 负载均衡配置
cat > /etc/nginx/conf.d/sptag.conf << 'EOF'
upstream sptag_backend {
    least_conn;
    server 127.0.0.1:8001;
    server 127.0.0.1:8002;
}

server {
    listen 80;
    location /search {
        proxy_pass http://sptag_backend;
    }
}
EOF
```

**性能对比**:
```
单实例(跨NUMA): 4900 QPS
双实例(本地NUMA):
  - Node 0: 4600 QPS
  - Node 1: 4500 QPS
  - 总计: 9100 QPS
提升: 86%
```

---

## 案例3: 交叉访问优化

### 场景描述

某些场景下无法完全避免跨NUMA节点访问,需要优化交叉访问性能。

### 优化策略1: 数据交错分配

```cpp
// 将数据交错分配到所有NUMA节点
void AllocateInterleaved(size_t size) {
    // 使用interleave模式
    void* ptr = numa_alloc_interleaved(size);

    // 访问模式: 交替访问不同节点
    // node 0: offset 0, 2, 4, ...
    // node 1: offset 1, 3, 5, ...

    // 这样每个CPU节点的访问相对均衡
}
```

**适用场景**:
- 数据被多个NUMA节点均匀访问
- 无法明确数据归属
- 追求访问公平性

**性能**:
```
本地访问: 100ns
interleave: 150ns  (比远程访问的200ns好)
完全远程: 200ns
```

### 优化策略2: 数据复制

```cpp
class ReplicatedIndex {
public:
    void Load(const std::string& path) {
        int num_nodes = numa_num_configured_nodes();

        for (int node = 0; node < num_nodes; ++node) {
            // 在每个NUMA节点复制一份索引
            void* local_ptr = numa_alloc_onnode(index_size_, node);

            // 绑定到该节点进行数据拷贝
            NumaBindHelper::BindToNode(node);
            memcpy(local_ptr, index_data, index_size_);

            replicas_.push_back(local_ptr);
        }
    }

    // 查询时使用本地副本
    float* GetLocalIndex() {
        int node = numa_preferred();
        return reinterpret_cast<float*>(replicas_[node]);
    }

private:
    std::vector<void*> replicas_;
    size_t index_size_;
};
```

**权衡**:
```
优势:
  ✓ 零远程访问
  ✓ 最高性能

劣势:
  ✗ 内存消耗翻倍
  ✗ 索引更新需要同步
```

---

## 案例4: 生产环境监控

### NUMA性能监控脚本

```bash
#!/bin/bash
# numa_monitor.sh

while true; do
    clear
    echo "=== NUMA性能监控 ==="
    echo ""

    # 1. NUMA内存统计
    echo "内存访问统计:"
    numastat | grep -E "node0|node1"
    echo ""

    # 2. 每个节点的CPU使用率
    echo "CPU使用率:"
    for node in 0 1; do
        cpu_usage=$(mpstat -P ALL 1 1 | awk "/Average:/ && \$2 ~ /^$node/ {print 100-\$12}")
        echo "  Node $node: $cpu_usage%"
    done
    echo ""

    # 3. 内存带宽
    echo "内存带宽 (MB/s):"
    numactl --hardware | grep "node.*size"
    echo ""

    # 4. 缓存命中率
    echo "缓存命中率:"
    for node in 0 1; do
        local=$(numastat | grep "local_node" | awk "{print \$$((node+2))}")
        other=$(numastat | grep "other_node" | awk "{print \$$((node+2))}")
        total=$((local + other))
        if [ $total -gt 0 ]; then
            hit_rate=$(echo "scale=1; $local * 100 / $total" | bc)
            echo "  Node $node: $hit_rate%"
        fi
    done
    echo ""

    sleep 5
done
```

### 性能剖析

```bash
# 使用perf分析NUMA效应
perf stat -e cycles,instructions,cache-references,cache-misses, \
            mem_loads,mem_stores,llc_load_misses, \
            node-load-misses,node-store-misses \
    ./sptag_benchmark

# 查看具体指令的NUMA行为
perf record -e mem_loads,mem_stores ./sptag_benchmark
perf report --stdio
```

---

## 案例5: 实战调优流程

### 调优步骤

```bash
#!/bin/bash
# numa_tuning_guide.sh

echo "=== NUMA调优指南 ==="
echo ""

# Step 1: 检查NUMA拓扑
echo "Step 1: NUMA拓扑分析"
lscpu | grep NUMA
numactl --hardware
echo ""

# Step 2: 基准测试
echo "Step 2: 运行基准测试"
echo "  测试场景1: 无NUMA绑定"
./sptag_benchmark --no-numa-bind
echo ""

echo "  测试场景2: CPU绑定"
numactl --cpunodebind=0 ./sptag_benchmark
echo ""

echo "  测试场景3: CPU+内存绑定"
numactl --cpunodebind=0 --membind=0 ./sptag_benchmark
echo ""

echo "  测试场景4: 交错分配"
numactl --interleave=all ./sptag_benchmark
echo ""

# Step 3: 分析结果
echo "Step 3: 性能对比"
echo "  查看日志,对比各场景的QPS和延迟"
echo ""

# Step 4: 长期监控
echo "Step 4: 部署监控"
echo "  启动持续监控: ./numa_monitor.sh"
echo ""
```

### 调优决策树

```
开始
  │
  ├─ 服务器是否为多路?
  │   ├─ 否 → 无需NUMA优化
  │   └─ 是 ↓
  │
  ├─ 工作集是否小于单节点内存?
  │   ├─ 是 → 使用--membind绑定到单节点
  │   └─ 否 ↓
  │
  ├─ 访问模式?
  │   ├─ 每个线程访问独立数据 → 分离实例+本地绑定
  │   ├─ 共享数据,均匀访问 → interleave模式
  │   └─ 热点数据 → 数据复制到各节点
  │
  └─ 监控验证
```

---

## C++ NUMA编程最佳实践

### 最佳实践1: RAII封装

```cpp
class NumaMemory {
public:
    NumaMemory(size_t size, int node)
        : size_(size), node_(node) {
        ptr_ = numa_alloc_onnode(size, node);
        if (!ptr_) {
            throw std::bad_alloc();
        }
    }

    ~NumaMemory() {
        if (ptr_) {
            numa_free(ptr_, size_);
        }
    }

    // 禁止拷贝
    NumaMemory(const NumaMemory&) = delete;
    NumaMemory& operator=(const NumaMemory&) = delete;

    // 允许移动
    NumaMemory(NumaMemory&& other) noexcept
        : ptr_(other.ptr_), size_(other.size_), node_(other.node_) {
        other.ptr_ = nullptr;
    }

    void* get() { return ptr_; }
    const void* get() const { return ptr_; }

private:
    void* ptr_;
    size_t size_;
    int node_;
};

// 使用
void ProcessData(size_t size) {
    int node = numa_preferred();
    NumaMemory mem(size, node);

    // 使用内存
    ProcessBuffer(mem.get(), size);
    // 自动释放
}
```

### 最佳实践2: 线程池封装

```cpp
template<typename Task>
class NumaAwareThreadPool {
public:
    NumaAwareThreadPool(int num_threads_per_node) {
        int num_nodes = numa_num_configured_nodes();

        for (int node = 0; node < num_nodes; ++node) {
            for (int t = 0; t < num_threads_per_node; ++t) {
                threads_.emplace_back(
                    NumaBindHelper::CreateThreadOnNode(node, [this]() {
                        WorkerLoop();
                    })
                );
            }
        }
    }

    void Submit(Task&& task) {
        std::lock_guard<std::mutex> lock(queue_mutex_);
        tasks_.push(std::forward<Task>(task));
        cv_.notify_one();
    }

    ~NumaAwareThreadPool() {
        running_ = false;
        cv_.notify_all();
        for (auto& t : threads_) {
            t.join();
        }
    }

private:
    void WorkerLoop() {
        while (running_) {
            std::unique_lock<std::mutex> lock(queue_mutex_);
            cv_.wait(lock, [this]() {
                return !tasks_.empty() || !running_;
            });

            if (!running_) break;

            Task task = std::move(tasks_.front());
            tasks_.pop();
            lock.unlock();

            task();  // 执行任务
        }
    }

    std::vector<std::thread> threads_;
    std::queue<Task> tasks_;
    std::mutex queue_mutex_;
    std::condition_variable cv_;
    std::atomic<bool> running_{true};
};
```

### 最佳实践3: 性能测试宏

```cpp
#define BENCHMARK_NUMA(title, code) \
    do { \
        auto start = std::chrono::high_resolution_clock::now(); \
        for (int i = 0; i < 10000; ++i) { \
            code; \
        } \
        auto end = std::chrono::high_resolution_clock::now(); \
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(end - start); \
        std::cout << title << ": " << duration.count() << "ms" << std::endl; \
    } while(0)

// 使用
void BenchmarkMemoryAccess() {
    const size_t size = 1024 * 1024 * 1024;  // 1GB

    BENCHMARK_NUMA("本地内存访问", {
        void* local = numa_alloc_onnode(size, 0);
        NumaBindHelper::BindToNode(0);
        ProcessData(local, size);
        numa_free(local, size);
    });

    BENCHMARK_NUMA("远程内存访问", {
        void* remote = numa_alloc_onnode(size, 1);
        NumaBindHelper::BindToNode(0);
        ProcessData(remote, size);  // CPU在node0,内存在node1
        numa_free(remote, size);
    });
}
```

---

## NUMA优化检查清单

### 架构设计 ✓
- [ ] 评估NUMA拓扑
- [ ] 设计数据分布策略
- [ ] 规划线程-内存亲和性
- [ ] 考虑数据复制策略

### 编码实现 ✓
- [ ] 使用NUMA-aware分配器
- [ ] 绑定线程到NUMA节点
- [ ] 最小化跨节点访问
- [ ] 实现数据局部性

### 测试验证 ✓
- [ ] 不同NUMA配置测试
- [ ] 压力测试验证扩展性
- [ ] 监控NUMA命中率
- [ ] 性能回归测试

### 生产部署 ✓
- [ ] 使用numactl启动进程
- [ ] 配置NUMA监控
- [ ] 设置告警阈值
- [ ] 准备降级方案

---

## 常见陷阱

### 陷阱1: 忽略NUMA效应

```cpp
// 错误: 在多路服务器上使用普通new/malloc
float* data = new float[size];  // 可能分配在任何节点

// 正确: 使用NUMA-aware分配
int node = numa_preferred();
float* data = (float*)numa_alloc_onnode(size * sizeof(float), node);
```

### 陷阱2: 频繁跨节点访问

```cpp
// 错误: 工作线程在node0,频繁访问node1的数据
void WorkerThread() {
    NumaBindHelper::BindToNode(0);
    while (true) {
        Process(remote_data_on_node1);  // 慢!
    }
}

// 正确: 数据和线程在同一节点
void WorkerThread() {
    NumaBindHelper::BindToNode(0);
    auto* local_data = GetLocalData();  // 获取node0的数据
    while (true) {
        Process(local_data);  // 快!
    }
}
```

### 陷阱3: 过度优化

```cpp
// 不要对所有小对象都使用NUMA分配
// 小对象的开销可能大于收益

// 阈值建议: > 1MB才考虑NUMA分配
const size_t NUMA_THRESHOLD = 1024 * 1024;

void* SmartAllocate(size_t size) {
    if (size >= NUMA_THRESHOLD) {
        int node = numa_preferred();
        return numa_alloc_onnode(size, node);
    } else {
        return malloc(size);  // 小对象用普通malloc
    }
}
```

---

## 性能数据参考

### 延迟对比

| 操作类型 | 本地访问 | 远程访问 | 交错 | 性能损失 |
|---------|---------|---------|------|---------|
| 顺序读 | 100ns | 200ns | 150ns | 2x |
| 顺序写 | 100ns | 200ns | 150ns | 2x |
| 随机读 | 150ns | 300ns | 200ns | 2x |
| 随机写 | 150ns | 300ns | 200ns | 2x |

### 带宽对比

| 配置 | 峰值带宽 | 实测带宽 | 效率 |
|------|---------|---------|------|
| 单节点 | 80 GB/s | 75 GB/s | 94% |
| 双节点本地 | 160 GB/s | 150 GB/s | 94% |
| 双节点远程 | 160 GB/s | 80 GB/s | 50% |
| 交错访问 | 160 GB/s | 120 GB/s | 75% |

---

**教师寄语**: NUMA优化是多路服务器性能的关键。理解NUMA架构,设计合理的内存分布策略,能让你的应用性能翻倍。记住:**数据局部性**是高性能的核心原则!

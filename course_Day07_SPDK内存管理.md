# Day 7: SPDK内存管理与Buffer池优化

## 课程目标

通过今天的学习，你将掌握：
1. SPDK内存池的设计原理
2. Buffer复用策略
3. DMA内存管理
4. 内存对齐与性能优化

## 一、SPDK内存管理基础

### 1.1 为什么需要特殊的内存管理？

**标准malloc的问题**：

```cpp
// 标准分配
void* buffer = malloc(size);

// 问题：
// 1. 物理地址可能不连续
// 2. 不支持DMA操作
// 3. 可能跨越hugepage边界
// 4. 频繁分配/释放造成碎片
```

**SPDK内存管理的优势**：

```
SPDK内存池：
┌─────────────────────────────────────┐
│  固定大小对象的池化分配              │
│  - 预分配hugepages                  │
│  - DMA直接访问                      │
│  - 无碎片                           │
│  - 快速分配/释放                    │
└─────────────────────────────────────┘
```

### 1.2 DMA内存分配

**代码示例**：

```cpp
// 分配DMA内存
void* buffer = spdk_dma_zmalloc(size, alignment, NULL);
if (!buffer) {
    // 分配失败
    return -ENOMEM;
}

// DMA内存特点：
// 1. 物理连续
// 2. 虚拟地址映射到物理地址
// 3. 可用于DMA操作
// 4. 对齐到指定边界

// 释放
spdk_free(buffer);
```

**对齐要求**：

```cpp
// NVMe要求
#define SPDK_BDEV_LARGE_BUF_MAX_SIZE  (1 << 20)  // 1MB
#define SPDK_BDEV_BUF_ALIGNMENT       (512)      // 扇区对齐

// 分配对齐的buffer
void* buffer = spdk_dma_zmalloc(SPKD_BDEV_LARGE_BUF_MAX_SIZE,
                                SPDK_BDEV_BUF_ALIGNMENT,
                                NULL);
```

## 二、Buffer池设计

### 2.1 SPTAG中的Buffer管理

**代码位置**: `AnnService/inc/Helper/DiskIO.h:70-118`

```cpp
template<typename T>
class PageBuffer {
private:
    std::shared_ptr<T> m_pageBuffer;
    std::size_t m_pageBufferSize;
    std::size_t m_availableSize;

public:
    void ReservePageBuffer(std::size_t p_size) {
        if (m_pageBufferSize < p_size) {
            m_pageBufferSize = p_size;
#ifdef SPDK
            // SPDK: 使用DMA内存
            m_pageBuffer.reset(
                static_cast<T*>(spdk_dma_zmalloc(
                    sizeof(T) * m_pageBufferSize,
                    PageSize,
                    NULL)),
                [=](T* ptr) { spdk_free(ptr); });
#else
            // 标准Direct I/O: 对齐分配
            m_pageBuffer.reset(
                static_cast<T*>(BLOCK_ALLOC(
                    sizeof(T) * m_pageBufferSize,
                    PageSize)),
                [=](T* ptr) { BLOCK_FREE(ptr, PageSize); });
#endif
        }
    }

    T* GetBuffer() {
        return m_pageBuffer.get();
    }
};
```

### 2.2 Buffer复用策略

**问题场景**：
```
频繁分配/释放的开销：
每次分配：查找、切分、记录
每次释放：合并、维护元数据

目标：复用已分配的buffer
```

**复用池设计**：

```cpp
template<typename T>
class BufferPool {
private:
    struct BufferSlot {
        T* buffer;
        size_t size;
        bool in_use;
    };

    std::vector<BufferSlot> m_slots;
    std::mutex m_mutex;

public:
    T* Allocate(size_t size) {
        std::lock_guard<std::mutex> lock(m_mutex);

        // 1. 查找空闲的合适slot
        for (auto& slot : m_slots) {
            if (!slot.in_use && slot.size >= size) {
                slot.in_use = true;
                return slot.buffer;
            }
        }

        // 2. 分配新的slot
        BufferSlot slot;
        slot.buffer = spdk_dma_zmalloc(size, PageSize, NULL);
        slot.size = size;
        slot.in_use = true;
        m_slots.push_back(slot);
        return slot.buffer;
    }

    void Free(T* buffer) {
        std::lock_guard<std::mutex> lock(m_mutex);

        for (auto& slot : m_slots) {
            if (slot.buffer == buffer) {
                slot.in_use = false;
                return;
            }
        }
    }
};
```

### 2.3 分级Buffer管理

**代码位置**: `AnnService/inc/Core/SPANN/IExtraSearcher.h:174-244`

```cpp
struct ExtraWorkSpace {
    std::vector<Helper::PageBuffer<std::uint8_t>> m_pageBuffers;

    void Clear(int p_internalResultNum,
               int p_maxPages,
               bool p_blockIO,
               bool enableDataCompression) {
        if (p_internalResultNum > m_pageBuffers.size() ||
            p_maxPages > m_pageBuffers[0].GetPageSize()) {

            m_pageBuffers.resize(p_internalResultNum);
            for (int pi = 0; pi < p_internalResultNum; pi++) {
                m_pageBuffers[pi].ReservePageBuffer(p_maxPages);

                // 预分配IO请求结构
                if (p_blockIO) {
                    int numPages = (p_maxPages >> PageSizeEx);
                    for (int pg = 0; pg < numPages; pg++) {
                        auto& req = m_diskRequests[pi * numPages + pg];
                        req.m_buffer = (char*)(
                            m_pageBuffers[pi].GetBuffer() +
                            ((std::uint64_t)pg << PageSizeEx)
                        );
                    }
                }
            }
        }
    }
};
```

## 三、内存对齐优化

### 3.1 对齐的重要性

**对齐与性能**：

```
未对齐访问：
[━━━━━━━━━━━━━━]
      └─ 跨cache line → 2次内存访问

对齐访问：
[━━━━━━━━━━━━━━]
└─ 对齐到cache line → 1次内存访问
```

**代码示例**：

```cpp
// 好的对齐分配
alignas(64) float data[1024];  // 对齐到cache line (64字节)

// 或使用SPDK
float* data = (float*)spdk_dma_zmalloc(
    1024 * sizeof(float),
    64,  // 对齐到64字节
    NULL
);
```

### 3.2 PageBuffer的对齐保证

**代码位置**: `AnnService/inc/Helper/DiskIO.h:79-90`

```cpp
void ReservePageBuffer(std::size_t p_size) {
    if (m_pageBufferSize < p_size) {
        m_pageBufferSize = p_size;
#ifdef SPDK
        m_pageBuffer.reset(
            static_cast<T*>(spdk_dma_zmalloc(
                sizeof(T) * m_pageBufferSize,
                PageSize,  // 对齐到页边界(4KB)
                NULL)),
            [=](T* ptr) { spdk_free(ptr); });
#else
        m_pageBuffer.reset(
            static_cast<T*>(BLOCK_ALLOC(
                sizeof(T) * m_pageBufferSize,
                PageSize)),
            [=](T* ptr) { BLOCK_FREE(ptr, PageSize); });
#endif
    }
}
```

### 3.3 结构体对齐

**示例**：

```cpp
// 差的设计：缓存行分裂
struct Bad {
    int id;        // 4字节
    char padding[60];
    float value;   // 跨越到下一个cache line
};  // 总共68字节，跨越2个cache line

// 好的设计：对齐
struct alignas(64) Good {
    int id;
    char padding1[60];
    float value;
    char padding2[60];
};  // 正好64字节，1个cache line
```

## 四、Zero-Copy技术

### 4.1 什么是Zero-Copy？

**传统拷贝**：

```
[SSD] → [内核缓冲] → [用户缓冲] → [应用程序]
        拷贝1         拷贝2
```

**Zero-Copy**：

```
[SSD] → [用户缓冲] → [应用程序]
        DMA直接传输
```

### 4.2 SPTAG中的Zero-Copy

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:613-645`

```cpp
ErrorCode MultiGet(const std::vector<SizeType>& keys,
                  std::vector<Helper::PageBuffer<std::uint8_t>>& values,
                  const std::chrono::microseconds &timeout,
                  std::vector<Helper::AsyncReadRequest>* reqs) override {
    std::vector<AddressType*> blocks;

    // 1. 准备buffer
    for (SizeType key : keys) {
        AddressType* addr = (AddressType*)(At(key));
        if (m_pShardedLRUCache && ((uintptr_t)addr) != 0xffffffffffffffff) {
            int size = (int)(addr[0]);
            values[i].ReservePageBuffer(size);  // 直接读入目标buffer
            blocks.push_back(addr);
        }
    }

    // 2. 批量读取（直接读入用户buffer）
    auto result = m_pBlockController.ReadBlocks(blocks, values, timeout, reqs);
    return result ? ErrorCode::Success : ErrorCode::Fail;
}
```

**ReadBlocks实现**（推断）：

```cpp
bool ReadBlocks(const std::vector<AddressType*>& blocks,
                std::vector<Helper::PageBuffer<std::uint8_t>>& values,
                const std::chrono::microseconds& timeout,
                std::vector<Helper::AsyncReadRequest>* reqs) {
    // 准备请求
    for (size_t i = 0; i < blocks.size(); i++) {
        auto& req = (*reqs)[i];
        req.m_offset = blocks[i][1] * PageSize;
        req.m_buffer = (char*)values[i].GetBuffer();  // 直接写入用户buffer
        req.m_readSize = values[i].GetPageSize();
    }

    // 提交批量读取
    m_fileIO->BatchReadFile(reqs->data(), reqs->size(), timeout);
}
```

## 五、NUMA感知的内存分配

### 5.1 NUMA架构

```
┌────────────────┐         ┌────────────────┐
│   Node 0       │         │   Node 1       │
│  ┌──────────┐  │         │  ┌──────────┐  │
│  │ CPU 0-7  │  │         │  │ CPU 8-15 │  │
│  └──────────┘  │         │  └──────────┘  │
│  ┌──────────┐  │         │  ┌──────────┐  │
│  │ Memory   │  │         │  │ Memory   │  │
│  │ 64GB     │  │         │  │ 64GB     │  │
│  └──────────┘  │         │  └──────────┘  │
└────────┬───────┘         └────────┬─────────┘
         │                          │
         └──────────QPI────────────┘

跨NUMA访问延迟高（~100ns vs ~50ns）
```

### 5.2 NUMA感知分配

**代码位置**: `AnnService/inc/Helper/ConcurrentSet.h` (推断)

```cpp
enum class NumaStrategy {
    LOCAL,    // 本地分配
    SCATTER,  // 分散分配
    INTERLEAVE // 交错分配
};

void SetThreadAffinity(int threadID, std::thread& thread,
                       NumaStrategy socketStrategy = NumaStrategy::LOCAL,
                       OrderStrategy idStrategy = OrderStrategy::ASC) {
    // 1. 确定目标NUMA节点
    int numa_node = (socketStrategy == NumaStrategy::LOCAL) ?
                     threadID / 8 :  // 假设每节点8个核心
                     threadID % 2;   // 分散到不同节点

    // 2. 设置CPU亲和性
    cpu_set_t cpuset;
    CPU_ZERO(&cpuset);
    CPU_SET(threadID % std::thread::hardware_concurrency(), &cpuset);
    pthread_setaffinity_np(thread.native_handle(), sizeof(cpuset), &cpuset);

    // 3. 绑定NUMA节点
    numa_set_preferred(numa_node);
}
```

**NUMA感知的内存分配**：

```cpp
void* AllocateNumaAware(size_t size, int numa_node) {
#ifdef NUMA
    // 在指定NUMA节点分配
    void* ptr = numa_alloc_onnode(size, numa_node);

    // 或者使用本地分配策略
    numa_set_preferred(numa_node);
    ptr = spdk_dma_zmalloc(size, PageSize, NULL);

    return ptr;
#else
    return spdk_dma_zmalloc(size, PageSize, NULL);
#endif
}
```

## 六、实践练习

### 练习1：实现BufferPool

**任务**：实现一个线程安全的BufferPool

```cpp
template<typename T>
class BufferPool {
private:
    struct Buffer {
        T* data;
        size_t size;
        std::atomic<bool> in_use;
    };

    std::vector<Buffer> m_buffers;
    std::mutex m_expand_mutex;

public:
    // TODO: 实现Allocate方法
    T* Allocate(size_t min_size);

    // TODO: 实现Free方法
    void Free(T* ptr);

    // TODO: 实现扩容逻辑
    void Expand(size_t additional_buffers);
};
```

### 练习2：测试对齐性能

**任务**：对比对齐和未对齐访问的性能

```cpp
void BenchmarkAlignment() {
    const int N = 1024 * 1024;

    // 未对齐
    float* unaligned = new float[N];
    auto t1 = MeasureAccessTime(unaligned, N);

    // 对齐
    float* aligned = (float*)spdk_dma_zmalloc(
        N * sizeof(float), 64, NULL);
    auto t2 = MeasureAccessTime(aligned, N);

    std::cout << "Unaligned: " << t1 << " ns\n";
    std::cout << "Aligned:   " << t2 << " ns\n";
    std::cout << "Speedup:   " << (double)t1 / t2 << "x\n";
}
```

### 练习3：NUMA性能测试

**任务**：测试本地和远程NUMA访问的性能差异

```cpp
void BenchmarkNUMA() {
    const size_t size = 1024 * 1024 * 1024;  // 1GB

    // Node 0分配
    void* mem_node0 = numa_alloc_onnode(size, 0);

    // Node 1分配
    void* mem_node1 = numa_alloc_onnode(size, 1);

    // 从Node 0访问本地内存
    BindToNumaNode(0);
    auto local_time = MeasureReadWriteTime(mem_node0, size);

    // 从Node 0访问远程内存(Node 1)
    auto remote_time = MeasureReadWriteTime(mem_node1, size);

    std::cout << "Local:  " << local_time << " ns\n";
    std::cout << "Remote: " << remote_time << " ns\n";
    std::cout << "Ratio:  " << (double)remote_time / local_time << "x\n";
}
```

## 七、总结与思考

### 关键要点

1. **DMA内存**是高性能IO的基础
2. **Buffer复用**减少分配开销
3. **内存对齐**对性能至关重要
4. **NUMA感知**减少远程访问

### 思考题

1. 为什么SPDK需要hugepages？
   - 提示：TLB、物理连续性

2. BufferPool的大小如何选择？
   - 提示：内存占用 vs 复用率

3. Zero-Copy是否总是最优？
   - 提示：数据局部性

### 明天预告

明天我们将深入探讨：
- **压缩算法与SPANN的结合**
- **Delta编码的应用**
- **PQ/OPQ量化技术**
- **数据压缩比与性能的平衡**

## 扩展阅读

- [Linux NUMA API](https://man7.org/linux/man-pages/man2/mbind.2.html)
- [Cache Coherency](https://en.wikipedia.org/wiki/Cache_coherency)
- SPTAG Buffer管理：`AnnService/inc/Helper/DiskIO.h`

---

**课程提醒**：内存管理是高性能系统的核心，理解DMA、对齐和NUMA将对你的整个系统设计思维产生深远影响。

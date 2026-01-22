# 内存分配器深度解析 - 高性能内存管理

## 课程目标

通过本课程，你将：
1. 理解通用内存分配器的问题
2. 掌握Arena分配器的设计
3. 学习SPDK的内存管理机制
4. 实战：实现高性能内存分配器

## 一、通用分配器的问题

### 1.1 malloc的性能问题

**时间复杂度**：

```cpp
// 标准malloc的复杂性
void* ptr = malloc(size);

// 内部开销:
// 1. 查找合适的空闲块 (O(n) 或 O(log n))
// 2. 分割块 (可能)
// 3. 更新元数据
// 4. 处理合并

// 问题:
// - 锁竞争 (global lock)
// - 碎片化
// - 缓存行污染
// - 元数据开销
```

**性能测试**：

```cpp
#include <benchmark/benchmark.h>

static void BM_MallocFree(benchmark::State& state) {
    const size_t size = 1024;

    for (auto _ : state) {
        void* ptr = malloc(size);
        benchmark::DoNotOptimize(ptr);
        free(ptr);
    }
}

static void BM_MallocThreaded(benchmark::State& state) {
    const size_t size = 1024;
    const int num_threads = std::thread::hardware_concurrency();

    std::vector<std::thread> threads;
    for (int t = 0; t < num_threads; t++) {
        threads.emplace_back([&]() {
            for (int i = 0; i < 10000; i++) {
                void* ptr = malloc(size);
                free(ptr);
            }
        });
    }

    for (auto& t : threads) {
        t.join();
    }
}

BENCHMARK(BM_MallocFree);
BENCHMARK(BM_MallocThreaded);
BENCHMARK_MAIN();
```

**预期结果**：
```
单线程: 50 ns/op
多线程: 2000 ns/op (40x慢!)

原因: glibc的malloc有global lock
```

### 1.2 内存碎片

```cpp
// 碎片化示例
void FragmentationTest() {
    // 分配不同大小的块
    void* p1 = malloc(16);
    void* p2 = malloc(32);
    void* p3 = malloc(64);

    free(p2);  // 留下空洞

    // 现在无法分配48字节，虽然总空间足够
    void* p4 = malloc(48);  // 需要新分配!
}
```

## 二、Arena分配器

### 2.1 Arena分配器原理

```
Arena分配器:
┌─────────────────────────────────────────┐
│  Arena (大块连续内存)                   │
│                                          │
│  ┌────┐ ┌────┐ ┌────┐ ┌────┐         │
│  │Blk1│ │Blk2│ │Blk3│ │Blk4│         │
│  └────┘ └────┘ └────┘ └────┘         │
│                                          │
│  分配: 移动指针 (O(1))                │
│  释放: 空闲列表 (O(1))               │
│  扩展: 新增Arena (很少)                │
└─────────────────────────────────────────┘
```

### 2.2 SPTAG中的Arena分配器

**代码位置**: `AnnService/inc/Core/Common/Dataset.h` (推断)

```cpp
template<typename T>
class Dataset {
private:
    T* m_data;           // 连续内存
    SizeType m_count;     // 元素数量
    SizeType m_capacity;   // 容量
    SizeType m_reserved;    // 预留空间

public:
    bool AddBatch(SizeType p_num) {
        // 检查是否需要扩展
        if (m_count + p_num > m_capacity) {
            SizeType new_capacity = m_capacity * 2;
            T* new_data = (T*)realloc(m_data,
                                     new_capacity * sizeof(T));
            if (!new_data) return false;

            m_data = new_data;
            m_capacity = new_capacity;
        }

        m_count += p_num;
        return true;
    }

    T* operator[](SizeType idx) {
        return m_data + idx;
    }

    // O(1) 访问，无碎片
    // 缓存友好（连续内存）
};
```

### 2.3 固定大小对象的Arena

```cpp
template<typename T, size_t BatchSize = 1024>
class FixedArena {
private:
    struct Batch {
        T objects[BatchSize];
        std::atomic<uint32_t> next_free{0};
        Batch* next_batch;
    };

    Batch* m_head;
    std::vector<std::unique_ptr<Batch>> m_batches;

public:
    FixedArena() {
        // 初始化第一个batch
        m_head = new Batch();
        m_batches.emplace_back(m_head);
    }

    T* Allocate() {
        Batch* batch = m_head;

        // 查找有空间的batch
        while (batch) {
            uint32_t idx = batch->next_free.fetch_add(1, std::memory_order_relaxed);
            if (idx < BatchSize) {
                return &batch->objects[idx];
            }
            batch = batch->next_batch;
        }

        // 需要分配新batch
        Batch* new_batch = new Batch();
        m_head->next_batch = new_batch;
        m_batches.emplace_back(new_batch);
        m_head = new_batch;

        return &m_head->objects[0];
    }

    // 批量释放（如果需要）
    void Reset() {
        for (auto& batch : m_batches) {
            batch->next_free = 0;
        }
        m_head = m_batches.front().get();
    }
};
```

## 三、SPDK内存管理

### 3.1 SPDK的hugepage内存

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h` (推断)

```cpp
class SPDKMemoryPool {
private:
    struct SPDKBuffer {
        void* ptr;           // spdk_dma_zmalloc分配
        size_t size;
        size_t alignment;
        bool in_use;
    };

    std::vector<SPDKBuffer> m_buffers;
    std::mutex m_mutex;

public:
    void Initialize(size_t buffer_size, size_t alignment, int num_buffers) {
        m_buffers.reserve(num_buffers);

        for (int i = 0; i < num_buffers; i++) {
            // SPDK分配hugepage内存
            void* ptr = spdk_dma_zmalloc(buffer_size, alignment, NULL);
            if (!ptr) {
                throw std::bad_alloc();
            }

            m_buffers.push_back({ptr, buffer_size, alignment, false});
        }
    }

    void* Allocate(size_t size, size_t alignment) {
        std::lock_guard<std::mutex> lock(m_mutex);

        // 查找合适的buffer
        for (auto& buf : m_buffers) {
            if (!buf.in_use && buf.size >= size && buf.alignment >= alignment) {
                buf.in_use = true;
                return buf.ptr;
            }
        }

        // 没找到可用的buffer，需要分配新的
        void* ptr = spdk_dma_zmalloc(size, alignment, NULL);
        m_buffers.push_back({ptr, size, alignment, true});
        return ptr;
    }

    void Free(void* ptr) {
        // SPDK内存通常不释放，而是标记为可用
        // 实际释放在析构时进行
        for (auto& buf : m_buffers) {
            if (buf.ptr == ptr) {
                buf.in_use = false;
                return;
            }
        }
    }

    ~SPDKMemoryPool() {
        for (auto& buf : m_buffers) {
            spdk_free(buf.ptr);
        }
    }
};
```

### 3.2 spdk_dma_zmalloc详解

```cpp
// spdk_dma_zmalloc的实现原理
void* spdk_dma_zmalloc(size_t size, size_t alignment, int socket_id) {
    // 1. 检查对齐要求
    if (alignment == 0) alignment = 16;  // 默认16字节对齐
    if ((alignment & (alignment - 1)) != 0) {
        // 必须是2的幂次
        return nullptr;
    }

    // 2. 从hugepage pool分配
    void* ptr = mmap_hugepage(size, alignment);
    if (!ptr) {
        // 尝试从系统分配
        ptr = mmap(size, alignment);
    }

    // 3. 记录分配信息（用于调试）
    // spdk_log_debug(SPMEM_MALLOC, ptr, size, alignment);

    return ptr;
}
```

## 四、线程本地存储 (TLS)

### 4.1 Thread Local Storage原理

```cpp
// 传统全局变量
int global_counter = 0;

void ThreadFunction() {
    global_counter++;  // 多线程访问需要锁
}

// TLS (线程本地存储)
thread_local int tls_counter = 0;

void ThreadFunction() {
    tls_counter++;  // 每个线程独立，无需锁
}
```

### 4.2 SPTAG中的TLS使用

**代码位置**: `AnnService/inc/Core/Common/WorkSpacePool.h` (推断)

```cpp
template<typename T>
class ThreadLocalWorkSpaceFactory : public IWorkSpaceFactory<T> {
private:
    // 每个线程一个workspace
    struct ThreadLocalData {
        std::unique_ptr<T> workspace;
        int thread_id;
    };

    std::vector<ThreadLocalData> m_thread_local_data;

public:
    ThreadLocalWorkSpaceFactory() {
        int num_threads = std::thread::hardware_concurrency();
        m_thread_local_data.resize(num_threads);
    }

    T* GetWorkSpace() override {
        int thread_id = GetThreadID();

        if (thread_id >= m_thread_local_data.size()) {
            m_thread_local_data.resize(thread_id + 1);
            m_thread_local_data[thread_id].thread_id = thread_id;
            m_thread_local_data[thread_id].workspace.reset(new T());
        }

        return m_thread_local_data[thread_id].workspace.get();
    }

    int GetThreadID() {
        return std::hash<std::thread::id>()(std::this_thread::get_id());
    }
};
```

## 五、对象池模式

### 5.1 通用对象池

```cpp
template<typename T>
class ObjectPool {
private:
    std::queue<std::unique_ptr<T>> m_free_objects;
    std::mutex m_mutex;
    std::atomic<size_t> m_total_allocations{0};
    std::atomic<size_t> m_total_frees{0};
    size_t m_max_size;

public:
    ObjectPool(size_t max_size = 1024) : m_max_size(max_size) {}

    std::unique_ptr<T> Acquire() {
        std::lock_guard<std::mutex> lock(m_mutex);

        if (!m_free_objects.empty()) {
            auto obj = std::move(m_free_objects.front());
            m_free_objects.pop();
            return obj;
        }

        // Pool为空，创建新对象
        m_total_allocations.fetch_add(1);
        return std::make_unique<T>();
    }

    void Release(std::unique_ptr<T> obj) {
        if (!obj) return;

        m_total_frees.fetch_add(1);

        std::lock_guard<std::mutex> lock(m_mutex);

        if (m_free_objects.size() < m_max_size) {
            m_free_objects.push(std::move(obj));
        } else {
            // Pool满，丢弃对象
            obj.reset();
        }
    }

    size_t GetTotalAllocations() const {
        return m_total_allocations.load(std::memory_order_relaxed);
    }

    size_t GetTotalFrees() const {
        return m_total_frees.load(std::memory_order_relaxed);
    }

    size_t GetPoolSize() const {
        std::lock_guard<std::mutex> lock(m_mutex);
        return m_free_objects.size();
    }

    size_t GetReuseRate() const {
        size_t total = GetTotalAllocations();
        if (total == 0) return 0;
        return 1.0 - (double)GetTotalFrees() / total;
    }
};
```

### 5.2 SPTAG中的BufferPool

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:448-458` (推断)

```cpp
template<typename T>
class BufferPool {
private:
    struct BufferSlot {
        T* data;
        size_t size;
        bool in_use;
        std::atomic<uint64_t> alloc_count;
        std::atomic<uint64_t> free_count;
    };

    std::vector<BufferSlot> m_slots;
    size_t m_buffer_size;
    int m_num_buffers;

public:
    BufferPool(size_t buffer_size, int num_buffers)
        : m_buffer_size(buffer_size), m_num_buffers(num_buffers) {

        // 预分配所有buffers
        for (int i = 0; i < num_buffers; i++) {
            m_slots[i].data = (T*)spdk_dma_zmalloc(
                buffer_size,
                PageSize,  // 4KB对齐
                NULL
            );
            m_slots[i].size = buffer_size;
            m_slots[i].in_use = false;
            m_slots[i].alloc_count = 0;
            m_slots[i].free_count = 0;
        }
    }

    T* AllocateBuffer() {
        // 策略1: 使用alloc_count最少的buffer
        size_t min_alloc = SIZE_MAX;
        int target_slot = -1;

        for (int i = 0; i < m_num_buffers; i++) {
            if (!m_slots[i].in_use) {
                if (m_slots[i].alloc_count.load() < min_alloc) {
                    min_alloc = m_slots[i].alloc_count.load();
                    target_slot = i;
                }
            }
        }

        if (target_slot != -1) {
            m_slots[target_slot].in_use = true;
            m_slots[target_slot].alloc_count.fetch_add(1);
            return m_slots[target_slot].data;
        }

        // 所有buffer都在使用，需要等待或分配新的
        return AllocateNewBuffer();
    }

    void FreeBuffer(T* buffer) {
        // 找到对应的slot
        for (int i = 0; i < m_num_buffers; i++) {
            if (m_slots[i].data == buffer) {
                m_slots[i].in_use = false;
                m_slots[i].free_count.fetch_add(1);
                return;
            }
        }
    }

    void PrintStats() {
        for (int i = 0; i < m_num_buffers; i++) {
            auto& slot = m_slots[i];
            std::cout << "Slot " << i << ":\n";
            std::cout << "  In use: " << slot.in_use << "\n";
            std::cout << "  Alloc count: " << slot.alloc_count << "\n";
            std::cout << "  Free count: " << slot.free_count << "\n";
        }
    }
};
```

## 六、内存泄漏检测

### 6.1 Valgrind使用

```bash
# 编译debug版本
mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Debug ..
make

# 使用Valgrind检测内存泄漏
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --track-origins=yes \
         ./Release/SPTAGTest

# 使用AddressSanitizer
cmake -DUSE_ASAN=ON ..
make
./Release/SPTAGTest
```

### 6.2 自定义内存跟踪

```cpp
class MemoryTracker {
private:
    struct Allocation {
        void* ptr;
        size_t size;
        const char* file;
        int line;
        std::chrono::system_clock::time_point timestamp;
    };

    std::unordered_map<void*, Allocation> m_allocations;
    std::mutex m_mutex;

public:
    void TrackAllocation(void* ptr, size_t size,
                         const char* file, int line) {
        std::lock_guard<std::mutex> lock(m_mutex);

        Allocation alloc;
        alloc.ptr = ptr;
        alloc.size = size;
        alloc.file = file;
        alloc.line = line;
        alloc.timestamp = std::chrono::system_clock::now();

        m_allocations[ptr] = alloc;
    }

    void TrackDeallocation(void* ptr) {
        std::lock_guard<std::mutex> lock(m_mutex);

        auto it = m_allocations.find(ptr);
        if (it != m_allocations.end()) {
            m_allocations.erase(it);
        }
    }

    void DumpLeaks() {
        std::cout << "Memory Leaks Detected:\n";

        for (const auto& kv : m_allocations) {
            const Allocation& alloc = kv.second;
            auto age = std::chrono::duration_cast<std::chrono::seconds>(
                std::chrono::system_clock::now() - alloc.timestamp).count();

            std::cout << "Leak: " << alloc.ptr
                      << " Size: " << alloc.size
                      << " File: " << alloc.file
                      << " Line: " << alloc.line
                      << " Age: " << age << "s\n";
        }
    }
};

// 使用宏自动跟踪
#define TRACKED_MALLOC(size) \
    MemoryTracker::Instance().TrackAllocation( \
        malloc(size), size, __FILE__, __LINE__)

#define TRACKED_FREE(ptr) \
    MemoryTracker::Instance().TrackDeallocation(ptr)
```

## 七、实战练习

### 练习1: 实现Arena分配器

```cpp
template<typename T>
class SimpleArena {
public:
    SimpleArena(size_t initial_capacity = 1024)
        : m_capacity(initial_capacity) {
        m_data = (T*)malloc(initial_capacity * sizeof(T));
    }

    ~SimpleArena() {
        free(m_data);
    }

    T* Allocate(size_t count) {
        // TODO: 实现Arena分配
        // 1. 检查容量
        // 2. 扩展如果需要
        // 3. 移动指针
        return nullptr;
    }

    void Reset() {
        m_size = 0;
    }

private:
    T* m_data;
    size_t m_size;
    size_t m_capacity;
};
```

### 练习2: 实现对象池

```cpp
template<typename T>
class SimpleObjectPool {
public:
    SimpleObjectPool(size_t max_objects = 1000)
        : m_max_objects(max_objects) {
    }

    // TODO: 实现以下方法
    std::unique_ptr<T> Acquire();

    void Release(std::unique_ptr<T> obj);

    size_t GetPoolSize();

    size_t GetTotalAllocations();

    double GetReuseRate();

private:
    std::queue<std::unique_ptr<T>> m_free_objects;
    size_t m_max_objects;
    std::atomic<size_t> m_total_allocations{0};
    std::atomic<size_t> m_total_frees{0};
};
```

### 练习3: 性能对比测试

```cpp
void CompareAllocators() {
    const int num_allocations = 1000000;
    const size_t size = 1024;

    // 测试malloc
    auto start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < num_allocations; i++) {
        void* ptr = malloc(size);
        free(ptr);
    }
    auto malloc_time = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    // 测试Arena
    SimpleArena<float> arena;
    start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < num_allocations; i++) {
        float* ptr = arena.Allocate(1);
        // 使用ptr...
    }
    auto arena_time = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    // 测试对象池
    SimpleObjectPool<float> pool(1000);
    start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < num_allocations; i++) {
        auto obj = pool.Acquire();
        pool.Release(obj);
    }
    auto pool_time = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    std::cout << "malloc: " << malloc_time << " ms\n";
    std::cout << "Arena:  " << arena_time << " ms\n";
    std::cout << "Pool:    " << pool_time << " ms\n";
}
```

## 八、总结

### 关键要点

1. **通用分配器**适合通用场景，但有锁竞争
2. **Arena分配器**提供O(1)分配，缓存友好
3. **对象池**减少分配/释放开销
4. **SPDK内存**提供DMA就绪的hugepage内存
5. **TLS**避免锁竞争

### 分配器选择指南

```markdown
## 分配器选择决策树

用途: 分配大量小对象?

是 → 使用对象池
否 →
用途: 生命周期短?

是 → 使用栈分配器
否 →
用途: 需要频繁释放/重新分配?

是 → 使用Arena分配器
否 → 使用通用malloc

用途: 多线程并发?

是 → 使用线程本地存储或无锁分配器
否 → 使用标准分配器
```

### 最佳实践

1. **避免频繁分配/释放** - 批量操作
2. **使用对象池** - 重用对象
3. **预分配大块** - 减少系统调用
4. **监控分配统计** - 识别问题
5. **使用工具检测** - Valgrind, ASan

## 扩展阅读

- [Arena Allocator (mmap based)](https://github.com/google/tcmalloc)
- [jemalloc](https://jemalloc.net/)
- [SPDK Memory Management](https://spdk.io/doc/memory/)

---

**课程提醒**: 内存分配器性能是整个系统的基础，选择合适的分配器可以将性能提升数倍。理解这些技术将帮助你构建高性能、无泄漏的向量搜索系统。

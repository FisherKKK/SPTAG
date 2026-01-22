# Day 5: 批量IO与并发控制 - Batch Processing & Concurrency

## 课程目标

通过今天的学习，你将掌握：
1. 批量IO的性能优势
2. 并发控制和同步机制
3. 请求队列的设计
4. 超时和错误处理

## 一、批量IO的威力

### 1.1 为什么要批量处理？

**单个IO vs 批量IO**：

```
单个IO (串行):
[IO1] → [IO2] → [IO3] → [IO4]
总延迟 = 4 × 单个IO延迟

批量IO (并行):
[IO1, IO2, IO3, IO4] 同时提交
总延迟 ≈ 1 × 单个IO延迟 (SSD并行)
```

**实际测量**（4K随机读，NVMe SSD）：
```
并发数 | 单个IO延迟 | 总延迟 | 吞吐量
------|----------|--------|--------
1     | 50μs     | 50μs   | 20K IOPS
4     | 60μs     | 60μs   | 66K IOPS
16    | 100μs    | 100μs  | 160K IOPS
64    | 300μs    | 300μs  | 213K IOPS
```

### 1.2 批量大小选择

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:698-819`

```cpp
virtual std::uint32_t BatchReadFile(AsyncReadRequest* readRequests,
                                     std::uint32_t requestCount,
                                     const std::chrono::microseconds& timeout,
                                     int batchSize = -1) {
    if (batchSize < 0 || batchSize > requestCount) {
        batchSize = requestCount;
    }

    // 分批处理
    for (int currSubIoStartId = 0; currSubIoStartId < realCount; currSubIoStartId += batchSize) {
        int currSubIoEndId = std::min(currSubIoStartId + batchSize, realCount);
        int totalToSubmit = currSubIoEndId - currSubIoStartId;

        // 提交这一批
        while (totalSubmitted < totalToSubmit) {
            int s = syscall(__NR_io_submit, m_iocps[iocp],
                           totalToSubmit - totalSubmitted,
                           iocbs.data() + totalSubmitted);
            if (s > 0) totalSubmitted += s;
        }

        // 等待这一批完成
        while (totalDone < totalToSubmit) {
            int wait = totalSubmitted - totalDone;
            auto d = syscall(__NR_io_getevents, m_iocps[iocp], wait, wait,
                            events.data() + totalDone, &AIOTimeout);
            if (d >= 0) totalDone += d;
        }

        batchTotalDone += totalDone;
    }

    return batchTotalDone;
}
```

**最佳实践**：
```cpp
// 根据SSD特性调整
int optimal_batch_size = min(
    queue_depth,              // SSD队列深度（通常32-64）
    memory_limit / io_size,   // 内存限制
    256                       // 上限（避免过长队列）
);
```

## 二、并发控制机制

### 2.1 无锁队列

**SPTAG中的并发队列实现**：

**代码位置**: `AnnService/inc/Helper/ConcurrentSet.h` (推断)

```cpp
namespace Helper {
namespace Concurrent {
    template<typename T>
    class ConcurrentQueue {
    private:
        std::queue<T> m_queue;
        mutable std::mutex m_mutex;
        std::condition_variable m_cond;

    public:
        void push(T&& item) {
            std::unique_lock<std::mutex> lock(m_mutex);
            m_queue.push(std::move(item));
            m_cond.notify_one();
        }

        bool try_pop(T& item) {
            std::unique_lock<std::mutex> lock(m_mutex);
            if (m_queue.empty()) return false;
            item = std::move(m_queue.front());
            m_queue.pop();
            return true;
        }

        // 不安全的size()（不加锁，用于统计）
        size_t unsafe_size() const {
            return m_queue.size();
        }
    };
}
}
```

**使用场景**（Block管理）：
```cpp
// 空闲block队列
Helper::Concurrent::ConcurrentQueue<AddressType> m_blockAddresses;

// 分配blocks
bool GetBlocks(AddressType* p_data, int p_size) {
    for (int i = 0; i < p_size; i++) {
        if (!m_blockAddresses.try_pop(p_data[i])) {
            // 队列空，需要扩展
            return false;
        }
    }
    return true;
}

// 释放blocks
bool ReleaseBlocks(AddressType* p_data, int p_size) {
    for (int i = 0; i < p_size; i++) {
        m_blockAddresses.push(p_data[i]);
    }
    return true;
}
```

### 2.2 原子操作

**原子计数器**：

```cpp
class BlockController {
private:
    std::atomic<AddressType> m_totalAllocatedBlocks{0};
    std::atomic<int64_t> read_complete_vec{0};
    std::atomic<int64_t> read_submit_vec{0};
    std::atomic<int64_t> write_complete_vec{0};
    std::atomic<int64_t> write_bytes_vec{0};

    bool NeedsExpansion() {
        auto allocated = m_totalAllocatedBlocks.load(std::memory_order_relaxed);
        auto free = m_blockAddresses.unsafe_size();
        return (free < (allocated * m_growthThreshold));
    }

    bool AllocateBlock(AddressType& block_id) {
        block_id = m_totalAllocatedBlocks.fetch_add(1, std::memory_order_relaxed);
        return true;
    }
};
```

### 2.3 读写锁

**Shared Mutex应用**：

```cpp
class ShardedLRUCache {
private:
    std::unique_ptr<std::shared_timed_mutex[]> m_rwMutexs;
    int shards;

public:
    bool get(SizeType key, void* value, int& get_size) {
        SizeType cid = hash(key);
        // 共享锁（允许多个读者）
        std::shared_lock<std::shared_timed_mutex> lock(m_rwMutexs[cid]);
        return caches[cid]->get(key, value, get_size);
    }

    bool put(SizeType key, void* value, int put_size) {
        // 独占锁（只允许一个写者）
        std::shared_timed_mutex *lock = &(m_rwMutexs[hash(key)]);
        lock->lock();
        // ... 写操作 ...
        lock->unlock();
        return caches[hash(key)]->put(key, value, put_size);
    }
};
```

## 三、请求队列设计

### 3.1 RequestQueue抽象

**Windows版本**（基于IOCP）：

```cpp
class RequestQueue {
private:
    HandleWrapper m_handle;  // IOCP句柄

public:
    RequestQueue() {
        m_handle.Reset(::CreateIoCompletionPort(
            INVALID_HANDLE_VALUE, NULL, NULL, 0));
    }

    void push(AsyncReadRequest* j) {
        ::PostQueuedCompletionStatus(m_handle.GetHandle(),
            0, NULL, reinterpret_cast<LPOVERLAPPED>(j));
    }

    bool pop(AsyncReadRequest*& j) {
        DWORD cBytes;
        ULONG_PTR key;
        OVERLAPPED* ol;
        BOOL ret = ::GetQueuedCompletionStatus(
            m_handle.GetHandle(), &cBytes, &key, &ol, INFINITE);
        if (FALSE == ret || nullptr == ol) return false;
        j = reinterpret_cast<AsyncReadRequest*>(ol);
        return true;
    }
};
```

**Linux版本**（基于无锁队列）：

```cpp
using RequestQueue = Helper::Concurrent::ConcurrentQueue<Helper::AsyncReadRequest*>;
```

### 3.2 完成队列处理

**IOCP监听线程**：

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:518-548`

```cpp
void ListionIOCP(int i) {
    SetThreadAffinity(i, m_fileIocpThreads[i],
                     NumaStrategy::SCATTER, OrderStrategy::DESC);

    DWORD cBytes;
    ULONG_PTR key;
    OVERLAPPED* ol;
    DiskUtils::CallbackOverLapped* col;

    while (true) {
        // 等待IO完成
        BOOL ret = ::GetQueuedCompletionStatus(
            this->m_fileIocp.GetHandle(),
            &cBytes,
            &key,
            &ol,
            INFINITE);  // 无限等待

        if (FALSE == ret || nullptr == ol) {
            return;  // 退出
        }

        col = (DiskUtils::CallbackOverLapped*)ol;
        auto req = static_cast<Helper::AsyncReadRequest*>(col->m_data);

        if (nullptr != req) {
            // 投递到处理队列
            reinterpret_cast<RequestQueue*>(req->m_extension)->push(req);
        }
    }
}
```

## 四、超时与错误处理

### 4.1 超时机制

**两种超时策略**：

```cpp
// 策略1: 单批超时
auto t1 = std::chrono::high_resolution_clock::now();
for (each batch) {
    ProcessBatch();
    auto t2 = std::chrono::high_resolution_clock::now();
    if (std::chrono::duration_cast<std::chrono::microseconds>(t2 - t1) > timeout) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Warning,
            "Timeout at batch [%d:%d]\n", start, end);
        // 继续处理下一批，或者返回已完成的部分
    }
}

// 策略2: 总体超时
auto deadline = std::chrono::steady_clock::now() + timeout;
for (each batch) {
    if (std::chrono::steady_clock::now() > deadline) {
        break;  // 放弃剩余请求
    }
    ProcessBatch();
}
```

### 4.2 错误处理

**IO错误的分类**：

```cpp
enum class IOErrorCode {
    Success,
    InvalidParameter,
    OutOfMemory,
    DeviceError,
    Timeout,
    RetryPossible,
    FatalError
};

IOErrorCode HandleIOError(int error_code) {
    switch (error_code) {
        case EAGAIN:
        case EBUSY:
            // 临时错误，可以重试
            return IOErrorCode::RetryPossible;

        case ENOMEM:
            return IOErrorCode::OutOfMemory;

        case EIO:
        case ENXIO:
            // 设备错误
            return IOErrorCode::DeviceError;

        case EINVAL:
            return IOErrorCode::InvalidParameter;

        default:
            return IOErrorCode::FatalError;
    }
}
```

**重试逻辑**：

```cpp
bool ReadWithRetry(DiskIO* io, char* buffer, size_t size, offset_t offset) {
    const int max_retries = 3;
    for (int attempt = 0; attempt < max_retries; attempt++) {
        auto bytes_read = io->ReadBinary(size, buffer, offset);
        if (bytes_read == size) {
            return true;
        }

        // 检查是否可重试
        if (attempt < max_retries - 1) {
            std::this_thread::sleep_for(std::chrono::milliseconds(100));
        }
    }
    return false;
}
```

## 五、实践练习

### 练习1：实现批量读优化

**任务**：实现一个自适应批量大小的读取器

```cpp
class AdaptiveBatchReader {
private:
    int current_batch_size = 16;
    const int min_batch = 4;
    const int max_batch = 256;

public:
    void AdjustBatchSize(double latency_us) {
        // TODO: 根据延迟调整批量大小
        // 延迟高 → 减小批量
        // 延迟低 → 增大批量
    }

    size_t ReadBatch(AsyncFileIO& aio,
                    const std::vector<ReadRequest>& requests) {
        // TODO: 使用current_batch_size批量读取
        // TODO: 读取后调整批量大小
    }
};
```

### 练习2：实现请求合并

**任务**：合并相邻的读取请求

```cpp
std::vector<ReadRequest> MergeRequests(const std::vector<ReadRequest>& reqs) {
    std::vector<ReadRequest> merged;
    // TODO: 将相邻的请求合并为一个大请求
    // 例如: [offset=0, size=4K], [offset=4K, size=4K]
    // 合并为: [offset=0, size=8K]
    return merged;
}
```

### 练习3：实现优先级队列

**任务**：实现一个基于优先级的请求队列

```cpp
class PriorityIOQueue {
private:
    struct PriorityRequest {
        AsyncReadRequest* req;
        int priority;  // 0=highest, 9=lowest
        uint64_t submit_time;

        bool operator<(const PriorityRequest& other) const {
            if (priority != other.priority)
                return priority > other.priority;  // 高优先级先
            return submit_time < other.submit_time;  // 早提交先
        }
    };

    std::priority_queue<PriorityRequest> m_queue;
    std::mutex m_mutex;

public:
    void Push(AsyncReadRequest* req, int priority) {
        std::lock_guard<std::mutex> lock(m_mutex);
        m_queue.push({req, priority, GetCurrentTimeUS()});
    }

    bool Pop(AsyncReadRequest*& req) {
        std::lock_guard<std::mutex> lock(m_mutex);
        if (m_queue.empty()) return false;
        req = m_queue.top().req;
        m_queue.pop();
        return true;
    }
};
```

## 六、总结与思考

### 关键要点

1. **批量IO**可以充分利用SSD并行能力
2. **并发控制**需要平衡性能和正确性
3. **超时机制**是系统健壮性的保证
4. **错误处理**要考虑重试策略

### 思考题

1. 批量IO是不是越大越好？为什么？
   - 提示：延迟、内存、设备特性

2. 如何在高并发下避免锁竞争？
   - 提示：无锁数据结构、分片

3. 超时后应该继续还是放弃？
   - 提示：应用场景

### 明天预告

明天我们将进入高级主题：
- **SPDK (Storage Performance Development Kit) 入门**
- **用户态驱动程序架构**
- **轮询模式 vs 中断模式**
- **NVMe协议基础**

## 扩展阅读

- [Linux io_uring性能调优](https://github.com/axboe/liburing)
- [NVMe规范](https://nvmexpress.org/specifications/)
- SPTAG批处理实现：`AnnService/inc/Helper/AsyncFileReader.h:698-819`

---

**课程提醒**：批量IO和并发控制是高性能存储系统的基石，掌握这些技能将为学习SPDK打下坚实基础。

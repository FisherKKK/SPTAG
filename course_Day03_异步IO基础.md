# Day 3: 异步IO基础 - Linux AIO与io_uring详解

## 课程目标

通过今天的学习，你将掌握：
1. 同步IO vs 异步IO的本质区别
2. Linux AIO的实现机制
3. io_uring的革命性设计
4. SPTAG中异步IO的封装和使用

## 一、同步 vs 异步IO

### 1.1 同步IO的问题

**传统同步IO流程**：

```
┌─────────┐    ┌─────────┐    ┌─────────┐
│ Thread  │───→│  IO操作  │───→│ 完成    │
│  阻塞   │    │  等待   │    │ 返回    │
└─────────┘    └─────────┘    └─────────┘

问题：
- 线程阻塞，无法做其他工作
- 需要大量线程处理并发请求
- 上下文切换开销大
```

**代码示例**（同步IO）：
```cpp
// 传统pread调用
ssize_t read_bytes = pread(fd, buffer, size, offset);
// 在此期间，线程完全阻塞
```

### 1.2 异步IO的优势

**异步IO流程**：

```
提交阶段：
┌─────────┐    ┌─────────┐
│ Thread  │───→│ 提交请求 │
│  继续   │    │  立即返回│
└─────────┘    └─────────┘

完成阶段：
┌─────────┐    ┌─────────┐
│ 回调/轮询│←──│ IO完成  │
│ 处理结果│    │ 通知    │
└─────────┘    └─────────┘

优势：
- 线程不阻塞，可以处理其他请求
- 少量线程支持高并发
- 减少上下文切换
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:40-63`

```cpp
struct AsyncReadRequest {
    std::uint64_t m_offset;        // 读偏移
    std::uint64_t m_readSize;      // 读大小
    char* m_buffer;                // 目标缓冲区
    std::function<void(bool)> m_callback;  // 完成回调
    int m_status;                  // 状态

    void* m_payload;               // 附加数据
    bool m_success;                // 是否成功
    void* m_extension;             // 扩展数据
    void* m_ctrl;                  // 控制数据

#ifdef _MSC_VER
    DiskUtils::PrioritizedDiskFileReaderResource myres;
#else
    struct iocb myiocb;            // Linux AIO控制块
#endif
};
```

## 二、Linux AIO实现

### 2.1 AIO核心数据结构

**io_context_t**：
```cpp
// AIO上下文，用于管理一组异步IO请求
aio_context_t ctx;

// 初始化上下文（可处理maxNumBlocks个并发请求）
syscall(__NR_io_setup, maxNumBlocks, &ctx);
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:652-657`

```cpp
memset(m_iocps.data(), 0, sizeof(aio_context_t) * threadPoolSize);
for (int i = 0; i < threadPoolSize; i++) {
    auto ret = syscall(__NR_io_setup, (int)maxNumBlocks, &(m_iocps[i]));
    if (ret < 0) {
        SPTAGLIB_LOG(LogLevel::LL_Error, "Cannot setup aio: %s\n", strerror(errno));
        return false;
    }
}
```

### 2.2 AIO请求流程

```
步骤1: 准备iocb结构
┌──────────────────────────────┐
│ memset(iocb, 0, sizeof(iocb))│
│ iocb->aio_fildes = fd        │
│ iocb->aio_buf = buffer       │
│ iocb->aio_nbytes = size      │
│ iocb->aio_offset = offset    │
│ iocb->aio_lio_opcode = PREAD │
└──────────────────────────────┘
            ↓
步骤2: 提交请求
┌──────────────────────────────┐
│ io_submit(ctx, 1, &iocb)     │
│ → 立即返回                   │
│ → 内核开始IO                 │
└──────────────────────────────┘
            ↓
步骤3: 等待完成
┌──────────────────────────────┐
│ io_getevents(ctx, 1, 1, &event) │
│ → 阻塞直到有IO完成           │
└──────────────────────────────┘
            ↓
步骤4: 处理结果
┌──────────────────────────────┐
│ event.res = 实际读取字节数   │
│ event.data = 用户数据         │
└──────────────────────────────┘
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:698-819`

```cpp
virtual std::uint32_t BatchReadFile(AsyncReadRequest* readRequests,
                                     std::uint32_t requestCount,
                                     const std::chrono::microseconds& timeout,
                                     int batchSize = -1) {
    std::vector<struct iocb*> iocbs(batchSize);
    std::vector<struct io_event> events(batchSize);

    int iocp = readRequests[0].m_status % m_iocps.size();

    // 准备iocb
    for (int i = 0; i < requestCount; i++) {
        struct iocb* myiocb = &(readRequests[i].myiocb);
        memset(myiocb, 0, sizeof(struct iocb));
        myiocb->aio_data = reinterpret_cast<uintptr_t>(&readRequests[i]);
        myiocb->aio_lio_opcode = IOCB_CMD_PREAD;
        myiocb->aio_fildes = m_fileHandle;
        myiocb->aio_buf = (std::uint64_t)(readRequests[i].m_buffer);
        myiocb->aio_nbytes = PageSize;
        myiocb->aio_offset = static_cast<std::int64_t>(readRequests[i].m_offset);
    }

    // 分批提交和等待
    for (int currSubIoStartId = 0; currSubIoStartId < realCount; currSubIoStartId += batchSize) {
        // 提交IO请求
        while (totalSubmitted < totalToSubmit) {
            int s = syscall(__NR_io_submit, m_iocps[iocp],
                           totalToSubmit - totalSubmitted,
                           iocbs.data() + totalSubmitted);
            if (s > 0) {
                totalSubmitted += s;
            }
        }

        // 等待完成
        while (totalDone < totalToSubmit) {
            int wait = totalSubmitted - totalDone;
            auto d = syscall(__NR_io_getevents, m_iocps[iocp], wait, wait,
                            events.data() + totalDone, &AIOTimeout);
            if (d >= 0) {
                totalDone += d;
            }
        }
    }

    return batchTotalDone;
}
```

### 2.3 AIO的局限性

```
Linux AIO的问题：
1. 只支持O_DIRECT（需要页面对齐）
2. 不支持缓存IO
3. API设计不够直观
4. 性能在高并发时下降
5. 已被标记为deprecated
```

## 三、io_uring革命性设计

### 3.1 io_uring的核心思想

**Shared Memory Ring Buffer**：

```
┌─────────────────────────────────────────────┐
│              用户空间                        │
│  ┌──────────┐        ┌──────────┐          │
│  │SQ Queue  │        │CQ Queue  │          │
│  │(Submission│        │(Completion│         │
│  │  Queue)  │        │  Queue)  │          │
│  └──────────┘        └──────────┘          │
└─────────────────────────────────────────────┘
          │ mmap                   │ mmap
          ↓                        ↓
┌─────────────────────────────────────────────┐
│              内核空间                        │
│  ┌──────────┐        ┌──────────┐          │
│  │SQ Queue  │        │CQ Queue  │          │
│  │(内核副本) │        │(内核副本) │          │
│  └──────────┘        └──────────┘          │
└─────────────────────────────────────────────┘

优势：
- 零拷贝（共享内存）
- 无系统调用（操作内存队列）
- 批处理优化
```

### 3.2 io_uring使用流程

```
初始化：
io_uring_queue_init(entries, &ring, 0);

提交请求：
┌────────────────────────┐
│ sqe = io_uring_get_sqe │
│ io_uring_prep_read     │ → 准备读请求
│ io_uring_sqe_set_data  │ → 设置用户数据
│ io_uring_submit        │ → 提交（可以是批量的）
└────────────────────────┘

等待完成：
┌────────────────────────┐
│ io_uring_wait_cqe      │ → 等待一个完成事件
│ cqe->res               │ → 获取结果
│ io_uring_cqe_seen      │ → 标记已处理
└────────────────────────┘
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:740-783`

```cpp
#ifdef URING
// 提交读请求
auto sqe = io_uring_get_sqe(&m_uring[iocp]);
if (!sqe) {
    SPTAGLIB_LOG(Helper::LogLevel::LL_Error, "io_uring_get_sqe failed\n");
    return 0;
}

// 准备读操作
io_uring_prep_read(sqe, m_fileHandle,
                   readRequests[reqidx].m_buffer, PageSize,
                   readRequests[reqidx].m_offset);
io_uring_sqe_set_data(sqe, &(readRequests[reqidx]));

// 提交到内核
if (io_uring_submit(&m_uring[iocp]) < 0) {
    SPTAGLIB_LOG(Helper::LogLevel::LL_Error, "io_uring_submit failed!\n");
    return 0;
}

// 等待完成
struct io_uring_cqe *cqe;
for (auto i = 0; i < totalToSubmit; i++) {
    int ret = io_uring_wait_cqe(&m_uring[iocp], &cqe);
    if (ret < 0) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "io_uring_wait_cqe failed: %s\n", strerror(-ret));
        break;
    }
    ret = cqe->res;  // 实际读取的字节数
    io_uring_cqe_seen(&m_uring[iocp], cqe);  // 标记为已处理
}
#endif
```

### 3.3 io_uring vs AIO性能对比

```
测试场景：随机读10000个4K块

指标           | AIO     | io_uring
---------------|---------|----------
延迟 (p50)     | 150μs   | 120μs
延迟 (p99)     | 500μs   | 300μs
吞吐量         | 200K IOPS| 300K IOPS
CPU使用率      | 80%     | 60%
系统调用次数   | 20000   | ~100
```

## 四、SPTAG中的异步IO封装

### 4.1 DiskIO抽象层

**代码位置**: `AnnService/inc/Helper/DiskIO.h:122-163`

```cpp
class DiskIO {
public:
    virtual bool Initialize(const char* filePath, int openMode,
                          std::uint64_t maxIOSize = (1 << 20),
                          ...) = 0;

    virtual std::uint64_t ReadBinary(std::uint64_t readSize,
                                     char* buffer,
                                     std::uint64_t offset = UINT64_MAX) = 0;

    virtual bool ReadFileAsync(AsyncReadRequest& readRequest) { return false; }

    virtual std::uint32_t BatchReadFile(AsyncReadRequest* readRequests,
                                        std::uint32_t requestCount,
                                        const std::chrono::microseconds& timeout,
                                        int batchSize = -1) { return false; }

    virtual void ShutDown() = 0;
};
```

### 4.2 AsyncFileIO实现

**关键特性**：

1. **多IO上下文**：支持多个io_context/io_uring实例
2. **线程亲和性**：绑定到特定CPU核心
3. **批处理**：BatchReadFile支持批量提交
4. **超时控制**：支持超时机制

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:615-676`

```cpp
virtual bool Initialize(const char* filePath, int openMode,
                       std::uint64_t maxNumBlocks = (1 << 20),
                       std::uint16_t threadPoolSize = 4,
                       std::uint64_t maxFileSize = (300ULL << 30)) {
    // 打开文件（Direct IO）
    m_fileHandle = open(filePath, O_RDWR | O_DIRECT);

    // 初始化多个IO上下文
    m_iocps.resize(threadPoolSize);
#ifdef URING
    m_uring.resize(threadPoolSize);
#endif

    for (int i = 0; i < threadPoolSize; i++) {
        // AIO
        auto ret = syscall(__NR_io_setup, (int)maxNumBlocks, &(m_iocps[i]));

#ifdef URING
        // io_uring
        ret = io_uring_queue_init((int)maxNumBlocks, &m_uring[i], 0);
#endif
    }

    m_shutdown = false;
    return true;
}
```

## 五、实践练习

### 练习1：实现简单的异步读

**任务**：基于SPTAG的AsyncFileIO，实现一个批量读取函数

```cpp
template<typename T>
void BatchReadPages(AsyncFileIO& aio,
                   const std::vector<uint64_t>& offsets,
                   std::vector<std::unique_ptr<char[]>>& buffers) {
    // TODO: 实现批量异步读取
    // 1. 准备AsyncReadRequest数组
    // 2. 调用BatchReadFile
    // 3. 等待所有请求完成
}
```

### 练习2：性能对比

**任务**：实现同步读和异步读的性能对比

```cpp
void BenchmarkSyncAsync(const char* file, int num_reads) {
    // 同步读
    auto start = std::chrono::high_resolution_clock::now();
    for (int i = 0; i < num_reads; i++) {
        pread(fd, buffer, size, offset);
    }
    auto sync_time = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::high_resolution_clock::now() - start).count();

    // 异步读
    // TODO: 实现异步版本

    // 对比并分析结果
}
```

### 练习3：io_uring批处理优化

**任务**：理解批处理大小的选择

```cpp
void OptimalBatchSize(const char* file) {
    for (int batch_size : {1, 4, 16, 64, 128, 256}) {
        auto throughput = MeasureThroughput(file, batch_size);
        std::cout << "Batch size: " << batch_size
                  << ", Throughput: " << throughput << " MB/s\n";
    }
}
```

## 六、总结与思考

### 关键要点

1. **异步IO**是高吞吐的必要条件
2. **io_uring**相比AIO有显著性能优势
3. **批处理**可以降低系统调用开销
4. **内存对齐**对Direct I/O至关重要

### 思考题

1. 为什么io_uring比AIO快？
   - 提示：共享内存、系统调用次数

2. 在什么情况下应该使用同步IO？
   - 提示：简单性 vs 性能

3. 如何选择合适的batch size？
   - 提示：延迟 vs 吞吐的权衡

### 明天预告

明天我们将深入探讨：
- **Windows IOCP机制**
- **跨平台异步IO设计**
- **Direct I/O的深度优化**
- **NUMA感知的IO调度**

## 扩展阅读

- [io_uring官方文档](https://kernel.dk/io_uring.pdf)
- [Linux AIO文档](https://man7.org/linux/man-pages/man2/io_setup.2.html)
- SPTAG AsyncFileReader源码：`AnnService/inc/Helper/AsyncFileReader.h`

---

**课程提醒**：异步IO是SSD优化的核心技术，建议花时间理解io_uring的设计思想，这将是你在后续章节中理解SPDK的基础。

# Day 4: Windows IOCP与跨平台异步IO设计

## 课程目标

通过今天的学习，你将掌握：
1. Windows IOCP (I/O Completion Ports) 的工作原理
2. OVERLAPPED结构的使用
3. 跨平台异步IO抽象设计
4. SPTAG中的平台无关接口

## 一、Windows IOCP详解

### 1.1 IOCP核心概念

**什么是IOCP？**

IOCP（Input/Output Completion Port）是Windows上最高效的异步IO模型：

```
传统模型 vs IOCP：

传统模型（每个线程处理一个连接）：
┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐
│Thread│ │Thread│ │Thread│ │Thread│
│  1  │ │  2  │ │  3  │ │  N  │
└──┬──┘ └──┬──┘ └──┬──┘ └──┬──┘
   │       │       │       │
   ↓       ↓       ↓       ↓
┌────────────────────────────┐
│      大量线程 → 高开销       │
└────────────────────────────┘

IOCP模型（线程池处理IO完成）：
┌─────┐ ┌─────┐ ┌─────┐
│Thread│ │Thread│ │Thread│  ← 固定数量线程池
│  1  │ │  2  │ │  3  │
└──┬──┘ └──┬──┘ └──┬──┘
   │       │       │
   └───────┴───────┘
           ↓
    ┌──────────┐
    │   IOCP   │  ← IO完成队列
    └──────────┘
```

### 1.2 IOCP工作流程

```
创建IOCP：
CreateIoCompletionPort(file_handle, NULL, NULL, numberOfThreads)

提交异步IO：
ReadFile(file_handle, buffer, size, NULL, &overlapped)
    ↓
立即返回（FALSE, ERROR_IO_PENDING）
    ↓
[后台] 内核处理IO...
    ↓
IO完成：
    ↓
完成端口收到通知
    ↓
GetQueuedCompletionStatus() 返回
    ↓
线程处理结果
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:101-145`

```cpp
class RequestQueue {
public:
    RequestQueue() {
        // 创建IOCP
        m_handle.Reset(::CreateIoCompletionPort(
            INVALID_HANDLE_VALUE,  // 不是一个文件句柄
            NULL,                   // 无现有IOCP
            NULL,                   // 完成键
            0));                    // 并发线程数（0=默认）
    }

    void push(AsyncReadRequest* j) {
        // 将请求投递到IOCP队列
        ::PostQueuedCompletionStatus(m_handle.GetHandle(),
            0,         // dwNumberOfBytesTransferred
            NULL,      // lpCompletionKey
            reinterpret_cast<LPOVERLAPPED>(j));
    }

    bool pop(AsyncReadRequest*& j) {
        DWORD cBytes;
        ULONG_PTR key;
        OVERLAPPED* ol;
        BOOL ret = ::GetQueuedCompletionStatus(
            m_handle.GetHandle(),
            &cBytes,
            &key,
            &ol,
            INFINITE);  // 无限等待
        if (FALSE == ret || nullptr == ol) return false;
        j = reinterpret_cast<AsyncReadRequest*>(ol);
        return true;
    }
};
```

## 二、OVERLAPPED结构

### 2.1 OVERLAPPED详解

**结构定义**：
```cpp
typedef struct _OVERLAPPED {
    ULONG_PTR Internal;        // 系统保留
    ULONG_PTR InternalHigh;   // 系统保留
    union {
        struct {
            DWORD Offset;      // 文件偏移（低32位）
            DWORD OffsetHigh;  // 文件偏移（高32位）
        };
        PVOID Pointer;
    };
    HANDLE hEvent;             // 事件句柄（可选）
} OVERLAPPED, *LPOVERLAPPED;
```

### 2.2 SPTAG中的扩展

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:44-55`

```cpp
struct CallbackOverLapped : public OVERLAPPED {
    PrioritizedDiskFileReaderResource* const c_registeredResource;

    void* m_data;  // 指向AsyncReadRequest的指针

    CallbackOverLapped(PrioritizedDiskFileReaderResource* p_registeredResource)
        : c_registeredResource(p_registeredResource),
          m_data(nullptr)
    {}
};
```

**使用示例**：
```cpp
// 1. 初始化OVERLAPPED
DiskUtils::CallbackOverLapped& col = resource.m_col;
memset(&col, 0, sizeof(OVERLAPPED));
col.Offset = (offset & 0xffffffff);        // 低32位
col.OffsetHigh = (offset >> 32);          // 高32位
col.m_data = nullptr;
col.hEvent = CreateEvent(NULL, TRUE, FALSE, NULL);

// 2. 提交异步读
::ReadFile(m_fileHandle.GetHandle(),
    buffer,
    static_cast<DWORD>(readSize),
    nullptr,      // 同步模式下返回实际读取字节数
    &col);        // 异步模式

// 3. 等待完成
::GetOverlappedResult(m_fileHandle.GetHandle(), &col, &cBytes, TRUE);
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:256-279`

```cpp
virtual std::uint64_t ReadBinary(std::uint64_t readSize,
                                 char* buffer,
                                 std::uint64_t offset = UINT64_MAX) {
    ResourceType resource;
    DiskUtils::CallbackOverLapped& col = resource.m_col;

    memset(&col, 0, sizeof(OVERLAPPED));
    col.Offset = (offset & 0xffffffff);
    col.OffsetHigh = (offset >> 32);
    col.m_data = nullptr;
    col.hEvent = CreateEvent(NULL, TRUE, FALSE, NULL);

    if (!::ReadFile(m_fileHandle.GetHandle(),
                    buffer,
                    static_cast<DWORD>(readSize),
                    nullptr,
                    &col) && GetLastError() != ERROR_IO_PENDING) {
        if (col.hEvent) CloseHandle(col.hEvent);
        return 0;
    }

    DWORD cBytes = 0;
    ::GetOverlappedResult(m_fileHandle.GetHandle(), &col, &cBytes, TRUE);
    if (col.hEvent) CloseHandle(col.hEvent);
    return cBytes;
}
```

## 三、跨平台异步IO抽象

### 3.1 统一接口设计

**目标**：提供平台无关的异步IO接口

**策略**：
1. 定义统一的DiskIO接口
2. 为每个平台提供实现
3. 使用预编译宏选择实现

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:563-986`

```cpp
// Windows版本
#ifdef _MSC_VER
    class RequestQueue { /* IOCP实现 */ };
    class AsyncFileIO : public DiskIO { /* Windows实现 */ };
#else
    // Linux版本
    extern struct timespec AIOTimeout;
    using RequestQueue = Helper::Concurrent::ConcurrentQueue<Helper::AsyncReadRequest*>;
    class AsyncFileIO : public DiskIO { /* Linux AIO/io_uring实现 */ };
#endif
```

### 3.2 AsyncReadRequest结构

**设计目标**：兼容Windows和Linux

```cpp
struct AsyncReadRequest {
    std::uint64_t m_offset;
    std::uint64_t m_readSize;
    char* m_buffer;
    std::function<void(bool)> m_callback;
    int m_status;

    void* m_payload;
    bool m_success;
    void* m_extension;  // 指向RequestQueue
    void* m_ctrl;

#ifdef _MSC_VER
    DiskUtils::PrioritizedDiskFileReaderResource myres;
#else
    struct iocb myiocb;  // Linux AIO控制块
#endif
};
```

### 3.3 平台差异处理

**初始化差异**：

| 特性 | Windows (IOCP) | Linux (AIO/io_uring) |
|-----|---------------|---------------------|
| 文件打开 | CreateFile | open with O_DIRECT |
| IO提交 | ReadFile/WriteFile | io_submit / io_uring_submit |
| 完成通知 | GetQueuedCompletionStatus | io_getevents / io_uring_wait_cqe |
| 对齐要求 | 扇区对齐(512B) | 页面对齐(4KB) |
| 事件通知 | IOCP队列 | 完成队列 / 共享内存 |

**代码示例**：

```cpp
virtual bool Initialize(const char* filePath, int openMode, ...) {
#ifdef _MSC_VER
    // Windows: 使用CreateFile
    m_fileHandle.Reset(::CreateFile(filePath,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ,
        NULL,
        OPEN_EXISTING,
        FILE_FLAG_NO_BUFFERING | FILE_FLAG_OVERLAPPED,  // 关键标志
        NULL));

    // 创建IOCP并关联文件句柄
    m_fileIocp.Reset(::CreateIoCompletionPort(
        m_fileHandle.GetHandle(), NULL, NULL, iocpThreads));

#else
    // Linux: 使用open
    m_fileHandle = open(filePath, O_RDWR | O_DIRECT);

    // 初始化AIO或io_uring
    for (int i = 0; i < threadPoolSize; i++) {
#ifdef URING
        io_uring_queue_init((int)maxNumBlocks, &m_uring[i], 0);
#else
        syscall(__NR_io_setup, (int)maxNumBlocks, &(m_iocps[i]));
#endif
    }
#endif
    return true;
}
```

## 四、Direct I/O深度优化

### 4.1 为什么需要Direct I/O？

**标准I/O的问题**：
```
应用程序 → 用户缓冲区 → 页缓存 → 磁盘
                      ↑ 双拷贝
```

**Direct I/O的优化**：
```
应用程序 → 用户缓冲区 → 磁盘
          ↑ 直接传输
```

**优势**：
1. 避免双拷贝（用户空间 ↔ 页缓存）
2. 减少CPU开销
3. 避免页缓存污染
4. 更好的可预测性

### 4.2 Direct I/O的限制

**对齐要求**：

```cpp
// 文件偏移必须对齐
offset % sector_size == 0

// 缓冲区地址必须对齐
(buffer_addr) % alignment == 0

// 读写大小必须是扇区大小的倍数
size % sector_size == 0
```

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:70-118`

```cpp
template<typename T>
class PageBuffer {
public:
    void ReservePageBuffer(std::size_t p_size) {
        if (m_pageBufferSize < p_size) {
            m_pageBufferSize = p_size;
#ifdef SPDK
            // SPDK使用DMA内存
            m_pageBuffer.reset(static_cast<T*>(
                spdk_dma_zmalloc(sizeof(T) * m_pageBufferSize, PageSize, NULL)),
                [=](T* ptr) { spdk_free(ptr); });
#else
            // 普通Direct I/O使用对齐分配
            m_pageBuffer.reset(static_cast<T*>(
                BLOCK_ALLOC(sizeof(T) * m_pageBufferSize, PageSize)),
                [=](T* ptr) { BLOCK_FREE(ptr, PageSize); });
#endif
        }
    }

    T* GetBuffer() {
        return m_pageBuffer.get();
    }
};
```

### 4.3 对齐内存分配

**实现技巧**：

```cpp
// 跨平台对齐分配
inline void* AlignedAlloc(size_t size, size_t alignment) {
#ifdef _WIN32
    return _aligned_malloc(size, alignment);
#else
    void* ptr = nullptr;
    if (posix_memalign(&ptr, alignment, size) != 0) {
        return nullptr;
    }
    return ptr;
#endif
}

// 对齐释放
inline void AlignedFree(void* ptr) {
#ifdef _WIN32
    _aligned_free(ptr);
#else
    free(ptr);
#endif
}
```

## 五、实践练习

### 练习1：实现跨平台异步读封装

**任务**：封装一个平台无关的异步读类

```cpp
class CrossPlatformAsyncIO {
public:
    bool Init(const char* filename) {
        // TODO: 平台特定的初始化
    }

    void ReadAsync(uint64_t offset, char* buffer, size_t size,
                   std::function<void(bool)> callback) {
        // TODO: 提交异步读
    }

private:
#ifdef _WIN32
    HANDLE m_handle;
    HANDLE m_iocp;
#else
    int m_fd;
    aio_context_t m_ctx;
#endif
};
```

### 练习2：分析Direct I/O性能

**任务**：对比缓存I/O和Direct I/O的性能

```cpp
void CompareIOModes(const char* file, size_t size) {
    // 缓存I/O
    int fd = open(file, O_RDWR);
    auto cached_time = MeasureReadTime(fd, buffer, size, offset);
    close(fd);

    // Direct I/O
    fd = open(file, O_RDWR | O_DIRECT);
    auto direct_time = MeasureReadTime(fd, aligned_buffer, size, aligned_offset);
    close(fd);

    std::cout << "Cached: " << cached_time << " us\n";
    std::cout << "Direct: " << direct_time << " us\n";
}
```

### 练习3：理解OVERLAPPED的使用

**任务**：分析SPTAG中OVERLAPPED的生命周期

```cpp
void AnalyzeOverlappedLifecycle() {
    // 1. 在哪里初始化？
    // 2. 在哪里提交？
    // 3. 在哪里完成？
    // 4. 在哪里清理？
}
```

## 六、总结与思考

### 关键要点

1. **IOCP**是Windows上最高效的异步IO模型
2. **OVERLAPPED**结构是异步IO的核心
3. **Direct I/O**需要满足严格的对齐要求
4. **跨平台抽象**需要精心设计接口

### 思考题

1. 为什么IOCP比传统的select/overlap模型高效？
   - 提示：线程池 vs 每连接一线程

2. Direct I/O在什么场景下不适用？
   - 提示：小文件、随机写

3. 如何在保证性能的同时简化跨平台代码？
   - 提示：抽象层次

### 明天预告

明天我们将深入探讨：
- **SPDK (Storage Performance Development Kit) 基础**
- **用户态驱动程序设计**
- **NVMe SSD的直接访问**
- **零拷贝网络与存储**

## 扩展阅读

- [Windows IOCP文档](https://docs.microsoft.com/en-us/windows/win32/fileio/i-o-completion-ports)
- [Direct I/O指南](https://www.kernel.org/doc/html/latest/admin-guide/direct-io.html)
- SPTAG平台抽象：`AnnService/inc/Helper/AsyncFileReader.h`

---

**课程提醒**：跨平台设计是系统编程的重要能力，理解IOCP和Linux AIO的差异将帮助你在后续章节中理解SPDK的用户态驱动设计。

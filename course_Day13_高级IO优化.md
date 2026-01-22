# Day 13: 高级IO优化技术 - Deep Dive into I/O

## 课程目标

通过今天的学习，你将掌握：
1. io_uring的高级特性
2. SPDK性能调优技巧
3. 零拷贝网络与存储
4. NVMe SSD的最佳实践

## 一、io_uring高级特性

### 1.1 注册缓冲区

**为什么需要注册缓冲区？**

```
普通模式:
用户buffer → 内核映射 → DMA
每次IO都需要map/unmap开销

注册缓冲区:
用户buffer → 一次性注册 → 持久映射
直接DMA，无需map/unmap
```

**代码示例**：

```cpp
#include <liburing.h>

class RegisteredBufferIO {
private:
    struct io_uring m_ring;
    std::vector<iovec> m_iovecs;
    int m_ring_size;

public:
    bool Initialize(const char* filename, int ring_size) {
        m_ring_size = ring_size;

        // 1. 初始化io_uring
        int ret = io_uring_queue_init(ring_size, &m_ring, 0);
        if (ret < 0) {
            std::cerr << "io_uring_queue_init failed: " << ret << "\n";
            return false;
        }

        // 2. 注册IOV缓冲区
        // 分配hugepages内存
        size_t buffer_size = 1024 * 1024 * 1024;  // 1GB
        for (int i = 0; i < 16; i++) {  // 16个1GB缓冲区
            void* buffer = nullptr;
            if (posix_memalign(&buffer, 4096, buffer_size) != 0) {
                return false;
            }

            iovec iov;
            iov.iov_base = buffer;
            iov.iov_len = buffer_size;
            m_iovecs.push_back(iov);
        }

        // 3. 注册到io_uring
        ret = io_uring_register_buffers(&m_ring, m_iovecs.data(),
                                       m_iovecs.size());
        if (ret < 0) {
            std::cerr << "io_uring_register_buffers failed: " << ret << "\n";
            return false;
        }

        return true;
    }

    void SubmitRead(int buffer_id, uint64_t offset, size_t size) {
        struct io_uring_sqe *sqe = io_uring_get_sqe(&m_ring);
        if (!sqe) {
            std::cerr << "io_uring_get_sqe failed\n";
            return;
        }

        // 使用注册的缓冲区
        io_uring_prep_read(sqe, m_fd, 0, size, offset);
        sqe->flags |= IOSQE_FIXED_FILE;  // 固定文件偏移
        sqe->buf_index = buffer_id;       // 使用注册缓冲区

        io_uring_submit(&m_ring);
    }
};
```

### 1.2 批量处理

**高级批量提交**：

```cpp
class BatchProcessor {
private:
    struct io_uring m_ring;
    std::vector<struct io_uring_sqe*> m_sqes;

public:
    void SubmitBatchReads(const std::vector<ReadRequest>& requests) {
        int submitted = 0;

        // 批量准备SQE
        for (const auto& req : requests) {
            struct io_uring_sqe* sqe = io_uring_get_sqe(&m_ring);
            if (!sqe) break;

            io_uring_prep_read(sqe, req.fd,
                              (void*)req.buffer,  // NULL表示使用注册缓冲区
                              req.size, req.offset);
            io_uring_sqe_set_data(sqe, (void*)&req);
            sqe->buf_index = req.buffer_id;  // 注册缓冲区ID

            m_sqes.push_back(sqe);
            submitted++;
        }

        // 一次性提交所有请求
        int ret = io_uring_submit(&m_ring);
        if (ret < 0) {
            std::cerr << "io_uring_submit failed: " << ret << "\n";
        }

        return submitted;
    }
};
```

### 1.3 链式SQE

**代码示例**：

```cpp
void SetupChainedSQE() {
    struct io_uring_sqe *sqe1 = io_uring_get_sqe(&m_ring);
    struct io_uring_sqe *sqe2 = io_uring_get_sqe(&m_ring);

    // 第一个操作: 读
    io_uring_prep_read(sqe1, fd1, buffer1, size1, offset1);
    io_uring_sqe_set_data(sqe1, (void*)ctx);

    // 第二个操作: 写（依赖于第一个操作）
    io_uring_prep_write(sqe2, fd2, buffer2, size2, offset2);
    io_uring_sqe_set_data(sqe2, (void*)ctx);

    // 链接两个SQE
    sqe1->flags |= IOSQE_IO_LINK;
    sqe2->flags |= IOSQE_IO_LINK;

    // 提交链
    io_uring_submit(&m_ring);
}
```

## 二、SPDK性能调优

### 2.1 CPU绑定与轮询

**代码位置**: `AnnService/src/Core/SPANN/ExtraSPDKController.cpp` (推断)

```cpp
class SPDKPoller {
private:
    pthread_t m_poll_thread;
    int m_core_id;

public:
    void StartPolling() {
        // 1. 绑定到特定CPU核心
        cpu_set_t cpuset;
        CPU_ZERO(&cpuset);
        CPU_SET(m_core_id, &cpuset);
        pthread_setaffinity_np(m_poll_thread,
                              sizeof(cpuset), &cpuset);

        // 2. 创建轮询线程
        pthread_create(&m_poll_thread, NULL, PollLoop, this);
    }

    static void PollLoop(void* arg) {
        SPDKPoller* poller = (SPDKPoller*)arg;
        struct spdk_thread* thread = nullptr;

        // 初始化SPDK线程
        spdk_thread_libspdk_init();

        while (!poller->m_stopping) {
            // 轮询IO完成
            spdk_thread_poll(thread, 0, 0);

            // 处理完成的IO
            poller->ProcessCompletions();

            // 避免CPU 100%占用（可选）
            if (!poller->HasPendingIO()) {
                spdk_delay_us(1);  // 1微秒
            }
        }

        spdk_thread_libspdk_fini();
    }
};
```

### 2.2 队列深度调优

**最佳实践**：

```cpp
void OptimalQueueDepth(const char* nvme_device) {
    // 读取NVMe设备的队列深度
    int max_queue_depth = GetNVMeQueueDepth(nvme_device);

    std::cout << "Max queue depth: " << max_queue_depth << "\n";

    // 测试不同队列深度的性能
    for (int qd : {32, 64, 128, 256}) {
        int actual_qd = std::min(qd, max_queue_depth);

        auto throughput = MeasureThroughput(nvme_device, actual_qd);
        std::cout << "Queue depth " << actual_qd
                  << ": " << throughput << " MB/s\n";
    }
}

// 经验值:
// Intel Optane: 128-256
// Samsung 970 EVO: 64-128
// 企业级NVMe: 256+
```

### 2.3 中断模式 vs 轮询模式

**对比**：

```cpp
// 中断模式 (SPDK也可以使用中断)
void SetupInterruptMode() {
    spdk_app_set_interrupt_mode(true);

    // 优点: CPU空闲时不消耗资源
    // 缺点: 中断开销 (~5-10μs延迟)
}

// 轮询模式 (默认, 高性能)
void SetupPollMode() {
    spdk_app_set_interrupt_mode(false);

    // 优点: 最低延迟 (~1-3μs)
    // 缺点: CPU占用高
}

// 混合模式: 忙时轮询, 闲时中断
void SetupHybridMode() {
    // 实现策略:
    // if (pending_io > threshold) {
    //     轮询
    // } else {
    //     等待中断
    // }
}
```

## 三、零拷贝技术

### 3.1 sendfile (零拷贝网络传输)

**代码示例**：

```cpp
#include <sys/sendfile.h>

void ZeroCopyTransfer(int sockfd, int filefd, off_t offset, size_t size) {
    // 传统方式: read() + write() (2次拷贝)
    // 零拷贝: sendfile() (0次拷贝)

    ssize_t sent = sendfile(sockfd,    // 目标socket
                           filefd,    // 源文件
                           &offset,    // 文件偏移
                           size,       // 大小
                           NULL);      // 不需要额外头

    if (sent != size) {
        perror("sendfile");
    }
}
```

### 3.2 SPDK中的零拷贝

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h` (推断)

```cpp
class SPDKZeroCopyIO {
private:
    struct spdk_bdev* m_bdev;
    struct spdk_bdev_desc* m_bdev_desc;
    struct spdk_io_channel* m_io_channel;

public:
    // 直接从SSD DMA到网络
    void ZeroCopySSDtoNetwork(int sockfd, uint64_t offset, size_t size) {
        // 1. 准备buffer (hugepages)
        void* buffer = spdk_dma_zmalloc(size, 4096, NULL);

        // 2. 从SSD读 (DMA直接到buffer)
        spdk_bdev_read(m_bdev_desc, m_io_channel,
                      buffer, size, offset,
                      ReadComplete, (void*)sockfd);

        // 3. 等待读完成
        // ...

        // 4. 直接发送到网络 (DMA从buffer)
        send(sockfd, buffer, size, 0);

        // 5. 释放
        spdk_free(buffer);
    }
};
```

### 3.3 RDMA零拷贝

**代码示例**：

```cpp
#include <rdma/rdma_cma.h>

class RDMATransfer {
private:
    struct rdma_cm_id* m_cm_id;
    struct ibv_mr* m_mr;  // Memory Region

public:
    bool SetupRDMA() {
        // 1. 注册内存区域
        m_mr = ibv_reg_mr(
            ibv_pd,           // Protection Domain
            buffer,           // 内存起始地址
            buffer_size,      // 大小
            addr,             // 物理地址
             mr_access_flags  // 访问权限
        );

        // 2. RDMA读 (直接从远程DMA到本地内存)
        rdma_read(m_cm_id,  // QP
                  local_addr,
                  length,
                  m_mr->lkey,
                  remote_addr,
                  remote_mr->rkey,
                  (void*)ctx);

        // 3. 等待完成
        // 数据直接DMA到本地，无需系统调用
    }
};
```

## 四、NVMe最佳实践

### 4.1 命令队列

**NVMe支持多种队列类型**：

```
1. Admin Queue: 1个 (管理命令)
2. I/O Submission Queues: 多个 (提交IO命令)
3. I/O Completion Queues: 多个 (完成通知)

最佳实践:
- 每个CPU核心一个Submission Queue
- 每个Submission Queue配一个Completion Queue
- 避免跨队列共享，减少同步开销
```

**SPDK中的使用**：

```cpp
void SetupNVMeQueues(int num_cores) {
    for (int core = 0; core < num_cores; core++) {
        // 创建一个poll group
        struct spdk_poll_group* pg = spdk_poll_group_create("poller");

        // 创建io_channel (对应一个SQ-CQ对)
        struct spdk_io_channel* channel =
            spdk_bdev_get_io_channel(bdev_desc);

        // 绑定到poll group
        spdk_poll_group_add_thread(pg, spdk_thread);

        // 绑定到CPU核心
        spdk_thread_set_poll_group(thread, pg);
    }
}
```

### 4.2 Namespace优化

**NVMe Namespace配置**：

```bash
# 查看NVMe设备
nvme list

# 创建多个namespace提高并行
nvme create-ns /dev/nvme0 -s 500GB
nvme create-ns /dev/nvme0 -s 500GB

# 格式化并挂载到不同挂载点
mkfs.ext4 /dev/nvme0n1
mkfs.ext4 /dev/nvme0n2

mount /dev/nvme0n1 /mnt/data1
mount /dev/nvme0n2 /mnt/data2

# 应用层并行访问两个namespace
// Thread1: 使用/mnt/data1
// Thread2: 使用/mnt/data2
// 避免单个namespace的锁竞争
```

### 4.3 条带化 (Striping)

**代码示例**：

```cpp
class StripedIO {
private:
    std::vector<int> m_fds;        // 多个NVMe设备
    int m_stripe_size;              // 条带大小 (如1MB)
    int m_num_devices;

public:
    void Write(uint64_t offset, const void* data, size_t size) {
        // 计算条带
        int device_id = (offset / m_stripe_size) % m_num_devices;
        uint64_t device_offset = (offset / m_stripe_size / m_num_devices) *
                                 m_stripe_size;

        // 写入对应设备
        pwrite(m_fds[device_id], data, size, device_offset);
    }

    void Read(uint64_t offset, void* data, size_t size) {
        // 类似Write
        int device_id = (offset / m_stripe_size) % m_num_devices;
        uint64_t device_offset = (offset / m_stripe_size / m_num_devices) *
                                 m_stripe_size;

        pread(m_fds[device_id], data, size, device_offset);
    }
};
```

## 五、生产环境部署

### 5.1 系统配置

**/etc/sysctl.conf**：

```bash
# NVMe优化
nvme_core.io_timeout=4294967295  # 无限超时
nvme_core.max_retries=10         # 最大重试次数

# 块层优化
vm.dirty_ratio=10                 # 脏页比例10%
vm.dirty_background_ratio=5       # 后台清理比例
vm.swappiness=10                  # 降低swap倾向

# Hugepages (SPDK需要)
vm.nr_hugepages=2048               # 2MB hugepages
vm.hugetlb_shm_group=uid
```

**/etc/default/grub**：

```bash
GRUB_CMDLINE_LINUX_DEFAULT="
    default_hugepagesz=2M         # 默认hugepage大小
    hugepagesz=2M                   # hugepage大小
    transparent_hugepage=always      # 透明hugepage
    intel_iommu=on                  # IOMMU (如需DMA)
"
```

### 5.2 监控与诊断

**NVMe性能监控**：

```bash
# 实时监控
nvme monitor /dev/nvme0

# 查看SMART信息
nvme smart-log /dev/nvme0

# 查看错误日志
nvme error-log /dev/nvme0

# 性能计数器
nvme get-feature -f 7 /dev/nvme0  # Num of I/O Queues
nvme get-feature -f 6 /dev/nvme0  # Queue Depth
```

**SPDK监控**：

```cpp
class SPDKMonitor {
public:
    void PrintStats() {
        spdk_bdev_dump_stats(m_bdev, stdout, 0);

        // 打印I/O统计
        struct spdk_bdev_io_stat stat;
        spdk_bdev_get_io_stat(m_bdev, &stat);

        printf("Read: %lu, Write: %lu, Bytes: %lu\n",
               stat.num_read_ops,
               stat.num_write_ops,
               stat.bytes_read + stat.bytes_written);
    }
};
```

## 六、实践练习

### 练习1: io_uring注册缓冲区

**任务**: 实现使用注册缓冲区的IO

```cpp
class RegisteredIO {
private:
    struct io_uring m_ring;
    std::vector<void*> m_buffers;

public:
    bool Setup() {
        // 初始化io_uring
        io_uring_queue_init(32, &m_ring, 0);

        // 分配并注册缓冲区
        for (int i = 0; i < 16; i++) {
            void* buf = aligned_alloc(4096, 1024 * 1024);
            m_buffers.push_back(buf);
        }

        iovec iovs[16];
        for (int i = 0; i < 16; i++) {
            iovs[i].iov_base = m_buffers[i];
            iovs[i].iov_len = 1024 * 1024;
        }

        io_uring_register_buffers(&m_ring, iovs, 16);
    }

    void ReadWithRegisteredBuffer(int buf_id, uint64_t offset) {
        struct io_uring_sqe* sqe = io_uring_get_sqe(&m_ring);
        io_uring_prep_read(sqe, fd, NULL, 1024 * 1024, offset);
        sqe->buf_index = buf_id;
        sqe->flags |= IOSQE_FIXED_FILE;

        io_uring_submit(&m_ring);
    }
};
```

### 练习2: 测试队列深度

**任务**: 找到最优队列深度

```bash
#!/bin/bash
# queue_depth_benchmark.sh

for qd in 32 64 128 256 512; do
    echo "Testing queue depth: $qd"
    fio --name=randread \
        --filename=/dev/nvme0n1 \
        --iodepth=$qd \
        --rw=randread \
        --bs=4k \
        --numjobs=16 \
        --time_based \
        --runtime=60 \
        --group_reporting
done
```

### 练习3: 实现条带化IO

**任务**: 实现简单的条带化

```cpp
class SimpleStripe {
private:
    std::vector<std::string> m_devices;
    size_t m_stripe_size;

public:
    void Write(const std::string& data, uint64_t offset) {
        // TODO: 计算条带
        // TODO: 写入对应设备
    }

    void Read(std::string& data, uint64_t offset, size_t size) {
        // TODO: 从多个设备并行读
    }
};
```

## 七、总结与思考

### 关键要点

1. **io_uring注册缓冲区**减少map/unmap
2. **SPDK轮询模式**提供最低延迟
3. **零拷贝**避免数据复制
4. **NVMe多队列**充分利用并行能力

### 思考题

1. 注册缓冲区的限制是什么？
   - 提示: 固定大小、数量限制

2. SPDK是否总是优于内核IO？
   - 提示: CPU占用、复杂度

3. 如何在多线程间高效共享NVMe设备？
   - 提示: 命名空间、队列分配

### 明天预告

明天是我们的最后一天，我们将进行：
- **完整的系统设计实战**
- **故障排查与调试**
- **课程总结与进阶路径**

## 扩展阅读

- [io_uring注册缓冲区](https://github.com/axboe/liburing/blob/master/src/README.md)
- [SPDK最佳实践](https://spdk.io/doc/performance_tips.html)
- [NVMe规范](https://nvmexpress.org/wp-content/uploads/NVM_Express_1_4b.pdf)

---

**课程提醒**: 高级IO优化是顶尖性能的必经之路，掌握这些技术将让你的系统达到硬件的理论极限。

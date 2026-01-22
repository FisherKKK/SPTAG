# Day 6: SPDK入门 - 用户态存储驱动框架

## 课程目标

通过今天的学习，你将掌握：
1. SPDK的核心架构和设计理念
2. 用户态驱动的优势
3. NVMe over Fabrics基础
4. SPTAG中SPDK的集成方式

## 一、SPDK概述

### 1.1 什么是SPDK？

**SPDK (Storage Performance Development Kit)** 是Intel开源的一套用户态存储驱动开发工具包：

```
传统架构：
┌─────────────┐
│ 应用程序    │
└──────┬──────┘
       │ 系统调用
┌──────┴──────┐
│ 内核驱动    │ ← 上下文切换开销
└──────┬──────┘
       │ 中断/轮询
┌──────┴──────┐
│ NVMe设备    │
└─────────────┘

SPDK架构：
┌─────────────┐
│ 应用程序    │
└──────┬──────┘
       │ 直接访问（无系统调用）
┌──────┴──────┐
│ SPDK用户态  │ ← 零拷贝、无中断
│  驱动       │
└──────┬──────┘
       │ 轮询
┌──────┴──────┐
│ NVMe设备    │
└─────────────┘
```

### 1.2 SPDK的核心优势

**性能提升来源**：

| 特性 | 传统内核驱动 | SPDK用户态驱动 |
|-----|------------|---------------|
| 上下文切换 | 每次IO 1-2次 | 0次 |
| 数据拷贝 | 2-3次 | 1次（DMA直接） |
| 中断 | 每个IO | 无中断（轮询） |
| CPU开销 | 高 | 低 |
| 延迟 | 50-100μs | 10-30μs |
| 吞吐量 | 500K IOPS | >10M IOPS |

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h:21-27`

```cpp
extern "C" {
#include "spdk/env.h"
#include "spdk/event.h"
#include "spdk/log.h"
#include "spdk/thread.h"
#include "spdk/bdev.h"
}
```

## 二、SPDK架构详解

### 2.1 核心组件

```
SPDK组件层次：
┌─────────────────────────────────────┐
│     应用层 (SPTAG, RocksDB等)       │
└──────────────┬──────────────────────┘
               │
┌──────────────┴──────────────────────┐
│     bdev层 (块设备抽象)             │
│  ┌────────┐ ┌────────┐ ┌────────┐  │
│  │ NVMe   │ │ RAM    │ │ virtIO │  │
│  │ bdev   │ │ disk   │ │ target │  │
│  └────────┘ └────────┘ └────────┘  │
└──────────────┬──────────────────────┘
               │
┌──────────────┴──────────────────────┐
│     NVMe驱动层                      │
│  ┌────────┐ ┌────────┐             │
│  │ PCIe   │ │ I/O    │             │
│  │ 枚举   │ │ 轮询   │             │
│  └────────┘ └────────┘             │
└──────────────┬──────────────────────┘
               │
┌──────────────┴──────────────────────┐
│     env层 (环境抽象)                │
│  - 内存管理 (hugepages)             │
│  - PCI访问                          │
│  - 线程模型                         │
└─────────────────────────────────────┘
```

### 2.2 bdev (Block Device) 抽象

**为什么需要bdev层？**

bdev层提供统一的块设备接口，支持：
- NVMe SSD
- RAM Disk
- virtio-blk (虚拟化)
- Ceph RBD
- Linux AIO (作为后端)

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h:46-53`

```cpp
struct spdk_bdev *m_ssdSpdkBdev = nullptr;
struct spdk_bdev_desc *m_ssdSpdkBdevDesc = nullptr;
struct spdk_io_channel *m_ssdSpdkBdevIoChannel = nullptr;
```

### 2.3 内存管理 (Hugepages)

**为什么需要Hugepages？**

```
标准4KB页的问题：
- 页表大（1GB内存需要262K个页表项）
- TLB miss频繁
- MMU转换开销大

Hugepages (2MB/1GB)的优势：
- 页表小（减少512倍）
- TLB命中率高
- 减少MMU压力
```

**配置Hugepages**：

```bash
# 检查hugepages配置
cat /proc/meminfo | grep Huge

# 配置2MB hugepages
echo 1024 > /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages

# 挂载hugetlbfs
mount -t hugetlbfs none /dev/hugepages
```

**SPDK中的使用**：

```cpp
// 分配hugepage内存
void* buffer = spdk_dma_zmalloc(size, alignment, NULL);
if (!buffer) {
    // 分配失败
}

// 释放
spdk_free(buffer);
```

## 三、SPDK初始化流程

### 3.1 环境初始化

**代码位置**: `AnnService/src/Core/SPANN/ExtraSPDKController.cpp` (推断)

```cpp
void* InitializeSpdk(void* args) {
    // 1. 解析配置文件
    struct spdk_app_opts opts = {};
    spdk_app_opts_init(&opts);
    opts.name = "sptag_spdk";
    opts.config_file = config_file;

    // 2. 初始化SPDK环境
    if (spdk_app_start(&opts, SpdkStart, args) != 0) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "Failed to start SPDK application\n");
        return nullptr;
    }

    // 3. 启动完成后不会返回（直到spdk_app_stop）
    return nullptr;
}
```

### 3.2 SPDK启动流程

```cpp
void SpdkStart(void* args) {
    BlockController* ctrl = (BlockController*)args;

    // 1. 初始化PCIe
    spdk_subsystem_init(/* ... */);

    // 2. 枚举NVMe设备
    spdk_nvme_probe(/* ... */);

    // 3. 打开bdev
    const char* bdev_name = ctrl->m_ssdSpdkBdevName;
    ctrl->m_ssdSpdkBdev = spdk_bdev_get_by_name(bdev_name);
    if (!ctrl->m_ssdSpdkBdev) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "Cannot find bdev: %s\n", bdev_name);
        return;
    }

    // 4. 打开IO通道
    spdk_bdev_open(ctrl->m_ssdSpdkBdev, true, NULL, NULL,
                  &ctrl->m_ssdSpdkBdevDesc);
    ctrl->m_ssdSpdkBdevIoChannel =
        spdk_bdev_get_io_channel(ctrl->m_ssdSpdkBdevDesc);

    // 5. 标记为就绪
    ctrl->m_ssdSpdkThreadReady = true;

    // 6. 进入轮询循环
    pthread_t tid;
    pthread_create(&tid, NULL, SpdkIoLoop, ctrl);
}
```

### 3.3 IO轮询循环

**代码位置**: `AnnService/src/Core/SPANN/ExtraSPDKController.cpp` (推断)

```cpp
void SpdkIoLoop(void* arg) {
    BlockController* ctrl = (BlockController*)arg;

    while (!ctrl->m_ssdSpdkThreadExiting) {
        // 1. 提交待处理的IO请求
        // 2. 轮询IO完成
        spdk_thread_poll(ctrl->m_spdk_thread, 0, 0);

        // 3. 处理完成的请求
        // ...

        // 4. 避免CPU 100%占用
        if (no_pending_io) {
            usleep(1);  // 或使用spdk_delay_us
        }
    }
}
```

## 四、SPDK读写操作

### 4.1 异步读操作

```cpp
void SpdkBdevIoCallback(struct spdk_bdev_io *bdev_io,
                        bool success,
                        void *cb_arg) {
    // IO完成回调
    AsyncReadRequest* req = (AsyncReadRequest*)cb_arg;

    if (success) {
        req->m_success = true;
    } else {
        req->m_success = false;
    }

    // 清理bdev_io
    spdk_bdev_free_io(bdev_io);

    // 通知请求队列
    RequestQueue* queue = (RequestQueue*)req->m_extension;
    queue->push(req);
}

bool SubmitReadRequest(BlockController* ctrl,
                       AsyncReadRequest* req) {
    int rc = spdk_bdev_read(ctrl->m_ssdSpdkBdev,
                            ctrl->m_ssdSpdkBdevIoChannel,
                            req->m_buffer,
                            req->m_offset,
                            req->m_readSize,
                            SpdkBdevIoCallback,
                            req);

    if (rc != 0) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "Failed to submit read: %d\n", rc);
        return false;
    }
    return true;
}
```

### 4.2 批量读操作

```cpp
bool BatchReadBlocks(BlockController* ctrl,
                     const std::vector<AddressType*>& blocks,
                     std::vector<std::string>& values,
                     std::vector<AsyncReadRequest>& reqs) {
    // 1. 提交所有请求
    for (size_t i = 0; i < blocks.size(); i++) {
        auto* req = &reqs[i];
        req->m_offset = blocks[i][1] * PageSize;  // 获取block地址
        req->m_buffer = values[i].data();
        req->m_readSize = values[i].size();

        if (!SubmitReadRequest(ctrl, req)) {
            return false;
        }
    }

    // 2. 轮询完成
    int completed = 0;
    while (completed < blocks.size()) {
        AsyncReadRequest* req = nullptr;
        if (ctrl->m_submittedSubIoRequests.try_pop(req)) {
            if (!req->m_success) {
                return false;
            }
            completed++;
        } else {
            spdk_thread_poll(ctrl->m_spdk_thread, 0, 0);
        }
    }

    return true;
}
```

## 五、SPTAG中SPDK的集成

### 5.1 SPDKIO封装

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h:196-239`

```cpp
class SPDKIO : public Helper::KeyValueIO {
private:
    BlockController m_pBlockController;

public:
    SPDKIO(SPANN::Options& p_opt) {
        // 初始化BlockController
        if (!m_pBlockController.Initialize(p_opt)) {
            SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
                "Fail to Initialize SPDK!\n");
            return;
        }
        m_shutdownCalled = false;
    }

    ErrorCode Get(const SizeType key, std::string* value,
                  const std::chrono::microseconds& timeout,
                  std::vector<Helper::AsyncReadRequest>* reqs) override {
        if (key >= m_pBlockMapping.R()) return ErrorCode::Fail;

        // 读取blocks
        if (m_pBlockController.ReadBlocks((AddressType*)At(key),
                                         value, timeout, reqs)) {
            return ErrorCode::Success;
        }
        return ErrorCode::Fail;
    }
};
```

### 5.2 BlockController初始化

**代码位置**: `AnnService/inc/Core/SPANN/ExtraSPDKController.h:90`

```cpp
bool Initialize(SPANN::Options& p_opt) {
    // 1. 设置环境变量
    setenv("SPFRESH_SPDK_USE_SSD_IMPL", "1", 1);

    // 2. 获取配置
    const char* conf = getenv("SPFRESH_SPDK_CONF");
    if (!conf) {
        conf = p_opt.m_spdkConf.c_str();
    }

    m_ssdSpdkBdevName = getenv("SPFRESH_SPDK_BDEV");

    // 3. 启动SPDK线程
    m_ssdSpdkThreadStartFailed = false;
    m_ssdSpdkThreadReady = false;

    pthread_create(&m_ssdSpdkTid, NULL, InitializeSpdk, this);

    // 4. 等待就绪
    while (!m_ssdSpdkThreadReady && !m_ssdSpdkThreadStartFailed) {
        sleep(1);
    }

    if (m_ssdSpdkThreadStartFailed) {
        return false;
    }

    // 5. 加载block pool
    LoadBlockPool(prefix, startNumBlocks, allowinit);

    return true;
}
```

## 六、实践练习

### 练习1：配置SPDK环境

**任务**：完成SPDK的配置和编译

```bash
# 1. 安装依赖
sudo apt install -y git gcc g++ nasm libaio-dev \
    libssl-dev libuuid-dev python3 python3-pip

# 2. 配置hugepages
sudo sh -c 'echo 2048 > /sys/kernel/mm/hugepages/hugepages-2048kB/nr_hugepages'

# 3. 克隆SPDK
git clone https://github.com/spdk/spdk.git
cd spdk

# 4. 配置和编译
./configure --with-fio=/path/to/fio \
           --with-vhost --with-rdma
make

# 5. 运行测试
./test/spdk_dd/spdk_dd /dev/nvme0n1 -s 4096 -c 1M -w
```

### 练习2：实现简单的SPDK应用

**任务**：实现一个使用SPDK读取SSD的程序

```cpp
#include "spdk/env.h"
#include "spdk/bdev.h"

void read_complete(struct spdk_bdev_io *bdev_io, bool success, void *cb_arg) {
    // TODO: 处理读完成
    spdk_bdev_free_io(bdev_io);
}

int main() {
    // TODO: 初始化SPDK
    // TODO: 打开bdev
    // TODO: 提交读请求
    // TODO: 轮询完成
    // TODO: 清理资源
}
```

### 练习3：性能对比

**任务**：对比SPDK和标准Linux IO的性能

```cpp
void BenchmarkSPDKvsAIO(const char* device, int num_reads) {
    // SPDK版本
    auto spdk_time = MeasureSPDK(device, num_reads);

    // Linux AIO版本
    auto aio_time = MeasureAIO(device, num_reads);

    std::cout << "SPDK: " << spdk_time << " us\n";
    std::cout << "AIO:  " << aio_time << " us\n";
    std::cout << "Speedup: " << (double)aio_time / spdk_time << "x\n";
}
```

## 七、总结与思考

### 关键要点

1. **SPDK**绕过内核，实现用户态直接访问
2. **Hugepages**减少TLB miss，提高性能
3. **轮询模式**避免中断开销
4. **bdev抽象**统一不同存储设备

### 思考题

1. SPDK在什么场景下最有优势？
   - 提示：延迟敏感、高IOPS

2. 为什么SPDK需要轮询而不是中断？
   - 提示：中断开销、延迟

3. SPDK的局限性是什么？
   - 提示：CPU占用、兼容性

### 明天预告

明天我们将深入探讨：
- **SPDK中的内存池管理**
- **Buffer管理优化**
- **Zero-copy技术**
- **NUMA感知的内存分配**

## 扩展阅读

- [SPDK官方网站](https://spdk.io/)
- [SPDK GitHub](https://github.com/spdk/spdk)
- [NVMe规范](https://nvmexpress.org/specifications/)
- SPTAG SPDK集成：`AnnService/inc/Core/SPANN/ExtraSPDKController.h`

---

**课程提醒**：SPDK是当前最前沿的用户态存储技术，理解其设计思想对掌握高性能存储系统至关重要。建议花时间搭建SPDK环境并实际运行示例程序。

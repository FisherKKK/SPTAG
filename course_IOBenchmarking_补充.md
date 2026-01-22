# IO性能基准测试 - 从理论到实战

## 课程目标

通过本课程，你将：
1. 理解IO性能测试的核心指标
2. 掌握基准测试的设计原则
3. 学习使用fio、iometer等专业工具
4. 实战：构建自定义IO测试框架

## 一、IO性能核心指标

### 1.1 吞吐量 vs 延迟

**吞吐量 (Throughput)**：
```cpp
// 吞吐量 = 数据量 / 时间
double CalculateThroughput(uint64_t bytes_transferred,
                          double seconds) {
    return bytes_transferred / seconds;  // MB/s
}

// 示例: 读写1GB数据，耗时2秒
// 吞吐量 = 1024 MB / 2 s = 512 MB/s
```

**延迟 (Latency)**：
```cpp
// 延迟 = 单个IO请求的响应时间
double CalculateLatency(std::chrono::nanoseconds duration,
                       int num_operations) {
    return duration.count() / num_operations;  // 纳秒/操作
}

// 延迟类型:
// - 平均延迟 (Average Latency)
// - 中位数延迟 (Median, P50)
// - P99延迟 (99th percentile)
// - P999延迟 (99.9th percentile)
// - 最大延迟 (Max Latency)
```

**IOPS (Input/Output Operations Per Second)**：
```cpp
// IOPS = 操作数 / 时间
double CalculateIOPS(int num_operations, double seconds) {
    return num_operations / seconds;
}

// IOPS与吞吐量的关系:
// 吞吐量 = IOPS × 块大小
// IOPS = 吞吐量 / 块大小

// 示例:
// - 4KB随机读: 100K IOPS × 4KB = 400 MB/s
// - 1MB顺序读: 10K IOPS × 1MB = 10 GB/s
```

### 1.2 队列深度 (Queue Depth)

**什么是队列深度？**

```
应用程序          块层            NVMe设备
   |               |                |
   |--请求1--------|--------|       |
   |--请求2--------|--------|       |
   |--请求3--------|--------|--队列|
   |--请求4--------|--------|--队列|
   |               |        |  深度=4
   |--请求5--------|--------|-------|
   |--请求6--------|--------|-------|
```

```cpp
// SPTAG中的队列深度配置
**代码位置**: `AnnService/inc/Core/SPANN/Options.h` (推断)

struct SPANNOptions {
    int m_iodepth;              // IO队列深度
    static const int DEFAULT_IODEPTH = 64;

    // 队列深度选择指南:
    // - 低延迟场景: 16-32
    // - 高吞吐场景: 64-128
    // - NVMe SSD: 64-256
    // - SATA SSD: 32-64
};
```

**队列深度对性能的影响**：

```cpp
void QueueDepthBenchmark(const char* device) {
    std::vector<int> queue_depths = {1, 4, 16, 32, 64, 128};

    for (int qd : queue_depths) {
        auto start = std::chrono::high_resolution_clock::now();

        // 提交qd个并发IO请求
        for (int i = 0; i < qd; i++) {
            SubmitAsyncRead(device, offset + i * 4096, 4096);
        }

        // 等待所有完成
        WaitForCompletion(qd);

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        double iops = (qd * 1000.0) / duration;
        double latency_us = (duration * 1000.0) / qd;

        std::cout << "QD " << qd
                  << ": IOPS=" << iops
                  << ", Latency=" << latency_us << "us\n";
    }
}

// 预期结果:
// QD 1:   5K IOPS,   200us
// QD 4:   18K IOPS,  222us  (开始并行)
// QD 16:  50K IOPS,  320us  (接近饱和)
// QD 32:  60K IOPS,  533us
// QD 64:  65K IOPS,  985us  (边际效应递减)
// QD 128: 66K IOPS,  1939us (几乎无提升)
```

## 二、FIO工具详解

### 2.1 FIO基础用法

**安装FIO**：
```bash
# Ubuntu/Debian
apt-get install fio

# CentOS/RHEL
yum install fio

# macOS
brew install fio
```

**基础测试**：
```bash
# 顺序读测试
fio --name=seq_read \
    --filename=/dev/nvme0n1 \
    --rw=read \
    --bs=1M \
    --size=10G \
    --iodepth=64 \
    --direct=1 \
    --numjobs=1 \
    --time_based \
    --runtime=60 \
    --group_reporting

# 关键参数:
# --rw=read: 顺序读
# --bs=1M: 块大小1MB
# --iodepth=64: 队列深度64
# --direct=1: 使用Direct IO (绕过页缓存)
# --numjobs=1: 1个任务线程
```

### 2.2 不同负载模式

**随机读**：
```bash
fio --name=randread \
    --filename=/dev/nvme0n1 \
    --rw=randread \
    --bs=4k \
    --iodepth=64 \
    --direct=1 \
    --numjobs=16 \
    --runtime=60 \
    --group_reporting

# 预期结果 (Intel Optane P4800X):
// READ: bw=1500MiB/s, IOPS=384K, lat=165us
```

**随机写**：
```bash
fio --name=randwrite \
    --filename=/dev/nvme0n1 \
    --rw=randwrite \
    --bs=4k \
    --iodepth=64 \
    --direct=1 \
    --numjobs=16 \
    --runtime=60 \
    --group_reporting

# 预期结果:
// WRITE: bw=800MiB/s, IOPS=204K, lat=312us
```

**混合读写 (70/30)**：
```bash
fio --name=mix \
    --filename=/dev/nvme0n1 \
    --rw=randrw \
    --rwmixread=70 \
    --bs=4k \
    --iodepth=64 \
    --direct=1 \
    --numjobs=16 \
    --runtime=60 \
    --group_reporting
```

### 2.3 FIO结果解读

```
randread: (groupid=0, jobs=16): err= 0: pid=12345: Fri Jan 22 10:30:45 2026
  read: IOPS=384k, BW=1500MiB/s (1573MB/s)(89.5GiB/61201msec)
    slat (nsec): min=1200, max=85000, avg=2500, stdev=800
    clat (usec): min=45, max=850, avg=165.32, stdev=28.45
     lat (usec): min=48, max=852, avg=167.82, stdev=28.51
    clat percentiles (usec):
     |  1.00th=[   90],  5.00th=[  100], 10.00th=[  110],
     | 20.00th=[  120], 30.00th=[  130], 40.00th=[  140],
     | 50.00th=[  150], 60.00th=[  160], 70.00th=[  170],
     | 80.00th=[  180], 90.00th=[  200], 95.00th=[  220],
     | 99.00th=[  280], 99.50th=[  320], 99.90th=[  420],
     | 99.95th=[  480], 99.99th=[  650]
   bw (  MiB/s): min= 1400, max= 1600, per=93.75, avg=1492, stdev= 2.91, samples=2384
   iops        : min=358400, max=409600, avg=382880, stdev= 7.38, samples=2384

**关键字段解释**:
- IOPS=384k: 每秒384K次IO操作
- BW=1500MiB/s: 带宽1500 MiB/秒
- slat (submission latency): 提交延迟 (纳秒级)
- clat (completion latency): 完成延迟 (微秒级)
- lat = slat + clat: 总延迟
- P50 (50th percentile): 50%的请求延迟低于150us
- P99 (99th percentile): 99%的请求延迟低于280us
- P99.9: 99.9%的请求延迟低于420us
```

## 三、SPTAG中的IO测试框架

### 3.1 IO性能统计类

**代码位置**: `AnnService/inc/Core/Common/IOStatistics.h` (推断)

```cpp
namespace SPTAG {
    namespace COMMON {
        class IOStatistics {
        private:
            std::atomic<uint64_t> m_total_ios{0};
            std::atomic<uint64_t> m_total_bytes{0};
            std::atomic<uint64_t> m_total_latency_us{0};

            std::atomic<uint64_t> m_read_ios{0};
            std::atomic<uint64_t> m_write_ios{0};

            // 延迟直方图
            std::array<std::atomic<uint64_t>, 10> m_latency_buckets;
            // 0-10us, 10-50us, 50-100us, 100-500us, 500-1ms,
            // 1-5ms, 5-10ms, 10-50ms, 50-100ms, >100ms

        public:
            void RecordIO(size_t bytes,
                         std::chrono::microseconds latency,
                         bool is_read) {
                // 更新统计
                m_total_ios.fetch_add(1, std::memory_order_relaxed);
                m_total_bytes.fetch_add(bytes, std::memory_order_relaxed);
                m_total_latency_us.fetch_add(latency.count(),
                                            std::memory_order_relaxed);

                if (is_read) {
                    m_read_ios.fetch_add(1, std::memory_order_relaxed);
                } else {
                    m_write_ios.fetch_add(1, std::memory_order_relaxed);
                }

                // 更新延迟直方图
                int bucket = GetLatencyBucket(latency.count());
                m_latency_buckets[bucket].fetch_add(1,
                                                   std::memory_order_relaxed);
            }

            void PrintReport() const {
                uint64_t total_ios = m_total_ios.load(std::memory_order_relaxed);
                uint64_t total_bytes = m_total_bytes.load(std::memory_order_relaxed);
                uint64_t total_latency = m_total_latency_us.load(std::memory_order_relaxed);

                if (total_ios == 0) return;

                double avg_latency_us = (double)total_latency / total_ios;

                std::cout << "=== IO Statistics ===\n";
                std::cout << "Total IOs: " << total_ios << "\n";
                std::cout << "Read IOs: " << m_read_ios << "\n";
                std::cout << "Write IOs: " << m_write_ios << "\n";
                std::cout << "Total Bytes: " << total_bytes / (1024*1024) << " MB\n";
                std::cout << "Avg Latency: " << avg_latency_us << " us\n";

                // 计算IOPS和吞吐量
                // 需要记录开始时间
                // double iops = total_ios / elapsed_seconds;
                // double throughput = (total_bytes / 1024.0 / 1024.0) / elapsed_seconds;

                std::cout << "\nLatency Distribution:\n";
                PrintLatencyDistribution();
            }

        private:
            int GetLatencyBucket(int64_t latency_us) {
                if (latency_us < 10) return 0;
                if (latency_us < 50) return 1;
                if (latency_us < 100) return 2;
                if (latency_us < 500) return 3;
                if (latency_us < 1000) return 4;
                if (latency_us < 5000) return 5;
                if (latency_us < 10000) return 6;
                if (latency_us < 50000) return 7;
                if (latency_us < 100000) return 8;
                return 9;
            }

            void PrintLatencyDistribution() const {
                uint64_t total = m_total_ios.load(std::memory_order_relaxed);

                const char* labels[] = {
                    "0-10us", "10-50us", "50-100us", "100-500us",
                    "500-1ms", "1-5ms", "5-10ms", "10-50ms",
                    "50-100ms", ">100ms"
                };

                for (int i = 0; i < 10; i++) {
                    uint64_t count = m_latency_buckets[i].load(
                        std::memory_order_relaxed);
                    double pct = (count * 100.0) / total;
                    std::cout << labels[i] << ": "
                              << count << " (" << pct << "%)\n";
                }
            }
        };
    }
}
```

### 3.2 自定义IO测试框架

```cpp
class IOBenchmark {
private:
    std::string m_device_path;
    int m_fd;
    IOStatistics m_stats;
    std::chrono::system_clock::time_point m_start_time;

public:
    bool Initialize(const std::string& device) {
        m_device_path = device;

        // 打开设备 (O_DIRECT用于Direct IO)
        m_fd = open(device.c_str(), O_RDWR | O_DIRECT | O_NOATIME);
        if (m_fd < 0) {
            std::cerr << "Failed to open device: " << device << "\n";
            return false;
        }

        m_start_time = std::chrono::system_clock::now();
        return true;
    }

    struct BenchmarkResult {
        double iops;
        double throughput_mb;
        double avg_latency_us;
        double p50_latency_us;
        double p99_latency_us;
        double p999_latency_us;
    };

    BenchmarkResult RunRandomReadBenchmark(int num_ops,
                                          size_t block_size,
                                          int queue_depth,
                                          int duration_sec) {
        // 分配对齐的buffer
        void* buffer = nullptr;
        if (posix_memalign(&buffer, 512, block_size) != 0) {
            throw std::runtime_error("Failed to allocate aligned buffer");
        }

        std::vector<std::chrono::microseconds> latencies;
        latencies.reserve(num_ops);

        auto start_time = std::chrono::system_clock::now();
        auto end_time = start_time + std::chrono::seconds(duration_sec);

        int completed = 0;
        std::vector<uint64_t> offsets(queue_depth);

        // 初始化随机偏移
        std::random_device rd;
        std::mt19937 gen(rd());
        std::uniform_int_distribution<uint64_t> dis(0, 100ULL * 1024 * 1024 * 1024);

        // 使用io_uring进行异步IO
        struct io_uring ring;
        io_uring_queue_init(queue_depth * 2, &ring, 0);

        while (completed < num_ops &&
               std::chrono::system_clock::now() < end_time) {

            // 提交队列深度数量的请求
            int pending = 0;
            for (int i = 0; i < queue_depth && completed + pending < num_ops; i++) {
                struct io_uring_sqe* sqe = io_uring_get_sqe(&ring);
                if (!sqe) break;

                offsets[i] = dis(gen);  // 随机偏移

                io_uring_prep_read(sqe, m_fd, buffer, block_size, offsets[i]);
                io_uring_sqe_set_data(sqe, (void*)(intptr_t)i);
                pending++;
            }

            io_uring_submit(&ring);

            // 等待完成
            for (int i = 0; i < pending; i++) {
                struct io_uring_cqe* cqe;
                if (io_uring_wait_cqe(&ring, &cqe) < 0) {
                    break;
                }

                auto req_start = std::chrono::system_clock::now();

                // 记录延迟 (简化版，实际需要记录请求提交时间)
                auto latency = std::chrono::duration_cast<std::chrono::microseconds>(
                    std::chrono::system_clock::now() - req_start);
                latencies.push_back(latency);

                m_stats.RecordIO(block_size, latency, true);

                io_uring_cqe_seen(&ring, cqe);
                completed++;
            }
        }

        io_uring_queue_exit(&ring);
        free(buffer);

        // 计算结果
        auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::system_clock::now() - start_time).count();

        BenchmarkResult result;
        result.iops = (completed * 1000.0) / elapsed;

        std::sort(latencies.begin(), latencies.end());
        result.avg_latency_us = std::accumulate(
            latencies.begin(), latencies.end(), 0.0) / latencies.size();
        result.p50_latency_us = latencies[latencies.size() * 0.5].count();
        result.p99_latency_us = latencies[latencies.size() * 0.99].count();
        result.p999_latency_us = latencies[latencies.size() * 0.999].count();
        result.throughput_mb = (completed * block_size / 1024.0 / 1024.0) /
                              (elapsed / 1000.0);

        return result;
    }

    ~IOBenchmark() {
        if (m_fd >= 0) {
            close(m_fd);
        }
        m_stats.PrintReport();
    }
};
```

## 四、高级基准测试技巧

### 4.1 预热 (Warm-up)

**为什么需要预热？**

```
冷启动状态:
- 缓存为空
- SSD控制器缓存为空
- GC (Garbage Collection) 未运行
- 性能偏低

预热后状态:
- 缓存已填充
- GC进入稳定状态
- 性能达到稳定水平
```

**实现预热**：

```cpp
class WarmedUpBenchmark {
public:
    void WarmupDevice(const std::string& device,
                     size_t warmup_size_gb) {
        std::cout << "Warming up device...\n";

        void* buffer = nullptr;
        size_t block_size = 1024 * 1024;  // 1MB
        posix_memalign(&buffer, 512, block_size);

        int fd = open(device.c_str(), O_WRONLY | O_DIRECT);
        if (fd < 0) {
            perror("open");
            return;
        }

        // 写入整个设备范围
        size_t total_blocks = (warmup_size_gb * 1024) * 3;
        for (size_t i = 0; i < total_blocks; i++) {
            pwrite(fd, buffer, block_size, i * block_size);
        }

        close(fd);
        free(buffer);

        std::cout << "Warmup complete.\n";
    }

    void RunBenchmark() {
        // 1. 预热
        WarmupDevice("/dev/nvme0n1", 100);

        // 2. 等待稳定
        std::this_thread::sleep_for(std::chrono::seconds(10));

        // 3. 运行实际测试
        auto result = RunActualTest();

        std::cout << "Benchmark result: " << result.iops << " IOPS\n";
    }
};
```

### 4.2 稳定性测试

**长时间稳定性测试**：

```cpp
void StabilityTest(const std::string& device, int hours) {
    IOBenchmark benchmark;
    benchmark.Initialize(device);

    std::vector<double> iops_history;
    auto end_time = std::chrono::system_clock::now() +
                   std::chrono::hours(hours);

    int iteration = 0;
    while (std::chrono::system_clock::now() < end_time) {
        // 每5分钟测试一次
        auto result = benchmark.RunRandomReadBenchmark(
            10000, 4096, 64, 300);  // 5分钟测试

        iops_history.push_back(result.iops);

        std::cout << "Iteration " << iteration
                  << ": IOPS=" << result.iops
                  << ", P99=" << result.p99_latency_us << "us\n";

        iteration++;

        // 检测性能下降
        if (iops_history.size() > 10) {
            double avg = std::accumulate(iops_history.end() - 10,
                                        iops_history.end(), 0.0) / 10;
            double current = iops_history.back();

            if (current < avg * 0.8) {
                std::cout << "WARNING: Performance degradation detected!\n";
                std::cout << "Current: " << current
                          << ", Average: " << avg << "\n";
            }
        }
    }

    // 分析性能趋势
    AnalyzeTrend(iops_history);
}
```

### 4.3 压力测试

**寻找系统极限**：

```bash
#!/bin/bash
# stress_test.sh

echo "=== NVMe Stress Test ==="

# 测试1: 极限队列深度
echo "Test 1: Maximum Queue Depth"
for qd in 64 128 256 512 1024; do
    echo "Testing QD=$qd"
    fio --name=test --filename=/dev/nvme0n1 \
        --rw=randread --bs=4k --iodepth=$qd \
        --direct=1 --numjobs=16 --runtime=60 \
        --group_reporting | grep "IOPS"
done

# 测试2: 极限并发度
echo "Test 2: Maximum Concurrency"
for jobs in 1 2 4 8 16 32 64; do
    echo "Testing jobs=$jobs"
    fio --name=test --filename=/dev/nvme0n1 \
        --rw=randread --bs=4k --iodepth=64 \
        --direct=1 --numjobs=$jobs --runtime=60 \
        --group_reporting | grep "IOPS"
done

# 测试3: 混合负载压力
echo "Test 3: Mixed Workload Stress"
for read_pct in 100 90 70 50 30 10 0; do
    echo "Testing read=$read_pct%"
    fio --name=test --filename=/dev/nvme0n1 \
        --rw=randrw --rwmixread=$read_pct --bs=4k \
        --iodepth=64 --direct=1 --numjobs=16 \
        --runtime=60 --group_reporting | grep "IOPS"
done
```

## 五、SPTAG特定IO测试

### 5.1 模拟SPANN查询负载

```cpp
class SPANNQueryBenchmark {
private:
    // 模拟SPANN查询的IO模式
    // 1. 读取head向量 (内存)
    // 2. 读取posting lists (SSD, 随机读)
    // 3. 读取向量数据 (SSD, 顺序/随机混合)

public:
    struct QueryPattern {
        int num_posting_lists;      // 需要读取的posting list数量
        int vectors_per_list;       // 每个list的向量数
        size_t vector_dim;          // 向量维度
        size_t vector_size;         // 向量大小 (字节)
    };

    void SimulateQueryIO(const QueryPattern& pattern,
                        const std::string& ssd_path) {
        // 假设:
        // - posting list元数据: 4KB
        // - 每个向量: dim * 4 字节 (float32)

        size_t posting_list_size = 4096;
        size_t vector_data_size = pattern.vector_dim * sizeof(float);

        std::vector<uint64_t> offsets;
        std::vector<size_t> sizes;

        // 生成posting list偏移
        for (int i = 0; i < pattern.num_posting_lists; i++) {
            uint64_t offset = GenerateRandomOffset(ssd_path);
            offsets.push_back(offset);
            sizes.push_back(posting_list_size);
        }

        // 生成向量数据偏移
        for (int i = 0; i < pattern.num_posting_lists; i++) {
            for (int j = 0; j < pattern.vectors_per_list; j++) {
                uint64_t offset = GenerateRandomOffset(ssd_path);
                offsets.push_back(offset);
                sizes.push_back(vector_data_size);
            }
        }

        // 执行IO
        auto start = std::chrono::high_resolution_clock::now();

        for (size_t i = 0; i < offsets.size(); i++) {
            ReadAsync(ssd_path, offsets[i], sizes[i]);
        }

        WaitForAllComplete();

        auto end = std::chrono::high_resolution_clock::now();
        auto latency = std::chrono::duration_cast<std::chrono::microseconds>(
            end - start).count();

        std::cout << "Simulated query IO latency: " << latency << " us\n";
    }

    void BenchmarkQueryPatterns() {
        // 测试不同查询模式
        std::vector<QueryPattern> patterns = {
            {5, 10, 128, 512},     // 轻量级查询
            {20, 50, 128, 512},    // 中等查询
            {50, 100, 128, 512},   // 重度查询
        };

        for (const auto& pattern : patterns) {
            std::cout << "Testing pattern: "
                      << pattern.num_posting_lists << " lists, "
                      << pattern.vectors_per_list << " vectors/list\n";

            SimulateQueryIO(pattern, "/mnt/ssd/spann_index");
        }
    }
};
```

### 5.2 批量插入性能测试

```cpp
class SPANNInsertBenchmark {
public:
    void BenchmarkBatchInsert(int batch_size, int num_batches) {
        SPANN::Index index;
        index.Initialize("spann_config.json");

        std::vector<float> vectors(128 * batch_size);
        GenerateRandomVectors(vectors.data(), 128, batch_size);

        std::vector<double> latencies;

        for (int b = 0; b < num_batches; b++) {
            auto start = std::chrono::high_resolution_clock::now();

            // 批量插入
            index.AddBatch(vectors.data(), batch_size);

            // 等待flush完成
            index.WaitForFlush();

            auto end = std::chrono::high_resolution_clock::now();
            auto latency = std::chrono::duration_cast<std::chrono::milliseconds>(
                end - start).count();

            latencies.push_back(latency);

            std::cout << "Batch " << b
                      << ": " << latency << " ms, "
                      << (batch_size * 1000.0 / latency) << " vectors/sec\n";
        }

        // 统计
        std::sort(latencies.begin(), latencies.end());
        std::cout << "\nInsert Performance:\n";
        std::cout << "P50: " << latencies[latencies.size() * 0.5] << " ms\n";
        std::cout << "P99: " << latencies[latencies.size() * 0.99] << " ms\n";
    }
};
```

## 六、实战练习

### 练习1: 对比不同块大小

```bash
#!/bin/bash
# block_size_comparison.sh

echo "=== Block Size Comparison ==="

for bs in 512 1k 2k 4k 8k 16k 32k 64k 128k 256k 512k 1M; do
    echo "Testing block size: $bs"

    fio --name=test \
        --filename=/dev/nvme0n1 \
        --rw=randread \
        --bs=$bs \
        --iodepth=64 \
        --direct=1 \
        --numjobs=16 \
        --runtime=60 \
        --group_reporting \
        | grep -E "(IOPS|BW)"
done

# 预期结果分析:
# - 小块 (512B-4K): 高IOPS，低吞吐量
# - 中等块 (8K-64K): 平衡
# - 大块 (128K-1M): 低IOPS，高吞吐量
```

### 练习2: 实现自定义基准测试

```cpp
class CustomIOBenchmark {
public:
    void Run() {
        // TODO: 实现
        // 1. 设备初始化
        // 2. 预热
        // 3. 运行测试
        // 4. 收集统计
        // 5. 生成报告
    }
};
```

### 练习3: 性能回归测试

```bash
#!/bin/bash
# regression_test.sh

# 保存baseline性能
BASELINE_IOPS=384000

# 运行测试
RESULT=$(fio --name=test --filename=/dev/nvme0n1 \
    --rw=randread --bs=4k --iodepth=64 \
    --direct=1 --numjobs=16 --runtime=60 \
    --group_reporting | grep "IOPS" | awk '{print $3}')

CURRENT_IOPS=$(echo $RESULT | sed 's/k//')
CURRENT_IOPS=${CURRENT_IOPS}000

# 对比
if (( $(echo "$CURRENT_IOPS < $BASELINE_IOPS * 0.95" | bc -l) )); then
    echo "REGRESSION: Performance dropped by more than 5%!"
    echo "Baseline: $BASELINE_IOPS"
    echo "Current: $CURRENT_IOPS"
    exit 1
else
    echo "Performance OK: $CURRENT_IOPS IOPS"
fi
```

## 七、总结

### 关键要点

1. **吞吐量、延迟、IOPS**是IO性能的三大指标
2. **FIO**是行业标准测试工具
3. **队列深度**对性能有显著影响
4. **预热**和**稳定性测试**必不可少
5. **模拟实际负载**才能得到真实性能

### 测试清单

```markdown
## IO测试检查清单

### 测试前:
- [ ] 设备已正确挂载
- [ ] 关闭不必要的后台服务
- [ ] 设置CPU affinity
- [ ] 配置hugepages (SPDK)
- [ ] 记录系统配置

### 测试中:
- [ ] 预热设备
- [ ] 测试不同队列深度
- [ ] 测试不同块大小
- [ ] 测试混合负载
- [ ] 记录P50/P99/P999延迟

### 测试后:
- [ ] 保存原始数据
- [ ] 生成可视化图表
- [ ] 对比baseline
- [ ] 记录异常情况
```

### 扩展资源

- [FIO Documentation](https://fio.readthedocs.io/)
- [SPDK Performance Tips](https://spdk.io/doc/performance_tips.html)
- [NVMe Measurement Specification](https://nvmexpress.org/wp-content/uploads/NVM_Express_Measurement_Specification_1.0.pdf)

---

**课程提醒**: IO性能测试是优化的基础，没有准确的测量就无法进行有效的优化。掌握基准测试方法将帮助你做出数据驱动的决策。

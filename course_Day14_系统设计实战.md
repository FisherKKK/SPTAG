# Day 14: 系统设计实战与故障排查 - Real-world Deployment

## 课程目标

通过今天的学习，你将：
1. 完成完整的向量搜索系统设计
2. 掌握生产环境部署流程
3. 学习故障排查与调试技巧
4. 了解进阶学习路径

## 一、完整系统设计

### 1.1 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    客户端层                          │
│  Web UI / API / Mobile App                              │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────┴─────────────────────────────┐
│                  服务层 (Load Balancer)             │
│  HAProxy / Nginx / Envoy                                │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────┴─────────────────────────────┐
│                  应用层 (API Server)                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │ Search API  │  │  Insert API │  │  Admin API  │    │
│  └─────────────┘  └─────────────┘  └─────────────┘    │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────┴─────────────────────────────┐
│                  SPTAG 引擎层                         │
│  ┌──────────────────────────────────────────────┐    │
│  │  SPANN Index                                │    │
│  │  ├─ Head Index (内存, BKT树 + RNG图)         │    │
│  │  ├─ SSD Posting Lists (SSD存储)             │    │
│  │  ├─ LRU Cache (16GB)                        │    │
│  │  └─ SPDK / io_uring IO                       │    │
│  └──────────────────────────────────────────────┘    │
└───────────────────────┬─────────────────────────────┘
                        │
┌───────────────────────┴─────────────────────────────┐
│                  存储层                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │ NVMe SSD 1  │  │ NVMe SSD 2  │  │ NVMe SSD 3  │    │
│  │ (热数据)    │  │ (温数据)    │  │ (冷数据)    │    │
│  └─────────────┘  └─────────────┘  └─────────────┘    │
└─────────────────────────────────────────────────────┘
```

### 1.2 配置文件

**完整配置示例**：

```ini
# sptag_config.ini

[Base]
ValueType=Float
DistCalcMethod=L2
IndexAlgoType=SPANN
Dim=128
VectorPath=/data/vectors.bin
VectorType=DEFAULT
QueryPath=/data/queries.bin
IndexDirectory=/data/sptag_index

[SelectHead]
isExecute=true
TreeNumber=1
BKTKmeansK=32
BKTLeafSize=8
SamplesNumber=1000
SelectThreshold=10
SplitFactor=6
Ratio=0.2
NumberOfThreads=16

[BuildHead]
isExecute=true
NeighborhoodSize=32
TPTNumber=32
TPTLeafSize=2000
MaxCheck=16324
MaxCheckForRefineGraph=16324
RefineIterations=3
NumberOfThreads=16

[BuildSSDIndex]
isExecute=true
BuildSsdIndex=true
InternalResultNum=64
ReplicaCount=8
PostingPageLimit=12
NumberOfThreads=16

[Search]
MaxCheck=8192
InternalResultNum=128
SearchPostingPageLimit=12
NumberOfThreads=32

[SSD]
CacheSize=16
CacheShards=32
IOThreads=16
IOTimeout=1000000
```

### 1.3 部署脚本

**Docker部署**：

```dockerfile
# Dockerfile
FROM ubuntu:22.04

# 安装依赖
RUN apt-get update && apt-get install -y \
    cmake \
    g++ \
    libboost-all-dev \
    libaio-dev \
    libnuma-dev \
    python3 \
    python3-pip

# 安装Python包
RUN pip3 install numpy

# 复制SPTAG
COPY . /sptag
WORKDIR /sptag

# 构建SPTAG
RUN mkdir build && cd build && \
    cmake -DSPDK=OFF -DROCKSDB=OFF -DGPU=OFF .. && \
    make -j$(nproc)

# 复制配置和数据
COPY sptag_config.ini /data/sptag_config.ini
COPY vectors.bin /data/vectors.bin

# 暴露端口
EXPOSE 8080

# 启动服务
CMD ["./Release/server", "-p", "8080", "-x", "/data/sptag_index"]
```

**docker-compose.yml**：

```yaml
version: '3.8'

services:
  sptag-node-1:
    build: .
    ports:
      - "8080:8080"
    volumes:
      - /mnt/nvme0/sptag:/data
      - ./sptag_config.ini:/app/config.ini
    deploy:
      resources:
        limits:
          cpus: '16'
          memory: 128G
        reservations:
          cpus: '8'
          memory: 64G
    environment:
      - OMP_NUM_THREADS=16
    cap_add:
      - IPC_LOCK
      - SYS_ADMIN

  sptag-node-2:
    # 类似配置...

  load-balancer:
    image: haproxy:2.4
    ports:
      - "80:80"
    volumes:
      - ./haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg
```

## 二、性能测试与基准

### 2.1 基准测试脚本

**Python脚本**：

```python
#!/usr/bin/env python3
import numpy as np
import time
import sptag

class PerformanceBenchmark:
    def __init__(self, index_dir):
        self.index = sptag.Index("BKT", "Float")
        self.index.Load(index_dir)

    def benchmark_search(self, queries, k=100):
        """基准测试: 搜索延迟"""
        latencies = []

        for query in queries:
            start = time.time()
            results = self.index.SearchVector(query, k)
            end = time.time()

            latencies.append((end - start) * 1e6)  # 微秒

        return {
            "p50": np.percentile(latencies, 50),
            "p95": np.percentile(latencies, 95),
            "p99": np.percentile(latencies, 99),
            "avg": np.mean(latencies)
        }

    def benchmark_throughput(self, queries, duration_sec=60):
        """吞吐量测试"""
        results = []
        start_time = time.time()
        total_queries = 0

        while (time.time() - start_time) < duration_sec:
            for query in queries:
                self.index.SearchVector(query, 100)
                total_queries += 1

        elapsed = time.time() - start_time
        qps = total_queries / elapsed

        return {
            "qps": qps,
            "total_queries": total_queries,
            "duration": elapsed
        }

    def run_full_benchmark(self):
        """完整基准测试"""
        print("=== SPTAG Performance Benchmark ===")

        # 1. 生成测试数据
        queries = np.random.randn(1000, 128).astype(np.float32)

        # 2. 搜索延迟测试
        print("\n1. Search Latency Test:")
        latencies = self.benchmark_search(queries)
        for metric, value in latencies.items():
            print(f"  {metric}: {value:.2f} us")

        # 3. 吞吐量测试
        print("\n2. Throughput Test:")
        throughput = self.benchmark_throughput(queries, duration_sec=30)
        print(f"  QPS: {throughput['qps']:.2f}")

        # 4. 召回率测试
        print("\n3. Recall Test:")
        recall = self.test_recall(queries, k=100)
        print(f"  Recall@100: {recall:.2%}")
```

### 2.2 性能调优检查清单

```markdown
## 性能优化检查清单

### 1. 硬件层
- [ ] NVMe SSD配置正确
- [ ] NUMA均衡
- [ ] CPU性能模式开启
- [ ] 内存充足

### 2. 操作系统层
- [ ] Transparent Hugepages启用
- [ ] I/O调度器优化
- [ ] CPU Governor设为performance
- [ ] swappiness降低

### 3. SPTAG配置
- [ ] Head比例优化
- [ ] InternalResultNum调优
- [ ] MaxCheck平衡
- [ ] 缓存大小合适

### 4. 应用层
- [ ] OMP线程数合适
- [ ] 批量大小优化
- [ ] 连接池配置
- [ ] 监控和告警

### 5. 监控指标
- [ ] QPS > 目标值
- [ ] P99延迟 < 目标值
- [ ] 缓存命中率 > 60%
- [ ] CPU使用率 < 80%
- [ ] SSD使用率 < 70%
```

## 三、故障排查指南

### 3.1 常见问题与解决

**问题1: 低QPS**

```bash
# 诊断步骤
1. 检查CPU使用率
   top -H

2. 检查瓶颈在哪
   perf top

3. 检查配置
   # 检查maxcheck是否过小
   # 检查internalResultNum是否过小
   # 检查线程数是否足够

4. 解决方案
   - 增加maxcheck (牺牲一些精度)
   - 增加internalResultNum (牺牲一些速度)
   - 增加OMP线程数
   - 启用缓存
```

**问题2: 高延迟 (P99 > 100ms)**

```bash
# 诊断步骤
1. 开启详细日志
   export SPTAG_LOG_LEVEL=Info

2. 分析延迟组成
   # 检查SearchStats输出
   # m_exLatency: SSD延迟
   # m_diskReadLatency: 磁盘读延迟

3. 定位瓶颈
   - 如果m_exLatency高 → 增加缓存
   - 如果m_diskReadLatency高 → 检查SSD性能
   - 如果m_check很大 → 考虑优化Head索引

4. 解决方案
   - 增大缓存
   - 优化批量IO
   - 考虑数据分层存储
```

**问题3: 内存不足**

```cpp
// 检查内存使用
void PrintMemoryUsage() {
    struct rusage usage;
    getrusage(RUSAGE_SELF, &usage);

    std::cout << "Max RSS: " << usage.ru_maxrss / 1024 / 1024 << " GB\n";

    // 检查hugepages
    std::ifstream hp("/proc/meminfo");
    std::string line;
    while (std::getline(hp, line)) {
        if (line.find("HugePages_") == 0) {
            std::cout << line << "\n";
        }
    }
}

// 解决方案
// 1. 降低head比例
m_options.m_ratio = 0.15;  // 从0.2降到0.15

// 2. 降低缓存大小
m_options.m_cacheSize = 8;  // 从16GB降到8GB

// 3. 增加swap (不推荐)
// 4. 使用SSD交换 (SPDK支持)
```

### 3.2 调试工具

**GDB调试**：

```bash
# 编译debug版本
mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Debug ..
make

# 使用gdb运行
gdb --args ./Release/SPTAGTest

# 常用gdb命令
(gdb) break SPTAG::SPANN::Index::SearchDiskIndex
(gdb) run
(gdb) print p_query.ResultNum()
(gdb) bt  # 查看调用栈
(gdb) info locals
```

**Core dump分析**：

```bash
# 启用core dump
ulimit -c unlimited

# 运行程序
./Release/server &

# 崩溃后
gdb ./Release/server core.12345

# 分析
(gdb) bt full
(gdb) info threads
(gdb) thread apply all bt
```

### 3.3 日志分析

**代码位置**: `AnnService/inc/Helper/Logging.h` (推断)

```cpp
class SPTAGLogger {
public:
    static void Log(LogLevel level, const char* format, ...) {
        va_list args;
        va_start(args, format);

        // 格式化日志
        char buffer[4096];
        vsnprintf(buffer, sizeof(buffer), format, args);

        // 添加时间戳和线程ID
        auto now = std::chrono::system_clock::now();
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
            now.time_since_epoch()) % 1000;

        fprintf(stdout, "[%s][%05d][T%ld] %s\n",
                LogLevelToString(level),
                GetThreadID(),
                ms.count(),
                buffer);

        va_end(args);
    }
};

// 使用示例
SPTAGLIB_LOG(Helper::LogLevel::LL_Info,
    "Search completed: check=%d, results=%d",
    check, result_count);
```

## 四、监控与告警

### 4.1 Prometheus集成

**代码示例**：

```cpp
#include <prometheus/registry.h>
#include <prometheus/counter.h>
#include <prometheus/histogram.h>
#include <prometheus/gauge.h>

class SPTAGMetrics {
private:
    prometheus::Counter& m_search_counter;
    prometheus::Histogram& m_search_latency;
    prometheus::Histogram& m_io_latency;
    prometheus::Gauge& m_cache_size;

public:
    SPTAGMetrics() :
        m_search_counter(prometheus::BuildCounter()
            .Name("sptag_search_total")
            .Register(prometheus::Registry::DefaultRegistry())),
        m_search_latency(prometheus::BuildHistogram()
            .Name("sptag_search_latency_us")
            .Register(prometheus::Registry::DefaultRegistry())),
        m_io_latency(prometheus::BuildHistogram()
            .Name("sptag_io_latency_us")
            .Register(prometheus::Registry::DefaultRegistry())),
        m_cache_size(prometheus::BuildGauge()
            .Name("sptag_cache_size_gb")
            .Register(prometheus::Registry::DefaultRegistry())) {}

    void RecordSearch(uint64_t latency_us) {
        m_search_counter.Increment();
        m_search_latency.Observe(latency_us);
    }

    void RecordIO(uint64_t latency_us) {
        m_io_latency.Observe(latency_us);
    }

    void UpdateCacheSize(double size_gb) {
        m_cache_size.Set(size_gb);
    }

    std::string CollectMetrics() {
        return prometheus::TextSerializer().Serialize(
            prometheus::Registry::DefaultRegistry().Collect());
    }
};
```

### 4.2 告警规则

**Prometheus告警示例**：

```yaml
groups:
  - name: sptag_alerts
    rules:
      # 高延迟告警
      - alert: HighLatency
        expr: histogram_quantile(0.99, sptag_search_latency_us) > 100000
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "P99 latency > 100ms"

      # 低QPS告警
      - alert: LowQPS
        expr: rate(sptag_search_total[5m]) < 100
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "QPS < 100"

      # 缓存命中率低
      - alert: LowCacheHitRate
        expr: rate(sptag_cache_miss[5m]) / rate(sptag_cache_access[5m]) > 0.5
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Cache hit rate < 50%"

      # SSD使用率高
      - alert: HighSSDUsage
        expr: sptag_ssd_usage_bytes / sptag_ssd_total_bytes > 0.8
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "SSD usage > 80%"
```

## 五、课程总结

### 5.1 14天学习回顾

**第1天**: SPANN架构基础 - 混合存储设计
**第2天**: 数据组织与存储 - Posting List和Block管理
**第3天**: 异步IO基础 - Linux AIO与io_uring
**第4天**: Windows IOCP与跨平台设计
**第5天**: 批量IO与并发控制
**第6天**: SPDK入门 - 用户态驱动
**第7天**: SPDK内存管理 - DMA与Buffer池
**第8天**: 压缩与量化技术 - PQ/OPQ/ZSTD
**第9天**: 缓存系统设计 - LRU与多级缓存
**第10天**: SPFresh在线更新 - 增量索引
**第11天**: 性能分析与调优 - Profile与优化
**第12天**: 数据布局优化 - 缓存行对齐与SoA
**第13天**: 高级IO优化 - io_uring与SPDK调优
**第14天**: 系统设计实战 - 部署与故障排查

### 5.2 核心技术栈

```
存储层:
- NVMe SSD (Direct I/O)
- SPDK (用户态驱动)
- io_uring (异步IO)
- Hugepages (内存管理)

索引层:
- SPANN (混合索引)
- BKT/KDT (Head索引)
- RNG (图结构)

优化层:
- SIMD (向量化)
- 缓存 (LRU/Sharded)
- 压缩 (PQ/ZSTD)
- 预取 (Prefetch)

服务层:
- 批量IO
- 并发控制
- NUMA优化
```

## 六、进阶学习路径

### 6.1 深入研究方向

**1. 向量数据库**
- Milvus
- Weaviate
- Qdrant
- Pinecone

**2. 近似最近邻搜索**
- HNSW (Hierarchical Navigable Small World)
- IVF (Inverted File)
- LSH (Locality Sensitive Hashing)

**3. SSD与存储系统**
- Flash存储原理
- FTL (Flash Translation Layer)
- Log-Structured Merge (LSM) Tree
- B+树与Bε树

**4. 高性能系统编程**
- Linux内核IO子系统
- RDMA (Remote Direct Memory Access)
- DPDK (Data Plane Development Kit)

### 6.2 实践项目建议

**项目1: 构建向量搜索引擎**

```markdown
功能需求:
1. 支持1亿128维float向量
2. QPS > 1000, P99延迟 < 50ms
3. 在线插入/删除
4. 分布式部署

技术挑战:
- SPANN参数调优
- 缓存策略设计
- 负载均衡
- 故障恢复
```

**项目2: 性能基准测试**

```markdown
任务:
1. 对比SPTAG与FAISS
2. 测试不同数据集的性能
3. 分析瓶颈
4. 撰写优化报告
```

**项目3: 生产环境部署**

```markdown
任务:
1. Docker容器化
2. Kubernetes编排
3. 监控告警
4. 自动扩缩容
```

### 6.3 推荐资源

**论文**:
- [SPFresh (SOSP 2023)](https://dl.acm.org/doi/10.1145/3600006.3613166)
- [SPANN (NeurIPS 2021)](https://proceedings.neurips.cc/paper/2021/file/hash/4ff8ef3d-db28-4fff-a89b-8744344db545-Paper.pdf)
- [HNSW (TPAMI 2024)](https://arxiv.org/abs/1603.09320)

**开源项目**:
- [SPTAG GitHub](https://github.com/microsoft/SPTAG)
- [FAISS](https://github.com/facebookresearch/faiss)
- [Milvus](https://github.com/milvus-io/milvus)

**书籍**:
- "Designing Data-Intensive Applications" by Martin Kleppmann
- "Systems Performance: Enterprise and the Cloud" by Brendan Gregg
- "The Linux Programming Interface" by Michael Kerrisk

## 七、最后的话

经过14天的深入学习，你已经掌握了：

1. ✅ SPANN的混合索引架构
2. ✅ 异步IO的高级用法
3. ✅ SPDK用户态驱动
4. ✅ 缓存系统的设计与优化
5. ✅ 数据布局和性能优化
6. ✅ 在线索引更新机制
7. ✅ 生产环境部署与故障排查

**继续保持学习的建议**：

1. **动手实践**: 理论结合实践，构建自己的项目
2. **阅读源码**: 深入理解SPTAG的实现细节
3. **关注前沿**: 跟踪最新的研究论文和技术发展
4. **社区参与**: 贡献代码、提问、分享经验

**感谢你完成了这个14天的课程！**

祝你在高性能向量搜索和存储系统的道路上越走越远！

---

**课程提醒**: 学习是一个持续的过程，这是起点而非终点。保持好奇心，继续探索！

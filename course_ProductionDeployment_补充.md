# 生产环境部署指南 - 从开发到生产

## 课程目标

通过本课程，你将：
1. 掌握生产环境部署的最佳实践
2. 学习系统配置和调优
3. 理解监控和故障排查
4. 实战：构建可靠的向量搜索服务

## 一、系统配置

### 1.1 操作系统调优

**内核参数优化**：

```bash
# /etc/sysctl.conf

# 内存优化
vm.swappiness=10                    # 降低swap使用倾向
vm.dirty_ratio=10                   # 脏页比例10%
vm.dirty_background_ratio=5         # 后台清理比例
vm.overcommit_memory=1              # 允许内存超配

# 文件系统优化
fs.file-max=2097152                # 最大文件描述符
fs.aio-max-nr=1048576              # 异步IO最大数

# 网络优化
net.core.somaxconn=65535           # 连接队列长度
net.ipv4.tcp_max_syn_backlog=8192  # SYN队列长度
net.core.netdev_max_backlog=16384  # 网卡队列

# NVMe优化
nvme_core.io_timeout=4294967295    # 无限超时
nvme_core.max_retries=10           # 最大重试次数

# 应用配置
kernel.pid_max=4194303             # 最大PID

# 应用设置
vm.max_map_count=262144            # 内存映射区域
```

**应用配置**：

```bash
# /etc/security/limits.conf

# 为SPTAG服务用户设置限制
sptag soft nofile 65535
sptag hard nofile 65535

sptag soft memlock unlimited
sptag hard memlock unlimited

sptag soft nproc 65535
sptag hard nproc 65535

# 最大内存锁定
* soft memlock unlimited
* hard memlock unlimited
```

### 1.2 Hugepages配置

**2MB Hugepages**：

```bash
# /etc/sysctl.conf
vm.nr_hugepages=2048  # 2048个2MB页面 = 4GB

# 或在GRUB中配置
# /etc/default/grub
GRUB_CMDLINE_LINUX_DEFAULT="
    default_hugepagesz=2M
    hugepagesz=2M
    hugepages=2048
    transparent_hugepage=always
"

# 应用后更新grub
update-grub
reboot

# 验证hugepages
cat /proc/meminfo | grep Huge
HugePages_Total:    2048
HugePages_Free:     2048
HugePages_Rsvd:        0
HugePages_Surp:        0
Hugepagesize:       2048 kB
```

**1GB Hugepages (SPDK)**：

```bash
# GRUB配置
GRUB_CMDLINE_LINUX_DEFAULT="
    default_hugepagesz=1G
    hugepagesz=1G
    hugepages=16
    intel_iommu=on
    iommu=pt
"

# 验证
cat /proc/meminfo | grep Huge
HugePages_Total:      16
HugePages_Free:       16
Hugepagesize:    1048576 kB  # 1GB
```

### 1.3 CPU绑定与亲和性

**进程级CPU绑定**：

```bash
#!/bin/bash
# bind_cpu.sh

# 使用taskset绑定CPU
# taskset -c <CPU列表> <命令>

# 绑定到CPU 0-7
taskset -c 0-7 ./SPTAGService --config config.json

# 或使用numactl
# numactl --cpunodebind=<节点号> --membind=<节点号> <命令>

# 绑定到NUMA节点0
numactl --cpunodebind=0 --membind=0 ./SPTAGService
```

**线程级亲和性**：

```cpp
// 代码位置: AnnService/inc/Core/ThreadEnvironment.h (推断)

namespace SPTAG {
    namespace COMMON {
        class ThreadAffinity {
        public:
            // 设置当前线程的CPU亲和性
            static void SetCurrentThreadAffinity(int cpu_id) {
                cpu_set_t cpuset;
                CPU_ZERO(&cpuset);
                CPU_SET(cpu_id, &cpuset);

                pthread_t current_thread = pthread_self();
                if (pthread_setaffinity_np(current_thread,
                                          sizeof(cpuset), &cpuset) != 0) {
                    std::cerr << "Failed to set thread affinity\n";
                }
            }

            // 设置线程到NUMA节点
            static void SetCurrentThreadNUMA(int numa_node) {
                // 绑定到NUMA节点的CPU
                numa_run_on_node(numa_node);

                // 设置内存分配策略
                numa_set_preferred(numa_node);
            }

            // 获取当前CPU
            static int GetCurrentCPU() {
                return sched_getcpu();
            }

            // 获取NUMA节点
            static int GetCurrentNUMANode() {
                return numa_node_of_cpu(GetCurrentCPU());
            }
        };
    }
}

// 使用示例
void WorkerThread(int thread_id) {
    // 计算应该绑定的CPU
    int cpu_id = thread_id % std::thread::hardware_concurrency();
    ThreadAffinity::SetCurrentThreadAffinity(cpu_id);

    // 执行工作
    while (running) {
        ProcessQueries();
    }
}
```

## 二、部署架构

### 2.1 单机部署

**基础架构**：

```
┌─────────────────────────────────────────────┐
│  应用服务器 (SPTAG Service)                 │
│  ┌─────────────────────────────────────┐    │
│  │ HTTP/gRPC Server                    │    │
│  │  - Query API                        │    │
│  │  - Management API                   │    │
│  └─────────────────────────────────────┘    │
│              ↓                               │
│  ┌─────────────────────────────────────┐    │
│  │ SPTAG Engine                        │    │
│  │  - SPANN Index                      │    │
│  │  - Cache (Head + Posting)           │    │
│  │  - ThreadPool                       │    │
│  └─────────────────────────────────────┘    │
│              ↓                               │
│  ┌─────────────────────────────────────┐    │
│  │ Storage Layer                       │    │
│  │  - NVMe SSD (Posting Lists)         │    │
│  │  - SPDK / io_uring                  │    │
│  └─────────────────────────────────────┘    │
└─────────────────────────────────────────────┘
```

**配置文件**：

```json
{
  "Server": {
    "Host": "0.0.0.0",
    "Port": 8000,
    "NumThreads": 16,
    "ThreadPoolSize": 32
  },
  "Index": {
    "IndexType": "SPANN",
    "Dimension": 128,
    "HeadSize": 2000000,
    "PostingPath": "/mnt/ssd/postings/"
  },
  "Cache": {
    "HeadCacheSize": 1000000,
    "PostingCacheSize": 10000,
    "CachePolicy": "LRU"
  },
  "IO": {
    "Engine": "SPDK",
    "QueueDepth": 64,
    "BlockSize": 4096
  }
}
```

### 2.2 集群部署

**分片架构**：

```
                           ┌─────────────┐
                           │  Load       │
                           │  Balancer   │
                           └──────┬──────┘
                                  │
                    ┌─────────────┼─────────────┐
                    │             │             │
              ┌─────┴─────┐ ┌────┴─────┐ ┌────┴─────┐
              │  Shard 0  │ │ Shard 1  │ │ Shard 2  │
              │  (Node 0) │ │ (Node 1) │ │ (Node 2) │
              └───────────┘ └──────────┘ └──────────┘
                    │             │             │
              ┌─────┴─────┐ ┌────┴─────┐ ┌────┴─────┐
              │  NVMe 0   │ │  NVMe 1  │ │  NVMe 2  │
              └───────────┘ └──────────┘ └──────────┘
```

**分片策略**：

```cpp
class ShardRouter {
private:
    std::vector<std::string> m_shard_endpoints;
    int m_num_shards;

public:
    ShardRouter(const std::vector<std::string>& endpoints)
        : m_shard_endpoints(endpoints),
          m_num_shards(endpoints.size()) {}

    // 路由查询到正确的shard
    std::string RouteQuery(int vector_id) {
        // 根据vector_id计算shard
        int shard_id = vector_id % m_num_shards;
        return m_shard_endpoints[shard_id];
    }

    // 广播查询到所有shards
    std::vector<std::string> RouteBroadcast(const std::string& query) {
        // 发送到所有shards
        std::vector<std::string> results;

        for (const auto& endpoint : m_shard_endpoints) {
            auto result = SendQuery(endpoint, query);
            results.push_back(result);
        }

        // 合并结果
        return MergeResults(results);
    }
};
```

### 2.3 容器化部署

**Dockerfile**：

```dockerfile
FROM ubuntu:22.04

# 安装依赖
RUN apt-get update && apt-get install -y \
    build-essential \
    cmake \
    libboost-all-dev \
    libaio-dev \
    libnuma-dev \
    rdma-core \
    hugepages \
    && rm -rf /var/lib/apt/lists/*

# 挂载hugepages
VOLUME ["/dev/hugepages"]

# 复制SPTAG
COPY build/Release/SPTAGService /usr/local/bin/
COPY config/ /etc/sptag/

# 暴露端口
EXPOSE 8000

# 设置权限
USER root

# 启动脚本
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
```

**entrypoint.sh**：

```bash
#!/bin/bash
set -e

# 挂载hugepages
mkdir -p /dev/hugepages
mount -t hugetlbfs none /dev/hugepages

# 设置ulimit
ulimit -n 65535
ulimit -l unlimited

# 设置CPU亲和性 (如果指定)
if [ -n "$CPU_AFFINITY" ]; then
    taskset -c $CPU_AFFINITY "$@"
else
    exec "$@"
fi
```

**Docker Compose**：

```yaml
version: '3.8'

services:
  sptag-shard-0:
    build: .
    ports:
      - "8000:8000"
    volumes:
      - /dev/hugepages:/dev/hugepages
      - /mnt/ssd:/mnt/ssd
    environment:
      - CPU_AFFINITY=0-15
      - CONFIG_PATH=/etc/sptag/config.json
    privileged: true  # SPDK需要特权模式
    cap_add:
      - IPC_LOCK
      - SYS_ADMIN

  sptag-shard-1:
    build: .
    ports:
      - "8001:8000"
    volumes:
      - /dev/hugepages:/dev/hugepages
      - /mnt/ssd:/mnt/ssd
    environment:
      - CPU_AFFINITY=16-31
    privileged: true
    cap_add:
      - IPC_LOCK
      - SYS_ADMIN
```

## 三、监控与告警

### 3.1 Prometheus监控

**暴露metrics**：

```cpp
#include <prometheus/registry.h>
#include <prometheus/gauge.h>
#include <prometheus/counter.h>
#include <prometheus/histogram.h>

class SPTAGMetrics {
private:
    std::shared_ptr<prometheus::Registry> m_registry;

    prometheus::Counter& m_query_counter;
    prometheus::Counter& m_query_latency_counter;
    prometheus::Histogram& m_query_latency_histogram;
    prometheus::Gauge& m_cache_hit_rate;
    prometheus::Gauge& m_io_queue_depth;
    prometheus::Gauge& m_memory_usage;

public:
    SPTAGMetrics()
        : m_registry(std::make_shared<prometheus::Registry>()),
          m_query_counter(prometheus::BuildCounter()
              .Name("sptag_queries_total")
              .Register(*m_registry)
              .Add({})),
          m_query_latency_counter(prometheus::BuildCounter()
              .Name("sptag_query_latency_sum")
              .Register(*m_registry)
              .Add({})),
          m_query_latency_histogram(prometheus::BuildHistogram()
              .Name("sptag_query_latency_seconds")
              .Register(*m_registry)
              .Add({}, prometheus::Histogram::BucketBoundaries{0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0})),
          m_cache_hit_rate(prometheus::BuildGauge()
              .Name("sptag_cache_hit_rate")
              .Register(*m_registry)
              .Add({})),
          m_io_queue_depth(prometheus::BuildGauge()
              .Name("sptag_io_queue_depth")
              .Register(*m_registry)
              .Add({})),
          m_memory_usage(prometheus::BuildGauge()
              .Name("sptag_memory_bytes")
              .Register(*m_registry)
              .Add({})) {}

    void RecordQuery(double latency_seconds) {
        m_query_counter.Increment();
        m_query_latency_counter.Increment(latency_seconds);
        m_query_latency_histogram.Observe(latency_seconds);
    }

    void UpdateCacheHitRate(double hit_rate) {
        m_cache_hit_rate.Set(hit_rate);
    }

    void UpdateIOQueueDepth(int depth) {
        m_io_queue_depth.Set(depth);
    }

    void UpdateMemoryUsage(size_t bytes) {
        m_memory_usage.Set(bytes);
    }
};
```

**Prometheus配置**：

```yaml
# prometheus.yml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'sptag'
    static_configs:
      - targets:
        - 'sptag-0:8000'
        - 'sptag-1:8000'
        - 'sptag-2:8000'
    metrics_path: '/metrics'
```

### 3.2 Grafana仪表盘

**关键指标**：

```json
{
  "dashboard": {
    "title": "SPTAG Performance",
    "panels": [
      {
        "title": "Query QPS",
        "targets": [
          {
            "expr": "rate(sptag_queries_total[1m])",
            "legendFormat": "QPS"
          }
        ]
      },
      {
        "title": "Query Latency (P99)",
        "targets": [
          {
            "expr": "histogram_quantile(0.99, rate(sptag_query_latency_seconds_bucket[5m]))",
            "legendFormat": "P99 Latency"
          }
        ]
      },
      {
        "title": "Cache Hit Rate",
        "targets": [
          {
            "expr": "sptag_cache_hit_rate",
            "legendFormat": "Hit Rate"
          }
        ]
      },
      {
        "title": "IO Queue Depth",
        "targets": [
          {
            "expr": "sptag_io_queue_depth",
            "legendFormat": "Queue Depth"
          }
        ]
      },
      {
        "title": "Memory Usage",
        "targets": [
          {
            "expr": "sptag_memory_bytes / 1024 / 1024 / 1024",
            "legendFormat": "Memory (GB)"
          }
        ]
      }
    ]
  }
}
```

### 3.3 告警规则

**alert.rules.yml**：

```yaml
groups:
  - name: sptag_alerts
    interval: 30s
    rules:
      # 高延迟告警
      - alert: HighQueryLatency
        expr: histogram_quantile(0.99, rate(sptag_query_latency_seconds_bucket[5m])) > 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High P99 query latency detected"
          description: "P99 latency is {{ $value }}s"

      # 低缓存命中率告警
      - alert: LowCacheHitRate
        expr: sptag_cache_hit_rate < 0.8
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Low cache hit rate"
          description: "Cache hit rate is {{ $value }}"

      # 服务不可用告警
      - alert: ServiceDown
        expr: up{job="sptag"} == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "SPTAG service is down"
          description: "Service {{ $labels.instance }} is down"

      # 内存使用过高告警
      - alert: HighMemoryUsage
        expr: sptag_memory_bytes / 1024 / 1024 / 1024 > 100
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High memory usage"
          description: "Memory usage is {{ $value }}GB"
```

## 四、故障排查

### 4.1 常见问题诊断

**问题1: 高延迟**

```bash
#!/bin/bash
# diagnose_latency.sh

echo "=== 检查系统负载 ==="
uptime

echo "=== 检查CPU使用率 ==="
top -b -n 1 | head -20

echo "=== 检查内存使用 ==="
free -h

echo "=== 检查磁盘IO ==="
iostat -x 1 3

echo "=== 检查NVMe性能 ==="
nvme list
nvme smart-log /dev/nvme0n1

echo "=== 检查IO延迟 ==="
sudo ioping -c 10 /mnt/ssd

echo "=== 检查SPTAG进程 ==="
ps aux | grep SPTAGService

echo "=== 检查文件描述符 ==="
lsof -p $(pidof SPTAGService) | wc -l

echo "=== 检查hugepages ==="
cat /proc/meminfo | grep Huge
```

**问题2: 低缓存命中率**

```bash
#!/bin/bash
# diagnose_cache.sh

echo "=== 检查缓存配置 ==="
grep -i cache /etc/sptag/config.json

echo "=== 检查缓存统计 ==="
curl -s http://localhost:8000/api/cache/stats | jq .

echo "=== 检查内存使用 ===
free -h

echo "=== 检查工作集大小 ===
# 需要SPTAG提供API
curl -s http://localhost:8000/api/cache/workingset | jq .

echo "=== 建议缓存大小 ==="
# 根据工作集大小建议
```

**问题3: SSD性能下降**

```bash
#!/bin/bash
# diagnose_ssd.sh

echo "=== NVMe SMART信息 ==="
nvme smart-log /dev/nvme0n1

echo "=== 检查错误日志 ==="
nvme error-log /dev/nvme0n1

echo "=== FIO性能测试 ==="
fio --name=test --filename=/mnt/ssd/test \
    --rw=randread --bs=4k --iodepth=64 \
    --direct=1 --numjobs=16 --runtime=60 \
    --group_reporting

echo "=== 检查空间使用 ==="
df -h /mnt/ssd

echo "=== 检查碎片化 ==="
# 需要特定工具
```

### 4.2 日志分析

**结构化日志**：

```cpp
#include <spdlog/spdlog.h>
#include <spdlog/sinks/stdout_color_sinks.h>

class SPTAGLogger {
private:
    std::shared_ptr<spdlog::logger> m_logger;

public:
    SPTAGLogger() {
        // 创建结构化日志
        m_logger = spdlog::stdout_color_mt("sptag");
        m_logger->set_level(spdlog::level::debug);

        // 设置格式
        m_logger->set_pattern("[%Y-%m-%d %H:%M:%S.%e] [%l] [%t] %v");
    }

    void LogQuery(int query_id, double latency_ms, int results_count) {
        spdlog::info("Query: id={}, latency_ms={} results_count={}",
                     query_id, latency_ms, results_count);
    }

    void LogCacheAccess(int vector_id, bool hit, const std::string& cache_level) {
        if (hit) {
            spdlog::debug("CacheHit: vector_id={}, level={}", vector_id, cache_level);
        } else {
            spdlog::debug("CacheMiss: vector_id={}", vector_id);
        }
    }

    void LogIO(const std::string& operation, uint64_t offset,
               size_t size, double latency_us) {
        spdlog::debug("IO: operation={}, offset={}, size={}, latency_us={}",
                     operation, offset, size, latency_us);
    }

    void LogError(const std::string& error) {
        spdlog::error("Error: {}", error);
    }
};
```

**日志分析脚本**：

```python
#!/usr/bin/env python3
# analyze_logs.py

import re
from collections import defaultdict

def analyze_query_logs(log_file):
    stats = {
        'total_queries': 0,
        'total_latency': 0.0,
        'latencies': []
    }

    pattern = r'Query: id=(\d+), latency_ms=([\d.]+) results_count=(\d+)'

    with open(log_file) as f:
        for line in f:
            match = re.search(pattern, line)
            if match:
                stats['total_queries'] += 1
                latency = float(match.group(2))
                stats['total_latency'] += latency
                stats['latencies'].append(latency)

    # 计算统计
    stats['avg_latency'] = stats['total_latency'] / stats['total_queries'] if stats['total_queries'] > 0 else 0
    stats['latencies'].sort()

    p50 = stats['latencies'][len(stats['latencies']) // 2]
    p99 = stats['latencies'][int(len(stats['latencies']) * 0.99)]

    print(f"Total Queries: {stats['total_queries']}")
    print(f"Avg Latency: {stats['avg_latency']:.2f} ms")
    print(f"P50 Latency: {p50:.2f} ms")
    print(f"P99 Latency: {p99:.2f} ms")

def analyze_cache_logs(log_file):
    hits = 0
    misses = 0

    hit_pattern = r'CacheHit: vector_id=(\d+)'
    miss_pattern = r'CacheMiss: vector_id=(\d+)'

    with open(log_file) as f:
        for line in f:
            if re.search(hit_pattern, line):
                hits += 1
            elif re.search(miss_pattern, line):
                misses += 1

    total = hits + misses
    hit_rate = hits / total if total > 0 else 0

    print(f"Cache Hits: {hits}")
    print(f"Cache Misses: {misses}")
    print(f"Hit Rate: {hit_rate:.2%}")

if __name__ == '__main__':
    import sys
    log_file = sys.argv[1]

    print("=== Query Analysis ===")
    analyze_query_logs(log_file)

    print("\n=== Cache Analysis ===")
    analyze_cache_logs(log_file)
```

## 五、性能优化检查清单

### 5.1 部署前检查

```markdown
## 部署前检查清单

### 硬件:
- [ ] NVMe SSD已正确安装
- [ ] CPU支持必要的指令集 (AVX2/AVX-512)
- [ ] 内存充足 (推荐 >= 128GB)
- [ ] 网络带宽足够 (集群部署)

### 操作系统:
- [ ] 内核参数已优化
- [ ] Hugepages已配置
- [ ] 文件描述符限制已提高
- [ ] CPU亲和性已配置

### 软件:
- [ ] SPTAG已编译 (Release模式)
- [ ] 配置文件已准备
- [ ] 依赖库已安装
- [ ] 监控已配置

### 测试:
- [ ] 功能测试通过
- [ ] 性能测试通过
- [ ] 压力测试通过
- [ ] 故障恢复测试通过
```

### 5.2 运行时监控

```markdown
## 运行时监控指标

### 核心指标:
- QPS (每秒查询数)
- P50/P95/P99延迟
- 缓存命中率
- 内存使用率
- CPU使用率
- IO吞吐量和延迟

### 次要指标:
- 网络流量
- 磁盘使用率
- 线程池使用率
- 锁竞争统计

### 告警阈值:
- P99延迟 > 100ms: WARNING
- P99延迟 > 500ms: CRITICAL
- 缓存命中率 < 80%: WARNING
- 内存使用率 > 90%: WARNING
- 服务不可用: CRITICAL
```

## 六、实战演练

### 练习1: 部署单节点SPTAG服务

```bash
#!/bin/bash
# deploy_single_node.sh

# 1. 准备环境
./setup_environment.sh

# 2. 编译SPTAG
mkdir build && cd build
cmake -DCMAKE_BUILD_TYPE=Release ..
make -j$(nproc)

# 3. 配置服务
cp config/config.json.example /etc/sptag/config.json
# 编辑配置...

# 4. 测试启动
./Release/SPTAGService --config /etc/sptag/config.json --test

# 5. 正式启动
./Release/SPTAGService --config /etc/sptag/config.json \
    --daemon \
    --log /var/log/sptag/service.log
```

### 练习2: 配置监控告警

```bash
#!/bin/bash
# setup_monitoring.sh

# 1. 安装Prometheus
wget https://github.com/prometheus/prometheus/releases/download/v2.40.0/prometheus-2.40.0.linux-amd64.tar.gz
tar xvf prometheus-2.40.0.linux-amd64.tar.gz
cp prometheus.yml /etc/prometheus/

# 2. 安装Grafana
sudo apt-get install grafana

# 3. 配置告警
cp alert.rules.yml /etc/prometheus/

# 4. 启动服务
systemctl start prometheus
systemctl start grafana
```

### 练习3: 故障恢复演练

```bash
#!/bin/bash
# disaster_recovery.sh

# 模拟服务崩溃
echo "Simulating service crash..."
kill -9 $(pidof SPTAGService)

# 检查服务状态
sleep 5
if ! pgrep SPTAGService > /dev/null; then
    echo "Service is down, restarting..."
    # 自动重启
    ./Release/SPTAGService --config /etc/sptag/config.json \
        --daemon \
        --log /var/log/sptag/service.log
fi

# 验证服务恢复
sleep 10
curl -s http://localhost:8000/health | jq .
```

## 七、总结

### 关键要点

1. **系统调优**是性能的基础
2. **监控告警**确保系统稳定
3. **故障排查**需要系统化方法
4. **自动化部署**减少人为错误
5. **文档和演练**提升可靠性

### 最佳实践

1. **使用配置管理** (Ansible/Puppet)
2. **容器化部署** (Docker/Kubernetes)
3. **蓝绿部署**减少停机时间
4. **定期备份**关键数据
5. **文档化**所有配置和流程

### 扩展资源

- [SPTAG Production Guide](https://github.com/microsoft/SPTAG/wiki)
- [SPDK Deployment](https://spdk.io/doc/deployment.html)
- [Prometheus Best Practices](https://prometheus.io/docs/practices/)

---

**课程提醒**: 生产部署是系统价值的最终体现。良好的部署和运维实践确保系统稳定、可靠地提供服务。

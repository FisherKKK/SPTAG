# 系统架构实战案例集

## 案例概述

本文档提供SPTAG大规模系统架构的实战案例,涵盖从单机到分布式、从百万级到百亿级的完整架构演进。

---

## 案例1: 单机百万级架构

### 需求描述

**场景**:
```
业务: 电商向量搜索
数据量: 100万向量
维度: 128维float
QPS要求: 5K
P99延迟: < 100ms
召回率: > 95%
```

### 架构设计

```
┌─────────────────────────────────────────┐
│             Load Balancer (Nginx)           │
└──────────────┬──────────────────────────────┘
               │
    ┌──────────▼──────────┐
    │                         │
┌───▼────┐  ┌──────────────┐  │
│ SPTAG  │  │  Cache Layer  │  │
│Instance│  │ (Redis)      │  │
└───┬────┘  └──────┬──────────┘  │
    │              │              │
    │        ┌─────▼─────────┐ │
    │        │               │ │
    │    ┌───▼─────┐         │ │
    │    │  SPTAG  │         │ │
    │    │ Index  │         │ │
    │    └───┬─────┘         │ │
    │        │                 │ │
    │    ┌───▼─────┐         │ │
    │    │  SSD   │         │ │
    │    │ Storage│         │ │
    │    └────────┘         │ │
    │                      │ │
└──────────────────────────┘ │
                           │
                    ┌──────▼─────────┐
                    │  Monitoring   │
                    │  (Prometheus) │
                    └──────┬─────────┘
                           │
                    ┌──────▼─────────┐
                    │  Logging      │
                    │  (ELK/EFK)   │
                    └────────────────┘
```

### 软硬件配置

```yaml
# hardware_spec.yml
server:
  cpu: Intel Xeon Gold 6248
  cores: 48
  memory: 192GB
  disk: 2TB NVMe SSD
  network: 10Gbps

software:
  os: Ubuntu 22.04 LTS
  docker: 24.0.1
  k8s: 1.28
```

### 实现代码

```cpp
// 架构设计
class MillionScaleArchitecture {
public:
    struct Config {
        // SPTAG配置
        std::string index_type = "BKT";
        size_t dimension = 128;
        std::string distance_metric = "L2";

        // 部署配置
        size_t num_instances = 1;
        bool enable_cache = true;
        size_t cache_size = 10000;  // 缓存10K个结果

        // 性能目标
        size_t target_qps = 5000;
        double target_p99_latency_ms = 100.0;
    };

    void Deploy(const Config& config) {
        // 1. 构建索引
        BuildIndex(config);

        // 2. 部署缓存层
        DeployCache(config);

        // 3. 配置负载均衡
        ConfigureLoadBalancer(config);

        // 4. 设置监控
        SetupMonitoring(config);
    }

private:
    void BuildIndex(const Config& config) {
        std::cout << "Building index..." << std::endl;

        auto start = std::chrono::high_resolution_clock::now();

        // 创建索引
        auto index = VectorIndex::CreateInstance(
            GetIndexType(config.index_type),
            VectorValueType::Float,
            config.dimension
        );

        // 配置参数
        index->SetParameter("DistCalcMethod", config.distance_metric);
        index->SetParameter("NumberOfThreads", "48");  // 使用所有核心
        index->SetParameter("MaxCheck", "256");

        // 构建索引
        // ... (加载向量、构建)

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::minutes>(end - start);

        std::cout << "Index built in " << duration.count() << " minutes" << std::endl;
    }

    void DeployCache(const Config& config) {
        if (!config.enable_cache) return;

        // 使用Redis作为缓存
        // 缓存热点查询结果

        RedisCache cache;
        cache.Initialize("localhost:6379", config.cache_size);

        std::cout << "Cache deployed: "
                 << config.cache_size << " entries" << std::endl;
    }

    void ConfigureLoadBalancer(const Config& config) {
        // Nginx配置
        // ...

        std::cout << "Load balancer configured" << std::endl;
    }
};
```

### 性能验证

```python
# benchmark.py
import requests
import time
import statistics

def benchmark_qps(target_qps=5000):
    """QPS压测"""
    num_threads = 100
    requests_per_thread = 50

    def worker(thread_id):
        latencies = []

        for i in range(requests_per_thread):
            start = time.time()
            try:
                response = requests.post(
                    "http://localhost:5000/search",
                    json={"query": generate_query(), "top_k": 10},
                    timeout=5.0
                )
                end = time.time()
                latencies.append((end - start) * 1000)  # ms

                if response.status_code == 200:
                    results = response.json()
                    # 验证结果
                    assert len(results["results"]) == 10
                else:
                    print(f"Error: {response.status_code}")

            except Exception as e:
                print(f"Request failed: {e}")

        return latencies

    # 启动多线程
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        futures = [executor.submit(worker, i) for i in range(num_threads)]
        all_latencies = []

        for future in futures:
            latencies = future.result()
            all_latencies.extend(latencies)

    # 统计
    actual_qps = (num_threads * requests_per_thread) / \
               (sum(all_latencies) / 1000.0)

    print(f"\n=== 性能测试结果 ===")
    print(f"目标QPS: {target_qps}")
    print(f"实际QPS: {actual_qps:.0f}")
    print(f"平均延迟: {statistics.mean(all_latencies):.2f}ms")
    print(f"P50延迟: {statistics.median(all_latencies):.2f}ms")
    print(f"P99延迟: {statistics.quantiles(all_latencies, 0.99):.2f}ms")

    # 验证是否达标
    p99_latency = statistics.quantiles(all_latencies, 0.99)
    if p99_latency < config.target_p99_latency_ms:
        print(f"✓ P99延迟达标: {p99_latency:.2f}ms < 100ms")
    else:
        print(f"✗ P99延迟超标: {p99_latency:.2f}ms > 100ms")

    return actual_qps >= target_qps
```

---

## 案例2: 分布式十亿级架构

### 需求描述

```
业务: 大规模向量搜索
数据量: 10亿向量
维度: 128维float
QPS要求: 50K
P99延迟: < 100ms
召回率: > 95%
```

### 架构设计

```
                           ┌─────────────┐
                           │  API Gateway  │
                           └──────┬──────┘
                                  │
                    ┌───────────────┼───────────────┐
                    │               │               │
            ┌───────▼────────┐  │  ┌──────▼────────┐  │
            │                │  │  │                │  │
      ┌───▼─────┐  ┌────▼─────┐  │  │  ┌────▼─────┐  │
      │Shard 1 │  │Shard 2   │  │  │  │Shard N   │  │
      │(1亿) │  │(1亿)    │  │  │  │(1亿)    │  │
      └───┬─────┘  └───┬─────┘  │  │  └───┬─────┘  │
         │          │          │  │     │          │  │
         │          │          │  │     │          │ │
    ┌────▼──────┐  ┌────▼──────┐  │  │  ┌────▼──────┐  │
    │Aggregator│  │Aggregator│  │  │  │Aggregator│  │
    │(3副本)  │  │(3副本)   │  │  │  │(3副本)   │  │
    └────┬──────┘  └────┬──────┘  │  │  └────┬──────┘  │
         │          │          │  │  │     │          │  │
    ┌────▼──────┐  ┌────▼──────┐  │  │  ┌────▼──────┐  │
    │ Coordinator│  │Coordinator│  │  │  │Coordinator│  │
    │(Leader)   │  │(Leader)  │  │  │  │(Leader)  │  │
    └────┬──────┘  └────┬──────┘  │  │  └────┬──────┘  │
         │          │          │  │  │     │          │ │
    ┌────▼──────┐  ┌────▼──────┐  │  │  ┌────▼──────┐  │
    │ Distributed│  │ Distributed│  │  │  │ Distributed│  │
    │    Cache   │  │    Cache   │  │  │ │    Cache   │  │
    │ (Redis)   │  │ (Redis)    │  │  │ │ (Redis)    │  │
    └───────────┘  └───────────┘  │  │  └───────────┘  │
                                    │ │
                    ┌──────────────────────┼──────────────────────┐
                    │                                               │
                    ┌──────────────▼──────────────────────────────────────────┐
                    │              Persistent Storage (Ceph/NFS/SSD)        │
                    │  - 10份 × 100GB = 1TB                           │
                    │  - 分布式文件系统                                 │
                    └──────────────────────────────────────────────────────┘
```

### 数据分片策略

```python
from enum import Enum
from dataclasses import dataclass

class ShardStrategy(Enum):
    HASH = "hash"           # 哈希分片
    SPATIAL = "spatial"     # 空间分片
    RANGE = "range"         # 范围分片

@dataclass
class ShardConfig:
    strategy: ShardStrategy
    num_shards: int
    replication_factor: int = 3

class DataPartitioner:
    def partition_data(self, vectors, shard_config):
        """
        数据分片
        """
        shards = [[] for _ in range(shard_config.num_shards)]

        if shard_config.strategy == ShardStrategy.HASH:
            for vec_id, vector in enumerate(vectors):
                shard_id = hash(vec_id) % shard_config.num_shards
                shards[shard_id].append((vec_id, vector))

        elif shard_config.strategy == ShardStrategy.SPATIAL:
            # 使用K-means聚类后分片
            clusters = self.kmeans_cluster(vectors, shard_config.num_shards)
            for cluster_id, cluster in enumerate(clusters):
                shards[cluster_id].extend(cluster)

        return shards

    def create_replicas(self, shards, replication_factor):
        """
        为每个分片创建副本
        """
        sharded_indices = []

        for shard_id, shard_data in enumerate(shards):
            # 创建副本
            for replica_id in range(replication_factor):
                instance_id = f"{shard_id}_{replica_id}"

                # 部署到不同节点
                node_id = (shard_id * replication_factor + replica_id) % total_nodes

                sharded_indices.append({
                    "instance_id": instance_id,
                    "shard_id": shard_id,
                    "replica_id": replica_id,
                    "node_id": node_id,
                    "data": shard_data
                })

        return sharded_indices
```

### 分布式协调器

```cpp
class DistributedCoordinator {
public:
    struct CoordinatorConfig {
        size_t num_shards = 10;
        size_t num_replicas = 3;
        std::string raft_group;
        int election_timeout_ms = 5000;
    };

    void Initialize(const CoordinatorConfig& config) {
        // 1. 初始化Raft集群
        InitializeRaft(config);

        // 2. 发现所有分片实例
        DiscoverShards();

        // 3. 启动心跳监控
        StartHeartbeatMonitor();
    }

    void SearchAcrossShards(const float* query, size_t k,
                            std::vector<Result>& global_results) {
        // 1. 获取所有健康分片
        auto healthy_shards = GetHealthyShards();

        // 2. 并行搜索所有分片
        std::vector<std::future<std::vector<Result>>> futures;

        for (const auto& shard : healthy_shards) {
            futures.push_back(thread_pool_.submit([this, shard, query, k]() {
                return SearchSingleShard(shard, query, k);
            }));
        }

        // 3. 收集结果
        std::vector<Result> all_results;
        for (auto& f : futures) {
            auto results = f.get();
            all_results.insert(all_results.end(), results.begin(), results.end());
        }

        // 4. 全局Top-K
        std::partial_sort(all_results.begin(),
                        all_results.begin() + k,
                        all_results.end());
        all_results.resize(k);

        global_results = all_results;
    }

private:
    struct ShardInstance {
        std::string address;
        std::unique_ptr<SearchClient> client;
        uint64_t last_heartbeat;
        bool is_healthy;
    };

    std::vector<ShardInstance> shard_instances_;

    std::vector<ShardInstance> GetHealthyShards() {
        std::vector<ShardInstance> healthy;

        for (const auto& shard : shard_instances_) {
            if (shard.is_healthy) {
                healthy.push_back(shard);
            }
        }

        return healthy;
    }

    void StartHeartbeatMonitor() {
        monitor_thread_ = std::thread([this]() {
            while (running_) {
                for (auto& shard : shard_instances_) {
                    // 心跳检测
                    try {
                        auto start = std::chrono::high_resolution_clock::now();

                        bool is_up = shard.client->HealthCheck();

                        auto end = std::chrono::high_resolution_clock::now();
                        auto latency = std::chrono::duration_cast<std::chrono::milliseconds>(
                            end - start).count();

                        shard.is_healthy = is_up;
                        shard.last_heartbeat = GetCurrentTimestamp();

                        // 告警延迟异常
                        if (latency > alert_threshold_ms_) {
                            AlertSlowShard(shard.address, latency);
                        }

                    } catch (...) {
                        shard.is_healthy = false;
                        AlertShardDown(shard.address);
                    }
                }

                std::this_thread::sleep_for(std::chrono::seconds(1));
            }
        });
    }

    std::atomic<bool> running_{true};
    std::thread monitor_thread_;
    const int alert_threshold_ms_ = 100;  // 心跳超过100ms告警
};
```

---

## 案例3: 弹性伸缩架构

### 自动扩缩容

```yaml
# hpa_config.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sptag-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sptag-search
  minReplicas: 3
  maxReplicas: 50

  # 基于QPS的自动扩缩
  metrics:
  - type: Pods
    pods:
      metric:
        name: sptag_search_qps_per_pod
      target:
        type: AverageValue
        averageValue: 4000  # 每Pod 4000 QPS时扩容

  # 基于延迟的自动扩缩
  - type: Pods
    pods:
      metric:
        name: sptag_search_latency_p99_ms
      target:
        type: AverageValue
        averageValue: 80  # P99超过80ms时扩容

  # 基于CPU的自动扩缩
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 75

  # 扩缩策略
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 30
      policies:
      - type: Percent
        value: 100
        periodSeconds: 15
      - type: Pods
        value: 10
        periodSeconds: 15

    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 10
        periodSeconds: 60
```

### Cluster Autoscaler

```yaml
# cluster_autoscaler.yml
apiVersion: cluster.x-k8s.io/v1
kind: ClusterScaler
metadata:
  name: sptag-cluster-autoscaler
spec:
  scaleDownEnabled: true
  scaleDownUnneededTime: 10m
  scaleDownDelayTimeAfterAdd: 10m
  scaleDownDelaySeconds: 30

  # 节点池配置
  nodeGroups:
  - name: sptag-pool
    minSize: 3
    maxSize: 50

    # 扩展配置
    scaleUp:
      - type: node_id
        value: sptag-node-1
      - type: node_id
        value: sptag-node-2

    # 收缩配置
    scaleDown:
      - type: node_id
        value: sptag-node-1
```

---

## 案例4: 灾难恢复架构

### 数据备份

```python
class BackupManager {
    def __init__(self, config):
        self.backup_schedule = config.get("schedule", "daily")
        self.backup_location = config.get("location", "s3://backups")
        self.retention_days = config.get("retention_days", 30)

    def create_backup(self):
        """创建备份"""
        # 1. 备份索引
        self.backup_index()

        # 2. 备份元数据
        self.backup_metadata()

        # 3. 记录备份清单
        self.backup_manifest()

    def backup_index(self):
        """备份索引文件"""
        index_dir = "/data/sptag_index"

        # 1. 压缩索引
        archive_name = f"sptag_index_{self.get_timestamp()}.tar.gz"

        # 2. 上传到云存储
        subprocess.run([
            "tar", "czf", "-",
            archive_name,
            index_dir
        ])

        self.upload_to_backup(archive_name)

        # 3. 验证备份
        self.verify_backup(archive_name)

        # 4. 清理旧备份
        self.cleanup_old_backups()

    def restore_from_backup(self, backup_id):
        """从备份恢复"""
        # 1. 下载备份
        archive = self.download_backup(backup_id)

        # 2. 验证备份完整性
        self.verify_backup(archive)

        # 3. 停止服务
        self.stop_search_service()

        # 4. 恢复索引
        subprocess.run([
            "tar", "xzf", archive,
            "-C", "/data/"
        ])

        # 5. 重启服务
        self.start_search_service()

    def disaster_recovery_drill(self):
        """灾难恢复演练"""
        print("=== 灾难恢复演练 ===")
        print("1. 识别故障")
        print("2. 切换到备用区域")
        print("3. 从备份恢复")
        print("4. 验证数据完整性")
        print("5. 切换流量回主区域")
        print("6. 更新灾难恢复计划")
        print()

        # 执行演练
        self.perform_failover()

    def perform_failover(self):
        """执行故障转移"""
        # 1. 检查备用区域状态
        if self.check_dr_region_ready():
            # 2. DNS切换到备用区域
            self.switch_dns_to_dr()
            # 3. 验证服务可用性
            if self.verify_dr_service():
                print("✓ 切换成功")
            else:
                print("✗ 切换失败,回滚")
                self.switch_dns_to_primary()
```

### 高可用部署

```yaml
# ha_deployment.yaml
apiVersion: v1
kind: Service
metadata:
  name: sptag-search-ha
  annotations:
    service.beta.kubernetes.io/aws-load-balancer-type: nlb
spec:
  type: NodePort
  externalTrafficPolicy: Local
  ports:
    - port: 8080
    protocol: TCP
    targetPort: 8080
  sessionAffinity: ClientIP
  internalTrafficPolicy: Local

---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: sptag-pdb
spec:
  minAvailable: 2
  minHealthy: 2
  maxUnavailable: 1

---
# 部署3个副本,分散在不同节点
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sptag-search
spec:
  replicas: 3
  strategy:
    type: RollingUpdate
    rollingUpdate:
      maxSurge: 1
      maxUnavailable: 1
  template:
    metadata:
      labels:
        app: sptag-search
    spec:
      affinity:
        podAntiAffinity:
          requiredDuringScheduling:
          - labelSelector:
              matchExpressions:
              - key: kubernetes.io/hostname
                operator: In
                values:
                - sptag-node-1
        nodeSelector:
          matchLabels:
            sptag-node: "true"
```

---

## 架构演进路径

### Level 1: 单机版 (0-100万向量)

```
特点:
├─ 单服务器部署
├─ 全内存索引
├─ 无缓存
└─ 简单LB

成本: ~$2000/月
性能: 1K QPS
适用: 概念验证 (POC)
```

### Level 2: 高可用单机版 (100万-1000万)

```
特点:
├─ 主备架构
├─ 缓存层
├─ 监控告警
└─ 自动故障转移

成本: ~$5000/月
性能: 5K QPS
适用: 中小型生产
```

### Level 3: 分布式版 (1000万-1亿)

```
特点:
├─ 数据分片
├─ 多副本
├─ 负载均衡
├─ 分布式缓存
└─ 监控体系

成本: ~$20000/月
性能: 20K QPS
适用: 大规模生产
```

### Level 4: 云原生版 (1亿-10亿)

```
特点:
├─ Kubernetes编排
├─ 自动扩缩容
├─ 云存储
├─ 全球CDN
└── AIOps

成本: ~$50000/月
性能: 50K QPS
适用: 超大规模
```

---

## 性能容量规划

### 计算模型

```python
class CapacityPlanner:
    def __init__(self):
        # 基准性能数据 (实测)
        self.baseline = {
            "single_machine_qps": 5000,
            "single_machine_vectors": 1000000,  # 100万
            "single_machine_memory_gb": 32,
            "search_latency_p99_ms": 50,
        }

    def plan_capacity(self, requirements):
        """规划容量"""
        target_vectors = requirements.get("vectors", 1000000)  # 100万, 1000万, 1亿

        # 基于线性外推估算
        # QPS ∝ vectors / search_latency
        # 需要的实例数 = target_qps / single_machine_qps
        # 需要的内存 = target_vectors * dim * 4 / (1024^3)
        # 需要的存储 = target_vectors * dim * 4 * 3 (副本) / (1024^3)

        # 容量规划表格
        self.print_capacity_table(target_vectors)

    def print_capacity_table(self, vector_counts):
        """打印容量规划表"""
        print("\n=== 容量规划表 ===\n")

        print("| 向量数量 | 节点数 | 内存/节点 | 存储/节点 | QPS | 成本估算 |")
        print("|----------|--------|----------|----------|-----|----------|")

        configs = [
            (1_000_000, 1, 32, 100, 5000, "$2K/月"),
            (10_000_000, 10, 320, 1000, 50000, "$20K/月"),
            (100_000_000, 100, 320, 10000, 500000, "$200K/月"),
        ]

        for vectors, nodes, mem, storage, qps, cost in configs:
            print(f"| {vectors:>10,} | {nodes:>8} | "
                f"{mem:>10}GB | {storage:>10}GB | {qps:>6} | {cost:>12} |")
```

### 成本优化策略

```python
class CostOptimizer:
    def optimize_cost(self, requirements, budget):
        """在预算约束下优化性能"""
        max_budget = budget.get("monthly", 50000)  # $5万/月

        best_plan = None
        best_qps = 0

        # 尝试不同的配置
        configs = self._generate_configurations(requirements)

        for config in configs:
            estimated_cost = self.estimate_cost(config)

            if estimated_cost <= max_budget:
                estimated_qps = self.estimate_qps(config)

                if estimated_qps > best_qps:
                    best_qps = estimated_qps
                    best_plan = config

        return best_plan

    def _generate_configurations(self, requirements):
        """生成不同配置"""
        return [
            # 配置1: 内存优先
            {
                "index_type": "BKT",
                "deployment": "all-in-memory",
                "replicas": 1,
            },
            # 配置2: 平衡型
            {
                "index_type": "SPANN",
                "deployment": "hybrid",
                "replicas": 3,
            },
            # 配置3: 成本优先
            {
                "index_type": "IVF-PQ",
                "deployment": "compressed",
                "replicas": 1,
            },
        ]
```

---

## 架构决策树

```
开始
  │
  ├─→ 数据量 < 100万?
  │   ├─ 是 → Level 1: 单机部署
  │   └─ 否 → 继续
  │
  ├─→ 预算 < $5000/月?
  │   ├─ 是 → 使用单机或双机
  │   └─ 否 → 继续
  │
  ├─→ QPS要求 < 10K?
  │   ├─ 是 → 单机可能够
  │   └─ 否 → 需要 → 继续
  │
  ├─→ 延迟要求 < 50ms?
  │   ├─ 是 → 全内存
  │   └─ 否 → 考虑SPANN
  │
  ├─→ 数据更新频率?
  │   ├─ 实时更新 → 需要SPFresh
  │   ├─ 批量更新 → 可以重建
  │   └─ 很少更新 → 静态索引
  │
  ├─→ 可用性要求?
  │   ├─ 99.9% → 多副本 + 故障转移
  │   ├─ 99.99% → 多区域部署
  │   └─ 99.999% → 全球多活
  │
  └─→ 团队规模?
      ├─ 1人 → Level 1-2
      ├─ 2-10人 → Level 2-3
      ├─ 10-50人 → Level 3-4
      └─ 50+人 → Level 4
```

---

**教师寄语**: 系统架构演进是分阶段的,不要试图一步到位。**从小规模开始,验证架构,逐步扩展**。记住:**过早优化是万恶之源,先确保正确性,再优化性能和成本**!

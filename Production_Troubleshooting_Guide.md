# 生产故障排查手册

## 故障排查概述

本文档提供SPTAG生产环境常见故障的诊断方法和解决方案，帮助你快速定位和解决问题。

---

## 故障排查流程图

```
故障发生
    │
    ├─→ 收集基本信息
    │   ├─ 日志查看
    │   ├─ 监控指标
    │   └─ 资源状态
    │
    ├─→ 分类问题
    │   ├─ 性能问题?
    │   ├─ 功能问题?
    │   ├─ 资源问题?
    │   └─ 网络问题?
    │
    ├─→ 定位根因
    │   ├─ 性能分析
    │   ├─ 代码调试
    │   ├─ 资源分析
    │   └─ 网络诊断
    │
    ├─→ 实施解决方案
    │   ├─ 参数调整
    │   ├─ 配置修改
    │   ├─ 代码修复
    │   └─ 资源扩容
    │
    └─→ 验证效果
        ├─ 监控观察
        ├─ 压力测试
        └─ 持续跟踪
```

---

## 故障1: 搜索延迟突然升高

### 症状
```
正常情况: P99延迟 50ms
故障现象: P99延迟突然升至 500ms+
```

### 诊断步骤

#### Step 1: 检查系统资源
```bash
# CPU使用率
top -bn1 | grep load

# 内存使用
free -h

# 磁盘IO
iostat -x 1 5

# 网络连接
netstat -an | grep ESTABLISHED | wc -l
```

**可能原因**:
- CPU: 负载过高
- 内存: OOM或swap
- 磁盘: IO等待时间过长
- 网络: 连接数过多

#### Step 2: 查看SPTAG监控
```bash
# 查看SPTAG日志
tail -f /var/log/sptag/search.log

# 查看关键指标
curl http://localhost:9090/metrics | grep sptag
```

**关键指标**:
```prometheus
# 延迟指标
sptag_search_latency_seconds{quantile="0.99"}  # 应该 < 0.1

# 吞吐量指标
sptag_search_qps                                   # QPS

# 缓存命中率
sptag_cache_hit_rate                              # 应该 > 0.8
```

#### Step 3: 性能分析
```bash
# CPU profiling
perf top -p $(pidof sptag_search)

# 如果在用户态CPU高:
# → 算法问题或参数问题

# 如果在内核态CPU高:
# → 系统调用或IO问题

# 火焰图
perf record -F 99 -g -p $(pidof sptag_search) -- sleep 30
perf script | FlameGraph/stackcollapse-perf.pl > out.folded
FlameGraph/flamegraph.pl out.folded > flamegraph.svg
```

### 常见原因及解决方案

#### 原因1: MaxCheck参数过大
```bash
# 检查配置
grep "MaxCheck" /etc/sptag/config.ini

# 如果 MaxCheck=10000 或更大,这是问题所在
```

**解决方案**:
```ini
# 调整为合理值
MaxCheck=256  # 平衡精度和性能
```

**验证**:
```bash
# 测试不同MaxCheck的性能
for mc in 64 128 256 512; do
    echo "Testing MaxCheck=$mc"
    ./benchmark_tool --max_check $mc
done
```

#### 原因2: 缓存失效
```bash
# 检查缓存命中率
curl http://localhost:9090/metrics | grep cache_hit_rate

# 如果 < 0.5,说明缓存失效严重
```

**解决方案**:
```cpp
// 预热缓存
void WarmupCache() {
    // 使用常见查询预热
    auto common_queries = LoadCommonQueries();

    for (const auto& query : common_queries) {
        index_->SearchIndex(query.data(), 10);
    }
}
```

#### 原因3: 锁竞争
```bash
# 使用perf检查锁竞争
perf record -e lock:contention -p $(pidof sptag_search)
perf report

# 如果看到大量锁竞争:
```

**解决方案**:
```cpp
// 使用读写锁替代互斥锁
class SearchEngine {
    mutable std::shared_mutex mutex_;

    std::vector<Result> Search(const float* query) {
        std::shared_lock<std::shared_mutex> lock(mutex_);  // 读锁
        // ... 搜索
    }

    void UpdateIndex(const std::string& path) {
        std::unique_lock<std::shared_mutex> lock(mutex_);  // 写锁
        // ... 更新
    }
};
```

---

## 故障2: 内存泄漏

### 症状
```
现象: 内存使用持续增长
结果: 最终OOM killed
```

### 诊断步骤

#### Step 1: 监控内存使用
```bash
# 实时监控
watch -n 1 'ps aux | grep sptag_search'

# 或使用prometheus
curl http://localhost:9090/metrics | grep process_resident_memory_bytes
```

#### Step 2: 使用Valgrind检测
```bash
# Valgrind内存检测
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --log-file=valgrind_leak.log \
         ./sptag_search

# 查看报告
grep "definitely lost" valgrind_leak.log
grep "indirectly lost" valgrind_leak.log
grep "possibly lost" valgrind_leak.log
```

#### Step 3: 分析堆栈
```bash
# 使用heaptrack
heaptrack ./sptag_search

# 分析报告
heaptrack --analyze heaptrack.sptag_search.*.gz
```

### 常见原因及解决方案

#### 原因1: 未释放的内存
```cpp
// 错误示例
float* AllocateVector(size_t dim) {
    float* vec = new float[dim];
    // ... 使用
    return vec;  // 调用者忘记delete
}

// 正确示例: 使用智能指针
std::unique_ptr<float[]> AllocateVector(size_t dim) {
    return std::make_unique<float[]>(dim);
}
```

#### 原因2: 循环引用
```cpp
// 错误示例
struct Node {
    std::shared_ptr<Node> next;
    std::shared_ptr<Node> prev;  // 循环引用!
};

// 正确示例: 使用weak_ptr打破循环
struct Node {
    std::shared_ptr<Node> next;
    std::weak_ptr<Node> prev;     // weak_ptr不会增加引用计数
};
```

#### 原因3: 缓存无限增长
```cpp
// 错误示例
class Cache {
    std::unordered_map<Key, Value> cache_;

    void Add(const Key& k, const Value& v) {
        cache_[k] = v;  // 无限增长!
    }
};

// 正确示例: LRU缓存
class LRUCache {
    size_t capacity_;

    void Add(const Key& k, const Value& v) {
        if (size() >= capacity_) {
            EvictOldest();
        }
        cache_[k] = v;
    }
};
```

---

## 故障3: 搜索结果召回率下降

### 症状
```
正常: 召回率 95%
故障: 召回率突然降至 80%
```

### 诊断步骤

#### Step 1: 验证索引完整性
```python
# Python验证脚本
import numpy as np

def verify_index(index_path, ground_truth):
    # 加载索引
    index = load_index(index_path)

    # 测试ground truth
    correct = 0
    total = len(ground_truth)

    for query_id, expected_ids in ground_truth.items():
        results = index.search(query_id, k=100)
        found_ids = set(r.id for r in results)

        if found_ids & set(expected_ids):
            correct += 1

    recall = correct / total
    print(f"Recall: {recall:.2%}")

# 运行验证
verify_index("/data/index", ground_truth_file)
```

#### Step 2: 检查索引损坏
```bash
# SPTAG内置验证
./Release/IndexBuilder --verify-index /data/index

# 检查输出
# 如果报告错误,说明索引损坏
```

### 常见原因及解决方案

#### 原因1: 索引未正确更新
```cpp
// 检查索引版本
void CheckIndexVersion() {
    std::string version = index_->GetIndexVersion();
    std::string expected = GetExpectedVersion();

    if (version != expected) {
        std::cerr << "Index version mismatch!" << std::endl;
        std::cerr << "Expected: " << expected << std::endl;
        std::cerr << "Actual: " << version << std::endl;

        // 重新加载索引
        ReloadIndex();
    }
}
```

#### 原因2: 距离计算错误
```cpp
// 验证距离计算
bool VerifyDistanceCalculation() {
    float v1[3] = {0, 0, 0};
    float v2[3] = {3, 4, 0};

    float dist = ComputeL2Distance(v1, v2, 3);
    float expected = 5.0f;  // sqrt(3²+4²) = 5

    if (std::abs(dist - expected) > 0.001f) {
        std::cerr << "Distance calculation error!" << std::endl;
        return false;
    }

    return true;
}
```

#### 原因3: 参数配置错误
```ini
# 检查配置文件
# 如果 MaxCheck 太小,召回率会下降

# 太保守
MaxCheck=10    # 召回率会很低

# 太激进
MaxCheck=10000  # 延迟会很高

# 推荐值
MaxCheck=256    # 平衡
```

---

## 故障4: 服务崩溃/重启

### 症状
```
现象: 服务进程突然退出
日志: Segmentation fault / Aborted
```

### 诊断步骤

#### Step 1: 查看核心转储
```bash
# 检查core dump是否生成
ls -lh /var/crash/

# 如果有core文件,使用gdb分析
gdb /path/to/sptag_search /var/crash/core.*

# 在gdb中
(gdb) bt           # 查看堆栈
(gdb) info locals  # 查看局部变量
(gdb) info registers  # 查看寄存器
```

#### Step 2: 启用详细日志
```cpp
// 添加日志
#define ENABLE_DEBUG_LOG

void Search(const float* query) {
    LOG(INFO) << "Search started";

    try {
        // 搜索逻辑
        auto results = index_->SearchIndex(query, k);
        LOG(INFO) << "Search completed, found " << results.size() << " results";
    } catch (const std::exception& e) {
        LOG(ERROR) << "Search failed: " << e.what();
        throw;
    }
}
```

### 常见原因及解决方案

#### 原因1: 空指针解引用
```cpp
// 错误示例
float* data = nullptr;
for (size_t i = 0; i < n; ++i) {
    data[i] = value;  // Segfault!
}

// 正确示例
float* data = new float[n];
if (!data) {
    LOG(ERROR) << "Allocation failed";
    return;
}
for (size_t i = 0; i < n; ++i) {
    data[i] = value;
}
```

#### 原因2: 数组越界
```cpp
// 错误示例
float array[100];
array[100] = 1.0f;  // 越界! 应该是 [0-99]

// 正确示例: 使用边界检查
void SafeWrite(float* array, size_t size, size_t index, float value) {
    if (index >= size) {
        LOG(ERROR) << "Index out of bounds: " << index << " >= " << size;
        return;
    }
    array[index] = value;
}
```

#### 原因3: 栈溢出
```cpp
// 错误示例: 递归过深
void DeepRecursion(int depth) {
    if (depth > 100000) {  // 太深!
        DeepRecursion(depth + 1);
    }
}

// 正确示例: 限制递归深度或使用迭代
void DeepRecursion(int depth) {
    const int MAX_DEPTH = 1000;

    if (depth > MAX_DEPTH) {
        LOG(WARNING) << "Recursion depth limit reached";
        return;
    }

    DeepRecursion(depth + 1);
}
```

---

## 故障5: 磁盘空间耗尽

### 症状
```
df -h
/dev/sda1   100G   100G   0G   100% /data
```

### 诊断步骤

```bash
# 查找大文件
du -sh /data/* | sort -rh | head -20

# 查看SPTAG索引大小
du -sh /data/sptag_index

# 查看日志文件
du -sh /var/log/sptag/*
```

### 解决方案

#### 清理旧日志
```bash
# 清理30天前的日志
find /var/log/sptag -name "*.log" -mtime +30 -delete

# 或配置logrotate
cat > /etc/logrotate.d/sptag << 'EOF'
/var/log/sptag/*.log {
    daily
    rotate 30
    compress
    delaycompress
    missingok
    notifempty
    create 0640 sptag sptag
}
EOF
```

#### 压缩索引
```bash
# 如果索引很大,考虑压缩
# 注意: SPTAG本身有压缩功能

# 重新构建索引时启用压缩
./Release/IndexBuilder \
    --distmethod L2 \
    --indexoutput compressed_index \
    --quantization "PQ,8,256"  # PQ压缩
```

---

## 性能基准对比

### 正常性能指标

```yaml
# 健康系统应该满足:
性能指标:
  P50延迟: < 20ms
  P99延迟: < 100ms
  吞吐量: > 3000 QPS
  召回率: > 95%
  CPU使用: < 70%
  内存使用: < 80%

告警阈值:
  P99延迟: > 150ms (WARNING)
  P99延迟: > 300ms (CRITICAL)
  吞吐量: < 2000 QPS (WARNING)
  召回率: < 90% (WARNING)
  召回率: < 80% (CRITICAL)
```

### 快速基准测试

```bash
#!/bin/bash
# quick_benchmark.sh

echo "=== SPTAG Quick Benchmark ==="

# 1. 测试索引加载
echo "Testing index load..."
time ./Release/IndexSearcher \
    --loadIndex /data/index \
    --queryFile /data/queries.bin \
    --resultCount 10 \
    --threadNum 1

# 2. 测试吞吐量
echo "Testing throughput..."
ab -n 10000 -c 10 http://localhost:5000/search

# 3. 检查资源
echo "Resource usage:"
ps aux | grep sptag_search | awk '{print "CPU:", $3"%", "MEM:", $4"%"}'

echo "=== Benchmark Complete ==="
```

---

## 故障排查工具箱

### 必备工具
```bash
# 系统监控
top, htop, iotop, iftop

# 性能分析
perf, valgrind, strace

# 网络诊断
tcpdump, netstat, ss

# 日志分析
grep, awk, sed, jq

# SPTAG工具
IndexBuilder, IndexSearcher, server
```

### 常用命令速查

```bash
# === 系统状态 ===
top                              # CPU和内存
df -h                            # 磁盘空间
iostat -x 1                      # IO性能
netstat -an                       # 网络连接

# === 进程调试 ===
ps aux | grep sptag               # 查找进程
strace -p $(pidof sptag)          # 追踪系统调用
gdb -p $(pidof sptag)             # 调试器

# === 性能分析 ===
perf top -p $(pidof sptag)        # 实时性能
perf record -p $(pidof sptag)     # 记录性能数据
perf report                        # 查看报告

# === 内存分析 ===
valgrind --leak-check=full ./app  # 内存泄漏检查
heaptrack ./app                    # 堆分析

# === 日志查看 ===
tail -f /var/log/sptag/*.log      # 实时日志
grep ERROR /var/log/sptag/*.log    # 错误日志
```

---

## 预防措施

### 1. 监控告警
```yaml
# Prometheus告警规则
groups:
  - name: sptag_alerts
    rules:
      - alert: HighLatency
        expr: sptag_search_latency_seconds{quantile="0.99"} > 0.15
        for: 5m
        annotations:
          summary: "Search P99 latency too high"

      - alert: LowRecall
        expr: sptag_search_recall < 0.90
        for: 5m
        annotations:
          summary: "Search recall dropped"

      - alert: HighMemory
        expr: process_resident_memory_bytes{job="sptag"} > 16000000000
        for: 5m
        annotations:
          summary: "Memory usage too high"
```

### 2. 健康检查
```python
# health_check.py
import requests
import psutil

def check_health():
    checks = {
        "search_api": check_search_api(),
        "memory": check_memory(),
        "disk": check_disk(),
        "cpu": check_cpu()
    }

    all_healthy = all(checks.values())

    return {
        "healthy": all_healthy,
        "checks": checks
    }

def check_search_api():
    try:
        r = requests.get("http://localhost:5000/health", timeout=5)
        return r.status_code == 200
    except:
        return False

def check_memory():
    mem = psutil.virtual_memory()
    return mem.percent < 90

def check_disk():
    disk = psutil.disk_usage('/data')
    return disk.percent < 90

def check_cpu():
    cpu = psutil.cpu_percent(interval=1)
    return cpu < 80

if __name__ == "__main__":
    health = check_health()
    print(f"Health: {health}")

    if not health["healthy"]:
        exit(1)
```

---

## 紧急故障处理流程

### P0故障处理 (服务不可用)

```bash
# 1. 立即识别故障
./health_check.py
# Status: CRITICAL - Search service down

# 2. 快速回滚
if [[ $(git log --oneline -1) == *"bad_deploy"* ]]; then
    git revert HEAD
    systemctl restart sptag-search
fi

# 3. 如果回滚失败,切换到备用实例
kubectl rollout undo deployment/sptag-search

# 4. 通知团队
slack_alert "P0: Search service is down! Rollback initiated."

# 5. 根因分析 (服务恢复后)
./collect_diagnostic_info.sh > diagnostic_$(date +%Y%m%d_%H%M%S).log
```

### 诊断信息收集脚本

```bash
#!/bin/bash
# collect_diagnostic_info.sh

OUTPUT="diagnostic_$(date +%Y%m%d_%H%M%S)"
mkdir -p $OUTPUT

echo "=== System Info ===" > $OUTPUT/system.txt
uname -a >> $OUTPUT/system.txt
top -bn1 >> $OUTPUT/system.txt
df -h >> $OUTPUT/system.txt
free -h >> $OUTPUT/system.txt

echo "=== SPTAG Process ===" > $OUTPUT/process.txt
ps aux | grep sptag >> $OUTPUT/process.txt
lsof -p $(pidof sptag_search) >> $OUTPUT/process.txt 2>&1

echo "=== SPTAG Logs ===" > $OUTPUT/logs.txt
tail -n 1000 /var/log/sptag/*.log >> $OUTPUT/logs.txt

echo "=== Performance Data ===" > $OUTPUT/perf.txt
curl http://localhost:9090/metrics >> $OUTPUT/perf.txt

echo "Diagnostic info collected to $OUTPUT"
```

---

**教师寄语**: 故障排查是生产运维的核心技能。记住:**快速诊断 > 完美分析**。建立完善的监控,保留详细的日志,编写清晰的手册,才能在故障发生时从容应对!

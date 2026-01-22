# 容量规划实战练习 - 配套练习集

## 练习1: QPS容量评估

### 场景描述
你负责一个SPTAG搜索服务，当前配置如下：
- 3个实例，每个8核16GB
- 当前QPS: 5000
- P99延迟: 45ms
- CPU使用率: 60%

### 任务清单

```bash
#!/bin/bash
# capacity_exercise_1.sh

echo "=== QPS容量评估练习 ==="
echo ""

# 1. 计算当前容量
echo "当前配置:"
echo "  实例数: 3"
echo "  每实例核数: 8"
echo "  当前QPS: 5000"
echo "  CPU使用率: 60%"
echo ""

# 练习任务
echo "练习任务:"
echo ""
echo "任务1: 计算单核QPS能力"
echo "  当前总QPS = 5000"
echo "  总CPU核数 = 3实例 × 8核 = 24核"
echo "  单核QPS = 5000 / 24 = ?"
echo ""

echo "任务2: 估算最大容量"
echo "  假设CPU使用率80%为瓶颈"
echo "  最大QPS = (80% / 60%) × 5000 = ?"
echo ""

echo "任务3: 计算所需实例数"
echo "  目标QPS: 20000"
echo "  单核能力: 208 QPS (从任务1)"
echo "  所需核数 = 20000 / 208 = ?"
echo "  所需实例数 (8核) = ?"
echo ""

echo "任务4: 考虑预留"
echo "  峰值系数: 1.5 (峰值是平时的1.5倍)"
echo "  实际需要 = 计算值 × 1.5 = ?"
echo ""

# 参考答案
echo "================================"
echo "参考答案:"
echo "================================"
echo ""
echo "任务1: 单核QPS能力"
echo "  5000 / 24 = 208 QPS/核"
echo ""
echo "任务2: 最大容量"
echo "  (0.80 / 0.60) × 5000 = 6667 QPS"
echo ""
echo "任务3: 所需实例数"
echo "  20000 / 208 = 96 核"
echo "  96 / 8 = 12 实例"
echo ""
echo "任务4: 考虑预留"
echo "  基础需求: 12 实例"
echo "  峰值预留: 12 × 1.5 = 18 实例"
echo "  推荐: 20 实例 (留有安全边际)"
echo ""

# 交互式计算
read -p "输入你的单核QPS计算: " user_answer1
if [ "$user_answer1" == "208" ]; then
    echo "✓ 正确!"
else
    echo "✗ 错误，正确答案是 208"
fi
```

---

## 练习2: 内存容量规划

### 场景描述
SPTAG服务需要规划内存容量：
- 向量维度: 128维
- 向量类型: float (4字节)
- 向量数量: 1亿
- 每个向量额外开销: 16字节（元数据）

```cpp
// 内存计算练习
#include <iostream>

struct MemoryCalculator {
    static void Calculate() {
        // 练习: 计算所需内存

        // 给定数据
        size_t num_vectors = 100000000;  // 1亿
        int dimension = 128;
        size_t vector_size = dimension * sizeof(float);  // float = 4字节
        size_t overhead = 16;

        // TODO: 学生计算
        // 1. 纯向量数据内存
        size_t vector_data_memory = 0;  // 学生填写

        // 2. 元数据内存
        size_t metadata_memory = 0;  // 学生填写

        // 3. 总内存
        size_t total_memory = 0;  // 学生填写

        // 4. 考虑索引结构开销 (20%)
        size_t with_index = 0;  // 学生填写

        // 5. 如果是3副本，总内存？
        size_t with_replication = 0;  // 学生填写

        // 输出结果
        std::cout << "=== 内存计算结果 ===" << std::endl;
        std::cout << "纯向量数据: " << vector_data_memory / (1024*1024*1024) << " GB" << std::endl;
        std::cout << "元数据: " << metadata_memory / (1024*1024*1024) << " GB" << std::endl;
        std::cout << "小计: " << total_memory / (1024*1024*1024) << " GB" << std::endl;
        std::cout << "含索引(20%): " << with_index / (1024*1024*1024) << " GB" << std::endl;
        std::cout << "3副本: " << with_replication / (1024*1024*1024) << " GB" << std::endl;
    }
};

int main() {
    MemoryCalculator::Calculate();
    return 0;
}
```

### 练习任务

```bash
# 运行计算
cat > memory_calculator.cpp << 'EOF'
[上面的代码]
EOF

# 编译运行
g++ -std=c++17 memory_calculator.cpp -o memory_calc
./memory_calc

# 验证答案
# 1. 纯向量: 100M × 128 × 4 = 51.2 GB
# 2. 元数据: 100M × 16 = 1.6 GB
# 3. 小计: 52.8 GB
# 4. 含索引: 52.8 × 1.2 = 63.36 GB
# 5. 3副本: 63.36 × 3 = 190.08 GB
```

---

## 练习3: 自动扩缩容配置

### Kubernetes HPA配置

```yaml
# hpa_exercise.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sptag-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sptag-search

  # TODO: 学生填写以下值

  # 最小副本数
  minReplicas: 3

  # 最大副本数
  maxReplicas: 100

  # 目标CPU使用率
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70  # 学生填写推荐值

  # TODO: 添加自定义指标（QPS）
  # - type: Pods
  #   pods:
  #     metric:
  #       name: search_qps_per_pod

  # TODO: 配置扩缩容行为
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 50
        periodSeconds: 60
```

### 练习任务

```bash
# 场景1: 设置合理的阈值
# 问题: CPU阈值设为多少合适？
# 选择: 50%, 70%, 90%
# 讨论:
#   - 50%太保守，资源浪费
#   - 90%太激进，可能超时
#   - 70%平衡性能和效率

# 场景2: 配置冷却时间
# 问题: scaleDown.stabilizationWindowSeconds = ?
# 选择: 60, 300, 600
# 讨论:
#   - 60秒: 太短，可能频繁扩缩容
#   - 300秒(5分钟): 合理
#   - 600秒: 太长，无法快速缩容

# 场景3: 添加自定义指标
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sptag-hpa-qps
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sptag-search
  minReplicas: 3
  maxReplicas: 100
  metrics:
  # 基于QPS扩缩容
  - type: Pods
    pods:
      metric:
        name: search_qps_per_pod
      target:
        type: AverageValue
        averageValue: 5000  # 每Pod 5000 QPS
```

---

## 实战项目：弹性SPTAG部署

### 项目要求

```yaml
项目目标: 部署弹性SPTAG搜索服务

阶段1: 基础部署 (1周)
□ Docker化SPTAG
□ Kubernetes Deployment配置
□ Service配置
□ ConfigMap配置

阶段2: 监控集成 (1周)
□ Prometheus指标暴露
□ Grafana仪表盘
□ 告警规则配置

阶段3: 弹性伸缩 (1周)
□ HPA配置（CPU）
□ HPA配置（自定义指标）
□ Pod优先级配置
□ Cluster Autoscaler

阶段4: 压力测试 (1周)
□ 生成不同负载
□ 验证扩容效果
□ 验证缩容效果
□ 性能验证

阶段5: 优化调整 (持续)
□ 调整阈值
□ 优化冷却时间
□ 成本优化
```

### 项目评分标准

```markdown
## 评分标准

### 基础功能 (40分)
- 成功部署: 10分
- 监控正常: 10分
- HPA工作: 20分

### 高级功能 (30分)
- 自定义指标HPA: 15分
- 多指标联合决策: 10分
- 预测性扩容: 5分

### 稳定性 (30分)
- 压力测试通过: 15分
- 无扩容失败: 10分
- 成本合理: 5分

### 文档 (20分)
- 设计文档: 10分
- 部署文档: 5分
- 运维手册: 5分
```

---

## 案例分析：真实扩容事件

### 事件描述

**时间**: 2024-01-20 黑色星期五

**症状**:
```
14:30 - QPS突然从5000涨到25000
14:32 - HPA开始扩容
14:35 - 扩到20个实例（但目标50个）
14:40 - 大量请求超时
14:45 - 触发告警
14:50 - 人工介入
15:10 - 恢复正常
```

### 根因分析

```bash
# 问题1: 为什么只扩到20个？
# 查看集群资源
kubectl describe nodes

# 发现: 集群资源不足
# 可用资源: 只能再启动30个Pod
# 当前: 3实例 + 20新实例 = 23实例

# 问题2: 为什么扩容慢？
# 查看HPA事件
kubectl describe hpa sptag-hpa

# 发现:
# - 冷却时间设置: 300秒
# - 扩容速率: max 10% per 30秒
# - 从3到50需要15分钟！

# 问题3: 为什么有大量超时？
# 查看Pod创建时间
kubectl get events --sort-by='.lastTimestamp' | tail -20

# 发现:
# - 镜像拉取慢: 2-3分钟
# - 初始化慢: 1分钟加载数据
# - 新Pod没有快速服务
```

### 解决方案

```yaml
# 优化配置

# 1. 预拉取镜像
apiVersion: v1
kind: DaemonSet
metadata:
  name: image-preloader
spec:
  selector:
    matchLabels:
      app: preloader
  template:
    metadata:
      labels:
        app: preloader
    spec:
      initContainers:
      - name: preloader
        image: sptag:latest
        command: ["sh", "-c", "exit 0"]
      containers:
      - name: pause
        image: k8s.gcr.io/pause:3.1

# 2. 快速启动优化
initContainers:
- name: quick-init
  image: busybox:1.35
  command: ["sh", "-c", "echo 'Quick init done'"]
# 缩短初始化时间

# 3. 优化HPA配置
behavior:
  scaleUp:
    stabilizationWindowSeconds: 30    # 快速扩容
    policies:
    - type: Percent
      value: 100  # 允许快速扩容
      periodSeconds: 15
    - type: Pods
      value: 10   # 每次+10个Pod
      periodSeconds: 15
  scaleDown:
    stabilizationWindowSeconds: 300   # 缓慢缩容
    policies:
    - type: Percent
      value: 10   # 谨慎缩容
      periodSeconds: 60

# 4. Pod优先级
priorityClassName: high-priority-pod

# 5. Cluster Autoscaler
# 在节点池配置中启用自动扩展
```

---

## 课后作业

### 作业1: 设计容量规划方案

**场景**:
- 业务: 电商向量搜索
- 当前QPS: 10,000
- 预期增长: 每月20%
- 峰值: 黑色星期五为平时的2倍
- 预算: 最多50个实例

**要求**:
1. 计算3个月后的QPS
2. 设计扩容策略
3. 计算所需实例数
4. 考虑成本优化

**提交**:
- 设计文档 (5页)
- 配置文件
- 成本估算

---

### 作业2: 实现自定义指标

**任务**:
为SPTAG添加Prometheus自定义指标：

```cpp
// 添加到SPTAG代码
#include <prometheus/exposer.h>

void InitMetrics() {
    // TODO: 暴露以下指标
    // sptag_search_requests_total
    // sptag_search_latency_seconds
    // sptag_index_vector_count
    // sptag_cache_hit_rate
}

void RecordSearch(const SearchRequest& req, const SearchResult& res) {
    // TODO: 记录指标
    // 1. 请求数量 +1
    // 2. 记录延迟
    // 3. 记录缓存命中/未命中
}
```

**要求**:
1. 实现指标暴露
2. 配置Prometheus采集
3. 配置HPA使用自定义指标
4. 验证效果

---

## 测验题

### 测验1: 容量计算

**问题**:
某SPTAG服务配置：
- 5个实例，每实例16核32GB
- 当前QPS: 8000
- CPU使用率: 50%
- 内存使用率: 30%

**问题**:
1. 当前单核QPS是多少？
2. 最大容量QPS（CPU 80%）？
3. 内存能支持多少向量（假设每个向量1KB）？
4. 如果QPS翻倍，需要多少实例？

**答案**:
```
1. 单核QPS = 8000 / (5×16) = 100 QPS/核
2. 最大QPS = (80/50) × 8000 = 12,800 QPS
3. 内存 = 5×32GB = 160GB = 160M向量
4. 所需核数 = 16000 / 100 = 160核
   所需实例 = 160 / 16 = 10实例
```

---

### 测验2: HPA配置

**问题**:
以下HPA配置有什么问题？

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sptag-hpa
spec:
  scaleTargetRef:
    kind: Deployment
    name: sptag-search
  minReplicas: 10
  maxReplicas: 20
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        averageUtilization: 30
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 30
```

**答案**:
```
问题:
1. maxReplicas太小 (20) - 限制了最大容量
2. CPU阈值太低 (30%) - 过早扩容，资源浪费
3. scaleDown冷却太短 (30秒) - 频繁扩缩容

正确配置:
minReplicas: 10
maxReplicas: 100
averageUtilization: 70
stabilizationWindowSeconds: 300
```

---

## 学习检查清单

### 基础知识 ✓
- [ ] 理解容量规划三要素
- [ ] 掌握QPS容量计算
- [ ] 理解内存容量计算
- [ ] 了解扩缩容原理

### 实践技能 ✓
- [ ] 能够配置HPA
- [ ] 能够配置自定义指标
- [ ] 能够进行容量规划
- [ ] 能够优化成本

### 高级技能 ✓
- [ ] 设计多级扩容策略
- [ ] 实现预测性扩容
- [ ] 优化成本
- [ ] 处理扩容失败

---

## 进阶阅读

### 推荐
1. Kubernetes HPA最佳实践
2. Google SRE Book - 容量规划章节
3. AWS Auto Scaling实战

### 论文
1. "Provisioning for a World Wide Scale"
2. "Scaling the Facebook Data Warehouse to 300 PB"

---

**教师寄语**: 容量规划是实战中的重要技能。记住：**宁可准备过度，不要准备不足**。但也要考虑成本，找到平衡点。多做练习，积累经验！

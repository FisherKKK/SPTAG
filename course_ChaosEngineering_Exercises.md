# 混沌工程实战演练 - 故障注入实验

## 课程目标

通过本课程实战演练，你将：
1. 掌握故障注入技术
2. 实现混沌实验框架
3. 学习故障分析方法
4. 实战：构建弹性系统

## 实验环境准备

### 环境要求

```bash
#!/bin/bash
# chaos_setup.sh - 混沌实验环境准备

echo "=== 混沌工程环境准备 ==="
echo ""

# 1. 安装Chaos Mesh
echo "安装Chaos Mesh..."
kubectl apply -f https://mirrors.chaos-mesh.org/v1.8.5/install.yaml
kubectl wait --for condition=ready pod -l app.kubernetes.io/component=controller -n chaos-mesh --timeout=300s

# 2. 安装Litmus (故障注入测试)
echo "安装Litmus..."
kubectl apply -f https://github.com/litmuschaos/litmus/raw/master/litmus.yaml

# 3. 验证安装
echo "验证安装..."
kubectl get pods -n chaos-mesh
kubectl get crd | grep chaos

echo ""
echo "✓ 混沌工具已安装"
```

---

## 实验1: Pod故障注入

### 实验目标
测试SPTAG服务在Pod失败时的弹性

### 实验步骤

```yaml
# pod_kill_experiment.yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: PodChaos
metadata:
  name: sptag-pod-kill
  namespace: production
spec:
  selector:
    namespaces:
      - production
    labelSelectors:
      app: sptag-search
  mode: one
  action: pod-kill
  scheduler:
    namespace: production
  direction: to
  duration: "30s"
  podKill:
    gracePeriodSeconds: 0
```

### 执行实验

```bash
#!/bin/bash
# run_pod_kill.sh

echo "=== Pod Kill 混沌实验 ==="
echo ""

# 1. 记录初始状态
echo "初始状态:"
kubectl get pods -n production -l app=sptag-search
kubectl top pod -n production -l app=sptag-search

# 2. 记录QPS基准
echo ""
echo "基准QPS:"
curl -s http://sptag-search:8001/metrics | jq '.qps'

# 3. 应用混沌
echo ""
echo "应用混沌实验..."
kubectl apply -f pod_kill_experiment.yaml

# 4. 监控影响
echo ""
echo "监控实验过程 (60秒)..."
for i in {1..60}; do
    sleep 1
    READY=$(kubectl get pods -n production -l app=sptag-search | grep "Running" | wc -l)
    QPS=$(curl -s http://sptag-search:8001/metrics | jq '.qps // ""')
    echo "[$i] Ready Pods: $READY, QPS: $QPS"
done

# 5. 恢复
echo ""
echo "清理实验..."
kubectl delete -f pod_kill_experiment.yaml

# 6. 验证恢复
echo ""
echo "验证恢复..."
sleep 30
kubectl get pods -n production -l app=sptag-search

# 7. 分析结果
echo ""
echo "实验分析:"
echo "✓ Pod自动重启：是/否"
echo "✓ 服务可用性：保持/丢失"
echo "✓ QPS恢复时间："
```

### 实验检查清单

```markdown
## 实验前检查
- [ ] 确认集群有足够资源
- [ ] HPA已配置
- [ ] 监控已配置
- [ ] 通知已设置
- [ ] 备份已创建

## 实验中监控
- [ ] QPS下降 < 50%
- [ ] 错误率 < 5%
- [ ] P99延迟 < 500ms
- [ ] 无数据丢失

## 实验后验证
- [ ] 所有Pod恢复正常
- [ ] 无残留影响
- [ ] 性能恢复到基准
- [ ] 无日志错误
```

---

## 实验2: 网络故障

### 实验目标
测试网络延迟、丢包、分区的影响

### 网络延迟注入

```yaml
# network_delay_experiment.yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: sptag-network-delay
spec:
  selector:
    namespaces:
      - production
    labelSelectors:
      app: sptag-search
  mode: all
  action: delay
  delay:
    latency: "100ms"
    correlation: "100ms"
    jitter: 10ms
  direction: to
  duration: "60s"
```

### 网络丢包注入

```yaml
# network_loss_experiment.yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: NetworkChaos
metadata:
  name: sptag-network-loss
spec:
  selector:
    namespaces:
      - production
    labelSelectors:
      app: sptag-search
  mode: all
  action: loss
  loss:
    loss: 50
    correlation: "50"
  direction: both
  duration: "30s"
```

### 执行实验

```bash
#!/bin/bash
# run_network_chaos.sh

echo "=== 网络混沌实验 ==="
echo ""

# 实验前基准测试
echo "测试网络延迟..."
ping -c 10 sptag-search

echo "测试QPS..."
for i in {1..10}; do
    QPS=$(curl -s -w "%{speed_download}" -o /dev/null http://sptag-search:8001/search)
    echo "Request $i: ${QPS} bytes/s"
done

# 应用网络延迟
echo ""
echo "应用100ms延迟..."
kubectl apply -f network_delay_experiment.yaml

sleep 5
echo "测试延迟..."
ping -c 5 sptag-search

sleep 25
kubectl delete -f network_delay_experiment.yaml

echo ""
echo "验证网络恢复..."
ping -c 5 sptag-search
```

---

## 实验3: 资源耗尽

### CPU资源压力

```yaml
# resource_stress_cpu.yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: StressChaos
metadata:
  name: sptag-stress-cpu
spec:
  selector:
    namespaces:
      - production
    labelSelectors:
      app: sptag-search
  mode: one
  stressors:
    cpu:
      workers: 4
      load: 90  # 90% CPU
      options: ["--cpu=1"]  # CPU压力测试
  duration: "60s"
```

### 内存压力

```yaml
# resource_stress_memory.yaml
apiView: chaos-mesh.org/v1alpha1
kind: StressChaos
metadata:
  name: sptag-stress-mem
spec:
  selector:
    namespaces:
      - production
    labelSelectors:
      app: sptag-search
  mode: one
  stressors:
    memory:
      size: "90%"  # 90%内存
      workers: 4
      options: ["--vm 1", "--vm-bytes 128M"]  # 内存压力
  duration: "60s"
```

---

## 实验4: 混合故障场景

### 场景：黑色星期五模拟

```yaml
# black_friday_simulation.yaml
apiVersion: chaos-mesh.org/v1alpha1
kind: Schedule
metadata:
  name: black-friday-sim
spec:
  schedule: "0 14 * * 5"  # 每周五14:00
  concurrencyPolicy: Forbid
  deadline: 600  # 10分钟
  experiments:
  - name: high-traffic-sim
    # 在此期间模拟高流量
    # 使用外部工具生成流量

  - name: pod-kill-during-peak
    # 峰值期间杀死Pod
    spec:
      selector:
        labelSelectors:
          app: sptag-search
      mode: random
      action: pod-kill
      percent: 10  # 随机杀死10%的Pod
      duration: "120s"

  - name: network-delay
    spec:
      selector:
        labelSelectors:
          app: sptag-search
      mode: all
      action: delay
      delay:
        latency: "200ms"
      duration: "180s"
```

---

## 实战项目：混沌工程平台

### 项目要求

```cpp
// chaos_platform.cpp
// 构建简单的混沌工程框架

namespace ChaosEngineering {

    // 故障注入接口
    class FaultInjector {
    public:
        virtual ~FaultInjector() = default;
        virtual void Inject() = 0;
        virtual void Recover() = 0;
        virtual std::string GetName() = 0;
    };

    // Pod故障注入
    class PodKiller : public FaultInjector {
    public:
        void Inject() override {
            // 随机选择Pod并删除
            std::string pod = SelectRandomPod();
            DeletePod(pod);
        }

        void Recover() override {
            // 等待自动恢复
        }

        std::string GetName() override {
            return "PodKiller";
        }
    };

    // 网络延迟注入
    class NetworkDelayer : public FaultInjector {
    public:
        NetworkDelay(int delay_ms) : delay_ms_(delay_ms) {}

        void Inject() override {
            // 使用tc命令添加延迟
            AddNetworkDelay(delay_ms_);
        }

        void Recover() override {
            RemoveNetworkDelay();
        }

        std::string GetName() override {
            return "NetworkDelayer";
        }

    private:
        int delay_ms_;

        void AddNetworkDelay(int delay) {
            std::string cmd = "tc qdisc add dev eth0 root netem delay " +
                               std::to_string(delay) + "ms";
            system(cmd.c_str());
        }

        void RemoveNetworkDelay() {
            system("tc qdisc del dev eth0 root netem delay");
        }
    };

    // 混沌实验编排器
    class ChaosOrchestrator {
    public:
        void RegisterExperiment(std::unique_ptr<FaultInjector> injector) {
            injectors_.push_back(std::move(injector));
        }

        void RunExperiment() {
            std::cout << "Starting chaos experiment..." << std::endl;

            // 注入所有故障
            for (auto& injector : injectors_) {
                std::cout << "Injecting: " << injector->GetName() << std::endl;
                injector->Inject();
            }

            // 等待一段时间
            std::this_thread::sleep_for(std::chrono::seconds(60));

            // 恢复
            for (auto& injector : injectors_) {
                std::cout << "Recovering: " << injector->GetName() << std::endl;
                injector->Recover();
            }
        }

    private:
        std::vector<std::unique_ptr<FaultInjector>> injectors_;

        std::string SelectRandomPod() {
            // kubectl get pods -o json | jq ...
            return "sptag-search-abc123";
        }

        void DeletePod(const std::string& pod) {
            std::string cmd = "kubectl delete pod " + pod;
            system(cmd.c_str());
        }
    };

    // 使用示例
    void RunChaosDemo() {
        ChaosOrchestrator orchestrator;

        // 注册故障注入器
        orchestrator.RegisterExperiment(
            std::make_unique<PodKiller>()
        );

        orchestrator.RegisterExperiment(
            std::make_unique<NetworkDelayer>(100)
        );

        // 运行实验
        orchestrator.RunExperiment();
    }
}
```

---

## 实战演练：完整流程

### 演练脚本

```bash
#!/bin/bash
# chaos_drill.sh
# 混沌工程实战演练

echo "=========================================="
echo "混沌工程实战演练"
echo "=========================================="
echo ""

PHASE="基线测试"

case $PHASE in
    "基线测试")
        echo "=== Phase 1: 基线测试 ==="
        echo ""
        echo "1. 部署SPTAG服务"
        kubectl apply -f sptag-deployment.yaml

        echo "2. 运行基准测试"
        ./load_generator.sh --duration 300 --qps 5000

        echo "3. 记录基线指标"
        ./collect_metrics.sh > baseline.txt

        echo "基线测试完成，查看 baseline.txt"
        ;;

    "故障注入")
        echo "=== Phase 2: 故障注入 ==="
        echo ""
        echo "选择故障类型:"
        echo "  1) Pod故障"
        echo "  "2) 网络延迟"
        echo "   3) 资源压力"
        echo "  4) 混合故障"

        read -p "选择: " choice

        case $choice in
            1)
                kubectl apply -f pod_kill_experiment.yaml
                ;;
            2)
                kubectl apply -f network_delay_experiment.yaml
                ;;
            3)
                kubectl apply -f resource_stress_cpu.yaml
                ;;
            4)
                kubectl apply -f black_friday_simulation.yaml
                ;;
        esac

        ./monitor_impact.sh
        ;;

    "结果分析")
        echo "=== Phase 3: 结果分析 ==="
        echo ""
        echo "生成实验报告..."

        ./generate_report.sh > experiment_report.txt

        echo ""
        echo "关键指标:"
        echo "  QPS下降: %"
        echo "  错误率: %"
        echo "  恢复时间: 秒"
        ;;

    "改进")
        echo "=== Phase 4: 改进 ==="
        echo ""
        echo "根据实验结果，提出改进措施:"
        echo "1. 调整HPA阈值"
        "2. 添加更多副本"
        "3. 优化超时配置"
        "4. 实现熔断机制"
        ;;
esac
```

---

## 学习检查清单

### 基础知识 ✓
- [ ] 理解混沌工程原理
- [ ] 掌握故障注入技术
- [ ] 了解弹性设计原则

### 实践技能 ✓
- [ ] 能够配置Chaos Mesh
- [ ] 能够设计混沌实验
- [ ] 能够分析实验结果
- [ ] 能够改进系统弹性

### 高级技能 ✓
- [ ] 自动化混沌实验
- [ ] 混沌实验编排
- [ ] 度量弹性系统
- [ ] 建立弹性文化

---

## 常见错误与解决方案

### 错误1: 实验导致生产事故

```bash
# 预防措施

# 1. 实验前检查
echo "实验前检查清单:"
echo "  ✓ 非生产环境"
echo "  ✓ 团队已通知"
echo "  ✓ 回滚方案准备"
echo "  ✓ 监控已配置"

# 2. 使用渐进式实验
# 先小范围 → 再扩大
# 先低风险 → 再高风险

# 3. 设置自动回滚
kubectl apply -f rollback_config.yaml

# 4. 设置告警
kubectl apply -f experiment_alerts.yaml
```

### 错误2: 实验无法恢复

```bash
# 强制恢复

# 1. 删除实验
kubectl delete -f <experiment>

# 2. 手动恢复服务
kubectl rollout undo deployment/sptag-search

# 3. 扩容到正常副本数
kubectl scale deployment/sptag-search --replicas=10

# 4. 重启所有Pod
kubectl delete pods -l app=sptag-search
```

---

## 教师寄语

混沌工程的核心不是"搞破坏"，而是**通过主动发现故障来提高系统弹性**。

**记住**:
- 小心谨慎，逐步推进
- 做好回滚准备
- 充分监控告警
- 记录每次实验

**最佳实践**:
1. 从小实验开始
2. 在测试环境充分验证
3. 逐步扩大范围
4. 建立弹性文化

---

**课程提醒**: 混沌工程是一项高级技术。在应用到生产环境前，务必在测试环境充分验证！

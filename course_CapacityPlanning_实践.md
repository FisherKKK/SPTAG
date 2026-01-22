# 容量规划与自动扩缩容 - 弹性伸缩系统

## 课程目标

通过本课程，你将：
1. 掌握容量规划方法
2. 实现自动扩缩容
3. 学习预测性扩容
4. 实战：构建弹性系统

## 一、容量规划基础

### 1.1 容量规划要素

```cpp
/*
容量规划三要素:

1. 预测 (Forecasting)
   - 基于历史数据
   - 考虑季节性
   - 考虑增长趋势

2. 预留 (Buffer)
   - 峰值预留: 应对突发流量
   - 安全边际: 应对预测误差
   - 容量缓冲: 维护窗口

3. 约束 (Constraints)
   - 预算约束
   - 资源上限
   - 交付时间
*/
```

### 1.2 容量评估指标

```cpp
namespace CapacityPlanning {

    // 容量评估
    class CapacityAssessment {
    public:
        struct CapacityMetrics {
            // 当前容量
            float current_qps;
            int num_instances;
            float cpu_utilization;
            float memory_utilization;

            // 性能指标
            float p99_latency_ms;
            float error_rate;

            // 剩余容量
            float headroom_ratio;  // 剩余比例
            float max_qps;          // 最大QPS
        };

        CapacityMetrics AssessCapacity() {
            CapacityMetrics metrics;

            // 从监控系统获取当前指标
            // Prometheus查询示例:
            // rate(http_requests_total[5m])
            // histogram_quantile(0.99, http_request_duration_seconds_bucket[5m])

            metrics.current_qps = GetQPS();
            metrics.num_instances = GetInstanceCount();
            metrics.cpu_utilization = GetCPUUtilization();
            metrics.p99_latency_ms = GetP99Latency();

            // 计算剩余容量
            // 假设线性扩展
            float per_instance_cpu = metrics.cpu_utilization / metrics.num_instances;
            float max_instances = 1.0f / per_instance_cpu;  // CPU满载时
            float headroom = max_instances - metrics.num_instances;
            metrics.headroom_ratio = headroom / metrics.num_instances;

            // 估算最大QPS
            // 假设CPU和QPS线性相关
            metrics.max_qps = metrics.current_qps / metrics.cpu_utilization;

            return metrics;
        }

    private:
        float GetQPS() { return 5000.0f; }
        int GetInstanceCount() { return 5; }
        float GetCPUUtilization() { return 0.6f; }
        float GetP99Latency() { return 50.0f; }
    };

}
```

## 二、自动扩缩容

### 2.1 水平扩缩容(HPA)

```yaml
# Kubernetes Horizontal Pod Autoscaler

apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: vector-search-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: vector-search

  # 最小副本数
  minReplicas: 3

  # 最大副本数
  maxReplicas: 50

  # 目标指标
  metrics:
    # CPU利用率
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70

    # 自定义指标 (QPS)
    - type: Pods
      pods:
        metric:
          name: search_requests_per_second
        target:
          type: AverageValue
          averageValue: "1000"

  # 行为配置
  behavior:
    scaleUp:
      # 扩容稳定窗口
      stabilizationWindowSeconds: 60
      # 扩容策略
      policies:
        - type: Pods
          value: 4
          periodSeconds: 60
        - type: Percent
          value: 50
          periodSeconds: 60

    scaleDown:
      # 缩容稳定窗口 (避免抖动)
      stabilizationWindowSeconds: 300
      policies:
        - type: Pods
          value: 2
          periodSeconds: 120
```

### 2.2 基于队列的扩容

```cpp
namespace AutoScaling {

    // Kubernetes-based (KEDA) 基于队列的自动扩缩
    class QueueBasedScaler {
    public:
        /*
        ------------------------------------------------
        基于消息队列的扩容:
        ------------------------------------------------

        场景:
        - 生产者将任务放入消息队列
        - 消费者处理任务
        - 根据队列深度动态调整消费者数量

        扩容策略:
        - queue_length > threshold → scale up
        - queue_length < target    → scale down
        */

        void ScaleBasedOnQueue() {
            // 1. 查询队列长度
            int queue_length = GetQueueLength();
            printf("Queue length: %d\n", queue_length);

            // 2. 获取当前消费者数量
            int current_consumers = GetConsumerCount();
            printf("Current consumers: %d\n", current_consumers);

            // 3. 计算需要的消费者数
            int target_consumers = CalculateTargetConsumers(queue_length);

            // 4. 扩缩容
            if (target_consumers > current_consumers) {
                int scale_up = std::min(target_consumers - current_consumers, max_scale_up_);

                printf("Scaling up by %d\n", scale_up);
                ScaleUp(scale_up);
            }
            else if (target_consumers < current_consumers - scale_down_threshold_) {
                int scale_down = current_consumers - target_consumers;

                printf("Scaling down by %d\n", scale_down);
                ScaleDown(scale_down);
            }
        }

    private:
        int GetQueueLength() {
            // 从RabbitMQ、Kafka等查询
            return 0;
        }

        int GetConsumerCount() {
            // 从Kubernetes API查询Pod数量
            return 0;
        }

        int CalculateTargetConsumers(int queue_length) {
            // 目标: 每个消费者处理target_queue_size_个消息
            return (queue_length + target_queue_size_ - 1) / target_queue_size_;
        }

        void ScaleUp(int count) {
            // kubectl scale deployment consumer --replicas=$count
        }

        void ScaleDown(int count) {
        }

        int target_queue_size_ = 100;  // 每消费者处理100个消息
        int max_scale_up_ = 10;         // 最多一次扩容10个
        int scale_down_threshold_ = 2;   // 缩容阈值
    };

}
```

## 三、预测性扩容

### 3.1 基于时间序列的预测

```cpp
namespace PredictiveScaling {

    // 预测性扩容
    class PredictiveScaler {
    public:
        /*
        ------------------------------------------------
        预测方法:
        ------------------------------------------------

        1. 移动平均 (Moving Average)
        - 简单
        - 适合稳定负载

        2. 指数平滑 (Exponential Smoothing)
        - 考虑近期更多
        - 适应变化

        3. ARIMA
        - 自回归集成移动平均
        - 考虑趋势和季节性

        4. Prophet (Facebook)
        - 处理节假日
        - 处理趋势变化
        */

        struct PredictionResult {
            float predicted_qps;
            float confidence_interval_lower;
            float confidence_interval_upper;
            int predicted_instances;
        };

        // 简单移动平均
        PredictionResult PredictMovingAverage(
            const std::vector<float>& history,
            int window_size) {

            if (history.size() < window_size) {
                printf("Not enough data for prediction\n");
                return {};
            }

            // 计算移动平均
            float sum = 0;
            for (int i = history.size() - window_size; i < history.size(); i++) {
                sum += history[i];
            }
            float avg = sum / window_size;

            // 计算标准差（置信区间）
            float std_dev = 0;
            for (int i = history.size() - window_size; i < history.size(); i++) {
                float diff = history[i] - avg;
                std_dev += diff * diff;
            }
            std_dev = std::sqrt(std_dev / window_size);

            PredictionResult result;
            result.predicted_qps = avg;
            result.confidence_interval_lower = avg - 2 * std_dev;
            result.confidence_interval_upper = avg + 2 * std_dev;

            // 估算需要的实例数
            // 假设每个实例处理qps_per_instance
            result.predicted_instances = static_cast<int>(
                std::ceil(avg / qps_per_instance_));

            return result;
        }

        // 提前扩容
        void ProactiveScaling() {
            // 获取历史数据
            auto history = GetHistoricalQPS();  // 过去7天

            // 预测下一个小时的负载
            auto prediction = PredictMovingAverage(history, 24);  // 24小时窗口

            printf("Predicted QPS: %.0f (%.0f - %.0f)\n",
                   prediction.predicted_qps,
                   prediction.confidence_interval_lower,
                   prediction.confidence_interval_upper);

            // 提前扩容
            int current_instances = GetInstanceCount();

            if (prediction.predicted_instances > current_instances) {
                int scale_up = prediction.predicted_instances - current_instances;

                // 添加缓冲
                scale_up = static_cast<int>(scale_up * 1.2f);

                printf("Proactive scaling up by %d instances\n", scale_up);
                ScaleUp(scale_up);
            }
        }

    private:
        std::vector<float> GetHistoricalQPS() {
            return {};
        }

        int GetInstanceCount() {
            return 5;
        }

        void ScaleUp(int count) {
        }

        float qps_per_instance_ = 1000.0f;
    };

}
```

## 四、成本优化

### 4.1 Spot实例策略

```cpp
namespace CostOptimization {

    // Spot实例成本优化
    class SpotInstanceStrategy {
    public:
        /*
        ------------------------------------------------
        Spot实例使用策略:
        ------------------------------------------------

        策略1: 混合使用
        - On-Demand: 基准容量
        - Spot: 峰值容量

        策略2: 分散Spot池
        - 使用多种实例类型
        - 提高Spot可用性

        策略3: 中断处理
        - 优雅关闭
        - 保存状态
        - 快速替换
        */

        void DeployMixedInstances() {
            // AWS Auto Scaling组配置
            // MixedInstancesPolicy:
            //   Instances:
            //     - InstanceType: m5.large
            //       WeightedCapacity: 1
            //     - InstanceType: m5a.large
            //       WeightedCapacity: 1
            //     - InstanceType: m5.2xlarge
            //       WeightedCapacity: 2
            //   OnDemandBaseCapacity: 2
            //   OnDemandPercentageAboveBaseCapacity: 0
            //   SpotAllocationStrategy: capacity-optimized
        }

        void HandleSpotInterruption(const std::string& instance_id) {
            printf("Spot interruption warning: %s\n", instance_id.c_str());

            // 1. 保存状态到S3/EBS
            SaveCheckpoint(instance_id);

            // 2. 优雅关闭 ( drain connections )
            DrainConnections(instance_id);

            // 3. 等待新实例启动
            // Auto Scaling会自动替换

            // 4. 从检查点恢复
            // 新实例启动后加载
        }

    private:
        void SaveCheckpoint(const std::string& instance_id) {
            // 保存内存状态到持久存储
        }

        void DrainConnections(const std::string& instance_id) {
            // 从负载均衡器移除
            // 等待现有连接完成
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **容量规划**: 预测、预留、约束
2. **自动扩缩容**: HPA、KEDA
3. **预测性扩容**: 时间序列预测、提前扩容
4. **成本优化**: Spot实例、按需分配

### 扩缩容决策树

```
当前负载 > 70%
  ├─ 趋势上升 → 扩容
  └─ 趋势下降 → 等待

当前负载 < 30%
  ├─ 持续10分钟 → 缩容
  └─ 否 → 等待

预测负载 > 当前
  ├─ 置信度高 → 提前扩容
  └─ 置信度低 → 等待
```

### 扩展资源

- [Kubernetes HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/)
- [KEDA](https://keda.sh/)
- [AWS Auto Scaling](https://docs.aws.amazon.com/autoscaling/)

---

**课程提醒**: 自动扩缩容不是银弹。需要结合业务特点、成本预算、性能要求来设计。建议设置合理的最小/最大值，避免无限扩容带来的成本爆炸。

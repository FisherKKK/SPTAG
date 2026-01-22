# 成本优化与云资源管理 - 性能与成本的平衡

## 课程目标

通过本课程，你将：
1. 理解云资源成本模型
2. 掌握成本优化策略
3. 学习自动扩缩容技术
4. 实战：构建高性价比向量搜索系统

## 一、成本模型分析

### 1.1 云成本构成

```cpp
/*
云服务成本模型:

1. 计算成本 (Compute)
   - EC2/VM实例: 按小时计费
   - 容器服务: 按vCPU和内存
   - GPU实例: 昂贵 ($3-10/小时)

2. 存储成本 (Storage)
   - 块存储: EBS/Persistent Disk ($0.10-0.50/GB/月)
   - 对象存储: S3/Blob Storage ($0.02/GB/月)
   - 文件存储: EFS/File Store

3. 网络成本 (Network)
   - 数据传输: 出站流量收费
   - 跨区域: 更贵
   - 专有线路: 固定费用

4. 数据库成本 (Database)
   - 托管数据库: 按实例大小
   - 读吞吐量/写吞吐量

向量搜索系统的成本特点:
- 内存密集 (大内存实例贵)
- CPU密集 (计算量大)
- 网络密集 (数据传输多)
*/
```

### 1.2 成本追踪

```cpp
namespace CostManagement {

    // 云资源成本追踪
    class CloudCostTracker {
    public:
        struct ResourceCost {
            std::string resource_id;
            std::string resource_type;  // "EC2", "EBS", "S3"
            float hourly_cost;
            float monthly_cost;

            // 使用指标
            float cpu_utilization;
            float memory_utilization;
            float request_count;
            float data_transfer_gb;
        };

        struct CostBreakdown {
            float compute_cost = 0.0f;
            float storage_cost = 0.0f;
            float network_cost = 0.0f;
            float database_cost = 0.0f;
            float total_cost = 0.0f;

            // 单位查询成本
            float cost_per_1000_queries;
        };

        // 计算资源成本
        CostBreakdown CalculateCost(const std::vector<ResourceCost>& resources) {
            CostBreakdown breakdown;

            for (const auto& resource : resources) {
                if (resource.resource_type == "EC2" ||
                    resource.resource_type == "Container") {
                    breakdown.compute_cost += resource.monthly_cost;
                }
                else if (resource.resource_type == "EBS" ||
                        resource.resource_type == "S3") {
                    breakdown.storage_cost += resource.monthly_cost;
                }
                // 网络成本根据数据传输量计算
                breakdown.network_cost += resource.data_transfer_gb * 0.09f;  // $0.09/GB
            }

            breakdown.total_cost = breakdown.compute_cost +
                                  breakdown.storage_cost +
                                  breakdown.network_cost +
                                  breakdown.database_cost;

            return breakdown;
        }

        // 计算单位查询成本
        float CalculateCostPerQuery(const CostBreakdown& cost,
                                   float monthly_queries) {
            return (cost.total_cost / monthly_queries) * 1000.0f;  // per 1000 queries
        }
    };

}
```

## 二、成本优化策略

### 2.1 实例类型选择

```cpp
namespace Optimization {

    // 实例类型优化选择
    class InstanceSelector {
    public:
        struct InstanceType {
            std::string name;
            int vcpus;
            float memory_gb;
            float hourly_cost;
            float memory_cost_per_gb;
            float cpu_cost_per_vcpu;
        };

        struct WorkloadProfile {
            int cpu_cores_required;
            float memory_gb_required;
            float storage_gb_required;
            float monthly_queries;
            float p95_latency_ms;
        };

        // 选择最优实例类型
        InstanceType SelectOptimalInstance(const WorkloadProfile& workload,
                                         bool prefer_cost = true) {
            // 1. 过滤满足资源需求的实例
            auto candidates = FilterByRequirements(workload);

            // 2. 评分
            std::map<std::string, float> scores;
            for (const auto& instance : candidates) {
                float score = CalculateScore(instance, workload, prefer_cost);
                scores[instance.name] = score;
            }

            // 3. 选择最高分
            auto it = std::max_element(scores.begin(), scores.end(),
                                     [](const auto& a, const auto& b) {
                                         return a.second < b.second;
                                     });

            for (const auto& instance : candidates) {
                if (instance.name == it->first) {
                    return instance;
                }
            }

            return candidates[0];
        }

    private:
        std::vector<InstanceType> FilterByRequirements(
            const WorkloadProfile& workload) {

            std::vector<InstanceType> filtered;

            // AWS实例类型示例
            std::vector<InstanceType> all_instances = {
                // 通用型
                {"m5.large", 2, 8.0f, 0.096f, 0.012f, 0.048f},
                {"m5.xlarge", 4, 16.0f, 0.192f, 0.012f, 0.048f},
                {"m5.2xlarge", 8, 32.0f, 0.384f, 0.012f, 0.048f},
                {"m5.4xlarge", 16, 64.0f, 0.768f, 0.012f, 0.048f},

                // 内存优化型
                {"r5.large", 2, 16.0f, 0.126f, 0.008f, 0.063f},
                {"r5.xlarge", 4, 32.0f, 0.252f, 0.008f, 0.063f},
                {"r5.2xlarge", 8, 64.0f, 0.504f, 0.008f, 0.063f},
                {"r5.4xlarge", 16, 128.0f, 1.008f, 0.008f, 0.063f},

                // 内存超优化型
                {"x1e.xlarge", 4, 122.0f, 0.668f, 0.005f, 0.167f},
                {"x1e.2xlarge", 8, 244.0f, 1.336f, 0.005f, 0.167f},
            };

            for (const auto& instance : all_instances) {
                if (instance.vcpus >= workload.cpu_cores_required &&
                    instance.memory_gb >= workload.memory_gb_required) {
                    filtered.push_back(instance);
                }
            }

            return filtered;
        }

        float CalculateScore(const InstanceType& instance,
                           const WorkloadProfile& workload,
                           bool prefer_cost) {
            // 多目标评分
            float cost_score = 1.0f / instance.hourly_cost;
            float utilization_score =
                (workload.cpu_cores_required / instance.vcpus +
                 workload.memory_gb_required / instance.memory_gb) / 2.0f;

            if (prefer_cost) {
                // 优先成本
                return 0.7f * cost_score + 0.3f * utilization_score;
            }
            else {
                // 优先资源利用率
                return 0.3f * cost_score + 0.7f * utilization_score;
            }
        }
    };

}
```

### 2.2 Spot实例利用

```cpp
namespace Optimization {

    // Spot实例: 抢占式实例，成本可低90%
    class SpotInstanceManager {
    public:
        struct SpotStrategy {
            float spot_instance_percentage;  // Spot实例占比
            float on_demand_base;           // 按需实例最低数量
            float max_savings;
            float interruption_risk;
        };

        // Spot实例组配置
        struct SpotFleet {
            std::vector<std::string> instance_pools;  // 多种实例类型
            int target_capacity;
            int total_capacity;
            float spot_price_limit;

            // 容错策略
            bool use_instance_store;
            bool checkpoint_enabled;
            int graceful_shutdown_timeout_sec;
        };

        // 创建Spot实例组
        SpotFleet CreateSpotFleet(int target_capacity) {
            SpotFleet fleet;

            // 策略: 使用多种实例类型降低中断风险
            // 容量分散
            fleet.instance_pools = {
                "m5.2xlarge",  // 25%
                "m5a.2xlarge", // 25%
                "m5n.2xlarge", // 25%
                "c5.2xlarge"   // 25%
            };

            fleet.target_capacity = target_capacity;
            fleet.total_capacity = target_capacity * 1.2f;  // 超额20%应对中断
            fleet.spot_price_limit = 0.5f;  // 最高按需价的50%

            // 容错配置
            fleet.use_instance_store = false;  // 使用EBS保持数据
            fleet.checkpoint_enabled = true;   // 启用检查点
            fleet.graceful_shutdown_timeout_sec = 120;

            return fleet;
        }

        // 处理Spot中断通知
        void OnSpotInterruptionWarning(const std::string& instance_id) {
            // AWS会提前2分钟发送中断警告

            // 1. 检查点保存
            if (checkpoint_enabled_) {
                SaveCheckpoint(instance_id);
            }

            // 2. 优雅下线
            DrainTraffic(instance_id);

            // 3. 替换实例
            // 等待新的Spot实例或按需实例启动
            // 状态同步会自动处理
        }

    private:
        void SaveCheckpoint(const std::string& instance_id) {
            // 保存内存索引到持久存储
            auto index_data = index_->Serialize();
            std::string checkpoint_path = "/checkpoints/" + instance_id + "_checkpoint.bin";
            WriteToS3(checkpoint_path, index_data);
        }

        void DrainTraffic(const std::string& instance_id) {
            // 从负载均衡器移除
            load_balancer_->DeregisterInstance(instance_id);

            // 等待现有请求完成
            std::this_thread::sleep_for(
                std::chrono::seconds(graceful_shutdown_timeout_sec_));
        }

        bool checkpoint_enabled_ = true;
        int graceful_shutdown_timeout_sec_ = 120;
        std::shared_ptr<VectorIndex> index_;
        std::shared_ptr<LoadBalancer> load_balancer_;
    };

}
```

### 2.3 自动扩缩容

```cpp
namespace AutoScaling {

    // 自动扩缩容策略
    class AutoScalingPolicy {
    public:
        struct ScalingMetric {
            std::string name;  // "CPU", "Memory", "RequestCount"
            float target_value;
            float scale_up_threshold;
            float scale_down_threshold;
            float cooldown_seconds;
        };

        struct ScalingAction {
            int instance_count_delta;
            bool scale_up;
            std::string reason;
        };

        // 基于指标的扩缩容决策
        ScalingAction DecideScaling(const std::map<std::string, float>& metrics,
                                   int current_instances) {
            // 规则1: CPU使用率
            float cpu = metrics.at("cpu_utilization");
            if (cpu > 80.0f && current_instances < max_instances_) {
                return {2, true, "CPU utilization > 80%"};
            }
            if (cpu < 20.0f && current_instances > min_instances_) {
                return {-1, false, "CPU utilization < 20%"};
            }

            // 规则2: 请求队列长度
            float queue_length = metrics.at("queue_length");
            if (queue_length > 1000 && current_instances < max_instances_) {
                return {3, true, "Queue length too long"};
            }

            // 规则3: 响应时间
            float p95_latency = metrics.at("p95_latency_ms");
            if (p95_latency > latency_threshold_ms_ &&
                current_instances < max_instances_) {
                return {2, true, "P95 latency exceeded"};
            }

            // 无需扩缩容
            return {0, false, "Metrics within target"};
        }

        // 预测性扩缩容
        int PredictiveScaling(const std::vector<float>& historical_load) {
            // 基于历史负载预测未来需求
            // 使用简单移动平均或更复杂的时序模型

            // 1. 计算趋势
            float trend = CalculateTrend(historical_load);

            // 2. 预测下一时刻负载
            float current_load = historical_load.back();
            float predicted_load = current_load + trend;

            // 3. 计算所需实例数
            int predicted_instances =
                static_cast<int>(std::ceil(predicted_load / target_cpu_per_instance_));

            // 4. 提前扩容 (lead time)
            predicted_instances = std::max(predicted_instances, min_instances_);
            predicted_instances = std::min(predicted_instances, max_instances_);

            return predicted_instances;
        }

    private:
        float CalculateTrend(const std::vector<float>& data) {
            if (data.size() < 2) return 0.0f;

            // 简单线性回归
            int n = data.size();
            float sum_x = 0, sum_y = 0, sum_xy = 0, sum_x2 = 0;

            for (int i = 0; i < n; i++) {
                sum_x += i;
                sum_y += data[i];
                sum_xy += i * data[i];
                sum_x2 += i * i;
            }

            float slope = (n * sum_xy - sum_x * sum_y) /
                         (n * sum_x2 - sum_x * sum_x);

            return slope;
        }

        int min_instances_ = 2;
        int max_instances_ = 50;
        float target_cpu_per_instance_ = 60.0f;
        float latency_threshold_ms_ = 100.0f;
    };

}
```

## 三、存储成本优化

### 3.1 分层存储

```cpp
namespace Storage {

    // 分层存储策略
    class TieredStorage {
    public:
        enum class StorageTier {
            HOT,     // 热数据: 内存/SSD，快速访问
            WARM,    // 温数据: SSD，中等速度
            COLD,    // 冷数据: HDD/对象存储，低成本
            ARCHIVE  // 归档: 磁带/ Glacier，最低成本
        };

        struct DataBlock {
            VectorID start_id;
            VectorID end_id;
            std::vector<float> vectors;
            StorageTier tier;
            int64_t last_access_time;
            int access_count;
        };

        // 数据分层管理
        void ManageDataTiers() {
            auto now = GetCurrentTimeMillis();

            for (auto& block : data_blocks_) {
                int64_t age_days = (now - block.last_access_time) / (24 * 3600 * 1000);

                // 热数据: 最近访问或高频访问
                if (age_days < 1 || block.access_count > 1000) {
                    if (block.tier != StorageTier::HOT) {
                        PromoteToHot(block);
                    }
                }
                // 温数据: 最近7天访问
                else if (age_days < 7) {
                    if (block.tier != StorageTier::WARM) {
                        PromoteToWarm(block);
                    }
                }
                // 冷数据: 30天未访问
                else if (age_days < 30) {
                    if (block.tier != StorageTier::COLD) {
                        DemoteToCold(block);
                    }
                }
                // 归档: 超过90天
                else {
                    if (block.tier != StorageTier::ARCHIVE) {
                        ArchiveData(block);
                    }
                }
            }
        }

        // 访问数据时更新统计
        void OnDataAccess(VectorID vector_id) {
            auto block = FindDataBlock(vector_id);
            if (block) {
                block->access_count++;
                block->last_access_time = GetCurrentTimeMillis();

                // 如果是冷数据被访问，考虑提升到热数据
                if (block->tier == StorageTier::COLD ||
                    block->tier == StorageTier::ARCHIVE) {
                    PromoteToHot(*block);
                }
            }
        }

        // 成本估算
        float CalculateStorageCost() {
            float total_cost = 0.0f;

            for (const auto& block : data_blocks_) {
                float gb = block.vectors.size() * sizeof(float) / (1024.0f * 1024.0f * 1024.0f);

                switch (block.tier) {
                    case StorageTier::HOT:
                        total_cost += gb * 0.50f;  // $0.50/GB/月 (内存)
                        break;
                    case StorageTier::WARM:
                        total_cost += gb * 0.10f;  // $0.10/GB/月 (SSD)
                        break;
                    case StorageTier::COLD:
                        total_cost += gb * 0.01f;  // $0.01/GB/月 (HDD)
                        break;
                    case StorageTier::ARCHIVE:
                        total_cost += gb * 0.004f; // $0.004/GB/月 (Glacier)
                        break;
                }
            }

            return total_cost;  // 月成本
        }

    private:
        void PromoteToHot(DataBlock& block) {
            // 从COLD/ARCHIVE加载到内存
            if (block.tier == StorageTier::COLD || block.tier == StorageTier::ARCHIVE) {
                block.vectors = LoadFromStorage(block);
            }

            block.tier = StorageTier::HOT;
        }

        void PromoteToWarm(DataBlock& block) {
            block.tier = StorageTier::WARM;
        }

        void DemoteToCold(DataBlock& block) {
            // 保存到COLD存储，释放内存
            SaveToStorage(block);
            block.vectors.clear();
            block.tier = StorageTier::COLD;
        }

        void ArchiveData(DataBlock& block) {
            SaveToStorage(block);
            block.tier = StorageTier::ARCHIVE;
        }

        std::vector<DataBlock> data_blocks_;
    };

}
```

### 3.2 向量压缩

```cpp
namespace Compression {

    // 向量压缩降低存储成本
    class VectorCompression {
    public:
        struct CompressionResult {
            std::vector<uint8_t> compressed_data;
            float compression_ratio;
            float quality_loss;
        };

        // PQ压缩: 4-8倍压缩
        CompressionResult CompressPQ(const std::vector<float>& vector) {
            CompressionResult result;

            // Product Quantization
            // 128维 → 8个16维子向量
            int sub_dim = 16;
            int num_subvectors = vector.size() / sub_dim;

            std::vector<uint8_t> codes(num_subvectors);
            for (int i = 0; i < num_subvectors; i++) {
                // 提取子向量
                std::vector<float> subvec(vector.begin() + i * sub_dim,
                                        vector.begin() + (i + 1) * sub_dim);

                // 找到最近的质心
                uint8_t code = FindNearestCentroid(subvec, i);
                codes[i] = code;
            }

            result.compressed_data = codes;
            result.compression_ratio = vector.size() * sizeof(float) /
                                      (float)codes.size();
            result.quality_loss = 0.05f;  // 5%精度损失

            return result;
        }

        // 二值化: 32倍压缩
        CompressionResult CompressBinary(const std::vector<float>& vector) {
            CompressionResult result;

            // 计算阈值
            float threshold = ComputeThreshold(vector);

            // 二值化
            std::vector<uint8_t> binary_data((vector.size() + 7) / 8);
            for (size_t i = 0; i < vector.size(); i++) {
                if (vector[i] > threshold) {
                    binary_data[i / 8] |= (1 << (i % 8));
                }
            }

            result.compressed_data = binary_data;
            result.compression_ratio = vector.size() * sizeof(float) /
                                      (float)binary_data.size();
            result.quality_loss = 0.10f;  // 10%精度损失

            return result;
        }

        // 成本节省计算
        float CalculateCostSavings(size_t vector_count,
                                  size_t vector_dim,
                                  float compression_ratio) {
            float original_size_gb = vector_count * vector_dim * sizeof(float) /
                                   (1024.0f * 1024.0f * 1024.0f);
            float compressed_size_gb = original_size_gb / compression_ratio;

            float original_cost = original_size_gb * 0.10f;  // SSD成本
            float compressed_cost = compressed_size_gb * 0.10f;

            return original_cost - compressed_cost;
        }

    private:
        float ComputeThreshold(const std::vector<float>& vector) {
            // 中位数作为阈值
            std::vector<float> sorted = vector;
            std::sort(sorted.begin(), sorted.end());
            return sorted[sorted.size() / 2];
        }

        uint8_t FindNearestCentroid(const std::vector<float>& subvec, int sub_idx) {
            // 简化: 实际需要从codebook查找
            return 0;
        }
    };

}
```

## 四、实战案例

### 4.1 多区域部署优化

```cpp
namespace CloudDeployment {

    // 多区域部署降低网络成本
    class MultiRegionDeployment {
    public:
        struct RegionConfig {
            std::string region_id;
            float monthly_compute_cost;
            float monthly_storage_cost;
            float monthly_network_cost;

            // 流量分布
            float incoming_traffic_gb;
            float outgoing_traffic_gb;
            float inter_region_traffic_gb;
        };

        // 最优区域部署策略
        std::map<std::string, int> OptimizeRegionPlacement(
            const std::map<std::string, float>& regional_demand) {

            std::map<std::string, int> instance_allocation;

            for (const auto& [region, demand] : regional_demand) {
                // 1. 计算所需实例数
                int instances = static_cast<int>(std::ceil(demand / queries_per_instance_));

                // 2. 存储成本考虑
                // 如果区域需求大，值得部署完整索引
                // 否则考虑缓存策略

                // 3. 网络成本考虑
                // 跨区域数据传输昂贵 ($0.02+/GB)
                // 优先在需求大的区域部署

                instance_allocation[region] = instances;
            }

            return instance_allocation;
        }

        // 数据复制策略
        void ReplicateDataOptimally(const std::map<std::string, float>& demand) {
            float total_demand = 0;
            for (const auto& [region, d] : demand) {
                total_demand += d;
            }

            for (const auto& [region, d] : demand) {
                float demand_ratio = d / total_demand;

                // 策略: 高需求区域(>20%)部署完整索引
                if (demand_ratio > 0.2f) {
                    DeployFullIndex(region);
                }
                // 中等需求区域(5-20%)部署部分热数据
                else if (demand_ratio > 0.05f) {
                    DeployPartialIndex(region, 0.3f);  // 30%热数据
                }
                // 低需求区域使用远程访问
                else {
                    SetupCache(region);
                }
            }
        }

    private:
        void DeployFullIndex(const std::string& region) {
            // 部署完整向量索引
            // 优势: 低延迟，无跨区域传输
            // 成本: 高存储成本
            std::cout << "Deploying full index to " << region << "\n";
        }

        void DeployPartialIndex(const std::string& region, float hot_data_ratio) {
            // 只部署热数据
            // 冷数据跨区域访问
            std::cout << "Deploying " << (hot_data_ratio * 100)
                     << "% hot data to " << region << "\n";
        }

        void SetupCache(const std::string& region) {
            // 只部署查询缓存
            // 主要从其他区域获取数据
            std::cout << "Setting up cache in " << region << "\n";
        }

        float queries_per_instance_ = 100000.0f;
    };

}
```

### 4.2 成本监控告警

```cpp
namespace Monitoring {

    // 成本监控和告警
    class CostMonitor {
    public:
        struct CostAlert {
            std::string alert_id;
            std::string resource;
            float current_cost;
            float budget_threshold;
            std::string message;
        };

        struct Budget {
            std::string category;  // "compute", "storage", "network"
            float monthly_budget;
            float current_spend;
            float alert_threshold;  // 告警阈值 (80%)
        };

        // 监控成本
        void MonitorCosts() {
            for (auto& [category, budget] : budgets_) {
                float current_spend = GetCurrentSpend(category);
                budget.current_spend = current_spend;

                float usage_ratio = current_spend / budget.monthly_budget;

                // 超过阈值告警
                if (usage_ratio > budget.alert_threshold) {
                    CostAlert alert;
                    alert.alert_id = GenerateAlertID();
                    alert.resource = category;
                    alert.current_cost = current_spend;
                    alert.budget_threshold = budget.monthly_budget;
                    alert.message = "Cost alert: " + category +
                                   " spent $" + std::to_string(current_spend) +
                                   " / $" + std::to_string(budget.monthly_budget);

                    SendAlert(alert);

                    // 自动优化建议
                    SuggestOptimizations(category);
                }
            }
        }

        // 成本预测
        float PredictEndOfMonthCost(const std::string& category) {
            auto& budget = budgets_[category];
            float current_spend = budget.current_spend;

            // 当前是月中第几天
            int current_day = GetCurrentDayOfMonth();
            int days_in_month = GetDaysInMonth();

            // 预测
            float predicted_cost = current_spend * days_in_month / current_day;

            std::cout << "Predicted " << category << " cost: $"
                     << predicted_cost << " (budget: $"
                     << budget.monthly_budget << ")\n";

            return predicted_cost;
        }

    private:
        void SuggestOptimizations(const std::string& category) {
            std::cout << "\nOptimization suggestions for " << category << ":\n";

            if (category == "compute") {
                std::cout << "  - Consider using Spot instances (up to 90% savings)\n";
                std::cout << "  - Enable auto-scaling to scale down during low traffic\n";
                std::cout << "  - Right-size instances based on actual utilization\n";
            }
            else if (category == "storage") {
                std::cout << "  - Enable tiered storage for cold data\n";
                std::cout << "  - Use vector compression (PQ/Binary)\n";
                std::cout << "  - Delete old unused vectors\n";
            }
            else if (category == "network") {
                std::cout << "  - Deploy in multiple regions to reduce data transfer\n";
                std::cout << "  - Use CDN for static assets\n";
                std::cout << "  - Compress data in transit\n";
            }
        }

        std::map<std::string, Budget> budgets_ = {
            {"compute", {30.0f, 0.0f, 0.8f}},
            {"storage", {10.0f, 0.0f, 0.8f}},
            {"network", {5.0f, 0.0f, 0.8f}}
        };
    };

}
```

## 五、课程总结

### 关键要点

1. **成本模型**: 计算、存储、网络、数据库
2. **实例选择**: 通用型 vs 内存优化型 vs Spot实例
3. **自动扩缩容**: 基于指标和预测性扩缩容
4. **分层存储**: 热温冷归档，优化存储成本
5. **压缩技术**: PQ、二值化降低存储需求
6. **多区域**: 降低网络成本，提升用户体验

### 成本优化清单

- [ ] 使用Spot实例节省90%成本
- [ ] 启用自动扩缩容避免过度配置
- [ ] 分层存储，冷数据归档
- [ ] 向量压缩(PQ/二值化)
- [ ] 多区域部署减少数据传输
- [ ] 监控成本设置预算告警
- [ ] 定期审查未使用资源

### 成本优化潜力

| 优化项 | 节省潜力 | 实施难度 |
|--------|----------|----------|
| Spot实例 | 50-90% | 中等 |
| 自动扩缩容 | 30-50% | 简单 |
| 分层存储 | 40-60% | 中等 |
| 向量压缩 | 75-90% | 简单 |
| 多区域部署 | 20-40% | 复杂 |

### 扩展资源

- [AWS Cost Optimization](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-optimization.html)
- [Google Cloud Cost Management](https://cloud.google.com/docs/cost-management)
- [Azure Cost Management](https://docs.microsoft.com/azure/cost-management-billing)

---

**课程提醒**: "Cost is a feature" - 在设计系统时就应考虑成本。每节省1美元成本就是1美元利润。使用云服务的边际成本接近于零，但固定成本高昂，需要通过规模效应分摊。

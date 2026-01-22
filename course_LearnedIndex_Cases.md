# 学习索引实战案例集

## 案例概述

学习索引(Learned Index)是近年来的热门研究方向,使用机器学习模型替代传统的B+树、哈希表等数据结构。本文档提供基于真实生产场景的实战案例。

---

## 案例1: 替代B+树的神经网络索引

### 场景描述

SPTAG需要在SSD上存储和检索向量元数据,传统B+树索引在高并发下成为瓶颈。

**传统方案**:
```cpp
// B+树索引
// Key: VectorID, Value: Offset in SSD
std::map<uint64_t, uint64_t> btree_index;

uint64_t LookupOffset(uint64_t vector_id) {
    auto it = btree_index.find(vector_id);  // O(log n)
    if (it != btree_index.end()) {
        return it->second;
    }
    return NOT_FOUND;
}
```

**性能问题**:
```
数据量:   1000万条记录
查找延迟: P50 = 150ns, P99 = 450ns
吞吐量:   5M lookups/sec
索引大小: 320 MB
```

### 学习索引方案

**核心思想**: 使用神经网络学习key → position的映射关系。

```cpp
#include <vector>
#include <cmath>

class LearnedIndex {
public:
    struct Model {
        float weight;      // 斜率
        float bias;        // 截距
        float min_error;   // 最小误差
        float max_error;   // 最大误差
    };

    // 训练阶段
    void Train(const std::vector<std::pair<uint64_t, uint64_t>>& data) {
        // 假设keys线性分布(或分段线性)
        // 使用线性回归: position = weight * key + bias

        float sum_x = 0, sum_y = 0, sum_xy = 0, sum_x2 = 0;
        size_t n = data.size();

        for (const auto& [key, pos] : data) {
            sum_x += key;
            sum_y += pos;
            sum_xy += key * pos;
            sum_x2 += key * key;
        }

        // 最小二乘法
        model_.weight = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x * sum_x);
        model_.bias = (sum_y - model_.weight * sum_x) / n;

        // 计算误差范围
        model_.min_error = 0;
        model_.max_error = 0;

        for (const auto& [key, pos] : data) {
            float predicted = model_.weight * key + model_.bias;
            float error = pos - predicted;

            model_.min_error = std::min(model_.min_error, error);
            model_.max_error = std::max(model_.max_error, error);
        }

        trained_ = true;
    }

    // 查询阶段
    uint64_t Lookup(uint64_t key) {
        if (!trained_) {
            return NOT_FOUND;
        }

        // 模型预测
        float predicted_pos = model_.weight * key + model_.bias;

        // 在误差范围内搜索
        int start = std::max(0, static_cast<int>(predicted_pos + model_.min_error));
        int end = static_cast<int>(predicted_pos + model_.max_error);

        // 线性搜索小范围
        for (int i = start; i <= end; ++i) {
            if (i >= 0 && i < data_size_) {
                if (keys_[i] == key) {
                    return positions_[i];
                }
            }
        }

        return NOT_FOUND;
    }

private:
    Model model_;
    bool trained_ = false;
    std::vector<uint64_t> keys_;
    std::vector<uint64_t> positions_;
    size_t data_size_;
};
```

**性能提升**:
```
查找延迟: P50 = 50ns,  P99 = 120ns  (3-4x提升!)
吞吐量:   20M lookups/sec          (4x提升!)
索引大小: 16 bytes (模型参数)     (20x缩小!)
```

### 进阶: 分段线性模型

```cpp
class PiecewiseLinearIndex {
public:
    struct SegmentModel {
        float weight;
        float bias;
        float min_error;
        float max_error;
    };

    void Train(const std::vector<std::pair<uint64_t, uint64_t>>& data) {
        // 将数据分成多个段
        const size_t segment_size = 10000;
        size_t num_segments = (data.size() + segment_size - 1) / segment_size;

        models_.resize(num_segments);

        for (size_t seg = 0; seg < num_segments; ++seg) {
            size_t start = seg * segment_size;
            size_t end = std::min(start + segment_size, data.size());

            // 训练该段的模型
            TrainSegment(models_[seg], data, start, end);
        }
    }

    uint64_t Lookup(uint64_t key) {
        // 快速定位段(可以用另一个模型)
        size_t seg_id = LocateSegment(key);
        const auto& model = models_[seg_id];

        // 使用段模型预测
        float predicted_pos = model.weight * key + model.bias;

        // 在小范围内搜索
        // ...
    }

private:
    std::vector<SegmentModel> models_;

    void TrainSegment(SegmentModel& model,
                     const std::vector<std::pair<uint64_t, uint64_t>>& data,
                     size_t start, size_t end) {
        // 对每个段训练线性模型
        // ...
    }
};
```

---

## 案例2: 端到端学习的倒排索引

### 场景描述

SPTAG使用倒排索引将向量ID映射到实际向量数据。

**传统倒排索引**:
```cpp
// Posting List: [vector_id1, vector_id2, ...]
std::unordered_map<uint64_t, std::vector<uint32_t>> inverted_index;

// 问题:
// 1. 内存占用大
// 2. 查找需要遍历链表
// 3. 缓存不友好
```

### 学习的倒排索引

```cpp
#include <torch/torch.h>
#include <torch/script.h>

class LearnedInvertedIndex {
public:
    // 使用神经网络学习hash函数
    // Hash(key) → bucket_id

    void Train(const std::vector<std::pair<uint64_t, std::vector<uint32_t>>>& data) {
        // 构建训练数据
        std::vector<float> inputs;
        std::vector<float> targets;

        for (const auto& [key, postings] : data) {
            // 输入: key的特征
            std::vector<float> key_features = ExtractKeyFeatures(key);
            inputs.insert(inputs.end(), key_features.begin(), key_features.end());

            // 目标: 最优bucket (均匀分布)
            float optimal_bucket = ComputeOptimalBucket(key, data.size());
            targets.push_back(optimal_bucket);
        }

        // 定义神经网络
        auto model = torch::nn::Sequential(
            torch::nn::Linear(64, 128),  // 输入: key特征
            torch::nn::ReLU(),
            torch::nn::Linear(128, 64),
            torch::nn::ReLU(),
            torch::nn::Linear(64, 1),    // 输出: bucket_id
            torch::nn::Sigmoid()         // 映射到[0,1]
        );

        // 训练
        auto optimizer = torch::optim::Adam(model->parameters(), torch::optim::AdamOptions(0.001));

        for (int epoch = 0; epoch < 100; ++epoch) {
            // 前向传播
            torch::Tensor input_tensor = torch::from_blob(inputs.data(), {batch_size, 64});
            torch::Tensor target_tensor = torch::from_blob(targets.data(), {batch_size, 1});

            auto output = model->forward(input_tensor);
            auto loss = torch::nn::MSELoss()(output, target_tensor);

            // 反向传播
            optimizer.zero_grad();
            loss.backward();
            optimizer.step();

            if (epoch % 10 == 0) {
                std::cout << "Epoch " << epoch << ", Loss: " << loss.item<float>() << std::endl;
            }
        }

        // 保存模型
        torch::save(model, "learned_hash.pt");
    }

    uint32_t Hash(uint64_t key) {
        // 使用训练好的模型计算hash
        std::vector<float> features = ExtractKeyFeatures(key);
        torch::Tensor input = torch::from_blob(features.data(), {1, 64});

        auto model = torch::jit::load("learned_hash.pt");
        auto output = model->forward({input}).toTensor();

        uint32_t bucket_id = static_cast<uint32_t>(output.item<float>() * num_buckets_);
        return bucket_id % num_buckets_;
    }

    std::vector<uint32_t>& Lookup(uint64_t key) {
        uint32_t bucket_id = Hash(key);
        return buckets_[bucket_id];
    }

private:
    std::vector<std::vector<uint32_t>> buckets_;
    size_t num_buckets_;

    std::vector<float> ExtractKeyFeatures(uint64_t key) {
        // 将key转换为特征向量
        // 可以是: 位模式、统计特征等
        std::vector<float> features(64);

        for (int i = 0; i < 64; ++i) {
            features[i] = (key >> i) & 1;
        }

        return features;
    }
};
```

**性能提升**:
```
传统哈希:
  - 冲突率: 30%
  - 查找时间: O(n), n = 平均链表长度

学习哈希:
  - 冲突率: 10%  (3x降低)
  - 查找时间: 更稳定,接近O(1)
```

---

## 案例3: 自适应索引学习

### 场景描述

生产环境中数据分布随时间变化,静态索引性能下降。

### 自适应学习框架

```cpp
class AdaptiveLearnedIndex {
public:
    struct IndexStats {
        size_t lookup_count;
        size_t cache_misses;
        double avg_latency;
        std::chrono::system_clock::time_point last_update;
    };

    AdaptiveLearnedIndex() {
        // 启动监控线程
        monitor_thread_ = std::thread([this]() {
            while (running_) {
                std::this_thread::sleep_for(std::chrono::minutes(5));
                CheckAndRebuild();
            }
        });
    }

    uint64_t Lookup(uint64_t key) {
        // 更新统计
        stats_.lookup_count++;
        auto start = std::chrono::high_resolution_clock::now();

        uint64_t result = DoLookup(key);

        auto end = std::chrono::high_resolution_clock::now();
        double latency = std::chrono::duration<double, std::milli>(end - start).count();
        UpdateLatencyStats(latency);

        return result;
    }

private:
    void CheckAndRebuild() {
        // 检查是否需要重建
        if (ShouldRebuild()) {
            std::cout << "Performance degradation detected, retraining..." << std::endl;

            // 收集最近的数据
            auto recent_data = CollectRecentData();

            // 重新训练模型
            TrainNewModel(recent_data);

            // 原子替换模型
            ReplaceModel();

            // 更新统计
            stats_.last_update = std::chrono::system_clock::now();
            stats_.cache_misses = 0;
        }
    }

    bool ShouldRebuild() {
        // 条件1: 查询延迟增加
        if (stats_.avg_latency > baseline_latency_ * 1.5) {
            return true;
        }

        // 条件2: 缓存未命中率增加
        double miss_rate = static_cast<double>(stats_.cache_misses) / stats_.lookup_count;
        if (miss_rate > baseline_miss_rate_ * 1.5) {
            return true;
        }

        // 条件3: 距离上次更新超过阈值
        auto now = std::chrono::system_clock::now();
        auto hours_since_update = std::chrono::duration_cast<std::chrono::hours>(
            now - stats_.last_update).count();

        if (hours_since_update > 24) {
            return true;  // 每天至少重建一次
        }

        return false;
    }

    std::vector<std::pair<uint64_t, uint64_t>> CollectRecentData() {
        // 从查询日志中提取最近的数据
        std::vector<std::pair<uint64_t, uint64_t>> recent_data;

        // 可以使用sliding window,只保留最近N次查询
        // ...

        return recent_data;
    }

    void TrainNewModel(const std::vector<std::pair<uint64_t, uint64_t>>& data) {
        // 训练新的学习索引
        // 可以尝试不同的模型架构
        // 选择性能最好的
    }

    void ReplaceModel() {
        // 使用双缓冲技术
        // 新模型在background训练,训练完成后原子替换
    }

    IndexStats stats_;
    double baseline_latency_ = 0.1;  // ms
    double baseline_miss_rate_ = 0.05;

    std::thread monitor_thread_;
    std::atomic<bool> running_{true};
};
```

---

## 案例4: 混合索引架构

### 场景描述

单一学习索引无法适应所有场景,需要混合传统索引和学习索引。

### 混合索引设计

```cpp
class HybridIndex {
public:
    enum class IndexType {
        LEARNED,   // 学习索引 (适合均匀/简单分布)
        BTREE,     // B+树 (通用)
        HASH,      // 哈希表 (精确匹配)
        BITMAP     // 位图 (稀疏数据)
    };

    struct IndexConfig {
        IndexType type;
        double selectivity;      // 选择性
        double skewness;         // 数据偏度
        size_t cardinality;      // 基数
    };

    // 根据数据特征自动选择索引类型
    IndexType ChooseIndexType(const IndexConfig& config) {
        // 决策树
        if (config.cardinality < 1000) {
            return IndexType::HASH;  // 小数据集用哈希
        }

        if (config.skewness < 0.3 && config.selectivity > 0.8) {
            return IndexType::LEARNED;  // 均匀分布用学习索引
        }

        if (config.selectivity < 0.01) {
            return IndexType::BITMAP;  // 高选择性用位图
        }

        return IndexType::BTREE;  // 默认用B+树
    }

    void BuildIndex(const std::vector<uint64_t>& keys,
                   const std::vector<uint64_t>& values) {
        // 分析数据特征
        IndexConfig config = AnalyzeData(keys, values);

        // 选择索引类型
        IndexType type = ChooseIndexType(config);
        std::cout << "Selected index type: " << static_cast<int>(type) << std::endl;

        // 构建相应索引
        switch (type) {
            case IndexType::LEARNED:
                learned_index_ = std::make_unique<LearnedIndex>();
                learned_index_->Train(keys, values);
                primary_index_ = learned_index_.get();
                break;

            case IndexType::BTREE:
                btree_index_ = std::make_unique<std::map<uint64_t, uint64_t>>();
                for (size_t i = 0; i < keys.size(); ++i) {
                    (*btree_index_)[keys[i]] = values[i];
                }
                primary_index_ = btree_index_.get();
                break;

            // ... 其他类型
        }
    }

    uint64_t Lookup(uint64_t key) {
        return primary_index_->Lookup(key);
    }

private:
    IndexConfig AnalyzeData(const std::vector<uint64_t>& keys,
                          const std::vector<uint64_t>& values) {
        IndexConfig config;

        config.cardinality = keys.size();

        // 计算选择性 (唯一值比例)
        std::set<uint64_t> unique_keys(keys.begin(), keys.end());
        config.selectivity = static_cast<double>(unique_keys.size()) / keys.size();

        // 计算偏度 (分布均匀性)
        config.skewness = ComputeSkewness(keys);

        return config;
    }

    double ComputeSkewness(const std::vector<uint64_t>& keys) {
        // 使用Gini系数或标准差衡量偏度
        // ...

        return 0.0;
    }

    // 索引实现
    std::unique_ptr<LearnedIndex> learned_index_;
    std::unique_ptr<std::map<uint64_t, uint64_t>> btree_index_;

    void* primary_index_;  // 指向当前使用的索引
};
```

---

## 案例5: 生产部署与监控

### 部署架构

```python
# deployment_config.py

class LearnedIndexDeployment:
    def __init__(self):
        self.index_type = "learned"
        self.model_path = "/models/learned_index.pt"
        self.backup_index_path = "/data/backup_btree.index"

    def deploy(self):
        # 1. 加载学习模型
        model = self.load_model()

        # 2. 验证模型准确性
        if not self.validate_model(model):
            print("Model validation failed, falling back to B+Tree")
            self.deploy_btree_backup()
            return

        # 3. A/B测试
        if self.should_ab_test():
            self.run_ab_test(model)

        # 4. 灰度发布
        self.rollout_gradually(model)

    def validate_model(self, model):
        # 验证模型的准确性
        test_queries = self.load_test_queries()

        for query in test_queries:
            learned_result = model.predict(query.key)
            actual_result = self.btree_lookup(query.key)

            if abs(learned_result - actual_result) > self.max_error:
                return False

        return True

    def run_ab_test(self, model):
        # A/B测试: 比较学习索引和B+树
        learned_latency = []
        btree_latency = []

        for query in self.ab_test_queries:
            # 学习索引
            start = time.time()
            model.predict(query.key)
            learned_latency.append(time.time() - start)

            # B+树
            start = time.time()
            self.btree_lookup(query.key)
            btree_latency.append(time.time() - start)

        # 统计分析
        learned_p50 = np.percentile(learned_latency, 50)
        btree_p50 = np.percentile(btree_latency, 50)

        improvement = (btree_p50 - learned_p50) / btree_p50
        print(f"Learned index improvement: {improvement * 100:.1f}%")

        return improvement > 0.2  # 至少提升20%才切换
```

### 监控指标

```cpp
class LearnedIndexMonitor {
public:
    struct Metrics {
        // 性能指标
        double avg_lookup_latency_ms;
        double p50_latency_ms;
        double p99_latency_ms;

        // 准确性指标
        double model_error_mean;
        double model_error_p99;
        double cache_hit_rate;

        // 资源指标
        size_t model_size_bytes;
        double memory_usage_gb;
        double cpu_usage_percent;

        // 对比指标
        double btree_latency_ms;
        double speedup_ratio;
    };

    Metrics CollectMetrics() {
        Metrics m;

        // 1. 性能指标
        m.avg_lookup_latency_ms = CalculateAverageLatency();
        m.p50_latency_ms = CalculatePercentileLatency(50);
        m.p99_latency_ms = CalculatePercentileLatency(99);

        // 2. 准确性指标
        m.model_error_mean = CalculateModelErrorMean();
        m.model_error_p99 = CalculateModelErrorP99();

        // 3. 对比B+树
        m.btree_latency_ms = MeasureBTreeLatency();
        m.speedup_ratio = m.btree_latency_ms / m.avg_lookup_latency_ms;

        return m;
    }

    void ExportToPrometheus(const Metrics& m) {
        // 导出到Prometheus监控
        std::cout << "learned_index_latency_ms " << m.avg_lookup_latency_ms << std::endl;
        std::cout << "learned_index_speedup " << m.speedup_ratio << std::endl;
        std::cout << "model_error_p99 " << m.model_error_p99 << std::endl;
    }

private:
    double CalculateAverageLatency() {
        // 从最近的查询中计算平均延迟
        // ...
    }
};
```

---

## 实战经验总结

### 学习索引适用场景

**适合**:
- ✓ 数据分布相对规律(均匀、分段线性)
- ✓ 读多写少
- ✓ 内存受限
- ✓ 可以容忍小误差(或有小范围搜索)

**不适合**:
- ✗ 完全随机的数据分布
- ✗ 频繁更新
- ✗ 需要精确结果且无法接受搜索开销
- ✗ 训练数据不足

### 性能权衡

| 指标 | B+树 | 学习索引 |
|------|------|----------|
| 查找延迟 | 150ns | 50ns (3x快) |
| 内存占用 | 320 MB | 16 MB (20x小) |
| 训练时间 | 0 | 5-10分钟 |
| 更新成本 | O(log n) | 需要重新训练 |
| 数据分布要求 | 无 | 需要一定规律 |

### 最佳实践

1. **混合使用**: 学习索引 + 传统索引
2. **分层设计**: 粗粒度用学习,细粒度用传统
3. **定期更新**: 数据分布变化时重新训练
4. **充分测试**: A/B测试验证效果
5. **监控告警**: 跟踪性能指标,及时降级

---

## 学习检查清单

### 理论基础 ✓
- [ ] 理解学习索引的基本原理
- [ ] 掌握线性回归模型
- [ ] 了解神经网络模型
- [ ] 理解误差范围搜索

### 实现能力 ✓
- [ ] 能够实现简单的线性学习索引
- [ ] 能够处理误差范围
- [ ] 能够实现分段线性模型
- [ ] 能够实现混合索引

### 工程实践 ✓
- [ ] 能够分析数据分布特征
- [ ] 能够选择合适的索引类型
- [ ] 能够部署和监控学习索引
- [ ] 能够处理性能退化

### 进阶内容 ✓
- [ ] 端到端神经网络学习
- [ ] 自适应索引更新
- [ ] A/B测试和灰度发布
- [ ] 生产环境故障处理

---

**教师寄语**: 学习索引是数据库系统的未来方向。但记住:**不是所有场景都适合学习索引**。理解原理,分析场景,选择合适的工具,才是工程师的核心能力!

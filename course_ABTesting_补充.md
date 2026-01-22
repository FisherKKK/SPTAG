# A/B测试与实验框架 - 数据驱动优化

## 课程目标

通过本课程，你将：
1. 理解A/B测试原理和设计
2. 掌握统计显著性检验方法
3. 学习多臂老虎机算法
4. 实战：构建实验平台

## 一、A/B测试基础

### 1.1 为什么需要A/B测试？

```cpp
/*
直觉 vs 数据:
直觉: "这个优化应该能提升性能"
数据: "这个优化在95%置信度下提升了15%性能"

示例: 向量索引参数调优
参数A: KNN=32, EF=200
参数B: KNN=64, EF=400

直觉: 参数B应该更准确
数据: 参数B准确率提升2%，但延迟增加50%
结论: 权衡后选择参数A

A/B测试: 科学地验证假设
*/
```

### 1.2 实验设计框架

```cpp
namespace ABTesting {

    // A/B测试框架
    class ExperimentFramework {
    public:
        struct ExperimentConfig {
            std::string experiment_id;
            std::string name;
            std::string description;

            // 实验参数
            std::map<std::string, std::string> parameters;

            // 流量分配
            std::map<std::string, float> traffic_allocation;  // {"A": 0.5, "B": 0.5}

            // 评估指标
            std::vector<std::string> metrics;  // {"latency", "recall", "throughput"}

            // 显著性水平
            float significance_level = 0.05;  // 95%置信度

            // 最小样本量
            int min_sample_size = 1000;
        };

        struct VariantResult {
            std::string variant_id;  // "A" or "B"
            std::map<std::string, std::vector<float>> metric_values;

            // 统计摘要
            std::map<std::string, float> mean;
            std::map<std::string, float> std_dev;
            std::map<std::string, float> confidence_interval_lower;
            std::map<std::string, float> confidence_interval_upper;
        };

        // 创建实验
        void CreateExperiment(const ExperimentConfig& config) {
            experiments_[config.experiment_id] = config;

            // 初始化变体结果收集
            for (const auto& [variant_id, allocation] : config.traffic_allocation) {
                results_[config.experiment_id][variant_id] = VariantResult{};
            }
        }

        // 分配用户到变体
        std::string AssignVariant(const std::string& experiment_id,
                                  const std::string& user_id) {
            auto& config = experiments_[experiment_id];

            // 基于用户ID的哈希分配 (保证一致性)
            uint64_t hash = std::hash<std::string>{}(user_id + experiment_id);
            float bucket = (hash % 10000) / 10000.0f;

            // 找到对应的变体
            float cumulative = 0.0f;
            for (const auto& [variant_id, allocation] : config.traffic_allocation) {
                cumulative += allocation;
                if (bucket < cumulative) {
                    return variant_id;
                }
            }

            return "A";  // 默认对照组
        }

        // 记录指标
        void RecordMetric(const std::string& experiment_id,
                         const std::string& variant_id,
                         const std::string& metric_name,
                         float value) {
            auto& result = results_[experiment_id][variant_id];
            result.metric_values[metric_name].push_back(value);
        }
    };

}
```

## 二、统计显著性检验

### 2.1 t检验

```cpp
namespace Statistics {

    // t检验: 比较两组均值
    class TTest {
    public:
        struct TestResult {
            bool significant;           // 是否显著
            float p_value;              // p值
            float t_statistic;          // t统计量
            float mean_difference;      // 均值差
            float confidence_interval_lower;
            float confidence_interval_upper;
            std::string interpretation;
        };

        // 独立样本t检验
        static TestResult TwoSampleTTest(const std::vector<float>& group_a,
                                        const std::vector<float>& group_b,
                                        float alpha = 0.05) {
            TestResult result;

            // 1. 计算均值
            float mean_a = ComputeMean(group_a);
            float mean_b = ComputeMean(group_b);
            result.mean_difference = mean_b - mean_a;

            // 2. 计算方差
            float var_a = ComputeVariance(group_a, mean_a);
            float var_b = ComputeVariance(group_b, mean_b);

            // 3. 计算标准误差
            int n_a = group_a.size();
            int n_b = group_b.size();
            float se = std::sqrt(var_a / n_a + var_b / n_b);

            // 4. 计算t统计量
            result.t_statistic = result.mean_difference / se;

            // 5. 计算自由度 (Welch's t-test)
            float df = DegreesOfFreedom(var_a, var_b, n_a, n_b);

            // 6. 计算p值 (双尾检验)
            result.p_value = 2.0f * (1.0f - StudentTCDF(std::abs(result.t_statistic), df));

            // 7. 计算置信区间
            float t_critical = InverseStudentTCDF(1.0f - alpha / 2.0f, df);
            float margin = t_critical * se;
            result.confidence_interval_lower = result.mean_difference - margin;
            result.confidence_interval_upper = result.mean_difference + margin;

            // 8. 判断显著性
            result.significant = result.p_value < alpha;

            // 9. 解释结果
            if (result.significant) {
                result.interpretation = "差异显著 (p = " +
                                       std::to_string(result.p_value) + ")";
            }
            else {
                result.interpretation = "差异不显著 (p = " +
                                       std::to_string(result.p_value) + ")";
            }

            return result;
        }

    private:
        static float ComputeMean(const std::vector<float>& data) {
            float sum = std::accumulate(data.begin(), data.end(), 0.0f);
            return sum / data.size();
        }

        static float ComputeVariance(const std::vector<float>& data, float mean) {
            float sum_sq_diff = 0.0f;
            for (float value : data) {
                float diff = value - mean;
                sum_sq_diff += diff * diff;
            }
            return sum_sq_diff / (data.size() - 1);
        }

        static float DegreesOfFreedom(float var_a, float var_b,
                                     int n_a, int n_b) {
            float numerator = std::pow(var_a / n_a + var_b / n_b, 2);
            float denom_a = std::pow(var_a / n_a, 2) / (n_a - 1);
            float denom_b = std::pow(var_b / n_b, 2) / (n_b - 1);
            return numerator / (denom_a + denom_b);
        }

        // Student's t分布累积分布函数 (简化版)
        static float StudentTCDF(float t, float df) {
            // 实际实现应使用统计库
            // 这里简化处理
            float z = t / std::sqrt(df);
            return 0.5f * (1.0f + std::erf(z / std::sqrt(2.0f)));
        }

        // Student's t分布逆累积分布函数
        static float InverseStudentTCDF(float p, float df) {
            // 简化版: 实际应使用boost::math或类似库
            // 这里返回近似值
            if (df > 30) {
                // 大样本时近似正态分布
                if (p < 0.5f) return -InverseNormalCDF(1.0f - p);
                return InverseNormalCDF(p);
            }
            // 小样本时需要查表或迭代求解
            return 1.96f;  // 简化返回
        }

        static float InverseNormalCDF(float p) {
            // Beasley-Springer-Moro算法
            static const float a[4] = {-3.969683028665376e+01f,
                                       2.209460984245205e+02f,
                                       -2.759285104469687e+02f,
                                       1.383577518672690e+02f};
            static const float b[4] = {-5.447609879822406e+01f,
                                       1.615858368580409e+02f,
                                       -1.556989798598866e+02f,
                                       6.680131188771972e+01f};
            static const float c[4] = {-7.784894002430293e-03f,
                                       -3.223964580411365e-01f,
                                       -2.400758277161838e+00f,
                                       -2.549732539343734e+00f};
            static const float d[4] = { 7.784695709041462e-03f,
                                        3.224671290700398e-01f,
                                        2.445134137142996e+00f,
                                        3.754408661907416e+00f};

            float q, r;

            if (p < 0.02425f) {
                q = std::sqrt(-2.0f * std::log(p));
                return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4]) /
                        ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0f);
            } else if (p > 0.97575f) {
                q = std::sqrt(-2.0f * std::log(1.0f - p));
                return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4]) /
                         ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1.0f);
            } else {
                q = p - 0.5f;
                r = q * q;
                return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*q /
                       (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1.0f);
            }
        }
    };

}
```

### 2.2 多重假设检验校正

```cpp
namespace Statistics {

    // Bonferroni校正: 控制家族错误率 (FWER)
    class BonferroniCorrection {
    public:
        struct MultipleTestResult {
            std::vector<bool> significant;
            std::vector<float> adjusted_p_values;
            float family_wise_error_rate;
        };

        static MultipleTestResult Adjust(const std::vector<float>& p_values,
                                        float alpha = 0.05) {
            MultipleTestResult result;
            int n = p_values.size();

            // Bonferroni校正: 调整显著性水平
            float adjusted_alpha = alpha / n;

            result.adjusted_p_values.resize(n);
            result.significant.resize(n);

            for (int i = 0; i < n; i++) {
                // 方法1: 调整p值
                result.adjusted_p_values[i] = std::min(p_values[i] * n, 1.0f);

                // 方法2: 调整显著性水平
                result.significant[i] = p_values[i] < adjusted_alpha;
            }

            result.family_wise_error_rate = 1.0f - std::pow(1.0f - alpha, n);

            return result;
        }
    };

}
```

## 三、多臂老虎机

### 3.1 ε-Greedy算法

```cpp
namespace Bandit {

    // 多臂老虎机: 探索-利用权衡
    class EpsilonGreedy {
    public:
        struct ArmResult {
            std::string arm_id;
            float reward;
            int64_t timestamp;
        };

        // 选择臂
        std::string SelectArm(const std::vector<std::string>& arm_ids,
                             float epsilon) {
            // ε概率探索，1-ε概率利用
            if (RandomFloat() < epsilon) {
                // 探索: 随机选择
                return arm_ids[RandomInt(0, arm_ids.size() - 1)];
            }
            else {
                // 利用: 选择平均奖励最高的
                std::string best_arm = arm_ids[0];
                float best_mean = -1.0f;

                for (const auto& arm_id : arm_ids) {
                    float mean_reward = GetMeanReward(arm_id);
                    if (mean_reward > best_mean) {
                        best_mean = mean_reward;
                        best_arm = arm_id;
                    }
                }

                return best_arm;
            }
        }

        // 更新臂的统计信息
        void UpdateArm(const std::string& arm_id, float reward) {
            arm_stats_[arm_id].total_reward += reward;
            arm_stats_[arm_id].count += 1;
            arm_stats_[arm_id].mean_reward =
                arm_stats_[arm_id].total_reward / arm_stats_[arm_id].count;
        }

        float GetMeanReward(const std::string& arm_id) {
            auto it = arm_stats_.find(arm_id);
            if (it == arm_stats_.end() || it->second.count == 0) {
                return 0.0f;
            }
            return it->second.mean_reward;
        }

    private:
        struct ArmStats {
            float total_reward = 0.0f;
            int count = 0;
            float mean_reward = 0.0f;
        };

        std::unordered_map<std::string, ArmStats> arm_stats_;

        float RandomFloat() {
            return static_cast<float>(rand()) / RAND_MAX;
        }

        int RandomInt(int min, int max) {
            return min + rand() % (max - min + 1);
        }
    };

}
```

### 3.2 UCB算法

```cpp
namespace Bandit {

    // Upper Confidence Bound (UCB) 算法
    class UCBAlgorithm {
    public:
        std::string SelectArm(const std::vector<std::string>& arm_ids,
                             int total_rounds) {
            std::string best_arm = arm_ids[0];
            float best_ucb = -1.0f;

            for (const auto& arm_id : arm_ids) {
                float ucb = ComputeUCB(arm_id, total_rounds);
                if (ucb > best_ucb) {
                    best_ucb = ucb;
                    best_arm = arm_id;
                }
            }

            return best_arm;
        }

        void UpdateArm(const std::string& arm_id, float reward) {
            arm_stats_[arm_id].total_reward += reward;
            arm_stats_[arm_id].count += 1;
        }

    private:
        float ComputeUCB(const std::string& arm_id, int total_rounds) {
            auto& stats = arm_stats_[arm_id];

            if (stats.count == 0) {
                return std::numeric_limits<float>::infinity();  // 未尝试的臂优先
            }

            // UCB = 平均奖励 + 置信区间上界
            float mean_reward = stats.total_reward / stats.count;
            float exploration_bonus = std::sqrt(
                2.0f * std::log((float)total_rounds) / stats.count);

            return mean_reward + exploration_bonus;
        }

        struct ArmStats {
            float total_reward = 0.0f;
            int count = 0;
        };

        std::unordered_map<std::string, ArmStats> arm_stats_;
    };

}
```

### 3.3 Thompson采样

```cpp
namespace Bandit {

    // Thompson采样: 贝叶斯方法
    class ThompsonSampling {
    public:
        // 假设奖励服从Bernoulli分布
        // 使用Beta共轭先验

        std::string SelectArm(const std::vector<std::string>& arm_ids) {
            std::string best_arm = arm_ids[0];
            float best_sample = -1.0f;

            for (const auto& arm_id : arm_ids) {
                // 从Beta(α, β)分布采样
                float sample = SampleBeta(arm_id);
                if (sample > best_sample) {
                    best_sample = sample;
                    best_arm = arm_id;
                }
            }

            return best_arm;
        }

        void UpdateArm(const std::string& arm_id, float reward) {
            // Beta分布参数更新
            if (reward >= 0.5f) {
                // 成功
                beta_params_[arm_id].alpha += 1;
            }
            else {
                // 失败
                beta_params_[arm_id].beta += 1;
            }
        }

    private:
        struct BetaParams {
            float alpha = 1.0f;  // 先验: Beta(1, 1) = Uniform(0, 1)
            float beta = 1.0f;
        };

        float SampleBeta(const std::string& arm_id) {
            auto& params = beta_params_[arm_id];

            // 使用Gamma采样生成Beta样本
            // X ~ Gamma(α, 1), Y ~ Gamma(β, 1)
            // Beta(α, β) = X / (X + Y)
            float x = SampleGamma(params.alpha);
            float y = SampleGamma(params.beta);

            return x / (x + y);
        }

        // Marsaglia and Tsang's方法
        float SampleGamma(float shape) {
            if (shape < 1.0f) {
                return SampleGamma(shape + 1.0f) *
                       std::pow(RandomFloat(), 1.0f / shape);
            }

            float d = shape - 1.0f / 3.0f;
            float c = 1.0f / std::sqrt(9.0f * d);

            while (true) {
                float x = SampleNormal();
                float v = (1.0f + c * x);
                v = v * v * v;

                float u = RandomFloat();
                if (u < 1.0f - 0.0331f * x * x * x * x) {
                    return d * v;
                }

                if (std::log(u) < 0.5f * x * x + d * (1.0f - v + std::log(v))) {
                    return d * v;
                }
            }
        }

        float SampleNormal() {
            // Box-Muller变换
            float u1 = RandomFloat();
            float u2 = RandomFloat();
            return std::sqrt(-2.0f * std::log(u1)) * std::cos(2.0f * M_PI * u2);
        }

        float RandomFloat() {
            return static_cast<float>(rand()) / RAND_MAX;
        }

        std::unordered_map<std::string, BetaParams> beta_params_;
    };

}
```

## 四、实战案例

### 4.1 向量索引参数调优

```cpp
namespace Experiment {

    // 向量索引A/B测试
    class IndexTuningExperiment {
    public:
        struct IndexParams {
            int KNN;           // 邻居数量
            int EF;            // 搜索宽度
            std::string quantization;  // 量化方法
        };

        void RunExperiment() {
            // 1. 定义实验配置
            ExperimentConfig config;
            config.experiment_id = "index_tuning_001";
            config.name = "Vector Index Parameter Tuning";

            // 对照组: 当前参数
            config.parameters["A_KNN"] = "32";
            config.parameters["A_EF"] = "200";
            config.parameters["A_Quantization"] = "SQ8";

            // 实验组: 新参数
            config.parameters["B_KNN"] = "64";
            config.parameters["B_EF"] = "400";
            config.parameters["B_Quantization"] = "PQ8";

            config.traffic_allocation = {{"A", 0.5f}, {"B", 0.5f}};
            config.metrics = {"latency", "recall", "throughput"};
            config.min_sample_size = 10000;

            framework_->CreateExperiment(config);

            // 2. 收集数据
            for (const auto& query : test_queries_) {
                // 分配变体
                std::string variant = framework_->AssignVariant(
                    config.experiment_id, query.user_id);

                // 执行查询
                auto params = GetIndexParams(variant, config);
                auto results = ExecuteQuery(query, params);

                // 记录指标
                framework_->RecordMetric(config.experiment_id, variant,
                                       "latency", results.latency);
                framework_->RecordMetric(config.experiment_id, variant,
                                       "recall", results.recall);
                framework_->RecordMetric(config.experiment_id, variant,
                                       "throughput", results.throughput);
            }

            // 3. 分析结果
            AnalyzeResults(config);
        }

    private:
        void AnalyzeResults(const ExperimentConfig& config) {
            auto& results_a = framework_->results_[config.experiment_id]["A"];
            auto& results_b = framework_->results_[config.experiment_id]["B"];

            // 对每个指标进行t检验
            for (const auto& metric : config.metrics) {
                auto test_result = TTest::TwoSampleTTest(
                    results_a.metric_values[metric],
                    results_b.metric_values[metric],
                    config.significance_level);

                std::cout << "Metric: " << metric << "\n";
                std::cout << "  Mean A: " << results_a.mean.at(metric) << "\n";
                std::cout << "  Mean B: " << results_b.mean.at(metric) << "\n";
                std::cout << "  Difference: " << test_result.mean_difference << "\n";
                std::cout << "  P-value: " << test_result.p_value << "\n";
                std::cout << "  Significant: " << test_result.significant << "\n";
                std::cout << "  " << test_result.interpretation << "\n\n";
            }

            // 决策: 是否采用新参数
            MakeDecision(config);
        }

        void MakeDecision(const ExperimentConfig& config) {
            // 多准则决策
            bool latency_improved = IsImprovement("latency", false);  // 越小越好
            bool recall_improved = IsImprovement("recall", true);    // 越大越好
            bool throughput_improved = IsImprovement("throughput", true);

            if (latency_improved && recall_improved) {
                std::cout << "结论: 采用新参数B\n";
                RolloutNewParams();
            }
            else if (latency_improved && !recall_improved) {
                // 权衡: 延迟降低但准确率也降低
                if (GetRelativeChange("latency") < -0.1f &&
                    GetRelativeChange("recall") > -0.02f) {
                    std::cout << "结论: 采用新参数B (延迟降低10%+，准确率降低<2%)\n";
                    RolloutNewParams();
                }
                else {
                    std::cout << "结论: 保持当前参数A\n";
                }
            }
            else {
                std::cout << "结论: 保持当前参数A\n";
            }
        }

        bool IsImprovement(const std::string& metric, bool higher_is_better) {
            auto& results_a = framework_->results_[current_experiment_]["A"];
            auto& results_b = framework_->results_[current_experiment_]["B"];

            auto test_result = TTest::TwoSampleTTest(
                results_a.metric_values[metric],
                results_b.metric_values[metric]);

            if (!test_result.significant) return false;

            if (higher_is_better) {
                return test_result.mean_difference > 0;
            } else {
                return test_result.mean_difference < 0;
            }
        }

        float GetRelativeChange(const std::string& metric) {
            auto& results_a = framework_->results_[current_experiment_]["A"];
            auto& results_b = framework_->results_[current_experiment_]["B"];

            float mean_a = results_a.mean.at(metric);
            float mean_b = results_b.mean.at(metric);

            return (mean_b - mean_a) / mean_a;
        }

        std::shared_ptr<ExperimentFramework> framework_;
        std::vector<Query> test_queries_;
        std::string current_experiment_;
    };

}
```

### 4.2 在线实验平台

```cpp
namespace Experiment {

    // 在线A/B测试平台
    class OnlineExperimentPlatform {
    public:
        // 处理搜索请求
        SearchResponse HandleSearch(const SearchRequest& request) {
            // 1. 分配实验
            auto active_experiments = GetActiveExperiments(request);
            std::map<std::string, std::string> variant_assignments;

            for (const auto& exp_id : active_experiments) {
                std::string variant = framework_->AssignVariant(exp_id, request.user_id);
                variant_assignments[exp_id] = variant;
            }

            // 2. 应用实验参数
            auto config = BuildConfigFromVariants(variant_assignments);

            // 3. 执行搜索
            auto start = std::chrono::high_resolution_clock::now();
            auto results = index_->SearchIndex(request.query_vector, request.top_k);
            auto end = std::chrono::high_resolution_clock::now();

            float latency = std::chrono::duration<float, std::milli>(end - start).count();

            // 4. 记录指标
            for (const auto& [exp_id, variant] : variant_assignments) {
                framework_->RecordMetric(exp_id, variant, "latency", latency);

                // 异步记录用户反馈
                if (request.user_feedback_callback) {
                    RegisterFeedbackCallback(exp_id, variant, request);
                }
            }

            // 5. 返回结果
            SearchResponse response;
            response.results = results;
            response.experiment_tags = variant_assignments;
            return response;
        }

    private:
        void RegisterFeedbackCallback(const std::string& exp_id,
                                      const std::string& variant,
                                      const SearchRequest& request) {
            // 异步等待用户反馈 (点击、转化等)
            feedback_collector_->OnResultShown(
                exp_id, variant, request.user_id, request.query_id,
                [this, exp_id, variant](const Feedback& feedback) {
                    framework_->RecordMetric(exp_id, variant,
                                           "click_rate", feedback.clicked ? 1.0f : 0.0f);
                    framework_->RecordMetric(exp_id, variant,
                                           "conversion_rate", feedback.converted ? 1.0f : 0.0f);
                });
        }

        std::shared_ptr<ExperimentFramework> framework_;
        std::shared_ptr<VectorIndex> index_;
        std::shared_ptr<FeedbackCollector> feedback_collector_;
    };

}
```

## 五、课程总结

### 关键要点

1. **A/B测试**: 科学验证假设的方法
2. **统计显著性**: t检验、p值、置信区间
3. **多重检验**: Bonferroni校正
4. **多臂老虎机**: ε-Greedy、UCB、Thompson采样
5. **实验平台**: 在线实验框架

### 实验设计检查清单

- [ ] 明确假设和研究问题
- [ ] 确定评估指标
- [ ] 计算所需样本量
- [ ] 设置显著性水平
- [ ] 随机分配用户
- [ ] 辛普森悖论防护
- [ ] 提前停止规则

### 扩展资源

- [Trustworthy Online Controlled Experiments](https://www.amazon.com/dp/1108724264/)
- [Bandit Algorithms](https://tor-lattimore.com/downloads/book/book.pdf)
- [Evan Miller's A/B Testing Tools](https://www.evanmiller.org/ab-testing/)

---

**课程提醒**: "In God we trust, all others bring data" - A/B测试是数据驱动决策的基础，但要注意统计陷阱：辛普森悖论、peeking problem、样本量不足等。

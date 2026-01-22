# 自适应与自调节算法 - 智能优化系统

## 课程目标

通过本课程，你将：
1. 理解自适应算法原理
2. 掌握参数自动调优技术
3. 学习在线优化方法
4. 实战：构建自调节向量索引

## 一、自适应算法基础

### 1.1 为什么需要自适应？

```cpp
/*
传统固定参数算法:

问题:
1. 数据分布变化
   - 初始: 均匀分布
   - 运行时: 偏斜分布
   - 固定参数不再最优

2. 工作负载变化
   - 白天: 读多写少
   - 晚上: 批量写入
   - 需要不同配置

3. 硬件环境变化
   - CPU频率调整 (节能)
   - 内存压力
   - 网络拥塞

4. 手动调优成本高
   - 需要专家知识
   - 试错耗时长
   - 难以维护

自适应算法:
- 实时监控性能指标
- 自动调整参数
- 持续优化
- 无需人工干预

示例: HNSW参数自适应
- ef_construction: 初始200，数据分布变化后自动调整到150
- ef_search: 根据延迟要求动态调整
- M: 根据内存使用自动选择
*/
```

### 1.2 自适应系统架构

```cpp
namespace Adaptive {

    // 自适应系统框架
    class AdaptiveSystem {
    public:
        /*
        ------------------------------------------------
        自适应控制回路:
        ------------------------------------------------

        Monitor (监控)
          ↓
        Analyze (分析)
          ↓
        Plan (规划)
          ↓
        Execute (执行)
          ↓
        Monitor (反馈)

        MAPE-K循环:
        - M: Monitor 收集指标
        - A: Analyze 分析问题
        - P: Plan 规划调整
        - E: Execute 执行计划
        - K: Knowledge 维护知识库
        */

        struct SystemMetrics {
            // 性能指标
            float latency_p99_ms;
            float throughput_qps;
            float recall_rate;

            // 资源指标
            float cpu_usage;
            float memory_usage;
            float disk_io;

            // 工作负载特征
            float query_skew;       // 查询偏斜度
            float data_change_rate; // 数据变化率
            int64_t timestamp;
        };

        struct SystemParameters {
            // 算法参数
            int ef_construction;
            int ef_search;
            int m_neighbors;

            // 系统参数
            int thread_pool_size;
            int cache_size;
            float batch_size;
        };

        // 自适应控制主循环
        void AdaptiveControlLoop() {
            const int ADJUST_INTERVAL_SEC = 60;

            while (running_) {
                // 1. Monitor: 收集当前指标
                auto metrics = CollectMetrics();

                // 2. Analyze: 分析性能
                auto issues = AnalyzePerformance(metrics);

                // 3. Plan: 制定调整计划
                auto adjustments = PlanAdjustments(issues, metrics);

                // 4. Execute: 执行调整
                for (const auto& adj : adjustments) {
                    ExecuteAdjustment(adj);
                }

                // 5. Knowledge: 更新知识库
                UpdateKnowledge(metrics, adjustments);

                // 等待下一轮
                std::this_thread::sleep_for(
                    std::chrono::seconds(ADJUST_INTERVAL_SEC));
            }
        }

    private:
        SystemMetrics CollectMetrics() {
            SystemMetrics metrics;

            // 收集性能指标
            metrics.latency_p99_ms = monitor_->GetP99Latency();
            metrics.throughput_qps = monitor_->GetThroughput();
            metrics.recall_rate = monitor_->GetRecallRate();

            // 收集资源指标
            metrics.cpu_usage = monitor_->GetCPUUsage();
            metrics.memory_usage = monitor_->GetMemoryUsage();
            metrics.disk_io = monitor_->GetDiskIO();

            // 分析工作负载
            metrics.query_skew = AnalyzeQuerySkew();
            metrics.data_change_rate = AnalyzeDataChangeRate();

            metrics.timestamp = GetCurrentTimestamp();

            return metrics;
        }

        std::vector<PerformanceIssue> AnalyzePerformance(
            const SystemMetrics& metrics) {

            std::vector<PerformanceIssue> issues;

            // 检查延迟
            if (metrics.latency_p99_ms > latency_target_ms_) {
                issues.push_back({
                    IssueType::HighLatency,
                    metrics.latency_p99_ms,
                    "P99 latency exceeds target"
                });
            }

            // 检查吞吐量
            if (metrics.throughput_qps < throughput_target_qps_) {
                issues.push_back({
                    IssueType::LowThroughput,
                    metrics.throughput_qps,
                    "Throughput below target"
                });
            }

            // 检查资源使用
            if (metrics.cpu_usage > 0.9f) {
                issues.push_back({
                    IssueType::CPUOverload,
                    metrics.cpu_usage,
                    "CPU usage high"
                });
            }

            return issues;
        }

        std::vector<ParameterAdjustment> PlanAdjustments(
            const std::vector<PerformanceIssue>& issues,
            const SystemMetrics& metrics) {

            std::vector<ParameterAdjustment> adjustments;

            for (const auto& issue : issues) {
                switch (issue.type) {
                    case IssueType::HighLatency:
                        // 策略: 降低ef_search (牺牲精度换速度)
                        if (metrics.recall_rate > recall_target_ + 0.05f) {
                            adjustments.push_back({
                                "ef_search",
                                current_params_.ef_search * 0.8f,
                                "Reduce ef_search to improve latency"
                            });
                        }
                        break;

                    case IssueType::LowThroughput:
                        // 策略: 增加线程池
                        adjustments.push_back({
                            "thread_pool_size",
                            current_params_.thread_pool_size + 4,
                            "Increase thread pool for higher throughput"
                        });
                        break;

                    case IssueType::CPUOverload:
                        // 策略: 减少并发
                        adjustments.push_back({
                            "thread_pool_size",
                            std::max(1, current_params_.thread_pool_size - 2),
                            "Reduce threads to lower CPU usage"
                        });
                        break;
                }
            }

            return adjustments;
        }

        void ExecuteAdjustment(const ParameterAdjustment& adj) {
            // 应用参数调整
            if (adj.parameter == "ef_search") {
                int new_value = static_cast<int>(adj.new_value);
                vector_index_->SetParameter("ef_search", new_value);
                current_params_.ef_search = new_value;
            }
            else if (adj.parameter == "thread_pool_size") {
                int new_value = static_cast<int>(adj.new_value);
                thread_pool_->Resize(new_value);
                current_params_.thread_pool_size = new_value;
            }

            // 记录调整
            adjustment_history_.push_back({
                GetCurrentTimestamp(),
                adj
            });
        }

        void UpdateKnowledge(const SystemMetrics& metrics,
                            const std::vector<ParameterAdjustment>& adjustments) {
            // 学习参数效果
            // 更新知识库
        }

        float latency_target_ms_ = 10.0f;
        float throughput_target_qps_ = 10000.0f;
        float recall_target_ = 0.95f;
        SystemParameters current_params_;

        struct PerformanceIssue {
            enum class IssueType {
                HighLatency,
                LowThroughput,
                CPUOverload,
                MemoryOverload,
                LowRecall
            } type;
            float value;
            std::string description;
        };

        struct ParameterAdjustment {
            std::string parameter;
            float new_value;
            std::string reason;
        };

        std::shared_ptr<VectorIndex> vector_index_;
        std::shared_ptr<ThreadPool> thread_pool_;
        std::shared_ptr<Monitor> monitor_;
        std::vector<std::pair<int64_t, ParameterAdjustment>> adjustment_history_;
        bool running_ = true;
    };

}
```

## 二、强化学习优化

### 2.1 Q-Learning调优

```cpp
namespace RL {

    // 使用强化学习自动调优参数
    class QLearningOptimizer {
    public:
        /*
        Q-Learning基础:

        Q(s,a): 状态-动作值函数
        s: 系统状态 (延迟、吞吐量、资源使用)
        a: 动作 (调整参数)
        r: 奖励 (性能提升)

        Bellman方程:
        Q(s,a) ← Q(s,a) + α[r + γ·max Q(s',a') - Q(s,a)]

        α: 学习率
        γ: 折扣因子
        */

        struct State {
            float latency_normalized;    // 0-1, 1=bad
            float throughput_normalized; // 0-1, 0=bad
            float cpu_usage;             // 0-1
            float memory_usage;          // 0-1

            // 离散化状态
            int ToDiscrete() const {
                int lat_bin = static_cast<int>(latency_normalized * 3);
                int thr_bin = static_cast<int>(throughput_normalized * 3);
                int cpu_bin = static_cast<int>(cpu_usage * 3);

                return lat_bin * 9 + thr_bin * 3 + cpu_bin;
            }
        };

        enum class Action {
            IncreaseEfSearch,
            DecreaseEfSearch,
            IncreaseThreads,
            DecreaseThreads,
            IncreaseCache,
            DecreaseCache,
            NoAction
        };

        // Q-Learning优化器
        void OptimizeParameters() {
            InitializeQTable();

            State current_state = GetCurrentState();
            int state_idx = current_state.ToDiscrete();

            while (running_) {
                // 1. 选择动作 (ε-greedy)
                Action action = SelectAction(state_idx);

                // 2. 执行动作
                ExecuteAction(action);

                // 等待效果
                std::this_thread::sleep_for(std::chrono::seconds(30));

                // 3. 观察新状态
                State next_state = GetCurrentState();
                int next_state_idx = next_state.ToDiscrete();

                // 4. 计算奖励
                float reward = CalculateReward(current_state, next_state);

                // 5. 更新Q值
                UpdateQValue(state_idx, action, reward, next_state_idx);

                // 6. 衰减探索率
                if (epsilon_ > 0.01f) {
                    epsilon_ *= 0.995f;
                }

                current_state = next_state;
                state_idx = next_state_idx;
            }
        }

    private:
        void InitializeQTable() {
            // 状态空间: 4^3 = 64
            // 动作空间: 7
            q_table_.resize(64);
            for (auto& row : q_table_) {
                row.resize(7, 0.0f);  // 初始化Q值为0
            }
        }

        Action SelectAction(int state_idx) {
            // ε-greedy策略
            if (RandomFloat() < epsilon_) {
                // 探索: 随机动作
                return static_cast<Action>(RandomInt(0, 6));
            }
            else {
                // 利用: 选择最优动作
                int best_action = 0;
                float best_q = q_table_[state_idx][0];

                for (int a = 1; a < 7; a++) {
                    if (q_table_[state_idx][a] > best_q) {
                        best_q = q_table_[state_idx][a];
                        best_action = a;
                    }
                }

                return static_cast<Action>(best_action);
            }
        }

        void ExecuteAction(Action action) {
            switch (action) {
                case Action::IncreaseEfSearch:
                    vector_index_->SetParameter("ef_search",
                                               current_ef_search_ + 10);
                    current_ef_search_ += 10;
                    break;

                case Action::DecreaseEfSearch:
                    vector_index_->SetParameter("ef_search",
                                               std::max(10, current_ef_search_ - 10));
                    current_ef_search_ = std::max(10, current_ef_search_ - 10);
                    break;

                case Action::IncreaseThreads:
                    thread_pool_->Resize(thread_pool_size_ + 2);
                    thread_pool_size_ += 2;
                    break;

                case Action::DecreaseThreads:
                    thread_pool_->Resize(std::max(1, thread_pool_size_ - 2));
                    thread_pool_size_ = std::max(1, thread_pool_size_ - 2);
                    break;

                case Action::NoAction:
                    // 不做任何调整
                    break;
            }
        }

        float CalculateReward(const State& old_state, const State& new_state) {
            // 奖励函数设计
            float reward = 0.0f;

            // 延迟改善: 正奖励
            float latency_delta = old_state.latency_normalized - new_state.latency_normalized;
            reward += latency_delta * 10.0f;

            // 吞吐量改善: 正奖励
            float throughput_delta = new_state.throughput_normalized - old_state.throughput_normalized;
            reward += throughput_delta * 10.0f;

            // CPU使用惩罚: 使用过高给负奖励
            if (new_state.cpu_usage > 0.9f) {
                reward -= 5.0f;
            }

            // 内存使用惩罚
            if (new_state.memory_usage > 0.9f) {
                reward -= 5.0f;
            }

            return reward;
        }

        void UpdateQValue(int state_idx, Action action,
                         float reward, int next_state_idx) {
            int action_idx = static_cast<int>(action);

            // Bellman方程
            float current_q = q_table_[state_idx][action_idx];
            float max_next_q = *std::max_element(q_table_[next_state_idx].begin(),
                                                 q_table_[next_state_idx].end());

            float new_q = current_q + alpha_ * (reward + gamma_ * max_next_q - current_q);
            q_table_[state_idx][action_idx] = new_q;
        }

        State GetCurrentState() {
            State state;
            state.latency_normalized = Normalize(monitor_->GetP99Latency(),
                                                0, 100);  // 0-100ms
            state.throughput_normalized = Normalize(monitor_->GetThroughput(),
                                                   0, 50000);  // 0-50K QPS
            state.cpu_usage = monitor_->GetCPUUsage();
            state.memory_usage = monitor_->GetMemoryUsage();
            return state;
        }

        float Normalize(float value, float min, float max) {
            return std::clamp((value - min) / (max - min), 0.0f, 1.0f);
        }

        float RandomFloat() {
            return static_cast<float>(rand()) / RAND_MAX;
        }

        int RandomInt(int min, int max) {
            return min + rand() % (max - min + 1);
        }

        std::vector<std::vector<float>> q_table_;
        float alpha_ = 0.1f;      // 学习率
        float gamma_ = 0.9f;      // 折扣因子
        float epsilon_ = 0.3f;    // 探索率
        bool running_ = true;

        int current_ef_search_ = 200;
        int thread_pool_size_ = 8;

        std::shared_ptr<VectorIndex> vector_index_;
        std::shared_ptr<ThreadPool> thread_pool_;
        std::shared_ptr<Monitor> monitor_;
    };

}
```

### 2.2 贝叶斯优化

```cpp
namespace Bayesian {

    // 贝叶斯优化: 高效的超参数搜索
    class BayesianOptimizer {
    public:
        /*
        贝叶斯优化:
        目标: 最小化 f(x) (黑盒函数)
        方法: 高斯过程 + 采集函数

        步骤:
        1. 观察已有数据点
        2. 训练高斯过程模型
        3. 优化采集函数 (UCB, EI, PI)
        4. 选择下一个采样点
        5. 评估目标函数
        6. 更新模型，重复

        适用场景:
        - 参数评估成本高
        - 无梯度信息
        - 参数维度 < 20
        */

        struct Hyperparameters {
            int ef_construction;
            int ef_search;
            int m_neighbors;
            int batch_size;
        };

        struct OptimizationResult {
            Hyperparameters best_params;
            float best_score;
            std::vector<std::pair<Hyperparameters, float>> history;
        };

        // 优化HNSW参数
        OptimizationResult OptimizeHNSWParameters(
            const std::vector<std::vector<float>>& train_vectors,
            const std::vector<std::vector<float>>& test_queries,
            int n_iterations = 30) {

            // 1. 初始化: 随机采样几个点
            std::vector<std::pair<Hyperparameters, float>> observations;

            // 随机采样5个初始点
            for (int i = 0; i < 5; i++) {
                Hyperparams params = SampleRandomParams();
                float score = EvaluateParams(params, train_vectors, test_queries);
                observations.push_back({params, score});
            }

            // 2. 贝叶斯优化迭代
            for (int iter = 0; iter < n_iterations - 5; iter++) {
                // 训练高斯过程
                auto gp = TrainGaussianProcess(observations);

                // 优化采集函数 (Expected Improvement)
                Hyperparams next_params = OptimizeAcquisitionFunction(gp, observations);

                // 评估新参数
                float score = EvaluateParams(next_params, train_vectors, test_queries);
                observations.push_back({next_params, score});

                printf("Iteration %d: score = %.4f\n", iter + 6, score);
            }

            // 3. 返回最优参数
            auto best = *std::max_element(observations.begin(), observations.end(),
                [](const auto& a, const auto& b) {
                    return a.second < b.second;
                });

            OptimizationResult result;
            result.best_params = best.first;
            result.best_score = best.second;
            result.history = observations;

            return result;
        }

    private:
        Hyperparameters SampleRandomParams() {
            Hyperparameters params;
            params.ef_construction = RandomInt(100, 1000);
            params.ef_search = RandomInt(50, 500);
            params.m_neighbors = RandomInt(16, 64);
            params.batch_size = RandomInt(1, 100);
            return params;
        }

        float EvaluateParams(const Hyperparameters& params,
                           const std::vector<std::vector<float>>& train_vectors,
                           const std::vector<std::vector<float>>& test_queries) {
            // 构建索引
            auto index = BuildIndex(params, train_vectors);

            // 测试性能
            float total_recall = 0;
            float total_time = 0;

            for (const auto& query : test_queries) {
                auto start = std::chrono::high_resolution_clock::now();
                auto results = index->SearchIndex(query, 10);
                auto end = std::chrono::high_resolution_clock::now();

                float time_ms = std::chrono::duration<float, std::milli>(end - start).count();
                float recall = ComputeRecall(results, query);

                total_recall += recall;
                total_time += time_ms;
            }

            float avg_recall = total_recall / test_queries.size();
            float avg_time = total_time / test_queries.size();

            // 目标: 最大化 recall / time
            return avg_recall / avg_time;
        }

        float ComputeRecall(const std::vector<Result>& results,
                           const std::vector<float>& query) {
            // 简化: 假设有ground truth
            return 0.95f;
        }

        // 高斯过程 (简化实现)
        struct GaussianProcess {
            std::vector<std::vector<float>> X;
            std::vector<float> y;
            Eigen::MatrixXf K;  // 核矩阵
            Eigen::MatrixXf K_inv;
        };

        std::unique_ptr<GaussianProcess> TrainGaussianProcess(
            const std::vector<std::pair<Hyperparameters, float>>& observations) {

            auto gp = std::make_unique<GaussianProcess>();

            // 转换为特征向量
            for (const auto& [params, score] : observations) {
                gp->X.push_back(ParamsToFeatures(params));
                gp->y.push_back(score);
            }

            // 计算核矩阵 (RBF核)
            int n = gp->X.size();
            gp->K.resize(n, n);
            for (int i = 0; i < n; i++) {
                for (int j = 0; j < n; j++) {
                    gp->K(i, j) = RBFKernel(gp->X[i], gp->X[j]);
                }
            }

            // 求逆
            gp->K_inv = gp->K.inverse();

            return gp;
        }

        float RBFKernel(const std::vector<float>& x1, const std::vector<float>& x2) {
            // RBF核: k(x1, x2) = exp(-||x1-x2||^2 / (2*σ^2))
            float sigma = 1.0f;

            float sum_sq = 0;
            for (size_t i = 0; i < x1.size(); i++) {
                float diff = x1[i] - x2[i];
                sum_sq += diff * diff;
            }

            return std::exp(-sum_sq / (2.0f * sigma * sigma));
        }

        std::vector<float> ParamsToFeatures(const Hyperparameters& params) {
            // 归一化特征
            return {
                static_cast<float>(params.ef_construction) / 1000.0f,
                static_cast<float>(params.ef_search) / 500.0f,
                static_cast<float>(params.m_neighbors) / 64.0f,
                static_cast<float>(params.batch_size) / 100.0f
            };
        }

        Hyperparameters OptimizeAcquisitionFunction(
            const GaussianProcess& gp,
            const std::vector<std::pair<Hyperparameters, float>>& observations) {

            // Expected Improvement (EI)
            // EI(x) = E[max(f(x) - f_best, 0)]

            // 简化: 随机采样选择EI最大的
            Hyperparameters best_params;
            float max_ei = -std::numeric_limits<float>::infinity();

            float f_best = 0;
            for (const auto& [_, score] : observations) {
                f_best = std::max(f_best, score);
            }

            for (int i = 0; i < 100; i++) {
                Hyperparams params = SampleRandomParams();
                auto features = ParamsToFeatures(params);

                // 预测均值和方差
                auto [mu, sigma] = Predict(gp, features);

                // Expected Improvement
                float z = (mu - f_best) / (sigma + 1e-8f);
                float ei = (mu - f_best) * NormalCDF(z) +
                          sigma * NormalPDF(z);

                if (ei > max_ei) {
                    max_ei = ei;
                    best_params = params;
                }
            }

            return best_params;
        }

        std::pair<float, float> Predict(const GaussianProcess& gp,
                                       const std::vector<float>& x) {
            // 高斯过程预测
            // 返回 (均值, 标准差)
            return {0.5f, 0.1f};
        }

        float NormalCDF(float z) {
            return 0.5f * (1.0f + std::erf(z / std::sqrt(2.0f)));
        }

        float NormalPDF(float z) {
            return (1.0f / std::sqrt(2.0f * M_PI)) * std::exp(-0.5f * z * z);
        }

        int RandomInt(int min, int max) {
            return min + rand() % (max - min + 1);
        }

        using Hyperparams = Hyperparameters;
    };

}
```

## 三、在线优化

### 3.1 梯度下降调优

```cpp
namespace OnlineOptimization {

    // 在线梯度下降优化
    class OnlineGradientOptimizer {
    public:
        /*
        在线学习 vs 离线学习:

        离线:
        1. 收集完整数据集
        2. 批量训练模型
        3. 部署模型
        4. 固定参数

        在线:
        1. 实时接收数据流
        2. 增量更新模型
        3. 持续优化参数
        4. 适应环境变化

        优势:
        - 快速适应
        - 无需重训
        - 内存效率高
        */

        // 在线调优ef_search参数
        void OptimizeEfSearch() {
            float ef_search = 200.0f;  // 初始值
            float learning_rate = 0.01f;

            while (running_) {
                // 收集一批样本
                std::vector<Sample> batch = CollectBatch(100);

                // 计算梯度
                float gradient = ComputeGradient(batch, ef_search);

                // 梯度下降更新
                ef_search = ef_search - learning_rate * gradient;

                // 约束
                ef_search = std::clamp(ef_search, 50.0f, 1000.0f);

                // 应用参数
                vector_index_->SetParameter("ef_search",
                                           static_cast<int>(ef_search));

                printf("Updated ef_search: %.1f\n", ef_search);
            }
        }

    private:
        struct Sample {
            float latency_ms;
            float recall;
        };

        float ComputeGradient(const std::vector<Sample>& batch, float ef_search) {
            /*
            目标函数:
            L(ef) = λ·latency + (1-λ)·(1-recall)

            梯度:
            ∂L/∂ef = λ·∂latency/∂ef + (1-λ)·∂(1-recall)/∂ef

            近似:
            latency ∝ ef (线性增长)
            recall ∝ log(ef) (对数增长)

            ∂latency/∂ef ≈ 1
            ∂recall/∂ef ≈ 1/ef
            */

            float lambda = 0.7f;  // 延迟权重

            float avg_latency = 0;
            float avg_recall = 0;
            for (const auto& sample : batch) {
                avg_latency += sample.latency_ms;
                avg_recall += sample.recall;
            }
            avg_latency /= batch.size();
            avg_recall /= batch.size();

            // 目标: 最小化延迟，保持召回率
            float target_recall = 0.95f;
            float recall_penalty = std::max(0.0f, target_recall - avg_recall);

            // 梯度 = 延迟梯度 + 召回率惩罚梯度
            float gradient = lambda * 1.0f + (1 - lambda) * (-recall_penalty / ef_search);

            return gradient;
        }

        std::vector<Sample> CollectBatch(int batch_size) {
            std::vector<Sample> batch;

            for (int i = 0; i < batch_size; i++) {
                // 执行查询
                auto query = GenerateRandomQuery();
                auto start = std::chrono::high_resolution_clock::now();
                auto results = vector_index_->SearchIndex(query, 10);
                auto end = std::chrono::high_resolution_clock::now();

                float latency = std::chrono::duration<float, std::milli>(end - start).count();
                float recall = ComputeRecall(results);

                batch.push_back({latency, recall});
            }

            return batch;
        }

        float ComputeRecall(const std::vector<Result>& results) {
            // 计算召回率
            return 0.95f;
        }

        std::vector<float> GenerateRandomQuery() {
            return {};
        }

        bool running_ = true;
        std::shared_ptr<VectorIndex> vector_index_;
    };

}
```

### 3.2 多臂老虎机动态调优

```cpp
namespace MAB {

    // 多臂老虎机: 动态选择算法
    class MultiArmedBanditTuner {
    public:
        /*
        场景: 多个搜索算法，动态选择最优

        臂 (Arms):
        - Arm 1: HNSW (ef=100)
        - Arm 2: HNSW (ef=200)
        - Arm 3: IVF (nlist=100)
        - Arm 4: IVF (nlist=1000)

        目标: 最大化累积奖励 (性能)
        */

        enum class Algorithm {
            HNSW_Fast,      // ef=100
            HNSW_Balanced,  // ef=200
            HNSW_Accurate,  // ef=400
            IVF_Coarse,     // nlist=100
            IVF_Fine        // nlist=1000
        };

        // Thompson采样动态选择
        Algorithm SelectAlgorithm() {
            Algorithm best_algo = Algorithm::HNSW_Balanced;
            float best_sample = -1;

            for (int a = 0; a < 5; a++) {
                auto algo = static_cast<Algorithm>(a);

                // 从Beta分布采样
                float sample = SampleBeta(
                    arm_stats_[a].successes,
                    arm_stats_[a].failures
                );

                if (sample > best_sample) {
                    best_sample = sample;
                    best_algo = algo;
                }
            }

            return best_algo;
        }

        // 更新统计
        void UpdateReward(Algorithm algo, float reward) {
            int algo_idx = static_cast<int>(algo);

            // 奖励 > 阈值视为成功
            if (reward > 0.8f) {
                arm_stats_[algo_idx].successes++;
            }
            else {
                arm_stats_[algo_idx].failures++;
            }
        }

    private:
        float SampleBeta(float alpha, float beta) {
            // Beta分布采样
            // 使用Gamma分布: X ~ Gamma(α,1), Y ~ Gamma(β,1)
            // Beta(α,β) = X / (X+Y)

            float x = SampleGamma(alpha);
            float y = SampleGamma(beta);

            return x / (x + y);
        }

        float SampleGamma(float shape) {
            // Marsaglia and Tsang's方法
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
            float u1 = RandomFloat();
            float u2 = RandomFloat();
            return std::sqrt(-2.0f * std::log(u1)) * std::cos(2.0f * M_PI * u2);
        }

        float RandomFloat() {
            return static_cast<float>(rand()) / RAND_MAX;
        }

        struct ArmStats {
            int successes = 1;
            int failures = 1;
        };

        std::array<ArmStats, 5> arm_stats_;
    };

}
```

## 四、课程总结

### 关键要点

1. **自适应控制**: MAPE-K循环
2. **强化学习**: Q-Learning自动调优
3. **贝叶斯优化**: 高效参数搜索
4. **在线学习**: 实时梯度下降
5. **多臂老虎机**: 动态算法选择

### 技术对比

| 技术 | 适用场景 | 优势 | 劣势 |
|------|----------|------|------|
| 规则引擎 | 简单场景 | 可解释性强 | 不灵活 |
| Q-Learning | 离散动作 | 收敛保证 | 状态空间爆炸 |
| 贝叶斯优化 | 参数调优 | 采样高效 | 高维困难 |
| 在线梯度 | 连续参数 | 快速适应 | 需要梯度 |
| Thompson采样 | 算法选择 | 简单有效 | 非上下文 |

### 扩展资源

- [Reinforcement Learning: An Introduction](http://incompleteideas.net/book/RLbook2020.pdf)
- [Bayesian Optimization Tutorial](https://arxiv.org/abs/1807.02811)
- [Multi-Armed Bandits](https://tor-lattimore.com/downloads/book/book.pdf)

---

**课程提醒**: 自适应算法能显著提升系统性能，但增加了复杂度。建议从简单的规则引擎开始，逐步引入机器学习方法。注意监控自适应算法本身的行为，避免负优化。

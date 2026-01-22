# 学习型索引结构 - 数据驱动的索引

## 课程目标

通过本课程，你将：
1. 理解学习型索引的原理
2. 掌握神经网络索引模型
3. 学习混合索引设计
4. 实战：构建学习型向量索引

## 一、学习型索引基础

### 1.1 传统索引 vs 学习型索引

```cpp
/*
传统索引:

B+树:
- 每次查询: O(log n)
- 固定的比较操作
- 不考虑数据分布
- 空间利用率: ~50%

哈希表:
- 每次查询: O(1) 平均
- 碰撞处理开销
- 不支持范围查询
- 空间利用率: ~30%

学习型索引:

神经网络:
- 每次查询: O(1) (模型推理)
- 学习数据分布
- 压缩索引结构
- 空间利用率: >90%

核心思想:
用机器学习模型替代传统索引结构
模型学习 Key → Position 的映射关系

示例: CDF (累积分布函数)
传统: B+树实现
学习型: 神经网络拟合 CDF
F(key) = P(Key < key) → 预测位置
*/
```

### 1.2 学习型索引架构

```cpp
namespace LearnedIndex {

    // 学习型索引框架
    class LearnedIndexBase {
    public:
        /*
        ------------------------------------------------
        学习型索引类型:
        ------------------------------------------------

        1. Recursive Model Index (RMI)
        - 多层模型: 粗粒度 + 细粒度
        - 第一层: 预测大致范围
        - 第二层: 精确定位

        2. Learned Bloom Filter
        - 传统Bloom Filter: 假阳性
        - 学习型: 利用数据分布减少假阳性

        3. Learned Histogram
        - 传统: 等宽/等频直方图
        - 学习型: 自适应分桶

        4. Learned Quantization
        - 传统: 均匀量化
        - 学习型: 自适应量化
        */

        // RMI架构
        template<typename KeyType, typename ValueType>
        class RMIIndex {
        public:
            struct ModelStage1 {
                // 第一层: 粗粒度模型
                // 输入: key
                // 输出: stage2_model_id
                std::unique_ptr<LinearModel> model;
                int num_stage2_models;
            };

            struct ModelStage2 {
                // 第二层: 细粒度模型
                // 输入: key
                // 输出: predicted_position
                std::unique_ptr<LinearModel> model;
                ValueType min_pos;
                ValueType max_pos;
            };

            // 训练RMI
            void Train(const std::vector<std::pair<KeyType, ValueType>>& data) {
                // 1. 第一层: 聚类到stage2模型
                TrainStage1(data);

                // 2. 第二层: 每个模型预测精确位置
                TrainStage2(data);
            }

            // 查询
            ValueType Lookup(KeyType key) {
                // Stage 1: 选择stage2模型
                int model_id = stage1_model_->Predict(key);
                model_id = std::clamp(model_id, 0,
                                     num_stage2_models_ - 1);

                // Stage 2: 预测位置
                auto& model = stage2_models_[model_id];
                ValueType pos = model.model->Predict(key);

                // 范围约束
                pos = std::clamp(pos, model.min_pos, model.max_pos);

                // 3. 局部搜索 (处理预测误差)
                return LocalSearch(key, pos);
            }

        private:
            void TrainStage1(const std::vector<std::pair<KeyType, ValueType>>& data) {
                // 简单实现: 均匀分配
                // 实际应该用k-means聚类

                int data_per_model = data.size() / num_stage2_models_;

                for (size_t i = 0; i < data.size(); i++) {
                    int model_id = i / data_per_model;
                    stage1_training_data_.emplace_back(data[i].first, model_id);
                }

                stage1_model_ = std::make_unique<LinearModel>();
                stage1_model_->Train(stage1_training_data_);
            }

            void TrainStage2(const std::vector<std::pair<KeyType, ValueType>>& data) {
                // 为每个stage2模型训练
                for (int m = 0; m < num_stage2_models_; m++) {
                    std::vector<std::pair<KeyType, ValueType>> model_data;

                    // 收集该模型负责的数据
                    int start = m * (data.size() / num_stage2_models_);
                    int end = (m + 1) * (data.size() / num_stage2_models_);
                    end = std::min(end, (int)data.size());

                    for (int i = start; i < end; i++) {
                        model_data.push_back(data[i]);
                    }

                    // 训练线性模型
                    auto model = std::make_unique<LinearModel>();
                    model->Train(model_data);

                    ModelStage2 stage2;
                    stage2.model = std::move(model);
                    stage2.min_pos = model_data.front().second;
                    stage2.max_pos = model_data.back().second;

                    stage2_models_.push_back(std::move(stage2));
                }
            }

            ValueType LocalSearch(KeyType key, ValueType predicted_pos) {
                // 小范围搜索 (±error_bound)
                const int error_bound = 64;

                int start = std::max(0, (int)predicted_pos - error_bound);
                int end = std::min((int)data_.size(),
                                  (int)predicted_pos + error_bound);

                for (int i = start; i < end; i++) {
                    if (data_[i].first == key) {
                        return data_[i].second;
                    }
                }

                return -1;  // 未找到
            }

            std::unique_ptr<ModelStage1> stage1_model_;
            std::vector<ModelStage2> stage2_models_;
            int num_stage2_models_ = 100;
            std::vector<std::pair<KeyType, ValueType>> data_;
            std::vector<std::pair<KeyType, int>> stage1_training_data_;
        };

    };

}
```

## 二、神经网络索引

### 2.1 线性模型

```cpp
namespace LearnedIndex {

    // 简单的线性回归模型
    class LinearModel {
    public:
        // y = w * x + b
        struct Parameters {
            float weight;      // w
            float bias;        // b
        };

        // 训练: 最小二乘法
        void Train(const std::vector<std::pair<float, int>>& data) {
            // 目标: 最小化 Σ(y_i - (w*x_i + b))^2

            float sum_x = 0, sum_y = 0, sum_xy = 0, sum_x2 = 0;
            int n = data.size();

            for (const auto& [x, y] : data) {
                sum_x += x;
                sum_y += y;
                sum_xy += x * y;
                sum_x2 += x * x;
            }

            // 计算weight和bias
            float denominator = n * sum_x2 - sum_x * sum_x;

            if (std::abs(denominator) < 1e-6f) {
                // 垂直线
                params_.weight = 0;
                params_.bias = sum_y / n;
            }
            else {
                params_.weight = (n * sum_xy - sum_x * sum_y) / denominator;
                params_.bias = (sum_y - params_.weight * sum_x) / n;
            }

            // 计算误差
            ComputeError(data);
        }

        // 预测
        int Predict(float x) const {
            return static_cast<int>(params_.weight * x + params_.bias);
        }

        // 获取误差范围
        std::pair<int, int> GetErrorBounds() const {
            return {min_error_, max_error_};
        }

    private:
        void ComputeError(const std::vector<std::pair<float, int>>& data) {
            min_error_ = 0;
            max_error_ = 0;

            for (const auto& [x, y_true] : data) {
                int y_pred = Predict(x);
                int error = y_pred - y_true;

                min_error_ = std::min(min_error_, error);
                max_error_ = std::max(max_error_, error);
            }
        }

        Parameters params_;
        int min_error_;
        int max_error_;
    };

}
```

### 2.2 向量学习型索引

```cpp
namespace LearnedIndex {

    // 向量数据的学习型索引
    class LearnedVectorIndex {
    public:
        struct VectorData {
            std::vector<float> vector;
            int64_t vector_id;
        };

        // 训练: 学习向量空间的映射
        void Train(const std::vector<VectorData>& vectors) {
            vectors_ = vectors;

            // 1. 降维: 学习低维表示
            TrainDimensionReduction(vectors);

            // 2. 空间划分: 学习聚类
            TrainClustering(vectors);

            // 3. 位置预测: 学习 ID → Position 映射
            TrainPositionIndex(vectors);
        }

        // ANN搜索
        std::vector<int> Search(const std::vector<float>& query,
                               int top_k,
                               int ef_search) {
            // 1. 降维查询
            auto query_low_dim = ReduceDimension(query);

            // 2. 定位候选分区
            int partition_id = PredictPartition(query_low_dim);

            // 3. 在分区内搜索
            auto candidates = SearchPartition(partition_id, query, ef_search);

            // 4. 精确计算Top-K
            return ComputeTopK(query, candidates, top_k);
        }

    private:
        // 降维: 自动编码器
        void TrainDimensionReduction(const std::vector<VectorData>& vectors) {
            /*
            传统PCA:
            - 线性变换
            - 保留主要方差

            学习型: 自动编码器
            - 非线性变换
            - 保留语义信息
            - 可压缩到更低维度

            架构:
            Input(d) → Encoder → Hidden(k) → Decoder → Output(d)
            其中 k << d

            训练: 最小化重构误差
            Loss = ||Input - Output||^2

            推理时只用Encoder:
            LowDim = Encoder(Input)
            */

            // 简化实现: 使用PCA
            int original_dim = vectors[0].vector.size();
            int target_dim = 64;

            // 构建数据矩阵
            Eigen::MatrixXf data_matrix(original_dim, vectors.size());
            for (size_t i = 0; i < vectors.size(); i++) {
                for (int d = 0; d < original_dim; d++) {
                    data_matrix(d, i) = vectors[i].vector[d];
                }
            }

            // PCA (使用Eigen库)
            Eigen::BDCSVD<Eigen::MatrixXf> svd(
                data_matrix, Eigen::ComputeThinU);

            // 取前target_dim个主成分
            pca_matrix_ = svd.matrixU().leftCols(target_dim);
        }

        std::vector<float> ReduceDimension(const std::vector<float>& vector) {
            Eigen::VectorXf vec_eigen = Eigen::Map<const Eigen::VectorXf>(
                vector.data(), vector.size());

            Eigen::VectorXf low_dim = pca_matrix_.transpose() * vec_eigen;

            return std::vector<float>(
                low_dim.data(),
                low_dim.data() + low_dim.size());
        }

        // 聚类: 学习分区
        void TrainClustering(const std::vector<VectorData>& vectors) {
            /*
            传统分区:
            - 均匀划分
            - 不考虑数据分布

            学习型: 聚类
            - K-means
            - GMM (Gaussian Mixture Model)
            - 自适应划分
            */

            int num_partitions = 100;

            // K-means聚类
            std::vector<std::vector<float>> centroids(num_partitions);

            // 简化: 随机初始化
            for (int i = 0; i < num_partitions; i++) {
                centroids[i] = vectors[rand() % vectors.size()].vector;
            }

            // 迭代优化
            for (int iter = 0; iter < 100; iter++) {
                // 分配到最近质心
                std::vector<std::vector<int>> assignments(num_partitions);

                for (size_t i = 0; i < vectors.size(); i++) {
                    int nearest = FindNearestCentroid(vectors[i].vector, centroids);
                    assignments[nearest].push_back(i);
                }

                // 更新质心
                for (int p = 0; p < num_partitions; p++) {
                    if (assignments[p].empty()) continue;

                    std::vector<float> new_centroid(vectors[0].vector.size(), 0.0f);
                    for (int idx : assignments[p]) {
                        for (size_t d = 0; d < new_centroid.size(); d++) {
                            new_centroid[d] += vectors[idx].vector[d];
                        }
                    }

                    for (auto& v : new_centroid) {
                        v /= assignments[p].size();
                    }

                    centroids[p] = new_centroid;
                }
            }

            centroids_ = centroids;

            // 训练分区预测模型
            TrainPartitionModel(vectors);
        }

        void TrainPartitionModel(const std::vector<VectorData>& vectors) {
            // 训练模型: LowDim Vector → Partition ID
            // 使用简单的神经网络或决策树
        }

        int PredictPartition(const std::vector<float>& low_dim_vector) {
            // 使用训练好的模型预测分区
            // 简化: 找最近的质心
            return FindNearestCentroid(low_dim_vector, centroids_);
        }

        int FindNearestCentroid(const std::vector<float>& vector,
                               const std::vector<std::vector<float>>& centroids) {
            int nearest = 0;
            float min_dist = std::numeric_limits<float>::max();

            for (size_t i = 0; i < centroids.size(); i++) {
                float dist = EuclideanDistance(vector, centroids[i]);
                if (dist < min_dist) {
                    min_dist = dist;
                    nearest = i;
                }
            }

            return nearest;
        }

        float EuclideanDistance(const std::vector<float>& a,
                               const std::vector<float>& b) {
            float sum = 0;
            for (size_t i = 0; i < a.size(); i++) {
                float diff = a[i] - b[i];
                sum += diff * diff;
            }
            return std::sqrt(sum);
        }

        void TrainPositionIndex(const std::vector<VectorData>& vectors) {
            // 训练 RMI: VectorID → Position
        }

        std::vector<int> SearchPartition(int partition_id,
                                         const std::vector<float>& query,
                                         int ef_search) {
            // 在分区内搜索
            // 可以使用传统的ANN算法或学习型索引
            return {};
        }

        std::vector<int> ComputeTopK(const std::vector<float>& query,
                                    const std::vector<int>& candidates,
                                    int top_k) {
            // 精确计算距离并返回Top-K
            return {};
        }

        Eigen::MatrixXf pca_matrix_;
        std::vector<std::vector<float>> centroids_;
        std::vector<VectorData> vectors_;
    };

}
```

## 三、混合索引设计

### 3.1 学习型 + 传统索引

```cpp
namespace LearnedIndex {

    // 混合索引: 结合学习型和传统索引优势
    class HybridIndex {
    public:
        /*
        设计思路:
        1. 使用学习型索引快速定位候选集
        2. 使用传统索引精确定位

        优势:
        - 学习型: 减少搜索空间
        - 传统: 保证准确性
        - 结合: 更快的查询速度
        */

        struct HybridConfig {
            bool use_learned_index = true;
            bool use_traditional_index = true;

            float learned_index_threshold;  // 何时使用学习型索引
            int traditional_fanout;         // 传统索引扇出
        };

        // 构建混合索引
        void Build(const std::vector<VectorData>& vectors,
                  const HybridConfig& config) {
            // 1. 构建学习型索引
            if (config.use_learned_index) {
                learned_index_ = std::make_unique<LearnedVectorIndex>();
                learned_index_->Train(vectors);
            }

            // 2. 构建传统索引 (如HNSW)
            if (config.use_traditional_index) {
                traditional_index_ = std::make_unique<HNSWIndex>();
                traditional_index_->Build(vectors);
            }

            // 3. 记录统计信息
            ComputeStatistics(vectors);
        }

        // 查询
        std::vector<int> Search(const std::vector<float>& query,
                               int top_k) {
            // 策略1: 先学习型缩小范围，再传统索引精确搜索

            // 1. 学习型预测
            auto learned_candidates = learned_index_->Search(query, top_k * 10, 50);

            // 2. 在候选集上使用传统索引
            std::vector<int> results;
            for (int candidate_id : learned_candidates) {
                // 验证候选
                // 可能需要额外的距离计算
            }

            // 策略2: 自适应选择
            // if (data_skew > threshold) {
            //     return learned_index_->Search(query, top_k);
            // } else {
            //     return traditional_index_->Search(query, top_k);
            // }

            return results;
        }

    private:
        void ComputeStatistics(const std::vector<VectorData>& vectors) {
            // 计算数据分布统计
            // - 偏度 (Skewness)
            // - 峰度 (Kurtosis)
            // - 聚类系数
        }

        std::unique_ptr<LearnedVectorIndex> learned_index_;
        std::unique_ptr<HNSWIndex> traditional_index_;
    };

}
```

### 3.2 自适应索引

```cpp
namespace LearnedIndex {

    // 自适应学习型索引
    class AdaptiveLearnedIndex {
    public:
        // 在线学习: 动态更新模型
        void UpdateModel(const VectorData& new_vector) {
            // 1. 检测分布变化
            if (DetectDistributionShift()) {
                // 2. 增量更新模型
                IncrementalUpdate(new_vector);
            }

            // 3. 或者完全重新训练
            if (ShouldRetrain()) {
                RetrainModel();
            }
        }

        // 主动学习: 选择性样本标注
        void ActiveLearning() {
            /*
            问题: 标注数据成本高
            解决: 主动选择最有价值的样本

            策略:
            1. 不确定性采样: 选择模型最不确定的样本
            2. 多样性采样: 选择代表性样本
            3. 预期误差减少: 选择能最大降低误差的样本
            */

            // 找到模型预测误差最大的区域
            auto high_error_regions = FindHighErrorRegions();

            // 在这些区域采集更多训练数据
            for (auto region : high_error_regions) {
                SampleData(region);
            }
        }

    private:
        bool DetectDistributionShift() {
            /*
            分布漂移检测:
            1. KL散度: P_new || P_old
            2. Wasserstein距离
            3. 统计检验 (KS test)
            */

            // 比较新数据和旧数据的分布
            return false;
        }

        void IncrementalUpdate(const VectorData& new_vector) {
            // 增量更新模型
            // - 线性模型: 递推最小二乘 (RLS)
            // - 神经网络: 微调 (Fine-tuning)
        }

        bool ShouldRetrain() {
            // 判断是否需要完全重新训练
            // - 误差累积超过阈值
            // - 分布显著变化
            return false;
        }

        void RetrainModel() {
            // 完全重新训练模型
        }

        std::vector<int> FindHighErrorRegions() {
            // 找到模型预测误差大的区域
            return {};
        }

        void SampleData(int region) {
            // 在指定区域采样数据
        }
    };

}
```

## 四、性能优化

### 4.1 模型压缩

```cpp
namespace LearnedIndex {
namespace Optimization {

    // 索引模型压缩
    class ModelCompression {
    public:
        /*
        为什么需要压缩:
        - 模型占用内存
        - 推理延迟
        - 缓存友好

        压缩技术:
        1. 量化: FP32 → INT8
        2. 剪枝: 移除不重要的神经元
        3. 知识蒸馏: 大模型 → 小模型
        4. 稀疏化: 参数矩阵稀疏化
        */

        // 量化
        template<typename T>
        void QuantizeModel(const std::vector<float>& weights,
                          std::vector<T>& quantized_weights) {
            /*
            量化方法:
            1. 线性量化: uniform scaling
            2. 对数量化: log-scale
            3. 非均匀量化: k-means clustering
            */

            // 线性量化
            float min_w = *std::min_element(weights.begin(), weights.end());
            float max_w = *std::max_element(weights.begin(), weights.end());

            float scale = (max_w - min_w) / std::numeric_limits<T>::max();

            for (float w : weights) {
                T qw = static_cast<T>((w - min_w) / scale);
                quantized_weights.push_back(qw);
            }
        }

        // 剪枝
        void PruneModel(std::vector<float>& weights, float sparsity) {
            /*
            剪枝策略:
            1. 幅度剪枝: 移除小权重
            2. 结构化剪枝: 移除整个神经元/通道
            3. 渐进式剪枝: 逐步增加稀疏度
            */

            // 计算阈值
            std::vector<float> abs_weights;
            for (float w : weights) {
                abs_weights.push_back(std::abs(w));
            }
            std::sort(abs_weights.begin(), abs_weights.end());

            float threshold = abs_weights[abs_weights.size() * (1.0f - sparsity)];

            // 剪枝
            for (float& w : weights) {
                if (std::abs(w) < threshold) {
                    w = 0.0f;
                }
            }
        }

        // 知识蒸馏
        template<class TeacherModel, class StudentModel>
        void DistillModel(const TeacherModel& teacher,
                         StudentModel& student,
                         const std::vector<float>& train_data) {
            /*
            知识蒸馏:
            - Teacher: 大模型
            - Student: 小模型
            - Student学习Teacher的输出 (软标签)

            损失函数:
            Loss = α * CrossEntropy(Student, HardLabel) +
                   (1-α) * CrossEntropy(Student, SoftLabel)

            其中 SoftLabel = Teacher(x) / Temperature
            */

            float temperature = 2.0f;
            float alpha = 0.5f;

            for (const auto& x : train_data) {
                // Teacher预测
                auto teacher_logits = teacher.Predict(x);

                // Student预测
                auto student_logits = student.Predict(x);

                // 计算蒸馏损失
                float loss = ComputeDistillationLoss(
                    teacher_logits, student_logits, temperature, alpha);

                // 反向传播更新Student
                student.Backward(loss);
            }
        }

    private:
        float ComputeDistillationLoss(const std::vector<float>& teacher_logits,
                                     const std::vector<float>& student_logits,
                                     float temperature,
                                     float alpha) {
            // 计算蒸馏损失
            return 0.0f;
        }
    };

}
}
```

### 4.2 推理加速

```cpp
namespace LearnedIndex {
namespace Optimization {

    // 模型推理加速
    class InferenceAcceleration {
    public:
        // 批量推理
        std::vector<int> BatchPredict(const LinearModel& model,
                                     const std::vector<float>& inputs) {
            /*
            单个推理:
            for (x : inputs) {
                y = model.predict(x);
            }

            批量推理:
            Y = W * X + B
            利用SIMD/GPU加速
            */

            std::vector<int> outputs;
            outputs.reserve(inputs.size());

            // SIMD加速
            int i = 0;
            const int vec_size = 8;

            // 处理向量
            for (; i + vec_size <= inputs.size(); i += vec_size) {
                __m256 x_vec = _mm256_loadu_ps(&inputs[i]);

                // y = w * x + b
                __m256 w_vec = _mm256_set1_ps(model.params_.weight);
                __m256 y_vec = _mm256_mul_ps(x_vec, w_vec);
                __m256 b_vec = _mm256_set1_ps(model.params_.bias);
                y_vec = _mm256_add_ps(y_vec, b_vec);

                // 转换为整数
                float y_array[8];
                _mm256_storeu_ps(y_array, y_vec);

                for (int j = 0; j < vec_size; j++) {
                    outputs.push_back(static_cast<int>(y_array[j]));
                }
            }

            // 处理剩余元素
            for (; i < inputs.size(); i++) {
                outputs.push_back(model.Predict(inputs[i]));
            }

            return outputs;
        }

        // 模型缓存
        class ModelCache {
        public:
            int CachedPredict(const LinearModel& model, float input) {
                uint64_t key = CacheKey(input);

                auto it = cache_.find(key);
                if (it != cache_.end()) {
                    return it->second;  // 缓存命中
                }

                // 缓存未命中
                int output = model.Predict(input);
                cache_[key] = output;

                return output;
            }

        private:
            uint64_t CacheKey(float input) {
                // 简单的离散化
                return static_cast<uint64_t>(input * 1000);
            }

            std::unordered_map<uint64_t, int> cache_;
        };

        // 运算融合
        void OperatorFusion(const std::vector<float>& inputs) {
            /*
            传统:
            y1 = f1(x)
            y2 = f2(y1)
            y3 = f3(y2)
            每个操作一次内存访问

            融合:
            y3 = f3(f2(f1(x)))
            一次内存访问
            */

            // Loop fusion
            for (size_t i = 0; i < inputs.size(); i++) {
                float x = inputs[i];
                float y1 = f1(x);
                float y2 = f2(y1);
                float y3 = f3(y2);
                outputs[i] = y3;
            }
        }

    private:
        std::vector<float> outputs;

        float f1(float x) { return x * 2; }
        float f2(float x) { return x + 1; }
        float f3(float x) { return x * x; }
    };

}
}
```

## 五、课程总结

### 关键要点

1. **学习型索引**: 用ML模型学习数据分布
2. **RMI架构**: 多层模型递归定位
3. **混合索引**: 学习型+传统结合
4. **模型压缩**: 量化、剪枝、蒸馏
5. **推理加速**: 批量、缓存、融合

### 性能对比

| 指标 | B+树 | 哈希表 | 学习型索引 |
|------|------|--------|-----------|
| 查询时间 | O(log n) | O(1) | O(1) (模型推理) |
| 空间占用 | 大 | 大 | 小 |
| 缓存友好 | 差 | 中 | 好 |
| 数据依赖 | 无 | 无 | 强 |
| 更新复杂度 | O(log n) | O(1) | 高 (需重训练) |

### 适用场景

**学习型索引适合:**
- 静态或只读数据
- 数据有分布规律
- 内存受限场景
- 读多写少

**传统索引适合:**
- 频繁更新
- 数据随机分布
- 写多读少

### 扩展资源

- [The Case for Learned Index Structures](https://arxiv.org/abs/1712.01208)
- [SageDB: A Learned Database System](https://www.cs.cornell.edu/~sage/system/)
- [ALEX: An Updatable Adaptive Learned Index](https://arxiv.org/abs/2005.10667)

---

**课程提醒**: 学习型索引是新兴方向，潜力巨大但仍在发展。实际应用需要权衡: 模型训练开销 vs 查询性能提升、静态数据 vs 动态更新。建议从简单场景开始验证效果。

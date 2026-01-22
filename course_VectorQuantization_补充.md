# 向量量化深度解析 - PQ/OPQ/IVFPQ

## 课程目标

通过本课程，你将：
1. 深入理解Product Quantization原理
2. 掌握OPQ优化技巧
3. 学习Inverted File with PQ
4. 实战：实现高效向量压缩

## 一、Product Quantization (PQ)

### 1.1 PQ基本原理

**为什么需要量化？**

```cpp
// 原始向量存储
struct OriginalVectors {
    std::vector<float> data;  // N × D 个float

    size_t MemoryUsage(int N, int D) {
        return N * D * sizeof(float);  // 4N*D 字节
    }
};

// 示例: 100万向量，128维
// 内存 = 1,000,000 × 128 × 4 = 512 MB

// 问题:
// - 内存占用大
// - 距离计算慢 (需要比较所有维度)
```

**PQ核心思想**：

```cpp
// PQ: 将向量分解为多个子向量，分别量化
class ProductQuantization {
private:
    int m_dimension;        // 原始维度
    int m_num_subvectors;   // 子向量数量 (m)
    int m_subvector_dim;    // 每个子向量的维度 (D/m)
    int m_num_centroids;    // 每个子向量的聚类中心数 (K)

    // 代码本: m × K × (D/m)
    std::vector<std::vector<std::vector<float>>> m_codebooks;

public:
    ProductQuantization(int dimension, int num_subvectors, int num_centroids)
        : m_dimension(dimension),
          m_num_subvectors(num_subvectors),
          m_subvector_dim(dimension / num_subvectors),
          m_num_centroids(num_centroids) {

        // 初始化代码本
        m_codebooks.resize(num_subvectors);
        for (int m = 0; m < num_subvectors; m++) {
            m_codebooks[m].resize(num_centroids);
            for (int k = 0; k < num_centroids; k++) {
                m_codebooks[m][k].resize(m_subvector_dim);
            }
        }
    }

    // 编码: 将向量编码为PQ代码
    std::vector<uint8_t> Encode(const float* vector) {
        std::vector<uint8_t> codes(m_num_subvectors);

        for (int m = 0; m < m_num_subvectors; m++) {
            // 提取子向量
            const float* subvector = vector + m * m_subvector_dim;

            // 找到最近的聚类中心
            int best_centroid = FindNearestCentroid(subvector, m);
            codes[m] = static_cast<uint8_t>(best_centroid);
        }

        return codes;
    }

    // 解码: 从PQ代码重建向量
    std::vector<float> Decode(const std::vector<uint8_t>& codes) {
        std::vector<float> vector(m_dimension);

        for (int m = 0; m < m_num_subvectors; m++) {
            // 从代码本获取子向量
            const float* centroid = m_codebooks[m][codes[m]].data();

            // 复制到输出向量
            std::memcpy(vector.data() + m * m_subvector_dim,
                       centroid,
                       m_subvector_dim * sizeof(float));
        }

        return vector;
    }

    // 快速距离计算 (使用查找表)
    float ComputeDistance(const float* query, const std::vector<uint8_t>& codes) {
        // 为每个子向量预计算距离表
        std::vector<std::vector<float>> distance_table(m_num_subvectors);

        for (int m = 0; m < m_num_subvectors; m++) {
            distance_table[m].resize(m_num_centroids);

            const float* query_sub = query + m * m_subvector_dim;

            // 计算query到所有K个中心的距离
            for (int k = 0; k < m_num_centroids; k++) {
                float dist = 0.0f;
                for (int d = 0; d < m_subvector_dim; d++) {
                    float diff = query_sub[d] - m_codebooks[m][k][d];
                    dist += diff * diff;
                }
                distance_table[m][k] = dist;
            }
        }

        // 累加所有子向量的距离
        float total_dist = 0.0f;
        for (int m = 0; m < m_num_subvectors; m++) {
            total_dist += distance_table[m][codes[m]];
        }

        return total_dist;
    }

private:
    int FindNearestCentroid(const float* subvector, int m) {
        int best = 0;
        float best_dist = std::numeric_limits<float>::max();

        for (int k = 0; k < m_num_centroids; k++) {
            float dist = 0.0f;
            for (int d = 0; d < m_subvector_dim; d++) {
                float diff = subvector[d] - m_codebooks[m][k][d];
                dist += diff * diff;
            }

            if (dist < best_dist) {
                best_dist = dist;
                best = k;
            }
        }

        return best;
    }
};
```

**PQ的内存优势**：

```cpp
void PQMemoryAnalysis() {
    int N = 1000000;  // 100万向量
    int D = 128;      // 128维
    int m = 8;        // 8个子向量
    int K = 256;      // 每个子向量256个中心

    // 原始存储
    size_t original_memory = N * D * sizeof(float);
    std::cout << "Original: " << original_memory / (1024 * 1024) << " MB\n";
    // 输出: 512 MB

    // PQ编码存储
    size_t pq_memory = N * m * sizeof(uint8_t);  // 每个向量用m个字节
    std::cout << "PQ Codes: " << pq_memory / (1024 * 1024) << " MB\n";
    // 输出: 8 MB (64x压缩!)

    // 代码本存储
    size_t codebook_memory = m * K * (D / m) * sizeof(float);
    std::cout << "Codebooks: " << codebook_memory / 1024 << " KB\n";
    // 输出: 256 KB (可忽略)

    // 总内存
    size_t total_memory = pq_memory + codebook_memory;
    std::cout << "Total PQ: " << total_memory / (1024 * 1024) << " MB\n";
    // 输出: ~8 MB

    // 压缩比: 512 MB / 8 MB = 64x
}
```

### 1.2 PQ训练算法

**K-Means聚类**：

```cpp
class PQTrainer {
public:
    // 训练PQ代码本
    void Train(const std::vector<float*>& vectors,
               ProductQuantization& pq) {
        // 将所有向量分成m个部分
        for (int m = 0; m < pq.m_num_subvectors; m++) {
            // 提取第m个子向量的训练数据
            std::vector<std::vector<float>> subvectors(vectors.size());

            for (size_t i = 0; i < vectors.size(); i++) {
                const float* vec = vectors[i];
                const float* subvec = vec + m * pq.m_subvector_dim;

                subvectors[i].assign(subvec, subvec + pq.m_subvector_dim);
            }

            // 对子向量进行K-Means聚类
            auto centroids = KMeans(subvectors, pq.m_num_centroids);

            // 存储到代码本
            for (int k = 0; k < centroids.size(); k++) {
                pq.m_codebooks[m][k] = centroids[k];
            }

            std::cout << "Trained subquantizer " << m << "\n";
        }
    }

private:
    // K-Means算法
    std::vector<std::vector<float>> KMeans(
        const std::vector<std::vector<float>>& data,
        int k,
        int max_iter = 100) {

        int dim = data[0].size();
        int n = data.size();

        // 1. 初始化中心点 (随机选择)
        std::vector<std::vector<float>> centroids(k);
        std::set<int> chosen;
        while (chosen.size() < k) {
            chosen.insert(rand() % n);
        }

        int idx = 0;
        for (int c : chosen) {
            centroids[idx++] = data[c];
        }

        // 2. 迭代优化
        std::vector<int> assignments(n);

        for (int iter = 0; iter < max_iter; iter++) {
            // 分配每个点到最近的中心
            for (int i = 0; i < n; i++) {
                int best = 0;
                float best_dist = std::numeric_limits<float>::max();

                for (int c = 0; c < k; c++) {
                    float dist = 0.0f;
                    for (int d = 0; d < dim; d++) {
                        float diff = data[i][d] - centroids[c][d];
                        dist += diff * diff;
                    }

                    if (dist < best_dist) {
                        best_dist = dist;
                        best = c;
                    }
                }

                assignments[i] = best;
            }

            // 更新中心点
            std::vector<std::vector<float>> new_centroids(
                k, std::vector<float>(dim, 0.0f));
            std::vector<int> counts(k, 0);

            for (int i = 0; i < n; i++) {
                int c = assignments[i];
                for (int d = 0; d < dim; d++) {
                    new_centroids[c][d] += data[i][d];
                }
                counts[c]++;
            }

            for (int c = 0; c < k; c++) {
                if (counts[c] > 0) {
                    for (int d = 0; d < dim; d++) {
                        new_centroids[c][d] /= counts[c];
                    }
                }
                centroids[c] = new_centroids[c];
            }

            // 检查收敛
            bool converged = true;
            for (int c = 0; c < k; c++) {
                float diff = 0.0f;
                for (int d = 0; d < dim; d++) {
                    float delta = centroids[c][d] - new_centroids[c][d];
                    diff += delta * delta;
                }
                if (diff > 1e-6) {
                    converged = false;
                    break;
                }
            }

            if (converged) {
                std::cout << "K-Means converged at iteration " << iter << "\n";
                break;
            }
        }

        return centroids;
    }
};
```

## 二、Optimized Product Quantization (OPQ)

### 2.1 OPQ原理

**PQ的问题**：

```cpp
// PQ假设: 各子向量独立
// 实际: 维度间存在相关性

// 示例: 2D向量
// PQ分成两个1D子向量
// [x, y] → [x] 和 [y]
// 问题: 忽略了x和y的相关性
```

**OPQ解决方案**：

```cpp
// OPQ: 通过旋转矩阵R解耦维度
// y = R^T * x
// 然后对y进行PQ

class OptimizedProductQuantization {
private:
    int m_dimension;
    int m_num_subvectors;
    int m_num_centroids;

    // 旋转矩阵 (D × D)
    std::vector<std::vector<float>> m_rotation;

    // PQ代码本
    ProductQuantization m_pq;

public:
    OptimizedProductQuantization(int dimension, int num_subvectors, int num_centroids)
        : m_dimension(dimension),
          m_num_subvectors(num_subvectors),
          m_num_centroids(num_centroids),
          m_pq(dimension, num_subvectors, num_centroids) {

        // 初始化旋转矩阵为单位矩阵
        m_rotation.resize(dimension, std::vector<float>(dimension, 0.0f));
        for (int i = 0; i < dimension; i++) {
            m_rotation[i][i] = 1.0f;
        }
    }

    // 编码
    std::vector<uint8_t> Encode(const float* vector) {
        // 1. 应用旋转
        std::vector<float> rotated(m_dimension);
        for (int i = 0; i < m_dimension; i++) {
            rotated[i] = 0.0f;
            for (int j = 0; j < m_dimension; j++) {
                rotated[i] += m_rotation[i][j] * vector[j];
            }
        }

        // 2. PQ编码
        return m_pq.Encode(rotated.data());
    }

    // 训练旋转矩阵和代码本
    void Train(const std::vector<float*>& vectors) {
        // 1. 学习旋转矩阵 (使用PCA或优化)
        LearnRotation(vectors);

        // 2. 应用旋转
        std::vector<std::vector<float>> rotated_vectors(vectors.size());
        for (size_t i = 0; i < vectors.size(); i++) {
            rotated_vectors[i].resize(m_dimension);

            for (int d = 0; d < m_dimension; d++) {
                rotated_vectors[i][d] = 0.0f;
                for (int j = 0; j < m_dimension; j++) {
                    rotated_vectors[i][d] += m_rotation[d][j] * vectors[i][j];
                }
            }
        }

        // 3. 训练PQ代码本
        std::vector<float*> rotated_ptrs;
        for (auto& vec : rotated_vectors) {
            rotated_ptrs.push_back(vec.data());
        }

        PQTrainer trainer;
        trainer Train(rotated_ptrs, m_pq);
    }

private:
    void LearnRotation(const std::vector<float*>& vectors) {
        // 方法1: PCA (主成分分析)
        // 对齐坐标轴到主成分

        // 计算协方差矩阵
        std::vector<std::vector<float>> cov(m_dimension,
                                            std::vector<float>(m_dimension, 0.0f));

        for (const float* vec : vectors) {
            for (int i = 0; i < m_dimension; i++) {
                for (int j = 0; j < m_dimension; j++) {
                    cov[i][j] += vec[i] * vec[j];
                }
            }
        }

        // 特征值分解 (简化版，实际应使用专门库)
        // Eigen decomposition
        // ...

        // 方法2: 优化学习
        // 直接优化量化误差
        OptimizeRotation(vectors);
    }

    void OptimizeRotation(const std::vector<float*>& vectors) {
        // 使用梯度下降学习旋转矩阵
        const int max_iter = 100;
        const float learning_rate = 0.01f;

        for (int iter = 0; iter < max_iter; iter++) {
            float total_error = 0.0f;

            // 计算梯度
            std::vector<std::vector<float>> gradient(
                m_dimension, std::vector<float>(m_dimension, 0.0f));

            for (const float* vec : vectors) {
                // 应用当前旋转
                std::vector<float> rotated(m_dimension);
                for (int i = 0; i < m_dimension; i++) {
                    rotated[i] = 0.0f;
                    for (int j = 0; j < m_dimension; j++) {
                        rotated[i] += m_rotation[i][j] * vec[j];
                    }
                }

                // 计算量化误差
                // ... (省略详细计算)

                total_error += ComputeQuantizationError(rotated.data());
            }

            // 更新旋转矩阵
            for (int i = 0; i < m_dimension; i++) {
                for (int j = 0; j < m_dimension; j++) {
                    m_rotation[i][j] -= learning_rate * gradient[i][j];
                }
            }

            std::cout << "Iteration " << iter
                      << ", Error: " << total_error << "\n";
        }
    }

    float ComputeQuantizationError(const float* vector) {
        // 计算量化误差
        auto codes = m_pq.Encode(vector);
        auto decoded = m_pq.Decode(codes);

        float error = 0.0f;
        for (int d = 0; d < m_dimension; d++) {
            float diff = vector[d] - decoded[d];
            error += diff * diff;
        }

        return error;
    }
};
```

### 2.2 OPQ vs PQ性能

**对比测试**：

```cpp
void BenchmarkOPQvsPQ() {
    int N = 100000;
    int D = 128;
    int m = 8;
    int K = 256;

    // 生成训练数据
    std::vector<float*> train_vectors(N);
    for (int i = 0; i < N; i++) {
        train_vectors[i] = GenerateRandomVector(D);
    }

    // 训练PQ
    ProductQuantization pq(D, m, K);
    PQTrainer pq_trainer;
    pq_trainer.Train(train_vectors, pq);

    // 训练OPQ
    OptimizedProductQuantization opq(D, m, K);
    opq.Train(train_vectors);

    // 测试量化误差
    std::vector<float*> test_vectors(1000);
    for (int i = 0; i < 1000; i++) {
        test_vectors[i] = GenerateRandomVector(D);
    }

    float pq_error = 0.0f;
    float opq_error = 0.0f;

    for (int i = 0; i < 1000; i++) {
        // PQ误差
        auto pq_codes = pq.Encode(test_vectors[i]);
        auto pq_decoded = pq.Decode(pq_codes);
        pq_error += ComputeError(test_vectors[i], pq_decoded.data(), D);

        // OPQ误差
        auto opq_codes = opq.Encode(test_vectors[i]);
        auto opq_decoded = opq.Decode(opq_codes);
        opq_error += ComputeError(test_vectors[i], opq_decoded.data(), D);
    }

    std::cout << "PQ Error: " << pq_error / 1000 << "\n";
    std::cout << "OPQ Error: " << opq_error / 1000 << "\n";

    // 预期结果:
    // PQ Error: 0.85
    // OPQ Error: 0.65 (约23%改进)
}
```

## 三、Inverted File with PQ (IVFPQ)

### 3.1 IVF基础

**倒排索引**：

```cpp
class InvertedFile {
private:
    // 聚类中心 (Voronoi cells)
    std::vector<std::vector<float>> m_coarse_centers;
    int m_num_coarse_centers;

    // 倒排列表
    std::vector<std::vector<int>> m_inverted_lists;
    std::vector<std::vector<float*>> m_vectors;  // 实际向量

public:
    InvertedFile(int dimension, int num_coarse_centers)
        : m_num_coarse_centers(num_coarse_centers) {

        // 初始化聚类中心
        m_coarse_centers.resize(num_coarse_centers);
        for (int i = 0; i < num_coarse_centers; i++) {
            m_coarse_centers[i].resize(dimension);
        }

        m_inverted_lists.resize(num_coarse_centers);
        m_vectors.resize(num_coarse_centers);
    }

    // 训练粗聚类
    void TrainCoarseQuantizer(const std::vector<float*>& vectors) {
        // 使用K-Means聚类得到coarse centers
        PQTrainer trainer;
        auto centers = trainer.KMeans(vectors, m_num_coarse_centers);

        for (int i = 0; i < centers.size(); i++) {
            m_coarse_centers[i] = centers[i];
        }
    }

    // 添加向量
    void AddVector(float* vector, int vector_id) {
        // 找到最近的coarse center
        int center_id = FindNearestCenter(vector);

        // 添加到对应的倒排列表
        m_inverted_lists[center_id].push_back(vector_id);
        m_vectors[center_id].push_back(vector);
    }

    // 搜索 (只搜索最近的nprobe个cells)
    std::vector<int> Search(float* query, int k, int nprobe = 10) {
        // 1. 找到query最近的nprobe个coarse centers
        std::vector<int> nearest_centers = SearchCoarseCenters(query, nprobe);

        // 2. 只在这些cells中搜索
        std::priority_queue<std::pair<float, int>> results;

        for (int center_id : nearest_centers) {
            for (size_t i = 0; i < m_inverted_lists[center_id].size(); i++) {
                int vec_id = m_inverted_lists[center_id][i];
                float* vec = m_vectors[center_id][i];

                float dist = ComputeDistance(query, vec, 128);
                results.push({dist, vec_id});

                if (results.size() > k) {
                    results.pop();
                }
            }
        }

        // 提取结果
        std::vector<int> final_results;
        while (!results.empty()) {
            final_results.push_back(results.top().second);
            results.pop();
        }

        return final_results;
    }

private:
    int FindNearestCenter(float* vector) {
        int best = 0;
        float best_dist = std::numeric_limits<float>::max();

        for (int c = 0; c < m_num_coarse_centers; c++) {
            float dist = ComputeDistance(vector, m_coarse_centers[c].data(),
                                        m_coarse_centers[c].size());

            if (dist < best_dist) {
                best_dist = dist;
                best = c;
            }
        }

        return best;
    }

    std::vector<int> SearchCoarseCenters(float* query, int nprobe) {
        std::vector<std::pair<float, int>> distances;

        for (int c = 0; c < m_num_coarse_centers; c++) {
            float dist = ComputeDistance(query, m_coarse_centers[c].data(),
                                        m_coarse_centers[c].size());
            distances.push_back({dist, c});
        }

        std::sort(distances.begin(), distances.end());

        std::vector<int> results;
        for (int i = 0; i < std::min(nprobe, (int)distances.size()); i++) {
            results.push_back(distances[i].second);
        }

        return results;
    }

    float ComputeDistance(float* a, float* b, int dim) {
        float sum = 0.0f;
        for (int i = 0; i < dim; i++) {
            float diff = a[i] - b[i];
            sum += diff * diff;
        }
        return sum;
    }
};
```

### 3.2 IVFPQ实现

**IVF + PQ组合**：

```cpp
class IVFPQIndex {
private:
    // Coarse quantizer (IVF)
    InvertedFile m_ivf;

    // Fine quantizer (PQ)
    ProductQuantization m_pq;

    // PQ编码的向量
    std::vector<std::vector<uint8_t>> m_pq_codes;

public:
    IVFPQIndex(int dimension, int num_coarse_centers, int num_subvectors, int num_pq_centroids)
        : m_ivf(dimension, num_coarse_centers),
          m_pq(dimension, num_subvectors, num_pq_centroids) {

        m_pq_codes.resize(num_coarse_centers);
    }

    // 训练
    void Train(const std::vector<float*>& train_vectors) {
        std::cout << "Training coarse quantizer...\n";
        m_ivf.TrainCoarseQuantizer(train_vectors);

        std::cout << "Training fine quantizer...\n";
        PQTrainer pq_trainer;
        pq_trainer.Train(train_vectors, m_pq);
    }

    // 添加向量
    void AddVector(float* vector, int vector_id) {
        // 1. 粗量化
        int center_id = m_ivf.FindNearestCenter(vector);

        // 2. 细量化 (PQ编码)
        auto pq_code = m_pq.Encode(vector);

        // 3. 存储
        m_ivf.AddVector(vector, vector_id);
        m_pq_codes[center_id].push_back(std::move(pq_code));
    }

    // 搜索
    std::vector<int> Search(float* query, int k, int nprobe = 10) {
        // 1. 找到最近的nprobe个coarse centers
        auto nearest_centers = m_ivf.SearchCoarseCenters(query, nprobe);

        // 2. 在这些cells中用PQ快速搜索
        std::priority_queue<std::pair<float, int>> results;

        for (int center_id : nearest_centers) {
            const auto& cell_vectors = m_ivf.m_vectors[center_id];
            const auto& cell_codes = m_pq_codes[center_id];

            for (size_t i = 0; i < cell_vectors.size(); i++) {
                // 使用PQ快速距离计算
                float dist = m_pq.ComputeDistance(query, cell_codes[i]);

                results.push({dist, m_ivf.m_inverted_lists[center_id][i]});

                if (results.size() > k) {
                    results.pop();
                }
            }
        }

        // 3. (可选) 重排序: 使用精确距离
        // ...

        // 提取结果
        std::vector<int> final_results;
        while (!results.empty()) {
            final_results.push_back(results.top().second);
            results.pop();
        }

        return final_results;
    }

    // 内存分析
    void AnalyzeMemory() {
        size_t ivf_memory = m_ivf.MemoryUsage();
        size_t pq_memory = 0;

        for (const auto& codes : m_pq_codes) {
            pq_memory += codes.size() * m_pq.m_num_subvectors;
        }

        std::cout << "IVF Memory: " << ivf_memory / (1024 * 1024) << " MB\n";
        std::cout << "PQ Memory: " << pq_memory / (1024 * 1024) << " MB\n";
        std::cout << "Total: " << (ivf_memory + pq_memory) / (1024 * 1024) << " MB\n";
    }
};
```

## 四、实战练习

### 练习1: 实现简化版PQ

```cpp
class SimplePQ {
public:
    void Train(const std::vector<float*>& vectors, int m, int K);
    std::vector<uint8_t> Encode(const float* vector);
    float ComputeDistance(const float* query, const std::vector<uint8_t>& code);
};
```

### 练习2: 实现IVFPQ

```cpp
class SimpleIVFPQ {
public:
    void Train(const std::vector<float*>& vectors);
    void Add(float* vector);
    std::vector<int> Search(float* query, int k);
};
```

### 练习3: 对比不同量化方法

```bash
#!/bin/bash
# benchmark_quantization.sh

for m in 4 8 16 32; do
    for K in 64 128 256 512; do
        echo "Testing PQ: m=$m, K=$K"

        python train_pq.py --m $m --K $K
        python evaluate_pq.py --m $m --K $K
    done
done
```

## 五、总结

### 关键要点

1. **PQ**大幅压缩内存
2. **OPQ**通过旋转优化量化
3. **IVF**加速搜索
4. **IVFPQ**结合两者优势
5. **查找表**快速距离计算

### 量化方法选择

```markdown
## 量化方法选择

内存 < 1GB:
→ 使用PQ (m=8, K=256)

内存 < 100MB:
→ 使用OPQ (m=16, K=256) 或 IVFPQ

需要快速搜索:
→ 使用IVFPQ (nprobe=10-100)

精度要求高:
→ 使用原始向量或OPQ
```

### 扩展资源

- [Product Quantization for Nearest Neighbor Search](https://lear.inrialpes.fr/pubs/2011/JDS11/jegou_searching_with_quantization.pdf)
- [FAISS IVFPQ](https://github.com/facebookresearch/faiss/wiki/IVFFQ)

---

**课程提醒**: 向量量化是大规模向量搜索的核心技术。掌握PQ/OPQ/IVFPQ，将让你能够在内存受限的情况下处理数十亿向量。

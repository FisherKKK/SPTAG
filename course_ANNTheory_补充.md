# 近似最近邻理论 - ANN算法深度剖析

## 课程目标

通过本课程，你将：
1. 理解ANN的理论基础
2. 掌握性能-准确率权衡
3. 学习各类ANN算法的原理
4. 实战：选择和调优ANN算法

## 一、ANN理论基础

### 1.1 精确搜索 vs 近似搜索

**复杂度分析**：

```cpp
// 精确搜索: 线性扫描
class ExactSearch {
public:
    std::vector<int> Search(const float* query, int N, int k) {
        // 时间复杂度: O(N*d)
        // N = 向量数量
        // d = 维度

        std::vector<float> distances(N);
        for (int i = 0; i < N; i++) {
            distances[i] = ComputeDistance(query, vectors[i], d);
        }

        // 找到top-k (O(N*log(k)))
        std::priority_queue<std::pair<float, int>> pq;
        for (int i = 0; i < N; i++) {
            pq.push({distances[i], i});
            if (pq.size() > k) pq.pop();
        }

        // 总复杂度: O(N*d + N*log(k)) ≈ O(N*d)
        // 对于N=1亿, d=128, 需要128亿次浮点运算

        return ExtractResults(pq);
    }
};

// 近似搜索: 使用索引结构
class ApproximateSearch {
public:
    std::vector<int> Search(const float* query, int N, int k) {
        // 时间复杂度: O(log(N)*d) 或 O(N^ρ*d)
        // ρ < 1 是缩放因子

        // 使用图索引 (HNSW)
        // - HNSW搜索: O(log(N)) 步
        // - 每步访问固定数量的邻居
        // - 总复杂度: O(log(N)*M*d)
        //   M是平均访问节点数 (通常10-50)

        // 对于N=1亿, log(N)≈27, M=30, d=128
        // 需要 27*30*128 = 10万次浮点运算
        // 加速比: 128亿 / 10万 = 12.8万倍!

        return m_index->Search(query, k);
    }
};
```

### 1.2 近似保证

**Recall定义**：

```cpp
// Recall = 返回的真正近邻数量 / 应该返回的数量
class RecallCalculator {
public:
    static double CalculateRecall(
        const std::vector<int>& approximate_results,
        const std::vector<int>& exact_results) {

        if (exact_results.empty()) return 1.0;

        // 找出近似结果中有多少是真正的top-k
        int correct = 0;

        std::unordered_set<int> exact_set(exact_results.begin(),
                                        exact_results.end());

        for (int id : approximate_results) {
            if (exact_set.count(id)) {
                correct++;
            }
        }

        return (double)correct / exact_results.size();
    }

    // 测试recall
    static void TestRecall() {
        ExactSearch exact;
        ApproximateSearch approx;

        const float* query = GetQuery();

        // 精确搜索
        auto exact_results = exact.Search(query, N, 10);

        // 近似搜索
        auto approx_results = approx.Search(query, N, 10);

        // 计算recall
        double recall = CalculateRecall(approx_results, exact_results);

        std::cout << "Recall@10: " << recall << "\n";
        // 输出: Recall@10: 0.95 (95%的top-10结果正确)
    }
};
```

**Recall-Throughput权衡**：

```cpp
// 不同参数下的recall和性能
void RecallThroughputTradeoff() {
    ApproximateSearch index;

    struct Metric {
        double recall;
        double qps;           // Queries Per Second
        double latency_ms;
    };

    std::vector<Metric> results;

    // 测试不同参数
    std::vector<int> ef_values = {20, 50, 100, 200, 500};

    for (int ef : ef_values) {
        index.SetEF(ef);  // HNSW的搜索宽度参数

        auto start = std::chrono::high_resolution_clock::now();

        // 执行1000次查询
        for (int q = 0; q < 1000; q++) {
            index.Search(queries[q], 10);
        }

        auto end = std::chrono::high_resolution_clock::now();
        double elapsed = std::chrono::duration<double>(end - start).count();

        Metric m;
        m.recall = CalculateRecall(/* ... */);
        m.qps = 1000 / elapsed;
        m.latency_ms = elapsed * 1000 / 1000;

        results.push_back(m);
    }

    // 结果:
    // EF=20:  Recall=0.80, QPS=10000,  Latency=0.1ms
    // EF=50:  Recall=0.90, QPS=5000,   Latency=0.2ms
    // EF=100: Recall=0.95, QPS=2500,   Latency=0.4ms
    // EF=200: Recall=0.98, QPS=1000,   Latency=1.0ms
    // EF=500: Recall=0.99, QPS=400,    Latency=2.5ms

    // 结论: recall越高，QPS越低（延迟越高）
}
```

## 二、LSH (Locality-Sensitive Hashing)

### 2.1 LSH原理

**核心思想**：

```cpp
// LSH: 相似的向量以高概率映射到同一个bucket

namespace LSH {

    // 随机投影LSH (E2LSH)
    class E2LSH {
    private:
        int m_dimension;
        int m_num_tables;      // 哈希表数量
        int m_num_hashes;      // 每个表的哈希函数数量
        float m_w;             // 桶宽度

        std::vector<std::vector<std::vector<float>>> m_projections;  // 投影向量
        std::vector<std::vector<float>> m_biases;                   // 偏移

        std::vector<std::unordered_map<int, std::vector<int>>> m_hash_tables;

    public:
        E2LSH(int dimension, int num_tables = 10, int num_hashes = 20, float w = 4.0f)
            : m_dimension(dimension),
              m_num_tables(num_tables),
              m_num_hashes(num_hashes),
              m_w(w) {

            // 初始化随机投影
            std::random_device rd;
            std::mt19937 gen(rd());
            std::normal_distribution<float> dist(0.0f, 1.0f);
            std::uniform_real_distribution<float> uniform(0.0f, m_w);

            for (int t = 0; t < m_num_tables; t++) {
                std::vector<std::vector<float>> table_projections;
                std::vector<float> table_biases;

                for (int h = 0; h < m_num_hashes; h++) {
                    // 随机投影向量
                    std::vector<float> projection(m_dimension);
                    for (int d = 0; d < m_dimension; d++) {
                        projection[d] = dist(gen);
                    }
                    table_projections.push_back(projection);

                    // 随机偏移
                    table_biases.push_back(uniform(gen));
                }

                m_projections.push_back(table_projections);
                m_biases.push_back(table_biases);
            }
        }

        // 计算哈希值
        std::vector<int> Hash(const float* vector) {
            std::vector<int> hashes(m_num_tables);

            for (int t = 0; t < m_num_tables; t++) {
                int hash = 0;

                for (int h = 0; h < m_num_hashes; h++) {
                    // 计算投影
                    float dot = 0.0f;
                    for (int d = 0; d < m_dimension; d++) {
                        dot += vector[d] * m_projections[t][h][d];
                    }

                    // 加偏移并离散化
                    int bin = (int)std::floor((dot + m_biases[t][h]) / m_w);

                    // 组合多个哈希
                    hash = hash * 65537 + bin;
                }

                hashes[t] = hash;
            }

            return hashes;
        }

        // 插入向量
        void Insert(const float* vector, int vector_id) {
            auto hashes = Hash(vector);

            for (int t = 0; t < m_num_tables; t++) {
                int hash = hashes[t];
                m_hash_tables[t][hash].push_back(vector_id);
            }
        }

        // 搜索候选
        std::vector<int> SearchCandidates(const float* query) {
            std::unordered_set<int> candidates;

            auto hashes = Hash(query);

            for (int t = 0; t < m_num_tables; t++) {
                int hash = hashes[t];
                auto it = m_hash_tables[t].find(hash);

                if (it != m_hash_tables[t].end()) {
                    for (int id : it->second) {
                        candidates.insert(id);
                    }
                }
            }

            return std::vector<int>(candidates.begin(), candidates.end());
        }
    };

}
```

### 2.2 LSH性能分析

**理论保证**：

```cpp
// LSH的理论性质

/*
对于E2LSH:
- 设c > 1是近似比
- P1 = Pr[h(close_point) = h(query)]    // 近邻的碰撞概率
- P2 = Pr[h(far_point) = h(query)]      // 远点的碰撞概率

LSH性质: P1 > P2 (近邻更可能碰撞)

(c, r1, r2)-sensitive:
- 如果距离 ≤ r1, 碰撞概率 ≥ P1
- 如果距离 ≥ c*r1, 碰撞概率 ≤ P2

参数选择:
- 增加哈希表数量: 提高recall, 降低速度
- 增加哈希函数数量: 提高精度, 降低recall
- 增加桶宽度w: 提高recall, 降低精度

性能:
- 索引构建: O(N*d*num_tables*num_hashes)
- 搜索: O(num_tables * (平均桶大小) * d)
- 空间: O(N*num_tables)
*/

class LSHAnalyzer {
public:
    void AnalyzeParameters() {
        // 参数组合测试
        std::vector<int> num_tables_list = {5, 10, 20};
        std::vector<int> num_hashes_list = {10, 20, 30};
        std::vector<float> w_list = {2.0f, 4.0f, 8.0f};

        for (int L : num_tables_list) {
            for (int K : num_hashes_list) {
                for (float w : w_list) {
                    E2LSH lsh(128, L, K, w);

                    // 构建索引
                    lsh.Build(vectors);

                    // 测试
                    auto metrics = TestLSH(lsh);

                    printf("L=%d, K=%d, w=%.1f: Recall=%.2f, QPS=%.0f\n",
                           L, K, w, metrics.recall, metrics.qps);
                }
            }
        }
    }
};
```

## 三、树方法

### 3.1 KD-Tree

```cpp
// KD-Tree: 高维索引

class KDTree {
private:
    struct Node {
        int split_dim;           // 分割维度
        float split_value;       // 分割值
        int vector_id;           // 叶子节点: 向量ID
        Node* left = nullptr;
        Node* right = nullptr;
    };

    Node* m_root;
    int m_dimension;

public:
    // 构建
    Node* Build(std::vector<int>& ids, int depth) {
        if (ids.empty()) return nullptr;

        // 选择分割维度 (轮流选择)
        int dim = depth % m_dimension;

        // 按维度排序
        std::sort(ids.begin(), ids.end(),
            [this, dim](int a, int b) {
                return GetVector(a)[dim] < GetVector(b)[dim];
            });

        // 中位数作为分割点
        size_t median = ids.size() / 2;
        int split_id = ids[median];
        float split_val = GetVector(split_id)[dim];

        // 创建节点
        Node* node = new Node();
        node->split_dim = dim;
        node->split_value = split_val;
        node->vector_id = split_id;

        // 递归构建左右子树
        std::vector<int> left_ids(ids.begin(), ids.begin() + median);
        std::vector<int> right_ids(ids.begin() + median + 1, ids.end());

        node->left = Build(left_ids, depth + 1);
        node->right = Build(right_ids, depth + 1);

        return node;
    }

    // 搜索
    void Search(Node* node, const float* query, int k,
               std::priority_queue<std::pair<float, int>>& pq) {
        if (node == nullptr) return;

        // 叶子节点
        if (node->left == nullptr && node->right == nullptr) {
            float dist = ComputeDistance(query, GetVector(node->vector_id));
            pq.push({dist, node->vector_id});
            if (pq.size() > k) pq.pop();
            return;
        }

        // 决定搜索方向
        float diff = query[node->split_dim] - node->split_value;

        Node* first = (diff < 0) ? node->left : node->right;
        Node* second = (diff < 0) ? node->right : node->left;

        // 优先搜索一侧
        Search(first, query, k, pq);

        // 检查是否需要搜索另一侧
        if (pq.size() < k || diff * diff < pq.top().first) {
            Search(second, query, k, pq);
        }
    }

    /*
    高维问题:

    对于128维数据:
    - KD-Tree的分割效率降低
    - 每个维度只能切一刀
    - 需要访问很多节点才能找到最近邻

    实验结果:
    - 2维:  O(log N)
    - 10维: O(log^2 N)
    - 20维: O(log^3 N)
    - 128维: 退化接近O(N)
    */
};
```

### 3.2 Annoy (Approximate Nearest Neighbors Oh Yeah)

```cpp
// Spotify Annoy算法

namespace Annoy {

    class AnnoyIndex {
    private:
        struct Node {
            int n_descendants;       // 该节点下的向量数
            int left;               // 左子节点索引
            int right;              // 右子节点索引
            int split_dim;          // 分割维度
            float split_val;        // 分割值
            int vector_id;          // 叶子节点的向量ID
        };

        std::vector<Node> m_nodes;
        int m_num_trees;
        int m_dimension;

    public:
        AnnoyIndex(int dimension, int num_trees = 20)
            : m_dimension(dimension), m_num_trees(num_trees) {
            m_nodes.reserve(num_trees * 1000);
        }

        // 构建多棵树
        void Build(int num_trees) {
            m_num_trees = num_trees;

            for (int t = 0; t < num_trees; t++) {
                int root_index = m_nodes.size();

                Node root;
                root.n_descendants = m_vectors.size();
                m_nodes.push_back(root);

                std::vector<int> all_ids(m_vectors.size());
                std::iota(all_ids.begin(), all_ids.end(), 0);

                BuildTree(root_index, all_ids, 0);
            }
        }

        // 搜索 (跨树聚合结果)
        std::vector<int> Search(const float* query, int k) {
            std::unordered_map<int, int> vote_counts;

            // 搜索所有树
            for (int t = 0; t < m_num_trees; t++) {
                int tree_root = t * 1000;  // 简化

                std::priority_queue<std::pair<float, int>> pq;
                SearchTree(tree_root, query, k, pq);

                // 投票
                while (!pq.empty()) {
                    vote_counts[pq.top().second]++;
                    pq.pop();
                }
            }

            // 按投票数排序
            std::vector<std::pair<int, int>> sorted;
            for (auto& kv : vote_counts) {
                sorted.emplace_back(kv.second, kv.first);
            }
            std::sort(sorted.begin(), sorted.end(), std::greater<>());

            // 提取top-k
            std::vector<int> results;
            for (int i = 0; i < k && i < sorted.size(); i++) {
                results.push_back(sorted[i].second);
            }

            return results;
        }

    private:
        void BuildTree(int node_index, std::vector<int>& ids, int depth) {
            Node& node = m_nodes[node_index];
            node.n_descendants = ids.size();

            if (ids.size() <= 10) {  // 叶子节点
                if (!ids.empty()) {
                    node.vector_id = ids[0];
                }
                return;
            }

            // 随机选择两个候选中心
            int i1 = rand() % ids.size();
            int i2 = rand() % ids.size();
            while (i2 == i1) i2 = rand() % ids.size();

            const float* v1 = GetVector(ids[i1]);
            const float* v2 = GetVector(ids[i2]);

            // 分割点: 垂直平分线
            // 选择方差最大的维度
            int best_dim = 0;
            float best_var = -1;

            for (int d = 0; d < m_dimension; d++) {
                float mean = 0.0f;
                for (int id : ids) {
                    mean += GetVector(id)[d];
                }
                mean /= ids.size();

                float var = 0.0f;
                for (int id : ids) {
                    float diff = GetVector(id)[d] - mean;
                    var += diff * diff;
                }
                var /= ids.size();

                if (var > best_var) {
                    best_var = var;
                    best_dim = d;
                }
            }

            node.split_dim = best_dim;
            node.split_val = (v1[best_dim] + v2[best_dim]) / 2;

            // 分割
            std::vector<int> left_ids, right_ids;
            for (int id : ids) {
                if (GetVector(id)[best_dim] < node.split_val) {
                    left_ids.push_back(id);
                } else {
                    right_ids.push_back(id);
                }
            }

            // 创建子节点
            int left_idx = m_nodes.size();
            m_nodes.emplace_back();
            int right_idx = m_nodes.size();
            m_nodes.emplace_back();

            node.left = left_idx;
            node.right = right_idx;

            BuildTree(left_idx, left_ids, depth + 1);
            BuildTree(right_idx, right_ids, depth + 1);
        }

        void SearchTree(int node_index, const float* query, int k,
                       std::priority_queue<std::pair<float, int>>& pq) {
            const Node& node = m_nodes[node_index];

            if (node.left == -1 && node.right == -1) {
                // 叶子节点
                float dist = ComputeDistance(query, GetVector(node.vector_id));
                pq.push({dist, node.vector_id});
                if (pq.size() > k) pq.pop();
                return;
            }

            // 决定搜索方向
            const Node& left = m_nodes[node.left];
            const Node& right = m_nodes[node.right];

            float diff = query[node.split_dim] - node.split_val;

            // 优先搜索更近的一侧
            if (diff < 0) {
                SearchTree(node.left, query, k, pq);
            } else {
                SearchTree(node.right, query, k, pq);
            }

            // 检查是否需要搜索另一侧
            if (pq.size() < k || diff * diff < pq.top().first) {
                if (diff < 0) {
                    SearchTree(node.right, query, k, pq);
                } else {
                    SearchTree(node.left, query, k, pq);
                }
            }
        }
    };

}
```

## 四、算法对比

### 4.1 性能对比

```cpp
class AlgorithmComparator {
public:
    struct ComparisonResult {
        std::string algorithm;
        double recall;
        double qps;
        double build_time_sec;
        size_t memory_mb;
    };

    void CompareAlgorithms() {
        std::vector<ComparisonResult> results;

        // 1. 精确搜索 (baseline)
        results.push_back(BenchmarkExact());

        // 2. LSH
        results.push_back(BenchmarkLSH());

        // 3. KD-Tree
        results.push_back(BenchmarkKDTree());

        // 4. Annoy
        results.push_back(BenchmarkAnnoy());

        // 5. HNSW
        results.push_back(BenchmarkHNSW());

        // 6. IVFPQ
        results.push_back(BenchmarkIVFPQ());

        // 打印结果
        printf("%-15s %8s %8s %10s %10s\n",
               "Algorithm", "Recall", "QPS", "Build(s)", "Memory(MB)");
        printf("--------------------------------------------------------\n");

        for (const auto& r : results) {
            printf("%-15s %8.2f %8.0f %10.1f %10zu\n",
                   r.algorithm.c_str(), r.recall, r.qps,
                   r.build_time_sec, r.memory_mb);
        }

        /* 预期结果 (1亿向量, 128维):

        Algorithm       Recall      QPS   Build(s) Memory(MB)
        --------------------------------------------------------
        Exact           1.000        10     600.0    51200
        LSH             0.700     10000       5.0     5000
        KD-Tree         0.950      1000      30.0    10000
        Annoy           0.900      5000      15.0     8000
        HNSW            0.980     10000      60.0    12000
        IVFPQ           0.950     20000      10.0     2000

        结论:
        - 精确搜索太慢
        - LSH快但recall低
        - HNSW平衡最好 (高recall + 高QPS)
        - IVFPQ内存效率最高
        */
    }
};
```

### 4.2 选择指南

```cpp
// 根据场景选择算法

class AlgorithmSelector {
public:
    std::string SelectAlgorithm(const Requirements& req) {
        // 内存受限 (< 10GB)
        if (req.memory_gb < 10) {
            if (req.qps > 1000 && req.recall > 0.9) {
                return "IVFPQ";  // 压缩索引
            }
            return "PQ";
        }

        // 超高QPS (> 100K)
        if (req.qps > 100000) {
            if (req.recall > 0.8) {
                return "HNSW";  // 最快的ANN
            }
            return "LSH";  // 极速但低recall
        }

        // 高Recall (> 0.95)
        if (req.recall > 0.95) {
            if (req.qps > 1000) {
                return "HNSW";
            }
            return "Annoy";  // 多树投票
        }

        // 平衡场景
        return "HNSW";  // 通用最优
    }

    struct Requirements {
        size_t memory_gb;
        double qps;
        double recall;
        bool dynamic_updates;
        int num_vectors;
        int dimension;
    };
};
```

## 五、理论保证

### 5.1 距离保持

```cpp
// Johnson-Lindenstrauss引理

/*
JL引理:
对于N个d维向量，随机投影到k维空间
其中 k = O(ε^-2 * log(N))

可以保持:
(1-ε) * ||x-y||^2 ≤ ||π(x)-π(y)||^2 ≤ (1+ε) * ||x-y||^2

概率: 1 - 2/N^2

应用:
- 可以将128维向量降到32维
- 同时保持相对距离
- Recall几乎不变
- 速度提升4x
*/

class JLDimensionalityReduction {
private:
    Eigen::MatrixXf m_projection;  // 随机投影矩阵
    int m_target_dim;

public:
    JLDimensionalityReduction(int source_dim, int target_dim, double epsilon = 0.1)
        : m_target_dim(target_dim) {

        // 计算需要的维度
        // k = 4 * log(N) / (epsilon^2 / 2 - epsilon^3 / 3)
        // 对于N=1亿, epsilon=0.1, k ≈ 32

        // 生成随机高斯投影矩阵
        m_projection = Eigen::MatrixXf::Zero(target_dim, source_dim);

        std::random_device rd;
        std::mt19937 gen(rd());
        std::normal_distribution<float> dist(0.0f, 1.0f / std::sqrt(target_dim));

        for (int i = 0; i < target_dim; i++) {
            for (int j = 0; j < source_dim; j++) {
                m_projection(i, j) = dist(gen);
            }
        }
    }

    // 降维
    void Project(const std::vector<float*>& source,
                std::vector<std::vector<float>>& target) {

        target.resize(source.size());

        for (size_t i = 0; i < source.size(); i++) {
            target[i].resize(m_target_dim);

            // y = P * x
            for (int d = 0; d < m_target_dim; d++) {
                float sum = 0.0f;
                for (int j = 0; j < source[i].size(); j++) {
                    sum += m_projection(d, j) * source[i][j];
                }
                target[i][d] = sum;
            }
        }
    }

    // 测试距离保持
    void TestDistancePreservation(const std::vector<float*>& vectors) {
        double max_error = 0.0f;

        for (size_t i = 0; i < std::min(vectors.size(), size_t(100)); i++) {
            for (size_t j = i + 1; j < std::min(vectors.size(), size_t(100)); j++) {
                float original_dist = ComputeDistance(vectors[i], vectors[j]);

                // 降维后的距离
                std::vector<float> vi, vj;
                Project({vectors[i], vectors[j]}, {vi, vj});
                float projected_dist = ComputeDistance(vi, vj);

                // 相对误差
                double error = std::abs(original_dist - projected_dist) / original_dist;
                max_error = std::max(max_error, error);
            }
        }

        std::cout << "Max distance error: " << max_error << "\n";
        // 预期: < 0.1 (10%)
    }
};
```

## 六、实战练习

### 练习1: 实现LSH

```cpp
class MyLSH {
public:
    void Insert(const float* vector, int id);
    std::vector<int> Search(const float* query, int k);

private:
    int m_num_tables;
    int m_num_hashes;
    float m_w;
};
```

### 练习2: 参数调优

```bash
#!/bin/bash
# grid_search.sh

# 网格搜索最优参数
for ef in 20 50 100 200; do
    for m in 16 32 64; do
        echo "Testing ef=$ef, m=$m"

        python test_hnsw.py --ef $ef --m $m
    done
done
```

### 练习3: Recall-Throughput曲线

```python
# plot_rt_curve.py

import matplotlib.pyplot as plt

# 测试不同参数
ef_values = [20, 50, 100, 200, 500]
recalls = []
qps_list = []

for ef in ef_values:
    r, q = test_hnsw(ef)
    recalls.append(r)
    qps_list.append(q)

# 绘制曲线
plt.figure(figsize=(10, 6))
plt.plot(qps_list, recalls, 'o-')
plt.xlabel('QPS')
plt.ylabel('Recall')
plt.title('Recall-Throughput Trade-off')
plt.grid(True)
plt.savefig('rt_curve.png')
```

## 七、总结

### 关键要点

1. **ANN**平衡速度与准确率
2. **Recall**是核心指标
3. **LSH**有理论基础
4. **HNSW**实际性能最好
5. **参数调优**很重要

### 算法选择树

```markdown
## ANN算法选择

内存受限?
是 → IVFPQ / PQ
否 →
高QPS (> 50K)?
是 → HNSW / LSH
否 →
高Recall (> 0.95)?
是 → HNSW (高ef) / Annoy
否 → HNSW (低ef) / LSH
```

### 扩展资源

- [ANN Benchmarks](https://github.com/erikbern/ann-benchmarks/)
- [Nearest Neighbor Search Theory](https://arxiv.org/abs/1603.09320)

---

**课程提醒**: ANN算法是大规模向量搜索的核心。理解理论保证和性能权衡，才能选择最合适的算法。

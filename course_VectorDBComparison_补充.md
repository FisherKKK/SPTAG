# 向量数据库对比分析 - 选型指南

## 课程目标

通过本课程，你将：
1. 了解主流向量数据库的架构特点
2. 掌握性能评测方法
3. 学习技术选型决策框架
4. 实战：构建评测基准

## 一、向量数据库概述

### 1.1 什么是向量数据库？

```cpp
/*
向量数据库 vs 传统数据库:

传统数据库 (MySQL, PostgreSQL):
- 精确匹配: WHERE id = 123
- B+树索引: O(log n) 查询
- 结构化数据: 整数、字符串、日期

向量数据库 (SPTAG, Faiss, Milvus, Pinecone):
- 近似搜索: 找最相似的向量
- 倒排文件/图索引: O(log n) 近似查询
- 非结构化数据: 图像、文本、音频向量化

向量数据库分类:
1. 开源库: Faiss, SPTAG, Annoy, HNSWlib
2. 托管服务: Pinecone, Weaviate Cloud, Zilliz Cloud
3. 分布式系统: Milvus, Qdrant, Weaviate
*/
```

### 1.2 核心能力对比

```cpp
namespace VectorDB {

    // 向量数据库能力矩阵
    class DatabaseCapability {
    public:
        enum class CapabilityLevel {
            None,       // 不支持
            Basic,      // 基础支持
            Advanced,   // 高级支持
            Excellent   // 优秀支持
        };

        struct CapabilityProfile {
            CapabilityLevel indexing_speed;      // 索引构建速度
            CapabilityLevel query_latency;       // 查询延迟
            CapabilityLevel recall;              // 召回率
            CapabilityLevel scalability;         // 可扩展性
            CapabilityLevel real_time_update;    // 实时更新
            CapabilityLevel filtering;           // 过滤支持
            CapabilityLevel hybrid_search;       // 混合搜索(向量+标量)
            CapabilityLevel distributed;         // 分布式支持
            CapabilityLevel cloud_native;        // 云原生
            CapabilityLevel ease_of_use;         // 易用性
        };

        // 主流向量数据库能力评估
        static std::map<std::string, CapabilityProfile> CompareCapabilities() {
            return {
                // SPTAG
                {"SPTAG", {
                    CapabilityLevel::Advanced,    // 索引构建
                    CapabilityLevel::Excellent,   // 查询延迟
                    CapabilityLevel::Advanced,    // 召回率
                    CapabilityLevel::Basic,       // 可扩展性
                    CapabilityLevel::Advanced,    // 实时更新
                    CapabilityLevel::Advanced,    // 过滤
                    CapabilityLevel::Advanced,    // 混合搜索
                    CapabilityLevel::Basic,       // 分布式
                    CapabilityLevel::Basic,       // 云原生
                    CapabilityLevel::Basic        // 易用性
                }},

                // Faiss
                {"Faiss", {
                    CapabilityLevel::Excellent,   // 索引构建 (GPU加速)
                    CapabilityLevel::Excellent,   // 查询延迟
                    CapabilityLevel::Excellent,   // 召回率
                    CapabilityLevel::None,        // 可扩展性
                    CapabilityLevel::Basic,       // 实时更新
                    CapabilityLevel::None,        // 过滤
                    CapabilityLevel::None,        // 混合搜索
                    CapabilityLevel::None,        // 分布式
                    CapabilityLevel::None,        // 云原生
                    CapabilityLevel::Basic        // 易用性 (C++库)
                }},

                // Milvus
                {"Milvus", {
                    CapabilityLevel::Advanced,    // 索引构建
                    CapabilityLevel::Advanced,    // 查询延迟
                    CapabilityLevel::Advanced,    // 召回率
                    CapabilityLevel::Excellent,   // 可扩展性
                    CapabilityLevel::Advanced,    // 实时更新
                    CapabilityLevel::Advanced,    // 过滤
                    CapabilityLevel::Advanced,    // 混合搜索
                    CapabilityLevel::Excellent,   // 分布式
                    CapabilityLevel::Advanced,    // 云原生
                    CapabilityLevel::Advanced     // 易用性
                }},

                // Pinecone
                {"Pinecone", {
                    CapabilityLevel::Advanced,    // 索引构建
                    CapabilityLevel::Excellent,   // 查询延迟
                    CapabilityLevel::Advanced,    // 召回率
                    CapabilityLevel::Excellent,   // 可扩展性
                    CapabilityLevel::Excellent,   // 实时更新
                    CapabilityLevel::Advanced,    // 过滤
                    CapabilityLevel::Advanced,    // 混合搜索
                    CapabilityLevel::Excellent,   // 分布式
                    CapabilityLevel::Excellent,   // 云原生
                    CapabilityLevel::Excellent    // 易用性 (托管服务)
                }},

                // Weaviate
                {"Weaviate", {
                    CapabilityLevel::Advanced,    // 索引构建
                    CapabilityLevel::Advanced,    // 查询延迟
                    CapabilityLevel::Advanced,    // 召回率
                    CapabilityLevel::Advanced,    // 可扩展性
                    CapabilityLevel::Advanced,    // 实时更新
                    CapabilityLevel::Excellent,   // 过滤
                    CapabilityLevel::Excellent,   // 混合搜索
                    CapabilityLevel::Advanced,    // 分布式
                    CapabilityLevel::Advanced,    // 云原生
                    CapabilityLevel::Excellent    // 易用性 (GraphQL)
                }}
            };
        }
    };

}
```

## 二、主流向量数据库详解

### 2.1 Faiss (Facebook AI Similarity Search)

```cpp
namespace Faiss {

    // Faiss特点:
    // 1. 高性能库，非完整数据库
    // 2. CPU/GPU双加速
    // 3. 丰富的索引算法 (IVF, PQ, HNSW)
    // 4. 无分布式、无持久化、无实时更新

    class FaissBenchmark {
    public:
        // Faiss索引构建
        void BuildIndex() {
            // IndexFlatL2: 精确搜索 (基线)
            // faiss::IndexFlatL2 index(dim);

            // IndexIVFFlat: 倒排文件 + 精确距离计算
            // nlist = 聚类中心数量
            // int nlist = 100;
            // faiss::IndexIVFFlat index(
            //     quantizer, dim, nlist,
            //     faiss::METRIC_L2);

            // IndexIVFPQ: 倒排文件 + 乘积量化
            // 4bit子量化器
            // faiss::IndexIVFPQ index(
            //     quantizer, dim, nlist,
            //     16,  // 子向量数量
            //     8);  // 每子向量bit数
        }

        // GPU加速
        void UseGPU() {
            // 使用GPU加速，可提速10-50x
            // 1. 将索引转移到GPU
            // faiss::GpuIndexIVFPQ gpu_index(
            //     device, dim, nlist, 16, 8);

            // 2. 训练和搜索在GPU上执行
            // 适用于: 批量搜索、大规模索引构建
        }

        // Faiss优势:
        // - 极致性能 (CPU/GPU)
        // - 算法丰富
        // - 成熟稳定

        // Faiss限制:
        // - 无分布式
        // - 无实时更新
        // - 需自己实现持久化
        // - 只支持向量，无标量过滤
    };

}
```

### 2.2 Milvus (分布式向量数据库)

```cpp
namespace Milvus {

    // Milvus特点:
    // 1. 云原生架构
    // 2. 存储计算分离
    // 3. 支持多种索引 (Faiss, HNSW, DiskANN)
    // 4. 完整的数据库功能 (CRUD、事务、持久化)

    class MilvusArchitecture {
    public:
        // Milvus架构
        struct Components {
            // 访问层: SDK/RESTful
            std::string access_layer;

            // 协调层: Root Coordinator、Data Coordinator、Query Coordinator
            std::vector<std::string> coordinators;

            // 执行节点: Query Node、Data Node、Index Node
            std::vector<std::string> workers;

            // 存储: Etcd (元数据)、MinIO/Pulsar (数据)、对象存储
            std::vector<std::string> storage;
        };

        // Collection创建
        void CreateCollection() {
            // 1. 定义Schema
            // {
            //   "collection_name": "images",
            //   "dimension": 512,
            //   "metric_type": "L2",
            //   "index_type": "IVF_FLAT",
            //   "params": {"nlist": 100}
            // }

            // 2. 定义标量字段 (支持过滤)
            // {
            //   "fields": [
            //     {"name": "id", "type": "int64"},
            //     {"name": "vector", "type": "float_vector"},
            //     {"name": "category", "type": "varchar"},
            //     {"name": "timestamp", "type": "int64"}
            //   ]
            // }

            // 3. 创建索引
            // 支持的索引:
            // - FLAT: 精确搜索
            // - IVF_FLAT, IVF_SQ8, IVF_PQ
            // - HNSW: 图索引
            // - DISKANN: 磁盘索引
        }

        // 混合搜索: 向量 + 标量过滤
        void HybridSearch() {
            // Query: 找相似向量 + 过滤条件
            // {
            //   "vector": [0.1, 0.2, ...],
            //   "filter": "category == 'nature' and timestamp > 1700000000",
            //   "top_k": 10
            // }

            // Milvus优势:
            // - 分布式扩展 (PB级)
            // - 混合搜索
            // - 实时插入/删除
            // - 云原生部署

            // Milvus适用场景:
            // - 大规模生产环境
            // - 需要高可用
            // - 需要过滤功能
            // - 多租户SaaS
        }
    };

}
```

### 2.3 Pinecone (托管向量数据库)

```cpp
namespace Pinecone {

    // Pinecone特点:
    // 1. 完全托管服务
    // 2. 零运维
    // 3. 自动扩缩容
    // 4. 元数据过滤

    class PineconeService {
    public:
        // Pinecone索引创建
        void CreateIndex() {
            // POST /indexes
            // {
            //   "name": "my-index",
            //   "dimension": 1536,
            //   "metric": "cosine",
            //   "pods": 1,
            //   "replicas": 1,
            //   "pod_type": "p1.x1"  // 性能等级
            // }

            // Pod类型:
            // - s1: 基础性能，低成本
            // - p1: 标准性能
            // - p2: 高性能 (SSD优化)
        }

        // 向量操作
        void VectorOperations() {
            // 插入向量
            // POST /vectors/upsert
            // {
            //   "vectors": [
            //     {
            //       "id": "vec1",
            //       "values": [0.1, 0.2, ...],
            //       "metadata": {"category": "tech", "year": 2023}
            //     }
            //   ]
            // }

            // 查询 + 元数据过滤
            // POST /query
            // {
            //   "vector": [0.1, 0.2, ...],
            //   "top_k": 10,
            //   "filter": {"category": {"$eq": "tech"}}
            // }
        }

        // Pinecone优势:
        // - 零运维，开箱即用
        // - 自动扩缩容
        // - 元数据过滤
        // - 高可用 (多区域)

        // Pinecone成本:
        // - 按Pod计费 ($70-200/pod/月)
        // - 存储额外计费
        // - 适合: 快速原型、中小规模、无运维团队
    };

}
```

### 2.4 Weaviate (语义搜索数据库)

```cpp
namespace Weaviate {

    // Weaviate特点:
    // 1. GraphQL API
    // 2. 内置向量化模型
    // 3. 模块化架构
    // 4. 多模态支持

    class WeaviateDB {
    public:
        // Class定义 (类似表)
        void DefineClass() {
            // GraphQL Mutation
            // {
            //   "class": "Article",
            //   "vectorizer": "text2vec-transformers",  // 内置模型
            //   "properties": [
            //     {
            //       "name": "title",
            //       "dataType": ["text"]
            //     },
            //     {
            //       "name": "content",
            //       "dataType": ["text"]
            //     }
            //   ]
            // }

            // 自动向量化:
            // - 输入文本，自动生成向量
            // - 支持多种模型 (BERT, OpenAI, Cohere)
        }

        // 语义搜索
        void SemanticSearch() {
            // GraphQL Query
            // {
            //   Get {
            //     Article(
            //       nearText: {
            //         concepts: ["machine learning"],
            //         distance: 0.7
            //       },
            //       limit: 10
            //     ) {
            //       title
            //       content
            //       _additional {
            //         distance
            //       }
            //     }
            //   }
            // }
        }

        // Weaviate优势:
        // - 自动向量化 (无需手动编码)
        // - GraphQL API (灵活查询)
        // - 模块化扩展
        // - 多模态 (文本、图像)

        // Weaviate适用:
        // - 语义搜索应用
        // - 知识图谱
        // - 需要自动编码
    };

}
```

### 2.5 Qdrant (高性能向量数据库)

```cpp
namespace Qdrant {

    // Qdrant特点:
    // 1. Rust实现 (高性能)
    // 2. 过滤器优化
    // 3. 支持Payload索引
    // 4. 云原生 + 自托管

    class QdrantDB {
    public:
        // Collection创建
        void CreateCollection() {
            // PUT /collections/my_collection
            // {
            //   "vectors": {
            //     "size": 768,
            //     "distance": "Cosine"
            //   },
            //   "optimizers_config": {
            //     "indexing_threshold": 20000
            //   },
            //   "hnsw_config": {
            //     "m": 16,
            //     "ef_construct": 100
            //   }
            // }
        }

        // Payload过滤
        void FilteredSearch() {
            // POST /collections/my_collection/points/scroll
            // {
            //   "filter": {
            //     "must": [
            //       {"key": "city", "match": {"value": "Berlin"}},
            //       {"key": "price", "range": {"lt": 1000}}
            //     ]
            //   },
            //   "limit": 10
            // }

            // 优势: 过滤器索引 (非向量字段也可过滤)
        }

        // Qdrant优势:
        // - 高性能 (Rust)
        // - 强大的过滤功能
        // - 实时更新
        // - 云原生 (Kubernetes友好)

        // Qdrant适用:
        // - 需要复杂过滤
        // - 边缘部署
        // - Kubernetes环境
    };

}
```

## 三、性能评测基准

### 3.1 ANN-Benchmarks

```cpp
namespace Benchmark {

    // ANN-Benchmarks标准评测
    class ANNBenchmark {
    public:
        struct BenchmarkResult {
            std::string algorithm;
            std::string dataset;

            // 指标
            float recall;               // 召回率
            float queries_per_second;   // QPS
            float build_time;           // 索引构建时间 (秒)
            float index_size;           // 索引大小 (MB)
            float memory_usage;         // 内存使用 (MB)

            // 参数
            std::map<std::string, float> parameters;
        };

        // 标准数据集
        std::vector<std::string> standard_datasets = {
            "SIFT (1M, 128-dim)",
            "GIST (1M, 960-dim)",
            "Deep1B (1B, 96-dim)",
            "GloVe (1.2M, 100-dim)",
            "Netflix (480K, 50-dim)"
        };

        // 运行基准测试
        BenchmarkResult RunBenchmark(const std::string& algorithm,
                                    const std::string& dataset) {
            BenchmarkResult result;
            result.algorithm = algorithm;
            result.dataset = dataset;

            // 1. 加载数据
            auto [train_vectors, query_vectors, ground_truth] =
                LoadDataset(dataset);

            // 2. 构建索引
            auto start = std::chrono::high_resolution_clock::now();
            auto index = BuildIndex(algorithm, train_vectors);
            auto end = std::chrono::high_resolution_clock::now();
            result.build_time =
                std::chrono::duration<float>(end - start).count();

            // 3. 测试搜索性能
            int k = 10;
            auto query_start = std::chrono::high_resolution_clock::now();

            std::vector<std::vector<int>> results;
            for (const auto& query : query_vectors) {
                auto neighbors = index->Search(query, k);
                results.push_back(neighbors);
            }

            auto query_end = std::chrono::high_resolution_clock::now();
            float query_time =
                std::chrono::duration<float>(query_end - query_start).count();

            result.queries_per_second = query_vectors.size() / query_time;

            // 4. 计算召回率
            int correct = 0;
            int total = query_vectors.size() * k;

            for (size_t i = 0; i < query_vectors.size(); i++) {
                for (int j = 0; j < k; j++) {
                    if (results[i][j] == ground_truth[i][j]) {
                        correct++;
                    }
                }
            }

            result.recall = static_cast<float>(correct) / total;

            return result;
        }

        // 绘制性能曲线 (Recall vs QPS)
        void PlotPerformanceCurve(const std::vector<BenchmarkResult>& results) {
            // X轴: 召回率
            // Y轴: QPS
            // 不同算法用不同颜色

            // 示例结果:
            //
            // SPTAG:
            //   - Recall 90%: 5000 QPS
            //   - Recall 95%: 3000 QPS
            //   - Recall 99%: 1000 QPS
            //
            // Faiss-IVFPQ:
            //   - Recall 90%: 8000 QPS
            //   - Recall 95%: 5000 QPS
            //   - Recall 99%: 2000 QPS
        }

    private:
        std::tuple<std::vector<std::vector<float>>,
                  std::vector<std::vector<float>>,
                  std::vector<std::vector<int>>>
        LoadDataset(const std::string& dataset) {
            // 从文件加载标准数据集
            return {};
        }

        std::unique_ptr<VectorIndex> BuildIndex(
            const std::string& algorithm,
            const std::vector<std::vector<float>>& vectors) {
            return nullptr;
        }
    };

}
```

### 3.2 SPTAG性能调优

```cpp
namespace SPTAG {
namespace Tuning {

    // SPTAG性能调优
    class SPTAGTuner {
    public:
        struct TuningConfig {
            // KDT参数
            int KDT叶子大小;

            // BKT参数
            int BKT分裂阈值;

            // 搜索参数
            int KNN邻居数;
            int 搜索线程数;

            // 量化
            std::string 量化方法;
        };

        // 参数搜索
        TuningConfig OptimizeParameters(const std::vector<std::vector<float>>& vectors,
                                       const std::vector<std::vector<float>>& queries) {
            TuningConfig best_config;
            float best_score = 0.0f;

            // 网格搜索
            for (int leaf_size : {16, 32, 64, 128}) {
                for (int knn : {16, 32, 64, 128}) {
                    TuningConfig config;
                    config.KDT叶子大小 = leaf_size;
                    config.KNN邻居数 = knn;

                    // 训练索引
                    auto index = TrainIndex(vectors, config);

                    // 评估
                    float score = Evaluate(index, queries);
                    if (score > best_score) {
                        best_score = score;
                        best_config = config;
                    }
                }
            }

            return best_config;
        }

    private:
        float Evaluate(std::unique_ptr<VectorIndex>& index,
                      const std::vector<std::vector<float>>& queries) {
            // 评估函数: 综合召回率和延迟
            // score = Recall / sqrt(Latency)

            float total_latency = 0.0f;
            float total_recall = 0.0f;

            for (const auto& query : queries) {
                auto start = std::chrono::high_resolution_clock::now();
                auto results = index->SearchIndex(query, 10);
                auto end = std::chrono::high_resolution_clock::now();

                float latency =
                    std::chrono::duration<float, std::milli>(end - start).count();
                total_latency += latency;
                // 计算recall (需要ground truth)
            }

            float avg_latency = total_latency / queries.size();
            float avg_recall = total_recall / queries.size();

            return avg_recall / std::sqrt(avg_latency);
        }

        std::unique_ptr<VectorIndex> TrainIndex(
            const std::vector<std::vector<float>>& vectors,
            const TuningConfig& config) {
            return nullptr;
        }
    };

}
}
```

## 四、选型决策框架

### 4.1 决策树

```cpp
namespace Decision {

    // 向量数据库选型决策
    class VectorDBSelector {
    public:
        struct Requirements {
            // 数据规模
            size_t vector_count;
            size_t vector_dim;

            // QPS要求
            float queries_per_second;

            // 延迟要求
            float max_latency_ms;

            // 功能需求
            bool need_real_time_update;
            bool need_filtering;
            bool need_distributed;
            bool need_hybrid_search;

            // 运维能力
            bool has_devops_team;
            bool prefer_managed_service;

            // 预算
            float monthly_budget;
        };

        std::string SelectDatabase(const Requirements& req) {
            // 决策树

            // 1. 快速原型/小规模 (<1M向量)
            if (req.vector_count < 1000000) {
                if (req.prefer_managed_service) {
                    return "Pinecone";  // 托管，易用
                }
                else {
                    return "Faiss";     // 高性能，单机
                }
            }

            // 2. 中等规模 (1M-100M向量)
            if (req.vector_count < 100000000) {
                if (req.need_distributed) {
                    return "Milvus";    // 分布式
                }
                else if (req.need_filtering) {
                    return "Qdrant";    // 强过滤
                }
                else {
                    return "SPTAG";     // 高性能
                }
            }

            // 3. 大规模 (>100M向量)
            if (req.vector_count >= 100000000) {
                if (req.need_real_time_update && req.need_filtering) {
                    return "Milvus";    // 完整功能
                }
                else if (!req.need_real_time_update) {
                    return "Faiss + Sharding";  // 分片+高性能
                }
                else {
                    return "Milvus";
                }
            }

            // 4. 特殊需求
            if (req.need_hybrid_search && req.prefer_managed_service) {
                return "Pinecone";
            }

            // 5. 语义搜索 (自动向量化)
            if (req.prefer_managed_service) {
                return "Weaviate Cloud";
            }

            // 默认: SPTAG (性能好，开源)
            return "SPTAG";
        }
    };

}
```

### 4.2 成本对比

```cpp
namespace CostComparison {

    // 成本对比分析
    class CostCalculator {
    public:
        struct CostEstimate {
            float monthly_cost;
            float cost_per_million_queries;
            float setup_time_days;
            float maintenance_overhead;
        };

        CostEstimate CalculateCost(const std::string& db_type,
                                  size_t vector_count,
                                  float qps) {
            CostEstimate estimate;

            if (db_type == "Faiss") {
                // 开源免费，但需要服务器
                // 假设使用AWS m5.2xlarge (8 vCPU, 32GB RAM)
                float instance_cost = 0.384f * 24 * 30;  // $276/月

                estimate.monthly_cost = instance_cost;
                estimate.cost_per_million_queries =
                    instance_cost / (qps * 3600 * 24 * 30) * 1000000;
                estimate.setup_time_days = 2;  // 需要自己搭建
                estimate.maintenance_overhead = 0.2f;  // 20%维护时间
            }
            else if (db_type == "Pinecone") {
                // Pod成本: $70-200/pod/月
                // 假设需要2个p1.x1 pod
                float pod_cost = 70 * 2;  // $140/月

                estimate.monthly_cost = pod_cost;
                estimate.cost_per_million_queries =
                    pod_cost / (qps * 3600 * 24 * 30) * 1000000;
                estimate.setup_time_days = 0.1f;  // 2小时
                estimate.maintenance_overhead = 0.0f;  // 零维护
            }
            else if (db_type == "Milvus") {
                // 需要多个组件 (协调节点、工作节点、存储)
                float infrastructure_cost = 500;  // $500/月 (估算)

                estimate.monthly_cost = infrastructure_cost;
                estimate.cost_per_million_queries =
                    infrastructure_cost / (qps * 3600 * 24 * 30) * 1000000;
                estimate.setup_time_days = 5;  // 复杂部署
                estimate.maintenance_overhead = 0.3f;  // 30%维护时间
            }
            else if (db_type == "SPTAG") {
                // 开源免费，类似Faiss
                float instance_cost = 0.384f * 24 * 30;

                estimate.monthly_cost = instance_cost;
                estimate.cost_per_million_queries =
                    instance_cost / (qps * 3600 * 24 * 30) * 1000000;
                estimate.setup_time_days = 1;  // 相对简单
                estimate.maintenance_overhead = 0.15f;
            }

            return estimate;
        }

        // 总拥有成本 (TCO)
        float CalculateTCO(const std::string& db_type,
                          size_t vector_count,
                          float qps,
                          int months = 12) {
            auto estimate = CalculateCost(db_type, vector_count, qps);

            // TCO = 月成本 * 月数 + 初始设置成本 + 维护成本
            float setup_cost = estimate.setup_time_days * 500;  // $500/天
            float maintenance_cost =
                estimate.monthly_cost * estimate.maintenance_overhead * months;

            float tco = estimate.monthly_cost * months + setup_cost + maintenance_cost;

            return tco;
        }
    };

}
```

## 五、迁移指南

### 5.1 从Faiss迁移到SPTAG

```cpp
namespace Migration {

    // Faiss → SPTAG迁移
    class FaissToSPTAG {
    public:
        void Migrate() {
            // 1. 导出Faiss索引
            auto faiss_index = LoadFaissIndex("faiss_index.bin");
            auto vectors = ExportVectors(faiss_index);

            // 2. 创建SPTAG索引
            SPTAG::VectorIndexPtr sptag_index =
                SPTAG::VectorIndex::CreateInstance(
                    SPTAG::IndexAlgoType::KDT,
                    SPTAG::VectorValueType::Float,
                    vectors[0].size());

            // 3. 配置参数
            sptag_index->SetParameter("KDTLeafSize", "32");
            sptag_index->SetParameter("KNN", "32");

            // 4. 添加向量
            for (size_t i = 0; i < vectors.size(); i++) {
                sptag_index->AddVector(vectors[i].data(), i);
            }

            // 5. 构建索引
            sptag_index->BuildIndex();

            // 6. 保存索引
            sptag_index->SaveIndex("sptag_index");

            // 迁移完成！
        }
    };

}
```

### 5.2 从Pinecone迁移到自托管

```cpp
namespace Migration {

    // Pinecone → 自托管迁移
    class PineconeToSelfHosted {
    public:
        void ExportFromPinecone() {
            // 1. 获取所有向量
            // Pinecone API不支持批量导出，需要分批获取
            int batch_size = 1000;
            std::vector<Vector> all_vectors;

            for (int offset = 0; ; offset += batch_size) {
                auto batch = FetchVectorsFromPinecone(batch_size, offset);
                if (batch.empty()) break;

                all_vectors.insert(all_vectors.end(), batch.begin(), batch.end());
            }

            // 2. 导出元数据
            ExportMetadata(all_vectors, "pinecone_export.json");

            // 3. 重建索引
            RebuildIndex(all_vectors);
        }

    private:
        std::vector<Vector> FetchVectorsFromPinecone(int limit, int offset) {
            // 调用Pinecone API
            // GET /vectors/fetch?ids=...
            return {};
        }

        void RebuildIndex(const std::vector<Vector>& vectors) {
            // 选择自托管方案 (Milvus/Qdrant/SPTAG)
            // 重新构建索引
        }
    };

}
```

## 六、课程总结

### 关键要点

1. **向量数据库分类**: 开源库、托管服务、分布式系统
2. **主流方案**:
   - Faiss: 高性能库，无分布式
   - SPTAG: 微软出品，高性能
   - Milvus: 分布式，云原生
   - Pinecone: 托管服务，零运维
   - Weaviate: 语义搜索，自动编码
   - Qdrant: 高性能，强过滤
3. **性能评测**: ANN-Benchmarks标准
4. **选型决策**: 基于规模、需求、预算
5. **迁移**: 导出数据，重建索引

### 选型指南

| 场景 | 推荐方案 | 理由 |
|------|----------|------|
| 快速原型 | Pinecone | 托管，易用 |
| 单机高性能 | Faiss/SPTAG | 极致性能 |
| 分布式大规模 | Milvus | 可扩展 |
| 语义搜索 | Weaviate | 自动编码 |
| 复杂过滤 | Qdrant | 过滤器优化 |
| 边缘部署 | Qdrant/SPTAG | 轻量级 |

### 扩展资源

- [ANN-Benchmarks](https://github.com/erikbern/ann-benchmarks/)
- [Vector Database Comparison](https://weaviate.io/blog/what-is-a-vector-database)
- [SPTAG GitHub](https://github.com/microsoft/SPTAG)

---

**课程提醒**: 没有最好的向量数据库，只有最适合的。选型时要综合考虑：性能、成本、功能、团队能力、未来扩展性。建议先用开源方案验证，再考虑托管服务或自建分布式。

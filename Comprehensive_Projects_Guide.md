# 综合项目实战指南

## 项目概述

本文档提供从入门到架构师级别的综合实战项目,每个项目都是完整的端到端练习,涵盖需求分析、设计、实现、测试、部署全流程。

---

## 项目级别分类

### Level 1: 入门级项目 (2-4周)

#### 项目1: 向量相似度搜索引擎

**项目描述**:
构建一个简单的图像相似度搜索引擎,使用SPTAG查找相似图片。

**需求**:
1. 支持100万张图片的索引
2. 支持实时查询(100ms内返回Top-10)
3. 提供简单的Web界面
4. 支持图片上传和索引更新

**技术栈**:
- 后端: Python + SPTAG Python binding
- 前端: HTML + JavaScript
- 特征提取: ResNet50预训练模型
- 存储: 文件系统

**项目结构**:
```
image_search_project/
├── backend/
│   ├── feature_extractor.py   # 特征提取
│   ├── index_builder.py       # 索引构建
│   ├── search_server.py       # 搜索服务
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── search.js
│   └── style.css
├── data/
│   ├── images/                # 原始图片
│   └── index/                 # SPTAG索引
└── README.md
```

**实现要点**:
```python
# feature_extractor.py
import torch
import torchvision.models as models
from torchvision import transforms

class FeatureExtractor:
    def __init__(self):
        # 加载预训练ResNet50
        self.model = models.resnet50(pretrained=True)
        self.model.eval()

        # 使用倒数第二层作为特征
        self.feature_layer = self.model.avgpool

        # 图像预处理
        self.preprocess = transforms.Compose([
            transforms.Resize(256),
            transforms.CenterCrop(224),
            transforms.ToTensor(),
            transforms.Normalize(
                mean=[0.485, 0.456, 0.406],
                std=[0.229, 0.224, 0.225]
            )
        ])

    def extract(self, image_path):
        from PIL import Image

        image = Image.open(image_path).convert('RGB')
        input_tensor = self.preprocess(image)
        input_batch = input_tensor.unsqueeze(0)

        with torch.no_grad():
            features = self.model(input_batch)

        # 展平为向量
        feature_vector = features.flatten().numpy()
        return feature_vector

# index_builder.py
import numpy as np
from SPTAG import VectorIndex, IndexAlgoType, VectorValueType

class IndexBuilder:
    def __init__(self, dim=2048):
        # 初始化SPTAG索引
        self.index = VectorIndex.CreateIndex(
            IndexAlgoType.BKT,
            VectorValueType.Float,
            dim
        )

        # 配置参数
        self.index.SetParameter("NumberOfThreads", "16")
        self.index.SetParameter("MaxCheck", "1024")

    def build(self, image_dir):
        import os
        from feature_extractor import FeatureExtractor

        extractor = FeatureExtractor()

        # 收集所有图片特征
        features = []
        image_ids = []

        for filename in os.listdir(image_dir):
            if not filename.endswith(('.jpg', '.png')):
                continue

            image_path = os.path.join(image_dir, filename)
            feature = extractor.extract(image_path)

            features.append(feature)
            image_ids.append(filename)

        # 构建索引
        import array
        feature_data = array.array('f')
        for f in features:
            feature_data.extend(f)

        from SPTAG import VectorSet
        vector_set = VectorSet.VectorSetFloat(
            len(features),
            len(features[0]),
            feature_data
        )

        self.index.BuildIndex(vector_set, None, True)

        # 保存索引
        self.index.SaveIndex("data/image_index")

        # 保存图片ID映射
        with open("data/image_ids.txt", "w") as f:
            for img_id in image_ids:
                f.write(f"{img_id}\n")

# search_server.py
from flask import Flask, request, jsonify
from SPTAG import VectorIndex
import numpy as np

app = Flask(__name__)

# 加载索引
index = VectorIndex.LoadIndex("data/image_index")

# 加载图片ID映射
with open("data/image_ids.txt", "r") as f:
    image_ids = [line.strip() for line in f]

extractor = FeatureExtractor()

@app.route('/search', methods=['POST'])
def search():
    # 获取上传的图片
    file = request.files['image']
    file.save('/tmp/query_image.jpg')

    # 提取特征
    query_feature = extractor.extract('/tmp/query_image.jpg')

    # 搜索
    results = index.SearchIndex(query_feature, 10)

    # 格式化结果
    response = []
    for result in results:
        response.append({
            'image_id': image_ids[result.VecId],
            'distance': result.Dist
        })

    return jsonify(response)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
```

**评分标准**:
- 功能完整性 (40分): 所有需求是否实现
- 代码质量 (20分): 代码风格、注释、结构
- 性能 (20分): 是否达到性能要求
- 文档 (10分): README、使用说明
- 创新性 (10分): 额外功能和优化

---

### Level 2: 中级项目 (4-8周)

#### 项目2: 高性能向量搜索服务

**项目描述**:
构建生产级向量搜索服务,支持高并发、低延迟、高可用。

**需求**:
1. 支持10亿128维向量
2. QPS: 10K, P99延迟: <50ms
3. 支持增量更新(插入/删除)
4. 99.9%可用性
5. 完善的监控和告警

**技术栈**:
- 语言: C++ (性能关键路径)
- API: gRPC
- 存储: SPTAG SPANN (内存+SSD)
- 部署: Docker + Kubernetes
- 监控: Prometheus + Grafana

**架构设计**:
```
                    ┌─────────────┐
                    │   Load Balancer │
                    └──────┬──────┘
                           │
            ┌──────────────┼──────────────┐
            │              │              │
      ┌─────▼─────┐ ┌─────▼─────┐ ┌─────▼─────┐
      │  Instance 1│ │ Instance 2│ │ Instance 3│
      └─────┬─────┘ └─────┬─────┘ └─────┬─────┘
            │              │              │
            └──────────────┼──────────────┘
                           │
                    ┌──────▼──────┐
                    │  Shared Storage │
                    │  (NFS/SSD)   │
                    └──────────────┘
```

**核心实现**:

```cpp
// search_service.h
#pragma once
#include <SPTAG/SPTAG.h>
#include <grpcpp/grpcpp.h>
#include "search.grpc.pb.h"

class SearchServiceImpl final : public search::Search::Service {
public:
    SearchServiceImpl(const std::string& index_path);

    grpc::Status Search(
        grpc::ServerContext* context,
        const search::SearchRequest* request,
        search::SearchResponse* response) override;

    grpc::Status Insert(
        grpc::ServerContext* context,
        const search::InsertRequest* request,
        search::InsertResponse* response) override;

    grpc::Status Delete(
        grpc::ServerContext* context,
        const search::DeleteRequest* request,
        search::DeleteResponse* response) override;

private:
    std::unique_ptr<SPTAG::VectorIndex> index_;
    std::shared_mutex index_mutex_;  // 读写锁

    // 性能监控
    std::shared_ptr<MetricsCollector> metrics_;
};

// search_service.cpp
#include "search_service.h"
#include <chrono>

SearchServiceImpl::SearchServiceImpl(const std::string& index_path) {
    // 加载索引
    index_ = SPTAG::VectorIndex::LoadIndex(index_path);
    if (!index_) {
        throw std::runtime_error("Failed to load index");
    }

    // 初始化监控
    metrics_ = std::make_shared<MetricsCollector>();
}

grpc::Status SearchServiceImpl::Search(
    grpc::ServerContext* context,
    const search::SearchRequest* request,
    search::SearchResponse* response) {

    auto start = std::chrono::high_resolution_clock::now();

    try {
        // 读取锁
        std::shared_lock<std::shared_mutex> lock(index_mutex_);

        // 提取查询向量
        const auto& query_proto = request->query();
        std::vector<float> query(query_proto.values().begin(),
                               query_proto.values().end());

        // 执行搜索
        size_t k = request->top_k();
        auto results = index_->SearchIndex(query.data(), k);

        // 填充响应
        for (const auto& result : results) {
            auto* result_proto = response->add_results();
            result_proto->set_vector_id(result.VecId);
            result_proto->set_distance(result.Dist);
        }

        // 记录指标
        auto end = std::chrono::high_resolution_clock::now();
        double latency_ms = std::chrono::duration<double, std::milli>(
            end - start).count();

        metrics_->RecordSearch(latency_ms, results.size());

        return grpc::Status::OK;

    } catch (const std::exception& e) {
        metrics_->RecordError();
        return grpc::Status(grpc::StatusCode::INTERNAL, e.what());
    }
}

grpc::Status SearchServiceImpl::Insert(
    grpc::ServerContext* context,
    const search::InsertRequest* request,
    search::InsertResponse* response) {

    try {
        // 写锁
        std::unique_lock<std::shared_mutex> lock(index_mutex_);

        // 提取向量和元数据
        const auto& vector_proto = request->vector();
        std::vector<float> vector(vector_proto.values().begin(),
                                 vector_proto.values().end());

        uint64_t vector_id = request->vector_id();

        // 插入到索引
        auto vector_set = SPTAG::VectorSet::CreateInstance(
            SPTAG::VectorValueType::Float,
            index_->GetFeatureDim(),
            1,
            SPTAG::BasicType::NONE,
            nullptr
        );

        std::copy(vector.begin(), vector.end(),
                 reinterpret_cast<float*>(vector_set->GetData(0)));

        SPTAG::ErrorCode ret = index_->AddIndex(vector_set, nullptr);

        if (ret == SPTAG::ErrorCode::Success) {
            metrics_->RecordInsert();
            return grpc::Status::OK;
        } else {
            metrics_->RecordError();
            return grpc::Status(grpc::StatusCode::INTERNAL,
                              "Insert failed");
        }

    } catch (const std::exception& e) {
        metrics_->RecordError();
        return grpc::Status(grpc::StatusCode::INTERNAL, e.what());
    }
}

// metrics_collector.h
#pragma once
#include <prometheus/registry.h>
#include <prometheus/gauge.h>
#include <prometheus/histogram.h>
#include <prometheus/counter.h>

class MetricsCollector {
public:
    MetricsCollector() {
        // 创建metrics
        auto& registry = prometheus::Registry::DefaultRegistry();

        search_latency_ = prometheus::BuildHistogram()
            .Name("search_latency_seconds")
            .Help("Search latency in seconds")
            .Buckets({0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0})
            .Register(registry);

        search_count_ = prometheus::BuildCounter()
            .Name("search_count_total")
            .Help("Total number of searches")
            .Register(registry);

        insert_count_ = prometheus::BuildCounter()
            .Name("insert_count_total")
            .Help("Total number of insertions")
            .Register(registry);

        error_count_ = prometheus::BuildCounter()
            .Name("error_count_total")
            .Help("Total number of errors")
            .Register(registry);
    }

    void RecordSearch(double latency_ms, size_t result_count) {
        search_latency_->Observe(latency_ms / 1000.0);
        search_count_->Increment();
    }

    void RecordInsert() {
        insert_count_->Increment();
    }

    void RecordError() {
        error_count_->Increment();
    }

private:
    std::shared_ptr<prometheus::Histogram> search_latency_;
    std::shared_ptr<prometheus::Counter> search_count_;
    std::shared_ptr<prometheus::Counter> insert_count_;
    std::shared_ptr<prometheus::Counter> error_count_;
};

// main.cpp
#include <grpcpp/grpcpp.h>
#include "search_service.h"
#include <prometheus/exposer.h>

void RunServer(const std::string& index_path, int port) {
    // 创建服务
    SearchServiceImpl service(index_path);

    // 启动Prometheus exporter
    prometheus::Exposer exposer("9090");

    // gRPC服务器
    grpc::ServerBuilder builder;
    builder.AddListeningPort(
        std::string("0.0.0.0:") + std::to_string(port),
        grpc::InsecureServerCredentials());
    builder.RegisterService(&service);

    // 性能优化
    builder.SetMaxReceiveMessageSize(100 * 1024 * 1024);  // 100MB
    builder.SetMaxSendMessageSize(100 * 1024 * 1024);
    builder.AddChannelArgument(GRPC_ARG_MAX_CONNECTION_IDLE_MS,
                              &std::chrono::minutes(5));

    auto server = builder.BuildAndStart();
    std::cout << "Server listening on " << port << std::endl;

    server->Wait();
}

int main(int argc, char** argv) {
    if (argc < 3) {
        std::cerr << "Usage: " << argv[0]
                 << " <index_path> <port>" << std::endl;
        return 1;
    }

    RunServer(argv[1], std::stoi(argv[2]));
    return 0;
}
```

**部署配置**:

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sptag-search
spec:
  replicas: 3
  selector:
    matchLabels:
      app: sptag-search
  template:
    metadata:
      labels:
        app: sptag-search
    spec:
      containers:
      - name: sptag-search
        image: sptag-search:latest
        ports:
        - containerPort: 50051
        - containerPort: 9090
        resources:
          requests:
            memory: "16Gi"
            cpu: "8"
          limits:
            memory: "32Gi"
            cpu: "16"
        volumeMounts:
        - name: index-storage
          mountPath: /data/index
        livenessProbe:
          exec:
            command:
            - /bin/grpc_health_probe
            - -addr=:50051
          initialDelaySeconds: 10
          periodSeconds: 60
        readinessProbe:
          exec:
            command:
            - /bin/grpc_health_probe
            - -addr=:50051
          initialDelaySeconds: 5
          periodSeconds: 5
      volumes:
      - name: index-storage
        persistentVolumeClaim:
          claimName: index-pvc
---
apiVersion: v1
kind: Service
metadata:
  name: sptag-search
spec:
  selector:
    app: sptag-search
  ports:
  - name: grpc
    port: 50051
    targetPort: 50051
  - name: metrics
    port: 9090
    targetPort: 9090
  type: LoadBalancer
```

**评分标准**:
- 架构设计 (25分): 合理性、可扩展性
- 实现质量 (25分): 代码质量、错误处理
- 性能指标 (25分): 是否达到性能要求
- 运维友好 (15分): 监控、日志、部署
- 文档 (10分): 设计文档、API文档

---

### Level 3: 高级项目 (8-12周)

#### 项目3: 分布式向量搜索引擎

**项目描述**:
构建PB级分布式向量搜索引擎,支持自动分片、弹性伸缩、故障恢复。

**需求**:
1. 支持100亿向量(10TB)
2. 水平扩展到100节点
3. 自动数据分片和再平衡
4. 节点故障自动恢复
5. 在线索引更新

**技术挑战**:
- 数据分片策略
- 分布式聚合
- 一致性保证
- 故障检测与恢复
- 性能监控与调优

**关键实现点**:

```cpp
// 分片管理器
class ShardManager {
public:
    struct ShardInfo {
        std::string shard_id;
        std::vector<std::string> node_addresses;
        std::string primary_node;
        std::vector<std::string> replica_nodes;
        ShardState state;
    };

    void Initialize(const ClusterConfig& config) {
        // 1. 创建初始分片
        CreateInitialShards(config.num_shards);

        // 2. 分配分片到节点
        AssignShardsToNodes(config.nodes);

        // 3. 启动监控
        StartMonitoring();
    }

    void Rebalance() {
        // 1. 分析当前负载分布
        auto shard_loads = AnalyzeLoad();

        // 2. 识别热点分片
        auto hot_shards = IdentifyHotShards(shard_loads);

        // 3. 迁移热点分片
        for (const auto& shard_id : hot_shards) {
            MigrateShard(shard_id);
        }
    }

    void HandleNodeFailure(const std::string& node_addr) {
        // 1. 识别该节点上的分片
        auto affected_shards = GetShardsOnNode(node_addr);

        // 2. 提升副本为主
        for (const auto& shard_id : affected_shards) {
            PromoteReplica(shard_id);
        }

        // 3. 在其他节点创建新副本
        for (const auto& shard_id : affected_shards) {
            CreateReplica(shard_id);
        }
    }

private:
    void MigrateShard(const std::string& shard_id) {
        // 1. 选择目标节点
        std::string target_node = SelectTargetNode(shard_id);

        // 2. 复制数据
        CopyShardData(shard_id, target_node);

        // 3. 更新路由表
        UpdateRoutingTable(shard_id, target_node);

        // 4. 切换流量
        SwitchTraffic(shard_id, target_node);

        // 5. 清理旧数据
        CleanupOldShard(shard_id);
    }
};

// 分布式聚合器
class DistributedAggregator {
public:
    std::vector<Result> Search(const float* query, size_t k) {
        // 1. 确定需要搜索的分片
        auto target_shards = SelectTargetShards(query);

        // 2. 并行搜索所有分片
        std::vector<std::future<std::vector<Result>>> futures;

        for (const auto& shard_id : target_shards) {
            futures.push_back(thread_pool_.submit([this, shard_id, query, k]() {
                return SearchShard(shard_id, query, k);
            }));
        }

        // 3. 聚合结果
        std::vector<Result> all_results;
        for (auto& f : futures) {
            auto results = f.get();
            all_results.insert(all_results.end(),
                             results.begin(), results.end());
        }

        // 4. 全局Top-K
        std::partial_sort(all_results.begin(),
                        all_results.begin() + k,
                        all_results.end());
        all_results.resize(k);

        return all_results;
    }

private:
    std::vector<std::string> SelectTargetShards(const float* query) {
        // 根据分片策略选择目标分片
        // 如果是哈希分片,选择所有分片
        // 如果是空间分片,选择最近的几个分片
    }

    std::vector<Result> SearchShard(
        const std::string& shard_id,
        const float* query,
        size_t k) {

        // RPC调用到分片
        // ...
    }
};
```

**评分标准**:
- 系统设计 (30分): 架构合理性
- 工程实现 (30分): 代码质量、完整性
- 性能优化 (20分): 性能指标
- 可靠性 (10分): 故障处理
- 创新性 (10分): 技术创新

---

### Level 4: 专家级项目 (12-24周)

#### 项目4: 生产级向量数据库

**项目描述**:
构建完整的向量数据库系统,包括查询语言、事务支持、多模态搜索、向量计算等。

**需求**:
1. 完整的SQL-like查询语言
2. ACID事务支持
3. 多模态数据(文本、图像、视频)
4. 实时流式更新
5. 云原生架构

**参考开源项目**:
- Milvus
- Weaviate
- Qdrant
- Pinecone

**核心模块**:

```
Vector Database Architecture
├── Query Engine
│   ├── Parser (SQL解析)
│   ├── Optimizer (查询优化)
│   └── Executor (执行引擎)
│
├── Storage Engine
│   ├── Vector Store (向量存储)
│   ├── Metadata Store (元数据)
│   └── WAL (Write-Ahead Log)
│
├── Index Engine
│   ├── HNSW Index
│   ├── IVF Index
│   └── DiskANN Index
│
├── Compute Engine
│   ├── CPU Compute
│   ├── GPU Compute
│   └── Distributed Compute
│
├── Cluster Manager
│   ├── Shard Manager
│   ├── Replica Manager
│   └── Rebalance Controller
│
└── API Layer
    ├── HTTP API
    ├── gRPC API
    └── SDK (Python/Java/Go)
```

**评分标准**:
- 系统完整性 (30分)
- 技术深度 (30分)
- 工程质量 (20分)
- 文档质量 (10分)
- 社区价值 (10分)

---

## 项目提交规范

### 项目结构

```
project_name/
├── README.md                 # 项目说明
├── DESIGN.md                 # 设计文档
├── API.md                    # API文档
├── src/                      # 源代码
│   ├── core/                 # 核心代码
│   ├── api/                  # API层
│   └── utils/                # 工具函数
├── tests/                    # 测试
│   ├── unit/                 # 单元测试
│   └── integration/          # 集成测试
├── benchmarks/               # 性能测试
├── docs/                     # 文档
├── deployment/               # 部署配置
│   ├── Dockerfile
│   ├── k8s/
│   └── helm/
├── scripts/                  # 脚本
│   ├── build.sh
│   └── deploy.sh
└── requirements.txt          # Python依赖
```

### README模板

```markdown
# 项目名称

## 简介
(一两句话描述项目)

## 功能特性
- ✅ 功能1
- ✅ 功能2
- ✅ 功能3

## 技术栈
- 语言: C++17 / Python 3.9
- 框架: SPTAG, gRPC, Flask
- 存储: RocksDB
- 部署: Docker, Kubernetes

## 快速开始

### 安装
\`\`\`bash
git clone https://github.com/xxx/project.git
cd project
./scripts/build.sh
\`\`\`

### 运行
\`\`\`bash
./scripts/deploy.sh
\`\`\`

## 性能
- QPS: xxx
- P99延迟: xxxms
- 内存占用: xxxGB

## 架构
(架构图)

## 贡献者
- @xxx

## 许可证
MIT
```

---

## 项目评审流程

### 提交流程

1. **项目立项**: 提交项目计划书
2. **中期评审**: 进度检查和技术指导
3. **最终评审**: 完整的项目评审

### 评审标准

```markdown
## 评审检查清单

### 功能完整性 (30%)
- [ ] 所有需求功能已实现
- [ ] 功能经过充分测试
- [ ] 边界情况得到处理

### 技术深度 (30%)
- [ ] 正确使用SPTAG高级特性
- [ ] 性能优化到位
- [ ] 代码质量高

### 工程质量 (20%)
- [ ] 代码结构清晰
- [ ] 充分的单元测试
- [ ] 完整的错误处理

### 文档质量 (10%)
- [ ] README完整
- [ ] API文档齐全
- [ ] 设计文档清晰

### 创新性 (10%)
- [ ] 有技术创新点
- [ ] 有独特的设计思路
- [ ] 超出基本要求
```

### 评审反馈

```markdown
# 项目评审报告

## 基本信息
- 项目名称: xxx
- 提交者: xxx
- 提交日期: xxx
- 项目级别: Level x

## 评审结果
- 总分: xx/100
- 等级: 优秀/良好/及格/不及格

## 详细评分
- 功能完整性: xx/30
- 技术深度: xx/30
- 工程质量: xx/20
- 文档质量: xx/10
- 创新性: xx/10

## 优点
1. ...
2. ...
3. ...

## 改进建议
1. ...
2. ...
3. ...

## 评审结论
[通过/需修改/不通过]

## 下一步行动
1. ...
2. ...
```

---

**教师寄语**: 项目实战是检验学习成果的最佳方式。通过完成完整的项目,你不仅能巩固所学知识,还能获得宝贵的工程经验。记住:**好的项目是设计出来的,更是不断迭代优化出来的**!

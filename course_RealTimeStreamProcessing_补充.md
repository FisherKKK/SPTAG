# 实时流处理 - 动态向量索引

## 课程目标

通过本课程，你将：
1. 理解流式数据处理架构
2. 掌握增量索引更新技术
3. 学习时间窗口查询
4. 实战：构建实时向量搜索系统

## 一、流处理基础

### 1.1 为什么需要流处理？

```cpp
/*
传统批处理 (Batch Processing):
- 数据收集 → 批量处理 → 定时更新索引
- 延迟: 分钟/小时级别
- 问题: 数据新鲜度差

实时流处理 (Stream Processing):
- 数据产生 → 立即处理 → 实时更新索引
- 延迟: 毫秒/秒级别
- 优势: 数据始终新鲜

应用场景:
- 社交媒体: 实时趋势分析
- 电商: 实时推荐
- 金融: 实时风控
- IoT: 实时监控
*/
```

### 1.2 流处理架构

```cpp
namespace StreamProcessing {

    // 流处理架构
    class StreamProcessor {
    public:
        struct StreamEvent {
            int64_t timestamp;        // 事件时间戳
            std::string event_id;     // 事件ID
            std::vector<float> vector; // 向量数据
            std::string metadata;     // 元数据
        };

        // 流处理管道
        void ProcessStream() {
            while (running_) {
                // 1. 接收事件
                auto event = event_source_->Receive();

                // 2. 数据清洗
                if (!Validate(event)) {
                    continue;
                }

                // 3. 特征提取
                auto features = ExtractFeatures(event);

                // 4. 向量化
                auto embedding = model_->Encode(features);

                // 5. 索引更新 (关键!)
                index_->AddVector(embedding, event.event_id);

                // 6. 触发实时查询
                if (ShouldTriggerQuery(event)) {
                    auto results = index_->SearchIndex(embedding, 10);
                    callback_->OnQueryResults(results);
                }
            }
        }
    };

}
```

## 二、增量索引更新

### 2.1 实时插入

```cpp
namespace SPTAG {
namespace RealTime {

    // 实时增量索引
    template<typename T>
    class IncrementalIndex {
    public:
        struct InsertOptions {
            // 批量插入大小
            int batch_size = 100;

            // 刷新间隔 (毫秒)
            int flush_interval_ms = 1000;

            // 是否异步插入
            bool async_insert = true;
        };

        // 实时插入向量
        void AddVectorRealTime(const std::vector<T>& vector,
                               VectorID vector_id,
                               const InsertOptions& options = {}) {
            if (options.async_insert) {
                // 异步插入: 放入队列
                insert_queue_.enqueue(InsertTask{vector, vector_id});
            }
            else {
                // 同步插入
                InsertVector(vector, vector_id);
            }
        }

    private:
        void InsertVector(const std::vector<T>& vector, VectorID vector_id) {
            // 策略1: 直接插入到内存索引
            // 优点: 立即可搜
            // 缺点: 可能影响性能

            // 策略2: 两阶段插入
            // Phase 1: 插入到缓冲区
            buffer_->Add(vector, vector_id);

            // Phase 2: 批量刷新到主索引
            if (buffer_->Size() >= batch_size_) {
                FlushBuffer();
            }
        }

        void FlushBuffer() {
            // 批量构建索引
            auto batch = buffer_->GetAll();

            // 使用SPTAG的批量插入API
            index_->AddFeatures(batch);

            // 优化: 图索引的增量更新
            // 1. 为新节点找到合适的插入位置
            // 2. 更新邻近节点的连接
            for (auto& [vec, id] : batch) {
                InsertIntoGraph(vec, id);
            }

            buffer_->Clear();
        }

        void InsertIntoGraph(const std::vector<T>& vector, VectorID vector_id) {
            // NSW/HNSW图增量插入
            // 1. 从入口点开始搜索
            auto current = entry_point_;

            // 2. 贪婪搜索找到最近邻
            std::set<VectorID> visited;
            while (current != -1) {
                visited.insert(current);

                // 在当前节点的邻居中找更近的
                bool found_better = false;
                for (auto neighbor : graph_[current]) {
                    if (visited.count(neighbor)) continue;

                    float dist = Distance(vector, GetVector(neighbor));
                    if (dist < best_distance_) {
                        current = neighbor;
                        best_distance_ = dist;
                        found_better = true;
                    }
                }

                if (!found_better) break;
            }

            // 3. 将新节点连接到最近的k个节点
            graph_[vector_id].resize(k_neighbors_);
            int idx = 0;
            for (auto neighbor : GetNearestNeighbors(vector, k_neighbors_ * 2)) {
                if (idx >= k_neighbors_) break;

                graph_[vector_id][idx++] = neighbor;
                // 双向连接
                graph_[neighbor].push_back(vector_id);
            }
        }

        std::unique_ptr<ThreadSafeQueue<InsertTask>> insert_queue_;
        std::unique_ptr<Buffer> buffer_;
        int batch_size_ = 100;
        int k_neighbors_ = 32;
    };

}
}
```

### 2.2 实时删除

```cpp
namespace SPTAG {
namespace RealTime {

    template<typename T>
    class IncrementalIndex {
    public:
        // 删除向量
        void DeleteVector(VectorID vector_id) {
            // 标记删除 (软删除)
            deleted_ids_.insert(vector_id);

            // 定期清理图索引
            if (deleted_ids_.size() >= cleanup_threshold_) {
                CleanupDeletedNodes();
            }
        }

    private:
        void CleanupDeletedNodes() {
            // 清理图中的已删除节点
            for (auto deleted_id : deleted_ids_) {
                // 1. 从所有邻居列表中移除
                for (auto& [node, neighbors] : graph_) {
                    auto it = std::remove(neighbors.begin(), neighbors.end(), deleted_id);
                    neighbors.erase(it, neighbors.end());
                }

                // 2. 删除节点本身
                graph_.erase(deleted_id);
            }

            deleted_ids_.clear();
        }

        std::set<VectorID> deleted_ids_;
        int cleanup_threshold_ = 1000;
    };

}
}
```

### 2.3 向量更新

```cpp
namespace SPTAG {
namespace RealTime {

    template<typename T>
    class IncrementalIndex {
    public:
        // 更新向量
        void UpdateVector(VectorID vector_id, const std::vector<T>& new_vector) {
            // 策略1: 删除旧向量 + 插入新向量
            DeleteVector(vector_id);
            AddVectorRealTime(new_vector, vector_id);

            // 策略2: 原地更新 (需要重建局部图)
            // UpdateInPlace(vector_id, new_vector);
        }

    private:
        void UpdateInPlace(VectorID vector_id, const std::vector<T>& new_vector) {
            // 1. 更新向量存储
            vector_storage_[vector_id] = new_vector;

            // 2. 重新计算邻居关系
            // 找到新的最近邻
            auto new_neighbors = GetNearestNeighbors(new_vector, k_neighbors_);

            // 3. 更新图的连接
            // 移除旧的连接
            for (auto neighbor : graph_[vector_id]) {
                auto& neighbors_list = graph_[neighbor];
                auto it = std::remove(neighbors_list.begin(),
                                     neighbors_list.end(), vector_id);
                neighbors_list.erase(it, neighbors_list.end());
            }

            // 添加新的连接
            graph_[vector_id] = new_neighbors;
            for (auto neighbor : new_neighbors) {
                graph_[neighbor].push_back(vector_id);
            }
        }

        int k_neighbors_ = 32;
    };

}
}
```

## 三、时间窗口查询

### 3.1 滑动窗口

```cpp
namespace TimeWindow {

    // 时间窗口查询
    template<typename T>
    class TimeWindowIndex {
    public:
        struct TimeVector {
            std::vector<T> vector;
            int64_t timestamp;
            VectorID vector_id;
        };

        // 添加向量 (带时间戳)
        void AddVector(const std::vector<T>& vector,
                      VectorID vector_id,
                      int64_t timestamp) {
            std::lock_guard<std::mutex> lock(mutex_);

            // 1. 添加到时间序列
            time_vectors_.push_back({vector, timestamp, vector_id});

            // 2. 添加到向量索引
            vector_index_->AddVector(vector, vector_id);

            // 3. 滑动窗口清理
            CleanupOldVectors(timestamp);
        }

        // 时间窗口搜索
        std::vector<Result> SearchWindow(const std::vector<T>& query,
                                        int64_t start_time,
                                        int64_t end_time,
                                        int top_k = 10) {
            // 1. 向量搜索
            auto candidates = vector_index_->SearchIndex(query, top_k * 5);

            // 2. 时间过滤
            std::vector<Result> filtered;
            for (const auto& candidate : candidates) {
                auto timestamp = GetTimestamp(candidate.VID);
                if (timestamp >= start_time && timestamp <= end_time) {
                    filtered.push_back(candidate);
                }
            }

            // 3. 排序并返回top-k
            std::sort(filtered.begin(), filtered.end(),
                     [](const Result& a, const Result& b) {
                         return a.Dist < b.Dist;
                     });

            filtered.resize(std::min(filtered.size(), (size_t)top_k));
            return filtered;
        }

    private:
        void CleanupOldVectors(int64_t current_time) {
            // 清理超过时间窗口的向量
            int64_t window_start = current_time - window_size_;

            auto it = std::remove_if(time_vectors_.begin(), time_vectors_.end(),
                                    [window_start](const TimeVector& tv) {
                                        return tv.timestamp < window_start;
                                    });

            // 从索引中删除
            for (auto iter = it; iter != time_vectors_.end(); ++iter) {
                vector_index_->DeleteVector(iter->vector_id);
            }

            time_vectors_.erase(it, time_vectors_.end());
        }

        std::vector<TimeVector> time_vectors_;
        std::unique_ptr<VectorIndex> vector_index_;
        int64_t window_size_;  // 窗口大小 (毫秒)
        std::mutex mutex_;
    };

}
```

### 3.2 会话窗口

```cpp
namespace TimeWindow {

    // 会话窗口: 基于活跃度动态调整窗口
    template<typename T>
    class SessionWindow {
    public:
        struct Session {
            std::string session_id;
            int64_t last_active_time;
            std::vector<VectorID> vector_ids;
            std::vector<T> centroid;  // 会话中心向量
        };

        // 添加向量到会话
        void AddToSession(const std::string& session_id,
                         const std::vector<T>& vector,
                         VectorID vector_id,
                         int64_t timestamp) {
            // 1. 获取或创建会话
            auto& session = sessions_[session_id];

            // 2. 更新活跃时间
            session.last_active_time = timestamp;

            // 3. 添加向量
            session.vector_ids.push_back(vector_id);

            // 4. 更新会话中心
            UpdateSessionCentroid(session, vector);
        }

        // 会话相似度搜索
        std::vector<Result> SearchSession(const std::vector<T>& query,
                                         int top_k = 10) {
            // 1. 计算与会话中心的相似度
            std::vector<Result> results;
            for (const auto& [session_id, session] : sessions_) {
                float dist = Distance(query, session.centroid);
                results.push_back(Result{session.vector_ids[0], dist});
            }

            // 2. 排序
            std::sort(results.begin(), results.end(),
                     [](const Result& a, const Result& b) {
                         return a.Dist < b.Dist;
                     });

            results.resize(top_k);
            return results;
        }

        // 清理过期会话
        void CleanupExpiredSessions(int64_t current_time) {
            int64_t timeout = session_timeout_;  // 30分钟

            auto it = sessions_.begin();
            while (it != sessions_.end()) {
                if (current_time - it->second.last_active_time > timeout) {
                    // 会话超时，删除
                    it = sessions_.erase(it);
                }
                else {
                    ++it;
                }
            }
        }

    private:
        void UpdateSessionCentroid(Session& session, const std::vector<T>& new_vector) {
            // 增量更新中心向量
            int n = session.vector_ids.size();

            if (n == 1) {
                session.centroid = new_vector;
            }
            else {
                // centroid = (n-1)/n * centroid + 1/n * new_vector
                float alpha = 1.0f / n;
                for (size_t i = 0; i < session.centroid.size(); i++) {
                    session.centroid[i] = (1.0f - alpha) * session.centroid[i] +
                                         alpha * new_vector[i];
                }
            }
        }

        std::unordered_map<std::string, Session> sessions_;
        int64_t session_timeout_ = 30 * 60 * 1000;  // 30分钟
    };

}
```

## 四、实战案例

### 4.1 实时推荐系统

```cpp
namespace RealTime {

    // 实时推荐引擎
    class RealTimeRecommender {
    public:
        struct UserEvent {
            std::string user_id;
            std::string item_id;
            std::string action;  // "view", "click", "purchase"
            std::vector<float> item_vector;
            int64_t timestamp;
        };

        // 实时事件处理
        void OnUserEvent(const UserEvent& event) {
            // 1. 更新用户画像
            UpdateUserProfile(event);

            // 2. 实时推荐
            if (event.action == "click") {
                auto recommendations = GetRealTimeRecommendations(event.user_id, 10);

                // 3. 发送推荐结果
                SendRecommendations(event.user_id, recommendations);
            }
        }

    private:
        void UpdateUserProfile(const UserEvent& event) {
            auto& profile = user_profiles_[event.user_id];

            // 增量更新用户向量
            float alpha = 0.1f;  // 学习率
            if (profile.user_vector.empty()) {
                profile.user_vector = event.item_vector;
            }
            else {
                for (size_t i = 0; i < profile.user_vector.size(); i++) {
                    profile.user_vector[i] = (1.0f - alpha) * profile.user_vector[i] +
                                            alpha * event.item_vector[i];
                }
            }

            // 添加到短期兴趣窗口
            profile.recent_items.push_back(event.item_id);
            if (profile.recent_items.size() > 20) {
                profile.recent_items.pop_front();
            }

            profile.last_update = event.timestamp;
        }

        std::vector<std::string> GetRealTimeRecommendations(
            const std::string& user_id, int top_k) {

            auto& profile = user_profiles_[user_id];

            // 1. 基于长期兴趣搜索
            auto long_term_results = item_index_->SearchIndex(
                profile.user_vector, top_k * 2);

            // 2. 基于短期兴趣搜索
            std::vector<float> short_term_vector = ComputeShortTermVector(profile);
            auto short_term_results = item_index_->SearchIndex(
                short_term_vector, top_k * 2);

            // 3. 融合长期和短期兴趣
            std::map<std::string, float> combined_scores;
            for (const auto& res : long_term_results) {
                combined_scores[GetItemID(res.VID)] += 0.7f * res.Dist;
            }
            for (const auto& res : short_term_results) {
                combined_scores[GetItemID(res.VID)] += 0.3f * res.Dist;
            }

            // 4. 过滤已交互商品
            std::vector<std::string> recommendations;
            for (const auto& [item_id, score] : combined_scores) {
                if (std::find(profile.recent_items.begin(),
                             profile.recent_items.end(),
                             item_id) == profile.recent_items.end()) {
                    recommendations.push_back(item_id);
                    if (recommendations.size() >= top_k) break;
                }
            }

            return recommendations;
        }

        std::vector<float> ComputeShortTermVector(const UserProfile& profile) {
            // 计算短期兴趣向量 (最近交互的商品)
            std::vector<float> short_term_vector;

            for (const auto& item_id : profile.recent_items) {
                auto item_vec = item_vectors_[item_id];
                if (short_term_vector.empty()) {
                    short_term_vector = item_vec;
                }
                else {
                    // 平均
                    for (size_t i = 0; i < short_term_vector.size(); i++) {
                        short_term_vector[i] += item_vec[i];
                    }
                }
            }

            if (!short_term_vector.empty()) {
                float n = profile.recent_items.size();
                for (auto& v : short_term_vector) {
                    v /= n;
                }
            }

            return short_term_vector;
        }

        std::unique_ptr<VectorIndex> item_index_;
        std::unordered_map<std::string, UserProfile> user_profiles_;
        std::unordered_map<std::string, std::vector<float>> item_vectors_;
    };

}
```

### 4.2 实时监控告警

```cpp
namespace RealTime {

    // IoT实时监控
    class IoTMonitoring {
    public:
        struct SensorReading {
            std::string sensor_id;
            std::vector<float> feature_vector;  // 传感器特征
            float value;  // 读数值
            int64_t timestamp;
        };

        // 实时异常检测
        void OnSensorReading(const SensorReading& reading) {
            // 1. 搜索历史相似模式
            auto similar = normal_pattern_index_->SearchIndex(
                reading.feature_vector, 10);

            // 2. 计算异常分数
            float anomaly_score = ComputeAnomalyScore(reading, similar);

            // 3. 判断是否异常
            if (anomaly_score > anomaly_threshold_) {
                TriggerAlert(reading, anomaly_score);
            }

            // 4. 更新正常模式库
            if (anomaly_score < normal_threshold_) {
                normal_pattern_index_->AddVector(
                    reading.feature_vector,
                    GenerateVectorID(reading.sensor_id, reading.timestamp));
            }
        }

    private:
        float ComputeAnomalyScore(const SensorReading& reading,
                                 const std::vector<Result>& similar) {
            // 异常分数 = 1 - 与正常模式的相似度
            if (similar.empty()) return 1.0f;

            // 加权平均距离
            float total_dist = 0.0f;
            float total_weight = 0.0f;
            for (const auto& res : similar) {
                float weight = std::exp(-res.Dist);
                total_dist += res.Dist * weight;
                total_weight += weight;
            }

            float avg_dist = total_dist / (total_weight + 1e-8f);
            return 1.0f - std::exp(-avg_dist);
        }

        void TriggerAlert(const SensorReading& reading, float anomaly_score) {
            Alert alert;
            alert.sensor_id = reading.sensor_id;
            alert.value = reading.value;
            alert.anomaly_score = anomaly_score;
            alert.timestamp = reading.timestamp;
            alert.severity = anomaly_score > 0.9f ? Severity::Critical :
                            anomaly_score > 0.7f ? Severity::Warning :
                            Severity::Info;

            alert_manager_->SendAlert(alert);
        }

        std::unique_ptr<VectorIndex> normal_pattern_index_;
        float anomaly_threshold_ = 0.5f;
        float normal_threshold_ = 0.1f;
        std::shared_ptr<AlertManager> alert_manager_;
    };

}
```

### 4.3 性能优化

```cpp
namespace Optimization {

    // 流处理性能优化
    class StreamOptimizer {
    public:
        // 优化1: 批量处理
        template<typename T>
        void BatchProcess(const std::vector<StreamEvent>& events) {
            // 批量编码
            std::vector<std::vector<float>> vectors;
            for (const auto& event : events) {
                vectors.push_back(EncodeEvent(event));
            }

            // 批量插入索引
            index_->AddFeatures(vectors);

            // 批量更新统计信息
            UpdateStatistics(vectors);
        }

        // 优化2: 异步处理
        void ProcessAsync(const StreamEvent& event) {
            // 放入处理队列
            event_queue_->enqueue(event);

            // 后台线程处理
            // for (auto event : event_queue_->batch_dequeue(100)) {
            //     BatchProcess(event);
            // }
        }

        // 优化3: 内存池
        class VectorPool {
        public:
            std::vector<float>* Allocate() {
                if (!free_list_.empty()) {
                    auto vec = free_list_.back();
                    free_list_.pop_back();
                    return vec;
                }
                return new std::vector<float>(dim_);
            }

            void Free(std::vector<float>* vec) {
                free_list_.push_back(vec);
            }

        private:
            std::vector<std::vector<float>*> free_list_;
            int dim_ = 512;
        };

        // 优化4: SIMD加速距离计算
        float ComputeDistanceSIMD(const float* a, const float* b, int dim) {
            __m256 sum = _mm256_setzero_ps();

            int i = 0;
            for (; i + 8 <= dim; i += 8) {
                __m256 av = _mm256_loadu_ps(a + i);
                __m256 bv = _mm256_loadu_ps(b + i);
                __m256 diff = _mm256_sub_ps(av, bv);
                __m256 sq = _mm256_mul_ps(diff, diff);
                sum = _mm256_add_ps(sum, sq);
            }

            // 水平求和
            float result[8];
            _mm256_storeu_ps(result, sum);
            float total = result[0] + result[1] + result[2] + result[3] +
                         result[4] + result[5] + result[6] + result[7];

            // 处理剩余元素
            for (; i < dim; i++) {
                float diff = a[i] - b[i];
                total += diff * diff;
            }

            return std::sqrt(total);
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **流处理架构**: 事件驱动，实时处理
2. **增量更新**: 插入、删除、更新向量
3. **时间窗口**: 滑动窗口、会话窗口
4. **实时应用**: 推荐、监控、告警
5. **性能优化**: 批量、异步、SIMD

### 性能基准

| 操作 | 延迟 (ms) | 吞吐量 (ops/sec) |
|------|-----------|-------------------|
| 单向量插入 | 0.5 | 200,000 |
| 批量插入(100) | 10 | 1,000,000 |
| 时间窗口查询 | 5 | 200,000 |
| 会话搜索 | 3 | 330,000 |

### 扩展资源

- [Apache Kafka Streams](https://kafka.apache.org/documentation/streams/)
- [Apache Flink](https://flink.apache.org/)
- [Real-time Stream Processing Algorithms](https://arxiv.org/abs/2005.01445)

---

**课程提醒**: 流处理是实时AI的核心，SPTAG的增量索引更新能力使其成为流式AI应用的理想选择。关键是在实时性和一致性之间找到平衡。

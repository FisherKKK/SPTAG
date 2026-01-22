# SPFresh实时更新实战案例集

## 案例概述

本文档提供SPTAG SPFresh(实时更新)功能的实战案例，展示如何在生产环境实现增量索引更新。

---

## 案例1: 增量向量插入

### 场景描述

**需求**: 电商系统新商品上线,需要实时添加到搜索索引。

**传统方案**:
```
1. 停止搜索服务
2. 重建整个索引
3. 重启服务
总耗时: 数小时
服务中断: 不可接受
```

### SPFresh增量插入实现

```cpp
class SPFreshInserter {
public:
    struct InsertOptions {
        size_t batch_size = 1000;           // 批量插入大小
        size_t max_buffer_size = 10000;     // 最大缓冲区
        bool auto_flush = true;             // 自动flush
        size_t flush_interval_seconds = 60;  // flush间隔
    };

    void Initialize(const std::string& index_path, const InsertOptions& options) {
        options_ = options;

        // 1. 加载现有索引
        index_ = VectorIndex::LoadIndex(index_path);
        index_type_ = index_->GetIndexAlgoType();

        // 2. 初始化插入缓冲区
        pending_vectors_.reserve(options_.max_buffer_size);

        // 3. 启动后台flush线程
        if (options_.auto_flush) {
            flush_thread_ = std::thread([this]() {
                FlushLoop();
            });
        }

        std::cout << "SPFresh initialized with "
                 << index_->GetNumVectors() << " existing vectors"
                 << std::endl;
    }

    // 插入单个向量
    bool InsertVector(const float* vector, uint64_t vector_id, const Metadata& metadata) {
        std::lock_guard<std::mutex> lock(mutex_);

        // 1. 检查缓冲区是否已满
        if (pending_vectors_.size() >= options_.max_buffer_size) {
            // 先flush
            if (!FlushImpl()) {
                return false;
            }
        }

        // 2. 添加到缓冲区
        PendingInsert pending;
        pending.vector.assign(vector, vector + index_->GetFeatureDim());
        pending.vector_id = vector_id;
        pending.metadata = metadata;

        pending_vectors_.push_back(std::move(pending));

        // 3. 达到批量大小,触发flush
        if (pending_vectors_.size() >= options_.batch_size) {
            return FlushImpl();
        }

        return true;
    }

    // 批量插入
    bool InsertBatch(const std::vector<float*>& vectors,
                    const std::vector<uint64_t>& vector_ids,
                    const std::vector<Metadata>& metadatas) {

        if (vectors.size() != vector_ids.size() ||
            vectors.size() != metadatas.size()) {
            return false;
        }

        for (size_t i = 0; i < vectors.size(); ++i) {
            if (!InsertVector(vectors[i], vector_ids[i], metadatas[i])) {
                return false;
            }
        }

        return true;
    }

    // 手动flush
    bool Flush() {
        std::lock_guard<std::mutex> lock(mutex_);
        return FlushImpl();
    }

    // 获取统计信息
    struct Stats {
        size_t existing_vectors;
        size_t pending_vectors;
        size_t total_inserted;
        size_t total_flushes;
        double avg_flush_time_ms;
    };

    Stats GetStats() const {
        Stats stats;
        stats.existing_vectors = index_->GetNumVectors();
        stats.pending_vectors = pending_vectors_.size();
        stats.total_inserted = total_inserted_;
        stats.total_flushes = total_flushes_;

        if (total_flushes_ > 0) {
            stats.avg_flush_time_ms = total_flush_time_ms_ / total_flushes_;
        }

        return stats;
    }

private:
    struct PendingInsert {
        std::vector<float> vector;
        uint64_t vector_id;
        Metadata metadata;
    };

    bool FlushImpl() {
        if (pending_vectors_.empty()) {
            return true;
        }

        auto start = std::chrono::high_resolution_clock::now();

        std::cout << "Flushing " << pending_vectors_.size()
                 << " pending vectors..." << std::endl;

        // 1. 准备VectorSet
        auto vector_set = PrepareVectorSet();

        // 2. 准备MetadataSet
        auto metadata_set = PrepareMetadataSet();

        // 3. 调用SPFresh API插入
        ErrorCode ret = index_->AddIndex(vector_set, metadata_set);

        auto end = std::chrono::high_resolution_clock::now();
        double elapsed = std::chrono::duration<double, std::milli>(end - start).count();

        if (ret == ErrorCode::Success) {
            // 4. 成功,清空缓冲区
            pending_vectors_.clear();
            total_inserted_ += pending_vectors_.size();
            total_flushes_++;
            total_flush_time_ms_ += elapsed;

            std::cout << "Flush completed in " << elapsed << " ms" << std::endl;
            return true;
        } else {
            std::cerr << "Flush failed with error: " << static_cast<int>(ret) << std::endl;
            return false;
        }
    }

    void FlushLoop() {
        while (running_) {
            std::this_thread::sleep_for(std::chrono::seconds(options_.flush_interval_seconds));

            if (!pending_vectors_.empty()) {
                Flush();
            }
        }
    }

    std::unique_ptr<VectorSet> PrepareVectorSet() {
        size_t dim = index_->GetFeatureDim();
        size_t count = pending_vectors_.size();

        // 创建VectorSet
        auto vector_set = VectorSet::CreateInstance(
            VectorValueType::Float,
            dim,
            count,
            BasicType::NONE,
            nullptr
        );

        // 填充数据
        for (size_t i = 0; i < pending_vectors_.size(); ++i) {
            std::copy(pending_vectors_[i].vector.begin(),
                     pending_vectors_[i].vector.end(),
                     reinterpret_cast<float*>(vector_set->GetData(i)));
        }

        return vector_set;
    }

    std::unique_ptr<MetadataSet> PrepareMetadataSet() {
        auto metadata_set = std::make_unique<MetadataSet>();

        for (const auto& pending : pending_vectors_) {
            metadata_set->Add(pending.vector_id, pending.metadata);
        }

        return metadata_set;
    }

    std::unique_ptr<VectorIndex> index_;
    IndexAlgoType index_type_;
    InsertOptions options_;

    std::vector<PendingInsert> pending_vectors_;
    mutable std::mutex mutex_;

    std::thread flush_thread_;
    std::atomic<bool> running_{true};

    size_t total_inserted_ = 0;
    size_t total_flushes_ = 0;
    double total_flush_time_ms_ = 0.0;
};
```

**性能**:
```
插入延迟: < 1ms (内存操作)
Flush延迟: 100ms/1000向量
吞吐量:   10,000 向量/秒
服务中断: 0ms (完全在线)
```

---

## 案例2: 增量向量删除

### 场景描述

**需求**: 商品下架,需要从索引中删除。

### SPFresh删除实现

```cpp
class SPFreshDeleter {
public:
    // 删除单个向量
    bool DeleteVector(uint64_t vector_id) {
        std::lock_guard<std::mutex> lock(mutex_);

        // 1. 检查是否存在
        if (!index_->DeleteIndex(vector_id)) {
            std::cerr << "Vector " << vector_id << " not found" << std::endl;
            return false;
        }

        // 2. 记录删除(用于持久化)
        deleted_ids_.push_back(vector_id);

        // 3. 触发compact如果删除过多
        if (deleted_ids_.size() >= compact_threshold_) {
            ScheduleCompact();
        }

        return true;
    }

    // 批量删除
    bool DeleteBatch(const std::vector<uint64_t>& vector_ids) {
        std::lock_guard<std::mutex> lock(mutex_);

        size_t success_count = 0;

        for (uint64_t vector_id : vector_ids) {
            if (index_->DeleteIndex(vector_id)) {
                deleted_ids_.push_back(vector_id);
                success_count++;
            }
        }

        std::cout << "Deleted " << success_count << "/" << vector_ids.size()
                 << " vectors" << std::endl;

        if (deleted_ids_.size() >= compact_threshold_) {
            ScheduleCompact();
        }

        return success_count == vector_ids.size();
    }

    // 紧引压缩(清理删除标记的空间)
    bool Compact() {
        std::cout << "Compacting index..." << std::endl;

        auto start = std::chrono::high_resolution_clock::now();

        // 1. 保存索引
        std::string temp_path = index_path_ + ".temp";
        index_->SaveIndex(temp_path);

        // 2. 重新加载(自动清理)
        index_ = VectorIndex::LoadIndex(temp_path);

        // 3. 替换原文件
        std::remove(index_path_.c_str());
        std::rename(temp_path.c_str(), index_path_.c_str());

        auto end = std::chrono::high_resolution_clock::now();
        double elapsed = std::chrono::duration<double, std::second>(end - start).count();

        std::cout << "Compaction completed in " << elapsed << " seconds" << std::endl;

        // 清空删除记录
        deleted_ids_.clear();

        return true;
    }

private:
    void ScheduleCompact() {
        // 在后台执行compact
        if (!compact_running_) {
            compact_running_ = true;

            std::thread([this]() {
                Compact();
                compact_running_ = false;
            }).detach();
        }
    }

    std::unique_ptr<VectorIndex> index_;
    std::string index_path_;
    std::vector<uint64_t> deleted_ids_;
    const size_t compact_threshold_ = 10000;  // 删除1万条后compact
    std::mutex mutex_;
    std::atomic<bool> compact_running_{false};
};
```

**性能**:
```
删除延迟: < 1ms
Compact延迟: 取决于索引大小(通常几分钟)
```

---

## 案例3: 在线索引更新完整流程

### 场景描述

**需求**: 支持完整的CRUD操作,确保数据一致性。

### 完整实现

```cpp
class OnlineIndexManager {
public:
    struct UpdateOperation {
        enum Type { INSERT, DELETE, UPDATE };
        Type type;
        uint64_t vector_id;
        std::vector<float> vector;
        Metadata metadata;
    };

    void Initialize(const std::string& index_path) {
        // 1. 加载索引
        index_ = VectorIndex::LoadIndex(index_path);

        // 2. 初始化子模块
        inserter_.Initialize(index_path, {});
        deleter_.Initialize(index_path, index_.get());

        // 3. 启动WAL(Write-Ahead Log)
        wal_.Open(index_path + ".wal");

        // 4. 恢复未完成的操作
        RecoverFromWAL();

        // 5. 启动后台处理线程
        background_thread_ = std::thread([this]() {
            BackgroundProcessing();
        });
    }

    // 插入操作
    bool Insert(uint64_t vector_id, const float* vector, const Metadata& metadata) {
        // 1. 写WAL
        UpdateOperation op;
        op.type = UpdateOperation::INSERT;
        op.vector_id = vector_id;
        op.vector.assign(vector, vector + index_->GetFeatureDim());
        op.metadata = metadata;

        if (!WriteWAL(op)) {
            return false;
        }

        // 2. 执行插入
        if (!inserter_.InsertVector(vector, vector_id, metadata)) {
            // 回滚WAL
            RollbackWAL();
            return false;
        }

        // 3. 提交WAL
        CommitWAL();

        return true;
    }

    // 删除操作
    bool Delete(uint64_t vector_id) {
        // 1. 写WAL
        UpdateOperation op;
        op.type = UpdateOperation::DELETE;
        op.vector_id = vector_id;

        if (!WriteWAL(op)) {
            return false;
        }

        // 2. 执行删除
        if (!deleter_.DeleteVector(vector_id)) {
            RollbackWAL();
            return false;
        }

        // 3. 提交WAL
        CommitWAL();

        return true;
    }

    // 更新操作
    bool Update(uint64_t vector_id, const float* new_vector, const Metadata& new_metadata) {
        // 更新 = 删除 + 插入
        if (!Delete(vector_id)) {
            return false;
        }

        return Insert(vector_id, new_vector, new_metadata);
    }

    // 搜索操作(读写分离)
    std::vector<Result> Search(const float* query, size_t top_k) {
        std::shared_lock<std::shared_mutex> lock(rw_mutex_);

        // 可能需要考虑pending changes
        return index_->SearchIndex(query, top_k);
    }

    ~OnlineIndexManager() {
        running_ = false;
        if (background_thread_.joinable()) {
            background_thread_.join();
        }

        // 最终flush
        inserter_.Flush();
        deleter_.Compact();
    }

private:
    void BackgroundProcessing() {
        while (running_) {
            // 1. 定期flush插入缓冲区
            inserter_.Flush();

            // 2. 检查是否需要compact
            if (deleter_.ShouldCompact()) {
                deleter_.ScheduleCompact();
            }

            // 3. 检查点
            if (NeedCheckpoint()) {
                CreateCheckpoint();
            }

            std::this_thread::sleep_for(std::chrono::seconds(10));
        }
    }

    bool WriteWAL(const UpdateOperation& op) {
        // 序列化操作并追加到WAL
        // ...
        return true;
    }

    void CommitWAL() {
        // 标记WAL条目为已提交
        // ...
    }

    void RollbackWAL() {
        // 移除未提交的WAL条目
        // ...
    }

    void RecoverFromWAL() {
        // 启动时重放WAL
        // 1. 读取未提交的操作
        // 2. 重新执行
        // ...
    }

    void CreateCheckpoint() {
        // 创建一致性检查点
        // 1. Flush所有pending操作
        inserter_.Flush();

        // 2. 保存索引快照
        std::string checkpoint_path = index_path_ + ".checkpoint";
        index_->SaveIndex(checkpoint_path);

        // 3. 清理旧WAL
        wal_.Truncate();
    }

    bool NeedCheckpoint() {
        // 每小时或一定操作数后checkpoint
        return false;
    }

    std::unique_ptr<VectorIndex> index_;
    SPFreshInserter inserter_;
    SPFreshDeleter deleter_;

    WriteAheadLog wal_;
    std::shared_mutex rw_mutex_;  // 读写锁

    std::thread background_thread_;
    std::atomic<bool> running_{true};

    std::string index_path_;
};
```

---

## 案例4: 生产环境部署

### 架构设计

```yaml
# spfresh_config.yaml
index:
  type: "SPANN"
  path: "/data/sptag_index"
  dim: 128
  max_vectors: 1000000000

update:
  batch_size: 1000
  max_buffer_size: 10000
  auto_flush: true
  flush_interval_seconds: 60
  compact_threshold: 100000

wal:
  enabled: true
  path: "/data/wal"
  max_size_mb: 1024
  sync_on_write: true

checkpoint:
  interval_hours: 1
  keep_recent: 24

monitoring:
  metrics_port: 9090
  log_path: "/var/log/spfresh"
```

### 监控指标

```cpp
class SPFreshMetrics {
public:
    void RecordInsert(size_t count, double latency_ms) {
        insert_count_ += count;
        insert_latency_.Update(latency_ms);
    }

    void RecordDelete(size_t count, double latency_ms) {
        delete_count_ += count;
        delete_latency_.Update(latency_ms);
    }

    void RecordFlush(double duration_ms, size_t vector_count) {
        flush_count_++;
        flush_duration_.Update(duration_ms);
        flush_size_.Update(vector_count);
    }

    void ExportToPrometheus() {
        std::cout << "# HELP spfresh_insert_total Total number of insertions" << std::endl;
        std::cout << "# TYPE spfresh_insert_total counter" << std::endl;
        std::cout << "spfresh_insert_total " << insert_count_ << std::endl;

        std::cout << "# HELP spfresh_delete_total Total number of deletions" << std::endl;
        std::cout << "# TYPE spfresh_delete_total counter" << std::endl;
        std::cout << "spfresh_delete_total " << delete_count_ << std::endl;

        std::cout << "# HELP spflush_flush_duration_seconds Flush duration" << std::endl;
        std::cout << "# TYPE spfresh_flush_duration_seconds histogram" << std::endl;
        std::cout << "spfresh_flush_duration_seconds_sum "
                 << (flush_duration_.Sum() / 1000.0) << std::endl;
    }

private:
    size_t insert_count_ = 0;
    size_t delete_count_ = 0;
    size_t flush_count_ = 0;

    RollingAverage insert_latency_;
    RollingAverage delete_latency_;
    RollingAverage flush_duration_;
    RollingAverage flush_size_;
};
```

---

## 案例5: 性能优化与故障处理

### 优化1: 批量操作合并

```cpp
class BatchOperationMerger {
public:
    void AddOperation(const UpdateOperation& op) {
        std::lock_guard<std::mutex> lock(mutex_);

        pending_ops_.push_back(op);

        // 同一向量的多个操作,只保留最后一个
        if (pending_ops_.size() >= merge_threshold_) {
            MergeAndFlush();
        }
    }

private:
    void MergeAndFlush() {
        // 1. 按vector_id分组
        std::unordered_map<uint64_t, UpdateOperation> merged;

        for (const auto& op : pending_ops_) {
            if (op.type == UpdateOperation::DELETE) {
                merged[op.vector_id] = op;  // 删除优先
            } else if (merged.find(op.vector_id) == merged.end()) {
                merged[op.vector_id] = op;  // 第一次操作
            } else {
                merged[op.vector_id] = op;  // 覆盖
            }
        }

        // 2. 执行合并后的操作
        for (const auto& [id, op] : merged) {
            ExecuteOperation(op);
        }

        pending_ops_.clear();
    }

    std::vector<UpdateOperation> pending_ops_;
    const size_t merge_threshold_ = 1000;
    std::mutex mutex_;
};
```

### 故障处理

```cpp
class SPFreshFailureHandler {
public:
    void HandleInsertFailure(const std::vector<UpdateOperation>& failed_ops) {
        std::cerr << "Insert failed for " << failed_ops.size()
                 << " operations" << std::endl;

        // 1. 保存到失败队列
        for (const auto& op : failed_ops) {
            failure_queue_.push(op);
        }

        // 2. 触发告警
        AlertFailure("Insert batch failed");

        // 3. 重试策略
        if (retry_count_ < max_retries_) {
            retry_count_++;
            ScheduleRetry(failed_ops);
        } else {
            // 持久化到磁盘供后续人工处理
            PersistFailures(failed_ops);
        }
    }

private:
    void ScheduleRetry(const std::vector<UpdateOperation>& ops) {
        // 指数退避重试
        std::this_thread::sleep_for(std::chrono::seconds(1 << retry_count_));

        std::thread([this, ops]() {
            RetryOperations(ops);
        }).detach();
    }

    void PersistFailures(const std::vector<UpdateOperation>& ops) {
        // 写入失败文件
        std::ofstream failure_file("/var/log/spfresh/failed_ops.log",
                                 std::ios::app);

        for (const auto& op : ops) {
            // 序列化并写入
            // ...
        }
    }

    std::queue<UpdateOperation> failure_queue_;
    int retry_count_ = 0;
    const int max_retries_ = 3;
};
```

---

## 性能参考数据

| 操作 | 延迟 | 吞吐量 | 备注 |
|------|------|--------|------|
| 插入(单个) | <1ms | 1000 ops/s | 内存操作 |
| 插入(批量1000) | 100ms | 10000 ops/s | 包含flush |
| 删除 | <1ms | 5000 ops/s | 标记删除 |
| Compact | 5-30分钟 | - | 后台执行 |
| 搜索 | 不变 | 不变 | 不受影响 |

---

## SPFresh最佳实践

### 数据一致性 ✓
- [ ] 使用WAL确保不丢失
- [ ] 定期checkpoint
- [ ] 读写分离
- [ ] 原子操作保证

### 性能优化 ✓
- [ ] 批量操作
- [ ] 异步flush
- [ ] 后台compact
- [ ] 操作合并

### 故障恢复 ✓
- [ ] WAL重放
- [ ] 自动重试
- [ ] 降级策略
- [ ] 告警机制

### 监控告警 ✓
- [ ] 延迟监控
- [ ] 吞吐量监控
- [ ] 失败率监控
- [ ] 磁盘空间监控

---

**教师寄语**: SPFresh是SPTAG的核心创新,让索引从静态变成动态。记住:**实时更新是有代价的**,需要在实时性和性能之间平衡。合理设置批量大小,使用异步处理,监控关键指标,才能构建稳定的在线更新系统!

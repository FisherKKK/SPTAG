# Day 10: SPFresh - 在线索引更新机制

## 课程目标

通过今天的学习，你将掌握：
1. SPFresh的核心思想
2. 增量索引构建
3. 向量的动态插入与删除
4. 版本管理与并发控制

## 一、SPFresh概述

### 1.1 为什么需要在线更新？

**传统索引的局限**：

```
问题1: 批量构建
┌─────────────┐
│ 收集数据   │
└──────┬──────┘
       │
┌──────┴──────┐
│ 构建索引   │ ← 耗时长（小时级）
└──────┬──────┘
       │
┌──────┴──────┐
│ 提供服务   │
└─────────────┘

问题：新数据无法实时查询
```

**SPFresh的解决方案**：

```
SPFresh: Incremental In-Place Update
┌─────────────────────────────────────┐
│  初始索引（已构建）                │
│  服务中...                         │
└──────────┬──────────────────────────┘
           │
           │ 新数据到达
           ↓
┌─────────────────────────────────────┐
│  增量添加新向量                    │
│  - 不重建索引                      │
│  - 在线更新                       │
│  - 秒级完成                        │
└─────────────────────────────────────┘
```

### 1.2 SPFresh论文要点

**代码位置**: `AnnService/inc/SPFresh/SPFresh.h`

```cpp
namespace SPFresh {
    // SPFresh核心概念：
    // 1. In-place update: 原地更新，不重建整个索引
    // 2. Incremental: 增量处理，只处理新数据
    // 3. Online: 服务不中断
}
```

## 二、增量索引构建

### 2.1 数据流

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:283-335`

```cpp
ErrorCode AddIndexSPFresh(const void *p_data,
                          SizeType p_vectorNum,
                          DimensionType p_dimension,
                          SizeType* VID) {
    // 1. 检查存储类型
    if (m_options.m_storage == Storage::STATIC ||
        m_extraSearcher == nullptr) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "Only Support KV Extra Update\n");
        return ErrorCode::Fail;
    }

    // 2. 参数验证
    if (p_data == nullptr || p_vectorNum == 0 || p_dimension == 0)
        return ErrorCode::EmptyData;
    if (p_dimension != GetFeatureDim())
        return ErrorCode::DimensionSizeMismatch;

    // 3. 分配新的Vector ID
    std::shared_lock<std::shared_timed_mutex> lock(m_checkPointLock);
    {
        std::lock_guard<std::mutex> lock(m_dataAddLock);
        begin = m_versionMap.AddBatch(p_vectorNum);
        if (begin == 0) {
            return ErrorCode::EmptyIndex;
        }

        // 检查是否溢出
        if (m_versionMap.AddBatch(p_vectorNum) != ErrorCode::Success) {
            SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
                "MemoryOverFlow: VID: %d, Map Size:%d\n",
                begin, m_versionMap.BufferSize());
            return ErrorCode::MemoryOverFlow;
        }
    }

    // 4. 构建VectorSet
    std::shared_ptr<VectorSet> vectorSet;
    if (m_options.m_distCalcMethod == DistCalcMethod::Cosine) {
        // Cosine距离需要归一化
        ByteArray arr = ByteArray::Alloc(
            sizeof(T) * p_vectorNum * p_dimension);
        memcpy(arr.Data(), p_data, sizeof(T) * p_vectorNum * p_dimension);
        vectorSet.reset(new BasicVectorSet(
            arr, GetEnumValueType<T>(), p_dimension, p_vectorNum));

        int base = COMMON::Utils::GetBase<T>();
        for (SizeType i = 0; i < p_vectorNum; i++) {
            COMMON::Utils::Normalize(
                (T*)(vectorSet->GetVector(i)), p_dimension, base);
        }
    } else {
        vectorSet.reset(new BasicVectorSet(
            ByteArray((std::uint8_t*)p_data,
                     sizeof(T) * p_vectorNum * p_dimension, false),
            GetEnumValueType<T>(), p_dimension, p_vectorNum));
    }

    // 5. 获取工作空间
    auto workSpace = m_workSpaceFactory->GetWorkSpace();
    if (!workSpace) {
        workSpace.reset(new ExtraWorkSpace());
        m_extraSearcher->InitWorkSpace(workSpace.get(), false);
    } else {
        m_extraSearcher->InitWorkSpace(workSpace.get(), true);
    }

    // 6. 调用ExtraSearcher添加索引
    workSpace->m_deduper.clear();
    workSpace->m_postingIDs.clear();
    return m_extraSearcher->AddIndex(workSpace.get(),
                                    vectorSet,
                                    m_index,
                                    begin);
}
```

### 2.2 VersionLabel (版本管理)

**代码位置**: `AnnService/inc/Core/Common/VersionLabel.h`

```cpp
class VersionLabel {
private:
    std::atomic<SizeType> m_count;        // 总向量数
    std::atomic<SizeType> m_deletedCount; // 已删除向量数

    // 位图标记删除状态
    COMMON::Dataset<uint8_t> m_deleted;

public:
    SizeType AddBatch(SizeType p_vectorNum) {
        return m_count.fetch_add(p_vectorNum, std::memory_order_relaxed);
    }

    bool Deleted(SizeType vid) const {
        if (vid >= m_count.load()) return false;
        return m_deleted[vid] != 0;
    }

    SizeType Count() const {
        return m_count.load(std::memory_order_relaxed);
    }

    SizeType GetDeleteCount() const {
        return m_deletedCount.load(std::memory_order_relaxed);
    }
};
```

## 三、向量插入流程

### 3.1 完整插入流程

```
步骤1: 验证和准备
┌────────────────┐
│ 检查参数       │
│ 分配VID        │
└────────┬───────┘
         ↓
步骤2: 查找Head
┌────────────────┐
│ 在Head索引中   │
│ 搜索最近Head   │
└────────┬───────┘
         ↓
步骤3: 更新Head索引
┌────────────────┐
│ 添加到Head树   │
│ 更新RNG图       │
└────────┬───────┘
         ↓
步骤4: 更新Posting List
┌────────────────┐
│ 添加到SSD存储 │
│ 更新或创建     │
│ Posting List   │
└────────┬───────┘
         ↓
步骤5: 更新版本信息
┌────────────────┐
│ 更新VersionMap │
│ 标记为新版本    │
└────────────────┘
```

### 3.2 查找Head

**代码位置**: `AnnService/src/Core/SPANN/ExtraDynamicSearcher.cpp` (推断)

```cpp
ErrorCode ExtraDynamicSearcher::AddIndex(
    ExtraWorkSpace* p_exWorkSpace,
    std::shared_ptr<VectorSet>& p_vectorSet,
    std::shared_ptr<VectorIndex> p_index,
    SizeType p_begin) {

    // 1. 为每个向量查找最近的Head
    std::vector<SizeType> nearestHeads(p_vectorSet->Count());
    for (SizeType i = 0; i < p_vectorSet->Count(); i++) {
        QueryResult result(1, true);
        p_index->SearchIndex(result);

        // 获取最近的Head
        nearestHeads[i] = result.GetResult(0)->VID;
    }

    // 2. 检查是否需要Split
    std::set<SizeType> uniqueHeads(nearestHeads.begin(),
                                    nearestHeads.end());
    for (SizeType head : uniqueHeads) {
        int count = CountVectorsInPosting(head);
        if (count > m_options.m_postingVectorLimit) {
            // 需要Split
            SplitHead(head, p_index);
        }
    }

    // 3. 添加到Posting List
    for (SizeType i = 0; i < p_vectorSet->Count(); i++) {
        SizeType head = nearestHeads[i];
        SizeType vid = p_begin + i;

        // 构建向量数据
        std::string vectorData(
            (char*)p_vectorSet->GetVector(i),
            p_vectorSet->GetVectorSize()
        );

        // 添加到posting list
        if (m_kvStore->Merge(head, vectorData, timeout, reqs)
            != ErrorCode::Success) {
            return ErrorCode::Fail;
        }
    }

    return ErrorCode::Success;
}
```

## 四、向量删除流程

### 4.1 软删除

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:1001-1037`

```cpp
ErrorCode DeleteIndex(SizeType key) override {
    SizeType r = m_pBlockMapping.R();
    if (key >= r) return ErrorCode::Key_OverFlow;

    // 1. 获取锁
    std::shared_timed_mutex *lock = nullptr;
    if (m_pShardedLRUCache) {
        lock = &(m_pShardedLRUCache->getlock(key));
        lock->lock();
        // 从缓存删除
        m_pShardedLRUCache->del(key);
    }

    // 2. 标记为删除（软删除）
    int64_t* postingSize = (int64_t*)At(key);
    if (((uintptr_t)postingSize) == 0xffffffffffffffff ||
        *postingSize < 0) {
        if (lock) lock->unlock();
        return ErrorCode::Key_NotFound;
    }

    // 3. 更新VersionLabel
    m_versionMap.Delete(key);

    // 4. 可选：立即释放存储
    int blocks = ((*postingSize + PageSize - 1) >> PageSizeEx);
    m_pBlockController.ReleaseBlocks(postingSize + 1, blocks);

    // 5. 清理mapping
    m_buffer.push((uintptr_t)postingSize);
    At(key) = 0xffffffffffffffff;

    if (lock) lock->unlock();
    return ErrorCode::Success;
}
```

### 4.2 延迟删除

**策略**：不立即删除，标记后批量清理

```cpp
class LazyDeleter {
private:
    std::vector<SizeType> m_deleteQueue;
    std::mutex m_mutex;

public:
    void MarkForDeletion(SizeType vid) {
        std::lock_guard<std::mutex> lock(m_mutex);
        m_deleteQueue.push_back(vid);
    }

    void ProcessDeletions() {
        if (m_deleteQueue.size() > threshold) {
            std::vector<SizeType> to_delete;
            {
                std::lock_guard<std::mutex> lock(m_mutex);
                to_delete.swap(m_deleteQueue);
            }

            // 批量删除
            for (SizeType vid : to_delete) {
                ActuallyDelete(vid);
            }
        }
    }
};
```

## 五、并发控制

### 5.1 读写锁的使用

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:65-67`

```cpp
class Index : public VectorIndex {
private:
    std::mutex m_dataAddLock;
    std::shared_timed_mutex m_dataDeleteLock;
    std::shared_timed_mutex m_checkPointLock;

public:
    ErrorCode AddIndexSPFresh(...) {
        // 读checkpoint锁（允许多个插入并发）
        std::shared_lock<std::shared_timed_mutex> lock(m_checkPointLock);

        // 写data锁（串行化插入）
        {
            std::lock_guard<std::mutex> lock(m_dataAddLock);
            begin = m_versionMap.AddBatch(p_vectorNum);
            // ...
        }

        // 执行添加（其他操作可以并发）
        return m_extraSearcher->AddIndex(...);
    }

    ErrorCode Checkpoint() {
        // 等待所有操作完成
        while (!AllFinished()) {
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }

        // 写锁（独占访问）
        std::unique_lock<std::shared_timed_mutex> lock(m_checkPointLock);

        // 持久化状态
        m_extraSearcher->Checkpoint(m_options.m_persistentBufferPath);
        m_index->SaveIndex(filename);

        return ErrorCode::Success;
    }
};
```

### 5.2 无锁数据结构

**原子操作**：

```cpp
class LockFreeVector {
private:
    std::atomic<SizeType> m_size{0};
    std::unique_ptr<T[]> m_data;

public:
    SizeType PushBack(const T& value) {
        SizeType index = m_size.fetch_add(1, std::memory_order_relaxed);
        m_data[index] = value;
        return index;
    }

    SizeType Size() const {
        return m_size.load(std::memory_order_relaxed);
    }
};
```

## 六、Checkpoint与恢复

### 6.1 Checkpoint流程

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:256-281`

```cpp
ErrorCode Checkpoint() {
    // 1. 等待所有操作完成
    while (!AllFinished()) {
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }

    // 2. 获取独占锁
    if (m_options.m_persistentBufferPath == "")
        return ErrorCode::FailedCreateFile;

    SPTAGLIB_LOG(Helper::LogLevel::LL_Info, "Locking Index\n");
    std::unique_lock<std::shared_timed_mutex> lock(m_checkPointLock);

    // 3. 刷新Block Pool状态
    SPTAGLIB_LOG(Helper::LogLevel::LL_Info, "Saving storage states\n");
    ErrorCode ret;
    if ((ret = m_extraSearcher->Checkpoint(
            m_options.m_persistentBufferPath)) != ErrorCode::Success) {
        return ret;
    }

    // 4. 保存内存索引
    std::string filename = m_options.m_persistentBufferPath +
                           FolderSep +
                           m_options.m_headIndexFolder;
    SPTAGLIB_LOG(Helper::LogLevel::LL_Info,
        "Saving in-memory index to %s\n", filename.c_str());

    if ((ret = m_index->SaveIndex(filename)) != ErrorCode::Success) {
        return ret;
    }

    return ErrorCode::Success;
}
```

### 6.2 恢复流程

```cpp
ErrorCode LoadConfig(Helper::IniReader& p_reader) {
    // 1. 加载VersionMap
    m_versionMap.Load(p_reader);

    // 2. 恢复Head索引
    m_index->LoadIndex(m_options.m_headIndexFolder);

    // 3. 恢复SSD存储
    m_extraSearcher->LoadIndex(m_options, m_versionMap,
                               m_vectorTranslateMap, m_index);

    // 4. 恢复Block Pool
    m_extraSearcher->InitWorkSpace(workSpace.get(), false);

    return ErrorCode::Success;
}
```

## 七、实践练习

### 练习1：实现简单的增量索引

**任务**：实现一个支持增量添加的向量索引

```cpp
class IncrementalIndex {
private:
    std::shared_ptr<VectorIndex> m_headIndex;
    std::map<SizeType, std::vector<float>> m_postingLists;
    SizeType m_nextVID{0};

public:
    SizeType AddVector(const float* vector, int dim) {
        // TODO: 分配VID
        // TODO: 查找最近Head
        // TODO: 添加到posting list
        return 0;
    }

    bool DeleteVector(SizeType vid) {
        // TODO: 标记删除
        return false;
    }
};
```

### 练习2：并发插入测试

**任务**：测试多线程插入的正确性

```cpp
void ConcurrentInsertTest(int num_threads, int vectors_per_thread) {
    IncrementalIndex index;

    std::vector<std::thread> threads;
    for (int t = 0; t < num_threads; t++) {
        threads.emplace_back([&index, t, vectors_per_thread]() {
            for (int i = 0; i < vectors_per_thread; i++) {
                std::vector<float> vec = GenerateRandomVector(128);
                index.AddVector(vec.data(), 128);
            }
        });
    }

    for (auto& t : threads) {
        t.join();
    }

    // 验证正确性
    ASSERT(index.GetVectorCount() == num_threads * vectors_per_thread);
}
```

### 练习3：Checkpoint恢复测试

**任务**：实现checkpoint和恢复逻辑

```cpp
void TestCheckpointRecovery() {
    // 1. 构建初始索引
    IncrementalIndex index;
    for (int i = 0; i < 1000; i++) {
        std::vector<float> vec = GenerateRandomVector(128);
        index.AddVector(vec.data(), 128);
    }

    // 2. Checkpoint
    index.Checkpoint("checkpoint.dat");

    // 3. 添加更多数据
    for (int i = 0; i < 100; i++) {
        std::vector<float> vec = GenerateRandomVector(128);
        index.AddVector(vec.data(), 128);
    }

    // 4. 崩溃恢复
    IncrementalIndex new_index;
    new_index.Recover("checkpoint.dat");

    // 5. 验证数据一致
    ASSERT(new_index.GetVectorCount() == 1000);
}
```

## 八、总结与思考

### 关键要点

1. **SPFresh**实现秒级索引更新
2. **软删除**延迟释放存储
3. **读写锁**平衡并发与一致性
4. **Checkpoint**保证数据持久化

### 思考题

1. 在高并发插入时，如何避免Head成为瓶颈？
   - 提示：Split策略、负载均衡

2. 何时应该执行Refine（重建索引）？
   - 提示：删除比例、性能下降

3. Checkpoint的频率如何选择？
   - 提示：恢复时间、性能影响

### 明天预告

明天我们将深入探讨：
- **性能调优工具与方法**
- **延迟分析与优化**
- **吞吐量优化技巧**
- **实战案例：构建高性能向量搜索服务**

## 扩展阅读

- [SPFresh论文 (SOSP 2023)](https://dl.acm.org/doi/10.1145/3600006.3613166)
- SPTAG SPFresh实现：`AnnService/inc/SPFresh/SPFresh.h`
- SPTAG在线更新：`AnnService/inc/Core/SPANN/Index.h:283-335`

---

**课程提醒**：在线更新是生产环境的关键需求，理解SPFresh的设计将帮助你构建真正可用的向量搜索系统。

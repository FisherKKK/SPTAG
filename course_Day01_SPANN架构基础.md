# Day 1: SPANN架构基础 - 理解大规模向量索引的混合存储设计

## 课程目标

通过今天的学习，你将理解：
1. 为什么需要SPANN这样的混合索引架构
2. SPANN的核心设计思想和原理
3. SPTAG代码库的整体结构
4. 如何在代码中定位SPANN相关组件

## 一、背景：为什么需要SPANN？

### 1.1 内存索引的局限性

传统的向量索引（如HNSW、IVF、KD-Tree）都将数据完全存储在内存中：

```
内存索引问题：
- 10亿个128维float向量 ≈ 500GB
- 内存成本极高
- 单机内存容量有限
```

**代码位置**: `AnnService/inc/Core/VectorIndex.h`

看看内存索引的定义：
```cpp
class VectorIndex {
    // 所有向量数据都在内存中
    virtual const void* GetSample(const SizeType idx) const = 0;
    virtual SizeType GetNumSamples() const = 0;
};
```

### 1.2 SPANN的解决方案

SPANN（SSD-Partitioned Ann）采用**两层混合架构**：

```
┌─────────────────────────────────────────┐
│         内存层 (Head Index)             │
│  - 约10-20%的高质量向量                │
│  - 使用BKT/KDT树+图结构                │
│  - 提供快速近似搜索                     │
└─────────────────────────────────────────┘
                    ↓
┌─────────────────────────────────────────┐
│         SSD层 (Posting Lists)           │
│  - 80-90%的完整向量数据                │
│  - 按head向量分组存储                  │
│  - 按需加载，支持大规模数据            │
└─────────────────────────────────────────┘
```

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:49-56`

```cpp
template<typename T>
class Index : public VectorIndex {
private:
    std::shared_ptr<VectorIndex> m_index;          // Head索引（内存）
    COMMON::Dataset<std::uint64_t> m_vectorTranslateMap;
    std::shared_ptr<IExtraSearcher> m_extraSearcher; // SSD索引
    Options m_options;
};
```

## 二、SPANN核心概念

### 2.1 Head向量的选择策略

**核心思想**：选择一组"代表向量"作为head，其余向量按最近head分组存储。

**代码位置**: `AnnService/inc/SSDServing/SelectHead.h`

关键参数（Options中）：
```cpp
// 选择Head的参数
int m_ratio;              // Head比例（如0.2表示20%）
int m_splitFactor;        // 分裂因子
int m_splitThreshold;     // 分裂阈值
```

**选择算法**：
1. 构建BKT树
2. 选择合适的节点作为head
3. 确保head在空间中分布均匀

### 2.2 Posting List的组织

每个head向量对应一个posting list，存储：
- 属于该head的所有向量ID
- 完整的向量数据（可压缩）
- 元数据（可选）

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:22-23`

```cpp
class FileIO : public Helper::KeyValueIO {
    // Key: head向量ID
    // Value: 对应的posting list
};
```

### 2.3 搜索流程

```
Query → Head索引搜索 → 获取Top-K heads
      → 从SSD加载对应posting lists
      → 在posting lists中精排
      → 返回最终结果
```

**代码位置**: `AnnService/inc/Core/SPANN/Index.h:153`

```cpp
ErrorCode SearchDiskIndex(QueryResult& p_query, SearchStats* p_stats = nullptr) const;
```

## 三、代码结构导航

### 3.1 核心文件组织

```
AnnService/
├── inc/Core/SPANN/
│   ├── Index.h                    # SPANN主索引实现
│   ├── Options.h                  # 所有配置参数
│   ├── IExtraSearcher.h           # SSD搜索接口
│   ├── ExtraFileController.h      # 文件IO控制器
│   ├── ExtraSPDKController.h      # SPDK IO控制器
│   ├── ExtraRocksDBController.h   # RocksDB控制器
│   ├── ExtraStaticSearcher.h      # 静态搜索实现
│   └── ExtraDynamicSearcher.h     # 动态搜索实现
├── inc/SSDServing/
│   ├── SelectHead.h               # Head选择算法
│   └── SSDIndex.h                 # SSD索引构建
└── src/Core/SPANN/
    └── SPANNIndex.cpp             # 主要实现
```

### 3.2 关键类关系

```
VectorIndex (基类)
    ↓
SPANN::Index (SPANN索引)
    ├── m_index: VectorIndex*       (Head索引，通常是BKT)
    ├── m_extraSearcher: IExtraSearcher* (SSD搜索器)
    └── m_versionMap: VersionLabel  (版本管理)
```

## 四、实践练习

### 练习1：理解配置参数

**任务**：阅读并解释以下参数的作用

**文件**: `AnnService/inc/Core/SPANN/Options.h`

```cpp
// 找到这些参数并理解其含义
int m_internalResultNum;      // ?
int m_searchInternalResultNum; // ?
int m_postingPageLimit;        // ?
float m_ratio;                 // ?
int m_replicaCount;            // ?
```

**参考答案**：
```cpp
int m_internalResultNum;       // Head搜索返回的候选数
int m_searchInternalResultNum; // SSD搜索时从posting list中读取的向量数
int m_postingPageLimit;        // 单个posting list的最大页数
float m_ratio;                 // 选择head的比例
int m_replicaCount;            // 每个向量所属的replica数量（提高召回率）
```

### 练习2：追踪搜索流程

**任务**：在代码中找到SPANN搜索的入口点，并标记关键步骤

**提示**：从 `SPANN::Index::SearchIndex` 开始

```cpp
// 1. 在内存head索引中搜索
// 2. 获取候选head列表
// 3. 从SSD加载posting lists
// 4. 合并并排序结果
```

## 五、总结与思考

### 关键要点

1. **内存+SSD混合**是处理超大规模向量数据的必由之路
2. **Head选择**直接影响搜索质量和效率
3. **Posting List组织**影响IO效率
4. **可配置性**是SPANN设计的重要特点

### 思考题

1. 为什么不直接将所有向量存储在SSD上？
   - 提示：考虑IO放大问题

2. 如何平衡head数量和搜索质量？
   - 提示：head太少→精度低；head太多→IO增加

3. Replica的作用是什么？
   - 提示：考虑边界向量

### 明天预告

明天我们将深入探讨：
- **Posting List的存储格式**
- **数据压缩技术**
- **Block管理和分配策略**

## 扩展阅读

- [SPANN论文](https://arxiv.org/abs/2107.00020)
- SPTAG GitHub: [ microsoft/SPTAG ]
- 本代码库相关论文位置：`docs/` 目录

---

**课程提醒**：理解架构是深入优化的基础，建议在继续后续课程前，确保你能在代码中快速定位SPANN的各个组件。

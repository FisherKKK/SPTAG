# Day 2: 数据组织与存储格式 - Posting List的底层实现

## 课程目标

通过今天的学习，你将掌握：
1. Posting List的物理存储格式
2. Block管理器的实现机制
3. 数据序列化与反序列化
4. 内存对齐和页面对齐的重要性

## 一、Posting List存储格式详解

### 1.1 逻辑结构 vs 物理结构

**逻辑结构**（内存中的表示）：
```
Posting List:
{
    元数据: [向量数量, 维度, 压缩标志]
    向量数据: [向量1, 向量2, 向量3, ...]
}
```

**物理结构**（SSD上的表示）：
```
┌────────────────────────────────────────┐
│  Block Mapping Table (内存中)          │
│  key: postingID                        │
│  value: [size, block_addr1, block_addr2, ...] │
└────────────────────────────────────────┘
                    ↓
┌────────────────────────────────────────┐
│  SSD Data File                         │
│  ┌─────────┐ ┌─────────┐ ┌─────────┐  │
│  │ Block 0 │ │ Block 1 │ │ Block 2 │  │
│  └─────────┘ └─────────┘ └─────────┘  │
└────────────────────────────────────────┘
```

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:563-565`

```cpp
COMMON::Dataset<uintptr_t> m_pBlockMapping;  // Block映射表

inline uintptr_t& At(SizeType key) {
    return *(m_pBlockMapping[key]);
}
```

### 1.2 Block Address数组格式

每个posting list对应一个AddressType数组：

```cpp
// AddressType数组结构
struct AddressArray {
    int64_t size;              // 总数据大小（字节）
    AddressType block_addr1;   // 第一个block地址
    AddressType block_addr2;   // 第二个block地址
    ...
};
```

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:712-810`

```cpp
ErrorCode Put(const SizeType key, const std::string& value, ...) {
    int blocks = (int)(((value.size() + PageSize - 1) >> PageSizeEx));

    // 第一个元素存储数据大小
    int64_t* postingSize = (int64_t*)tmpblocks;

    // 后续元素存储block地址
    if (*postingSize < 0) {
        // 新分配blocks
        m_pBlockController.GetBlocks(postingSize + 1, blocks);
        m_pBlockController.WriteBlocks(postingSize + 1, blocks, value, ...);
        *postingSize = value.size();
    }
}
```

### 1.3 Page对齐的重要性

**为什么需要Page对齐？**

```cpp
#define PageSize (1 << PageSizeEx)  // 通常为4KB或8KB

// 计算需要的block数
int blocks = ((value.size() + PageSize - 1) >> PageSizeEx);
```

**原因**：
1. **Direct I/O要求**: O_DIRECT要求IO对齐到页边界
2. **SSD读写优化**: 页面是SSD的读写单元
3. **内存映射效率**: 减少跨页访问

**代码位置**: `AnnService/inc/Helper/AsyncFileReader.h:604-613`

```cpp
virtual bool NewFile(const char* filePath, uint64_t maxFileSize) {
    // 使用fallocate预分配空间
    if (fallocate(m_fileHandle, 0, 0, maxFileSize) == -1) {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Error,
            "AsyncFileIO::InitializeFileIo failed: fallocate failed\n");
        return false;
    }
}
```

## 二、Block管理器实现

### 2.1 BlockController核心职责

```
BlockController职责：
1. 分配空闲block
2. 回收释放的block
3. 管理block池（空闲队列）
4. 处理文件扩展
```

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:23-208`

```cpp
class BlockController {
private:
    char m_filePath[1024];
    std::shared_ptr<Helper::DiskIO> m_fileHandle;

    // 空闲block队列
    Helper::Concurrent::ConcurrentQueue<AddressType> m_blockAddresses;
    Helper::Concurrent::ConcurrentQueue<AddressType> m_blockAddresses_reserve;

    // 可用性位图（用于检测重复释放）
    COMMON::Labelset m_available;

    // 统计信息
    std::atomic<int64_t> read_complete_vec;
    std::atomic<int64_t> read_submit_vec;
    std::atomic<int64_t> write_complete_vec;
    std::atomic<int64_t> write_bytes_vec;
```

### 2.2 Block分配流程

```
GetBlocks调用流程：
┌────────────────┐
│ 请求N个blocks  │
└────────┬───────┘
         ↓
┌────────────────┐
│ 检查空闲队列   │ → 队列空？
└────────┬───────┘
         ↓ 是
┌────────────────┐
│ 需要扩展文件？  │ → 是 → ExpandFile()
└────────┬───────┘           ↓
         ↓ 否              分配新blocks
┌────────────────┐           ↓
│ 从队列弹出N个  │ ←───────────┘
│ block地址      │
└────────┬───────┘
         ↓
┌────────────────┐
│ 返回给调用者   │
└────────────────┘
```

**代码实现**: `AnnService/inc/Core/SPANN/ExtraFileController.h:72-74`

```cpp
bool GetBlocks(AddressType* p_data, int p_size) {
    // p_data: 输出数组，存储分配的block地址
    // p_size: 需要分配的block数量
    // 返回: 是否成功
}
```

### 2.3 Block释放流程

```
ReleaseBlocks调用流程：
┌────────────────┐
│ 释放N个blocks  │
└────────┬───────┘
         ↓
┌────────────────┐
│ 更新可用位图   │ → 检查double-free
└────────┬───────┘
         ↓
┌────────────────┐
│ 放回空闲队列   │
└────────┬───────┘
         ↓
┌────────────────┐
│ 更新统计信息   │
└────────────────┘
```

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:74`

```cpp
bool ReleaseBlocks(AddressType* p_data, int p_size) {
    // 检查double-free
    for (int i = 0; i < p_size; i++) {
        if (!m_available.Insert(p_data[i])) {
            SPTAGLIB_LOG(Helper::LogLevel::LL_Warning,
                "Double release blockid:%lld\n", p_data[i]);
            continue;
        }
        m_blockAddresses.push(p_data[i]);
    }
    return true;
}
```

## 三、数据序列化技术

### 3.1 向量数据的内存布局

**非压缩格式**：
```
Vector Array:
[Vector1_Dim1, Vector1_Dim2, ..., Vector1_DimN,
 Vector2_Dim1, Vector2_Dim2, ..., Vector2_DimN,
 ...]
```

**压缩格式**（PQ/OPQ）：
```
Compressed Vector Array:
[Code1, Code2, ..., CodeM,  // 量化码本索引
 Quantized_Values...]
```

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:76-80`

```cpp
bool ReadBlocks(const std::vector<AddressType*>& p_data,
                std::vector<std::string>* p_value,
                const std::chrono::microseconds &timeout,
                std::vector<Helper::AsyncReadRequest>* reqs) {
    // 读取多个posting lists
    // 每个posting list可能跨多个blocks
}
```

### 3.2 Delta编码

当向量维度很高时，可以使用Delta编码减少存储：

```
Delta Encoding:
原始: [100, 102, 105, 108, ...]
Delta: [100, 2, 3, 3, ...]  // 存储差值
```

**配置选项**: `Options.h:81`
```cpp
bool m_enableDeltaEncoding;  // 是否启用Delta编码
```

### 3.3 ZSTD压缩

对于posting list，可以使用zstd压缩：

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h`

```cpp
// 压缩级别配置
int m_zstdCompressLevel;  // 默认值通常为3-5

// 压缩流程
std::string compressed = CompressWithZSTD(raw_data, level);
```

## 四、Checkpoint与恢复

### 4.1 Checkpoint的重要性

```
问题场景：
1. 系统崩溃
2. 数据不一致
3. Block映射丢失

解决方案：
Checkpoint持久化关键状态
```

### 4.2 Checkpoint包含的内容

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:100-138`

```cpp
ErrorCode Checkpoint(std::string prefix) {
    std::string filename = prefix + "_blockpool";

    // 1. 保存空闲block队列
    AddressType blocks = RemainBlocks();
    AddressType totalBlocks = m_totalAllocatedBlocks.load();

    IOBINARY(ptr, WriteBinary, sizeof(AddressType), &blocks);
    IOBINARY(ptr, WriteBinary, sizeof(AddressType), &totalBlocks);

    // 2. 保存每个空闲block地址
    for (auto it = m_blockAddresses.unsafe_begin();
         it != m_blockAddresses.unsafe_end(); it++) {
        IOBINARY(ptr, WriteBinary, sizeof(AddressType), &(*it));
    }

    return ErrorCode::Success;
}
```

### 4.3 恢复流程

```cpp
ErrorCode LoadBlockPool(std::string prefix, ...) {
    // 1. 读取空闲block数量
    IOBINARY(ptr, ReadBinary, sizeof(AddressType), &blocks);
    IOBINARY(ptr, ReadBinary, sizeof(AddressType), &totalAllocated);

    // 2. 初始化位图
    m_available.Initialize(totalAllocated, blockSize, blockCapacity);

    // 3. 重建空闲队列
    for (int i = 0; i < blocks; i++) {
        IOBINARY(ptr, ReadBinary, sizeof(AddressType), &currBlockAddress);
        m_available.Insert(currBlockAddress);  // 标记为可用
        m_blockAddresses.push(currBlockAddress);
    }

    m_totalAllocatedBlocks.store(totalAllocated);
}
```

## 五、实践练习

### 练习1：计算存储需求

**问题**：假设有100万个128维float向量，head比例为20%，平均每个posting list包含5个向量，计算：

1. 需要多少个blocks？（PageSize=4KB）
2. 总共需要多少存储空间？

**解答**：
```cpp
// 总向量数
const int total_vectors = 1000000;

// Head向量数
const int head_vectors = 200000;

// 每个向量大小
const int vector_size = 128 * sizeof(float);  // 512 bytes

// 每个posting list大小
const int posting_size = 5 * vector_size;     // 2560 bytes

// 每个posting list需要的blocks
const int blocks_per_posting = (posting_size + PageSize - 1) / PageSize;  // 1

// 总blocks
const int total_blocks = 800000 * blocks_per_posting;  // 800000

// 总存储（包含head）
const int total_storage = total_vectors * vector_size;  // 512 MB
```

### 练习2：实现简单的Block分配器

**任务**：基于BlockController的设计，实现一个简化版：

```cpp
class SimpleBlockAllocator {
private:
    std::vector<bool> m_used;  // true表示已使用
    size_t m_totalBlocks;

public:
    SimpleBlockAllocator(size_t total)
        : m_totalBlocks(total), m_used(total, false) {}

    bool Allocate(size_t count, std::vector<size_t>& blocks) {
        // TODO: 实现分配逻辑
    }

    void Release(const std::vector<size_t>& blocks) {
        // TODO: 实现释放逻辑
    }
};
```

### 练习3：分析存储格式

**任务**：阅读`ExtraFileController::Put`方法，画出调用流程图

```
Put() →
  1. 计算需要的blocks
  2. 扩展BlockMapping（如果需要）
  3. 分配blocks
  4. 写入数据
  5. 更新mapping
  → 完成
```

## 六、总结与思考

### 关键要点

1. **Block映射**是连接逻辑和物理存储的桥梁
2. **Page对齐**对Direct I/O至关重要
3. **Checkpoint**保证数据一致性
4. **压缩技术**可以显著减少IO量

### 思考题

1. 为什么使用队列而不是栈来管理空闲blocks？
   - 提示：考虑碎片化

2. 如果系统崩溃时正好在写block，如何保证一致性？
   - 提示：WAL (Write-Ahead Log)

3. 如何检测和修复block泄漏？
   - 提示：定期扫描+引用计数

### 明天预告

明天我们将深入探讨：
- **异步IO的原理与实现**
- **Linux AIO vs io_uring**
- **Windows IOCP**
- **Batch IO优化技巧**

## 扩展阅读

- Linux O_DIRECT: https://man7.org/linux/man-pages/man2/open.2.html
- io_uring文档: https://unixism.net/loti/
- ZSTD压缩: https://github.com/facebook/zstd

---

**课程提醒**：存储格式是性能的基础，理解block管理机制对后续优化至关重要。建议在进入下一课之前，确保你理解了block的分配和释放流程。

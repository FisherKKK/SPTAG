# Day 12: 数据布局优化 - Data Layout & Structure Padding

## 课程目标

通过今天的学习，你将深入掌握：
1. 数据结构对缓存的影响
2. Structure Padding与Alignment
3. SoA vs AoS数据布局
4. 缓存友好的数据结构设计

## 一、缓存行基础

### 1.1 缓存行（Cache Line）

**现代CPU缓存结构**：

```
L1 Cache (32KB per core):
- Cache Line: 64 bytes
- 延迟: ~4 cycles
- 带宽: ~500 GB/s

L2 Cache (256KB per core):
- Cache Line: 64 bytes
- 延迟: ~12 cycles
- 带宽: ~200 GB/s

L3 Cache (共享):
- Cache Line: 64 bytes
- 延迟: ~40 cycles
- 带宽: ~100 GB/s

Main Memory:
- Page: 4KB
- 延迟: ~200 cycles
- 带宽: ~20-50 GB/s (DDR4)
```

### 1.2 缓存行失效示例

**问题代码**：

```cpp
// 差的数据布局: False Sharing
struct BadCache {
    int counter1;  // 4 bytes
    char padding[60];
    int counter2;  // 4 bytes
};

// 两个线程访问不同变量
// thread1: bad.counter1++;
// thread2: bad.counter2++;

// 问题: counter1和counter2可能在同一缓存行
// 导致: 缓存行在两个核心之间来回传输（False Sharing）
```

**优化后代码**：

```cpp
// 好的数据布局: 对齐到缓存行
struct alignas(64) GoodCache {
    int counter1;
    char padding1[60];

    // 第二个变量在独立的缓存行
};
alignas(64) int counter2;  // 独立的缓存行

// 现在两个线程可以并行更新，不会互相干扰
```

### 1.3 SPTAG中的缓存行对齐

**代码位置**: `AnnService/inc/Core/Common/Dataset.h` (推断)

```cpp
template<typename T>
class Dataset {
private:
    T* m_data;
    SizeType m_rows;
    SizeType m_cols;

public:
    // 确保数据对齐
    T* operator[](SizeType idx) {
        return m_data + idx * m_cols;
    }
};

// 使用示例
Dataset<float> vectors;
// vectors[0] 自然对齐到4字节边界
// 连续访问时充分利用缓存行预取
```

## 二、Structure Padding

### 2.1 内存对齐规则

**对齐要求**：

```cpp
struct Example {
    char c;     // 1 byte, offset 0
    // padding: 3 bytes (为了对齐int)
    int i;      // 4 bytes, offset 4
    short s;    // 2 bytes, offset 8
    // padding: 6 bytes (为了对齐double)
    double d;   // 8 bytes, offset 16
};

// sizeof(Example) = 24 bytes
// 但有用数据只有: 1+4+2+8 = 15 bytes
// 浪费: 9 bytes (38%)
```

### 2.2 手动优化布局

**代码位置**: `AnnService/inc/Core/Common/CommonUtils.h` (推断)

```cpp
// 优化前
struct VectorInfo {
    SizeType vid;        // 8 bytes
    float distance;      // 4 bytes
    bool deleted;        // 1 byte
    int padding;         // 插入的padding
    // 总计: 24+ bytes
};

// 优化后: 按大小排序字段
struct OptimizedVectorInfo {
    SizeType vid;        // 8 bytes
    double distance;     // 8 bytes (用double避免padding)
    bool deleted;        // 1 byte
    char padding[7];     // 显式padding
    // 总计: 24 bytes (无隐式padding)
};
```

### 2.3 位域优化

**代码示例**：

```cpp
// 优化前: 每个flag 1 byte
struct Flags {
    bool is_deleted;     // 1 byte
    bool is_head;        // 1 byte
    bool is_compressed;  // 1 byte
    bool is_dirty;       // 1 byte
    // 总计: 4 bytes
};

// 优化后: 使用位域
struct CompactFlags {
    unsigned is_deleted : 1;
    unsigned is_head : 1;
    unsigned is_compressed : 1;
    unsigned is_dirty : 1;
    unsigned reserved : 4;  // 保留位
    // 总计: 1 byte
};

// 进一步优化: 将多个flag打包到int
struct PackedFlags {
    uint32_t flags;
    enum {
        DELETED_MASK = 0x1,
        HEAD_MASK = 0x2,
        COMPRESSED_MASK = 0x4,
        DIRTY_MASK = 0x8
    };
};
```

## 三、AoS vs SoA

### 3.1 Array of Structures (AoS)

**传统布局**：

```cpp
struct Vector {
    float coords[128];  // 128维向量
};

Vector vectors[1000];

// 内存布局:
// [Vector0.coords[0..127]] [Vector1.coords[0..127]] ...

// 优点: 访问单个向量容易
// 缺点: 访问所有向量的第i维时，跳跃访问，缓存不友好
```

### 3.2 Structure of Arrays (SoA)

**优化布局**：

```cpp
struct SoAVectors {
    float coords_dim0[1000];  // 第0维的所有向量
    float coords_dim1[1000];  // 第1维的所有向量
    ...
    float coords_dim127[1000]; // 第127维的所有向量
};

// 内存布局:
// [所有向量的dim0] [所有向量的dim1] ...

// 优点: SIMD友好，连续访问同一维
// 缺点: 访问单个向量需要gather
```

### 3.3 SPTAG中的数据布局

**代码位置**: `AnnService/inc/Core/VectorSet.h` (推断)

```cpp
class BasicVectorSet {
private:
    ByteArray m_vectorData;
    SizeType m_dimension;
    SizeType m_count;

public:
    const void* GetVector(SizeType i) const {
        // AoS布局: 连续存储每个向量
        return (const void*)(m_vectorData.Data() + i * m_dimension * sizeof(T));
    }

    // SIMD优化的批量距离计算
    void ComputeDistancesSIMD(const void* target,
                             std::vector<float>& distances) {
        const T* target_vec = (const T*)target;
        const T* data = (const T*)m_vectorData.Data();

        // 对每个向量，使用SIMD计算距离
        #pragma omp parallel for
        for (SizeType i = 0; i < m_count; i++) {
            const T* vec = data + i * m_dimension;
            distances[i] = COMMON::DistanceUtils::ComputeL2Distance(
                target_vec, vec, m_dimension);
        }
    }
};
```

## 四、Posting List布局优化

### 4.1 紧凑存储

**代码位置**: `AnnService/src/Core/SPANN/ExtraFileController.cpp` (推断)

```cpp
// 优化前: 每个向量ID 8 bytes
struct PostingListV1 {
    SizeType vector_ids[];  // [VID1, VID2, ...]
    float vectors[];        // [Vec1, Vec2, ...]
};

// 优化后: 使用差值编码
struct PostingListV2 {
    SizeType base_vid;       // 基础VID
    uint32_t deltas[];       // 差值（4 bytes）
    float vectors[];         // 紧凑的向量数据
};

// 示例:
// 原始: [1000000, 1000001, 1000002, ...]
// V2: [1000000, 1, 1, ...]
// 节省: ~50% 存储
```

### 4.2 向量数据压缩

**代码位置**: `AnnService/inc/Core/SPANN/Options.h:81-87`

```cpp
class PostingListCompressor {
private:
    bool m_enableDeltaEncoding;
    bool m_enableDataCompression;
    int m_zstdCompressLevel;

public:
    std::string CompressPostingList(const std::vector<float*>& vectors) {
        // 1. Delta编码
        if (m_enableDeltaEncoding) {
            EncodeDeltas(vectors);
        }

        // 2. 量化到Uint8
        std::vector<uint8_t> quantized = Quantize(vectors);

        // 3. ZSTD压缩
        if (m_enableDataCompression) {
            return CompressWithZSTD(quantized, m_zstdCompressLevel);
        }

        return std::string((char*)quantized.data(),
                          quantized.size() * sizeof(uint8_t));
    }
};
```

## 五、预取优化

### 5.1 软件预取

**代码示例**：

```cpp
#include <xmmintrin.h>

void PrefetchVectors(const float* base, int num_vectors, int dim) {
    const size_t prefetch_distance = 4;  // 预取距离

    for (int i = 0; i < num_vectors; i++) {
        // 预取未来的向量
        if (i + prefetch_distance < num_vectors) {
            const float* future_vec = base + (i + prefetch_distance) * dim;
            _mm_prefetch((const char*)future_vec, _MM_HINT_T0);
        }

        // 处理当前向量
        const float* vec = base + i * dim;
        ProcessVector(vec);
    }
}
```

### 5.2 SPTAG中的预取

**代码位置**: `AnnService/inc/Core/Common/SIMDUtils.h` (推断)

```cpp
template<typename T>
class SIMDVectorProcessor {
public:
    static void ProcessBatch(const T* vectors, int count, int dim) {
        const int vector_size = dim * sizeof(T);
        const int cache_line_size = 64;

        for (int i = 0; i < count; i++) {
            // 计算预取地址
            const T* prefetch_addr = vectors + (i + 4) * dim;

            // 检查是否对齐到缓存行
            if (((uintptr_t)prefetch_addr % cache_line_size) == 0) {
                _mm_prefetch((const char*)prefetch_addr, _MM_HINT_T0);
            }

            // 处理当前向量
            ProcessVector(vectors + i * dim);
        }
    }
};
```

## 六、内存布局对IO的影响

### 6.1 IO对齐的影响

**代码位置**: `AnnService/inc/Helper/DiskIO.h:85-88`

```cpp
#ifdef SPDK
    m_pageBuffer.reset(
        static_cast<T*>(spdk_dma_zmalloc(
            sizeof(T) * m_pageBufferSize,
            PageSize,  // 对齐到4KB
            NULL)),
        [=](T* ptr) { spdk_free(ptr); });
#else
    m_pageBuffer.reset(
        static_cast<T*>(BLOCK_ALLOC(
            sizeof(T) * m_pageBufferSize,
            PageSize)),  // 对齐到4KB
        [=](T* ptr) { BLOCK_FREE(ptr, PageSize); });
#endif
```

**性能对比**：

```
未对齐IO:
- 读取跨越两个页: 2次IO操作
- 性能: ~50% 下降

对齐IO:
- 每次IO一个完整的页
- 性能: 最优
```

### 6.2 批量读写对齐

**代码示例**：

```cpp
class AlignedIOBatcher {
private:
    static const size_t ALIGNMENT = 4096;  // 4KB对齐
    std::vector<char*> m_buffers;

public:
    void PrepareBatch(int count, size_t size) {
        for (int i = 0; i < count; i++) {
            // 分配对齐的buffer
            void* ptr = nullptr;
            if (posix_memalign(&ptr, ALIGNMENT, size) != 0) {
                throw std::bad_alloc();
            }
            m_buffers.push_back((char*)ptr);
        }
    }

    void WriteBatch(int fd, const std::vector<uint64_t>& offsets) {
        struct iocb iocbs[count];
        struct io_event events[count];

        // 准备iocb
        for (int i = 0; i < count; i++) {
            memset(&iocbs[i], 0, sizeof(struct iocb));
            iocbs[i].aio_fildes = fd;
            iocbs[i].aio_buf = (uint64_t)m_buffers[i];
            iocbs[i].aio_nbytes = SIZE_TO_IO(size);
            iocbs[i].aio_offset = offsets[i];
            iocbs[i].aio_lio_opcode = IOCB_CMD_PWRITE;

            // 确保对齐
            assert(offsets[i] % ALIGNMENT == 0);
            assert(size % ALIGNMENT == 0);
        }

        // 提交批量IO
        io_submit(aio_ctx, count, iocbs);

        // 等待完成
        io_getevents(aio_ctx, count, count, events, NULL);
    }
};
```

## 七、实践练习

### 练习1: 缓存行分析

**任务**: 分析数据结构的缓存行占用

```cpp
void AnalyzeCacheLineUsage() {
    std::cout << "Cache line size: " << CACHE_LINE_SIZE << " bytes\n\n";

    // 测试1: 隔离变量
    struct Test1 {
        alignas(64) int a;
        alignas(64) int b;
    };
    std::cout << "Test1 (Isolated): " << sizeof(Test1) << " bytes\n";

    // 测试2: 紧凑排列
    struct Test2 {
        int a;
        int b;
    };
    std::cout << "Test2 (Packed): " << sizeof(Test2) << " bytes\n";

    // 测试3: 位域
    struct Test3 {
        uint32_t flags : 8;
        uint32_t vid : 24;
    };
    std::cout << "Test3 (Bitfield): " << sizeof(Test3) << " bytes\n";
}
```

### 练习2: False Sharing测试

**任务**: 测试False Sharing的性能影响

```cpp
struct BadCounter {
    std::atomic<int> counter1;
    std::atomic<int> counter2;
};

struct GoodCounter {
    alignas(64) std::atomic<int> counter1;
    alignas(64) std::atomic<int> counter2;
};

void BenchmarkCounters() {
    const int iterations = 10000000;

    // 测试Bad版本
    BadCounter bad;
    auto t1 = Now();
    std::thread t1([&]() { for (int i = 0; i < iterations; i++) bad.counter1++; });
    std::thread t2([&]() { for (int i = 0; i < iterations; i++) bad.counter2++; });
    t1.join(); t2.join();
    auto bad_time = Now() - t1;

    // 测试Good版本
    GoodCounter good;
    auto t2 = Now();
    std::thread t3([&]() { for (int i = 0; i < iterations; i++) good.counter1++; });
    std::thread t4([&]() { for (int i = 0; i < iterations; i++) good.counter2++; });
    t3.join(); t4.join();
    auto good_time = Now() - t2;

    std::cout << "Bad:  " << bad_time << " us\n";
    std::cout << "Good: " << good_time << " us\n";
    std::cout << "Speedup: " << (double)bad_time / good_time << "x\n";
}
```

### 练习3: SoA vs AoS性能

**任务**: 对比AoS和SoA在SIMD操作中的性能

```cpp
struct AoSVectors {
    float data[1000][128];
};

struct SoAVectors {
    float data[128][1000];
};

void BenchmarkLayouts() {
    AoSVectors aos;
    SoAVectors soa;

    // 初始化数据
    for (int i = 0; i < 1000; i++) {
        for (int j = 0; j < 128; j++) {
            float val = random_float();
            aos.data[i][j] = val;
            soa.data[j][i] = val;
        }
    }

    // AoS访问
    auto t1 = Now();
    for (int i = 0; i < 1000; i++) {
        ProcessVector(aos.data[i]);
    }
    auto aos_time = Now() - t1;

    // SoA访问（SIMD友好）
    auto t2 = Now();
    for (int dim = 0; dim < 128; dim++) {
        // 每次处理1000个向量的同一维
        ProcessDim(soa.data[dim], 1000);
    }
    auto soa_time = Now() - t2;

    std::cout << "AoS:  " << aos_time << " us\n";
    std::cout << "SoA:  " << soa_time << " us\n";
}
```

## 八、总结与思考

### 关键要点

1. **缓存行对齐**避免False Sharing
2. **Structure Padding**减少内存浪费
3. **SoA布局**更利于SIMD
4. **IO对齐**提升存储性能

### 思考题

1. 如何检测False Sharing？
   - 提示: perf、Cache Miss分析

2. SoA总是优于AoS吗？
   - 提示: 访问模式、SIMD利用率

3. 位域的缺点是什么？
   - 提示: 可读性、原子操作

### 明天预告

明天我们将深入探讨：
- **高级IO优化技术**
- **io_uring高级特性**
- **SPDK性能调优**
- **生产环境部署最佳实践**

## 扩展阅读

- [What Every Programmer Should Know About Memory](https://gist.github.com/fohristic/b7fad7636475dd815631d1929df7262)
- [False Sharing](https://en.wikipedia.org/wiki/False_sharing)
- [Data-Oriented Design](https://www.dataorienteddesign.com/dod-book/)

---

**课程提醒**: 数据布局优化是性能提升的隐形杀手，掌握缓存行对齐和SoA/AoS选择将让你的代码性能提升数倍。

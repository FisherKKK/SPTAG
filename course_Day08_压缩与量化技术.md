# Day 8: 压缩与量化技术 - 存储空间优化

## 课程目标

通过今天的学习，你将掌握：
1. 向量量化的基本原理
2. PQ (Product Quantization) 的实现
3. Delta编码的应用
4. ZSTD压缩在向量存储中的使用

## 一、向量量化基础

### 1.1 为什么需要量化？

**存储问题**：

```
原始向量（Float32）：
每个向量：128维 × 4字节 = 512字节
1亿向量：512字节 × 1亿 = 46.5GB

量化后（Uint8）：
每个向量：128维 × 1字节 = 128字节
1亿向量：128字节 × 1亿 = 11.9GB

压缩比：4x
```

### 1.2 量化方法对比

| 方法 | 比特/维度 | 精度损失 | 压缩比 | 计算开销 |
|------|----------|---------|--------|---------|
| Float32 | 32 | 无 | 1x | 低 |
| Float16 | 16 | 极小 | 2x | 低 |
| Uint8 | 8 | 小 | 4x | 中 |
| PQ-8 | 8 | 中 | 4x | 高 |
| OPQ-8 | 8 | 小 | 4x | 很高 |

**代码位置**: `AnnService/inc/Core/Common/IQuantizer.h`

```cpp
class IQuantizer {
public:
    // 量化向量
    virtual void QuantizeVector(const void* vector,
                               std::uint8_t* quantized) = 0;

    // 反量化向量
    virtual void ReconstructVector(const std::uint8_t* quantized,
                                   void* vector) = 0;

    // 计算量化后的距离
    virtual float CalculateDistance(const std::uint8_t* q1,
                                   const std::uint8_t* q2) = 0;

    virtual DimensionType ReconstructDim() const = 0;
};
```

## 二、Product Quantization (PQ)

### 2.1 PQ原理

**基本思想**：将高维向量分成多个子段，每个子段单独量化

```
128维向量：
[v1, v2, ..., v128]

分成8个子段（每段16维）：
Segment 0: [v1, ..., v16]  → Codebook 0 → Code 0
Segment 1: [v17, ..., v32] → Codebook 1 → Code 1
...
Segment 7: [v113, ..., v128] → Codebook 7 → Code 7

最终编码：[Code 0, Code 1, ..., Code 7] (8字节)
```

**Codebook训练**：

```
1. 随机选择训练样本
2. 对每个段，使用K-means聚类
3. 聚类中心作为codebook
4. 每个向量用最近的中心编码
```

### 2.2 PQ在SPTAG中的实现

**代码位置**: `AnnService/inc/Core/Common/PQQuantizer.h` (推断)

```cpp
template<typename T>
class PQQuantizer : public IQuantizer {
private:
    DimensionType m_originalDim;
    DimensionType m_numSubvectors;
    DimensionType m_subvectorDim;

    // Codebooks: [numSubvectors][K][subvectorDim]
    std::vector<std::vector<std::vector<float>>> m_codebooks;

    // K值（每个codebook的聚类数）
    int m_K;

public:
    void TrainCodebooks(const std::shared_ptr<VectorSet>& vectors,
                       int numSamples) {
        // 1. 随机采样
        std::vector<const T*> samples;
        RandomSample(vectors, numSamples, samples);

        // 2. 对每个子段训练codebook
        for (DimensionType seg = 0; seg < m_numSubvectors; seg++) {
            TrainSegmentCodebook(samples, seg);
        }
    }

    void QuantizeVector(const void* vector,
                       std::uint8_t* quantized) override {
        const T* vec = (const T*)vector;

        for (DimensionType seg = 0; seg < m_numSubvectors; seg++) {
            // 1. 提取子段
            DimensionType start = seg * m_subvectorDim;
            const T* segment = vec + start;

            // 2. 查找最近的codebook条目
            int minIdx = FindNearestCodebook(segment, seg);

            // 3. 存储编码
            quantized[seg] = (std::uint8_t)minIdx;
        }
    }

    void ReconstructVector(const std::uint8_t* quantized,
                          void* vector) override {
        T* vec = (T*)vector;

        for (DimensionType seg = 0; seg < m_numSubvectors; seg++) {
            // 1. 获取编码
            int codeIdx = quantized[seg];

            // 2. 从codebook复制
            const float* codebookEntry = m_codebooks[seg][codeIdx].data();
            DimensionType start = seg * m_subvectorDim;

            for (DimensionType i = 0; i < m_subvectorDim; i++) {
                vec[start + i] = (T)codebookEntry[i];
            }
        }
    }
};
```

### 2.3 PQ距离计算

**查找表优化**：

```cpp
class PQQuantizer {
public:
    // 预计算查询向量与所有codebook的距离
    std::vector<std::vector<float>> ComputeDistanceTable(const T* query) {
        // Table[numSubvectors][K]
        std::vector<std::vector<float>> table(m_numSubvectors);
        for (auto& t : table) t.resize(m_K);

        for (DimensionType seg = 0; seg < m_numSubvectors; seg++) {
            DimensionType start = seg * m_subvectorDim;
            const T* segment = query + start;

            for (int k = 0; k < m_K; k++) {
                // 计算与codebook[seg][k]的距离
                table[seg][k] = ComputeDistance(
                    segment,
                    m_codebooks[seg][k].data(),
                    m_subvectorDim
                );
            }
        }

        return table;
    }

    // 快速距离计算（使用查找表）
    float FastDistance(const std::uint8_t* quantized,
                      const std::vector<std::vector<float>>& table) {
        float dist = 0.0f;
        for (DimensionType seg = 0; seg < m_numSubvectors; seg++) {
            int codeIdx = quantized[seg];
            dist += table[seg][codeIdx];
        }
        return dist;
    }
};
```

## 三、Delta编码

### 3.1 Delta编码原理

**适用场景**：向量维度之间存在相关性

```
原始向量（Float32）：
[100.5, 102.3, 105.1, 108.9, ...]

Delta编码：
[100.5, 1.8, 2.8, 3.8, ...]  // 存储差值

如果差值范围小，可以用更少的比特表示
```

### 3.2 在SPANN中的应用

**代码位置**: `AnnService/inc/Core/SPANN/Options.h:81`

```cpp
bool m_enableDeltaEncoding;  // 是否启用Delta编码
```

**实现示例**：

```cpp
class DeltaEncoder {
public:
    void Encode(const float* input, std::uint8_t* output, int dim) {
        // 1. 存储第一个值（原始值）
        float prev = input[0];
        memcpy(output, &prev, sizeof(float));
        output += sizeof(float);

        // 2. 存储差值
        for (int i = 1; i < dim; i++) {
            float delta = input[i] - prev;

            // 如果差值小，用更少的比特
            if (fabs(delta) < 127.0f) {
                *output++ = (int8_t)delta;
            } else {
                // 标记和原始值
                *output++ = 0x80;  // 特殊标记
                memcpy(output, &input[i], sizeof(float));
                output += sizeof(float);
            }

            prev = input[i];
        }
    }

    void Decode(const std::uint8_t* input, float* output, int dim) {
        // 1. 读取第一个值
        memcpy(&output[0], input, sizeof(float));
        input += sizeof(float);

        // 2. 恢复差值
        for (int i = 1; i < dim; i++) {
            if (*input == 0x80) {
                // 原始值
                input++;
                memcpy(&output[i], input, sizeof(float));
                input += sizeof(float);
            } else {
                // Delta
                output[i] = output[i-1] + (int8_t)(*input++);
            }
        }
    }
};
```

## 四、ZSTD压缩

### 4.1 ZSTD基础

**ZSTD (Zstandard)** 是Facebook开源的高压缩比算法：

```
特性：
- 压缩速度：100-500 MB/s
- 解压速度：300-3000 MB/s
- 压缩比：3-10x（可配置）
- 流式压缩支持
```

### 4.2 在SPANN中的应用

**代码位置**: `AnnService/inc/Core/SPANN/Options.h:87`

```cpp
int m_zstdCompressLevel;  // ZSTD压缩级别（1-22）
```

**压缩示例**：

```cpp
#include <zstd.h>

class ZstdCompressor {
private:
    int m_level;

public:
    ZstdCompressor(int level = 3) : m_level(level) {}

    std::string Compress(const std::string& input) {
        // 1. 估算压缩后大小
        size_t maxCompressedSize = ZSTD_compressBound(input.size());

        // 2. 分配输出buffer
        std::string output;
        output.resize(maxCompressedSize);

        // 3. 压缩
        size_t compressedSize = ZSTD_compress(
            output.data(),
            maxCompressedSize,
            input.data(),
            input.size(),
            m_level
        );

        if (ZSTD_isError(compressedSize)) {
            throw std::runtime_error(ZSTD_getErrorName(compressedSize));
        }

        output.resize(compressedSize);
        return output;
    }

    std::string Decompress(const std::string& input,
                          size_t originalSize) {
        // 1. 分配输出buffer
        std::string output;
        output.resize(originalSize);

        // 2. 解压
        size_t result = ZSTD_decompress(
            output.data(),
            originalSize,
            input.data(),
            input.size()
        );

        if (ZSTD_isError(result)) {
            throw std::runtime_error(ZSTD_getErrorName(result));
        }

        return output;
    }
};
```

### 4.3 结合Posting List使用

**代码位置**: `AnnService/src/Core/SPANN/ExtraFileController.cpp` (推断)

```cpp
ErrorCode FileIO::Put(const SizeType key,
                      const std::string& value,
                      const std::chrono::microseconds& timeout,
                      std::vector<Helper::AsyncReadRequest>* reqs,
                      bool useCache) {
    // 1. 计算需要的blocks
    int blocks = (int)(((value.size() + PageSize - 1) >> PageSizeEx));

    // 2. 压缩（如果启用）
    std::string data_to_write;
    if (m_enableDataCompression) {
        ZstdCompressor compressor(m_zstdCompressLevel);
        data_to_write = compressor.Compress(value);
        blocks = (int)((data_to_write.size() + PageSize - 1) >> PageSizeEx);
    } else {
        data_to_write = value;
    }

    // 3. 写入SSD
    if (!m_pBlockController.WriteBlocks(postingSize + 1, blocks,
                                       data_to_write, timeout, reqs)) {
        return ErrorCode::DiskIOFail;
    }

    return ErrorCode::Success;
}

ErrorCode FileIO::Get(const SizeType key,
                      std::string* value,
                      const std::chrono::microseconds& timeout,
                      std::vector<Helper::AsyncReadRequest>* reqs,
                      bool useCache) {
    // 1. 从SSD读取
    std::string compressed;
    if (!m_pBlockController.ReadBlocks((AddressType*)At(key),
                                       &compressed, timeout, reqs)) {
        return ErrorCode::Fail;
    }

    // 2. 解压（如果需要）
    if (m_enableDataCompression) {
        ZstdCompressor compressor;
        *value = compressor.Decompress(compressed, expected_size);
    } else {
        *value = compressed;
    }

    return ErrorCode::Success;
}
```

## 五、压缩比与性能的平衡

### 5.1 压缩级别选择

```cpp
void ChooseCompressionLevel() {
    // 压缩级别越高，压缩比越大，但CPU开销也越大

    // 场景1: 写入密集型
    int level = 1;  // 低压缩，快速写入

    // 场景2: 读密集型
    int level = 3;  // 中等压缩，平衡

    // 场景3: 存储受限
    int level = 10; // 高压缩，节省空间
}
```

### 5.2 自适应压缩

```cpp
class AdaptiveCompressor {
private:
    std::map<int, double> m_compressTimeHistory;
    std::map<int, double> m_compressRatioHistory;

public:
    int ChooseLevel(const std::string& data) {
        int bestLevel = 3;
        double bestScore = 0;

        for (int level : {1, 3, 5, 7}) {
            // 快速测试
            auto start = std::chrono::high_resolution_clock::now();
            std::string compressed = TestCompress(data, level);
            auto duration = std::chrono::duration_cast<std::chrono::microseconds>(
                std::chrono::high_resolution_clock::now() - start).count();

            double ratio = (double)data.size() / compressed.size();
            double score = ratio / (duration / 1000.0);  // 性价比

            if (score > bestScore) {
                bestScore = score;
                bestLevel = level;
            }
        }

        return bestLevel;
    }
};
```

## 六、实践练习

### 练习1：实现简单的量化器

**任务**：实现一个8bit均匀量化器

```cpp
class UniformQuantizer {
public:
    void Quantize(const float* input, std::uint8_t* output, int dim) {
        // TODO: 实现均匀量化
        // 1. 找到最小值和最大值
        // 2. 线性映射到[0, 255]
    }

    void Dequantize(const std::uint8_t* input, float* output, int dim) {
        // TODO: 实现反量化
    }
};
```

### 练习2：测试PQ质量

**任务**：评估PQ量化的质量损失

```cpp
float TestPQQuality(const std::vector<std::vector<float>>& vectors,
                    const PQQuantizer& pq) {
    float total_error = 0.0f;

    for (const auto& vec : vectors) {
        // 量化
        std::vector<uint8_t> quantized;
        pq.QuantizeVector(vec.data(), quantized.data());

        // 反量化
        std::vector<float> reconstructed(vec.size());
        pq.ReconstructVector(quantized.data(), reconstructed.data());

        // 计算误差
        float error = ComputeMSE(vec, reconstructed);
        total_error += error;
    }

    return total_error / vectors.size();
}
```

### 练习3：压缩比测试

**任务**：测试不同压缩级别在向量数据上的效果

```cpp
void TestCompressionLevels(const std::vector<float>& vectors) {
    std::string data((char*)vectors.data(),
                     vectors.size() * sizeof(float));

    for (int level : {1, 3, 5, 10, 15}) {
        ZstdCompressor compressor(level);

        auto start = std::chrono::high_resolution_clock::now();
        std::string compressed = compressor.Compress(data);
        auto compress_time = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - start).count();

        double ratio = (double)data.size() / compressed.size();

        std::cout << "Level " << level << ": "
                  << "Ratio=" << ratio << "x, "
                  << "Time=" << compress_time << "ms\n";
    }
}
```

## 七、总结与思考

### 关键要点

1. **量化**可以显著减少存储需求
2. **PQ**是高维向量最有效的压缩方法
3. **Delta编码**利用数据相关性
4. **ZSTD**提供可配置的压缩比/性能平衡

### 思考题

1. PQ和OPQ的主要区别是什么？
   - 提示：训练方式、旋转

2. 量化后的距离计算如何优化？
   - 提示：查找表

3. 压缩会增加搜索延迟吗？
   - 提示：解压开销、缓存命中率

### 明天预告

明天我们将深入探讨：
- **LRU缓存设计与实现**
- **多级缓存架构**
- **缓存命中率优化**
- **Write-back策略**

## 扩展阅读

- [Product Quantization论文](https://lear.inrialpes.fr/people/jegou/papers/Jegou2011PQ.pdf)
- [ZSTD文档](https://github.com/facebook/zstd)
- SPTAG量化器：`AnnService/inc/Core/Common/PQQuantizer.h`

---

**课程提醒**：量化和压缩是大规模向量系统的必备技术，理解它们将为你在存储成本和性能之间找到最佳平衡点。

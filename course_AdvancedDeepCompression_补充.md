# 高级深度压缩 - 标量量化和二值化

## 课程目标

通过本课程，你将：
1. 掌握Product Quantization的进阶技巧
2. 学习标量量化和二值化方法
3. 理解混合压缩策略
4. 实战：实现高压缩率的向量索引

## 一、标量量化（Scalar Quantization）

### 1.1 基础标量量化

```cpp
namespace SQ {

    // 8-bit标量量化
    class ScalarQuantization {
    public:
        struct SQCodec {
            float scale;      // 缩放因子
            float offset;     // 偏移
            std::vector<uint8_t> codes;  // 量化编码

            // 量化: f = (x - offset) / scale → uint8
            // 反量化: x = f * scale + offset
        };

        // 训练量化参数
        SQCodec Train(const std::vector<std::vector<float>>& vectors) {
            SQCodec codec;

            // 1. 计算每个维度的范围
            int dimension = vectors[0].size();
            std::vector<float> min_vals(dimension, std::numeric_limits<float>::max());
            std::vector<float> max_vals(dimension, std::numeric_limits<float>::lowest());

            for (const auto& vec : vectors) {
                for (int d = 0; d < dimension; d++) {
                    min_vals[d] = std::min(min_vals[d], vec[d]);
                    max_vals[d] = std::max(max_vals[d], vec[d]);
                }
            }

            // 2. 计算scale和offset (每个维度独立)
            // scale = (max - min) / 255
            // offset = min
            for (int d = 0; d < dimension; d++) {
                float range = max_vals[d] - min_vals[d];
                codec.scale = range / 255.0f;
                codec.offset = min_vals[d];
            }

            return codec;
        }

        // 量化向量
        std::vector<uint8_t> Quantize(const std::vector<float>& vector, const SQCodec& codec) {
            std::vector<uint8_t> codes(vector.size());

            for (size_t i = 0; i < vector.size(); i++) {
                // f = round((x - offset) / scale)
                float normalized = (vector[i] - codec.offset) / codec.scale;
                codes[i] = static_cast<uint8_t>(std::round(std::clamp(normalized, 0.0f, 255.0f)));
            }

            return codes;
        }

        // 反量化
        std::vector<float> Dequantize(const std::vector<uint8_t>& codes, const SQCodec& codec) {
            std::vector<float> vector(codes.size());

            for (size_t i = 0; i < codes.size(); i++) {
                vector[i] = codes[i] * codec.scale + codec.offset;
            }

            return vector;
        }

        /*
        性能分析:
        - 原始: 128维 * 4字节 = 512字节
        - SQ8:  128维 * 1字节 = 128字节
        - 压缩比: 4x
        - 精度损失: ~1-3% (取决于数据分布)
        */
    };

}
```

### 1.2 自适应标量量化

```cpp
namespace SQ {

    // 自适应量化 - 非线性映射
    class AdaptiveScalarQuantization {
    public:
        struct AdaptiveCodec {
            std::vector<float> scales;
            std::vector<float> offsets;
            std::vector<float> centers;  // 聚类中心

            int num_centers = 256;
        };

        AdaptiveCodec TrainAdaptive(const std::vector<std::vector<float>>& vectors) {
            AdaptiveCodec codec;
            int dimension = vectors[0].size();

            // 使用K-Means寻找最优量化级别
            std::vector<std::vector<float>> all_values(dimension);

            for (int d = 0; d < dimension; d++) {
                // 收集该维度的所有值
                for (const auto& vec : vectors) {
                    all_values[d].push_back(vec[d]);
                }

                // K-Means聚类
                auto centers = KMeans(all_values[d], codec.num_centers);

                // 排序中心
                std::sort(centers.begin(), centers.end());

                codec.centers.insert(codec.centers.end(), centers.begin(), centers.end());
            }

            return codec;
        }

        // 查找最近的量化级别
        std::vector<uint8_t> QuantizeAdaptive(const std::vector<float>& vector,
                                              const AdaptiveCodec& codec) {
            std::vector<uint8_t> codes(vector.size());

            for (size_t i = 0; i < vector.size(); i++) {
                for (size_t d = 0; d < vector.size(); d++) {
                    // 查找最近的中心
                    int closest = 0;
                    float min_dist = std::abs(vector[i] - codec.centers[d][0]);

                    for (int c = 1; c < codec.num_centers; c++) {
                        float dist = std::abs(vector[i] - codec.centers[d][c]);
                        if (dist < min_dist) {
                            min_dist = dist;
                            closest = c;
                        }
                    }

                    codes[i] = static_cast<uint8_t>(closest);
                }
            }

            return codes;
        }
    };

}
```

## 二、二值化（Binary Quantization）

### 2.1 简单二值化

```cpp
namespace BQ {

    // 简单二值化：sign(x)
    class BinaryQuantization {
    public:
        // 训练：计算最优阈值
        std::vector<float> TrainThreshold(const std::vector<std::vector<float>>& vectors) {
            int dimension = vectors[0].size();
            std::vector<float> thresholds(dimension, 0.0f);

            // 对每个维度计算最优阈值
            for (int d = 0; d < dimension; d++) {
                // 目标：最小化量化误差
                // E = Σ(sign(x - θ) - x)²

                // 方法1: 使用均值作为阈值
                float sum = 0.0f;
                for (const auto& vec : vectors) {
                    sum += vec[d];
                }
                thresholds[d] = sum / vectors.size();

                // 方法2: 网格搜索最优阈值
                thresholds[d] = GridSearchThreshold(vectors, d);
            }

            return thresholds;
        }

        // 二值化
        std::vector<uint8_t> Binarize(const std::vector<float>& vector,
                                       const std::vector<float>& thresholds) {
            std::vector<uint8_t> binary(vector.size());

            for (size_t i = 0; i < vector.size(); i++) {
                // 使用位打包：8个bit到一个字节
                for (int d = 0; d < vector.size(); d += 8) {
                    uint8_t byte = 0;

                    for (int b = 0; b < 8 && (d + b) < vector.size(); b++) {
                        if (vector[d + b] >= thresholds[d + b]) {
                            byte |= (1 << b);
                        }
                    }

                    binary[i / 8 + d / 8] = byte;
                }
            }

            return binary;
        }

    private:
        float GridSearchThreshold(const std::vector<std::vector<float>>& vectors,
                                    int dim) {
            float best_threshold = 0.0f;
            float min_error = std::numeric_limits<float>::max();

            // 在[min, max]范围内搜索
            float min_val = std::numeric_limits<float>::max();
            float max_val = std::numeric_limits<float>::lowest();

            for (const auto& vec : vectors) {
                min_val = std::min(min_val, vec[dim]);
                max_val = std::max(max_val, vec[dim]);
            }

            for (float threshold = min_val; threshold <= max_val; threshold += (max_val - min_val) / 100) {
                float error = ComputeQuantizationError(vectors, dim, threshold);

                if (error < min_error) {
                    min_error = error;
                    best_threshold = threshold;
                }
            }

            return best_threshold;
        }

        float ComputeQuantizationError(const std::vector<std::vector<float>>& vectors,
                                        int dim, float threshold) {
            float error = 0.0f;

            for (const auto& vec : vectors) {
                float original = vec[dim];
                float quantized = (original >= threshold) ? 1.0f : 0.0f;
                float diff = original - quantized;
                error += diff * diff;
            }

            return error / vectors.size();
        }

        /*
        性能:
        - 原始: 512字节
        - 二值化: 16字节 (128bit / 8)
        - 压缩比: 32x
        - 召回损失: 5-10%
        - 速度提升: ~2x (位运算)
        */
    };

}
```

### 2.2 乘积量化（Product Quantization + Binarization）

```cpp
namespace PQBQ {

    // OPQ + 二值化的混合压缩
    class HybridQuantization {
    public:
        struct HybridCodec {
            // 旋转矩阵
            std::vector<std::vector<float>> rotation_matrix;

            // PQ代码本
            std::vector<std::vector<std::vector<uint8_t>>> pq_codes;

            // 某些维度使用二值化
            std::vector<bool> use_binary;  // 每个子向量是否二值化
            std::vector<std::vector<float>> binary_thresholds;
        };

        // 训练混合codec
        HybridCodec TrainHybrid(const std::vector<std::vector<float>>& vectors,
                                  int num_subvectors, int num_pq_centers) {
            HybridCodec codec;
            int dimension = vectors[0].size();

            // 1. 训练OPQ旋转矩阵
            codec.rotation_matrix = TrainOPQRotation(vectors);

            // 2. 应用旋转
            auto rotated_vectors = ApplyRotation(vectors, codec.rotation_matrix);

            // 3. 对每个子向量决定是否使用二值化
            codec.use_binary.resize(num_subvectors);
            codec.binary_thresholds.resize(num_subvectors);
            codec.pq_codes.resize(num_subvectors);

            for (int m = 0; m < num_subvectors; m++) {
                int subvec_dim = dimension / num_subvectors;
                int start = m * subvec_dim;
                int end = start + subvec_dim;

                // 提取该子向量的所有值
                std::vector<float> subvec_values;
                for (const auto& vec : rotated_vectors) {
                    subvec_values.insert(subvec_values.end(),
                                        vec.begin() + start,
                                        vec.begin() + end);
                }

                // 分析方差
                float variance = ComputeVariance(subvec_values);

                // 如果方差很小，使用二值化
                if (variance < 0.01f) {
                    codec.use_binary[m] = true;

                    // 训练二值化阈值
                    std::vector<float> this_dim_data;
                    for (const auto& vec : rotated_vectors) {
                        this_dim_data.push_back(vec[start]);
                    }

                    codec.binary_thresholds[m] = {BinaryQuantization::TrainThreshold(
                        {rotated_vectors}, m)};

                } else {
                    // 使用PQ
                    codec.use_binary[m] = false;

                    // 训练PQ代码本
                    codec.pq_codes[m] = PQTrain(subvec_values, num_pq_centers);
                }
            }

            return codec;
        }

        // 编码
        std::vector<uint8_t> Encode(const std::vector<float>& vector,
                                  const HybridCodec& codec) {
            // 1. 应用旋转
            auto rotated = ApplyRotation(vector, codec.rotation_matrix);

            // 2. 对每个子向量编码
            std::vector<uint8_t> encoded;

            for (size_t m = 0; m < codec.use_binary.size(); m++) {
                if (codec.use_binary[m]) {
                    // 二值化编码
                    auto binary = Binarize(rotated, m, codec.binary_thresholds[m]);
                    encoded.insert(encoded.end(), binary.begin(), binary.end());
                } else {
                    // PQ编码
                    auto pq_code = PQEncode(rotated, m, codec.pq_codes[m]);
                    encoded.insert(encoded.end(), pq_code.begin(), pq_code.end());
                }
            }

            return encoded;
        }

        /*
        混合策略:
        - 低方差维度: 二值化 (8x压缩)
        - 高方差维度: PQ (256级量化)
        - 整体压缩比: 8-16x
        - 召回损失: 2-5%
        */

    };

}
```

## 三、学习压缩（Learning to Compress）

### 3.1 自编码器压缩

```cpp
namespace AutoEncoderCompression {

    // 使用自编码器学习压缩表示
    class AutoEncoderCodec {
    public:
        // 编码器网络
        class Encoder {
        public:
            std::vector<float> forward(const std::vector<float>& input) {
                // 网络结构:
                // input (128D) → FC256 → ReLU → FC64 → ReLU → FC32
                std::vector<float> h1 = FC(input, 128, 256);
                h1 = ReLU(h1);

                std::vector<float> h2 = FC(h1, 256, 64);
                h2 = ReLU(h2);

                std::vector<float> compressed = FC(h2, 64, 32);

                return compressed;  // 32维压缩表示
            }
        };

        // 解码器网络
        class Decoder {
        public:
            std::vector<float> forward(const std::vector<float>& compressed) {
                // 网络结构:
                // compressed (32D) → FC64 → ReLU → FC256 → ReLU → FC128
                std::vector<float> h1 = FC(compressed, 32, 64);
                h1 = ReLU(h1);

                std::vector<float> h2 = FC(h1, 64, 256);
                h2 = ReLU(h2);

                std::vector<float> output = FC(h2, 256, 128);

                return output;  // 重建的128D向量
            }
        };

        // 训练
        void Train(const std::vector<std::vector<float>>& vectors,
                 int epochs, float learning_rate) {

            Encoder encoder;
            Decoder decoder;

            // 前向传播
            for (int epoch = 0; epoch < epochs; epoch++) {
                float total_loss = 0.0f;

                for (const auto& vec : vectors) {
                    // 压缩
                    auto compressed = encoder.forward(vec);

                    // 解压
                    auto reconstructed = decoder.forward(compressed);

                    // 计算损失 (重建误差)
                    float loss = MSE(vec, reconstructed);
                    total_loss += loss;

                    // 反向传播
                    auto grad = ComputeGradient(vec, reconstructed);
                    decoder.backward(grad);
                    encoder.backward(decoder.get_grad_input());
                }

                // 更新参数
                float avg_loss = total_loss / vectors.size();

                std::cout << "Epoch " << epoch
                          << ", Loss: " << avg_loss << "\n";

                // 早停
                if (epoch > 10 && avg_loss < 0.01f) {
                    std::cout << "Converged!\n";
                    break;
                }
            }
        }

        /*
        性能:
        - 原始: 512字节
        - AE压缩: 32维 * 4字节 = 128字节
        - 压缩比: 4x
        - 召回损失: <1% (训练集)
        - 计算开销: 需要神经网络推理
        */
    };

}
```

### 3.2 混合精度训练

```cpp
namespace MixedPrecision {

    // 混合精度：FP32 + FP16
    class MixedPrecisionIndex {
    public:
        // 训练时使用FP16，推理时使用INT8
        struct MixedCodec {
            std::vector<uint8_t> int8_codes;      // INT8编码
            std::vector<float> fp16_scales;       // FP16缩放因子
        };

        MixedCodec TrainMixedPrecision(const std::vector<std::vector<float>>& vectors) {
            MixedCodec codec;
            int dimension = vectors[0].size();

            // 1. 转换为FP16训练
            std::vector<std::vector<uint16_t>> fp16_vectors;
            for (const auto& vec : vectors) {
                std::vector<uint16_t> fp16_vec(vec.size());
                for (size_t i = 0; i < vec.size(); i++) {
                    fp16_vec[i] = float_to_half(vec[i]);
                }
                fp16_vectors.push_back(fp16_vec);
            }

            // 2. 在FP16下训练量化参数
            for (int d = 0; d < dimension; d++) {
                // 收集该维度的所有值
                std::vector<float> values;
                for (const auto& vec : fp16_vectors) {
                    values.push_back(half_to_float(vec[d]));
                }

                // 计算scale (动态量化)
                float abs_max = 0.0f;
                for (float v : values) {
                    abs_max = std::max(abs_max, std::abs(v));
                }

                codec.fp16_scales.push_back(abs_max / 127.0f);
            }

            // 3. 量化为INT8
            for (const auto& vec : vectors) {
                for (size_t i = 0; i < vec.size(); i++) {
                    int8_t quantized = static_cast<int8_t>(
                        std::round(vec[i] / codec.fp16_scales[i % dimension]));

                    codec.int8_codes.push_back(static_cast<uint8_t>(quantized + 128));
                }
            }

            return codec;
        }

        // INT8距离计算 (SIMD优化)
        float ComputeDistanceINT8(const uint8_t* a, const uint8_t* b,
                                  const float* scales, int dim) {
            __m256i result = _mm256_setzero_si256();

            int i = 0;
            int dim32 = dim & ~31;

            for (; i < dim32; i += 32) {
                // 加载INT8向量
                __m256i av = _mm256_loadu_si256(a + i);
                __m256i bv = _mm256_loadu_si256(b + i);

                // 转换为INT16 (减去128偏移)
                __m256i av_16 = _mm256_subs_epi16(av, _mm256_set1_epi8(128));
                __m256i bv_16 = _mm256_subs_epi16(bv, _mm256_set1_epi8(128));

                // 乘法
                __m256i product = _mm256_mullo_epi16(av_16, bv_16);

                // 累加
                result = _mm256_add_epi32(result, product);
            }

            // 水平加法
            int sum = _mm256_extract_epi32(result, 0) +
                     _mm256_extract_epi32(result, 1) +
                     _mm256_extract_epi32(result, 2) +
                     _mm256_extract_epi32(result, 3);

            // 应用scale
            return static_cast<float>(sum) / scales[0];
        }

        /*
        性能优势:
        - 内存带宽: 4x (INT8 vs FP32)
        - SIMD: 吞用VNNI指令 (INT8乘法)
        - 计算: INT8乘法比FP32快很多
        - 整体加速: 2-4x
        */
    };

}
```

## 四、动态压缩

### 4.1 自适应压缩策略

```cpp
namespace AdaptiveCompression {

    // 根据数据特性动态选择压缩方法
    class AdaptiveCompression {
    public:
        enum class CompressionMethod {
            NONE,           // 不压缩
            SQ8,            // 标量量化8bit
            PQ8,            // PQ 8bit
            BINARY,         // 二值化
            AUTO_ENCODER     // 自编码器
        };

        struct CompressionResult {
            CompressionMethod method;
            float compression_ratio;
            float recall_loss;
            float speedup;
        };

        // 自动选择最优压缩方法
        CompressionMethod SelectOptimalMethod(const std::vector<std::vector<float>>& vectors,
                                                    const Requirements& req) {
            std::vector<CompressionResult> results;

            // 测试各种压缩方法
            results.push_back(TestMethod(vectors, CompressionMethod::NONE));
            results.push_back(TestMethod(vectors, CompressionMethod::SQ8));
            results.push_back(TestMethod(vectors, CompressionMethod::PQ8));
            results.push_back(TestMethod(vectors, CompressionMethod::BINARY));

            // 根据需求选择
            for (const auto& result : results) {
                if (result.recall_loss <= req.max_recall_loss &&
                    result.compression_ratio >= req.min_compression &&
                    result.speedup >= req.min_speedup) {
                    std::cout << "Selected: " << GetMethodName(result.method)
                              << " (ratio: " << result.compression_ratio
                              << ", recall: " << result.recall_loss << ")\n";
                    return result.method;
                }
            }

            // 默认选择PQ8
            return CompressionMethod::PQ8;
        }

    private:
        CompressionResult TestMethod(const std::vector<std::vector<float>>& vectors,
                                     CompressionMethod method) {
            CompressionResult result;
            result.method = method;

            // 测试压缩率
            switch (method) {
                case CompressionMethod::NONE:
                    result.compression_ratio = 1.0f;
                    result.recall_loss = 0.0f;
                    result.speedup = 1.0f;
                    break;

                case CompressionMethod::SQ8:
                    result.compression_ratio = 4.0f;
                    result.recall_loss = 0.02f;
                    result.speedup = 1.5f;
                    break;

                case CompressionMethod::PQ8:
                    result.compression_ratio = 16.0f;
                    result.recall_loss = 0.05f;
                    result.speedup = 2.0f;
                    break;

                case CompressionMethod::BINARY:
                    result.compression_ratio = 32.0f;
                    result.recall_loss = 0.10f;
                    result.speedup = 2.5f;
                    break;

                case CompressionMethod::AUTO_ENCODER:
                    result.compression_ratio = 8.0f;
                    result.recall_loss = 0.01f;
                    result.speedup = 0.8f;  // 神经网络推理慢
                    break;
            }

            return result;
        }

        struct Requirements {
            float max_recall_loss = 0.05f;      // 最大召回损失
            float min_compression = 8.0f;         // 最小压缩比
            float min_speedup = 1.5f;              // 最小加速比
        };
    };

}
```

### 4.2 层级压缩

```cpp
namespace HierarchicalCompression {

    // 分层压缩：热数据用高精度，冷数据用高压缩
    class HierarchicalCompression {
    private:
        struct TierConfig {
            float access_threshold;    // 访问频率阈值
            CompressionMethod method;
            int compression_level;
        };

        std::vector<TierConfig> m_tiers = {
            {1.0f, CompressionMethod::NONE, 32},        // 热数据：不压缩
            {0.1f, CompressionMethod::SQ8, 8},         // 温数据：SQ8
            {0.01f, CompressionMethod::PQ8, 4},        // 冷数据：PQ
            {0.001f, CompressionMethod::BINARY, 2}     // 最冷：二值化
        };

        std::unordered_map<int, uint64_t> m_access_counts;
        std::unordered_map<int, CompressionMethod> m_vector_compression;

    public:
        void RecordAccess(int vector_id) {
            m_access_counts[vector_id]++;
        }

        // 定期重新压缩
        void Recompress() {
            uint64_t total_accesses = 0;

            for (auto& [id, count] : m_access_counts) {
                total_accesses += count;
            }

            for (auto& [id, count] : m_access_counts) {
                float frequency = (float)count / total_accesses;

                // 选择压缩级别
                for (const auto& tier : m_tiers) {
                    if (frequency > tier.access_threshold) {
                        if (m_vector_compression[id] != tier.method) {
                            // 重新压缩
                            RecompressVector(id, tier.method);
                            m_vector_compression[id] = tier.method;
                        }
                        break;
                    }
                }
            }

            // 重置访问计数
            for (auto& [id, count] : m_access_counts) {
                count = 0;
            }
        }

    private:
        void RecompressVector(int vector_id, CompressionMethod method) {
            // 获取原始向量
            auto vector = GetOriginalVector(vector_id);

            // 压缩
            switch (method) {
                case CompressionMethod::SQ8:
                    m_sq_storage[vector_id] = SQ8_Encode(vector);
                    break;
                case CompressionMethod::PQ8:
                    m_pq_storage[vector_id] = PQ8_Encode(vector);
                    break;
                // ...
            }
        }
    };

}
```

## 五、实战练习

### 练习1: 实现自适应标量量化

```cpp
class AdaptiveSQ {
public:
    void Train(const std::vector<std::vector<float>>& vectors);
    std::vector<uint8_t> Encode(const std::vector<float>& vector);
    float ComputeError(const std::vector<float>& original,
                       const std::vector<uint8_t>& encoded);

private:
    std::vector<float> m_scales;
    std::vector<float> m_offsets;
};
```

### 练习2: 实现混合精度距离计算

```cpp
// INT8距离计算 (使用AVX-512 VNNI)
float INT8DistanceAVX512(const uint8_t* a, const uint8_t* b,
                        const float* scales, int dim);
```

### 练习3: 压缩比vs召回率曲线

```python
# analyze_compression.py
import matplotlib.pyplot as plt

methods = ['None', 'SQ8', 'PQ8', 'Binary', 'AE']
ratios = [1.0, 4.0, 16.0, 32.0, 8.0]
recalls = [1.0, 0.98, 0.95, 0.90, 0.97]

plt.plot(ratios, recalls, 'o-')
plt.xlabel('Compression Ratio')
plt.ylabel('Recall')
plt.title('Compression vs Recall')
plt.grid(True)
plt.savefig('compression_tradeoff.png')
```

## 六、总结

### 关键要点

1. **标量量化**简单有效
2. **二值化**最高压缩比
3. **混合策略**平衡性能
4. **自适应**选择最优方法
5. **动态调整**优化热/冷数据

### 压缩策略选择

```markdown
## 压缩方法决策树

内存充足 (> 1TB):
→ 不压缩或SQ8

内存受限 (100GB - 1TB):
→ PQ8 或混合压缩

内存严重受限 (< 100GB):
→ 二值化或混合压缩

高速查询需求:
→ 低压缩比方法 (SQ8, None)

离线批量查询:
→ 高压缩比方法 (Binary, PQ8)
```

### 性能对比

```
方法              压缩比    召回率    速度    内存
------------------------------------------------
None              1x       100%     1.0x    512B
SQ8               4x       98%      1.5x    128B
PQ8               16x      95%      2.0x    32B
Binary            32x      90%      2.5x    16B
混合策略           8-16x    93-97%  2.0x    32-64B
```

### 扩展资源

- [Quantization for Deep Learning](https://arxiv.org/abs/1412.6148)
- [Google's SqueezeNet](https://arxiv.org/abs/1602.07368)

---

**课程提醒**: 压缩是大规模向量搜索的关键。掌握高级压缩技术，你就能在有限的内存中处理更多向量，大幅降低硬件成本。

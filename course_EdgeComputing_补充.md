# 边缘计算向量搜索 - 资源受限环境优化

## 课程目标

通过本课程，你将：
1. 理解边缘计算场景特点
2. 掌握资源受限优化技术
3. 学习模型压缩与部署
4. 实战：构建边缘向量搜索系统

## 一、边缘计算概述

### 1.1 边缘 vs 云端

```cpp
/*
边缘计算特征:

资源限制:
- CPU: 低功耗 (ARM Cortex-A, 4-8核)
- 内存: 1-4GB (共享GPU/视频)
- 存储: 16-64GB eMMC/UFS
- 网络: 4G/5G/WiFi (不稳定)

优势:
- 低延迟: 本地处理 <10ms
- 隐私: 数据不出设备
- 可靠性: 离线工作
- 成本: 节省带宽

挑战:
- 计算能力弱
- 内存有限
- 功耗敏感
- 散热受限

典型设备:
- 树莓派 4B: 4核ARM, 4GB RAM
- NVIDIA Jetson Nano: 4核ARM + 128 CUDA核心
- 手机: 8核ARM + NPU
- IoT网关: 低功耗x86/ARM
*/
```

### 1.2 边缘向量搜索应用

```cpp
namespace EdgeComputing {

    // 边缘应用场景
    enum class EdgeApplication {
        // 智能摄像头
        // - 人脸识别 (本地数据库)
        // - 行为分析
        SmartCamera,

        // 无人零售
        // - 商品识别
        // - 顾客轨迹追踪
        UnmannedRetail,

        // 自动驾驶
        // - 障碍物检测
        // - 路径规划
        AutonomousDriving,

        // 工业检测
        // - 缺陷识别
        // - 质量控制
        IndustrialInspection,

        // 智能音箱
        // - 语音唤醒
        // - 本地指令识别
        SmartSpeaker
    };

    // 边缘设备能力分级
    enum class EdgeTier {
        // 极轻量: <1GB RAM, MCU
        // - 微控制器
        // - 极简算法
        Tiny,

        // 轻量: 1-2GB RAM
        // - 树莓派 Zero
        // - 量化模型
        Light,

        // 标准: 2-4GB RAM
        // - 树莓派 4B
        // - 压缩索引
        Standard,

        // 高端: 4-8GB RAM + NPU/GPU
        // - Jetson Nano
        // - 完整模型
        HighEnd
    };

}
```

## 二、资源受限优化

### 2.1 内存优化

```cpp
namespace EdgeOptimization {

    // 内存约束优化
    class MemoryConstrainedIndex {
    public:
        /*
        ------------------------------------------------
        内存优化策略:
        ------------------------------------------------

        1. 向量量化
        - FP32 → INT8 (4x压缩)
        - FP32 → Binary (32x压缩)

        2. 索引压缩
        - PQ (Product Quantization)
        - IVF (倒排文件)
        - 图剪枝 (减少边数)

        3. 内存布局
        - 紧凑数据结构
        - 消除padding
        - 位域压缩

        4. 动态加载
        - 热数据常驻
        - 冷数据按需加载
        - LRU缓存
        */

        // 紧凑向量存储
        template<typename T>
        class CompactVectorStorage {
        public:
            // 传统: 128维 FP32 = 512字节
            // 优化: 128维 INT8 = 128字节 (4x压缩)
            // 极限: 128维 Binary = 16字节 (32x压缩)

            void StoreVectors(const std::vector<std::vector<float>>& vectors) {
                size_t dim = vectors[0].size();
                size_t count = vectors.size();

                // 选择压缩级别
                if (memory_budget_mb_ < 100) {
                    // 极度受限: Binary
                    StoreBinary(vectors);
                }
                else if (memory_budget_mb_ < 500) {
                    // 中等受限: INT8
                    StoreINT8(vectors);
                }
                else {
                    // 宽裕: FP16
                    StoreFP16(vectors);
                }
            }

        private:
            void StoreBinary(const std::vector<std::vector<float>>& vectors) {
                // 二值化
                for (const auto& vec : vectors) {
                    std::vector<uint8_t> binary_vec;
                    size_t dim = vec.size();

                    // 每8个维度压缩为1字节
                    for (size_t i = 0; i < dim; i += 8) {
                        uint8_t byte = 0;
                        for (size_t j = 0; j < 8 && i + j < dim; j++) {
                            if (vec[i + j] > 0) {
                                byte |= (1 << j);
                            }
                        }
                        binary_vec.push_back(byte);
                    }

                    binary_vectors_.push_back(binary_vec);
                }
            }

            void StoreINT8(const std::vector<std::vector<float>>& vectors) {
                // 量化到INT8
                for (const auto& vec : vectors) {
                    std::vector<int8_t> quantized;
                    for (float v : vec) {
                        quantized.push_back(static_cast<int8_t>(std::round(v * 127)));
                    }
                    int8_vectors_.push_back(quantized);
                }
            }

            void StoreFP16(const std::vector<std::vector<float>>& vectors) {
                // FP16压缩
                for (const auto& vec : vectors) {
                    std::vector<uint16_t> fp16;
                    for (float v : vec) {
                        uint16_t half = FloatToHalf(v);
                        fp16.push_back(half);
                    }
                    fp16_vectors_.push_back(fp16);
                }
            }

            uint16_t FloatToHalf(float f) {
                // FP32 → FP16 转换
                // 简化实现
                uint32_t i = *reinterpret_cast<uint32_t*>(&f);
                uint16_t s = (i >> 16) & 0x8000;
                int32_t e = ((i >> 23) & 0xff) - 127 + 15;
                uint16_t m = (i >> 13) & 0x3ff;

                if (e <= 0 || e >= 30) {
                    // 特殊值
                    return s | ((e < 0) ? 0 : 0x7c00);
                }

                return s | (e << 10) | m;
            }

            std::vector<std::vector<uint8_t>> binary_vectors_;
            std::vector<std::vector<int8_t>> int8_vectors_;
            std::vector<std::vector<uint16_t>> fp16_vectors_;
            size_t memory_budget_mb_;
        };

    };

}
```

### 2.2 计算优化

```cpp
namespace EdgeOptimization {

    // 计算约束优化
    class ComputeConstrainedSearch {
    public:
        /*
        ------------------------------------------------
        计算优化策略:
        ------------------------------------------------

        1. NEON SIMD (ARM)
        - 128-bit并行
        - 4x FP32 或 16x INT8

        2. 近似计算
        - 降低精度
        - 早期退出
        - 采样搜索

        3. 异构计算
        - CPU + NPU
        - GPU加速
        - DSP卸载

        4. 算法简化
        - 减少搜索宽度
        - 降低候选数量
        - 牺牲精度换速度
        */

        // NEON优化的距离计算
        float EuclideanDistanceNEON(const float* a, const float* b, int dim) {
            #ifdef __ARM_NEON
            // ARM NEON SIMD
            float32x4_t sum = vdupq_n_f32(0.0f);

            int i = 0;
            for (; i + 4 <= dim; i += 4) {
                float32x4_t av = vld1q_f32(&a[i]);
                float32x4_t bv = vld1q_f32(&b[i]);
                float32x4_t diff = vsubq_f32(av, bv);
                float32x4_t sq = vmulq_f32(diff, diff);
                sum = vaddq_f32(sum, sq);
            }

            // 水平求和
            float result[4];
            vst1q_f32(result, sum);
            float total = result[0] + result[1] + result[2] + result[3];

            // 处理剩余元素
            for (; i < dim; i++) {
                float diff = a[i] - b[i];
                total += diff * diff;
            }

            return std::sqrt(total);
            #else
            // 标量版本
            float sum = 0;
            for (int i = 0; i < dim; i++) {
                float diff = a[i] - b[i];
                sum += diff * diff;
            }
            return std::sqrt(sum);
            #endif
        }

        // INT8距离计算 (NEON加速)
        int16_t EuclideanDistanceINT8NEON(const int8_t* a, const int8_t* b, int dim) {
            #ifdef __ARM_NEON
            int8x16_t sum = vdupq_n_s8(0);

            int i = 0;
            for (; i + 16 <= dim; i += 16) {
                int8x16_t av = vld1q_s8(&a[i]);
                int8x16_t bv = vld1q_s8(&b[i]);
                int8x16_t diff = vsubq_s8(av, bv);
                // 需要手动展开乘法或使用指令
                sum = vaddq_s8(sum, diff);
            }

            // 求和
            int16_t result[8];
            int8x8_t sum_low = vget_low_s8(sum);
            int8x8_t sum_high = vget_high_s8(sum);

            // ... 简化处理
            return 0;
            #else
            int sum = 0;
            for (int i = 0; i < dim; i++) {
                int diff = a[i] - b[i];
                sum += diff * diff;
            }
            return static_cast<int16_t>(std::sqrt(sum));
            #endif
        }

        // 早期退出优化
        float EarlyExitDistance(const float* a, const float* b, int dim,
                               float threshold) {
            float sum = 0;
            const int check_interval = 16;

            for (int i = 0; i < dim; i++) {
                float diff = a[i] - b[i];
                sum += diff * diff;

                // 每N个维度检查是否超过阈值
                if ((i + 1) % check_interval == 0) {
                    if (sum > threshold * threshold) {
                        // 提前退出，肯定不是最近邻
                        return std::numeric_limits<float>::max();
                    }
                }
            }

            return std::sqrt(sum);
        }

        // 自适应精度
        std::vector<Result> AdaptiveSearch(const std::vector<float>& query,
                                          int top_k,
                                          float time_budget_ms) {
            auto start = std::chrono::high_resolution_clock::now();

            // 根据时间预算调整搜索精度
            if (time_budget_ms < 10.0f) {
                // 极快: 粗略搜索
                return CoarseSearch(query, top_k);
            }
            else if (time_budget_ms < 50.0f) {
                // 快速: 中等精度
                return MediumSearch(query, top_k);
            }
            else {
                // 充裕: 高精度
                return FineSearch(query, top_k);
            }
        }

    private:
        std::vector<Result> CoarseSearch(const std::vector<float>& query, int k) {
            // 使用低精度索引
            // 二值化 + Hamming距离
            return {};
        }

        std::vector<Result> MediumSearch(const std::vector<float>& query, int k) {
            // INT8量化
            return {};
        }

        std::vector<Result> FineSearch(const std::vector<float>& query, int k) {
            // FP16或FP32
            return {};
        }
    };

}
```

### 2.3 功耗优化

```cpp
namespace EdgeOptimization {

    // 功耗优化策略
    class PowerOptimization {
    public:
        /*
        ------------------------------------------------
        功耗优化策略:
        ------------------------------------------------

        1. DVFS (Dynamic Voltage and Frequency Scaling)
        - 降低CPU频率
        - 牺牲性能换功耗

        2. 核心休眠
        - 关闭不用的核心
        - CPU隔离

        3. 批量处理
        - 聚合请求
        - 减少唤醒次数

        4. 硬件加速
        - 使用NPU/GPU
        - CPU休眠

        5. 算法优化
        - 减少计算量
        - 提前退出
        */

        // 树莓派功耗控制
        void ConfigureDVFS() {
            /*
            /sys/devices/system/cpu/cpufreq/策略

            governors:
            - performance: 最高频率
            - powersave: 最低频率
            - ondemand: 按需调整
            - conservative: 平滑调整
            */

            // 读取当前governor
            std::ifstream governor("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor");
            std::string current;
            governor >> current;

            // 设置为powersave模式
            std::ofstream gov_file("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor");
            gov_file << "powersave";

            // 或设置为固定频率
            // echo 600000 > /sys/devices/system/cpu/cpu0/cpufreq/scaling_sets_freq
        }

        // CPU核心隔离
        void IsolateCores() {
            /*
            隔离CPU核心，专用于向量搜索

            步骤:
            1. 内核参数: isolcpus=2-3
            2. 中断亲和性
            3. 任务绑定
            */

            // 设置进程亲和性
            cpu_set_t cpuset;
            CPU_ZERO(&cpuset);
            CPU_SET(2, &cpuset);  // 绑定到CPU 2
            CPU_SET(3, &cpuset);

            pthread_setaffinity_np(pthread_self(), sizeof(cpuset), &cpuset);
        }

        // 功耗感知调度
        void PowerAwareScheduling() {
            /*
            根据电池状态调整策略

            电池充足: 高性能模式
            电池低: 节能模式
            */

            int battery_level = GetBatteryLevel();

            if (battery_level > 50) {
                // 高性能
                SetHighPerformance();
            }
            else if (battery_level > 20) {
                // 平衡
                SetBalanced();
            }
            else {
                // 节能
                SetPowerSaving();
            }
        }

    private:
        int GetBatteryLevel() {
            // 读取电池容量
            std::ifstream capacity("/sys/class/power_supply/battery/capacity");
            int level;
            capacity >> level;
            return level;
        }

        void SetHighPerformance() {
            // 设置performance governor
            // 启用所有核心
        }

        void SetBalanced() {
            // ondemand governor
            // 部分核心
        }

        void SetPowerSaving() {
            // powersave governor
            // 最少核心
            // 降低精度
        }
    };

}
```

## 三、模型压缩与部署

### 3.1 量化感知训练

```cpp
namespace ModelCompression {

    // 量化感知训练
    class QuantizationAwareTraining {
    public:
        /*
        ------------------------------------------------
        量化方法:
        ------------------------------------------------

        1. 训练后量化 (PTQ)
        - 训练FP32模型
        - 校准量化参数
        - 转换为INT8
        - 简单但精度损失

        2. 量化感知训练 (QAT)
        - 训练时模拟量化
        - 调整模型适应量化
        - 更高精度
        - 复杂但效果好

        3. 混合精度
        - 部分层FP16
        - 部分层INT8
        - 平衡精度和性能
        */

        // INT8量化
        struct INT8Quantizer {
            float scale;
            int8_t zero_point;

            // 计算量化参数
            void Calibrate(const std::vector<float>& weights) {
                // Min-Max校准
                float min_w = *std::min_element(weights.begin(), weights.end());
                float max_w = *std::max_element(weights.begin(), weights.end());

                // scale = (max - min) / 255
                scale = (max_w - min_w) / 255.0f;
                zero_point = static_cast<int8_t>(-min_w / scale);
            }

            // 量化
            int8_t Quantize(float fp32) {
                int32_t q = static_cast<int32_t>(std::round(fp32 / scale)) + zero_point;
                return static_cast<int8_t>(std::clamp(q, -128, 127));
            }

            // 反量化
            float Dequantize(int8_t int8) {
                return (static_cast<float>(int8) - zero_point) * scale;
            }
        };

        // 量化向量索引
        class QuantizedVectorIndex {
        public:
            void BuildIndex(const std::vector<std::vector<float>>& vectors) {
                for (const auto& vec : vectors) {
                    INT8Quantizer quantizer;
                    quantizer.Calibrate(vec);

                    std::vector<int8_t> quantized;
                    for (float v : vec) {
                        quantized.push_back(quantizer.Quantize(v));
                    }

                    quantized_vectors_.push_back({
                        quantized,
                        quantizer.scale,
                        quantizer.zero_point
                    });
                }
            }

            // INT8距离计算
            float ComputeDistance(const std::vector<int8_t>& a,
                                 const std::vector<int8_t>& b,
                                 float scale) {
                // Hamming距离 (近似)
                int hamming = 0;
                for (size_t i = 0; i < a.size(); i++) {
                    if (a[i] != b[i]) {
                        hamming++;
                    }
                }

                return hamming * scale;
            }

        private:
            struct QuantizedVector {
                std::vector<int8_t> data;
                float scale;
                int8_t zero_point;
            };

            std::vector<QuantizedVector> quantized_vectors_;
        };

    };

}
```

### 3.2 知识蒸馏

```cpp
namespace ModelCompression {

    // 知识蒸馏: 大模型 → 小模型
    class KnowledgeDistillation {
    public:
        /*
        知识蒸馏原理:

        Teacher: 大模型 (FP32, 高精度)
        Student: 小模型 (INT8, 压缩)

        Loss = α * CrossEntropy(Student, HardLabel) +
               (1-α) * CrossEntropy(Student, SoftLabel)

        其中:
        - HardLabel: 真实标签
        - SoftLabel: Teacher输出 / Temperature

        Temperature: 软化概率分布
        - T > 1: 分布更平滑
        - T = 1: 原始分布
        - T < 1: 更尖锐
        */

        // 训练Student模型
        void TrainStudent(const Model& teacher,
                         Model& student,
                         const std::vector<float>& train_data) {

            float temperature = 2.0f;
            float alpha = 0.5f;  // 蒸馏损失权重

            for (const auto& x : train_data) {
                // Teacher预测 (软标签)
                auto teacher_logits = teacher.Predict(x);
                auto teacher_soft = Softmax(teacher_logits / temperature);

                // Student预测
                auto student_logits = student.Predict(x);
                auto student_soft = Softmax(student_logits / temperature);
                auto student_hard = Softmax(student_logits);

                // 蒸馏损失
                float distill_loss = CrossEntropy(student_soft, teacher_soft);

                // 硬标签损失
                float hard_loss = CrossEntropy(student_hard, GetTrueLabel(x));

                // 总损失
                float total_loss = alpha * distill_loss + (1 - alpha) * hard_loss;

                // 反向传播更新Student
                student.Backward(total_loss);
            }
        }

        // 在线蒸馏: 持续学习
        void OnlineDistillation() {
            /*
            边缘设备场景:
            - 在云端训练Teacher
            - 部署到边缘Student
            - 定期更新Student
            - 利用边缘数据微调
            */
        }

    private:
        std::vector<float> Softmax(const std::vector<float>& logits) {
            std::vector<float> probs(logits.size());
            float max_logit = *std::max_element(logits.begin(), logits.end());

            float sum = 0;
            for (float l : logits) {
                sum += std::exp(l - max_logit);
            }

            for (size_t i = 0; i < logits.size(); i++) {
                probs[i] = std::exp(logits[i] - max_logit) / sum;
            }

            return probs;
        }

        float CrossEntropy(const std::vector<float>& pred,
                          const std::vector<float>& target) {
            float loss = 0;
            for (size_t i = 0; i < pred.size(); i++) {
                loss -= target[i] * std::log(pred[i] + 1e-8f);
            }
            return loss;
        }

        std::vector<float> GetTrueLabel(const std::vector<float>& x) {
            return {};
        }

        struct Model {
            std::vector<float> Predict(const std::vector<float>& x) {
                return {};
            }

            void Backward(float loss) {
            }
        };
    };

}
```

## 四、实战案例

### 4.1 树莓派向量搜索

```cpp
namespace RaspberryPi {

    // 树莓派 4B 规格:
    // - CPU: Broadcom BCM2711, Quad core Cortex-A72 (ARM v8) @ 1.5GHz
    // - GPU: VideoCore VI
    // - RAM: 1GB/2GB/4GB/8GB LPDDR4-3200
    // - 网络: Gigabit Ethernet, 2.4GHz/5GHz WiFi
    // - 功耗: 5V/3A (15W)

    class RaspberryPiVectorSearch {
    public:
        void Initialize() {
            // 1. 检测硬件
            DetectHardware();

            // 2. 配置NEON
            EnableNEON();

            // 3. 配置内存
            ConfigureMemory();

            // 4. 加载压缩索引
            LoadCompressedIndex();
        }

        std::vector<int> Search(const std::vector<float>& query,
                               int top_k) {
            // 1. 动态选择算法
            if (battery_level_ < 20) {
                // 低电量: 二值化搜索
                return BinarySearch(query, top_k);
            }
            else if (memory_available_mb_ < 256) {
                // 内存不足: IVF
                return IVFSearch(query, top_k);
            }
            else {
                // 充足资源: HNSW
                return HNSWSearch(query, top_k);
            }
        }

    private:
        void DetectHardware() {
            // 读取CPU信息
            std::ifstream cpuinfo("/proc/cpuinfo");
            std::string line;
            while (std::getline(cpuinfo, line)) {
                if (line.find("Revision") != std::string::npos) {
                    // 识别树莓派版本
                }
            }

            // 检测NEON支持
            #ifdef __ARM_NEON
            has_neon_ = true;
            #endif
        }

        void EnableNEON() {
            // NEON已在编译时启用
            // 运行时可检查特性
        }

        void ConfigureMemory() {
            // 读取可用内存
            std::ifstream meminfo("/proc/meminfo");
            std::string line;
            while (std::getline(meminfo, line)) {
                if (line.find("MemAvailable") != std::string::npos) {
                    // 解析内存
                }
            }
        }

        void LoadCompressedIndex() {
            // 加载INT8量化索引
            // 或二值化索引
        }

        std::vector<int> BinarySearch(const std::vector<float>& query, int k) {
            // 极快但低精度
            // Hamming距离
            return {};
        }

        std::vector<int> IVFSearch(const std::vector<float>& query, int k) {
            // 倒排文件搜索
            // 平衡精度和速度
            return {};
        }

        std::vector<int> HNSWSearch(const std::vector<float>& query, int k) {
            // NSW/HNSW图搜索
            // 高精度但慢
            return {};
        }

        bool has_neon_ = false;
        int battery_level_ = 100;
        int memory_available_mb_ = 1024;
    };

}
```

### 4.2 Jetson Nano部署

```cpp
namespace Jetson {

    // NVIDIA Jetson Nano 规格:
    // - CPU: Quad-core ARM Cortex-A57 @ 1.43 GHz
    // - GPU: 128-core NVIDIA Maxwell
    // - RAM: 4GB 64-bit LPDDR4
    // - 存储: 16GB eMMC 5.1
    // - 功耗: 5W/10W
    // - AI性能: 472 GFLOPS (FP16)

    class JetsonNanoVectorSearch {
    public:
        void Initialize() {
            // 1. 初始化CUDA
            CUDAInitialize();

            // 2. 创建GPU索引
            CreateGPUIndex();

            // 3. 配置功耗模式
            SetPowerMode();
        }

        // GPU加速搜索
        std::vector<int> SearchGPU(const std::vector<float>& query,
                                  int top_k) {
            // 1. 拷贝查询到GPU
            float* d_query;
            cudaMalloc(&d_query, query.size() * sizeof(float));
            cudaMemcpy(d_query, query.data(), query.size() * sizeof(float),
                      cudaMemcpyHostToDevice);

            // 2. GPU搜索
            int* d_results;
            cudaMalloc(&d_results, top_k * sizeof(int));

            VectorSearchGPU<<<1, 128>>>(d_query, d_results, top_k);

            // 3. 拷贝结果回CPU
            std::vector<int> results(top_k);
            cudaMemcpy(results.data(), d_results, top_k * sizeof(int),
                      cudaMemcpyDeviceToHost);

            cudaFree(d_query);
            cudaFree(d_results);

            return results;
        }

        // 功耗优化
        void SetPowerMode() {
            // Jetson有两种功耗模式:
            // - 5W:节能模式
            // - 10W:最大性能模式

            // 设置为5W模式
            system("sudo nvpmodel -m 0");

            // 或设置为10W模式
            // system("sudo nvpmodel -m 1");

            // 查看当前模式
            // sudo nvpmodel -q
        }

        // Jetson API (jetson-inference)
        void UseJetsonInference() {
            /*
            NVIDIA提供的推理库:
            - tensorRT: 高性能推理
            - vision: 计算机视觉
            - cudaOpticalFlow: 光流
            */
        }

    private:
        void CUDAInitialize() {
            cudaSetDevice(0);
        }

        void CreateGPUIndex() {
            // 在GPU上构建索引
        }

        __global__ void VectorSearchGPU(const float* query,
                                       int* results,
                                       int top_k) {
            // CUDA kernel实现
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **边缘计算**: 资源受限，低延迟
2. **内存优化**: 量化、压缩、动态加载
3. **计算优化**: NEON SIMD、早期退出
4. **功耗优化**: DVFS、核心隔离
5. **模型压缩**: 量化、蒸馏

### 设备对比

| 设备 | CPU | RAM | GPU | 典型应用 |
|------|-----|-----|-----|----------|
| 树莓派 Zero | 1核 | 512MB | 无 | 传感器节点 |
| 树莓派 4B | 4核 | 4GB | VideoCore | 网关、摄像头 |
| Jetson Nano | 4核 | 4GB | 128核 Maxwell | 嵌入式AI |
| 手机 | 8核 | 6-8GB | NPU | AR/VR |

### 边缘优化清单

- [ ] 测量资源限制
- [ ] 选择合适量化精度
- [ ] 启用SIMD加速
- [ ] 优化内存布局
- [ ] 配置功耗模式
- [ ] 实施动态策略
- [ ] 持续监控性能

### 扩展资源

- [ARM NEON Programmer's Guide](https://developer.arm.com/documentation/dht0002/a/)
- [NVIDIA Jetson Nano](https://developer.nvidia.com/embedded/jetson-nano)
- [TensorRT](https://developer.nvidia.com/tensorrt)
- [TFLite Micro](https://www.tensorflow.org/lite/microcontrollers)

---

**课程提醒**: 边缘计算的核心是"恰到好处"的优化。不够优化导致性能差，过度优化浪费资源。需要根据实际设备能力、应用场景和功耗预算来平衡。

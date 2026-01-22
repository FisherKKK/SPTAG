# FPGA/ASIC硬件加速 - 定制化计算

## 课程目标

通过本课程，你将：
1. 理解FPGA/ASIC加速原理
2. 掌握HLS硬件设计方法
3. 学习向量计算硬件架构
4. 实战：构建FPGA加速的向量搜索

## 一、硬件加速基础

### 1.1 为什么需要FPGA/ASIC？

```cpp
/*
性能层次结构 (从慢到快):

CPU (通用处理器):
- 顺序执行，分支预测开销
- 缓存层次多，延迟高
- 灵活但效率低
- 向量搜索: 10K QPS

GPU (并行处理器):
- SIMT架构，大规模并行
- 内存带宽高
- 适合密集计算
- 向量搜索: 100K QPS

FPGA (现场可编程门阵列):
- 定制化数据通路
- 流水线并行
- 超低延迟
- 向量搜索: 500K QPS

ASIC (专用集成电路):
- 完全定制
- 最高能效
- 一次性成本高
- 向量搜索: 1M+ QPS

关键优势:
- 流水线并行: 每个时钟周期处理多个数据
- 位宽优化: 自定义精度 (INT4/INT8/INT16)
- 片上存储: 超低延迟访问
- 硬件加速器: 专用距离计算单元
*/
```

### 1.2 FPGA架构

```cpp
namespace FPGA {

    // FPGA基本架构
    class FPGAArchitecture {
    public:
        /*
        ------------------------------------------------
        FPGA结构:
        ------------------------------------------------

        CLB (Configurable Logic Block): 可配置逻辑块
        - LUT (Look-Up Table): 查找表，实现任意逻辑
        - FF (Flip-Flop): 触发器，存储状态
        - Carry Chain: 快速进位链

        DSP Slice: 数字信号处理单元
        - 乘法器: 25x18 或 27x18
        - 累加器: 48位
        - 预加器/乘累加

        BRAM (Block RAM): 片上块存储
        - 容量: 18Kb 或 36Kb
        - 双端口，可配置为真双端口
        - 延迟: 1-2个时钟周期

        URAM (UltraRAM): 超大块存储
        - 容量: 288Kb
        - 适合大规模存储

        高速收发器:
        - PCIe Gen3/4/5
        - 100G/200G Ethernet
        - DDR4/HBM控制器

        示例: Xilinx Alveo U250
        - CLB: 1.3M Logic Cells
        - DSP: 5920 DSP48E2
        - BRAM: 43.5 Mb
        - HBM: 16 GB (4堆栈)
        - PCIe: Gen3 x16
        */

        // FPGA设计流程
        void DesignFlow() {
            // 1. 高层综合 (HLS)
            // C/C++ → RTL (Verilog/VHDL)

            // 2. 逻辑综合
            // RTL → 网表

            // 3. 布局布线 (Place & Route)
            // 网表 → 物理布局

            // 4. 比特流生成
            // → FPGA配置文件
        }
    };

}
```

## 二、HLS硬件设计

### 2.1 距离计算加速

```cpp
namespace HLS {

    // HLS: High-Level Synthesis
    // 从C++代码生成硬件

    // 欧氏距离计算 (优化版)
    void EuclideanDistance(
        const float* vec_a,     // 输入向量A
        const float* vec_b,     // 输入向量B
        float* distance,        // 输出距离
        const int dim           // 向量维度
    ) {
        // HLS优化指令 (编译器pragma)

        // Pipeline: 流水线化，每个时钟启动新计算
        #pragma HLS PIPELINE II=1
        // II = Initiation Interval, II=1表示每个时钟周期处理一次

        // Array Partition: 数组分块，增加并行访问端口
        #pragma HLS ARRAY_PARTITION variable=vec_a cyclic factor=4
        #pragma HLS ARRAY_PARTITION variable=vec_b cyclic factor=4

        float sum = 0;
        for (int i = 0; i < dim; i++) {
            #pragma HLS UNROLL factor=4
            // Unroll: 循环展开，4次计算并行

            float diff = vec_a[i] - vec_b[i];
            sum += diff * diff;
        }

        *distance = sqrt(sum);
    }

    // 生成的硬件:
    // - 4个减法器并行
    // - 4个乘法器并行
    // - 3级加法树 (4输入 → 2输入 → 1输入)
    // - 1个平方根单元
    // 延迟: ~dim/4 + 3 个时钟周期

    // 余弦相似度 (优化版)
    void CosineSimilarity(
        const float* vec_a,
        const float* vec_b,
        float* similarity,
        const int dim
    ) {
        #pragma HLS PIPELINE II=1

        float dot_product = 0;
        float norm_a = 0;
        float norm_b = 0;

        for (int i = 0; i < dim; i++) {
            #pragma HLS UNROLL factor=4

            dot_product += vec_a[i] * vec_b[i];
            norm_a += vec_a[i] * vec_a[i];
            norm_b += vec_b[i] * vec_b[i];
        }

        float norm = sqrt(norm_a * norm_b);
        *similarity = dot_product / norm;
    }
}

// 资源使用估算 (Xilinx VU9P):
// - LUT: ~5000
// - FF: ~8000
// - DSP: 8 (4个乘法器x2)
// - BRAM: 0 (全用寄存器)
// 延迟: 128维向量 → 32个时钟周期 @ 300MHz = ~0.1μs
```

### 2.2 向量搜索流水线

```cpp
namespace HLS {

    // 完整的ANN搜索流水线
    template<int DIM, int TOP_K>
    class VectorSearchKernel {
    public:

        void Search(
            const float* query_vector,       // 查询向量 [DIM]
            const float* database,           // 数据库 [N x DIM]
            const int N,                     // 数据库大小
            float* distances,               // 输出: 距离数组 [N]
            int* indices,                   // 输出: Top-K索引 [TOP_K]
            const int ef_search             // 搜索宽度
        ) {
            // 片上存储优化
            float query_buf[DIM];
            #pragma HLS ARRAY_PARTITION variable=query_buf cyclic factor=16

            // 1. 加载查询向量到片上存储
            LoadQuery:
            for (int i = 0; i < DIM; i++) {
                #pragma HLS PIPELINE II=1
                query_buf[i] = query_vector[i];
            }

            // 2. 批量计算距离 (流水线化)
            ComputeDistances:
            for (int i = 0; i < N; i++) {
                #pragma HLS PIPELINE II=1

                float dist = 0;
                ComputeSingleDistance:
                for (int j = 0; j < DIM; j++) {
                    #pragma HLS UNROLL factor=16

                    float diff = query_buf[j] - database[i * DIM + j];
                    dist += diff * diff;
                }

                distances[i] = dist;
            }

            // 3. Top-K选择 (基于排序网络)
            TopKSelection:
            float top_distances[TOP_K];
            int top_indices[TOP_K];
            #pragma HLS ARRAY_PARTITION variable=top_distances complete
            #pragma HLS ARRAY_PARTITION variable=top_indices complete

            // 初始化为最大值
            for (int k = 0; k < TOP_K; k++) {
                #pragma HLS UNROLL
                top_distances[k] = 1e30f;
                top_indices[k] = -1;
            }

            // 插入排序
            for (int i = 0; i < N; i++) {
                #pragma HLS PIPELINE II=1

                float dist = distances[i];

                // 找到插入位置
                int insert_pos = -1;
                CompareAndFind:
                for (int k = 0; k < TOP_K; k++) {
                    #pragma HLS UNROLL
                    if (dist < top_distances[k]) {
                        insert_pos = k;
                        break;
                    }
                }

                // 移位并插入
                if (insert_pos >= 0) {
                    ShiftAndInsert:
                    for (int k = TOP_K - 1; k > insert_pos; k--) {
                        #pragma HLS UNROLL
                        top_distances[k] = top_distances[k - 1];
                        top_indices[k] = top_indices[k - 1];
                    }
                    top_distances[insert_pos] = dist;
                    top_indices[insert_pos] = i;
                }
            }

            // 4. 写回结果
            WriteResults:
            for (int k = 0; k < TOP_K; k++) {
                #pragma HLS UNROLL
                distances[k] = top_distances[k];
                indices[k] = top_indices[k];
            }
        }

        // 性能估算:
        // 假设 DIM=128, N=1M, TOP_K=100
        // - 加载查询: 128周期
        // - 计算距离: 1M周期 (流水线II=1)
        // - Top-K选择: 1M周期 (流水线II=1)
        // - 总延迟: ~2M周期 @ 300MHz = 6.67ms
        // - 吞吐量: ~150K QPS (单核)
    };

}
```

### 2.3 HNSW图遍历加速

```cpp
namespace HLS {

    // HNSW图搜索的FPGA实现
    class HNSWSearchKernel {
    public:

        struct GraphNode {
            int neighbors[32];      // 邻居列表
            float vector[128];      // 节点向量
            int level;              // 层级
        };

        void GreedySearch(
            const GraphNode* graph,         // 图数据 (HBM)
            const int* entry_points,        // 每层的入口点
            const float* query_vector,      // 查询向量
            int* result,                    // 输出: 最近邻索引
            const int num_nodes,            // 节点数量
            const int num_layers,           // 层数
            const int ef                    // 搜索宽度
        ) {
            // 片上缓存最近访问的节点
            GraphNode node_cache[256];
            #pragma HLS ARRAY_PARTITION variable=node_cache cyclic factor=4

            // 从顶层开始搜索
            int current_node = entry_points[num_layers - 1];

            // 逐层向下
            SearchLayer:
            for (int layer = num_layers - 1; layer >= 0; layer--) {
                #pragma HLS LOOP_FLATTEN

                // 当前层的候选集 (优先队列)
                float candidate_dists[ef];
                int candidate_nodes[ef];
                #pragma HLS ARRAY_PARTITION variable=candidate_dists cyclic factor=4
                #pragma HLS ARRAY_PARTITION variable=candidate_nodes cyclic factor=4

                // 初始化候选集
                for (int i = 0; i < ef; i++) {
                    #pragma HLS UNROLL
                    candidate_dists[i] = 1e30f;
                    candidate_nodes[i] = -1;
                }

                // 贪婪搜索
                int visited[1024];  // 访问标记
                int visited_count = 0;

                GreedyStep:
                for (int iter = 0; iter < num_nodes; iter++) {
                    #pragma HLS PIPELINE II=2

                    // 检查缓存
                    bool in_cache = false;
                    GraphNode* node_ptr = nullptr;

                    CheckCache:
                    for (int i = 0; i < 256; i++) {
                        #pragma HLS UNROLL
                        if (node_cache[i].neighbors[0] == current_node) {
                            in_cache = true;
                            node_ptr = &node_cache[i];
                            break;
                        }
                    }

                    // 缓存未命中，从HBM加载
                    if (!in_cache) {
                        GraphNode node = graph[current_node];

                        // 替换缓存中的某个位置 (LRU)
                        int cache_idx = iter % 256;
                        node_cache[cache_idx] = node;
                        node_ptr = &node_cache[cache_idx];
                    }

                    // 计算到查询向量的距离
                    float dist = 0;
                    ComputeDistance:
                    for (int d = 0; d < 128; d++) {
                        #pragma HLS UNROLL factor=16
                        float diff = query_vector[d] - node_ptr->vector[d];
                        dist += diff * diff;
                    }

                    // 检查邻居
                    bool found_better = false;
                    CheckNeighbors:
                    for (int i = 0; i < 32; i++) {
                        #pragma HLS UNROLL factor=4

                        int neighbor = node_ptr->neighbors[i];
                        if (neighbor < 0) break;

                        // 检查是否已访问
                        bool was_visited = false;
                        CheckVisited:
                        for (int v = 0; v < visited_count && v < 1024; v++) {
                            #pragma HLS UNROLL
                            if (visited[v] == neighbor) {
                                was_visited = true;
                                break;
                            }
                        }

                        if (was_visited) continue;

                        // 标记访问
                        if (visited_count < 1024) {
                            visited[visited_count++] = neighbor;
                        }

                        // 计算邻居距离 (从HBM或缓存)
                        GraphNode neighbor_node = graph[neighbor];
                        float neighbor_dist = 0;
                        for (int d = 0; d < 128; d++) {
                            #pragma HLS UNROLL factor=8
                            float diff = query_vector[d] - neighbor_node.vector[d];
                            neighbor_dist += diff * diff;
                        }

                        // 更新最近邻
                        if (neighbor_dist < dist) {
                            dist = neighbor_dist;
                            current_node = neighbor;
                            found_better = true;
                            break;  // 提前退出
                        }
                    }

                    if (!found_better) break;
                }

                // 下一层的入口点
                if (layer > 0) {
                    current_node = node_ptr->neighbors[0];
                }
            }

            *result = current_node;
        }

        // 性能优化技巧:
        // 1. 节点缓存: 利用局部性原理
        // 2. 访问标记: 避免重复访问
        // 3. 提前退出: 找到满意结果立即返回
        // 4. 多通道HBM: 并行访问多个节点
        // 5. 稀疏存储: 压缩邻居列表
    };

}
```

## 三、内存系统优化

### 3.1 HBM高带宽内存

```cpp
namespace HBM {

    // HBM (High Bandwidth Memory)
    // 3D堆叠DRAM，超高带宽

    class HBMController {
    public:
        /*
        HBM特性 (vs DDR4):

        带宽:
        - DDR4-3200: ~25 GB/s (单通道)
        - HBM2: ~256 GB/s (单堆栈)
        - HBM2e: ~410 GB/s (单堆栈)
        - HBM3: ~820 GB/s (单堆栈)

        延迟:
        - DDR4: ~15ns
        - HBM: ~10ns (略低)

        容量:
        - DDR4 DIMM: 16GB+ (单条)
        - HBM堆栈: 4-16GB (单堆栈)

        示例: Xilinx Alveo U250
        - 4个HBM堆栈
        - 总带宽: 460 GB/s (每个堆栈115 GB/s)
        - 总容量: 16 GB (每个堆栈4 GB)
        */

        // HBM访问模式优化
        void OptimizeHBMAccess() {
            // 1. 数据交错 (Interleaving)
            // 将向量数据分散到多个HBM堆栈
            // vec[0] → HBM[0]
            // vec[1] → HBM[1]
            // vec[2] → HBM[2]
            // vec[3] → HBM[3]
            // 实现并行访问，4x带宽提升

            // 2. 批量访问
            // 每次至少256字节 (一个cache line)
            // 充分利用突发传输能力

            // 3. 邻近访问
            // 空间局部性: 访问连续内存
            // HBM预取机制自动工作

            // 4. 避免随机访问
            // 随机访问导致低带宽利用率
            // 考虑数据重排
        }

        // HBM内存布局优化
        template<int NUM_BANKS>
        void BankInterleaving(
            const float* input,      // 输入向量
            float* hbm_banks[NUM_BANKS],  // HBM堆栈
            int size
        ) {
            // 交错写入
            for (int i = 0; i < size; i++) {
                #pragma HLS PIPELINE II=1

                int bank_id = i % NUM_BANKS;
                int offset = i / NUM_BANKS;

                hbm_banks[bank_id][offset] = input[i];
            }

            // 读取时也可以并行
            // float vals[NUM_BANKS];
            // for (int b = 0; b < NUM_BANKS; b++) {
            //     #pragma HLS UNROLL
            //     vals[b] = hbm_banks[b][offset];
            // }
        }
    };

}
```

### 3.2 片上存储优化

```cpp
namespace OnChipMemory {

    // BRAM和URAM优化使用
    class OnChipMemoryOptimization {
    public:
        // BRAM配置选项
        void ConfigureBRAM() {
            /*
            Xilinx 7系列/UltraScale+ BRAM配置:

            1. 单端口 (Single-Port)
            - 1个读写端口
            - 36Kb → 32K x 1 或 16K x 2 或 8K x 4 ...

            2. 简单双端口 (Simple Dual-Port)
            - 1个读端口 + 1个写端口
            - 可同时读写

            3. 真双端口 (True Dual-Port)
            - 2个独立端口
            - 每个端口可读写

            4. FIFO模式
            - 自动管理地址指针
            - 流水线友好

            选择指南:
            - 需要同时读写 → Simple/True Dual-Port
            - 单向数据流 → FIFO
            - 容量需求大 → URAM
            */
        }

        // 示例: 向量缓存
        template<int CACHE_SIZE, int VEC_DIM>
        class VectorCache {
        public:
            float cache[CACHE_SIZE][VEC_DIM];
            int tags[CACHE_SIZE];      // 向量ID标签
            bool valid[CACHE_SIZE];    // 有效位
            int lru_counter[CACHE_SIZE];

            #pragma HLS ARRAY_PARTITION variable=cache cyclic factor=4
            #pragma HLS ARRAY_PARTITION variable=tags cyclic factor=4

            // 查找向量
            bool Lookup(int vector_id, float* output) {
                #pragma HLS INLINE

                bool hit = false;

                Search:
                for (int i = 0; i < CACHE_SIZE; i++) {
                    #pragma HLS UNROLL factor=4

                    if (valid[i] && tags[i] == vector_id) {
                        // 命中，复制数据
                        CopyVector:
                        for (int d = 0; d < VEC_DIM; d++) {
                            #pragma HLS PIPELINE II=1
                            output[d] = cache[i][d];
                        }

                        // 更新LRU
                        lru_counter[i] = 0;
                        hit = true;
                        break;
                    }
                }

                return hit;
            }

            // 插入向量
            void Insert(int vector_id, const float* input) {
                #pragma HLS INLINE

                // 找到LRU victim
                int victim = 0;
                int max_lru = lru_counter[0];

                FindVictim:
                for (int i = 1; i < CACHE_SIZE; i++) {
                    #pragma HLS UNROLL
                    if (!valid[i] || lru_counter[i] > max_lru) {
                        victim = i;
                        max_lru = lru_counter[i];
                    }
                }

                // 替换
                tags[victim] = vector_id;
                valid[victim] = true;
                lru_counter[victim] = 0;

                CopyIn:
                for (int d = 0; d < VEC_DIM; d++) {
                    #pragma HLS PIPELINE II=1
                    cache[victim][d] = input[d];
                }

                // 更新其他计数器
                UpdateLRU:
                for (int i = 0; i < CACHE_SIZE; i++) {
                    #pragma HLS UNROLL
                    if (valid[i] && i != victim) {
                        lru_counter[i]++;
                    }
                }
            }
        };

        // 资源使用:
        // - BRAM: CACHE_SIZE * VEC_DIM * 32 / 32768
        // - 假设 CACHE_SIZE=256, VEC_DIM=128
        // - BRAM = 256 * 128 * 32 / 32768 = 32个BRAM36
        // - URAM替代: 256 * 128 * 32 / 288000 = 0.36个URAM
        // - 使用URAM更节省资源！
    };

}
```

## 四、完整系统设计

### 4.1 多核并行搜索

```cpp
namespace MultiCore {

    // 多搜索核并行工作
    template<int NUM_CORES>
    class MultiCoreSearchSystem {
    public:

        void ParallelSearch(
            const float* queries,           // 多个查询 [M x DIM]
            const float* database,          // 数据库 [N x DIM]
            float* results,                 // 输出结果 [M x TOP_K]
            int* indices,                   // 输出索引 [M x TOP_K]
            const int M,                    // 查询数量
            const int N,                    // 数据库大小
            const int DIM,                  // 向量维度
            const int TOP_K                 // Top-K
        ) {
            // 数据分配策略
            // 方法1: 查询并行
            // 每个核处理 M/NUM_CORES 个查询

            // 方法2: 数据并行
            // 每个核搜索不同的数据分片

            // 方法3: 混合并行
            // 结合查询并行和数据并行

            #pragma HLS DATAFLOW
            // DATAFLOW: 任务级流水线

            // 核间通信通道 (FIFO)
            float query_fifo[NUM_CORES][DIM];
            int result_fifo[NUM_CORES][TOP_K];
            float distance_fifo[NUM_CORES][TOP_K];

            #pragma HLS STREAM variable=query_fifo depth=16
            #pragma HLS STREAM variable=result_fifo depth=16
            #pragma HLS STREAM variable=distance_fifo depth=16

            // 查询分发器
            QueryDispatcher:
            for (int m = 0; m < M; m++) {
                int core_id = m % NUM_CORES;

                DispatchQuery:
                for (int d = 0; d < DIM; d++) {
                    #pragma HLS PIPELINE II=1
                    query_fifo[core_id][d] = queries[m * DIM + d];
                }
            }

            // 搜索核 (并行)
            SearchCores:
            for (int c = 0; c < NUM_CORES; c++) {
                #pragma HLS UNROLL

                SearchCore<c>(
                    query_fifo[c],
                    database,
                    distance_fifo[c],
                    result_fifo[c],
                    N, DIM, TOP_K
                );
            }

            // 结果收集器
            ResultCollector:
            for (int m = 0; m < M; m++) {
                int core_id = m % NUM_CORES;

                CollectResults:
                for (int k = 0; k < TOP_K; k++) {
                    #pragma HLS PIPELINE II=1
                    results[m * TOP_K + k] = distance_fifo[core_id][k];
                    indices[m * TOP_K + k] = result_fifo[core_id][k];
                }
            }
        }

    private:
        template<int CORE_ID>
        void SearchCore(
            const float* query,
            const float* database,
            float* distances,
            int* indices,
            const int N, const int DIM, const int TOP_K
        ) {
            #pragma HLS INLINE

            // 单个搜索核的实现
            // (参考前面的VectorSearchKernel)
        }
    };

    // 性能估算:
    // 假设 NUM_CORES=16, M=1000, N=10M, DIM=128, TOP_K=100
    // - 单核QPS: ~150K
    // - 16核并行: ~2.4M QPS
    // - 功耗: ~30W
    // - 能效: 80K QPS/W
    // (对比CPU: ~5K QPS/W)
}
```

### 4.2 主机-FPGA协同

```cpp
namespace HostFPGA {

    // 主机与FPGA协同工作
    class HostFPGASystem {
    public:

        // PCIe数据传输优化
        void OptimizePCieTransfer() {
            /*
            PCIe优化策略:

            1. DMA (Direct Memory Access)
            - FPGA直接访问主机内存
            - 避免CPU拷贝

            2. 零拷贝 (Zero-Copy)
            - 主机内存直接映射到FPGA地址空间
            - 减少数据拷贝

            3. 批量传输
            - 最小化PCIe事务次数
            - 至少4KB对齐

            4. 非连续访问
            - Scatter-Gather DMA
            - 支持非连续内存

            5. 流式传输
            - PCIe TLP (Transaction Layer Packet)
            - 流水线化数据传输
            */
        }

        // 异步执行模型
        void AsyncExecution() {
            /*
            执行流程:

            Host:
            1. 准备查询数据 (主机内存)
            2. 启动FPGA核 (非阻塞)
            3. 继续处理其他任务
            4. 轮询完成或等待中断
            5. 读取结果

            FPGA:
            1. DMA读取查询
            2. 执行搜索
            3. DMA写回结果
            4. 发送完成中断

            优势:
            - CPU和FPGA并行工作
            - 提高整体吞吐量
            */
        }

        // 批处理优化
        void BatchProcessing(
            const std::vector<std::vector<float>>& queries
        ) {
            // 1. 批量打包查询
            int batch_size = 128;  // 一次处理128个查询

            for (size_t i = 0; i < queries.size(); i += batch_size) {
                int current_batch = std::min(batch_size,
                                           (int)(queries.size() - i));

                // 2. 准备批量数据
                // 拷贝到连续内存

                // 3. 一次性传输到FPGA
                // 减少PCIe传输次数

                // 4. FPGA并行处理多个查询
                // 利用多核设计

                // 5. 批量读回结果
            }
        }
    };

}
```

## 五、性能对比

### 5.1 硬件平台对比

```cpp
namespace Comparison {

    // 不同硬件平台的性能对比
    class PerformanceComparison {
    public:
        struct PlatformMetrics {
            std::string platform;
            float qps;              // 每秒查询数
            float latency_us;       // 延迟 (微秒)
            float power_w;          // 功耗 (瓦特)
            float cost_usd;         // 成本 (美元)
            float efficiency;       // 能效 (QPS/W)
            float cost_performance; // 性价比 (QPS/$)
        };

        std::vector<PlatformMetrics> ComparePlatforms() {
            return {
                // Intel Xeon Gold 6248 (CPU)
                {
                    "CPU (Xeon Gold 6248)",
                    50000,        // 50K QPS
                    20.0f,        // 20μs延迟
                    150.0f,       // 150W
                    3000.0f,      // $3000
                    333.0f,       // 333 QPS/W
                    16.7f         // 16.7 QPS/$
                },

                // NVIDIA A100 (GPU)
                {
                    "GPU (NVIDIA A100)",
                    200000,       // 200K QPS
                    5.0f,         // 5μs延迟
                    400.0f,       // 400W
                    15000.0f,     // $15000
                    500.0f,       // 500 QPS/W
                    13.3f         // 13.3 QPS/$
                },

                // Xilinx Alveo U250 (FPGA)
                {
                    "FPGA (Alveo U250)",
                    500000,       // 500K QPS
                    2.0f,         // 2μs延迟
                    225.0f,       // 225W
                    6000.0f,      // $6000
                    2222.0f,      // 2222 QPS/W
                    83.3f         // 83.3 QPS/$
                },

                // Google TPU (ASIC)
                {
                    "ASIC (Google TPU v4)",
                    2000000,      // 2M QPS
                    0.5f,         // 0.5μs延迟
                    250.0f,       // 250W
                    20000.0f,     // $20000 (估算)
                    8000.0f,      // 8000 QPS/W
                    100.0f        // 100 QPS/$ (云端)
                }
            };
        }

        // 结论:
        // - FPGA: 最好的能效，适合延迟敏感应用
        // - ASIC: 最高性能，但成本高且不可重配置
        // - GPU: 平衡性能和成本，适合大规模批处理
        // - CPU: 最灵活，但性能最低
    };

}
```

## 六、课程总结

### 关键要点

1. **FPGA优势**: 可重配置、低延迟、高能效
2. **HLS设计**: C++到硬件的快速开发
3. **流水线并行**: II=1实现每个时钟处理数据
4. **内存优化**: HBM高带宽、BRAM低延迟
5. **多核设计**: 并行搜索提升吞吐量

### FPGA设计清单

- [ ] 选择合适的目标器件 (VU9P, U250等)
- [ ] HLS代码优化 (Pipeline, Unroll)
- [ ] 资源估算 (LUT, FF, DSP, BRAM)
- [ ] 时序收敛 (满足时钟频率)
- [ ] 带宽分析 (HBM利用)
- [ ] 功耗优化 (时钟门控)
- [ ] 调试验证 (仿真 + 板级测试)

### 扩展资源

- [Xilinx Vitis HLS](https://www.xilinx.com/products/design-tools/vitis/vitis-hls.html)
- [Intel FPGA SDK for OpenCL](https://www.intel.com/content/www/us/en/developer/tools/oneapi/fpga-sdk.html)
- [HLS Tiny Tutorials](https://github.com/Xilinx/Vitis-HLS-Introductory-Examples)
- [FPGA Architecture](https://www.amazon.com/dp/038532358X/)

---

**课程提醒**: FPGA开发门槛较高，需要硬件知识。但从长远看，对于延迟敏感和高吞吐量场景，FPGA的投入是值得的。建议从简单的距离计算核开始，逐步构建完整系统。

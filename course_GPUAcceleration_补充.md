# GPU加速向量搜索 - CUDA高性能编程

## 课程目标

通过本课程，你将：
1. 理解GPU架构与并行计算原理
2. 掌握CUDA编程基础
3. 学习GPU上的向量搜索优化
4. 实战：构建GPU加速的向量搜索引擎

## 一、GPU架构基础

### 1.1 CPU vs GPU

**架构对比**：

```
CPU架构:
┌─────────────────────────────┐
│  Control                    │
│  ┌───┐ ┌───┐ ┌───┐         │
│  │ALU│ │ALU│ │ALU│  Cache  │
│  └───┘ └───┘ └───┘         │
│  大Cache                     │
│  复杂控制逻辑                │
└─────────────────────────────┘
适合: 串行任务、复杂逻辑
延迟: 低 (几个周期)

GPU架构:
┌──────────────────────────────────┐
│  ┌─────┐ ┌─────┐ ┌─────┐       │
│  │ SM  │ │ SM  │ │ SM  │       │
│  │ ┌┬┬┐│ │ ┌┬┬┐│ │ ┌┬┬┐│       │
│  │ │││││ │ │││││ │ │││││  ... │
│  │ └┴┴┘│ │ └┴┴┘│ │ └┴┴┘│       │
│  └─────┘ └─────┘ └─────┘       │
│  成千上万个CUDA核心              │
│  小Cache                         │
│  简单控制逻辑                    │
└──────────────────────────────────┘
适合: 并行任务、SIMD计算
延迟: 高 (但吞吐量大)
```

**性能对比**：

```cpp
// CPU串行计算
void CPUMatrixMul(float* A, float* B, float* C, int N) {
    for (int i = 0; i < N; i++) {
        for (int j = 0; j < N; j++) {
            float sum = 0.0f;
            for (int k = 0; k < N; k++) {
                sum += A[i*N + k] * B[k*N + j];
            }
            C[i*N + j] = sum;
        }
    }
}

// 性能: ~10 GFLOPS (单核CPU)

// GPU并行计算 (CUDA)
__global__ void GPUMatrixMul(float* A, float* B, float* C, int N) {
    int row = blockIdx.y * blockDim.y + threadIdx.y;
    int col = blockIdx.x * blockDim.x + threadIdx.x;

    if (row < N && col < N) {
        float sum = 0.0f;
        for (int k = 0; k < N; k++) {
            sum += A[row*N + k] * B[k*N + col];
        }
        C[row*N + col] = sum;
    }
}

// 性能: ~10 TFLOPS (高端GPU)
// 加速比: ~1000x!
```

### 1.2 CUDA编程模型

**线程层次**：

```cpp
// CUDA线程层次结构
/*
Grid (网格)
  └─ Block (块)
      └─ Thread (线程)

示例:
Grid: 3D (dim3 grid(2, 2, 1))
  │
  ├─ Block(0, 0, 0) ── Thread(0..255)
  ├─ Block(0, 1, 0) ── Thread(0..255)
  ├─ Block(1, 0, 0) ── Thread(0..255)
  └─ Block(1, 1, 0) ── Thread(0..255)

总线程数: 2 * 2 * 256 = 1024
*/

// Hello CUDA
__global__ void HelloCUDA() {
    int thread_id = threadIdx.x;  // 线程ID (0..255)
    int block_id = blockIdx.x;     // 块ID (0..1)
    int global_id = block_id * blockDim.x + thread_id;

    printf("Hello from thread %d in block %d (global %d)\n",
           thread_id, block_id, global_id);
}

int main() {
    // 启动2个块，每个块256个线程
    HelloCUDA<<<2, 256>>>();

    // 等待GPU完成
    cudaDeviceSynchronize();

    return 0;
}
```

## 二、CUDA向量搜索实现

### 2.1 GPU距离计算

```cuda
// vector_distance.cu

// L2距离计算 (每个线程计算一个向量对)
__global__ void L2DistanceKernel(
    const float* __restrict__ queries,
    const float* __restrict__ vectors,
    float* __restrict__ distances,
    int num_queries,
    int num_vectors,
    int dimension) {

    int query_id = blockIdx.x;
    int vector_id = threadIdx.x;

    if (query_id >= num_queries || vector_id >= num_vectors) {
        return;
    }

    // 计算距离
    const float* query = queries + query_id * dimension;
    const float* vector = vectors + vector_id * dimension;

    float sum = 0.0f;

    // 展开循环以提高性能
    int d = 0;
    int dim8 = dimension & ~7;

    for (; d < dim8; d += 8) {
        // 8个float一起处理
        float q0 = query[d + 0];
        float q1 = query[d + 1];
        float q2 = query[d + 2];
        float q3 = query[d + 3];
        float q4 = query[d + 4];
        float q5 = query[d + 5];
        float q6 = query[d + 6];
        float q7 = query[d + 7];

        float v0 = vector[d + 0];
        float v1 = vector[d + 1];
        float v2 = vector[d + 2];
        float v3 = vector[d + 3];
        float v4 = vector[d + 4];
        float v5 = vector[d + 5];
        float v6 = vector[d + 6];
        float v7 = vector[d + 7];

        float diff0 = q0 - v0;
        float diff1 = q1 - v1;
        float diff2 = q2 - v2;
        float diff3 = q3 - v3;
        float diff4 = q4 - v4;
        float diff5 = q5 - v5;
        float diff6 = q6 - v6;
        float diff7 = q7 - v7;

        sum += diff0 * diff0;
        sum += diff1 * diff1;
        sum += diff2 * diff2;
        sum += diff3 * diff3;
        sum += diff4 * diff4;
        sum += diff5 * diff5;
        sum += diff6 * diff6;
        sum += diff7 * diff7;
    }

    // 处理剩余元素
    for (; d < dimension; d++) {
        float diff = query[d] - vector[d];
        sum += diff * diff;
    }

    // 写回结果
    distances[query_id * num_vectors + vector_id] = sum;
}

// 使用共享内存优化
__global__ void L2DistanceSharedMemKernel(
    const float* __restrict__ queries,
    const float* __restrict__ vectors,
    float* __restrict__ distances,
    int num_queries,
    int num_vectors,
    int dimension) {

    // 共享内存: 比全局内存快100x
    __shared__ float s_query[128];  // 假设维度<=128

    int query_id = blockIdx.x;
    int vector_id = blockIdx.y * blockDim.y + threadIdx.y;

    if (query_id >= num_queries || vector_id >= num_vectors) {
        return;
    }

    // 第一个线程加载query到共享内存
    if (threadIdx.y == 0) {
        for (int d = threadIdx.x; d < dimension; d += blockDim.x) {
            s_query[d] = queries[query_id * dimension + d];
        }
    }

    // 同步: 等待query加载完成
    __syncthreads();

    // 从共享内存读取query
    const float* vector = vectors + vector_id * dimension;

    float sum = 0.0f;
    for (int d = 0; d < dimension; d++) {
        float diff = s_query[d] - vector[d];
        sum += diff * diff;
    }

    distances[query_id * num_vectors + vector_id] = sum;
}

// C++包装函数
void ComputeDistancesGPU(
    const float* queries,
    const float* vectors,
    float* distances,
    int num_queries,
    int num_vectors,
    int dimension) {

    // 分配GPU内存
    float *d_queries, *d_vectors, *d_distances;

    cudaMalloc(&d_queries, num_queries * dimension * sizeof(float));
    cudaMalloc(&d_vectors, num_vectors * dimension * sizeof(float));
    cudaMalloc(&d_distances, num_queries * num_vectors * sizeof(float));

    // 拷贝数据到GPU
    cudaMemcpy(d_queries, queries, num_queries * dimension * sizeof(float),
               cudaMemcpyHostToDevice);
    cudaMemcpy(d_vectors, vectors, num_vectors * dimension * sizeof(float),
               cudaMemcpyHostToDevice);

    // 启动Kernel
    dim3 grid(num_queries);
    dim3 block(256);

    // 如果num_vectors不是256的倍数，需要调整
    L2DistanceKernel<<<grid, block>>>(
        d_queries, d_vectors, d_distances,
        num_queries, num_vectors, dimension
    );

    // 等待GPU完成
    cudaDeviceSynchronize();

    // 拷贝结果回CPU
    cudaMemcpy(distances, d_distances,
               num_queries * num_vectors * sizeof(float),
               cudaMemcpyDeviceToHost);

    // 释放GPU内存
    cudaFree(d_queries);
    cudaFree(d_vectors);
    cudaFree(d_distances);
}
```

### 2.2 Top-K选择

```cuda
// Top-K选择 (每个block选择一个query的top-k)
template<int K>
__global__ void TopKKernel(
    const float* __restrict__ distances,
    int* __restrict__ results,
    int num_vectors) {

    int query_id = blockIdx.x;
    const float* dist = distances + query_id * num_vectors;

    // 使用共享内存存储top-k
    __shared__ float s_distances[K];
    __shared__ int s_indices[K];

    // 初始化
    if (threadIdx.x < K) {
        s_distances[threadIdx.x] = FLT_MAX;
        s_indices[threadIdx.x] = -1;
    }
    __syncthreads();

    // 每个线程处理部分数据
    for (int i = threadIdx.x; i < num_vectors; i += blockDim.x) {
        float d = dist[i];

        // 比较当前距离与top-k
        #pragma unroll
        for (int k = 0; k < K; k++) {
            if (d < s_distances[k]) {
                // 插入到第k个位置
                // 后面的元素后移
                #pragma unroll
                for (int j = K - 1; j > k; j--) {
                    s_distances[j] = s_distances[j - 1];
                    s_indices[j] = s_indices[j - 1];
                }
                s_distances[k] = d;
                s_indices[k] = i;
                break;
            }
        }
    }

    __syncthreads();

    // 第一个线程写回结果
    if (threadIdx.x == 0) {
        for (int k = 0; k < K; k++) {
            results[query_id * K + k] = s_indices[k];
        }
    }
}

// 使用CUB库优化
#include <cub/device/device_segmented_radix_sort.cuh>

void TopKCUB(
    const float* d_distances,
    int* d_results,
    int num_queries,
    int num_vectors,
    int K) {

    // 为每个query排序
    // 使用CUB的segmented sort

    // 临时存储
    size_t temp_storage_bytes = 0;
    void* d_temp_storage = nullptr;

    // 第一次调用: 获取所需临时存储大小
    cub::DeviceSegmentedRadixSort::SortPairs(
        d_temp_storage, temp_storage_bytes,
        d_distances, d_distances,  // keys
        d_indices, d_indices,      // values
        num_queries * num_vectors,
        num_queries,               // num_segments
        d_segment_offsets,         // segment开始位置
        d_segment_offsets + 1      // segment结束位置
    );

    // 分配临时存储
    cudaMalloc(&d_temp_storage, temp_storage_bytes);

    // 第二次调用: 执行排序
    cub::DeviceSegmentedRadixSort::SortPairs(
        d_temp_storage, temp_storage_bytes,
        d_distances, d_distances,
        d_indices, d_indices,
        num_queries * num_vectors,
        num_queries,
        d_segment_offsets,
        d_segment_offsets + 1
    );

    // 提取top-k
    // ...

    cudaFree(d_temp_storage);
}
```

### 2.3 完整的GPU向量搜索

```cpp
// gpu_vector_search.cu

class GPUVectorSearch {
private:
    float* d_vectors;           // GPU上的向量
    int* d_graph;              // GPU上的图索引
    size_t m_num_vectors;
    int m_dimension;

public:
    GPUVectorSearch(size_t num_vectors, int dimension)
        : m_num_vectors(num_vectors), m_dimension(dimension) {

        // 分配GPU内存
        cudaMalloc(&d_vectors, num_vectors * dimension * sizeof(float));
    }

    // 加载向量到GPU
    void LoadVectors(const float* h_vectors) {
        cudaMemcpy(d_vectors, h_vectors,
                   m_num_vectors * m_dimension * sizeof(float),
                   cudaMemcpyHostToDevice);
    }

    // 加载图索引到GPU
    void LoadGraph(const int* h_graph, size_t graph_size) {
        cudaMalloc(&d_graph, graph_size * sizeof(int));
        cudaMemcpy(d_graph, h_graph, graph_size * sizeof(int),
                   cudaMemcpyHostToDevice);
    }

    // GPU上的图搜索
    std::vector<int> Search(const float* query, int k) {
        // 1. 拷贝query到GPU
        float* d_query;
        cudaMalloc(&d_query, m_dimension * sizeof(float));
        cudaMemcpy(d_query, query, m_dimension * sizeof(float),
                   cudaMemcpyHostToDevice);

        // 2. GPU搜索 (简化版，实际需要实现完整的HNSW)
        int* d_results;
        cudaMalloc(&d_results, k * sizeof(int));

        dim3 grid(1);
        dim3 block(256);

        GPUGraphSearchKernel<<<grid, block>>>(
            d_query, d_vectors, d_graph,
            d_results, k, m_dimension, m_num_vectors
        );

        cudaDeviceSynchronize();

        // 3. 拷贝结果回CPU
        std::vector<int> results(k);
        cudaMemcpy(results.data(), d_results, k * sizeof(int),
                   cudaMemcpyDeviceToHost);

        // 4. 清理
        cudaFree(d_query);
        cudaFree(d_results);

        return results;
    }

    ~GPUVectorSearch() {
        cudaFree(d_vectors);
        if (d_graph) cudaFree(d_graph);
    }
};

__global__ void GPUGraphSearchKernel(
    const float* __restrict__ query,
    const float* __restrict__ vectors,
    const int* __restrict__ graph,
    int* __restrict__ results,
    int k,
    int dimension,
    int num_vectors) {

    // 实现GPU上的图搜索
    // 这是一个简化版本

    int thread_id = threadIdx.x;
    int entry_point = 0;

    __shared__ float s_distances[256];
    __shared__ int s_indices[256];

    // 每个线程独立搜索
    int current = entry_point;
    float best_dist = ComputeDistance(query, vectors + current * dimension, dimension);

    // 贪心搜索
    for (int step = 0; step < 100; step++) {
        // 获取邻居
        const int* neighbors = graph + current * 32;

        float local_best = FLT_MAX;
        int local_best_idx = -1;

        // 检查所有邻居
        for (int i = 0; i < 32; i++) {
            int neighbor = neighbors[i];
            if (neighbor < 0) break;

            float dist = ComputeDistance(query, vectors + neighbor * dimension, dimension);

            if (dist < local_best) {
                local_best = dist;
                local_best_idx = neighbor;
            }
        }

        if (local_best >= best_dist) {
            break;  // 无法改进
        }

        best_dist = local_best;
        current = local_best_idx;
    }

    // 多个线程并行搜索，然后合并结果
    // ...
}
```

## 三、GPU优化技巧

### 3.1 内存合并

```cuda
// 差的内存访问模式 (非合并)
__global__ void BadMemoryAccess(float* data) {
    int idx = threadIdx.x;
    // 跨步访问: 0, 32, 64, ...
    float val = data[idx * 32];
}

// 好的内存访问模式 (合并)
__global__ void GoodMemoryAccess(float* data) {
    int idx = threadIdx.x;
    // 连续访问: 0, 1, 2, ...
    float val = data[idx];
}

/*
内存合并:
- GPU以128字节为单位从内存读取
- 如果32个线程(threadIdx.0..31)访问连续的32个float(128字节)
  则只需一次内存事务

- 如果线程访问跨步的地址
  则需要32次内存事务 (慢32倍!)
*/
```

### 3.2 共享内存

```cuda
// 矩阵乘法优化
template<int TILE_SIZE>
__global__ void MatrixMulShared(
    float* A, float* B, float* C,
    int width) {

    // 共享内存: 每个block一块
    __shared__ float s_A[TILE_SIZE][TILE_SIZE];
    __shared__ float s_B[TILE_SIZE][TILE_SIZE];

    int row = blockIdx.y * TILE_SIZE + threadIdx.y;
    int col = blockIdx.x * TILE_SIZE + threadIdx.x;

    float sum = 0.0f;

    // 分块计算
    for (int tile = 0; tile < width / TILE_SIZE; tile++) {

        // 协作加载到共享内存
        s_A[threadIdx.y][threadIdx.x] = A[row * width + tile * TILE_SIZE + threadIdx.x];
        s_B[threadIdx.y][threadIdx.x] = B[(tile * TILE_SIZE + threadIdx.y) * width + col];

        __syncthreads();  // 等待所有线程加载完成

        // 从共享内存计算
        for (int k = 0; k < TILE_SIZE; k++) {
            sum += s_A[threadIdx.y][k] * s_B[k][threadIdx.x];
        }

        __syncthreads();  // 等待所有线程计算完成
    }

    C[row * width + col] = sum;
}

// 性能提升: ~10x (相比全局内存版本)
```

### 3.3 Warp聚合

```cuda
// Warp: 32个线程的最小执行单元
// Warp内的线程可以协作

// Warp-level原语
__device__ float WarpReduceSum(float val) {
    // Shuffle指令: 直接在warp内交换数据
    for (int offset = 16; offset > 0; offset /= 2) {
        val += __shfl_down_sync(0xFFFFFFFF, val, offset);
    }
    return val;
}

__global__ void ReduceKernel(float* data, float* output, int n) {
    int tid = threadIdx.x;
    int idx = blockIdx.x * blockDim.x + tid;

    // 每个线程加载一个元素
    float sum = (idx < n) ? data[idx] : 0.0f;

    // Warp内归约
    sum = WarpReduceSum(sum);

    // 第一个线程写回结果
    if (tid % 32 == 0) {
        atomicAdd(&output[blockIdx.x], sum);
    }
}
```

## 四、混合CPU-GPU搜索

### 4.1 协同搜索策略

```cpp
// CPU-GPU混合搜索
class HybridVectorSearch {
private:
    std::unique_ptr<GPUVectorSearch> m_gpu_search;
    std::unique_ptr<CPUVectorSearch> m_cpu_search;

public:
    HybridVectorSearch() {
        m_gpu_search = std::make_unique<GPUVectorSearch>(/* ... */);
        m_cpu_search = std::make_unique<CPUVectorSearch>(/* ... */);
    }

    std::vector<int> Search(const float* query, int k) {
        // 策略1: GPU粗筛 + CPU精排
        return CoarseFilterFineRank(query, k);

        // 策略2: 根据查询复杂度选择
        // return AdaptiveSearch(query, k);
    }

private:
    std::vector<int> CoarseFilterFineRank(const float* query, int k) {
        // 1. GPU快速计算top-1000 (粗筛)
        auto gpu_results = m_gpu_search->Search(query, 1000);

        // 2. CPU精确计算top-100 (精排)
        std::vector<std::pair<int, float>> scored_results;

        for (int id : gpu_results) {
            float dist = m_cpu_search->ComputeExactDistance(query, id);
            scored_results.emplace_back(id, dist);
        }

        // 3. 排序并返回top-k
        std::sort(scored_results.begin(), scored_results.end());

        std::vector<int> results;
        for (int i = 0; i < k && i < scored_results.size(); i++) {
            results.push_back(scored_results[i].first);
        }

        return results;
    }
};
```

### 4.2 异步执行

```cpp
// CUDA Streams: 并行执行多个kernel
class AsyncGPUExecution {
private:
    std::vector<cudaStream_t> m_streams;

public:
    AsyncGPUExecution(int num_streams = 4) {
        for (int i = 0; i < num_streams; i++) {
            cudaStreamCreate(&m_streams[i]);
        }
    }

    ~AsyncGPUExecution() {
        for (auto& stream : m_streams) {
            cudaStreamDestroy(stream);
        }
    }

    // 并行搜索多个query
    std::vector<std::vector<int>> BatchSearch(
        const std::vector<float*>& queries,
        int k) {

        std::vector<std::vector<int>> results(queries.size());
        std::vector<std::future<void>> futures;

        for (size_t i = 0; i < queries.size(); i++) {
            int stream_id = i % m_streams.size();

            // 异步执行
            auto future = std::async(std::launch::async, [this, i, stream_id, &queries, k, &results]() {
                // 在指定的stream中执行
                this->SearchAsync(queries[i], k, this->m_streams[stream_id], results[i]);
            });

            futures.push_back(std::move(future));
        }

        // 等待所有查询完成
        for (auto& future : futures) {
            future.wait();
        }

        return results;
    }

private:
    void SearchAsync(const float* query, int k, cudaStream_t stream, std::vector<int>& result) {
        // 在指定stream中执行kernel
        // ...

        // 同步stream
        cudaStreamSynchronize(stream);
    }
};
```

## 五、性能调优

### 5.1 NVProf分析

```bash
# 使用NVProf分析GPU性能
nvprof ./gpu_vector_search

# 查看详细的kernel执行时间
nvprof --print-gpu-trace ./gpu_vector_search

# 分析内存带宽
nvprof --metrics achieved_memory_bandwidth ./gpu_vector_search

# 分析计算效率
nvprof --metrics sm__warps_active.avg.per_cycle_active ./gpu_vector_search
```

### 5.2 Nsight Compute

```bash
# Nsight Compute: 更详细的GPU分析
ncu --set full ./gpu_vector_search

# 查看内存事务
ncu --metrics l1tex__t_sectors_pipe_lsu_mem_global_op_ld.sum \
    ./gpu_vector_search

# 查看Occupancy (线程占用率)
ncu --metrics sm__warps_active.avg.per_cycle_active \
    ./gpu_vector_search

# Occupancy目标: > 75%
# 如果Occupancy低，可能原因:
# - 共享内存使用过多
# - 寄存器使用过多
# - block大小不当
```

## 六、实战练习

### 练习1: 实现GPU距离计算

```cuda
__global__ void CosineDistanceKernel(
    const float* queries,
    const float* vectors,
    float* distances,
    int num_queries,
    int num_vectors,
    int dimension);
```

### 练习2: 实现GPU Top-K

```cuda
template<int K>
__global__ void TopKKernel(
    const float* distances,
    int* results,
    int num_vectors);
```

### 练习3: 优化内存访问

```cpp
// 将以下kernel优化为合并访问
__global__ void BadKernel(float* data) {
    int idx = threadIdx.x;
    // TODO: 优化内存访问模式
    float val = data[idx * 32];
}
```

## 七、总结

### 关键要点

1. **GPU**适合大规模并行计算
2. **CUDA**编程模型需要理解线程层次
3. **共享内存**比全局内存快100x
4. **内存合并**对性能至关重要
5. **混合CPU-GPU**可以发挥各自优势

### GPU vs CPU

```markdown
## 使用场景选择

适合GPU:
- 大批量并行计算 (> 1000个向量)
- 简单计算逻辑
- 高吞吐量需求

适合CPU:
- 小批量计算 (< 100个向量)
- 复杂逻辑/条件分支
- 低延迟需求

混合方案:
- GPU粗筛 (top-1000)
- CPU精排 (top-100)
```

### 扩展资源

- [CUDA C Programming Guide](https://docs.nvidia.com/cuda/cuda-c-programming-guide/)
- [NVIDIA Developer Blog](https://developer.nvidia.com/blog/)

---

**课程提醒**: GPU可以带来10-100x的性能提升，但需要深入理解硬件架构。掌握CUDA编程，你就能充分发挥GPU的潜力。

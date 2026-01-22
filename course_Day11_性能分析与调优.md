# Day 11: 性能分析与调优 - Profile与优化

## 课程目标

通过今天的学习，你将掌握：
1. 性能分析工具的使用
2. 延迟分析与瓶颈定位
3. 吞吐量优化技巧
4. 实际案例：优化一个向量搜索服务

## 一、性能分析工具

### 1.1 CPU Profiling

**perf (Linux)**：

```bash
# CPU采样分析
perf record -F 99 -g ./sptag_search
perf report

# 火焰图
perf script | stackcollapse-perf.pl | flamegraph.pl > flamegraph.svg
```

**Intel VTune**：

```bash
# Hotspots分析
vtune -collect hotspots -result-dir vtune_results ./sptag_search

# Microarchitecture分析
vtune -collect uarch-exploration ./sptag_search
```

### 1.2 IO分析

**iostat**：

```bash
# 实时监控IO
iostat -x 1

# 关注指标：
# %util: 设备利用率
# await: 平均IO等待时间
// svctm: 平均服务时间
```

**ftrace (Linux)**：

```bash
# 跟踪系统调用
trace-cmd record -e io_* ./sptag_search
trace-cmd report
```

### 1.3 SPTAG内置统计

**代码位置**: `AnnService/inc/Core/SPANN/IExtraSearcher.h:83-157`

```cpp
struct SearchStats {
    int m_check;                // Head搜索检查的节点数
    int m_exCheck;              // SSD搜索检查的向量数
    int m_totalListElementsCount;  // Posting list总元素数
    int m_diskIOCount;           // 实际磁盘IO次数
    int m_diskAccessCount;       // 磁盘访问的posting list数

    double m_totalSearchLatency;  // 总搜索延迟
    double m_totalLatency;        // 计算延迟
    double m_exLatency;           // SSD部分延迟
    double m_diskReadLatency;     // 磁盘读延迟

    void Print() {
        SPTAGLIB_LOG(Helper::LogLevel::LL_Info,
            "Check: %d, ExCheck: %d\n", m_check, m_exCheck);
        SPTAGLIB_LOG(Helper::LogLevel::LL_Info,
            "Total: %.2f us, Ex: %.2f us, Disk: %.2f us\n",
            m_totalSearchLatency, m_exLatency, m_diskReadLatency);
    }
};
```

## 二、延迟分析

### 2.1 延迟组成

```
总延迟 = Head延迟 + SSD延迟 + 计算延迟

Head延迟:
- 树搜索: ~10-50μs
- 图遍历: ~20-100μs

SSD延迟:
- 一次IO: ~100μs (NVMe SSD)
- 多个IO: ~N × 100μs

计算延迟:
- 距离计算: ~1-10μs (SIMD)
- 排序: ~5-50μs
```

### 2.2 代码剖析

**代码位置**: `AnnService/src/Core/SPANN/SPANNIndex.cpp` (推断)

```cpp
ErrorCode SPANN::Index::SearchDiskIndex(
    QueryResult& p_query,
    SearchStats* p_stats) {

    auto search_start = std::chrono::high_resolution_clock::now();

    // 1. Head搜索
    auto head_start = std::chrono::high_resolution_clock::now();
    ErrorCode ret = m_index->SearchIndex(p_query);
    auto head_end = std::chrono::high_resolution_clock::now();

    if (p_stats) {
        p_stats->m_totalLatency +=
            std::chrono::duration_cast<std::chrono::microseconds>(
                head_end - head_start).count();
    }

    if (ret != ErrorCode::Success) return ret;

    // 2. 准备posting list IDs
    std::vector<SizeType> postingIDs;
    for (int i = 0; i < p_query.ResultNum(); i++) {
        postingIDs.push_back(p_query.GetResult(i)->VID);
    }

    // 3. SSD搜索
    auto ssd_start = std::chrono::high_resolution_clock::now();
    ret = m_extraSearcher->SearchIndex(m_workSpaceFactory->GetWorkSpace(),
                                       p_query, p_stats);
    auto ssd_end = std::chrono::high_resolution_clock::now();

    if (p_stats) {
        p_stats->m_exLatency +=
            std::chrono::duration_cast<std::chrono::microseconds>(
                ssd_end - ssd_start).count();
    }

    auto search_end = std::chrono::high_resolution_clock::now();
    if (p_stats) {
        p_stats->m_totalSearchLatency +=
            std::chrono::duration_cast<std::chrono::microseconds>(
                search_end - search_start).count();
    }

    return ret;
}
```

### 2.3 热点函数优化

**示例1: 距离计算优化**

```cpp
// 优化前: 标准循环
float ComputeDistance(const float* a, const float* b, int dim) {
    float sum = 0.0f;
    for (int i = 0; i < dim; i++) {
        float diff = a[i] - b[i];
        sum += diff * diff;
    }
    return sum;
}

// 优化后: SIMD
float ComputeDistanceSIMD(const float* a, const float* b, int dim) {
    return COMMON::DistanceUtils::ComputeL2Distance(a, b, dim);
}

// 性能提升: 8-16x (AVX2)
```

**示例2: 批量IO优化**

```cpp
// 优化前: 单个IO
for (SizeType pid : postingIDs) {
    std::string data;
    m_kvStore->Get(pid, &data, timeout);
    ProcessData(data);
}

// 优化后: 批量IO
std::vector<std::string> data(postingIDs.size());
m_kvStore->MultiGet(postingIDs, &data, timeout);
for (auto& d : data) {
    ProcessData(d);
}

// 性能提升: 2-4x (取决于并发度)
```

## 三、吞吐量优化

### 3.1 并发搜索

**代码位置**: `AnnService/inc/Server/SearchService.h`

```cpp
class SearchService {
private:
    std::shared_ptr<ThreadPool> m_threadPool;

public:
    void BatchSearch(const std::vector<Query>& queries,
                    std::vector<Result>& results) {
        // 并行搜索
        m_threadPool->ParallelFor(queries.size(), [&](int i) {
            results[i] = SearchIndex(queries[i]);
        });
    }
};
```

### 3.2 线程池优化

**代码位置**: `AnnService/inc/Helper/ThreadPool.h`

```cpp
class ThreadPool {
private:
    int m_threadNum;
    std::vector<std::thread> m_threads;

public:
    void ParallelFor(int count, std::function<void(int)> func) {
        // 每个线程处理一部分
        int batch_size = (count + m_threadNum - 1) / m_threadNum;

        std::vector<std::future<void>> futures;

        for (int t = 0; t < m_threadNum; t++) {
            int start = t * batch_size;
            int end = std::min(start + batch_size, count);

            futures.push_back(m_threadPool->enqueue([=]() {
                for (int i = start; i < end; i++) {
                    func(i);
                }
            }));
        }

        for (auto& f : futures) {
            f.wait();
        }
    }
};
```

### 3.3 NUMA优化

**代码位置**: `AnnService/inc/Helper/ConcurrentSet.h` (推断)

```cpp
void OptimizeNUMA() {
    // 1. 绑定线程到NUMA节点
    for (int t = 0; t < num_threads; t++) {
        int numa_node = t % 2;  // 假设2个NUMA节点
        numa_run_on_node(numa_node, t);
        numa_set_preferred(numa_node);
    }

    // 2. 本地内存分配
    for (int t = 0; t < num_threads; t++) {
        int numa_node = t % 2;
        thread_local_buffers[t] = (float*)numa_alloc_local(
            buffer_size, numa_node);
    }
}
```

## 四、内存优化

### 4.1 内存池

**代码位置**: `AnnService/inc/Core/Common/WorkSpacePool.h`

```cpp
template<typename T>
class ThreadLocalWorkSpaceFactory : public IWorkSpaceFactory<T> {
private:
    std::vector<std::unique_ptr<T>> m_workSpaces;

public:
    T* GetWorkSpace() {
        int tid = GetThreadID();
        if (tid >= m_workSpaces.size()) {
            m_workSpaces.resize(tid + 1);
            m_workSpaces[tid].reset(new T());
        }
        return m_workSpaces[tid].get();
    }
};
```

### 4.2 预分配

```cpp
class PreAllocator {
private:
    std::vector<std::unique_ptr<char[]>> m_buffers;
    std::atomic<int> m_next{0};

public:
    void PreAllocate(size_t buffer_size, int count) {
        for (int i = 0; i < count; i++) {
            m_buffers.push_back(std::unique_ptr<char[]>(
                new char[buffer_size]));
        }
    }

    char* Alloc() {
        int idx = m_next.fetch_add(1) % m_buffers.size();
        return m_buffers[idx].get();
    }
};
```

## 五、实战案例

### 5.1 优化前性能

```
场景: 1亿向量搜索 (128维)
配置: NVMe SSD, 16核CPU

优化前:
- QPS: 500
- P99延迟: 100ms
- CPU使用率: 60%
- SSD吞吐: 100 MB/s
```

### 5.2 优化措施

**措施1: 增加InternalResultNum**

```cpp
// 优化前
m_options.m_searchInternalResultNum = 32;

// 优化后
m_options.m_searchInternalResultNum = 128;

// 效果: 召回率从85%提升到95%，但延迟增加
```

**措施2: 启用SIMD距离计算**

```cpp
// 在CMakeLists.txt中启用
target_compile_options(SPTAGLib PRIVATE -mavx2 -mavx512f)

// 效果: 距离计算加速8x，总延迟降低30%
```

**措施3: 优化批量IO大小**

```cpp
// 优化前
int batch_size = 16;

// 优化后: 根据SSD队列深度调整
int batch_size = min(
    m_options.m_searchPostingPageLimit,
    ssd_queue_depth
);

// 效果: IO吞吐提升2x
```

**措施4: LRU缓存**

```cpp
// 添加缓存
m_options.m_cacheSize = 16;  // 16GB
m_options.m_cacheShards = 32;

// 效果: 缓存命中率达到60%，P99延迟降低50%
```

### 5.3 优化后性能

```
优化后:
- QPS: 2000 (4x提升)
- P99延迟: 20ms (5x降低)
- CPU使用率: 75%
- SSD吞吐: 400 MB/s (4x提升)
```

## 六、性能监控

### 6.1 实时监控

```cpp
class PerformanceMonitor {
private:
    std::atomic<uint64_t> m_totalQueries{0};
    std::atomic<uint64_t> m_totalLatency{0};
    std::atomic<uint64_t> m_minLatency{UINT64_MAX};
    std::atomic<uint64_t> m_maxLatency{0};

public:
    void RecordQuery(uint64_t latency_us) {
        m_totalQueries.fetch_add(1);
        m_totalLatency.fetch_add(latency_us);

        // 更新最小值
        uint64_t old_min = m_minLatency.load();
        while (latency_us < old_min) {
            if (m_minLatency.compare_exchange_weak(old_min, latency_us)) {
                break;
            }
        }

        // 更新最大值
        uint64_t old_max = m_maxLatency.load();
        while (latency_us > old_max) {
            if (m_maxLatency.compare_exchange_weak(old_max, latency_us)) {
                break;
            }
        }
    }

    void PrintStats() {
        uint64_t count = m_totalQueries.load();
        uint64_t total = m_totalLatency.load();

        if (count > 0) {
            double avg = (double)total / count;
            double qps = count / (m_windowSeconds);

            SPTAGLIB_LOG(Helper::LogLevel::LL_Info,
                "QPS: %.1f, Avg: %.2f us, Min: %llu us, Max: %llu us\n",
                qps, avg, m_minLatency.load(), m_maxLatency.load());
        }
    }
};
```

### 6.2 Prometheus监控

```cpp
#ifdef PROMETHEUS
#include <prometheus/registry.h>
#include <prometheus/histogram.h>

class PrometheusMetrics {
private:
    prometheus::Histogram& m_searchLatency;
    prometheus::Counter& m_searchCount;

public:
    PrometheusMetrics() :
        m_searchLatency(prometheus::BuildHistogram()
            .Name("sptag_search_latency_us")
            .Register(prometheus::Registry::DefaultRegistry())),
        m_searchCount(prometheus::BuildCounter()
            .Name("sptag_search_count")
            .Register(prometheus::Registry::DefaultRegistry())) {}

    void RecordSearch(uint64_t latency_us) {
        m_searchLatency.Observe(latency_us);
        m_searchCount.Increment();
    }
};
#endif
```

## 七、实践练习

### 练习1: 性能分析

**任务**: 使用perf分析SPTAG搜索性能

```bash
# 1. 运行profiling
perf record -F 99 -g --call-graph dwarf ./Release/SPTAGTest

# 2. 查看报告
perf report --stdio > perf_report.txt

# 3. 分析热点
# 找到消耗CPU最多的函数
```

### 练习2: 延迟优化

**任务**: 优化距离计算函数

```cpp
void BenchmarkDistance() {
    const int N = 10000;
    const int Dim = 128;

    std::vector<float> a(Dim), b(Dim);

    // 基准测试
    auto t1 = Now();
    for (int i = 0; i < N; i++) {
        float d = ComputeDistance(a.data(), b.data(), Dim);
    }
    auto t2 = Now();

    std::cout << "Time: " << (t2 - t1) / N << " ns/distance\n";
}
```

### 练习3: 吞吐量优化

**任务**: 实现批量搜索

```cpp
class BatchSearcher {
private:
    SPANN::Index* m_index;
    int m_batch_size;

public:
    void SearchBatch(const std::vector<std::vector<float>>& queries,
                    std::vector<std::vector<SizeType>>& results) {
        // TODO: 实现批量搜索
        // 1. 准备QueryResult数组
        // 2. 并行搜索
        // 3. 收集结果
    }
};
```

## 八、总结与思考

### 关键要点

1. **Profile before optimize**: 先分析再优化
2. **SIMD**可以显著加速距离计算
3. **批量IO**提升吞吐量
4. **缓存**降低延迟和IO

### 思考题

1. 如何平衡延迟和吞吐量？
   - 提示: batch size、并发度

2. 在什么情况下SIMD不再有效？
   - 提示: 数据量小、分支预测失败

3. 缓存的成本效益分析？
   - 提示: 内存成本 vs 命中率

### 明天预告

明天我们将进行综合实战：
- **构建完整的向量搜索服务**
- **部署与监控**
- **故障排查与最佳实践**

## 扩展阅读

- [Linux perf wiki](https://perf.wiki.kernel.org/)
- [Intel VTune](https://www.intel.com/content/www/us/en/developer/tools/oneapi/vtune-profiler.html)
- [Flame Graphs](http://www.brendangregg.com/flamegraphs.html)

---

**课程提醒**: 性能优化是一个迭代过程，掌握profiling工具和分析方法比记住具体的优化技巧更重要。

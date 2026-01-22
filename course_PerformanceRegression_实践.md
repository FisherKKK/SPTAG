# 性能回归测试 - 持续性能保障

## 课程目标

通过本课程，你将：
1. 构建性能测试框架
2. 集成到CI/CD流水线
3. 实现自动化性能监控
4. 实战：建立性能质量门禁

## 一、性能测试基础

### 1.1 为什么需要性能回归测试

```cpp
/*
性能回归场景:

场景1: 性能下降
- Commit A: QPS 10000
- Commit B: QPS 8000 (20%下降)
- 原因: 引入了新的锁

场景2: 内存泄漏
- Commit A: 稳定内存使用 500MB
- Commit B: 内存持续增长
- 原因: 循环引用

场景3: 延迟增加
- Commit A: P99延迟 50ms
- Commit B: P99延迟 150ms
- 原因: 同步I/O

目标:
- 尽早发现性能问题
- 防止性能退化
- 建立性能基线
- 自动化检测
*/
```

### 1.2 性能测试类型

```cpp
namespace PerformanceTesting {

    // 性能测试分类
    enum class TestType {
        // 单元性能测试
        // - 测试单个函数/方法
        // - 快速反馈
        // - 例如: 距离计算函数
        MicroBenchmark,

        // 组件性能测试
        // - 测试单个模块
        // - 中等规模
        // - 例如: 索引构建
        ComponentBenchmark,

        // 端到端性能测试
        // - 完整工作流
        // - 接近生产
        // - 例如: 完整搜索流程
        EndToEndBenchmark,

        // 负载测试
        // - 持续高负载
        // - 长时间运行
        // - 检测内存泄漏、连接泄漏
        LoadTest,

        // 压力测试
        // - 超负载
        // - 找出极限
        // - 例如: 2x容量
        StressTest
    };

    // 性能指标
    struct PerformanceMetrics {
        // 吞吐量
        float qps;                    // 每秒查询数
        float rps;                    // 每秒请求数

        // 延迟
        float avg_latency_ms;
        float p50_latency_ms;
        float p90_latency_ms;
        float p99_latency_ms;
        float p999_latency_ms;
        float max_latency_ms;

        // 资源使用
        float cpu_usage_percent;
        float memory_usage_mb;
        float disk_io_mb_s;
        float network_io_mb_s;

        // 错误率
        float error_rate_percent;

        // 其他
        float index_build_time_sec;
        float index_size_mb;
        int cache_hit_rate_percent;
    };

    // 性能基线
    struct PerformanceBaseline {
        std::string version;
        std::string commit_hash;
        PerformanceMetrics metrics;
        int64_t timestamp;

        // 允许的波动范围
        float qps_tolerance;          // ±5%
        float latency_tolerance;      // ±10%
        float memory_tolerance;       // ±10%
    };

}
```

## 二、基准测试框架

### 2.1 Google Benchmark

```cpp
namespace BenchmarkFramework {

    // 使用Google Benchmark构建测试
    // 这是一个快速、灵活的C++基准测试库

    // 安装: git clone https://github.com/google/benchmark.git

    // 示例1: 基础基准测试
    #include <benchmark/benchmark.h>

    // 测试距离计算性能
    static void BM_EuclideanDistance(benchmark::State& state) {
        // 准备测试数据
        int dim = state.range(0);
        std::vector<float> a(dim, 1.0f);
        std::vector<float> b(dim, 2.0f);

        // 基准测试循环
        for (auto _ : state) {
            // 测试代码
            float sum = 0;
            for (int i = 0; i < dim; i++) {
                float diff = a[i] - b[i];
                sum += diff * diff;
            }
            benchmark::DoNotOptimize(sum);
        }

        // 设置吞吐量
        state.SetItemsProcessed(state.iterations() * dim);
        state.SetBytesProcessed(state.iterations() * dim * sizeof(float) * 2);
    }

    // 参数化测试: 测试不同维度
    BENCHMARK(BM_EuclideanDistance)
        -> Arg(64)     // 64维
        -> Arg(128)    // 128维
        -> Arg(256)    // 256维
        -> Arg(512);   // 512维

    // 示例2: 比较不同实现
    static void BM_ScalarDistance(benchmark::State& state) {
        int dim = 128;
        std::vector<float> a(dim, 1.0f);
        std::vector<float> b(dim, 2.0f);

        for (auto _ : state) {
            float sum = 0;
            for (int i = 0; i < dim; i++) {
                float diff = a[i] - b[i];
                sum += diff * diff;
            }
            benchmark::DoNotOptimize(sum);
        }
    }

    static void BM_SIMDDistance(benchmark::State& state) {
        int dim = 128;
        std::vector<float> a(dim, 1.0f);
        std::vector<float> b(dim, 2.0f);

        for (auto _ : state) {
            __m256 sum = _mm256_setzero_ps();
            for (int i = 0; i + 8 <= dim; i += 8) {
                __m256 av = _mm256_loadu_ps(&a[i]);
                __m256 bv = _mm256_loadu_ps(&b[i]);
                __m256 diff = _mm256_sub_ps(av, bv);
                __m256 sq = _mm256_mul_ps(diff, diff);
                sum = _mm256_add_ps(sum, sq);
            }
            benchmark::DoNotOptimize(sum);
        }
    }

    BENCHMARK(BM_ScalarDistance);
    BENCHMARK(BM_SIMDDistance);

    // 示例3: 线程扩展
    static void BM_ThreadedSearch(benchmark::State& state) {
        int num_threads = state.range(0);

        // 设置线程数
        benchmark::DoNotOptimize(num_threads);

        for (auto _ : state) {
            // 多线程搜索
            // ...
        }
    }

    BENCHMARK(BM_ThreadedSearch)
        -> Arg(1)
        -> Arg(2)
        -> Arg(4)
        -> Arg(8)
        -> Threads(1);  // 使用内部线程池

    // 运行基准测试
    // ./benchmark --benchmark_filter=Distance
    //              --benchmark_min_time=1.0
    //              --benchmark_repetitions=5
    //              --benchmark_display_aggregates_only=true

}
```

### 2.2 自定义测试框架

```cpp
namespace CustomBenchmark {

    // 自定义性能测试框架
    class PerformanceTestFramework {
    public:
        struct TestConfig {
            std::string test_name;
            int warmup_iterations;    // 预热迭代
            int test_iterations;      // 测试迭代
            int duration_ms;          // 最小持续时间
            std::map<std::string, std::string> parameters;
        };

        struct TestResult {
            std::string test_name;
            float min_us;
            float max_us;
            float avg_us;
            float median_us;
            float std_dev_us;
            float ops_per_sec;
            std::vector<float> samples;
        };

        // 运行测试
        TestResult RunTest(const TestConfig& config,
                          std::function<void()> func) {
            std::vector<float> latencies;

            // 1. 预热 (JIT编译、缓存预热)
            for (int i = 0; i < config.warmup_iterations; i++) {
                func();
            }

            // 2. 测试
            auto start = std::chrono::high_resolution_clock::now();
            auto end = start + std::chrono::milliseconds(config.duration_ms);

            int iterations = 0;
            while (std::chrono::high_resolution_clock::now() < end &&
                   iterations < config.test_iterations) {

                auto op_start = std::chrono::high_resolution_clock::now();
                func();
                auto op_end = std::chrono::high_resolution_clock::now();

                float latency_us = std::chrono::duration<
                    float, std::micro>(op_end - op_start).count();

                latencies.push_back(latency_us);
                iterations++;
            }

            // 3. 统计
            TestResult result;
            result.test_name = config.test_name;
            result.samples = latencies;

            std::sort(latencies.begin(), latencies.end());

            result.min_us = latencies.front();
            result.max_us = latencies.back();
            result.avg_us = std::accumulate(latencies.begin(), latencies.end(), 0.0f) / latencies.size();
            result.median_us = latencies[latencies.size() / 2];

            // 标准差
            float variance = 0;
            for (float lat : latencies) {
                float diff = lat - result.avg_us;
                variance += diff * diff;
            }
            result.std_dev_us = std::sqrt(variance / latencies.size());

            result.ops_per_sec = 1e6f / result.avg_us;

            return result;
        }

        // 比较两个版本
        bool ComparePerformance(const TestResult& baseline,
                              const TestResult& current,
                              float threshold_percent = 0.1f) {
            float baseline_avg = baseline.avg_us;
            float current_avg = current.avg_us;

            float regression = (current_avg - baseline_avg) / baseline_avg;

            if (regression > threshold_percent) {
                printf("PERFORMANCE REGRESSION DETECTED!\n");
                printf("  Baseline: %.2f us\n", baseline_avg);
                printf("  Current:  %.2f us\n", current_avg);
                printf("  Regression: %.2f%%\n", regression * 100);
                return false;
            }

            printf("Performance OK (improvement: %.2f%%)\n", -regression * 100);
            return true;
        }

        // 生成报告
        void GenerateReport(const std::vector<TestResult>& results,
                          const std::string& output_path) {
            std::ofstream out(output_path);

            // JSON格式
            out << "{\n";
            out << "  \"timestamp\": " << std::time(nullptr) << ",\n";
            out << "  \"tests\": [\n";

            for (size_t i = 0; i < results.size(); i++) {
                const auto& r = results[i];
                out << "    {\n";
                out << "      \"name\": \"" << r.test_name << "\",\n";
                out << "      \"avg_us\": " << r.avg_us << ",\n";
                out << "      \"median_us\": " << r.median_us << ",\n";
                out << "      \"std_dev_us\": " << r.std_dev_us << ",\n";
                out << "      \"ops_per_sec\": " << r.ops_per_sec << "\n";
                out << "    }" << (i < results.size() - 1 ? "," : "") << "\n";
            }

            out << "  ]\n";
            out << "}\n";
        }
    };

}
```

## 三、CI/CD集成

### 3.1 GitHub Actions集成

```yaml
# .github/workflows/performance.yml

name: Performance Tests

on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main ]

jobs:
  benchmark:
    runs-on: [self-hosted, performance]  # 或 ubuntu-latest

    steps:
    - name: Checkout code
      uses: actions/checkout@v3
      with:
        fetch-depth: 0  # 获取完整历史，用于比较

    - name: Install dependencies
      run: |
        sudo apt-get update
        sudo apt-get install -y \
          cmake \
          g++ \
          libbenchmark-dev \
          libgooglebenchmark-dev

    - name: Build benchmarks
      run: |
        cmake -B build -DCMAKE_BUILD_TYPE=Release
        cmake --build build --target benchmark

    - name: Run benchmarks
      run: |
        ./build/benchmark/benchmark_vector_search \
          --benchmark_format=json \
          --benchmark_out=benchmark_results.json \
          --benchmark_out_format=json \
          --benchmark_repetitions=5 \
          --benchmark_display_aggregates_only=true

    - name: Store benchmark result
      uses: benchmark-action/github-action-benchmark@v1
      with:
        tool: 'googlecpp'
        output-file-path: benchmark_results.json
        github-token: ${{ secrets.GITHUB_TOKEN }}
        auto-push: false  # 手动审核
        alert-threshold: '110%'  # 性能下降>10%告警
        comment-on-alert: true
        fail-on-alert: true
        alert-comment-cc-users: '@performance-team'

    - name: Upload benchmark results
      uses: actions/upload-artifact@v3
      with:
        name: benchmark-results
        path: benchmark_results.json

    # 可选: 发送到外部存储
    - name: Send to performance dashboard
      run: |
        curl -X POST https://metrics.example.com/api/benchmarks \
          -H "Content-Type: application/json" \
          -d @benchmark_results.json
```

### 3.2 性能基线管理

```cpp
namespace CI {

    // 性能基线管理
    class PerformanceBaselineManager {
    public:
        /*
        ------------------------------------------------
        基线管理策略:
        ------------------------------------------------

        1. 每次提交更新基线
        - 自动记录
        - 历史追溯
        - 趋势分析

        2. 主分支基线
        - 稳定版本
        - 用于PR对比
        - 定期更新

        3. 发布基线
        - 版本标记
        - SLA基准
        - 长期追踪
        */

        struct BaselineEntry {
            std::string commit_hash;
            std::string branch;
            PerformanceMetrics metrics;
            int64_t timestamp;
            std::string test_environment;  // ci-m01, ci-m02, ...
        };

        // 加载基线
        BaselineEntry LoadBaseline(const std::string& commit_hash) {
            // 从存储加载基线
            // 存储选项:
            // 1. 文件系统: baselines/<commit>.json
            // 2. 数据库: PostgreSQL, InfluxDB
            // 3. 对象存储: S3
            // 4. 专用服务: Buildkite Insights, GitHub Actions

            BaselineEntry entry;
            // ...
            return entry;
        }

        // 保存基线
        void SaveBaseline(const std::string& commit_hash,
                         const BaselineEntry& entry) {
            // 保存到存储
            std::ofstream out("baselines/" + commit_hash + ".json");

            // JSON格式
            out << "{\n";
            out << "  \"commit\": \"" << commit_hash << "\",\n";
            out << "  \"branch\": \"" << entry.branch << "\",\n";
            out << "  \"timestamp\": " << entry.timestamp << ",\n";
            out << "  \"environment\": \"" << entry.test_environment << "\",\n";
            out << "  \"metrics\": {\n";
            out << "    \"qps\": " << entry.metrics.qps << ",\n";
            out << "    \"p99_latency_ms\": " << entry.metrics.p99_latency_ms << ",\n";
            out << "    \"memory_mb\": " << entry.metrics.memory_usage_mb << "\n";
            out << "  }\n";
            out << "}\n";
        }

        // 对比性能
        struct ComparisonResult {
            bool passed;
            std::string message;
            std::vector<std::string> details;
        };

        ComparisonResult CompareWithBaseline(
            const std::string& current_commit,
            const std::string& baseline_commit) {

            BaselineEntry current = LoadBaseline(current_commit);
            BaselineEntry baseline = LoadBaseline(baseline_commit);

            ComparisonResult result;

            // QPS检查
            float qps_regression = (baseline.metrics.qps - current.metrics.qps) /
                                   baseline.metrics.qps;

            if (qps_regression > 0.10f) {  // 10%下降
                result.passed = false;
                result.message = "QPS regression detected";
                result.details.push_back(
                    "QPS dropped by " + std::to_string(qps_regression * 100) + "%");
            }

            // P99延迟检查
            float latency_regression = (current.metrics.p99_latency_ms -
                                      baseline.metrics.p99_latency_ms) /
                                      baseline.metrics.p99_latency_ms;

            if (latency_regression > 0.15f) {  // 15%增加
                result.passed = false;
                if (!result.message.empty()) result.message += ", ";
                result.message += "P99 latency regression";
                result.details.push_back(
                    "P99 latency increased by " + std::to_string(latency_regression * 100) + "%");
            }

            // 内存检查
            float memory_regression = (current.metrics.memory_usage_mb -
                                     baseline.metrics.memory_usage_mb) /
                                     baseline.metrics.memory_usage_mb;

            if (memory_regression > 0.20f) {  // 20%增加
                result.passed = false;
                if (!result.message.empty()) result.message += ", ";
                result.message += "Memory regression";
                result.details.push_back(
                    "Memory usage increased by " + std::to_string(memory_regression * 100) + "%");
            }

            if (result.passed) {
                result.message = "All performance checks passed";
            }

            return result;
        }

        // 历史趋势分析
        void AnalyzeTrend(const std::string& branch) {
            /*
            绘制性能趋势图:

            Time →
            QPS ┤
               │    ╭──╮
               │  ╭─╯  ╰─╮
               │╭─╯      ╰─╮
               └──────────────

            工具:
            - matplotlib + Python
            - Grafana
            - 自定义可视化
            */
        }
    };

}
```

## 四、自动化监控

### 4.1 持续性能监控

```cpp
namespace ContinuousMonitoring {

    // 持续性能监控系统
    class PerformanceMonitor {
    public:
        /*
        ------------------------------------------------
        监控架构:
        ------------------------------------------------

        Application
            ↓ (metrics)
        Collector (OpenTelemetry)
            ↓ (push/pull)
        Time Series DB (Prometheus, InfluxDB)
            ↓ (query)
        Alert Manager
            ↓ (notify)
        PagerDuty, Slack, Email

        Dashboard (Grafana)
            ↓ (visualize)
        Web UI
        */

        // 使用Prometheus Client Library
        #include <prometheus/registry.h>
        #include <prometheus/counter.h>
        #include <prometheus/histogram.h>
        #include <prometheus/gauge.h>

        class PrometheusMetrics {
        public:
            PrometheusMetrics() {
                // 创建Registry
                registry_ = std::make_shared<prometheus::Registry>();

                // QPS Counter
                auto& qps_family = prometheus::BuildCounter()
                    .Name("vector_search_queries_total")
                    .Help("Total number of search queries")
                    .Register(*registry_);

                qps_counter_ = &qps_family.Add({});

                // 延迟 Histogram
                auto& latency_family = prometheus::BuildHistogram()
                    .Name("vector_search_latency_seconds")
                    .Help("Search query latency")
                    .Register(*registry_);

                latency_histogram_ = &latency_family.Add(
                    {},
                    prometheus::Histogram::BucketBoundaries{
                        0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0
                    });

                // 错误率 Counter
                auto& error_family = prometheus::BuildCounter()
                    .Name("vector_search_errors_total")
                    .Help("Total number of errors")
                    .Register(*registry_);

                error_counter_ = &error_family.Add({});

                // 内存使用 Gauge
                auto& memory_family = prometheus::BuildGauge()
                    .Name("vector_search_memory_bytes")
                    .Help("Current memory usage")
                    .Register(*registry_);

                memory_gauge_ = &memory_family.Add({});

                // 启动Exporter
                exposer_ = std::make_unique<prometheus::Exposer>(
                    ":9090"  // metrics端口
                );

                exposer_->RegisterCollectable(registry_);
            }

            // 记录查询
            void RecordQuery(double latency_seconds, bool success) {
                qps_counter_->Increment();
                latency_histogram_->Observe(latency_seconds);

                if (!success) {
                    error_counter_->Increment();
                }
            }

            // 更新内存使用
            void UpdateMemoryUsage(size_t bytes) {
                memory_gauge_->Set(bytes);
            }

        private:
            std::shared_ptr<prometheus::Registry> registry_;
            prometheus::Counter* qps_counter_;
            prometheus::Histogram* latency_histogram_;
            prometheus::Counter* error_counter_;
            prometheus::Gauge* memory_gauge_;
            std::unique_ptr<prometheus::Exposer> exposer_;
    };

    // 仪表化向量搜索
    class InstrumentedVectorSearch {
    public:
        InstrumentedVectorSearch() {
            metrics_ = std::make_unique<PrometheusMetrics>();
        }

        std::vector<Result> Search(const std::vector<float>& query, int k) {
            auto start = std::chrono::high_resolution_clock::now();

            try {
                // 执行搜索
                auto results = vector_index_->SearchIndex(query, k);

                auto end = std::chrono::high_resolution_clock::now();
                double latency = std::chrono::duration<double>(end - start).count();

                // 记录指标
                metrics_->RecordQuery(latency, true);

                return results;
            }
            catch (...) {
                auto end = std::chrono::high_resolution_clock::now();
                double latency = std::chrono::duration<double>(end - start).count();

                metrics_->RecordQuery(latency, false);
                throw;
            }
        }

    private:
        std::unique_ptr<VectorIndex> vector_index_;
        std::unique_ptr<PrometheusMetrics> metrics_;
    };

}
```

### 4.2 告警规则

```yaml
# Prometheus告警规则

groups:
  - name: vector_search_performance
    interval: 30s
    rules:
      # QPS下降告警
      - alert: LowQPS
        expr: rate(vector_search_queries_total[5m]) < 1000
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "QPS below threshold"
          description: "QPS is {{ $value }} for the last 5 minutes"

      # P99延迟告警
      - alert: HighP99Latency
        expr: |
          histogram_quantile(0.99,
            rate(vector_search_latency_seconds_bucket[5m])
          ) > 0.1
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "P99 latency too high"
          description: "P99 latency is {{ $value }}s"

      # 错误率告警
      - alert: HighErrorRate
        expr: |
          (rate(vector_search_errors_total[5m]) /
           rate(vector_search_queries_total[5m])) > 0.01
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "High error rate"
          description: "Error rate is {{ $value | humanizePercentage }}"

      # 内存泄漏告警
      - alert: MemoryLeak
        expr: |
          predict_linear(vector_search_memory_bytes[1h], 3600) >
          vector_search_memory_bytes * 1.5
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Possible memory leak"
          description: "Memory is growing at {{ $value | humanize }}B/h"
```

## 五、实战案例

### 5.1 自动化性能测试流水线

```cpp
namespace Automation {

    // 完整的自动化测试流水线
    class AutomatedTestPipeline {
    public:
        void RunPipeline(const std::string& commit_hash) {
            printf("=== Starting Performance Test Pipeline ===\n");
            printf("Commit: %s\n\n", commit_hash.c_str());

            // Stage 1: 编译
            printf("Stage 1: Building...\n");
            if (!Build()) {
                printf("Build failed, aborting\n");
                return;
            }

            // Stage 2: 单元测试
            printf("\nStage 2: Unit Tests...\n");
            if (!RunUnitTests()) {
                printf("Unit tests failed\n");
            }

            // Stage 3: 微基准测试
            printf("\nStage 3: Micro Benchmarks...\n");
            auto micro_results = RunMicroBenchmarks();

            // Stage 4: 组件测试
            printf("\nStage 4: Component Benchmarks...\n");
            auto component_results = RunComponentBenchmarks();

            // Stage 5: 端到端测试
            printf("\nStage 5: End-to-End Tests...\n");
            auto e2e_results = RunEndToEndTests();

            // Stage 6: 负载测试
            printf("\nStage 6: Load Tests...\n");
            auto load_results = RunLoadTests();

            // Stage 7: 性能回归检查
            printf("\nStage 7: Regression Check...\n");
            auto baseline = LoadBaselineBaseline("main");
            bool regression_detected = CheckRegression(baseline, {
                {"micro", micro_results},
                {"component", component_results},
                {"e2e", e2e_results},
                {"load", load_results}
            });

            // Stage 8: 生成报告
            printf("\nStage 8: Generating Report...\n");
            GenerateReport({
                {"micro", micro_results},
                {"component", component_results},
                {"e2e", e2e_results},
                {"load", load_results}
            });

            // Stage 9: 质量门禁
            printf("\nStage 9: Quality Gate...\n");
            if (regression_detected) {
                printf("❌ FAILED: Performance regression detected\n");
                printf("Action required: Review and fix before merging\n");
            }
            else {
                printf("✅ PASSED: All performance checks OK\n");
                printf("Action: Safe to merge\n");
            }

            // Stage 10: 保存结果
            printf("\nStage 10: Saving Results...\n");
            SaveResults(commit_hash);
        }

    private:
        bool Build() {
            // 编译带优化的Release版本
            // cmake -DCMAKE_BUILD_TYPE=Release
            return true;
        }

        bool RunUnitTests() {
            // ctest --output-on-failure
            return true;
        }

        std::map<std::string, float> RunMicroBenchmarks() {
            // 运行微基准测试
            return {
                {"distance_calculation", 0.5f},
                {"top_k_selection", 0.3f}
            };
        }

        std::map<std::string, float> RunComponentBenchmarks() {
            return {
                {"index_build", 120.0f},
                {"index_load", 5.0f}
            };
        }

        std::map<std::string, float> RunEndToEndTests() {
            return {
                {"qps", 15000.0f},
                {"p99_latency_ms", 20.0f}
            };
        }

        std::map<std::string, float> RunLoadTests() {
            // 持续1小时高负载测试
            return {
                {"memory_stable", 1.0f},  // 1 = stable
                {"cpu_avg", 60.0f}
            };
        }

        PerformanceBaselineManager::BaselineEntry LoadBaselineBaseline(
            const std::string& branch) {
            return {};
        }

        bool CheckRegression(
            const PerformanceBaselineManager::BaselineEntry& baseline,
            const std::map<std::string, std::map<std::string, float>>& results) {
            // 检查性能回归
            return false;  // false = no regression
        }

        void GenerateReport(
            const std::map<std::string, std::map<std::string, float>>& results) {
        }

        void SaveResults(const std::string& commit_hash) {
        }
    };

}
```

## 六、课程总结

### 关键要点

1. **测试类型**: 微基准、组件、端到端、负载、压力
2. **基准工具**: Google Benchmark、自定义框架
3. **CI集成**: GitHub Actions、自动对比、告警
4. **监控指标**: QPS、延迟、资源使用、错误率
5. **质量门禁**: 自动检测、阻断合并

### 工具链

| 功能 | 工具 | 用途 |
|------|------|------|
| 基准测试 | Google Benchmark | C++微基准 |
| 宏基准测试 | wrk, ab | HTTP负载 |
| 监控 | Prometheus | 指标收集 |
| 可视化 | Grafana | 仪表板 |
| 告警 | AlertManager | 告警路由 |

### 性能测试检查清单

- [ ] 编写基准测试
- [ ] 集成到CI/CD
- [ ] 设置性能基线
- [ ] 配置回归检测
- [ ] 建立告警规则
- [ ] 创建监控仪表板
- [ ] 定义质量门禁
- [ ] 定期审查趋势

### 扩展资源

- [Google Benchmark](https://github.com/google/benchmark)
- [Prometheus Best Practices](https://prometheus.io/docs/practices/)
- [Continuous Benchmarking](https://github.com/benchmark-action/github-action-benchmark)

---

**课程提醒**: 性能回归测试是持续性能保障的基石。建议在项目早期就建立测试框架，与功能测试并行。记住：自动化测试的价值在于频繁运行，让问题在开发阶段就被发现。

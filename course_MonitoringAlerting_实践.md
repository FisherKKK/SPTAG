# 监控与告警系统 - 生产可观测性

## 课程目标

通过本课程，你将：
1. 设计监控体系架构
2. 实现多维度告警
3. 建立仪表板系统
4. 实战：构建完整监控体系

## 一、可观测性三大支柱

### 1.1 Metrics、Logs、Traces

```cpp
/*
可观测性 (Observability):

1. Metrics (指标)
   - 数值型时间序列数据
   - 聚合后可查询
   - 示例: QPS, CPU使用率, 延迟

2. Logs (日志)
   - 离散事件记录
   - 文本形式
   - 示例: 错误日志、访问日志

3. Traces (追踪)
   - 请求链路追踪
   - 分布式上下文
   - 示例: 跨服务调用链

可视化层次:
Metrics → 仪表板 (Grafana)
Logs → 日志聚合 (ELK)
Traces → 依赖图 (Jaeger)
*/
```

### 1.2 监控架构

```cpp
namespace Monitoring {

    // 监控系统架构
    class MonitoringArchitecture {
    public:
        /*
        ------------------------------------------------
        监控数据流:
        ------------------------------------------------

        Application
            ↓ (metrics)
        Collector (OpenTelemetry, Telegraf)
            ↓ (push/pull)
        TSDB (Prometheus, InfluxDB, TimescaleDB)
            ↓ (query)
        AlertManager
            ↓ (alert)
        PagerDuty, Slack, Email
            ↓ (visualize)
        Grafana
        */

        // 指标分类
        enum class MetricCategory {
            // 业务指标
            Business,

            // 应用指标
            Application,

            // 基础设施指标
            Infrastructure,

            // 自定义指标
            Custom
        };

        // RED方法 (Rate, Errors, Duration)
        struct REDMetrics {
            // Rate: 请求速率
            float requests_per_second;
            float successful_requests_per_second;
            float failed_requests_per_second;

            // Errors: 错误
            float error_rate;              // 错误率
            std::map<std::string, int> error_counts;  // 错误类型统计

            // Duration: 延迟
            float avg_duration_ms;
            float p50_duration_ms;
            float p90_duration_ms;
            float p95_duration_ms;
            float p99_duration_ms;

            // 辅助指标
            float saturation;             // 饱和度
            int concurrent_requests;      // 并发请求数
        };

        // USE方法 (Utilization, Saturation, Errors)
        struct USEMetrics {
            // Utilization: 利用率
            float cpu_utilization;
            float memory_utilization;
            float disk_utilization;
            float network_utilization;

            // Saturation: 饱和度
            float queue_length;
            float load_average;

            // Errors: 错误
            int error_count;
        };

    };

}
```

## 二、指标收集

### 2.1 Prometheus集成

```cpp
namespace Prometheus {

    // Prometheus指标收集
    class PrometheusCollector {
    public:
        // Counter: 单调递增计数器
        class Counter {
        public:
            Counter(const std::string& name, const std::string& help) {
                auto& family = prometheus::BuildCounter()
                    .Name(name)
                    .Help(help)
                    .Register(*registry_);

                counter_ = &family.Add({});
            }

            void Increment() {
                counter_->Increment();
            }

            void Increment(double value) {
                counter_->Increment(value);
            }

        private:
            prometheus::Counter* counter_;
            static std::shared_ptr<prometheus::Registry> registry_;
        };

        // Gauge: 可增可减的仪表
        class Gauge {
        public:
            Gauge(const std::string& name, const std::string& help) {
                auto& family = prometheus::BuildGauge()
                    .Name(name)
                    .Help(help)
                    .Register(*registry_);

                gauge_ = &family.Add({});
            }

            void Set(double value) {
                gauge_->Set(value);
            }

            void Increment() {
                gauge_->Increment();
            }

            void Decrement() {
                gauge_->Decrement();
            }

        private:
            prometheus::Gauge* gauge_;
        };

        // Histogram: 直方图
        class Histogram {
        public:
            Histogram(const std::string& name, const std::string& help) {
                auto& family = prometheus::BuildHistogram()
                    .Name(name)
                    .Help(help)
                    .Register(*registry_);

                histogram_ = &family.Add({},
                    prometheus::Histogram::BucketBoundaries{
                        0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0
                    });
            }

            void Observe(double value) {
                histogram_->Observe(value);
            }

        private:
            prometheus::Histogram* histogram_;
        };

        // Summary: 摘要
        class Summary {
        public:
            Summary(const std::string& name, const std::string& help) {
                auto& family = prometheus::BuildSummary()
                    .Name(name)
                    .Help(help)
                    .Register(*registry_);

                summary_ = &family.Add({});
            }

            void Observe(double value) {
                summary_->Observe(value);
            }

        private:
            prometheus::Summary* summary_;
        };

        // 向量搜索服务指标
        class VectorSearchMetrics {
        public:
            VectorSearchMetrics() {
                // 定义指标
                queries_total = std::make_unique<Counter>(
                    "vector_search_queries_total",
                    "Total number of search queries"
                );

                query_latency = std::make_unique<Histogram>(
                    "vector_search_query_duration_seconds",
                    "Search query latency"
                );

                active_queries = std::make_unique<Gauge>(
                    "vector_search_active_queries",
                    "Number of active queries"
                );

                index_size = std::make_unique<Gauge>(
                    "vector_search_index_size_bytes",
                    "Current index size"
                );

                cache_hits = std::make_unique<Counter>(
                    "vector_search_cache_hits_total",
                    "Total cache hits"
                );

                cache_misses = std::make_unique<Counter>(
                    "vector_search_cache_misses_total",
                    "Total cache misses"
                );
            }

            // 记录查询
            void RecordQuery(double latency_seconds) {
                queries_total->Increment();
                query_latency->Observe(latency_seconds);
            }

            // 更新活跃查询
            void UpdateActiveQueries(int count) {
                active_queries->Set(count);
            }

            // 缓存命中
            void RecordCacheHit() {
                cache_hits->Increment();
            }

            // 缓存未命中
            void RecordCacheMiss() {
                cache_misses->Increment();
            }

        private:
            std::unique_ptr<Counter> queries_total;
            std::unique_ptr<Histogram> query_latency;
            std::unique_ptr<Gauge> active_queries;
            std::unique_ptr<Gauge> index_size;
            std::unique_ptr<Counter> cache_hits;
            std::unique_ptr<Counter> cache_misses;
        };

    }

}
```

### 2.2 自定义指标

```cpp
namespace CustomMetrics {

    // 自定义业务指标
    class BusinessMetrics {
    public:
        /*
        ------------------------------------------------
        业务指标示例:
        ------------------------------------------------

        1. 搜索质量指标
        - Recall@K: 召回率
        - Precision@K: 精确度
        - NDCG: 归一化折损累积增益

        2. 用户体验指标
        - Zero结果率: 无结果比例
        - 点击率: 结果点击率
        - 转化率: 结果转化率

        3. 系统性能指标
        - 索引新鲜度: 数据延迟
        - 覆盖率: 向量覆盖率
        */

        struct QualityMetrics {
            float recall_at_10;
            float precision_at_10;
            float ndcg_at_10;
            float zero_results_rate;
        };

        // 质量指标收集器
        class QualityMetricsCollector {
        public:
            void RecordSearchResult(const std::vector<Result>& results,
                                   const std::vector<int>& ground_truth) {
                // 计算Recall@10
                int hits = 0;
                for (int i = 0; i < std::min(10, (int)results.size()); i++) {
                    for (int gt : ground_truth) {
                        if (results[i].VID == gt) {
                            hits++;
                            break;
                        }
                    }
                }
                float recall = static_cast<float>(hits) /
                              std::min(10, (int)ground_truth.size());

                // 记录指标
                recall_histogram_->Observe(recall);

                if (results.empty()) {
                    zero_results_counter_->Increment();
                }
            }

        private:
            prometheus::Histogram* recall_histogram_;
            prometheus::Counter* zero_results_counter_;
        };

    };

}
```

## 三、告警系统

### 3.1 告警规则设计

```yaml
# alert_rules.yml

groups:
  - name: vector_search_alerts
    interval: 30s
    rules:
      # 高P99延迟告警
      - alert: HighP99Latency
        expr: |
          histogram_quantile(0.99,
            rate(vector_search_query_duration_seconds_bucket[5m])
          ) > 0.1
        for: 5m
        labels:
          severity: critical
          team: search
        annotations:
          summary: "P99 latency above 100ms"
          description: "P99 latency is {{ $value }}s for last 5 minutes"
          runbook_url: "https://docs.example.com/runbooks/high-latency"

      # 低QPS告警
      - alert: LowQPS
        expr: |
          rate(vector_search_queries_total[5m]) < 100
        for: 10m
        labels:
          severity: warning
          team: search
        annotations:
          summary: "QPS below threshold"
          description: "Current QPS is {{ $value }}"

      # 高错误率告警
      - alert: HighErrorRate
        expr: |
          (
            rate(vector_search_errors_total[5m]) /
            rate(vector_search_queries_total[5m])
          ) > 0.01
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "Error rate above 1%"
          description: "Error rate is {{ $value | humanizePercentage }}"

      # 内存泄漏告警
      - alert: MemoryLeak
        expr: |
          predict_linear(vector_search_memory_bytes[1h], 3600) >
          vector_search_memory_bytes * 1.5
        for: 15m
        labels:
          severity: warning
        annotations:
          summary: "Possible memory leak detected"
          description: "Memory growing at {{ $value | humanize }}B/h"

      # 磁盘空间告警
      - alert: DiskSpaceLow
        expr: |
          (
            node_filesystem_avail_bytes{mountpoint="/data"}
            /
            node_filesystem_size_bytes{mountpoint="/data"}
          ) < 0.1
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Disk space low"
          description: "Only {{ $value | humanizePercentage }} free"
```

### 3.2 告警路由

```cpp
namespace Alerting {

    // 告警路由系统
    class AlertRouter {
    public:
        /*
        ------------------------------------------------
        告警路由策略:
        ------------------------------------------------

        1. 基于严重程度
           - P0 (Critical): 立即通知，电话+短信
           - P1 (High): 15分钟内，Slack+邮件
           - P2 (Medium): 1小时内，邮件
           - P3 (Low): 每日摘要

        2. 基于时间
           - 工作时间: Slack
           - 非工作时间: 电话
           - 周末: 升级严重程度

        3. 基于团队
           - 按团队分派
           - on-call轮值
           - 升级链

        4. 抑制重复告警
           - 相同告警聚合
           - 时间窗口内只发一次
        */

        struct Alert {
            std::string alert_name;
            std::string severity;
            std::string message;
            std::map<std::string, std::string> labels;
            std::map<std::string, std::string> annotations;
            int64_t timestamp;
        };

        struct RoutingRule {
            std::string name;
            std::function<bool(const Alert&)> matcher;  // 匹配条件
            std::vector<std::string> recipients;         // 接收人
            std::vector<std::string> channels;            // 通知渠道
            std::function<bool(const Alert&)> suppressor; // 抑制条件
        };

        class AlertManager {
        public:
            void AddRule(const RoutingRule& rule) {
                rules_.push_back(rule);
            }

            void ProcessAlert(const Alert& alert) {
                printf("=== Processing Alert ===\n");
                printf("Name: %s\n", alert.alert_name.c_str());
                printf("Severity: %s\n", alert.severity.c_str());
                printf("Message: %s\n", alert.message.c_str());

                for (const auto& rule : rules_) {
                    // 1. 检查是否匹配
                    if (!rule.matcher(alert)) {
                        continue;
                    }

                    // 2. 检查是否应该抑制
                    if (rule.suppressor && rule.suppressor(alert)) {
                        printf("Alert suppressed by rule: %s\n", rule.name.c_str());
                        continue;
                    }

                    // 3. 路由告警
                    printf("Routing via rule: %s\n", rule.name.c_str());
                    RouteAlert(alert, rule);
                }
            }

        private:
            void RouteAlert(const Alert& alert, const RoutingRule& rule) {
                for (const auto& channel : rule.channels) {
                    if (channel == "pagerduty") {
                        SendToPagerDuty(alert);
                    }
                    else if (channel == "slack") {
                        SendToSlack(alert);
                    }
                    else if (channel == "email") {
                        SendEmail(alert);
                    }
                    else if (channel == "webhook") {
                        SendWebhook(alert);
                    }
                }
            }

            void SendToPagerDuty(const Alert& alert) {
                // PagerDuty API v2
                // POST https://api.pagerduty.com/v2/environments/{id}/alerts
            }

            void SendToSlack(const Alert& alert) {
                // Slack Incoming Webhook
                // POST https://hooks.slack.com/services/...
            }

            void SendEmail(const Alert& alert) {
                // SMTP发送邮件
            }

            void SendWebhook(const Alert& alert) {
                // 通用webhook
                // 使用curl发送HTTP请求
            }

            std::vector<RoutingRule> rules_;
        };

    }

}
```

## 四、可视化仪表板

### 4.1 Grafana仪表板

```cpp
namespace Dashboard {

    // Grafana仪表板定义
    // 导入到Grafana: Dashboard → Import → Paste JSON

    std::string GetGrafanaDashboard() {
        return R"({
  "dashboard": {
    "title": "Vector Search Performance",
    "tags": ["vector", "search", "performance"],
    "timezone": "browser",
    "panels": [
      {
        "title": "QPS Overview",
        "type": "graph",
        "targets": [
          {
            "expr": "rate(vector_search_queries_total[5m])",
            "legendFormat": "QPS"
          },
          {
            "expr": "rate(vector_search_queries_total{status=\"success\"}[5m])",
            "legendFormat": "Success QPS"
          }
        ],
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0}
      },
      {
        "title": "Latency Heatmap",
        "type": "heatmap",
        "targets": [
          {
            "expr": "histogram_quantile(0.50, rate(vector_search_query_duration_seconds_bucket[5m]))",
            "legendFormat": "p50"
          },
          {
            "expr": "histogram_quantile(0.95, rate(vector_search_query_duration_seconds_bucket[5m]))",
            "legendFormat": "p95"
          },
          {
            "expr": "histogram_quantile(0.99, rate(vector_search_query_duration_seconds_bucket[5m]))",
            "legendFormat": "p99"
          }
        ],
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 0}
      },
      {
        "title": "Resource Usage",
        "type": "stat",
        "targets": [
          {
            "expr": "vector_search_memory_bytes / 1024 / 1024 / 1024",
            "legendFormat": "Memory (GB)"
          },
          {
            "expr": "rate(process_cpu_seconds_total{job=\"vector-search\"}[5m]) * 100",
            "legendFormat": "CPU %"
          }
        ],
        "gridPos": {"h": 4, "w": 6, "x": 0, "y": 8}
      }
    ]
  }
})";
    }

    // 仪表板即代码 (Dashboard as Code)
    class DashboardManager {
    public:
        // 从文件加载仪表板
        void LoadDashboard(const std::string& dashboard_file) {
            std::ifstream file(dashboard_file);
            std::string content((std::istreambuf_iterator<char>(file)),
                               std::istreambuf_iterator<char>());

            // 通过Grafana API创建仪表板
            CreateDashboard(content);
        }

        // 更新仪表板
        void UpdateDashboard(const std::string& dashboard_uid,
                            const std::string& dashboard_json) {
            // PUT /api/dashboards/uid/{dashboard_uid}
        }

    private:
        void CreateDashboard(const std::string& dashboard_json) {
            // POST /api/dashboards/db
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **可观测性**: Metrics、Logs、Traces
2. **指标收集**: Prometheus、OpenTelemetry
3. **告警设计**: 严重程度、路由、抑制
4. **可视化**: Grafana仪表板

### 监控检查清单

- [ ] 定义关键指标
- [ ] 设置收集器
- [ ] 配置告警规则
- [ ] 建立仪表板
- [ ] 配置告警路由
- [ ] 设置on-call轮值
- [ ] 编写runbook
- [ ] 定期审查告警

### 扩展资源

- [Prometheus Best Practices](https://prometheus.io/docs/practices/)
- [Grafana Dashboards](https://grafana.com/grafana/dashboards/)
- [AlertManager](https://prometheus.io/docs/alerting/latest/overview/)

---

**课程提醒**: 监控的目标是可观测性和快速响应。不要监控一切，监控关键指标。好的告警应该是可操作的、有上下文的。

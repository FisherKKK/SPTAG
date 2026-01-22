# 灾难恢复与高可用 - 生产级可靠性保障

## 课程目标

通过本课程，你将：
1. 设计高可用架构
2. 实现数据备份与恢复
3. 建立故障检测与转移
4. 实战：容灾演练

## 一、高可用架构

### 1.1 可靠性基础

```cpp
/*
可靠性指标:

1. MTBF (Mean Time Between Failures)
   平均故障间隔时间
   - 硬件: 10,000-50,000小时
   - 软件: 不确定

2. MTTR (Mean Time To Repair)
   平均修复时间
   - 自动切换: <1分钟
   - 手动切换: 30-60分钟

3. 可用性 (Availability)
   = MTBF / (MTBF + MTTR)

   可用性等级:
   - 99%: 3.65天/年停机
   - 99.9% (三个九): 8.7小时/年
   - 99.99% (四个九): 52分钟/年
   - 99.999% (五个九): 5分钟/年
   - 99.9999% (六个九): 31秒/年

4. RPO (Recovery Point Objective)
   恢复点目标
   - 可接受的数据丢失量
   - 通常: 0秒(同步) 到 1小时

5. RTO (Recovery Time Objective)
   恢复时间目标
   - 业务中断容忍时间
   - 通常: <5分钟到<1小时
*/
```

### 1.2 故障模式

```cpp
namespace HighAvailability {

    // 故障类型分析
    class FailureModes {
    public:
        /*
        ------------------------------------------------
        故障分类:
        ------------------------------------------------

        1. 硬件故障
        - CPU故障
        - 内存故障
        - 磁盘故障
        - 网络故障
        - 电源故障

        2. 软件故障
        - Bug
        - 内存泄漏
        - 死锁
        - 资源耗尽

        3. 网络故障
        - 丢包
        - 延迟尖峰
        - 分区
        - DDoS

        4. 人为故障
        - 误操作
        - 配置错误
        - 删除错误

        5. 环境故障
        - 机房断电
        - 空调故障
        - 自然灾害
        */

        // 单点故障 (SPOF) 分析
        struct SPOFAnalysis {
            std::string component;
            bool is_spof;
            std::string impact;
            std::string mitigation;

            // 缓解措施
            // 1. 冗余: 多副本
            // 2. 故障检测: 健康检查
            // 3. 自动转移: 故障转移
            // 4. 降级: 优雅降级
        };

        // 系统性SPOF检查
        std::vector<SPOFAnalysis> AnalyzeSPOFs() {
            return {
                {
                    "Application Server",
                    true,  // 如果只有1个实例
                    "服务完全不可用",
                    "部署多实例 + 负载均衡"
                },
                {
                    "Database",
                    true,
                    "数据不可访问",
                    "主从复制 + 自动切换"
                },
                {
                    "Load Balancer",
                    true,
                    "流量无法分发",
                    "多LB + VIP/Anycast"
                },
                {
                    "Power Supply",
                    true,
                    "服务器断电",
                    "双电源 + UPS"
                },
                {
                    "Network Switch",
                    true,
                    "网络隔离",
                    "多交换机 + Bond"
                },
                {
                    "DNS",
                    true,
                    "域名无法解析",
                    "多DNS提供商"
                }
            };
        }
    };

}
```

### 1.3 高可用模式

```cpp
namespace HighAvailability {

    // 高可用架构模式
    class HAPatterns {
    public:
        /*
        ------------------------------------------------
        高可用模式:
        ------------------------------------------------

        1. 主备模式 (Active-Passive)
           - 主节点处理请求
           - 备节点待机
           - 故障时切换

           优点: 资源利用率低，切换简单
           缺点: 浪费备节点资源

        2. 主主模式 (Active-Active)
           - 多节点同时处理请求
           - 负载分散
           - 任一节点故障，流量转移

           优点: 资源利用率高
           缺点: 一致性复杂

        3. 集群模式 (Cluster)
           - 多节点协同
           - 共享状态或分布式协议
           - 自动故障转移

           优点: 可扩展
           缺点: 复杂度高

        4. 多活模式 (Multi-Active)
           - 多个数据中心同时服务
           - 流量就近接入
           - 跨数据中心同步

           优点: 极高可用性
           缺点: 实现复杂，成本高
        */

        // 主备模式实现
        template<typename T>
        class ActivePassive {
        public:
            ActivePassive() {
                primary_ = std::make_unique<T>();
                secondary_ = std::make_unique<T>();

                // 备节点启动但不服务
                secondary_->Start();
                secondary_->SetStandby();

                primary_->Start();
            }

            // 故障检测
            void Monitor() {
                while (running_) {
                    if (!IsHealthy(primary_)) {
                        printf("Primary failed, initiating failover...\n");

                        // 故障转移
                        Failover();

                        // 等待主节点恢复
                        WaitForPrimaryRecovery();
                    }

                    std::this_thread::sleep_for(std::chrono::seconds(5));
                }
            }

        private:
            bool IsHealthy(std::unique_ptr<T>& node) {
                // 健康检查
                // 1. 心跳检测
                // 2. 响应时间
                // 3. 错误率
                return node->HealthCheck();
            }

            void Failover() {
                printf("Promoting secondary to primary...\n");

                // 1. 停止主节点（如果还活着）
                primary_->Stop();

                // 2. 提升备节点
                secondary_->SetActive();

                // 3. 更新路由
                UpdateRouting(secondary_->GetEndpoint());

                // 4. 通知运维
                NotifyOps("Failover completed");

                // 交换角色
                std::swap(primary_, secondary_);
            }

            void WaitForPrimaryRecovery() {
                // 等待原主节点恢复
                // 恢复后作为新的备节点
            }

            void UpdateRouting(const std::string& endpoint) {
                // 更新VIP、DNS等
            }

            void NotifyOps(const std::string& message) {
                // 发送告警
            }

            std::unique_ptr<T> primary_;
            std::unique_ptr<T> secondary_;
            bool running_ = true;
        };

        // 主主模式实现
        template<typename T>
        class ActiveActive {
        public:
            ActiveActive(int num_instances) {
                for (int i = 0; i < num_instances; i++) {
                    auto instance = std::make_unique<T>();
                    instance->Start();
                    instances_.push_back(std::move(instance));
                }
            }

            // 添加实例
            void AddInstance() {
                auto instance = std::make_unique<T>();
                instance->Start();
                instances_.push_back(std::move(instance));

                // 更新负载均衡配置
                RebalanceLoad();
            }

            // 移除实例
            void RemoveInstance(int instance_id) {
                instances_[instance_id]->Stop();
                instances_.erase(instances_.begin() + instance_id);

                RebalanceLoad();
            }

        private:
            void RebalanceLoad() {
                // 重新分配流量
                // 例如: 更新Nginx upstream配置
            }

            std::vector<std::unique_ptr<T>> instances_;
        };

    };

}
```

## 二、数据备份与恢复

### 2.1 备份策略

```cpp
namespace Backup {

    // 备份策略
    class BackupStrategy {
    public:
        /*
        ------------------------------------------------
        备份类型:
        ------------------------------------------------

        1. 全量备份 (Full Backup)
        - 备份所有数据
        - 恢复快
        - 备份慢、空间大

        2. 增量备份 (Incremental Backup)
        - 只备份自上次备份后的变化
        - 备份快、空间小
        - 恢复慢（需要合并）

        3. 差异备份 (Differential Backup)
        - 备份自上次全量备份后的变化
        - 平衡备份和恢复速度

        备份金字塔:
              ├─ 每日增量备份 (保留7天)
        全量  ├─ 每周差异备份 (保留4周)
              └─ 每月全量备份 (保留12个月)
        */

        struct BackupConfig {
            // 备份类型
            enum class Type {
                Full,           // 全量
                Incremental,    // 增量
                Differential   // 差异
            } type;

            // 备份位置
            std::string backup_path;      // 本地路径
            std::string s3_bucket;        // S3桶
            std::string gcs_bucket;       // GCS桶

            // 备份计划
            std::string cron_schedule;    // crontab格式
            int retention_days;           // 保留天数

            // 压缩
            bool compress;                // 启用压缩
            std::string compression_type;  // gzip, lz4, zstd

            // 加密
            bool encrypt;
            std::string encryption_key;

            // 验证
            bool verify_after_backup;     // 备份后验证
        };

        // 执行备份
        bool PerformBackup(const BackupConfig& config) {
            printf("=== Starting Backup ===\n");
            printf("Type: %d\n", static_cast<int>(config.type));
            printf("Path: %s\n", config.backup_path.c_str());

            auto start = std::chrono::system_clock::now();

            // 1. 准备备份
            std::string backup_file = PrepareBackupFile(config);

            // 2. 执行备份
            if (!DumpData(backup_file, config)) {
                printf("Backup failed\n");
                return false;
            }

            // 3. 压缩
            if (config.compress) {
                if (!CompressFile(backup_file, config.compression_type)) {
                    printf("Compression failed\n");
                    return false;
                }
            }

            // 4. 加密
            if (config.encrypt) {
                if (!EncryptFile(backup_file, config.encryption_key)) {
                    printf("Encryption failed\n");
                    return false;
                }
            }

            // 5. 上传到远程存储
            if (!config.s3_bucket.empty()) {
                UploadToS3(backup_file, config.s3_bucket);
            }

            // 6. 验证
            if (config.verify_after_backup) {
                if (!VerifyBackup(backup_file)) {
                    printf("Backup verification failed\n");
                    return false;
                }
            }

            auto end = std::chrono::system_clock::now();
            auto duration = std::chrono::duration_cast<std::chrono::seconds>(end - start);

            printf("Backup completed in %ld seconds\n", duration.count());

            // 7. 清理旧备份
            CleanupOldBackups(config.retention_days);

            return true;
        }

        // 恢复数据
        bool RestoreData(const std::string& backup_file,
                        const std::string& encryption_key = "") {
            printf("=== Starting Restore ===\n");
            printf("Backup: %s\n", backup_file.c_str());

            // 1. 下载备份（如果是远程）
            std::string local_file = backup_file;
            if (IsRemoteBackup(backup_file)) {
                local_file = DownloadFromRemote(backup_file);
            }

            // 2. 解密
            if (!encryption_key.empty()) {
                if (!DecryptFile(local_file, encryption_key)) {
                    printf("Decryption failed\n");
                    return false;
                }
            }

            // 3. 解压
            if (IsCompressed(local_file)) {
                if (!DecompressFile(local_file)) {
                    printf("Decompression failed\n");
                    return false;
                }
            }

            // 4. 恢复数据
            if (!LoadData(local_file)) {
                printf("Data restore failed\n");
                return false;
            }

            // 5. 验证
            if (!VerifyRestoredData()) {
                printf("Data verification failed\n");
                return false;
            }

            printf("Restore completed successfully\n");
            return true;
        }

    private:
        std::string PrepareBackupFile(const BackupConfig& config) {
            // 生成备份文件名
            // 格式: backup_<type>_<timestamp>.<ext>
            auto now = std::chrono::system_clock::now();
            auto timestamp = std::chrono::system_clock::to_time_t(now);

            char filename[256];
            snprintf(filename, sizeof(filename),
                    "backup_%d_%ld.dat",
                    static_cast<int>(config.type),
                    timestamp);

            return config.backup_path + "/" + filename;
        }

        bool DumpData(const std::string& file, const BackupConfig& config) {
            // SPTAG索引备份
            // vector_index_->SaveIndex(file);
            return true;
        }

        bool CompressFile(const std::string& file, const std::string& type) {
            // 使用zstd、gzip等压缩
            std::string cmd = "zstd -f " + file;
            return system(cmd.c_str()) == 0;
        }

        bool EncryptFile(const std::string& file, const std::string& key) {
            // 使用openssl加密
            // openssl enc -aes-256-cbc -salt -in <infile> -out <outfile> -k <key>
            std::string cmd = "openssl enc -aes-256-cbc -salt -in " +
                            file + " -out " + file + ".enc -k " + key;
            return system(cmd.c_str()) == 0;
        }

        void UploadToS3(const std::string& file, const std::string& bucket) {
            // aws s3 cp <file> s3://<bucket>/<path>
        }

        bool VerifyBackup(const std::string& file) {
            // 验证备份完整性
            // 1. 文件大小检查
            // 2. 校验和验证
            // 3. 尝试加载
            return true;
        }

        void CleanupOldBackups(int retention_days) {
            // 删除超过保留期的备份
            // find <backup_path> -name "backup_*.dat" -mtime +<retention_days> -delete
        }

        bool IsRemoteBackup(const std::string& file) {
            return file.find("s3://") == 0 || file.find("gs://") == 0;
        }

        std::string DownloadFromRemote(const std::string& file) {
            // aws s3 cp s3://bucket/file /local/path
            return "";
        }

        bool DecryptFile(const std::string& file, const std::string& key) {
            std::string cmd = "openssl enc -aes-256-cbc -d -in " +
                            file + " -out " + file + ".dec -k " + key;
            return system(cmd.c_str()) == 0;
        }

        bool IsCompressed(const std::string& file) {
            return file.find(".zst") != std::string::npos ||
                   file.find(".gz") != std::string::npos;
        }

        bool DecompressFile(const std::string& file) {
            // zstd -d <file>
            return true;
        }

        bool LoadData(const std::string& file) {
            // vector_index_->LoadIndex(file);
            return true;
        }

        bool VerifyRestoredData() {
            // 验证恢复的数据
            // 1. 记录数检查
            // 2. 采样验证
            return true;
        }
    };

}
```

### 2.2 数据复制

```cpp
namespace Replication {

    // 数据复制策略
    class DataReplication {
    public:
        /*
        ------------------------------------------------
        复制模式:
        ------------------------------------------------

        1. 同步复制 (Synchronous)
           - 主节点等待备节点确认
           - 强一致性
           - 延迟高，吞吐低

        2. 异步复制 (Asynchronous)
           - 主节点不等待备节点
           - 最终一致性
           - 延迟低，可能丢数据

        3. 半同步复制 (Semi-Synchronous)
           - 等待至少一个备节点
           - 平衡一致性和性能

        4. 仲裁复制 (Quorum-based)
           - 需要多数节点确认
           - Raft, Paxos等协议
        */

        // 同步复制实现
        template<typename T>
        class SynchronousReplication {
        public:
            bool Write(const std::vector<float>& data) {
                // 1. 写入主节点
                if (!primary_->Write(data)) {
                    return false;
                }

                // 2. 同步到备节点
                for (auto& replica : replicas_) {
                    if (!replica->Write(data)) {
                        // 备节点写入失败
                        // 回滚主节点？标记备节点为down？
                        HandleReplicaFailure(replica.get());
                        return false;
                    }
                }

                // 3. 所有副本成功
                return true;
            }

        private:
            void HandleReplicaFailure(T* replica) {
                // 标记备节点为down
                // 发送告警
                // 移除复制组
            }

            std::unique_ptr<T> primary_;
            std::vector<std::unique_ptr<T>> replicas_;
        };

        // 异步复制实现
        template<typename T>
        class AsynchronousReplication {
        public:
            AsynchronousReplication() {
                // 后台线程负责复制
                replicate_thread_ = std::thread(&AsynchronousReplication::ReplicateLoop, this);
            }

            bool Write(const std::vector<float>& data) {
                // 1. 写入主节点
                if (!primary_->Write(data)) {
                    return false;
                }

                // 2. 加入复制队列
                {
                    std::lock_guard<std::mutex> lock(queue_mutex_);
                    replicate_queue_.push(data);
                    queue_cv_.notify_one();
                }

                // 3. 立即返回（不等待复制完成）
                return true;
            }

        private:
            void ReplicateLoop() {
                while (running_) {
                    std::vector<float> data;

                    {
                        std::unique_lock<std::mutex> lock(queue_mutex_);
                        queue_cv_.wait(lock, [this] {
                            return !replicate_queue_.empty() || !running_;
                        });

                        if (!running_) break;

                        data = replicate_queue_.front();
                        replicate_queue_.pop();
                    }

                    // 复制到备节点
                    for (auto& replica : replicas_) {
                        try {
                            replica->Write(data);
                        }
                        catch (...) {
                            // 复制失败，记录但继续
                            LogReplicationError(replica.get());
                        }
                    }
                }
            }

            void LogReplicationError(T* replica) {
            }

            std::unique_ptr<T> primary_;
            std::vector<std::unique_ptr<T>> replicas_;

            std::thread replicate_thread_;
            std::mutex queue_mutex_;
            std::condition_variable queue_cv_;
            std::queue<std::vector<float>> replicate_queue_;
            bool running_ = true;
        };

    };

}
```

## 三、故障检测与转移

### 3.1 健康检查

```cpp
namespace Failover {

    // 健康检查系统
    class HealthCheckSystem {
    public:
        /*
        ------------------------------------------------
        健康检查层次:
        ------------------------------------------------

        Level 1: L4检查 (TCP/UDP)
        - 端口可达性
        - 最简单

        Level 2: L7检查 (HTTP)
        - HTTP响应码
        - 响应时间
        - 响应内容

        Level 3: 应用检查
        - 关键功能测试
        - 依赖检查

        Level 4: 深度检查
        - 数据完整性
        - 性能指标
        */

        struct HealthCheckResult {
            bool healthy;
            std::string message;
            int latency_ms;
            std::map<std::string, std::string> details;
        };

        // 健康检查配置
        struct HealthCheckConfig {
            std::string check_name;
            int interval_seconds;        // 检查间隔
            int timeout_seconds;         // 超时时间
            int unhealthy_threshold;     // 失败阈值
            int healthy_threshold;       // 恢复阈值

            std::function<HealthCheckResult()> check_func;
        };

        class HealthChecker {
        public:
            void AddCheck(const HealthCheckConfig& config) {
                checks_[config.check_name] = config;
            }

            void Start() {
                // 启动检查线程
                check_thread_ = std::thread(&HealthChecker::CheckLoop, this);
            }

        private:
            void CheckLoop() {
                while (running_) {
                    for (auto& [name, config] : checks_) {
                        // 执行检查
                        auto result = config.check_func();

                        // 更新状态
                        UpdateStatus(name, result);

                        // 状态变化时触发动作
                        if (StatusChanged(name, result)) {
                            OnStatusChange(name, result);
                        }
                    }

                    // 等待下一次检查
                    std::this_thread::sleep_for(std::chrono::seconds(1));
                }
            }

            void UpdateStatus(const std::string& name,
                             const HealthCheckResult& result) {
                std::lock_guard<std::mutex> lock(status_mutex_);
                status_[name] = result;

                if (!result.healthy) {
                    failure_count_[name]++;
                }
                else {
                    failure_count_[name] = 0;
                }
            }

            bool StatusChanged(const std::string& name,
                              const HealthCheckResult& result) {
                // 检查状态是否变化
                return false;
            }

            void OnStatusChange(const std::string& name,
                               const HealthCheckResult& result) {
                if (!result.healthy) {
                    printf("Health check '%s' FAILED: %s\n",
                           name.c_str(), result.message.c_str());

                    // 触发告警
                    TriggerAlert(name, result);

                    // 可能的故障转移
                    if (failure_count_[name] >= checks_[name].unhealthy_threshold) {
                        ConsiderFailover(name);
                    }
                }
                else {
                    printf("Health check '%s' RECOVERED\n", name.c_str());
                }
            }

            void TriggerAlert(const std::string& name,
                             const HealthCheckResult& result) {
                // 发送告警到PagerDuty, Slack等
            }

            void ConsiderFailover(const std::string& check_name) {
                // 评估是否需要故障转移
                printf("Considering failover due to '%s'...\n", check_name.c_str());
            }

            std::map<std::string, HealthCheckConfig> checks_;
            std::map<std::string, HealthCheckResult> status_;
            std::map<std::string, int> failure_count_;

            std::mutex status_mutex_;
            std::thread check_thread_;
            bool running_ = true;
        };

    }

}
```

### 3.2 自动故障转移

```cpp
namespace Failover {

    // 自动故障转移系统
    class AutomaticFailover {
    public:
        /*
        ------------------------------------------------
        故障转移决策:
        ------------------------------------------------

        决策因素:
        1. 心跳失败次数
        2. 响应时间
        3. 错误率
        4. 集群投票

        防止脑裂 (Split-Brain):
        - 使用仲裁机制
        - STONITH (Shoot The Other Node In The Head)
        - Quorum disk
        */

        enum class NodeState {
            Healthy,       // 健康
            Degraded,      // 降级但可用
            Unhealthy,     // 不健康
            Unknown        // 状态未知
        };

        struct NodeInfo {
            std::string node_id;
            std::string endpoint;
            NodeState state;
            int64_t last_heartbeat;
            int consecutive_failures;
            bool is_primary;
        };

        class FailoverManager {
        public:
            FailoverManager(const std::vector<std::string>& nodes) {
                for (const auto& node : nodes) {
                    NodeInfo info;
                    info.node_id = node;
                    info.endpoint = GetEndpoint(node);
                    info.state = NodeState::Unknown;
                    info.consecutive_failures = 0;
                    info.is_primary = (node == nodes[0]);  // 第一个是主

                    nodes_[node] = info;
                }

                // 启动监控线程
                monitor_thread_ = std::thread(&FailoverManager::MonitorLoop, this);
            }

        private:
            void MonitorLoop() {
                while (running_) {
                    // 1. 检查所有节点
                    for (auto& [node_id, info] : nodes_) {
                        CheckNodeHealth(info);
                    }

                    // 2. 检查主节点健康状态
                    auto primary = GetPrimaryNode();
                    if (primary->state == NodeState::Unhealthy &&
                        primary->consecutive_failures >= failure_threshold_) {
                        printf("Primary node unhealthy, initiating failover...\n");

                        // 3. 故障转移
                        InitiateFailover();
                    }

                    // 4. 检查集群健康
                    CheckClusterHealth();

                    // 5. 等待下一次检查
                    std::this_thread::sleep_for(
                        std::chrono::seconds(check_interval_seconds_));
                }
            }

            void CheckNodeHealth(NodeInfo& info) {
                // 1. 心跳检测
                if (SendHeartbeat(info)) {
                    // 心跳成功
                    info.last_heartbeat = GetCurrentTime();
                    info.consecutive_failures = 0;
                    info.state = NodeState::Healthy;
                }
                else {
                    // 心跳失败
                    info.consecutive_failures++;
                    printf("Node %s heartbeat failed (count: %d)\n",
                           info.node_id.c_str(),
                           info.consecutive_failures);

                    if (info.consecutive_failures >= warning_threshold_) {
                        info.state = NodeState::Degraded;
                    }

                    if (info.consecutive_failures >= failure_threshold_) {
                        info.state = NodeState::Unhealthy;
                    }
                }
            }

            bool SendHeartbeat(const NodeInfo& info) {
                // 发送心跳请求
                // GET /health
                try {
                    auto response = HTTPGet(info.endpoint + "/health");
                    return response.status_code == 200;
                }
                catch (...) {
                    return false;
                }
            }

            void InitiateFailover() {
                printf("=== Initiating Failover ===\n");

                // 1. 选择新主节点
                auto new_primary = SelectNewPrimary();
                if (!new_primary) {
                    printf("No healthy node found for failover!\n");
                    return;
                }

                printf("Selected new primary: %s\n", new_primary->node_id.c_str());

                // 2. 获取仲裁（防止脑裂）
                if (!AcquireQuorum()) {
                    printf("Failed to acquire quorum, aborting failover\n");
                    return;
                }

                // 3. 提升新主节点
                PromoteToPrimary(new_primary->node_id);

                // 4. 更新路由
                UpdateRouting(new_primary->endpoint);

                // 5. 通知其他节点
                NotifyNodesOfFailover(new_primary->node_id);

                // 6. 恢复旧主节点为备节点
                DemoteOldPrimary();

                printf("Failover completed successfully\n");
            }

            NodeInfo* SelectNewPrimary() {
                // 选择最健康的备节点
                NodeInfo* best_candidate = nullptr;
                int best_score = -1;

                for (auto& [node_id, info] : nodes_) {
                    if (info.is_primary) continue;
                    if (info.state == NodeState::Unhealthy) continue;

                    // 评分: 连续成功次数
                    int score = failure_threshold_ - info.consecutive_failures;

                    if (score > best_score) {
                        best_score = score;
                        best_candidate = &info;
                    }
                }

                return best_candidate;
            }

            bool AcquireQuorum() {
                /*
                仲裁机制:

                方法1: 多数节点投票
                - 需要超过半数节点同意

                方法2: 外部存储
                - 使用etcd, ZooKeeper
                - 竞争创建锁文件

                方法3: 仲裁磁盘
                - 共享磁盘
                - SCSI reservation
                */

                // 使用etcd实现分布式锁
                return TryAcquireEtcdLock("/failover_lock");
            }

            bool TryAcquireEtcdLock(const std::string& lock_key) {
                // 使用etcd v3 API
                // txn: compare = create_revision == 0
                // success: acquire lock
                // failure: lock held by another
                return true;
            }

            void PromoteToPrimary(const std::string& node_id) {
                // 通知节点成为主节点
                // POST /promote
                nodes_[node_id].is_primary = true;
            }

            void UpdateRouting(const std::string& endpoint) {
                // 更新VIP、DNS等
                // 例如: 更新etcd中的服务发现记录
            }

            void NotifyNodesOfFailover(const std::string& new_primary_id) {
                for (auto& [node_id, info] : nodes_) {
                    if (node_id == new_primary_id) continue;
                    // POST /failover通知
                }
            }

            void DemoteOldPrimary() {
                // 标记旧主节点为备节点
                for (auto& [node_id, info] : nodes_) {
                    if (info.is_primary && info.state == NodeState::Unhealthy) {
                        info.is_primary = false;
                    }
                }
            }

            NodeInfo* GetPrimaryNode() {
                for (auto& [node_id, info] : nodes_) {
                    if (info.is_primary) {
                        return &info;
                    }
                }
                return nullptr;
            }

            void CheckClusterHealth() {
                // 检查集群整体健康
                int healthy_count = 0;
                for (const auto& [node_id, info] : nodes_) {
                    if (info.state == NodeState::Healthy) {
                        healthy_count++;
                    }
                }

                float health_ratio = static_cast<float>(healthy_count) / nodes_.size();

                if (health_ratio < 0.5f) {
                    printf("WARNING: Cluster health degraded (%.0f%%)\n",
                           health_ratio * 100);
                }
            }

            std::string GetEndpoint(const std::string& node_id) {
                // 从配置或服务发现获取
                return "http://" + node_id + ":8080";
            }

            HTTPResponse HTTPGet(const std::string& url) {
                // 简化的HTTP GET
                HTTPResponse resp;
                return resp;
            }

            int64_t GetCurrentTime() {
                return std::chrono::system_clock::now().time_since_epoch().count();
            }

            std::map<std::string, NodeInfo> nodes_;
            int check_interval_seconds_ = 5;
            int warning_threshold_ = 3;
            int failure_threshold_ = 5;

            std::thread monitor_thread_;
            bool running_ = true;
        };

    };

}
```

## 四、实战案例

### 4.1 容灾演练

```cpp
namespace DisasterRecovery {

    // 容灾演练框架
    class DisasterRecoveryDrill {
    public:
        /*
        ------------------------------------------------
        演练场景:
        ------------------------------------------------

        1. 节点故障
           - 模拟进程崩溃
           - 模拟机器断电
           - 验证自动故障转移

        2. 网络分区
           - 模拟网络隔离
           - 验证脑裂防护
           - 验证最终一致性

        3. 数据损坏
           - 模拟数据损坏
           - 验证备份恢复
           - 验证数据完整性

        4. 区域灾难
           - 模拟整个区域不可用
           - 验证跨区域切换
           - 验证RTO/RPO
        */

        struct DrillScenario {
            std::string name;
            std::string description;
            std::function<void()> execute;
            std::function<bool()> verify;
            int max_rto_seconds;           // 最大允许恢复时间
            float max_data_loss_percent;   // 最大允许数据丢失
        };

        // 执行演练
        void RunDrill(const DrillScenario& scenario) {
            printf("=== Starting Drill: %s ===\n", scenario.name.c_str());
            printf("Description: %s\n\n", scenario.description.c_str());

            // 1. 记录初始状态
            auto initial_state = CaptureSystemState();

            // 2. 执行场景
            printf("Executing disaster scenario...\n");
            auto start = std::chrono::system_clock::now();
            scenario.execute();

            // 3. 观察系统反应
            printf("Observing system response...\n");
            auto recovery_start = std::chrono::system_clock::now();

            // 等待自动恢复
            std::this_thread::sleep_for(std::chrono::seconds(30));

            // 4. 验证恢复
            printf("Verifying recovery...\n");
            bool recovered = scenario.verify();

            auto end = std::chrono::system_clock::now();
            auto rto = std::chrono::duration_cast<std::chrono::seconds>(
                end - recovery_start).count();

            // 5. 记录最终状态
            auto final_state = CaptureSystemState();

            // 6. 评估结果
            printf("\n=== Drill Results ===\n");
            printf("Recovered: %s\n", recovered ? "YES" : "NO");
            printf("RTO: %ld seconds (target: %d)\n", rto, scenario.max_rto_seconds);

            if (rto > scenario.max_rto_seconds) {
                printf("❌ FAILED: RTO exceeded target\n");
            }
            else {
                printf("✅ PASSED: RTO within target\n");
            }

            // 7. 生成报告
            GenerateDrillReport(scenario, initial_state, final_state, rto);

            // 8. 恢复系统
            printf("\nRestoring system...\n");
            RestoreSystem(initial_state);
        }

    private:
        struct SystemState {
            std::map<std::string, bool> node_health;
            std::map<std::string, int> data_replication_lag;
            int active_connections;
        };

        SystemState CaptureSystemState() {
            SystemState state;
            // 捕获当前系统状态
            return state;
        }

        void GenerateDrillReport(const DrillScenario& scenario,
                                const SystemState& before,
                                const SystemState& after,
                                int64_t rto) {
            // 生成详细的演练报告
        }

        void RestoreSystem(const SystemState& target_state) {
            // 恢复到初始状态
        }
    };

}
```

## 五、课程总结

### 关键要点

1. **可靠性指标**: MTBF、MTTR、可用性、RPO、RTO
2. **高可用模式**: 主备、主主、集群、多活
3. **数据备份**: 全量、增量、差异备份
4. **故障检测**: 健康检查、心跳、仲裁
5. **自动转移**: 故障检测、决策、执行

### 高可用检查清单

- [ ] 识别所有单点故障
- [ ] 实施冗余（硬件、软件、网络）
- [ ] 配置健康检查
- [ ] 设置自动故障转移
- [ ] 建立监控告警
- [ ] 定期备份数据
- [ ] 测试恢复流程
- [ ] 定期容灾演练

### 典型架构

**小型部署** (单可用区):
- 3个实例 + 负载均衡
- 主从复制数据库
- 每日备份

**中型部署** (多可用区):
- 每AZ 3个实例
- 跨AZ主主复制
- 实时备份

**大型部署** (多区域):
- 每区域多AZ
- 异地多活
- 定时容灾演练

### 扩展资源

- [Google SRE Book](https://sre.google/sre-book/table-of-contents/)
- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/frameofreference)
- [PostgreSQL HA](https://wiki.postgresql.org/wiki/High_Availability)

---

**课程提醒**: "Hope for the best, prepare for the worst" - 高可用不是偶然的，而是设计和测试出来的。建议至少每季度进行一次容灾演练，确保故障发生时流程顺畅。

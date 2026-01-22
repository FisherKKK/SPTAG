# 混沌工程 - 主动发现系统弱点

## 课程目标

通过本课程，你将：
1. 理解混沌工程原理
2. 掌握故障注入技术
3. 实施混沌实验
4. 实战：构建韧性系统

## 一、混沌工程基础

### 1.1 为什么需要混沌工程

```cpp
/*
混沌工程 (Chaos Engineering):

定义: 在分布式系统上进行实验的学科，
     目的是建立对系统抵御生产环境中失控条件的信心。

核心思想:
- 不要等待故障发生
- 主动注入故障
- 验证系统韧性
- 持续改进

原则:
1. 建立稳态 (Steady State)
2. 假设稳态
3. 注入故障
4. 观察系统
5. 学习改进

反模式:
- 无计划的破坏
- 生产环境随意实验
- 没有回滚计划
- 缺乏监控
*/
```

### 1.2 混沌成熟度模型

```cpp
namespace ChaosEngineering {

    // 混沌成熟度模型
    enum class ChaosMaturityLevel {
        // Level 0: 无意识
        // - 不知道混沌工程
        // - 被动应对故障

        // Level 1: 意识
        // - 了解概念
        // - 开始学习

        // Level 2: 实践 (基础)
        // - 在测试环境实验
        // - 手动故障注入
        // - 文档化实验

        // Level 3: 自动化
        // - 自动化实验
        // - 集成CI/CD
        // - 持续运行

        // Level 4: 文化
        // - 混沌即服务
        // - 开发人员参与
        // - 部门级实践

        // Level 5: 优化
        // - 生产实验
        - 最小化爆炸半径
        - AI驱动的实验
    };

}
```

## 二、故障注入

### 2.1 网络故障注入

```cpp
namespace FaultInjection {

    // 使用tc (Traffic Control)模拟网络故障
    class NetworkFaultInjector {
    public:
        /*
        ------------------------------------------------
        网络故障类型:
        ------------------------------------------------

        1. 延迟 (Latency)
        - 模拟网络慢
        - 测试超时处理

        2. 丢包 (Packet Loss)
        - 随机丢包
        - 测试重试逻辑

        3. 乱序 (Reordering)
        - 包到达顺序乱
        - 测试顺序依赖

        4. 重复 (Duplication)
        - 重复包
        - 测试幂等性

        5. 分区 (Partition)
        - 完全断网
        - 测试降级策略
        */

        // 注入延迟
        bool InjectLatency(const std::string& interface, int delay_ms) {
            // tc qdisc add dev eth0 root netem delay 100ms
            char cmd[256];
            snprintf(cmd, sizeof(cmd),
                    "tc qdisc add dev %s root netem delay %dms",
                    interface.c_str(), delay_ms);

            return system(cmd) == 0;
        }

        // 注入丢包
        bool InjectPacketLoss(const std::string& interface, float loss_percent) {
            // tc qdisc add dev eth0 root netem loss 10%
            char cmd[256];
            snprintf(cmd, sizeof(cmd),
                    "tc qdisc add dev %s root netem loss %.1f%%",
                    interface.c_str(), loss_percent);

            return system(cmd) == 0;
        }

        // 注入网络分区
        bool InjectPartition(const std::string& target_ip) {
            // iptables -A INPUT -s <target_ip> -j DROP
            char cmd[256];
            snprintf(cmd, sizeof(cmd),
                    "iptables -A INPUT -s %s -j DROP",
                    target_ip.c_str());

            return system(cmd) == 0;
        }

        // 清除故障注入
        bool ClearInjection(const std::string& interface) {
            // tc qdisc del dev eth0 root
            // iptables -F
            return true;
        }
    };

}
```

### 2.2 资源故障注入

```cpp
namespace FaultInjection {

    // 资源故障注入
    class ResourceFaultInjector {
    public:
        /*
        ------------------------------------------------
        资源故障类型:
        ------------------------------------------------

        1. CPU压力
        - 消耗CPU
        - 测试性能降级

        2. 内存压力
        - 消耗内存
        - 测试OOM处理

        3. 磁盘压力
        - 填满磁盘
        - 测试磁盘满处理

        4. 文件描述符耗尽
        - 打开大量文件
        - 测试泄漏检测
        */

        // CPU压力
        void InjectCPUStress(int num_threads, int duration_sec) {
            // 使用stress工具
            // stress --cpu $num_threads --timeout $duration_sec
        }

        // 内存压力
        void InjectMemoryStress(size_t memory_mb) {
            // stress --vm 1 --vm-bytes $memory_mb'M'
        }

        // 杀死进程
        bool KillProcess(const std::string& process_name) {
            // pkill $process_name
            char cmd[256];
            snprintf(cmd, sizeof(cmd), "pkill -9 %s", process_name.c_str());
            return system(cmd) == 0;
        }

        // 暂停进程 (SIGSTOP)
        bool PauseProcess(pid_t pid) {
            return kill(pid, SIGSTOP) == 0;
        }

        // 恢复进程 (SIGCONT)
        bool ResumeProcess(pid_t pid) {
            return kill(pid, SIGCONT) == 0;
        }
    };

}
```

## 三、混沌实验框架

### 3.1 Chaos Monkey

```cpp
namespace Chaos {

    // Chaos Monkey: 随机终止实例
    class ChaosMonkey {
    public:
        /*
        ------------------------------------------------
        Chaos Monkey工作原理:
        ------------------------------------------------

        Netflix Chaos Monkey:
        1. 工作日早上9点到下午3点
        2. 随机选择一个实例
        3. 终止该实例
        4. 验证系统恢复

        目标:
        - 验证自动故障转移
        - 验证监控告警
        - 验证on-call响应

        配置:
        - enabled: 是否启用
        - probability: 注入概率
        - exclude: 排除的实例
        - kill_time: 注入时间窗口
        */

        struct ChaosConfig {
            bool enabled;
            float probability;          // 注入概率 (0.0-1.0)
            std::vector<std::string> exclude_instances;
            std::string kill_time_start;  // "09:00"
            std::string kill_time_end;    // "15:00"
            std::vector<std::string> weekdays;  // ["Mon", "Tue", "Wed", "Thu", "Fri"]
        };

        void Run(const ChaosConfig& config) {
            if (!config.enabled) {
                printf("Chaos Monkey is disabled\n");
                return;
            }

            // 1. 检查时间窗口
            if (!IsInTimeWindow(config)) {
                return;
            }

            // 2. 检查工作日
            if (!IsWeekday(config)) {
                return;
            }

            // 3. 随机决定是否注入
            float random = static_cast<float>(rand()) / RAND_MAX;
            if (random > config.probability) {
                return;
            }

            // 4. 获取候选实例
            auto instances = GetCandidateInstances(config);

            if (instances.empty()) {
                printf("No eligible instances found\n");
                return;
            }

            // 5. 随机选择实例
            int idx = rand() % instances.size();
            std::string target = instances[idx];

            printf("Chaos Monkey: Terminating instance %s\n", target.c_str());

            // 6. 终止实例
            TerminateInstance(target);

            // 7. 验证恢复
            VerifyRecovery(target);
        }

    private:
        bool IsInTimeWindow(const ChaosConfig& config) {
            // 检查当前时间是否在窗口内
            return true;
        }

        bool IsWeekday(const ChaosConfig& config) {
            return true;
        }

        std::vector<std::string> GetCandidateInstances(const ChaosConfig& config) {
            // 从服务发现获取实例列表
            // 过滤掉排除的实例
            return {};
        }

        void TerminateInstance(const std::string& instance_id) {
            // 调用云平台API终止实例
            // AWS: aws ec2 terminate-instances --instance-ids <id>
        }

        void VerifyRecovery(const std::string& instance_id) {
            // 检查新实例是否启动
            // 检查流量是否转移
            // 检查服务是否恢复
        }
    };

}
```

### 3.2 Chaos Toolkit实验

```yaml
# chaos-engineering实验示例
# chaos_experiment.yaml

version: v1
title: "Vector Search Latency Test"
description: "测试高延迟下的系统行为"
tags: ["latency", "performance"]

# Steady State Hypothesis
steady_state_hypothesis:
  title: "Search latency is acceptable"
  probes:
    - name: "search-latency"
      type: probe
      provider:
        type: http
        url: "http://search-service/health"
      tolerance: 200
  # ... 更多probes

# Method
method:
  - type: action
    name: "inject-latency"
    provider:
      type: process
    background: true

# Rollbacks
rollbacks:
  - type: http
    url: "http://search-service/clear-latency"
```

## 四、课程总结

### 关键要点

1. **混沌工程**: 主动注入故障验证韧性
2. **故障注入**: 网络、资源、进程故障
3. **混沌实验**: 定义假设、注入、观察、学习
4. **工具**: Chaos Monkey, Chaos Toolkit, Chaos Mesh

### 混沌实验检查清单

- [ ] 定义稳态假设
- [ ] 选择故障类型
- [ ] 设置爆炸半径
- [ ] 准备回滚计划
- [ ] 建立监控
- [ ] 记录实验结果
- [ ] 团队复盘

### 扩展资源

- [Principles of Chaos Engineering](https://principlesofchaos.org/)
- [Chaos Monkey](https://github.com/Netflix/ChaosMonkey)
- [Chaos Mesh](https://chaos-mesh.org/)

---

**课程提醒**: 混沌工程不是破坏，而是建设。目标是建立对系统韧性的信心，而不是制造混乱。建议从测试环境开始，逐步推广到生产。

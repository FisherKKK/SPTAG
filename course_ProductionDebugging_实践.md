# 生产环境调试与故障排查 - 从Core Dump到根因分析

## 课程目标

通过本课程，你将：
1. 掌握GDB高级调试技巧
2. 学习Core Dump分析方法
3. 掌握内存泄漏检测工具
4. 实战：生产问题排查全流程

## 一、生产调试基础

### 1.1 调试工具链

```cpp
/*
生产调试工具链:

Level 1: 日志分析
- 应用日志
- 系统日志 (/var/log/messages)
- journald

Level 2: 进程调试
- gdb: GNU调试器
- lldb: LLVM调试器
- strace: 系统调用追踪

Level 3: 内存分析
- valgrind: 内存泄漏检测
- ASan: AddressSanitizer
- heap profiler

Level 4: 性能分析
- perf: 性能计数器
- flamegraph: 火焰图
- perf-topdown: 微架构分析

Level 5: 崩溃分析
- core dump: 内存转储
- crash: 内核崩溃分析
- systemctl: 服务管理
*/
```

### 1.2 GDB实战

```bash
# GDB生产调试

# 1. 附加到运行中的进程
gdb -p <pid>

# 2. 分析Core Dump
gdb <executable> <core_file>

# 常用命令
# 查看堆栈
(gdb) bt
(gdb) bt full  # 详细堆栈（包含局部变量）

# 查看线程
(gdb) info threads
(gdb) thread apply all bt  # 所有线程堆栈

# 查看变量
(gdb) print variable
(gdb) p *pointer  # 解引用
(gdb) p array@10  # 数组前10个元素

# 查看内存
(gdb) x/10gx 0x7ffff7dd9000  # 16进制显示
(gdb) x/20i $rip  # 反汇编当前指令

# 查看寄存器
(gdb) info registers

# 设置断点
(gdb) break VectorSearch::Search
(gdb) break file.cpp:123

# 条件断点
(gdb) break VectorSearch::Search if query_id == 12345

# 继续执行
(gdb) continue
(gdb) step  # 单步进入
(gdb) next  # 单步跳过

# 查看源码
(gdb) list

# 修改变量（危险！）
(gdb) set variable = 100

# 调用函数
(gdb) call some_function()

# 生成core dump
(gdb) generate-core-dump core.<pid>

# 退出
(gdb) quit
```

### 1.3 Core Dump分析

```cpp
namespace ProductionDebug {

    // Core Dump分析实战
    class CoreDumpAnalyzer {
    public:
        /*
        ------------------------------------------------
        Core Dump配置:
        ------------------------------------------------

        启用Core Dump:
        ulimit -c unlimited  # 当前会话
        echo "/tmp/core.%e.%p.%h.%t" > /proc/sys/kernel/core_pattern

        /proc/sys/kernel/core_pattern格式:
        %e: 可执行文件名
        %p: PID
        %h: 主机名
        %t: 时间戳

        systemd系统:
        /etc/systemd/system.conf
        DefaultLimitCORE=infinity

        服务配置:
        [Service]
        LimitCORE=infinity
        WorkingDirectory=/tmp
        ExecStart=/path/to/app
        Restart=on-failure
        */

        // 分析Core Dump步骤
        void AnalyzeCoreDump(const std::string& core_file,
                            const std::string& executable) {
            // 1. 加载Core Dump
            // gdb <executable> <core_file>

            // 2. 查看崩溃信息
            printf("=== Crash Info ===\n");
            printf("Signal: %s\n", GetCrashSignal(core_file).c_str());
            printf("Crash Address: 0x%lx\n", GetCrashAddress(core_file));

            // 3. 查看堆栈
            printf("\n=== Stack Trace ===\n");
            PrintStackTrace(core_file);

            // 4. 查看线程
            printf("\n=== Thread Info ===\n");
            PrintThreadInfo(core_file);

            // 5. 查看寄存器状态
            printf("\n=== Registers ===\n");
            PrintRegisters(core_file);

            // 6. 查看周围代码
            printf("\n=== Source Code ===\n");
            PrintSurroundingCode(core_file);

            // 7. 分析内存
            printf("\n=== Memory Analysis ===\n");
            AnalyzeMemoryRegion(core_file);
        }

        // 常见崩溃模式
        void DiagnoseCrash(const std::string& signal) {
            if (signal == "SIGSEGV") {
                printf("\n=== SIGSEGV 诊断 ===\n");
                printf("可能原因:\n");
                printf("1. 空指针解引用\n");
                printf("2. 野指针访问\n");
                printf("3. 栈溢出\n");
                printf("4. 数组越界\n");
                printf("5. 访问已释放内存\n\n");

                printf("排查步骤:\n");
                printf("1. 检查崩溃地址 (info registers rip)\n");
                printf("2. 查看当前指令 (x/10i $rip)\n");
                printf("3. 检查指针有效性 (p pointer)\n");
                printf("4. 查看周围内存 (x/100gx $rsp-100)\n");
            }
            else if (signal == "SIGABRT") {
                printf("\n=== SIGABRT 诊断 ===\n");
                printf("可能原因:\n");
                printf("1. assert()失败\n");
                printf("2. 内存分配失败 (bad_alloc)\n");
                printf("3. 双重释放 (double free)\n");
                printf("4. 栈/堆破坏\n\n");

                printf("排查步骤:\n");
                printf("1. 查看abort消息 (bt full)\n");
                printf("2. 检查最近的内存操作\n");
                printf("3. 使用valgrind检测内存错误\n");
            }
            else if (signal == "SIGBUS") {
                printf("\n=== SIGBUS 诊断 ===\n");
                printf("可能原因:\n");
                printf("1. 未对齐内存访问\n");
                printf("2. 访问非法物理地址\n");
                printf("3. 超出文件映射范围\n");
            }
        }

    private:
        std::string GetCrashSignal(const std::string& core_file) {
            // 从core文件提取信号
            return "SIGSEGV";
        }

        uint64_t GetCrashAddress(const std::string& core_file) {
            return 0;
        }

        void PrintStackTrace(const std::string& core_file) {
            // 使用gdb python API提取堆栈
        }

        void PrintThreadInfo(const std::string& core_file) {
        }

        void PrintRegisters(const std::string& core_file) {
        }

        void PrintSurroundingCode(const std::string& core_file) {
        }

        void AnalyzeMemoryRegion(const std::string& core_file) {
        }
    };

}
```

## 二、内存问题诊断

### 2.1 内存泄漏检测

```cpp
namespace MemoryDebug {

    // 内存泄漏检测工具链
    class MemoryLeakDetector {
    public:
        /*
        ------------------------------------------------
        内存泄漏检测方法:
        ------------------------------------------------

        方法1: Valgrind Memcheck
        - 运行时检测
        - 精确但慢 (10-100x)
        - 适合开发环境

        方法2: AddressSanitizer (ASan)
        - 编译时插桩
        - 较快 (2-5x)
        - 适合测试环境

        方法3: tcmalloc (Google)
        - 内置heap profiler
        - 低开销
        - 适合生产环境

        方法4: 自定义内存追踪
        - operator new/delete重载
        - 精确控制
        - 零额外依赖
        */

        // Valgrind使用
        void UseValgrind() {
            /*
            编译带调试符号:
            g++ -g -O0 program.cpp

            运行Valgrind:
            valgrind --leak-check=full \\
                     --show-leak-kinds=all \\
                     --track-origins=yes \\
                     --verbose \\
                     --log-file=valgrind-out.txt \\
                     ./program

            输出示例:
            ==12345== LEAK SUMMARY:
            ==12345==    definitely lost: 1,024 bytes in 10 blocks
            ==12345==    indirectly lost: 512 bytes in 8 blocks
            ==12345==    possibly lost: 256 bytes in 4 blocks
            ==12345==    still reachable: 10,240 bytes in 100 blocks

            解读:
            - definitely lost: 明确的内存泄漏
            - indirectly lost: 通过指针丢失
            - possibly lost: 可能泄漏
            - still reachable: 程序结束时尚未释放（通常可接受）
            */
        }

        // AddressSanitizer使用
        void UseAddressSanitizer() {
            /*
            编译选项:
            g++ -fsanitize=address -fno-omit-frame-pointer \\
                -g -O1 program.cpp

            运行:
            ./program

            输出示例:
            =================================================================
            ==12345==ERROR: AddressSanitizer: heap-use-after-free on address 0x7f8b4c0d00b0
            READ of size 8 at 0x7f8b4c0d00b0 thread T0
                #0 in operator delete
                #1 in VectorSearch::~VectorSearch
                #2 in main
            0x7f8b4c0d00b0 is located 0 bytes inside of 1024-byte region
            freed by thread T0 here:
                #0 in free
                #1 in VectorSearch::Release
            previously allocated by thread T0 here:
                #0 in malloc
                #1 in VectorSearch::Allocate

            ASan优势:
            - 检测use-after-free
            - 检测heap-buffer-overflow
            - 检测stack-buffer-overflow
            - 检测memory leaks
            */
        }

        // 生产环境内存追踪
        class ProductionMemoryTracker {
        public:
            // 重载operator new/delete
            static void* operator new(size_t size) {
                void* ptr = malloc(size);

                // 记录分配
                AllocInfo info;
                info.size = size;
                info.backtrace = CaptureBacktrace();
                info.timestamp = GetCurrentTime();

                allocations_[ptr] = info;

                return ptr;
            }

            static void operator delete(void* ptr) noexcept {
                if (ptr == nullptr) return;

                // 检查是否在分配表中
                auto it = allocations_.find(ptr);
                if (it != allocations_.end()) {
                    allocations_.erase(it);
                    free(ptr);
                }
                else {
                    // 可能是双重释放或其他问题
                    fprintf(stderr, "Warning: Deleting unknown pointer: %p\n", ptr);
                }
            }

            // 生成内存报告
            static void PrintMemoryReport() {
                size_t total_leaked = 0;
                size_t leak_count = 0;

                printf("=== Memory Leak Report ===\n");
                for (const auto& [ptr, info] : allocations_) {
                    total_leaked += info.size;
                    leak_count++;

                    printf("Leak #%zu: %zu bytes at %p\n",
                           leak_count, info.size, ptr);
                    printf("  Allocated at: %ld\n", info.timestamp);
                    printf("  Backtrace:\n");
                    PrintBacktrace(info.backtrace);
                }

                printf("\nSummary: %zu leaks, %zu total bytes\n",
                       leak_count, total_leaked);
            }

        private:
            struct AllocInfo {
                size_t size;
                std::vector<void*> backtrace;
                int64_t timestamp;
            };

            static std::unordered_map<void*, AllocInfo> allocations_;

            static std::vector<void*> CaptureBacktrace() {
                std::vector<void*> trace;
                trace.resize(16);

                int nptrs = backtrace(trace.data(), trace.size());
                trace.resize(nptr);

                return trace;
            }

            static void PrintBacktrace(const std::vector<void*>& trace) {
                char** strings = backtrace_symbols(trace.data(), trace.size());

                for (size_t i = 0; i < trace.size(); i++) {
                    printf("    %s\n", strings[i]);
                }

                free(strings);
            }

            static int64_t GetCurrentTime() {
                return time(nullptr);
            }
        };
    };

}
```

### 2.2 内存损坏诊断

```cpp
namespace MemoryDebug {

    // 内存损坏（Memory Corruption）诊断
    class MemoryCorruptionDebugger {
    public:
        /*
        ------------------------------------------------
        内存损坏类型:
        ------------------------------------------------

        1. Heap Buffer Overflow
        - 写入超出分配范围
        - 破坏邻近堆块
        - 难以定位

        2. Stack Buffer Overflow
        - 栈缓冲区溢出
        - 破坏返回地址
        - 安全漏洞

        3. Use After Free
        - 使用已释放内存
        - 双重释放
        - 悬垂指针

        4. Double Free
        - 释放同一内存两次
        - 堆损坏

        5. Wild Pointer
        - 未初始化指针
        - 指向随机地址
        */

        // 使用GDB Heap Commands
        void DebugHeapCorruption() {
            /*
            GDB堆调试命令:

            1. 查看堆信息
            (gdb) heap
            (gdb) info proc mappings

            2. 查看特定地址
            (gdb) p *((char*)0x7ffff7dd9000)@32

            3. 检查堆块
            (gdb) call ((void*)0x7ffff7dd9000)->size

            4. 查看malloc状态
            (gdb) call __malloc_stats()
            */

            // 检测栈溢出
            printf("Stack frame:\n");
            printf("  RSP: 0x%lx\n", GetRSP());
            printf("  RBP: 0x%lx\n", GetRBP());
            printf("  Stack size: %ld bytes\n", GetStackSize());

            // 检测canary值（Stack Guard）
            if (CheckStackCanary()) {
                printf("✓ Stack canary OK\n");
            }
            else {
                printf("✗ Stack canary corrupted! Stack overflow detected!\n");
            }
        }

        // 使用Valgrind检测
        void DetectCorruptionWithValgrind() {
            /*
            Valgrind工具集:

            1. Memcheck (默认)
            valgrind --tool=memcheck ./program

            2. Massif (堆分析)
            valgrind --tool=massif ./program
            ms_print massif.out.xxxxx

            3. Helgrind (线程错误)
            valgrind --tool=helgrind ./program

            4. DRD (竞态检测)
            valgrind --tool=drd ./program
            */
        }

    private:
        uint64_t GetRSP() { return 0; }
        uint64_t GetRBP() { return 0; }
        size_t GetStackSize() { return 0; }
        bool CheckStackCanary() { return true; }
    };

}
```

## 三、性能问题诊断

### 3.1 CPU性能问题

```cpp
namespace PerformanceDebug {

    // CPU性能问题诊断
    class CPUPerformanceDebugger {
    public:
        /*
        ------------------------------------------------
        CPU性能问题类型:
        ------------------------------------------------

        1. CPU密集型
        - 100% CPU使用率
        - 无I/O等待
        - 优化算法

        2. 上下文切换过高
        - 大量线程/进程
        - 锁竞争
        - 减少并发

        3. 缓存未命中
        - L1/L2/LLC miss率高
        - 内存访问模式差
        - 优化数据布局

        4. 分支预测失败
        - 条件分支多
        - 随机访问模式
        - 分支预测提示
        */

        void DiagnoseHighCPU() {
            // 1. 检查CPU使用率
            printf("=== CPU Usage ===\n");
            PrintCPUUsage();

            // 2. 查看热点函数
            printf("\n=== Hot Functions ===\n");
            PrintHotFunctions();

            // 3. 分析等待类型
            printf("\n=== Wait Analysis ===\n");
            AnalyzeWaitTime();

            // 4. 检查上下文切换
            printf("\n=== Context Switches ===\n");
            PrintContextSwitches();
        }

    private:
        void PrintCPUUsage() {
            // 使用top/htop
            // 或 /proc/stat
            std::ifstream stat("/proc/stat");
            std::string line;
            std::getline(stat, line);

            // 解析CPU时间
            // user, nice, system, idle, iowait, irq, softirq, steal
            printf("CPU breakdown:\n");
            printf("  User:   %.1f%%\n", GetUserTime());
            printf("  System: %.1f%%\n", GetSystemTime());
            printf("  Idle:   %.1f%%\n", GetIdleTime());
            printf("  IOWait: %.1f%%\n", GetIOWait());
        }

        void PrintHotFunctions() {
            // 使用perf top
            // perf record -F 99 -g -- ./program
            // perf report
        }

        void AnalyzeWaitTime() {
            // 使用pidstat
            // pidstat -p <pid> 1
            // - %usr: 用户空间时间
            // - %system: 内核空间时间
            // - %guest: 虚拟机时间
            // - %wait: 等待时间
        }

        void PrintContextSwitches() {
            // /proc/<pid>/status
            // voluntary_ctxt_switches: 自愿切换
            // nonvoluntary_ctxt_switches: 非自愿切换

            std::ifstream status("/proc/self/status");
            std::string line;

            while (std::getline(status, line)) {
                if (line.find("voluntary_ctxt_switches") != std::string::npos ||
                    line.find("nonvoluntary_ctxt_switches") != std::string::npos) {
                    printf("  %s\n", line.c_str());
                }
            }
        }

        float GetUserTime() { return 45.2f; }
        float GetSystemTime() { return 30.1f; }
        float GetIdleTime() { return 20.5f; }
        float GetIOWait() { return 4.2f; }
    };

}
```

### 3.2 延迟问题诊断

```cpp
namespace LatencyDebug {

    // 延迟问题诊断
    class LatencyDebugger {
    public:
        /*
        ------------------------------------------------
        延迟问题类型:
        ------------------------------------------------

        1. P99延迟高
        - 少数请求很慢
        - 长尾效应
        - GC pause
        - 锁竞争

        2. 平均延迟高
        - 整体性能差
        - 算法问题
        - 资源不足

        3. 间歇性延迟尖峰
        - 周期性任务
        - 后台进程
        - CPU频率调整
        */

        void DiagnoseHighLatency() {
            // 1. 收集延迟分布
            auto latency_dist = CollectLatencyDistribution();

            // 2. 分析百分位数
            printf("=== Latency Distribution ===\n");
            printf("  Median (P50): %.2f ms\n", latency_dist.p50);
            printf("  P90:         %.2f ms\n", latency_dist.p90);
            printf("  P99:         %.2f ms\n", latency_dist.p99);
            printf("  P99.9:       %.2f ms\n", latency_dist.p999);
            printf("  Max:         %.2f ms\n", latency_dist.max);

            // 3. 离群点分析
            printf("\n=== Outlier Analysis ===\n");
            AnalyzeOutliers();

            // 4. Off-CPU分析
            printf("\n=== Off-CPU Time ===\n");
            AnalyzeOffCPUTime();

            // 5. 锁竞争分析
            printf("\n=== Lock Contention ===\n");
            AnalyzeLockContention();
        }

    private:
        struct LatencyDistribution {
            float p50, p90, p99, p999, max;
        };

        LatencyDistribution CollectLatencyDistribution() {
            LatencyDistribution dist;
            // 使用perf记录延迟
            // 或应用程序级追踪
            return dist;
        }

        void AnalyzeOutliers() {
            // 使用Off-CPU火焰图
            // perf script -s perf

            // 或使用bcc工具
            // offcputime.py
        }

        void AnalyzeOffCPUTime() {
            /*
            Off-CPU时间 = 进程未在CPU上运行的时间

            原因:
            1. I/O等待 (磁盘、网络)
            2. 睡眠 (sleep, wait)
            3. 锁等待
            4. 调度延迟

            工具:
            - perf sched latency
            - offcputime.py (bcc)
            */
        }

        void AnalyzeLockContention() {
            /*
            锁竞争检测:

            工具:
            1. perf lock
            perf lock con contend -- ./program

            2. pthread_mutex跟踪
            /proc/<pid>/status

            3. bcc工具
            deadlock.py
            lockstat.py
            */
        }
    };

}
```

## 四、生产问题排查流程

### 4.1 系统化排查方法

```cpp
namespace ProductionTroubleshooting {

    // 生产问题排查框架
    class TroubleshootingFramework {
    public:
        /*
        ------------------------------------------------
        系统化排查流程 (SOP):
        ------------------------------------------------

        Phase 1: 立即响应 (0-15分钟)
        ├─ 确认问题范围
        ├─ 收集基本信息
        ├─ 快速止血（如需要）
        └─ 升级（必要时）

        Phase 2: 诊断 (15-60分钟)
        ├─ 分析日志
        ├─ 检查指标
        ├─ 复现问题
        └─ 定位根因

        Phase 3: 解决 (1-4小时)
        ├─ 实施修复
        ├─ 验证效果
        └─ 部署hotfix

        Phase 4: 复盘 (1-7天)
        ├─ 事后分析
        ├─ 改进流程
        └─ 更新文档
        */

        struct Incident {
            int incident_id;
            std::string severity;        // P0/P1/P2/P3
            std::string description;
            int64_t start_time;
            int64_t detected_time;
            int64_t resolved_time;
            std::string root_cause;
            std::string resolution;
            std::vector<std::string> action_items;
        };

        // 立即响应检查清单
        void ImmediateResponse(const Incident& incident) {
            printf("=== Phase 1: Immediate Response ===\n");

            // 1. 确认问题范围
            printf("\n1. Scope Assessment:\n");
            printf("   - Affected users: %d\n", CountAffectedUsers());
            printf("   - Affected services: %d\n", CountAffectedServices());
            printf("   - Geographic impact: %s\n", GetGeographicImpact().c_str());

            // 2. 收集基本信息
            printf("\n2. Basic Information:\n");
            PrintSystemInfo();
            PrintProcessInfo();
            PrintRecentChanges();

            // 3. 快速止血（如果P0/P1）
            if (incident.severity == "P0" || incident.severity == "P1") {
                printf("\n3. Mitigation Actions:\n");
                printf("   - Restart service: %s\n",
                       ShouldRestart() ? "YES" : "NO");
                printf("   - Rollback deployment: %s\n",
                       ShouldRollback() ? "YES" : "NO");
                printf("   - Enable fallback: %s\n",
                       ShouldEnableFallback() ? "YES" : "NO");

                ExecuteMitigation();
            }
        }

        // 诊断阶段
        void Diagnose(const Incident& incident) {
            printf("\n=== Phase 2: Diagnosis ===\n");

            // 1. 分析日志
            printf("\n1. Log Analysis:\n");
            AnalyzeApplicationLogs();
            AnalyzeSystemLogs();

            // 2. 检查指标
            printf("\n2. Metrics Check:\n");
            CheckPerformanceMetrics();
            CheckResourceUtilization();
            CheckErrorRates();

            // 3. 网络分析
            printf("\n3. Network Analysis:\n");
            AnalyzeNetworkConnectivity();
            AnalyzeNetworkLatency();

            // 4. 依赖服务
            printf("\n4. Dependency Check:\n");
            CheckDependencies();
        }

        // 根因分析技术
        std::string RootCauseAnalysis(const Incident& incident) {
            printf("\n=== Root Cause Analysis ===\n");

            // 5 Whys方法
            printf("\n5 Whys:\n");
            int why = 0;
            std::string current_cause = incident.description;

            while (why < 5) {
                printf("Why #%d: %s\n", why + 1, current_cause.c_str());
                std::string next_cause = AskWhy(current_cause);
                if (next_cause.empty()) break;
                current_cause = next_cause;
                why++;
            }

            // 鱼骨图 (Ishikawa)
            printf("\nFishbone Diagram:\n");
            printf("Possible causes:\n");
            printf("  - People: %s\n", CheckPeopleFactor() ? "Yes" : "No");
            printf("  - Process: %s\n", CheckProcessFactor() ? "Yes" : "No");
            printf("  - Technology: %s\n", CheckTechnologyFactor() ? "Yes" : "No");
            printf("  - Environment: %s\n", CheckEnvironmentFactor() ? "Yes" : "No");
            printf("  - Data: %s\n", CheckDataFactor() ? "Yes" : "No");

            return current_cause;
        }

    private:
        int CountAffectedUsers() { return 1000; }
        int CountAffectedServices() { return 3; }
        std::string GetGeographicImpact() { return "US-East"; }
        void PrintSystemInfo() {}
        void PrintProcessInfo() {}
        void PrintRecentChanges() {}
        bool ShouldRestart() { return false; }
        bool ShouldRollback() { return false; }
        bool ShouldEnableFallback() { return true; }
        void ExecuteMitigation() {}

        void AnalyzeApplicationLogs() {
            // grep -i error /var/log/app.log
            // tail -1000 /var/log/app.log
        }

        void AnalyzeSystemLogs() {
            // journalctl -u service-name -n 1000
            // dmesg | tail -100
        }

        void CheckPerformanceMetrics() {}
        void CheckResourceUtilization() {}
        void CheckErrorRates() {}
        void AnalyzeNetworkConnectivity() {}
        void AnalyzeNetworkLatency() {}
        void CheckDependencies() {}

        std::string AskWhy(const std::string& cause) {
            return "Underlying reason";
        }

        bool CheckPeopleFactor() { return false; }
        bool CheckProcessFactor() { return false; }
        bool CheckTechnologyFactor() { return true; }
        bool CheckEnvironmentFactor() { return false; }
        bool CheckDataFactor() { return false; }
    };

}
```

## 五、实战案例

### 5.1 OOM排查

```cpp
namespace OOMDebugging {

    // OOM (Out of Memory) 排查
    class OOMDebugger {
    public:
        /*
        ------------------------------------------------
        OOM排查流程:
        ------------------------------------------------

        症状:
        - 进程被SIGKILL杀死
        - dmesg显示 "Out of memory"
        - 系统变慢

        排查步骤:
        1. 确认OOM
        2. 找到消耗大户
        3. 分析内存使用
        4. 定位泄漏点
        5. 实施修复
        */

        void DebugOOM() {
            // 1. 检查系统日志
            printf("=== Checking OOM Logs ===\n");
            CheckOOMLogs();

            // 2. 分析进程内存
            printf("\n=== Process Memory Analysis ===\n");
            AnalyzeProcessMemory();

            // 3. 检查ulimit
            printf("\n=== ulimit Check ===\n");
            CheckLimits();

            // 4. 分析swap使用
            printf("\n=== Swap Analysis ===\n");
            AnalyzeSwap();

            // 5. 内存映射
            printf("\n=== Memory Maps ===\n");
            ShowMemoryMaps();
        }

    private:
        void CheckOOMLogs() {
            // dmesg | grep -i "out of memory"
            // journalctl -k | grep -i oom

            printf("Checking dmesg for OOM killer...\n");
            std::ifstream dmesg("dmesg");
            std::string line;

            while (std::getline(dmesg, line)) {
                if (line.find("Out of memory") != std::string::npos ||
                    line.find("oom-killer") != std::string::npos) {
                    printf("  %s\n", line.c_str());
                }
            }
        }

        void AnalyzeProcessMemory() {
            // /proc/<pid>/status
            // VmRSS: 物理内存使用
            // VmSize: 虚拟内存大小
            // VmPeak: 峰值

            // pmap <pid>
            // 显示所有内存映射

            printf("Process memory breakdown:\n");
            printf("  Heap:      %.2f GB\n", GetHeapUsage());
            printf("  Stack:     %.2f GB\n", GetStackUsage());
            printf("  Libraries: %.2f GB\n", GetLibraryUsage());
            printf("  Mappings:  %.2f GB\n", GetMappingUsage());
        }

        void CheckLimits() {
            // ulimit -a
            // max memory size (kbytes, -v) unlimited

            // /proc/<pid>/limits
            // Max address space
        }

        void AnalyzeSwap() {
            // cat /proc/swaps
            // free -h

            printf("Swap usage:\n");
            printf("  Total: %.2f GB\n", GetTotalSwap());
            printf("  Used:  %.2f GB\n", GetUsedSwap());
            printf("  Swapiness: %d\n", GetSwappiness());
        }

        void ShowMemoryMaps() {
            // pmap -x <pid>
            // 显示详细内存映射

            // /proc/<pid>/maps
            // 地址范围、权限、偏移、设备、inode、路径
        }

        float GetHeapUsage() { return 2.5f; }
        float GetStackUsage() { return 0.01f; }
        float GetLibraryUsage() { return 0.5f; }
        float GetGetMappingUsage() { return 0.3f; }
        float GetTotalSwap() { return 4.0f; }
        float GetUsedSwap() { return 1.2f; }
        int GetSwappiness() { return 60; }
    };

}
```

### 5.2 死锁排查

```cpp
namespace DeadlockDebugging {

    // 死锁排查
    class DeadlockDebugger {
    public:
        /*
        ------------------------------------------------
        死锁类型:
        ------------------------------------------------

        1. 经典死锁
           Thread A: 持有L1, 等待L2
           Thread B: 持有L2, 等待L1

        2. 自死锁
           同一线程两次获取同一把锁

        3. 读写锁死锁
           Writer等待Reader, Reader等待Writer

        4. 优先级反转
           低优先级任务持有高优先级需要的锁
        */

        void DebugDeadlock() {
            printf("=== Deadlock Detection ===\n");

            // 1. 检查进程状态
            if (IsProcessHung()) {
                printf("Process appears hung\n");
            }

            // 2. 附加GDB
            printf("\nAttaching GDB...\n");
            AttachGDB();

            // 3. 查看所有线程
            printf("\nAnalyzing threads...\n");
            AnalyzeThreads();

            // 4. 查看锁状态
            printf("\nAnalyzing locks...\n");
            AnalyzeLocks();

            // 5. 生成锁依赖图
            printf("\nBuilding lock dependency graph...\n");
            BuildDependencyGraph();
        }

    private:
        bool IsProcessHung() {
            // 检查CPU使用率
            // 如果接近0但有活动线程，可能hung
            return true;
        }

        void AttachGDB() {
            // gdb -p <pid>
            // (gdb) thread apply all bt
        }

        void AnalyzeThreads() {
            // pthread_getname_np()
            // /proc/<pid>/task
        }

        void AnalyzeLocks() {
            // pthread_mutex_t没有直接查询方法
            // 需要调试符号或日志
        }

        void BuildDependencyGraph() {
            // 分析锁获取顺序
            // 检测循环依赖
        }
    };

}
```

## 六、课程总结

### 关键要点

1. **Core Dump分析**: GDB、backtrace、寄存器
2. **内存调试**: Valgrind、ASan、自定义追踪
3. **性能诊断**: perf、火焰图、Top-down分析
4. **系统化排查**: SOP、5 Whys、鱼骨图
5. **实战工具**: strace、ltrace、pmap、/proc

### 生产调试检查清单

- [ ] 启用Core Dump
- [ ] 编译带调试符号 (-g)
- [ ] 使用ASan/TSan构建测试版本
- [ ] 设置日志级别为DEBUG
- [ ] 配置perf事件追踪
- [ ] 准备故障排查SOP
- [ ] 建立告警机制

### 调试命令速查

```bash
# GDB
gdb -p <pid>                    # 附加进程
gdb <exe> <core>                # 分析core
bt                               # 堆栈
thread apply all bt              # 所有线程
info threads                     # 线程信息

# Valgrind
valgrind --leak-check=full ./prog
valgrind --tool=massif ./prog

# perf
perf top                         # 实时热点
perf record -F 99 -g ./prog      # 记录
perf report                      # 报告

# strace
strace -p <pid>                  # 追踪系统调用
strace -c -p <pid>               # 统计

# /proc
cat /proc/<pid>/status           # 进程状态
cat /proc/<pid>/maps             # 内存映射
cat /proc/<pid>/fd               # 文件描述符
```

### 扩展资源

- [GDB Documentation](https://www.gnu.org/software/gdb/documentation/)
- [Valgrind User Manual](https://valgrind.org/docs/manual/)
- [Linux Perf Wiki](https://perf.wiki.kernel.org/)
- [Sanitizers](https://github.com/google/sanitizers)

---

**课程提醒**: 生产环境调试需要有准备的工具和流程。建议提前准备好：调试符号版本、Core Dump分析脚本、日志收集系统。记住：事后诸葛亮不如事前诸葛亮，好的可观测性比强大的调试工具更重要。

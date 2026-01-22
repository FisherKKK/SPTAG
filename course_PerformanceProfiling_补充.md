# 性能剖析工具深度指南 - 从perf到eBPF

## 课程目标

通过本课程，你将：
1. 掌握perf工具的高级用法
2. 学习VTune和eBPF分析
3. 理解火焰图分析
4. 实战：定位和解决性能瓶颈

## 一、Perf工具详解

### 1.1 Perf基础

**安装Perf**：

```bash
# Ubuntu/Debian
apt-get install linux-tools-common linux-tools-generic

# CentOS/RHEL
yum install perf

# 验证安装
perf --version
```

**基础命令**：

```bash
# 1. 统计事件
perf stat ./SPTAGService

# 输出:
#  Performance counter stats for './SPTAGService':
#      1234.56 msec task-clock                #    0.999 CPUs utilized
#         123      context-switches          #    0.100 K/sec
#           5      cpu-migrations            #    0.004 K/sec
#         789      page-faults               #    0.639 K/sec
#   4,123,456,789      cycles                    #    3.340 GHz
#   2,345,678,901      instructions               #    0.57  insn per cycle
#     567,890,123      branches                  #  459.895 M/sec
#      12,345,678      branch-misses             #    2.18% of all branches

#       1.235432 seconds time elapsed

# 2. 记录性能数据
perf record ./SPTAGService
# 生成perf.data文件

# 3. 查看报告
perf report

# 4. 实时监控
perf top
```

### 1.2 分析CPU性能

**火焰图生成**：

```bash
# 1. 采集数据
perf record -F 99 -a -g -- ./SPTAGService

# 参数说明:
# -F 99: 采样频率99Hz
# -a: 全系统采集
# -g: 记录调用栈

# 2. 生成火焰图
# 首先克隆FlameGraph工具
git clone https://github.com/brendangregg/FlameGraph.git

# 生成火焰图
perf script | ./FlameGraph/stackcollapse-perf.pl | \
    ./FlameGraph/flamegraph.pl > flamegraph.svg

# 3. 查看火焰图
# 用浏览器打开flamegraph.svg
firefox flamegraph.svg

# 解读火焰图:
# - x轴: 样本数量 (宽度=执行时间)
# - y轴: 调用栈深度
# - 颜色: 随机 (用于区分)
# - 点击可放大
```

**Off-CPU分析**：

```bash
# 分析CPU空闲时间 (等待IO、锁等)
perf record -e sched:sched_switch -e sched:sched_process_wait -a -g -- sleep 60

# 生成Off-CPU火焰图
perf script | ./FlameGraph/stackcollapse-perf.pl | \
    ./FlameGraph/flamegraph.pl --color=wait --title="Off-CPU Time" \
    > offcpu.svg

# 使用
firefox offcpu.svg
```

### 1.3 分析Cache性能

```bash
# Cache miss分析
perf stat -e cache-references,cache-misses,cycles,instructions \
    ./SPTAGService

# 输出:
#    12,345,678,901      cache-references              #  10.000 G/sec
#     1,234,567,890      cache-misses                 #   10.00% of all cache refs
#   4,123,456,789      cycles                      #    3.340 GHz
#   2,345,678,901      instructions                 #    0.57  insn per cycle

# Cache miss率 = cache-misses / cache-references
# 目标: < 10% (L1), < 1% (L3)

# L1 Cache分析
perf stat -e L1-dcache-loads,L1-dcache-load-misses ./SPTAGService

# LLC (Last Level Cache)分析
perf stat -e LLC-loads,LLC-load-misses ./SPTAGService
```

### 1.4 锁竞争分析

```bash
# 锁竞争事件
perf record -e lock:lock_acquire -e lock:lock_release \
    -e lock:contention -a -g -- ./SPTAGService

# 查看报告
perf report --stdio

# 生成锁竞争火焰图
perf script | ./FlameGraph/stackcollapse-perf.pl | \
    ./FlameGraph/flamegraph.pl --color=red --title="Lock Contention" \
    > lock_contention.svg
```

## 二、Intel VTune

### 2.1 VTune基础

**安装VTune**：

```bash
# 下载Intel oneAPI (包含VTune)
# https://www.intel.com/content/www/us/en/developer/tools/oneapi/vtune-profiler.html

# 安装
./install.sh

# 配置环境
source /opt/intel/oneapi/setvars.sh
```

**基础分析**：

```bash
# 1. Hotspots分析 (CPU热点)
vtune -collect hotspots -result-dir vtune_hotspots \
    -- ./SPTAGService

# 2. 查看结果
vtune -report hotspots -result-dir vtune_hotspots

# 3. Threading分析 (并发性能)
vtune -collect threading -result-dir vtune_threading \
    -- ./SPTAGService

# 4. Memory访问分析
vtune -collect memory-access -result-dir vtune_memory \
    -- ./SPTAGService

# 5. Microarchitecture分析
vtune -collect uarch-exploration -result-dir vtune_uarch \
    -- ./SPTAGService
```

### 2.2 VTune图形界面

```bash
# 启动GUI
vtune -result-dir vtune_hotspots &

# 关键视图:
# 1. Timeline视图: 时间线
# 2. Hotspots视图: 热点函数
# 3. Bottom-up视图: 自底向上
# 4. Call Tree视图: 调用树

# 重点关注:
# - CPU Time: CPU时间占比
# - Self Time: 自身时间 (不含子调用)
# - Total Time: 总时间
```

## 三、eBPF高级分析

### 3.1 eBPF基础

**BCC工具集**：

```bash
# 安装BCC
# Ubuntu
apt-get install bpfcc-tools linux-headers-$(uname -r)

# 主要工具:
# - profile: CPU采样
# - offcputime: Off-CPU分析
# - tcplife: TCP连接分析
# - cachestat: Cache统计
```

**CPU采样**：

```bash
# profile工具 (类似perf top)
profile -F 99 -p $(pidof SPTAGService) 5

# 输出:
# CPU利用率分析
# 自动生成火焰图数据
```

**Off-CPU分析**：

```bash
# offcputime工具
offcputime -p $(pidof SPTAGService) 30

# 输出Off-CPU时间分布
# 区分IO等待和锁等待
```

### 3.2 自定义eBPF脚本

**分析函数延迟**：

```python
#!/usr/bin/env python3
# latency.py - 分析函数延迟
from bcc import BPF

# BPF程序
bpf_text = """
#include <uapi/linux/ptrace.h>

struct data_t {
    u64 timestamp;
    u32 pid;
    char comm[TASK_COMM_LEN];
};

BPF_PERF_OUTPUT(events);

// 拦截函数入口
int trace_entry(struct pt_regs *ctx) {
    u64 pid_tgid = bpf_get_current_pid_tgid();
    u32 pid = pid_tgid >> 32;
    u64 ts = bpf_ktime_get_ns();

    struct data_t data = {};
    data.timestamp = ts;
    data.pid = pid;
    bpf_get_current_comm(&data.comm, sizeof(data.comm));

    events.perf_submit(ctx, &data, sizeof(data));
    return 0;
}

// 拦截函数返回
int trace_return(struct pt_regs *ctx) {
    u64 ts = bpf_ktime_get_ns();

    // 计算延迟
    // ...

    return 0;
}
"""

# 编译BPF程序
b = BPF(text=bpf_text)

# 附加到函数
b.attach_kretprobe(event="ComputeDistance", fn_name="trace_return")

# 打印事件
def print_event(cpu, data, size):
    event = b["events"].event(data)
    print(f"PID: {event.pid}, Comm: {event.comm.decode()}, "
          f"Timestamp: {event.timestamp}")

b["events"].open_perf_buffer(print_event)

while True:
    b.perf_buffer_poll()
```

**IO延迟分析**：

```python
#!/usr/bin/env python3
# io_latency.py
from bcc import BPF

bpf_text = """
#include <uapi/linux/ptrace.h>

struct io_event_t {
    u64 timestamp;
    u64 size;
    u64 offset;
    int rw_flag;
};

BPF_HASH(start, struct request *);

// 拦截IO开始
int trace_io_start(struct pt_regs *ctx, struct request *req) {
    u64 ts = bpf_ktime_get_ns();
    start.update(&req, &ts);
    return 0;
}

// 拦截IO完成
int trace_io_done(struct pt_regs *ctx, struct request *req) {
    u64 *tsp = start.lookup(&req);
    if (tsp == 0) {
        return 0;  // 没有开始时间
    }

    u64 ts = bpf_ktime_get_ns();
    u64 latency = ts - *tsp;

    // 发送事件
    struct io_event_t event = {};
    event.timestamp = latency;
    event.size = req->__data_len;
    event.offset = req->__sector;
    event.rw_flag = req->cmd_flags & REQ_WRITE;

    bpf_perf_event_output(ctx, BPF_F_CURRENT_CPU, &event, sizeof(event));

    start.delete(&req);
    return 0;
}
"""

b = BPF(text=bpf_text)
b.attach_kprobe(event="blk_mq_start_request", fn_name="trace_io_start")
b.attach_kprobe(event="blk_update_request", fn_name="trace_io_done")

# 打印IO延迟
# ...
```

## 四、性能问题诊断

### 4.1 高延迟问题

```bash
#!/bin/bash
# diagnose_high_latency.sh

echo "=== 高延迟诊断 ==="

# 1. CPU使用率
echo "1. CPU使用率:"
mpstat 1 5

# 2. 上下文切换
echo "2. 上下文切换:"
vmstat 1 5

# 3. 运行队列
echo "3. 运行队列:"
sar -q 1 5

# 4. 锁竞争
echo "4. 锁竞争:"
perf stat -e lock:lock_acquire,lock:contention -p $(pidof SPTAGService) sleep 10

# 5. Off-CPU时间
echo "5. Off-CPU分析:"
perf record -e sched:sched_switch -p $(pidof SPTAGService) sleep 30
perf script | FlameGraph/stackcollapse-perf.pl | \
    FlameGraph/flamegraph.pl --color=wait --title="Off-CPU" > offcpu.svg

echo "生成offcpu.svg"

# 6. IO延迟
echo "6. IO延迟:"
iostat -x 1 5

# 7. 网络延迟
echo "7. 网络延迟:"
sar -n DEV 1 5
```

### 4.2 低吞吐量问题

```bash
#!/bin/bash
# diagnose_low_throughput.sh

echo "=== 低吞吐量诊断 ==="

# 1. CPU性能计数器
echo "1. IPC (Instructions Per Cycle):"
perf stat -e cycles,instructions -p $(pidof SPTAGService) sleep 10

# IPC = instructions / cycles
# 目标: > 1.0 (现代CPU)

# 2. Cache命中率
echo "2. Cache命中率:"
perf stat -e cache-references,cache-misses -p $(pidof SPTAGService) sleep 10

# 计算Cache miss率
# 目标: < 10%

# 3. 分支预测
echo "3. 分支预测:"
perf stat -e branches,branch-misses -p $(pidof SPTAGService) sleep 10

# Branch miss率 = branch-misses / branches
# 目标: < 5%

# 4. SIMD利用率
echo "4. SIMD利用率:"
perf record -e cycles,instructions -p $(pidof SPTAGService) sleep 10
perf annotate

# 查看是否使用SIMD指令 (vmovaps, vaddps等)

# 5. 内存带宽
echo "5. 内存带宽:"
numactl --hardware
stream

# Stream benchmark测试内存带宽
```

### 4.3 内存泄漏检测

```bash
# 使用Valgrind检测内存泄漏
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --track-origins=yes \
         --log-file=valgrind.log \
         ./SPTAGService

# 查看日志
cat valgrind.log

# 输出示例:
# ==12345== LEAK SUMMARY:
# ==12345==    definitely lost: 1,234 bytes in 10 blocks
# ==12345==    indirectly lost: 5,678 bytes in 20 blocks
# ==12345==    possibly lost: 0 bytes in 0 blocks
# ==12345==    still reachable: 789 bytes in 5 blocks

# 使用AddressSanitizer
g++ -fsanitize=address -g -o app app.cpp
./app
```

## 五、实战案例

### 案例1: 优化距离计算

**问题**: 搜索延迟高 (100ms)

```bash
# 1. 采集数据
perf record -F 99 -p $(pidof SPTAGService) -g -- sleep 30

# 2. 查看热点
perf report --stdio | head -30

# 输出:
# 50.00%  ComputeDistance
# 30.00%  Search
# 10.00%  LoadVector
#  ...

# 发现ComputeDistance占用50%时间

# 3. 查看汇编
perf annotate ComputeDistance

# 4. 生成火焰图
perf script | FlameGraph/stackcollapse-perf.pl | \
    FlameGraph/flamegraph.pl > flamegraph.svg

# 5. 分析结果
# - 使用标量计算 (无SIMD)
# - 有分支预测失败

# 6. 优化
# - 使用AVX2 SIMD
# - 消除分支

# 7. 验证
perf record -F 99 -p $(pidof SPTAGService) -g -- sleep 30
perf report

# 延迟降低到20ms (5x提升)
```

### 案例2: 锁竞争优化

**问题**: 多线程扩展性差

```bash
# 1. 分析锁竞争
perf record -e lock:contention -a -g -- sleep 60

# 2. 查看报告
perf report --stdio

# 输出:
# 60.00%  [lock]  std::mutex::lock
# 30.00%  [lock]  Cache::Get
# 10.00%  [lock]  Cache::Put

# 3. 生成锁竞争火焰图
perf script | FlameGraph/stackcollapse-perf.pl | \
    FlameGraph/flamegraph.pl --color=red > lock_contention.svg

# 4. 分析
# - Cache使用单一mutex
# - 多线程竞争严重

# 5. 优化
# - 使用分片锁 (Sharded Lock)
# - 使用读写锁 (shared_mutex)

# 6. 验证
perf stat -e lock:contention -p $(pidof SPTAGService) sleep 10

# 锁竞争减少80%
```

## 六、实战练习

### 练习1: 分析SPTAG性能

```bash
#!/bin/bash
# analyze_sptag.sh

echo "=== SPTAG性能分析 ==="

# 1. 启动SPTAG
./SPTAGService &
SPTAG_PID=$!

# 等待启动
sleep 5

# 2. 采集热点数据
echo "采集热点数据..."
perf record -F 99 -p $SPTAG_PID -g -- sleep 30

# 3. 生成火焰图
perf script | FlameGraph/stackcollapse-perf.pl | \
    FlameGraph/flamegraph.pl > sptag_flamegraph.svg

echo "生成sptag_flamegraph.svg"

# 4. 分析锁竞争
echo "分析锁竞争..."
perf record -e lock:contention -p $SPTAG_PID -- sleep 30

# 5. Cache分析
echo "分析Cache性能..."
perf stat -e cache-references,cache-misses -p $SPTAG_PID sleep 10

# 6. 生成报告
perf report --stdio > perf_report.txt

echo "完成分析，查看perf_report.txt"
```

### 练习2: 对比优化前后

```bash
#!/bin/bash
# compare_optimization.sh

echo "=== 对比优化效果 ==="

# 优化前
echo "优化前:"
./SPTAGService_old &
OLD_PID=$!
perf stat -p $OLD_PID sleep 30

# 优化后
echo "优化后:"
./SPTAGService_new &
NEW_PID=$!
perf stat -p $NEW_PID sleep 30

# 对比结果
echo "对比IPC、Cache命中率、吞吐量等"
```

### 练习3: 诊断脚本

```python
#!/usr/bin/env python3
# auto_diagnose.py - 自动诊断性能问题

import subprocess
import re

def get_cpu_usage():
    """获取CPU使用率"""
    result = subprocess.run(['mpstat', '1', '1'],
                          capture_output=True, text=True)
    # 解析输出...
    return cpu_usage

def get_context_switches():
    """获取上下文切换率"""
    result = subprocess.run(['vmstat', '1', '2'],
                          capture_output=True, text=True)
    # 解析输出...
    return cs_rate

def diagnose():
    """诊断性能问题"""
    print("=== 性能诊断 ===")

    cpu = get_cpu_usage()
    cs = get_context_switches()

    if cpu > 90:
        print("警告: CPU使用率高")
        print("建议: 使用perf分析热点函数")

    if cs > 100000:
        print("警告: 上下文切换频繁")
        print("建议: 检查锁竞争、线程数")

    # 更多检查...

if __name__ == '__main__':
    diagnose()
```

## 七、总结

### 关键要点

1. **Perf**是Linux性能分析的基础
2. **火焰图**直观展示性能热点
3. **VTune**提供更深层的分析
4. **eBPF**支持动态追踪
5. **系统化诊断**是解决问题的关键

### 工具选择

```markdown
## 性能分析工具选择

快速查看:
→ perf top / perf stat

详细分析:
→ perf record + 火焰图

CPU微架构:
→ Intel VTune

锁竞争:
→ perf lock contention

自定义分析:
→ eBPF脚本
```

### 扩展资源

- [Perf Wiki](https://perf.wiki.kernel.org/)
- [BCC Tools](https://github.com/iovisor/bcc)
- [Flame Graph](http://www.brendangregg.com/flamegraphs.html)

---

**课程提醒**: 性能剖析是优化的眼睛。掌握这些工具，你就能看到性能瓶颈所在，并精准优化。

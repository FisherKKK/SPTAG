# 生产环境调试与故障排查 - 实战练习与案例集

## 配套实战练习

### 练习1: Core Dump分析入门

**目标**: 学会使用GDB分析Core Dump

**准备工作**:
```bash
# 1. 创建练习程序
cat > crash_practice.cpp << 'EOF'
#include <iostream>
#include <string>
#include <memory>

class VectorSearch {
public:
    VectorSearch(size_t size) : size_(size), data_(new int[size]) {
        std::cout << "VectorSearch created with size " << size << std::endl;
    }

    ~VectorSearch() {
        delete[] data_;
        std::cout << "VectorSearch destroyed" << std::endl;
    }

    void Search(size_t index) {
        if (index >= size_) {
            // Bug: 越界访问
            std::cout << "Value at " << index << ": " << data_[index] << std::endl;
        } else {
            std::cout << "Value at " << index << ": " << data_[index] << std::endl;
        }
    }

private:
    size_t size_;
    int* data_;
};

void ProcessData(VectorSearch* searcher) {
    // Bug: 空指针检查缺失
    searcher->Search(1000000);  // 越界
}

int main() {
    auto* searcher = new VectorSearch(100);

    // Bug: 忘记delete（内存泄漏）
    ProcessData(searcher);

    // Bug: 使用后释放
    delete searcher;
    searcher->Search(0);

    return 0;
}
EOF

# 2. 编译带调试符号
g++ -g -O0 crash_practice.cpp -o crash_practice

# 3. 启用Core Dump
ulimit -c unlimited
echo "/tmp/core.%e.%p" > /proc/sys/kernel/core_pattern

# 4. 运行程序（会崩溃）
./crash_practice
```

**练习任务**:
```bash
# 任务1: 分析Core Dump
gdb crash_practice /tmp/core.crash_practice.<PID>

# TODO清单:
# [ ] 查看崩溃信号 (info signals)
# [ ] 显示崩溃堆栈 (bt)
# [ ] 查看所有线程 (info threads)
# [ ] 查看局部变量 (info locals)
# [ ] 查看崩溃点源码 (list)
# [ ] 查看崩溃点周围代码 (list +, 20)
# [ ] 查看寄存器状态 (info registers)
# [ ] 分析内存区域 (x/100gx $rsp-200)

# 任务2: 诊断问题
# [ ] 崩溃信号是什么？
# [ ] 崩溃发生在哪个函数？
# [ ] 根本原因是什么？
# [ ] 有多少个bug？

# 任务3: 提出修复方案
# [ ] 修复空指针问题
# [ ] 修复越界访问问题
# [ ] 修复内存泄漏问题
# [ ] 修复Use-After-Free问题
```

**参考答案**:
```bash
# 参考GDB命令序列
(gdb) bt
#0  0x0000000000400e63 in VectorSearch::Search (this=0x61700000d030, index=1000000)
#    at crash_practice.cpp:20
#1  0x0000000000400f3e in ProcessData (searcher=0x61700000d030)
#    at crash_practice.cpp:30
#2  0x0000000000400fe7 in main () at crash_practice.cpp:38

(gdb) frame 0
(gdb) p *this
$1 = {size_ = 100, data_ = 0x61700000d030}

(gdb) p index
$2 = 1000000

(gdb) p size_
$3 = 100

# 分析: index (1000000) > size_ (100) 导致越界访问
```

---

### 练习2: 内存泄漏检测

**目标**: 使用Valgrind和ASan检测内存泄漏

```bash
# 创建内存泄漏练习程序
cat > leak_practice.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <memory>

// 泄漏1: 忘记delete
void leak1() {
    int* data = new int[1000];
    // 忘记 delete[] data
}

// 泄漏2: 循环引用
struct Node {
    std::shared_ptr<Node> next;
    ~Node() { std::cout << "Node destroyed" << std::endl; }
};

void leak2() {
    auto node1 = std::make_shared<Node>();
    auto node2 = std::make_shared<Node>();
    node1->next = node2;
    node2->next = node1;  // 循环引用
}

// 泄漏3: 容器中存储指针
void leak3() {
    std::vector<int*> data;
    for (int i = 0; i < 100; ++i) {
        data.push_back(new int(i));
    }
    // 忘记释放vector中的指针
}

int main() {
    for (int i = 0; i < 100; ++i) {
        leak1();
        leak2();
        leak3();
    }
    return 0;
}
EOF

# 编译不同版本
g++ -g -O0 leak_practice.cpp -o leak_normal

# 使用Valgrind检测
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --track-origins=yes \
         --log-file=valgrind_leak.log \
         ./leak_normal

# 使用ASan检测
g++ -g -O1 -fsanitize=address leak_practice.cpp -o leak_asan
./leak_asan 2> asan_leak.log
```

**练习任务**:
```bash
# 任务1: 分析Valgrind输出
# [ ] 打开 valgrind_leak.log
# [ ] 找到 "definitely lost" 的内存
# [ ] 统计总泄漏量
# [ ] 定位泄漏发生的函数

# 任务2: 分析ASan输出
# [ ] 打开 asan_leak.log
# [ ] 找到所有内存泄漏报告
# [ ] 对比ASan和Valgrind的结果
# [ ] 哪个工具更快？哪个更准确？

# 任务3: 修复内存泄漏
# [ ] 修复leak1（添加delete）
# [ ] 修复leak2（使用weak_ptr）
# [ ] 修复leak3（使用智能指针或手动释放）
# [ ] 验证修复（重新运行检测）
```

---

### 练习3: 性能问题诊断

**目标**: 使用perf诊断CPU性能问题

```bash
# 创建性能测试程序
cat > perf_practice.cpp << 'EOF'
#include <iostream>
#include <vector>
#include <algorithm>
#include <random>

// 慢函数1: 低效的距离计算
double slow_distance(const double* a, const double* b, size_t dim) {
    double sum = 0.0;
    for (size_t i = 0; i < dim; ++i) {
        double diff = a[i] - b[i];
        // 未优化: 多次调用sqrt
        sum += std::sqrt(diff * diff);
    }
    return sum;
}

// 慢函数2: 低效的排序
void slow_sort(std::vector<int>& data) {
    // 冒泡排序（O(n²)）
    for (size_t i = 0; i < data.size(); ++i) {
        for (size_t j = 0; j < data.size() - 1; ++j) {
            if (data[j] > data[j+1]) {
                std::swap(data[j], data[j+1]);
            }
        }
    }
}

// 慢函数3: 字符串拼接（低效）
std::string slow_concatenate(const std::vector<std::string>& parts) {
    std::string result;
    for (const auto& part : parts) {
        result += part;  // 每次都重新分配
    }
    return result;
}

int main() {
    const size_t VEC_DIM = 128;
    const size_t NUM_VECS = 10000;
    const size_t STR_COUNT = 10000;

    // 测试距离计算
    std::vector<double> vec1(VEC_DIM), vec2(VEC_DIM);
    for (size_t i = 0; i < VEC_DIM; ++i) {
        vec1[i] = static_cast<double>(i);
        vec2[i] = static_cast<double>(i * 2);
    }

    double total_dist = 0.0;
    for (size_t i = 0; i < NUM_VECS; ++i) {
        total_dist += slow_distance(vec1.data(), vec2.data(), VEC_DIM);
    }

    // 测试排序
    std::vector<int> data(NUM_VECS);
    for (size_t i = 0; i < NUM_VECS; ++i) {
        data[i] = static_cast<int>(NUM_VECS - i);
    }
    slow_sort(data);

    // 测试字符串拼接
    std::vector<std::string> parts;
    for (size_t i = 0; i < STR_COUNT; ++i) {
        parts.push_back("part_" + std::to_string(i));
    }
    std::string result = slow_concatenate(parts);

    std::cout << "Distance sum: " << total_dist << std::endl;
    std::cout << "String length: " << result.length() << std::endl;

    return 0;
}
EOF

# 编译
g++ -O2 -g perf_practice.cpp -o perf_practice -lpthread
```

**练习任务**:
```bash
# 任务1: 使用perf记录
perf record -F 99 -g ./perf_practice

# 任务2: 分析热点
perf report --stdio --sort=overhead | head -30

# TODO:
# [ ] 哪个函数占用CPU最多？
# [ ] 预期vs实际情况？
# [ ] 生成火焰图查看

# 任务3: Cache分析
perf stat -e cache-references,cache-misses,L1-dcache-load-misses ./perf_practice

# TODO:
# [ ] Cache miss率高吗？
# [ ] 哪种类型的cache miss？
# [ ] 如何优化？

# 任务4: 优化代码
# [ ] 优化slow_distance（减少sqrt调用）
# [ ] 优化slow_sort（使用std::sort）
# [ ] 优化slow_concatenate（使用reserve）
# [ ] 对比优化前后的性能
```

---

### 练习4: 死锁诊断

**目标**: 诊断和修复死锁问题

```bash
cat > deadlock_practice.cpp << 'EOF'
#include <iostream>
#include <thread>
#include <mutex>

std::mutex mutex1, mutex2;

void thread1() {
    std::lock_guard<std::mutex> lock1(mutex1);
    std::cout << "Thread 1: Acquired mutex1" << std::endl;
    std::this_thread::sleep_for(std::chrono::milliseconds(100));

    // Bug: 锁顺序不一致
    std::lock_guard<std::mutex> lock2(mutex2);
    std::cout << "Thread 1: Acquired mutex2" << std::endl;
}

void thread2() {
    std::lock_guard<std::mutex> lock2(mutex2);
    std::cout << "Thread 2: Acquired mutex2" << std::endl;
    std::this_thread::sleep_for(std::chrono::milliseconds(100));

    // Bug: 与thread1相反的锁获取顺序
    std::lock_guard<std::mutex> lock1(mutex1);
    std::cout << "Thread 2: Acquired mutex1" << std::endl;
}

int main() {
    std::cout << "Starting deadlock demo..." << std::endl;

    std::thread t1(thread1);
    std::thread t2(thread2);

    t1.join();  // 会hang住
    t2.join();

    return 0;
}
EOF

g++ -g -pthread deadlock_practice.cpp -o deadlock_practice
```

**练习任务**:
```bash
# 任务1: 检测死锁
# [ ] 运行程序 (Ctrl+C中断)
# [ ] 使用ps aux找到进程
# [ ] 附加GDB: gdb -p <pid>
# [ ] 查看线程: (gdb) info threads
# [ ] 查看堆栈: (gdb) thread apply all bt

# 任务2: 分析死锁
# [ ] 哪个线程持有哪个锁？
# [ ] 锁的获取顺序是什么？
# [ ] 是否存在循环等待？

# 任务3: 修复死锁
# [ ] 使用std::lock统一获取锁
# [ ] 或使用std::scoped_lock
# [ ] 验证修复
```

---

## 案例研究：真实生产问题

### 案例1: SPTAG搜索延迟突增

**问题描述**:
- 时间：2024-01-15 14:30 UTC
- 症状：P99延迟从50ms突增到500ms
- 影响：用户体验下降，投诉增加

**排查过程**:

```bash
# Step 1: 确认问题范围
echo "=== Impact Assessment ==="
# 检查受影响的实例
kubectl get pods -l app=sptag-search -o wide

# 检查错误率
grep "ERROR" /var/log/sptag/search.log | tail -100

# Step 2: 检查资源使用
echo "=== Resource Check ==="
top -p $(pidof sptag_search) -H
pidstat -p $(pidof sptag_search) 1 5

# Step 3: CPU分析
echo "=== CPU Profiling ==="
perf record -F 99 -p $(pidof sptag_search) -g -- sleep 30
perf report --stdio | head -50

# 发现热点:
# 60% - ComputeDistance (距离计算)
# 20% - LoadVector (加载向量)
# 10% - PriorityQueue::push

# Step 4: Cache分析
perf stat -e cache-references,cache-misses -p $(pidof sptag_search) sleep 30

# 发现: LLC miss率从2%上升到15%

# Step 5: 内存分析
echo "=== Memory Analysis ==="
pmap $(pidof sptag_search) | grep anon

# 发现: RSS从8GB增加到15GB

# 根因: 数据量增大导致cache miss率上升
```

**解决方案**:
```cpp
// 优化1: 使用SIMD加速距离计算
#include <immintrin.h>

float ComputeDistanceAVX2(const float* a, const float* b, size_t dim) {
    __m256 sum = _mm256_setzero_ps();
    size_t i = 0;

    for (; i + 8 <= dim; i += 8) {
        __m256 va = _mm256_loadu_ps(a + i);
        __m256 vb = _mm256_loadu_ps(b + i);
        __m256 diff = _mm256_sub_ps(va, vb);
        sum = _mm256_fmadd_ps(diff, diff, sum);
    }

    // 水平求和
    float result[8];
    _mm256_storeu_ps(result, sum);
    float total = result[0] + result[1] + result[2] + result[3] +
                  result[4] + result[5] + result[6] + result[7];

    // 处理剩余
    for (; i < dim; ++i) {
        float diff = a[i] - b[i];
        total += diff * diff;
    }

    return std::sqrt(total);
}

// 优化2: 预取向量数据
for (size_t i = 0; i < count; ++i) {
    if (i + 16 < count) {
        __builtin_prefetch(&vectors[i + 16], 0, 3);
    }
    SearchVector(query, vectors[i]);
}

// 效果: P99延迟从500ms降到80ms
```

---

### 案例2: 内存泄漏导致OOM

**问题描述**:
- 服务运行12小时后被OOM Killer杀死
- dmesg显示 "Out of memory: Kill process 12345 (sptag_search)"

**排查过程**:

```bash
# Step 1: 确认OOM
dmesg | grep -i "out of memory\|oom-killer" | tail -5

# Step 2: 分析内存使用历史
cat > check_memory.sh << 'EOF'
#!/bin/bash
PID=$1
while true; do
    echo "$(date): RSS=$(cat /proc/$PID/status | grep VmRSS | awk '{print $2}') KB"
    sleep 60
done
EOF

# 下次启动时监控
bash check_memory.sh $(pidof sptag_search) > memory_history.log &

# Step 3: 分析Core Dump
gdb /opt/sptag/bin/sptag_search /tmp/core.sptag_search.<PID> << 'EOF'
set pagination off
bt
info threads
thread apply all bt
info proc mappings
heap
p *((char*)0x7ffff7dd9000)@100
EOF

# Step 4: 使用Valgrind复现（测试环境）
valgrind --leak-check=full \
         --show-leak-kinds=all \
         --log-file=valgrind_sptag.log \
         /opt/sptag/bin/sptag_search --config test.conf

# 发现泄漏点:
# ==12345== 100000 bytes in 10000 blocks are definitely lost
# ==12345==    at 0x483BE63: operator new(unsigned long)
# ==12345==    by 0x401234: SPTAG::VectorIndex::AddVector
```

**根因**:
```cpp
// Bug: SPFresh删除时未释放内存
bool SPANNIndex::DeleteVector(const void* vector) {
    VectorID vid = GetVectorID(vector);

    // Bug: 只从索引中删除，未释放posting list
    auto it = posting_lists_.find(vid);
    if (it != posting_lists_.end()) {
        // 忘记 delete it->second
        posting_lists_.erase(it);
    }

    return true;
}

// 修复:
bool SPANNIndex::DeleteVector(const void* vector) {
    VectorID vid = GetVectorID(vector);

    auto it = posting_lists_.find(vid);
    if (it != posting_lists_.end()) {
        // 修复: 释放内存
        delete it->second;
        posting_lists_.erase(it);
    }

    return true;
}
```

---

## 综合实战演练

### 演练：完整的故障排查流程

**场景**: 生产环境SPTAG搜索服务崩溃

**任务清单**:

```bash
#!/bin/bash
# troubleshooting_drill.sh
# 完整的故障排查演练脚本

echo "=========================================="
echo "SPTAG生产故障排查演练"
echo "=========================================="
echo ""

# 阶段1: 故障发现 (5分钟)
echo "=== Phase 1: Incident Detection ==="
echo ""
echo "检查清单:"
echo "✓ 监控告警是否触发？"
echo "✓ 用户是否报告问题？"
echo "✓ 服务是否可访问？"
echo ""

# 模拟检查
CHECK_MONITORING=$(curl -s http://localhost:8001/health | jq -r '.status')
if [ "$CHECK_MONITORING" != "healthy" ]; then
    echo "⚠️  Health check failed: $CHECK_MONITORING"
    INCIDENT_SEVERITY="P1"
else
    echo "✓ Health check OK"
    INCIDENT_SEVERITY="P2"
fi

# 阶段2: 立即响应 (15分钟)
echo ""
echo "=== Phase 2: Immediate Response ==="
echo ""

# 2.1 收集基本信息
echo "收集系统信息:"
echo "  CPU: $(top -bn1 | grep "Cpu(s)" | sed "s/.*, *\([0-9.]*\)%id.*/\1/" | awk '{print 100 - $1}%')使用"
echo "  内存: $(free -h | awk '/^Mem:/ {printf "%.1fGB / %.1fGB (%.0f%%)", $3/$3/$3*100, $2, $3/$2*100}')"
echo "  磁盘: $(df -h /data | awk 'NR==2 {print $3 " / " $2 " (" $5 ")"}')"
echo ""

# 2.2 检查进程状态
SPTAG_PID=$(pidof sptag_search)
if [ -z "$SPTAG_PID" ]; then
    echo "⚠️  SPTAG进程未运行！"
else
    echo "✓ SPTAG进程运行中 (PID: $SPTAG_PID)"

    # 检查进程状态
    cat /proc/$SPTAG_PID/status | grep -E "State|Threads|VmSize|VmRSS"
fi

# 2.3 查看最近的日志
echo ""
echo "最近的错误日志:"
journalctl -u sptag-search -n 50 --no-pager | grep -i "error\|warning" | tail -20

# 阶段3: 详细诊断 (30分钟)
echo ""
echo "=== Phase 3: Detailed Diagnosis ==="
echo ""

if [ -n "$SPTAG_PID" ]; then
    # 3.1 性能分析
    echo "性能快照:"
    pidstat -p $SPTAG_PID 1 5

    # 3.2 网络连接
    echo ""
    echo "网络连接:"
    ss -tnp | grep $SPTAG_PID | head -20

    # 3.3 文件描述符
    echo ""
    echo "文件描述符:"
    ls -la /proc/$SPTAG_PID/fd | wc -l
    echo "ulimit: $(ulimit -n)"

    # 3.4 线程信息
    echo ""
    echo "线程信息:"
    ps -T -p $SPTAG_PID | wc -l

    # 3.5 性能记录（如果P1）
    if [ "$INCIDENT_SEVERITY" == "P1" ]; then
        echo ""
        echo "开始性能记录 (30秒)..."
        perf record -F 99 -p $SPTAG_PID -g -- sleep 30

        echo "生成报告:"
        perf report --stdio | head -50

        # 生成火焰图
        perf script | StackCollapse/perf-urgent.pl > out.folded
        FlameGraph/flamegraph.pl out.folded > flamegraph.svg
        echo "火焰图已生成: flamegraph.svg"
    fi
fi

# 阶段4: 根因分析与修复 (1-2小时)
echo ""
echo "=== Phase 4: Root Cause & Fix ==="
echo ""

echo "根因分析:"
echo "1. 收集所有证据"
echo "2. 分析时间线"
echo "3. 使用5 Whys"
echo "4. 验证假设"
echo ""

echo "可能的修复:"
echo "1. 重启服务 (临时)"
echo "2. 回滚部署"
echo "3. 扩容"
echo "4. 配置调整"
echo ""

# 阶段5: 复盘
echo ""
echo "=== Phase 5: Post-Incident Review ==="
echo ""

cat << 'EOF'
复盘问题:
1. 发生了什么？
2. 什么时候开始的？
3. 影响范围多大？
4. 根本原因是什么？
5. 如何快速恢复的？
6. 如何预防再次发生？

改进措施:
- [ ] 更新监控阈值
- [ ] 添加自动告警
- [ ] 改进代码质量
- [ ] 完善文档
- [ ] 团队培训

EOF

echo "=========================================="
echo "演练完成"
echo "=========================================="
```

---

## 课程测验

### 测验1: Core Dump分析

**问题**: 给定以下GDB输出，分析崩溃原因

```
Program terminated with signal SIGSEGV, Segmentation fault.
#0  0x0000000000401a2b in VectorSearch::Search (this=0x0, query=0x7fffffffdc90)
    at vector_search.cpp:125
125         if (this->index_->Search(query, results)) {
(gdb) p this
$1 = (VectorSearch *) 0x0
(gdb) info threads
  1 Thread 1 (Thread 0x7ffff7fad740 (LWP 12345)):
```

**问题**:
1. 崩溃信号是什么？
2. 崩溃发生在哪里？
3. 根本原因是什么？
4. 如何修复？

**答案**:
1. SIGSEGV (段错误)
2. VectorSearch::Search 第125行
3. this指针为空 (this=0x0)，空指针解引用
4. 添加空指针检查：
   ```cpp
   if (!this || !index_) return false;
   ```

---

### 测验2: 内存泄漏分析

**问题**: 以下Valgrind输出表示什么？

```
==12345== LEAK SUMMARY:
==12345==    definitely lost: 2,048 bytes in 16 blocks
==12345==    indirectly lost: 512 bytes in 8 blocks
==12345==    possibly lost: 256 bytes in 4 blocks
==12345==    still reachable: 10,240 bytes in 100 blocks
```

**问题**:
1. 哪些是真正需要修复的泄漏？
2. "still reachable"是问题吗？
3. 总共泄漏了多少内存？

**答案**:
1. definitely lost 和 indirectly lost需要修复
2. still reachable通常是可接受的（程序结束时尚未释放的全局变量等）
3. 2,048 + 512 = 2,560 bytes需要修复

---

### 测验3: 性能分析

**问题**: perf报告显示以下热点

```
35.23%  sptag_search  [.] ComputeDistance
25.67%  sptag_search  [.] LoadVector
15.42%  sptag_search  [.] SearchIndex
10.23%  sptag_search  [.] std::vector<double>::operator[]
```

**问题**:
1. 最热点的函数是什么？
2. 应该优先优化哪个？
3. 可能的优化方向？

**答案**:
1. ComputeDistance (35%)
2. 优化ComputeDistance，因为它占用时间最多
3. 使用SIMD、减少sqrt调用、预取数据等

---

## 学习检查清单

### 基础知识
- [ ] 理解Core Dump的概念和生成
- [ ] 掌握GDB基本命令
- [ ] 了解Valgrind工具集
- [ ] 掌握perf的基本使用

### 实践技能
- [ ] 能够使用GDB分析崩溃
- [ ] 能够使用Valgrind/ASan检测内存泄漏
- [ ] 能够使用perf分析性能瓶颈
- [ ] 能够诊断死锁问题

### 高级技能
- [ ] 能够进行系统化的故障排查
- [ ] 能够进行根因分析
- [ ] 能够使用火焰图分析
- [ ] 能够进行性能调优

### 生产经验
- [ ] 配置生产环境的Core Dump
- [ ] 设置调试符号管理
- [ ] 建立故障排查SOP
- [ ] 进行事后复盘

---

## 推荐学习路径

```
第1周: 基础工具
├─ GDB基础 (2天)
├─ Valgrind基础 (2天)
├─ perf基础 (2天)
└─ 练习1-2 (1天)

第2周: 进阶技能
├─ Core Dump分析 (2天)
├─ 内存泄漏检测 (2天)
├─ 性能分析 (2天)
└─ 练习3-4 (1天)

第3周: 实战案例
├─ 案例研究 (3天)
├─ 综合演练 (2天)
└─ 测验 (2天)

第4周: 生产应用
├─ SOP制定 (2天)
├─ 工具集成 (2天)
├─ 团队分享 (3天)
```

---

## 常见问题FAQ

### Q1: GDB附加进程时卡住怎么办？

**A**: GDB可能等待某个操作。尝试：
```bash
# 设置超时
gdb -batch -ex "run" -ex "quit" --timeout 30 ./program

# 或使用后台模式
gdb -batch -ex "attach $PID" -ex "thread apply all bt" -ex "detach" -ex "quit"
```

### Q2: Core文件太大怎么办？

**A**:
```bash
# 限制Core文件大小
ulimit -c 100000000  # 100MB

# 或使用压缩
echo "|/usr/bin/corecompress --create %p %s %t %e" > /proc/sys/kernel/core_pattern

# 或只生成部分线程
echo "1" > /proc/<pid>/coredump_filter
```

### Q3: Valgrind太慢怎么办？

**A**: 使用ASan或tcmalloc：
```bash
# ASan更快
g++ -fsanitize=address -g program.cpp

# tcmalloc低开销
g++ -g program.cpp -ltcmalloc
LD_PRELOAD=/usr/lib/libtcmalloc.so ./program
```

### Q4: perf权限不足？

**A**:
```bash
# 设置perf权限
echo 0 > /proc/sys/kernel/perf_event_paranoid
echo -1 > /proc/sys/kernel/kptr_restrict

# 或使用sudo
sudo perf record ./program
```

---

## 教师寄语

亲爱的同学们，

生产调试是一门需要大量实践的艺术。理论知识固然重要，但只有在真实环境中亲自排查问题，才能真正掌握这些技能。

**我的建议**：
1. **不要害怕犯错** - 在测试环境大胆实验
2. **做好记录** - 记录每次故障的排查过程
3. **持续学习** - 工具和技术在不断更新
4. **与团队分享** - 知识分享能巩固学习
5. **保持耐心** - 复杂问题可能需要数小时甚至数天才能解决

记住：最好的调试工具是预防。好的代码质量、完善的日志、充分的测试，能让你少用很多调试工具。

祝学习顺利！

---

**课程提醒**：完成所有练习后，你将具备处理90%生产环境问题的能力。剩下的10%需要经验和更深入的专业知识。持续实践，不断进步！

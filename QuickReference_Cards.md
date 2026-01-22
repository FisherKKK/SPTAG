# SPTAG实战快速参考卡片

## 卡片1: GDB调试速查

```bash
# ============ 常用命令 ============

# 附加到进程
gdb -p <pid>
gdb <executable> <core_file>

# 查看信息
bt / bt full           # 堆栈跟踪
info threads          # 线程信息
thread apply all bt   # 所有线程堆栈
info locals           # 局部变量
info args             # 函数参数
info registers        # 寄存器

# 断点
b <function>          # 函数断点
b <file>:<line>      # 行号断点
b <function> if <cond> # 条件断点
disable <bpnum>       # 禁用断点
enable <bpnum>        # 启用断点
delete breakpoints    # 删除所有断点

# 执行
c / continue         # 继续执行
n / next             # 单步跳过
s / step             # 单步进入
finish               # 运行到函数返回
until <line>         # 运行到行

# 查看数据
p <var>              # 打印变量
p *<ptr>             # 解引用
p <array>@<n>        # 数组元素
x /10gx $rsp         # 查看内存
x /20i $rip          # 查看指令

# 线程切换
thread <id>           # 切换线程
thread apply all bt   # 所有线程堆栈

# 退出
q / quit             # 退出GDB
detach               # 分离进程

# ============ 常见场景 ============

# 场景1: 分析Core Dump
gdb <exe> <core>
(gdb) bt full
(gdb) info threads
(gdb) thread apply all bt
(gdb) info registers
(gdb) x/50gx $rsp-200

# 场景2: 附加到运行中的进程
gdb -p <pid> 2>&1 << EOF
set pagination off
thread apply all bt
info threads
quit
EOF

# 场景3: 条件断点
gdb <program>
(gdb) break VectorSearch::Search if query_id == 12345
(gdb) continue

# 场景4: 查看线程死锁
gdb <program>
(gdb) info threads
(gdb) thread apply all bt
(gdb) thread 2
(gdb) bt
(gdb) frame 3
(gdb) p lock1
(gdb) p lock2
```

---

## 卡片2: Valgrind内存检测

```bash
# ============ Memcheck ============

# 基本使用
valgrind --leak-check=full --show-leak-kinds=all ./program

# 详细输出
valgrind -v --leak-check=full --track-origins=yes ./program

# 日志文件
valgrind --log-file=valgrind.log ./program

# ============ 解读输出 ============

# 内存泄漏
==12345== LEAK SUMMARY:
==12345==    definitely lost: 1,024 bytes in 10 blocks
==12345==    indirectly lost: 512 bytes in 8 blocks
==12345==    possibly lost: 256 bytes in 4 blocks
==12345==    still reachable: 10,240 bytes in 100 blocks

# 解读：
# definitely lost: 必须修复的泄漏
# indirectly lost: 通过指针泄漏
# possibly lost: 可能泄漏
# still reachable: 程序结束时尚未释放（通常OK）

# 非法访问
==12345== Invalid read of size 4
==12345==    at 0x400500: main (main.cpp:10)
==12345==  Address 0x5205060 is 0 bytes after a block of size 40 alloc'd
==12345==    at 0x483BE63: operator new(unsigned long) (vg_replace_malloc.c:342)
==12345==    by 0x4004E3: main (main.cpp:8)

# 解读：
# 读取了分配块之后的内存（数组越界）
# 位置：main.cpp:10
# 分配位置：main.cpp:8

# ============ Massif (堆分析) ============

valgrind --tool=massif ./program
ms_print massif.out.xxxxx

# 图形化
valgrind --tool=massif --massif-out-file=massif.out ./program
ms_print massif.out

# ============ Helgrind (线程) ============

valgrind --tool=helgrind ./program
# 检测：
# - 数据竞争
# - 锁错误
# - 死锁
```

---

## 卡片3: perf性能分析

```bash
# ============ 基础命令 ============

# 实时热点
perf top
perf top -p <pid>
perf top -g -p <pid>  # 按调用图显示

# 记录
perf record -F 99 -g ./program
perf record -e cycles,instructions,cache-misses -g ./program

# 报告
perf report
perf report --stdio | head -50
perf report --sort=overhead --percent-limit=5

# 注释源码
perf annotate <function>

# ============ 性能统计 ============

# CPU统计
perf stat -e cycles,instructions,branches,branch-misses ./program

# Cache统计
perf stat -e cache-references,cache-misses,L1-dcache-loads,L1-dcache-load-misses ./program

# 解读输出：
# 45,234,567,890  cycles                # CPU周期数
# 38,456,234,123  instructions          # 指令数
#  7,234,567,890  branches              # 分支数
#    234,567,890  branch-misses         # 分支预测失败

# IPC = instructions / cycles = 0.85  # 每周期指令数（越高越好）

# ============ 火焰图 ============

# 生成
perf record -F 99 -g ./program
perf script | StackCollapse/perf-urgent.pl > out.folded
FlameGraph/flamegraph.pl out.folded > flamegraph.svg

# 查看
firefox flamegraph.svg &

# ============ 具体场景 ============

# CPU热点
perf record -g -p <pid> -- sleep 30
perf report --stdio | grep -v 0.00% | head -20

# 缓存miss
perf record -e cache-misses -p <pid> -- sleep 30
perf report --stdio

# 系统调用
perf stat -e syscalls:* ./program
strace -c ./program

# 上下文切换
perf record -e context-switches -p <pid> -- sleep 30
perf report
```

---

## 卡片4: CMake快速参考

```cmake
# ============ 基础配置 ============

# 最小配置
cmake_minimum_required(VERSION 3.16)
project(MyProject VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# ============ 目标类型 ============

# 可执行文件
add_executable(myapp main.cpp)

# 静态库
add_library(mylib STATIC lib.cpp)

# 共享库
add_library(mylib SHARED lib.cpp)

# 接口库
add_library(mylib INTERFACE)

# 对象库
add_library(mylib OBJECT lib.cpp)

# ============ 依赖管理 ============

# 链接库
target_link_libraries(myapp PRIVATE mylib)

# 包含目录
target_include_directories(myapp PRIVATE include/)

# 编译定义
target_compile_definitions(myapp PRIVATE MYDEF=1)

# 链接选项
target_link_options(myapp PRIVATE -Wl,--as-needed)

# ============ 现代CMake ============

# 别名变量
target_include_directories(myapp
    PUBLIC
        $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}/include>
        $<INSTALL_INTERFACE:include>
)

# 传递性使用要求
target_link_libraries(mylib PUBLIC
    Boost::system
    Threads::Threads
)

# 可视性设置
set_target_properties(myapp PROPERTIES
    VISIBILITY_INLINES_HIDDEN ON
)

# ============ 常用选项 ============

# 构建类型
cmake -DCMAKE_BUILD_TYPE=Release -B build
cmake -DCMAKE_BUILD_TYPE=Debug -B build

# 选项
option(BUILD_TESTING "Build tests" ON)
option(ENABLE_LTO "Enable LTO" OFF)

# 条件编译
if(ENABLE_FEATURE)
    target_compile_definitions(myapp PRIVATE ENABLE_FEATURE)
endif()

# ============ 安装导出 ============

# 安装
install(TARGETS myapp DESTINATION bin)

# 导出
install(EXPORT myapp
    FILE myappTargets.cmake
    NAMESPACE myapp::
    DESTINATION lib/cmake/myapp
)

# ============ 测试 ============

enable_testing()
add_test(NAME mytest COMMAND mytest)
```

---

## 卡片5: GCC编译优化

```bash
# ============ 优化等级 ============

# -O0: 无优化
g++ -O0 -o prog prog.cpp

# -O2: 推荐优化
g++ -O2 -o prog prog.cpp

# -O3: 激进优化
g++ -O3 -o prog prog.cpp

# -Os: 优化大小
g++ -Os -o prog prog.cpp

# -Og: 调试优化
g++ -Og -g -o prog prog.cpp

# ============ 特定优化 ============

# LTO
g++ -O2 -flto -o prog prog.cpp
# 或
g++ -O2 -flto=thin -o prog prog.cpp

# PGO
# 步骤1
g++ -O2 -fprofile-generate -o prog prog.cpp
./prog
# 步骤2
g++ -O2 -fprofile-use -o prog prog.cpp

# ============ CPU优化 ============

# native
g++ -O3 -march=native -o prog prog.cpp

# 特定架构
g++ -O3 -march=haswell -o prog prog.cpp
g++ -O3 -march=znver3 -o prog prog.cpp

# ============ 调试选项 ============

# 基础调试
g++ -g -o prog prog.cpp

# 详细调试
g++ -g3 -o prog prog.cpp

# 分离调试符号
g++ -g -o prog prog.cpp
objcopy --only-keep-debug prog prog.debug
objcopy --strip-debug prog
objcopy --add-gnu-debuglink=prog.debug prog

# ============ Sanitizer ============

# AddressSanitizer
g++ -fsanitize=address -g -o prog prog.cpp

# ThreadSanitizer
g++ -fsanitize=thread -g -o prog prog.cpp

# UndefinedBehaviorSanitizer
g++ -fsanitize=undefined -g -o prog prog.cpp

# MemorySanitizer (需要特殊编译的libc)
g++ -fsanitize=memory -fno-omit-frame-pointer -g -o prog prog.cpp

# ============ 静态分析 ============

# 警告选项
g++ -Wall -Wextra -Wpedantic -o prog prog.cpp

# 警告即错误
g++ -Werror -o prog prog.cpp

# 指定警告
g++ -Werror=unused-variable -o prog prog.cpp
```

---

## 卡片6: 生产调试流程

```bash
# ============ OOM排查 ============

# 1. 确认OOM
dmesg | grep -i "out of memory\|oom-killer"

# 2. 分析内存
cat /proc/<pid>/status
# 查看: VmRSS, VmSize, VmPeak

# 3. 内存映射
pmap -x <pid>
# 查看详细内存映射

# 4. Swap使用
cat /proc/swaps
free -h

# ============ 死锁排查 ============

# 1. 确认hung
top -H -p <pid>
# 如果CPU接近0但进程活跃，可能hung

# 2. 附加GDB
gdb -p <pid>
(gdb) info threads
(gdb) thread apply all bt

# 3. 查看锁
# pthread_mutex没有直接查询
# 需要调试符号或日志

# ============ 性能问题 ============

# 1. 高CPU
top -p <pid>
pidstat -p <pid> 1
perf top -p <pid>

# 2. 高延迟
perf record -e sched:sched_switch -p <pid> -- sleep 30
perf report

# 3. 上下文切换
perf stat -e context-switches -p <pid> -- sleep 30

# ============ 崩溃分析 ============

# 1. 启用Core Dump
ulimit -c unlimited
echo "/tmp/core.%e.%p.%h.%t" > /proc/sys/kernel/core_pattern

# 2. 分析Core
gdb <executable> /tmp/core.<exe>.<pid>

# 3. 查看信息
(gdb) bt
(gdb) bt full
(gdb) info threads
(gdb) thread apply all bt
(gdb) info registers
(gdb) x/100gx $rsp-200
```

---

## 卡片7: 系统监控

```bash
# ============ CPU监控 ============

# 实时CPU
top
htop

# CPU详情
mpstat -P ALL 1
pidstat -p <pid> 1

# ============ 内存监控 ============

# 概览
free -h

# 详情
vmstat 1
slabtop

# 进程内存
cat /proc/<pid>/status
pmap -x <pid>

# ============ IO监控 ============

# IO统计
iostat -x 1

# 进程IO
pidstat -d -p <pid> 1
iotop -oP

# ============ 网络监控 ============

# 连接
ss -tnp
netstat -tnp

# 流量
iftop
nethogs

# ============ 综合监控 ============

# dstat
dstat -tcd --top-cpu --top-mem 1

# glances
glances

# atop
atop
```

---

## 卡片8: Docker调试

```bash
# ============ 容器调试 ============

# 进入容器
docker exec -it <container> bash

# 查看日志
docker logs <container>
docker logs -f --tail=100 <container>

# 查看资源
docker stats <container>

# ============ 性能分析 ============

# 在容器中运行perf
docker run --privileged -it \
    -v /usr/src/linux-headers:/usr/src/linux-headers \
    ubuntu:latest \
    bash

# 安装perf
apt-get update && apt-get install -y linux-tools-generic

# 运行分析
perf record -g -p <pid>

# ============ 网络调试 ============

# 查看端口映射
docker port <container>

# 查看IP
docker inspect <container> | grep IPAddress

# 网络抓包
docker run --net=container:<container> \
    nicolaka/netshoot \
    tcpdump -i any port 8000

# ============ 文件系统 ============

# 复制文件
docker cp <container>:/path/file /local/path
docker cp /local/path <container>:/path/file

# 进入容器文件系统
docker run -it --volumes-from <container> \
    ubuntu:latest \
    bash

# ============ 镜像分析 ============

# 查看层
docker history <image>

# 导出镜像
docker save <image> | gzip > image.tar.gz

# 导入镜像
gunzip -c image.tar.gz | docker load
```

---

## 卡片9: Kubernetes调试

```bash
# ============ Pod调试 ============

# 查看Pod
kubectl get pods
kubectl describe pod <pod>

# 查看日志
kubectl logs <pod>
kubectl logs -f --tail=100 <pod>
kubectl logs <pod> -c <container>

# 进入Pod
kubectl exec -it <pod> -- bash

# ============ 服务调试 ============

# 端口转发
kubectl port-forward <pod> 8080:80

# Proxy
kubectl proxy
curl http://localhost:8001/api/v1/namespaces/default/pods/<pod>

# ============ 性能分析 ============

# Node上运行容器
kubectl debug node/<node> -it --image=ubuntu

# 查看资源
kubectl top pods
kubectl top nodes

# ============ 事件查看 ============

# Pod事件
kubectl describe pod <pod>

# 节点事件
kubectl get events --sort-by='.lastTimestamp'
```

---

## 卡片10: 常见问题速查

```bash
# ============ 编译错误 ============

# undefined reference
# 检查：1. 链接顺序 2. 库是否存在 3. 符号是否导出

# multiple definition
# 检查：1. 头文件定义 2. inline使用 3. one_definition_rule

# segmentation fault
# 调试：1. GDB bt 2. valgrind 3. core dump

# ============ 运行时错误 ============

# OOM killed
# 检查：1. dmesg 2. /proc/<pid>/status 3. valgrind massif

# Connection refused
# 检查：1. 服务是否运行 2. 端口是否正确 3. 防火墙

# Timeout
# 检查：1. 网络延迟 2. 服务负载 3. 慢查询

# ============ 性能问题 ============

# CPU 100%
# 排查：1. perf top 2. 无限循环 3. 死循环

# 内存泄漏
# 排查：1. valgrind 2. ASan 3. 自定义追踪

# 高延迟
# 排查：1. perf 2. strace 3. 火焰图

# ============ 部署问题 ============

# Pod CrashLoopBackOff
# 排查：1. 日志 2. 配置 3. 资源

# ImagePullBackOff
# 排查：1. 镜像名 2. 网络连接 3. 认证

# 磁盘满
# 排查：1. df -h 2. du -sh 3. 日志轮转
```

---

## 使用说明

这些快速参考卡片按主题分类，每个卡片包含最常用的命令和场景。

**如何使用**:
1. 打印相关主题的卡片
2. 放在办公桌或贴在显示器旁
3. 遇到问题时快速查阅

**定制你的卡片集**:
- 选择你常用的主题
- 添加个人常用的命令
- 建立个人的最佳实践

---

**建议**: 定期更新你的卡片集，添加新的知识和经验。

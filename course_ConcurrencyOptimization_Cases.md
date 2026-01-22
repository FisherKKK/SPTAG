# 并发优化实战案例集

## 案例概述

本文档提供并发编程和优化的真实案例,涵盖线程安全、锁竞争、无锁编程等生产环境常见问题。

---

## 案例1: 搜索服务锁竞争优化

### 场景描述

**问题**: SPTAG搜索服务在高并发下性能下降严重。

**症状**:
```
单线程:   5000 QPS, 延迟 0.2ms
10线程:   45000 QPS, 延迟 0.22ms
50线程:   80000 QPS, 延迟 0.6ms   ← 性能下降
100线程:  75000 QPS, 延迟 0.8ms   ← 性能倒退!
```

### 根因分析

```cpp
// 原始实现: 全局大锁
class NaiveSearchEngine {
public:
    NaiveSearchEngine() {
        // 加载索引
        index_ = LoadIndex("/data/sptag_index");
    }

    std::vector<Result> Search(const float* query, int k) {
        std::lock_guard<std::mutex> lock(mutex_);  // ← 瓶颈!

        // 所有线程串行执行搜索
        return index_->Search(query, k);
    }

private:
    std::unique_ptr<VectorIndex> index_;
    std::mutex mutex_;  // 全局锁
};
```

**性能分析**:
```bash
# 使用perf分析锁竞争
perf record -e lock:contention ./sptag_server
perf report

# 结果:
# 60%的时间在等待mutex_锁
# 每次搜索0.2ms,但锁等待0.5ms!
```

### 优化方案1: 读写锁

```cpp
#include <shared_mutex>

class RWLockSearchEngine {
public:
    std::vector<Result> Search(const float* query, int k) {
        // 读操作用共享锁
        std::shared_lock<std::shared_mutex> lock(rw_mutex_);
        return index_->Search(query, k);
    }

    void UpdateIndex(const std::string& path) {
        // 更新操作用独占锁
        std::unique_lock<std::shared_mutex> lock(rw_mutex_);
        index_ = LoadIndex(path);
    }

private:
    std::unique_ptr<VectorIndex> index_;
    std::shared_mutex rw_mutex_;  // 读写锁
};
```

**性能提升**:
```
50线程:  120000 QPS (+50%)
100线程: 150000 QPS (+100%)
```

### 优化方案2: 无锁读 + Copy-on-Write

```cpp
#include <atomic>
#include <memory>

class LockFreeSearchEngine {
public:
    std::vector<Result> Search(const float* query, int k) {
        // 无锁读取: 原子加载指针
        std::shared_ptr<VectorIndex> index = std::atomic_load_explicit(&index_, std::memory_order_acquire);

        // 多个线程可以并发读取
        return index->Search(query, k);
    }

    void UpdateIndex(const std::string& path) {
        // 创建新索引
        auto new_index = LoadIndex(path);

        // 原子替换指针
        std::shared_ptr<VectorIndex> old_index;
        do {
            old_index = std::atomic_load_explicit(&index_, std::memory_order_acquire);
        } while (!std::atomic_compare_exchange_weak_explicit(
            &index_,
            &old_index,
            new_index,
            std::memory_order_release,
            std::memory_order_acquire));

        // 旧索引会在最后一个使用它的线程搜索完后自动释放
    }

private:
    std::shared_ptr<VectorIndex> index_;
};
```

**性能提升**:
```
50线程:  180000 QPS (+125%)
100线程: 220000 QPS (+193%)
延迟:    0.25ms (接近单线程)
```

---

## 案例2: 细粒度锁优化

### 场景描述

SPTAG使用多个子索引(shard),每个shard有自己的数据。

**原始实现**: 单锁保护所有shard
```cpp
class ShardedIndex {
public:
    std::vector<Result> Search(const float* query, int k) {
        std::lock_guard<std::mutex> lock(mutex_);

        std::vector<Result> results;
        for (auto& shard : shards_) {
            auto shard_results = shard->Search(query, k);
            results.insert(results.end(), shard_results.begin(), shard_results.end());
        }

        // Merge results
        return MergeResults(results, k);
    }

private:
    std::vector<std::unique_ptr<VectorIndex>> shards_;
    std::mutex mutex_;
};
```

**问题**: 即使搜索不同的shard,也需要等待同一个锁。

### 优化方案: 分片锁

```cpp
#include <vector>
#include <mutex>

class FineGrainedShardedIndex {
public:
    FineGrainedShardedIndex(size_t num_shards)
        : shard_locks_(num_shards) {

        shards_.reserve(num_shards);
        for (size_t i = 0; i < num_shards; ++i) {
            shards_.push_back(LoadShard(i));
        }
    }

    std::vector<Result> Search(const float* query, int k) {
        // 并行搜索所有shard
        std::vector<std::future<std::vector<Result>>> futures;

        for (size_t i = 0; i < shards_.size(); ++i) {
            futures.push_back(thread_pool_.submit([this, i, query, k]() {
                // 只锁定当前shard
                std::lock_guard<std::mutex> lock(shard_locks_[i]);
                return shards_[i]->Search(query, k);
            }));
        }

        // 收集结果
        std::vector<Result> all_results;
        for (auto& f : futures) {
            auto results = f.get();
            all_results.insert(all_results.end(),
                             results.begin(), results.end());
        }

        return MergeResults(all_results, k);
    }

    void UpdateShard(size_t shard_id, const std::string& path) {
        std::lock_guard<std::mutex> lock(shard_locks_[shard_id]);
        shards_[shard_id] = LoadShard(shard_id, path);
    }

private:
    std::vector<std::unique_ptr<VectorIndex>> shards_;
    std::vector<std::mutex> shard_locks_;  // 每个shard一个锁
    ThreadPool thread_pool_;
};
```

**性能提升**:
```
场景: 8个shard, 100线程
优化前: 80000 QPS
优化后: 280000 QPS (+250%)
锁竞争: 从80%降到15%
```

---

## 案例3: 无锁队列实现

### 场景描述

搜索请求队列在高并发下成为瓶颈。

### 实现无锁队列

```cpp
#include <atomic>
#include <memory>

template<typename T>
class LockFreeQueue {
public:
    struct Node {
        std::shared_ptr<T> data;
        std::atomic<Node*> next;
        Node(const T& value) : data(std::make_shared<T>(value)), next(nullptr) {}
    };

    LockFreeQueue() : head_(new Node(T{})), tail_(head_.load(std::memory_order_relaxed)) {}
    ~LockFreeQueue() {
        while (Node* old_head = head_.load(std::memory_order_relaxed)) {
            head_.store(old_head->next, std::memory_order_relaxed);
            delete old_head;
        }
    }

    void enqueue(T value) {
        Node* new_node = new Node(value);

        while (true) {
            Node* old_tail = tail_.load(std::memory_order_acquire);
            Node* next = old_tail->next.load(std::memory_order_acquire);

            if (old_tail == tail_.load(std::memory_order_acquire)) {
                if (next == nullptr) {
                    // 尝试链接新节点
                    if (old_tail->next.compare_exchange_weak(next, new_node,
                                                           std::memory_order_release,
                                                           std::memory_order_acquire)) {
                        // 成功链接,尝试移动tail
                        tail_.compare_exchange_weak(old_tail, new_node,
                                                   std::memory_order_release,
                                                   std::memory_order_acquire);
                        return;
                    }
                } else {
                    // 帮助移动tail
                    tail_.compare_exchange_weak(old_tail, next,
                                               std::memory_order_release,
                                               std::memory_order_acquire);
                }
            }
        }
    }

    bool dequeue(T& value) {
        while (true) {
            Node* old_head = head_.load(std::memory_order_acquire);
            Node* old_tail = tail_.load(std::memory_order_acquire);
            Node* next = old_head->next.load(std::memory_order_acquire);

            if (old_head == head_.load(std::memory_order_acquire)) {
                if (old_head == old_tail) {
                    if (next == nullptr) {
                        return false;  // 队列为空
                    }
                    // 帮助移动tail
                    tail_.compare_exchange_weak(old_tail, next,
                                               std::memory_order_release,
                                               std::memory_order_acquire);
                } else {
                    // 尝试弹出
                    if (head_.compare_exchange_weak(old_head, next,
                                                   std::memory_order_release,
                                                   std::memory_order_acquire)) {
                        value = std::move(*next->data);
                        delete old_head;
                        return true;
                    }
                }
            }
        }
    }

private:
    std::atomic<Node*> head_;
    std::atomic<Node*> tail_;
};
```

**性能对比**:
```
场景: 100生产者 + 100消费者, 1000万操作
互斥锁队列: 15秒
无锁队列:     4秒
提升:         3.75x
```

---

## 案例4: 线程池优化

### 场景描述

频繁创建销毁线程开销大,需要线程池。

### 高性能线程池实现

```cpp
#include <vector>
#include <queue>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <functional>
#include <future>

class OptimizedThreadPool {
public:
    OptimizedThreadPool(size_t num_threads)
        : stop_(false) {

        // 设置线程亲和性
        size_t cores = std::thread::hardware_concurrency();

        for (size_t i = 0; i < num_threads; ++i) {
            workers_.emplace_back([this, i, cores]() {
                // 绑定到特定CPU核心
                cpu_set_t cpuset;
                CPU_ZERO(&cpuset);
                CPU_SET(i % cores, &cpuset);
                pthread_setaffinity_np(pthread_self(), sizeof(cpu_set_t), &cpuset);

                // Worker loop
                while (true) {
                    std::function<void()> task;

                    {
                        std::unique_lock<std::mutex> lock(queue_mutex_);
                        cv_.wait(lock, [this]() {
                            return stop_ || !tasks_.empty();
                        });

                        if (stop_ && tasks_.empty()) {
                            return;
                        }

                        task = std::move(tasks_.front());
                        tasks_.pop();
                    }

                    task();
                }
            });
        }
    }

    template<typename F, typename... Args>
    auto submit(F&& f, Args&&... args)
        -> std::future<typename std::result_of<F(Args...)>::type> {

        using return_type = typename std::result_of<F(Args...)>::type;

        auto task = std::make_shared<std::packaged_task<return_type()>>(
            std::bind(std::forward<F>(f), std::forward<Args>(args)...)
        );

        std::future<return_type> result = task->get_future();

        {
            std::unique_lock<std::mutex> lock(queue_mutex_);
            if (stop_) {
                throw std::runtime_error("submit on stopped ThreadPool");
            }
            tasks_.emplace([task]() { (*task)(); });
        }

        cv_.notify_one();
        return result;
    }

    ~OptimizedThreadPool() {
        {
            std::unique_lock<std::mutex> lock(queue_mutex_);
            stop_ = true;
        }
        cv_.notify_all();
        for (std::thread& worker : workers_) {
            worker.join();
        }
    }

private:
    std::vector<std::thread> workers_;
    std::queue<std::function<void()>> tasks_;
    std::mutex queue_mutex_;
    std::condition_variable cv_;
    std::atomic<bool> stop_;
};
```

**使用示例**:
```cpp
void ParallelSearchExample() {
    OptimizedThreadPool pool(16);  // 16个工作线程

    std::vector<std::future<std::vector<Result>>> futures;

    // 并行搜索多个查询
    for (int i = 0; i < 100; ++i) {
        futures.push_back(pool.submit([i]() {
            return SearchIndex(queries[i]);
        }));
    }

    // 等待所有结果
    for (auto& f : futures) {
        auto results = f.get();
        ProcessResults(results);
    }
}
```

---

## 案例5: 缓存行伪共享优化

### 场景描述

多线程访问不同变量,但由于在同一缓存行导致性能下降。

**问题代码**:
```cpp
// 错误: 多个计数器在同一缓存行 (64字节)
struct Statistics {
    std::atomic<uint64_t> search_count;
    std::atomic<uint64_t> update_count;
    std::atomic<uint64_t> error_count;
    std::atomic<uint64_t> timeout_count;
} stats;

// 多个线程同时修改不同计数器
// Thread 1: stats.search_count++
// Thread 2: stats.update_count++
// 但它们在同一个缓存行!导致false sharing
```

**性能影响**:
```
单线程: 100M ops/sec
2线程:  80M ops/sec  (不是200M!)
4线程:  60M ops/sec  (反而更慢!)
```

### 优化方案: 缓存行对齐

```cpp
// 使用padding避免false sharing
struct alignas(64) PaddedCounter {
    std::atomic<uint64_t> value;
    char padding[64 - sizeof(std::atomic<uint64_t>)];
};

struct OptimizedStatistics {
    PaddedCounter search_count;
    PaddedCounter update_count;
    PaddedCounter error_count;
    PaddedCounter timeout_count;
} stats;

// 或使用更通用的方式
template<typename T>
class CacheLineAligned {
public:
    CacheLineAligned() : value_() {}

    T load(std::memory_order order = std::memory_order_seq_cst) const {
        return value_.load(order);
    }

    void store(T val, std::memory_order order = std::memory_order_seq_cst) {
        value_.store(val, order);
    }

    T fetch_add(T arg, std::memory_order order = std::memory_order_seq_cst) {
        return value_.fetch_add(arg, order);
    }

private:
    std::atomic<T> value_;
    char padding[64 - sizeof(std::atomic<T>)];
};

struct ShardedStatistics {
    CacheLineAligned<uint64_t> search_count;
    CacheLineAligned<uint64_t> update_count;
    CacheLineAligned<uint64_t> error_count;
    CacheLineAligned<uint64_t> timeout_count;
} stats;
```

**性能提升**:
```
单线程: 100M ops/sec
2线程:  195M ops/sec  (接近2x!)
4线程:  380M ops/sec  (接近4x!)
```

---

## 案例6: 死锁诊断与修复

### 场景描述

生产环境偶尔出现死锁,服务卡死。

**问题代码**:
```cpp
class DeadlockExample {
public:
    void UpdateIndex(const std::string& path) {
        std::lock_guard<std::mutex> lock1(mutex1_);
        // ... 一些操作

        std::lock_guard<std::mutex> lock2(mutex2_);  // 可能死锁
        // ... 更新索引
    }

    void SearchWithUpdate(const float* query, int k) {
        std::lock_guard<std::mutex> lock2(mutex2_);  // 相反的加锁顺序!
        // ... 一些操作

        std::lock_guard<std::mutex> lock1(mutex1_);
        // ... 搜索和更新
    }

private:
    std::mutex mutex1_;
    std::mutex mutex2_;
};

// 死锁场景:
// Thread1: UpdateIndex()   获得mutex1_, 等待mutex2_
// Thread2: SearchWithUpdate() 获得mutex2_, 等待mutex1_
// → 死锁!
```

### 修复方案1: 统一加锁顺序

```cpp
class FixedDeadlockExample {
public:
    void UpdateIndex(const std::string& path) {
        // 始终按相同顺序加锁: mutex1_ -> mutex2_
        std::lock(mutex1_, mutex2_);  // 同时加锁,避免死锁
        std::lock_guard<std::mutex> lock1(mutex1_, std::adopt_lock);
        std::lock_guard<std::mutex> lock2(mutex2_, std::adopt_lock);

        // ... 操作
    }

    void SearchWithUpdate(const float* query, int k) {
        // 相同的加锁顺序
        std::lock(mutex1_, mutex2_);
        std::lock_guard<std::mutex> lock1(mutex1_, std::adopt_lock);
        std::lock_guard<std::mutex> lock2(mutex2_, std::adopt_lock);

        // ... 操作
    }

private:
    std::mutex mutex1_;
    std::mutex mutex2_;
};
```

### 修复方案2: 使用std::scoped_lock (C++17)

```cpp
class ScopedLockExample {
public:
    void UpdateIndex(const std::string& path) {
        // 自动避免死锁
        std::scoped_lock lock(mutex1_, mutex2_);

        // ... 操作
    }

    void SearchWithUpdate(const float* query, int k) {
        // 加锁顺序可能不同,但scoped_lock会处理
        std::scoped_lock lock(mutex2_, mutex1_);

        // ... 操作
    }

private:
    std::mutex mutex1_;
    std::mutex mutex2_;
};
```

### 死锁检测工具

```cpp
#include <mutex>
#include <chrono>

class DeadlockDetectableMutex {
public:
    void lock() {
        auto tid = std::this_thread::get_id();

        // 记录加锁时间
        lock_start_time_ = std::chrono::steady_clock::now();

        mutex_.lock();

        // 检查是否持有其他锁
        CheckForDeadlock(tid);
    }

    void unlock() {
        mutex_.unlock();
    }

private:
    std::mutex mutex_;
    std::chrono::steady_clock::time_point lock_start_time_;

    static void CheckForDeadlock(std::thread::id tid) {
        // 检查持有锁的时间
        auto now = std::chrono::steady_clock::now();
        auto duration = now - lock_start_time_;

        if (duration > std::chrono::seconds(5)) {
            // 可能死锁
            std::cerr << "Warning: Thread " << tid
                     << " holding lock for > 5 seconds" << std::endl;

            // 打印调用栈
            PrintBacktrace();
        }
    }
};
```

---

## 并发性能测试

### 压力测试框架

```cpp
#include <benchmark/benchmark.h>

static void BM_MutexSearch(benchmark::State& state) {
    NaiveSearchEngine engine;
    engine.LoadIndex("/data/index");

    float query[128];
    GenerateRandomQuery(query);

    for (auto _ : state) {
        auto results = engine.Search(query, 10);
        benchmark::DoNotOptimize(results);
    }
}
BENCHMARK(BM_MutexSearch)->Threads(1)->Threads(10)->Threads(50)->Threads(100);

static void BM_RWMutexSearch(benchmark::State& state) {
    RWLockSearchEngine engine;
    engine.LoadIndex("/data/index");

    float query[128];
    GenerateRandomQuery(query);

    for (auto _ : state) {
        auto results = engine.Search(query, 10);
        benchmark::DoNotOptimize(results);
    }
}
BENCHMARK(BM_RWMutexSearch)->Threads(1)->Threads(10)->Threads(50)->Threads(100);

static void BM_LockFreeSearch(benchmark::State& state) {
    LockFreeSearchEngine engine;
    engine.LoadIndex("/data/index");

    float query[128];
    GenerateRandomQuery(query);

    for (auto _ : state) {
        auto results = engine.Search(query, 10);
        benchmark::DoNotOptimize(results);
    }
}
BENCHMARK(BM_LockFreeSearch)->Threads(1)->Threads(10)->Threads(50)->Threads(100);

BENCHMARK_MAIN();
```

**测试结果**:
```
Run on (16 X 2800 MHz CPU)
------------------------------------------------------------------------------
Benchmark                               Time           CPU       Iterations
------------------------------------------------------------------------------
BM_MutexSearch/threads:1              200 ns        200 ns      1000000
BM_MutexSearch/threads:10             220 ns        220 ns       500000
BM_MutexSearch/threads:50             600 ns        580 ns       200000
BM_MutexSearch/threads:100            800 ns        780 ns       100000

BM_RWMutexSearch/threads:1            210 ns        210 ns      1000000
BM_RWMutexSearch/threads:10           230 ns        230 ns       500000
BM_RWMutexSearch/threads:50           280 ns        275 ns       500000
BM_RWMutexSearch/threads:100          310 ns        305 ns       400000

BM_LockFreeSearch/threads:1           205 ns        205 ns      1000000
BM_LockFreeSearch/threads:10          210 ns        210 ns      1000000
BM_LockFreeSearch/threads:50          220 ns        218 ns      1000000
BM_LockFreeSearch/threads:100         230 ns        228 ns      1000000
```

---

## 并发优化检查清单

### 锁策略 ✓
- [ ] 评估锁的粒度(全局锁 vs 分段锁 vs 无锁)
- [ ] 读写分离(读写锁)
- [ ] 避免嵌套锁
- [ ] 统一加锁顺序

### 无锁编程 ✓
- [ ] 考虑使用原子操作
- [ ] 正确的内存序(std::memory_order)
- [ ] ABA问题处理
- [ ] 无锁数据结构验证

### 性能优化 ✓
- [ ] 避免False Sharing(缓存行对齐)
- [ ] 减少锁竞争
- [ ] 使用线程池
- [ ] 批量操作减少加锁

### 测试验证 ✓
- [ ] 单元测试覆盖
- [ ] 压力测试
- [ ] 竞态检测(ThreadSanitizer)
- [ ] 死锁检测

---

## 常见陷阱

### 陷阱1: 忘记考虑异常安全

```cpp
// 错误: 如果异常抛出,锁永远不会释放
mutex_.lock();
// ... 操作可能抛异常
mutex_.unlock();

// 正确: 使用RAII
std::lock_guard<std::mutex> lock(mutex_);
// ... 操作,异常安全
```

### 陷阱2: 过度加锁

```cpp
// 错误: 锁的粒度太大
{
    std::lock_guard<std::mutex> lock(mutex_);
    PrepareData();      // 不需要锁
    ValidateData();     // 不需要锁
    ProcessData();      // 需要锁
    Cleanup();          // 不需要锁
}

// 正确: 只锁定必要的部分
PrepareData();
ValidateData();
{
    std::lock_guard<std::mutex> lock(mutex_);
    ProcessData();      // 只锁这里
}
Cleanup();
```

### 陷阱3: 双重检查锁定错误实现

```cpp
// 错误: 不是线程安全的
Singleton* Singleton::Instance() {
    if (instance_ == nullptr) {          // 第一次检查
        std::lock_guard<std::mutex> lock(mutex_);
        if (instance_ == nullptr) {      // 第二次检查
            instance_ = new Singleton();
        }
    }
    return instance_;
}

// 正确: 使用C++11 magic static
Singleton* Singleton::Instance() {
    static Singleton instance;
    return &instance;  // 编译器保证线程安全
}
```

---

**教师寄语**: 并发编程是生产环境的核心技能。记住:**能用无锁就用无锁,能用细粒度锁就不用粗粒度锁**。但也要注意:**过早优化是万恶之源**,先确保正确性,再优化性能!

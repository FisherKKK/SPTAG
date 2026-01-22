# 并发控制与锁优化 - 高性能多线程编程

## 课程目标

通过本课程，你将：
1. 深入理解各种锁机制的性能特性
2. 掌握无锁编程技术
3. 学习SPTAG中的并发控制实现
4. 实战：构建高并发系统

## 一、锁的基础原理

### 1.1 CAS (Compare-And-Swap)

**原子操作的基础**：

```cpp
// CAS操作原理
bool CompareAndSwap(int* ptr, int expected, int new_value) {
    // 原子地执行:
    // if (*ptr == expected) {
    //     *ptr = new_value;
    //     return true;
    // }
    // return false;

    // 实际上由硬件指令实现
    // x86: LOCK CMPXCHG
    // ARM: LDREX/STREX
}

// C++中的CAS
std::atomic<int> value{0};

// 预期值为0，设置为新值42
int expected = 0;
bool success = value.compare_exchange_strong(expected, 42);
// success == true: value被设置为42
// success == false: expected被更新为实际值
```

**自旋锁实现**：

```cpp
class SpinLock {
private:
    std::atomic_flag m_flag = ATOMIC_FLAG_INIT;

public:
    void lock() {
        // 自旋等待
        while (m_flag.test_and_set(std::memory_order_acquire)) {
            // 可以添加pause指令降低功耗
            _mm_pause();  // x86
            // 或使用yield
            std::this_thread::yield();
        }
    }

    void unlock() {
        m_flag.clear(std::memory_order_release);
    }
};

// 使用
SpinLock spin_lock;

spin_lock.lock();
// 临界区
spin_lock.unlock();
```

### 1.2 互斥锁性能分析

**不同类型锁的性能对比**：

```cpp
#include <mutex>
#include <shared_mutex>
#include <benchmark/benchmark.h>

// 1. std::mutex (普通互斥锁)
std::mutex g_mutex;

void BenchmarkStdMutex(benchmark::State& state) {
    for (auto _ : state) {
        std::lock_guard<std::mutex> lock(g_mutex);
        // 临界区操作
        benchmark::DoNotOptimize(g_counter++);
    }
}

// 2. std::shared_mutex (读写锁)
std::shared_mutex g_shared_mutex;

void BenchmarkSharedMutex_Read(benchmark::State& state) {
    for (auto _ : state) {
        std::shared_lock<std::shared_mutex> lock(g_shared_mutex);
        // 读操作
        benchmark::DoNotOptimize(g_counter);
    }
}

void BenchmarkSharedMutex_Write(benchmark::State& state) {
    for (auto _ : state) {
        std::unique_lock<std::shared_mutex> lock(g_shared_mutex);
        // 写操作
        benchmark::DoNotOptimize(g_counter++);
    }
}

// 3. SpinLock (自旋锁)
SpinLock g_spin_lock;

void BenchmarkSpinLock(benchmark::State& state) {
    for (auto _ : state) {
        std::lock_guard<SpinLock> lock(g_spin_lock);
        benchmark::DoNotOptimize(g_counter++);
    }
}

BENCHMARK(BenchmarkStdMutex);
BENCHMARK(BenchmarkSharedMutex_Read);
BENCHMARK(BenchmarkSharedMutex_Write);
BENCHMARK(BenchmarkSpinLock);
BENCHMARK(BenchmarkStdMutex)->ThreadRange(1, 16);
BENCHMARK(BenchmarkSpinLock)->ThreadRange(1, 16);

// 预期结果:
// 单线程:
// - SpinLock: ~5 ns/op (最快)
// - std::mutex: ~25 ns/op
// - shared_mutex(read): ~20 ns/op
//
// 多线程 (16线程):
// - std::mutex: ~200 ns/op (有锁竞争)
// - SpinLock: ~5000 ns/op (严重竞争，浪费CPU)
// - shared_mutex(read): ~30 ns/op (多个读者可以并发)
```

## 二、SPTAG中的并发控制

### 2.1 Sharded Lock（分片锁）

**代码位置**: `AnnService/inc/Core/Common/Concurrency.h` (推断)

```cpp
namespace SPTAG {
    namespace COMMON {
        // 分片锁：减少锁竞争
        template<typename Key, typename Value, int NumShards = 16>
        class ShardedMap {
        private:
            struct Shard {
                std::unordered_map<Key, Value> map;
                std::mutex mutex;

                Value Get(const Key& key) {
                    std::lock_guard<std::mutex> lock(mutex);
                    auto it = map.find(key);
                    if (it != map.end()) {
                        return it->second;
                    }
                    return Value{};
                }

                void Set(const Key& key, const Value& value) {
                    std::lock_guard<std::mutex> lock(mutex);
                    map[key] = value;
                }
            };

            std::array<Shard, NumShards> m_shards;

            // 根据key计算shard
            int GetShard(const Key& key) {
                return std::hash<Key>{}(key) % NumShards;
            }

        public:
            Value Get(const Key& key) {
                int shard_id = GetShard(key);
                return m_shards[shard_id].Get(key);
            }

            void Set(const Key& key, const Value& value) {
                int shard_id = GetShard(key);
                m_shards[shard_id].Set(key, value);
            }

            // 性能分析:
            // - 单个大锁: 线程数增加时，性能线性下降
            // - 16个分片锁: 竞争减少到1/16，接近线性扩展
        };
    }
}
```

**性能对比**：

```cpp
void BenchmarkLockContention() {
    const int num_threads = 16;
    const int num_ops = 1000000;

    // 测试1: 单个大锁
    {
        std::unordered_map<int, int> map;
        std::mutex mutex;

        auto start = std::chrono::high_resolution_clock::now();

        std::vector<std::thread> threads;
        for (int t = 0; t < num_threads; t++) {
            threads.emplace_back([&]() {
                for (int i = 0; i < num_ops; i++) {
                    std::lock_guard<std::mutex> lock(mutex);
                    map[rand() % 10000] = i;
                }
            });
        }

        for (auto& t : threads) t.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "Single Lock: " << duration << " ms\n";
        // 预期: ~5000 ms (严重竞争)
    }

    // 测试2: 分片锁
    {
        ShardedMap<int, int, 16> sharded_map;

        auto start = std::chrono::high_resolution_clock::now();

        std::vector<std::thread> threads;
        for (int t = 0; t < num_threads; t++) {
            threads.emplace_back([&]() {
                for (int i = 0; i < num_ops; i++) {
                    sharded_map.Set(rand() % 10000, i);
                }
            });
        }

        for (auto& t : threads) t.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "Sharded Lock: " << duration << " ms\n";
        // 预期: ~500 ms (接近10x提升)
    }
}
```

### 2.2 读写分离锁

**SPTAG中的LRU缓存实现**：

```cpp
namespace SPTAG {
    namespace COMMON {
        // 读写分离的LRU缓存
        template<typename Key, typename Value>
        class ThreadSafeLRU {
        private:
            struct Entry {
                Key key;
                Value value;
                std::list<Key>::iterator lru_it;
            };

            std::list<Key> m_lru_list;
            std::unordered_map<Key, Entry> m_cache;

            // 使用shared_mutex实现读写锁
            mutable std::shared_mutex m_mutex;
            size_t m_capacity;

        public:
            ThreadSafeLRU(size_t capacity) : m_capacity(capacity) {}

            // 读操作：使用shared_lock（多个读者可并发）
            std::optional<Value> Get(const Key& key) const {
                std::shared_lock<std::shared_mutex> lock(m_mutex);

                auto it = m_cache.find(key);
                if (it == m_cache.end()) {
                    return std::nullopt;
                }

                // 更新LRU顺序
                // 注意: shared_lock无法修改，需要upgrade或unique_lock
                return it->second.value;
            }

            // 写操作：使用unique_lock（独占访问）
            void Put(const Key& key, const Value& value) {
                std::unique_lock<std::shared_mutex> lock(m_mutex);

                auto it = m_cache.find(key);
                if (it != m_cache.end()) {
                    // 更新现有条目
                    it->second.value = value;
                    m_lru_list.splice(m_lru_list.begin(), m_lru_list,
                                     it->second.lru_it);
                } else {
                    // 新条目：检查容量
                    if (m_lru_list.size() >= m_capacity) {
                        // 淘汰最久未使用的
                        Key old_key = m_lru_list.back();
                        m_lru_list.pop_back();
                        m_cache.erase(old_key);
                    }

                    // 添加新条目
                    m_lru_list.push_front(key);
                    m_cache[key] = {key, value, m_lru_list.begin()};
                }
            }

            // 性能优势:
            // - 多个读操作可以并发执行
            // - 只有写操作需要独占锁
            // - 适合读多写少的场景（如缓存）
        };
    }
}
```

### 2.3 无锁数据结构

**无锁队列实现**：

```cpp
template<typename T>
class LockFreeQueue {
private:
    struct Node {
        T data;
        std::atomic<Node*> next;

        Node(const T& value) : data(value), next(nullptr) {}
    };

    std::atomic<Node*> m_head;
    std::atomic<Node*> m_tail;

public:
    LockFreeQueue() {
        Node* dummy = new Node(T{});
        m_head.store(dummy, std::memory_order_relaxed);
        m_tail.store(dummy, std::memory_order_relaxed);
    }

    void Enqueue(const T& value) {
        Node* new_node = new Node(value);

        while (true) {
            Node* last = m_tail.load(std::memory_order_acquire);
            Node* next = last->next.load(std::memory_order_acquire);

            if (last == m_tail.load(std::memory_order_acquire)) {
                if (next == nullptr) {
                    // 尝试链接新节点
                    if (last->next.compare_exchange_weak(
                            next, new_node,
                            std::memory_order_release,
                            std::memory_order_relaxed)) {
                        // 成功链接，更新tail
                        m_tail.compare_exchange_weak(
                            last, new_node,
                            std::memory_order_release,
                            std::memory_order_relaxed);
                        break;
                    }
                } else {
                    // 帮助推进tail
                    m_tail.compare_exchange_weak(
                        last, next,
                        std::memory_order_release,
                        std::memory_order_relaxed);
                }
            }
        }
    }

    std::optional<T> Dequeue() {
        while (true) {
            Node* first = m_head.load(std::memory_order_acquire);
            Node* last = m_tail.load(std::memory_order_acquire);
            Node* next = first->next.load(std::memory_order_acquire);

            if (first == m_head.load(std::memory_order_acquire)) {
                if (first == last) {
                    if (next == nullptr) {
                        return std::nullopt;  // 队列为空
                    }
                    // 帮助推进tail
                    m_tail.compare_exchange_weak(
                        last, next,
                        std::memory_order_release,
                        std::memory_order_relaxed);
                } else {
                    T value = next->data;

                    // 尝试推进head
                    if (m_head.compare_exchange_weak(
                            first, next,
                            std::memory_order_release,
                            std::memory_order_relaxed)) {
                        // 成功出队，释放旧节点
                        delete first;
                        return value;
                    }
                }
            }
        }
    }

    // 无锁队列的优势:
    // - 无锁竞争
    // - 高并发下性能更好
    // - 但实现复杂，容易出错
};
```

## 三、锁优化技巧

### 3.1 减小临界区

**错误示例**：

```cpp
class BadExample {
private:
    std::mutex m_mutex;
    std::vector<int> m_data;

public:
    void ProcessData() {
        std::lock_guard<std::mutex> lock(m_mutex);

        // 临界区太大！包含大量计算
        for (int& value : m_data) {
            // 复杂计算 (不共享数据，不需要锁)
            value = std::sqrt(value * value + 1);
        }
    }
};
```

**优化后**：

```cpp
class GoodExample {
private:
    std::mutex m_mutex;
    std::vector<int> m_data;

public:
    void ProcessData() {
        // 1. 复制数据 (临界区小)
        std::vector<int> local_copy;
        {
            std::lock_guard<std::mutex> lock(m_mutex);
            local_copy = m_data;
        }
        // 锁释放

        // 2. 处理数据 (无锁)
        for (int& value : local_copy) {
            value = std::sqrt(value * value + 1);
        }

        // 3. 写回 (临界区小)
        {
            std::lock_guard<std::mutex> lock(m_mutex);
            m_data = std::move(local_copy);
        }
    }

    // 或者使用读写锁
    void ProcessData_Read() {
        std::shared_lock<std::shared_mutex> lock(m_mutex);

        // 读操作不需要独占锁
        for (const int& value : m_data) {
            int result = std::sqrt(value * value + 1);
        }
    }
};
```

### 3.2 锁分离技术

**分段锁示例**：

```cpp
// 并发计数器：使用多个计数器减少竞争
class ShardedCounter {
private:
    static const int NUM_SHARDS = 16;

    struct Shard {
        std::atomic<uint64_t> count{0};
        char padding[64 - sizeof(std::atomic<uint64_t>)];  // 避免false sharing
    };

    std::array<Shard, NUM_SHARDS> m_shards;

    int GetShard() {
        // 使用线程本地存储
        thread_local int shard_id = rand() % NUM_SHARDS;
        return shard_id;
    }

public:
    void Increment() {
        int shard_id = GetShard();
        m_shards[shard_id].count.fetch_add(1, std::memory_order_relaxed);
    }

    uint64_t GetTotal() const {
        uint64_t total = 0;
        for (const auto& shard : m_shards) {
            total += shard.count.load(std::memory_order_relaxed);
        }
        return total;
    }

    // 性能: 16个线程并发递增几乎无竞争
};

// 对比: 单个原子计数器
std::atomic<uint64_t> g_single_counter{0};

void BenchmarkCounters() {
    const int num_threads = 16;
    const int num_increments = 10000000;

    // 测试1: 单个计数器
    {
        auto start = std::chrono::high_resolution_clock::now();

        std::vector<std::thread> threads;
        for (int t = 0; t < num_threads; t++) {
            threads.emplace_back([&]() {
                for (int i = 0; i < num_increments; i++) {
                    g_single_counter.fetch_add(1, std::memory_order_relaxed);
                }
            });
        }

        for (auto& t : threads) t.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "Single Counter: " << duration << " ms\n";
        // 预期: ~3000 ms (严重竞争)
    }

    // 测试2: 分片计数器
    {
        ShardedCounter counter;

        auto start = std::chrono::high_resolution_clock::now();

        std::vector<std::thread> threads;
        for (int t = 0; t < num_threads; t++) {
            threads.emplace_back([&]() {
                for (int i = 0; i < num_increments; i++) {
                    counter.Increment();
                }
            });
        }

        for (auto& t : threads) t.join();

        auto end = std::chrono::high_resolution_clock::now();
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            end - start).count();

        std::cout << "Sharded Counter: " << duration << " ms\n";
        std::cout << "Total: " << counter.GetTotal() << "\n";
        // 预期: ~500 ms (6x提升)
    }
}
```

### 3.3 读写锁的应用

**SPTAG中的图索引**：

```cpp
namespace SPTAG {
    namespace COMMON {
        // 图索引节点
        class GraphNode {
        private:
            std::vector<int> m_neighbors;  // 邻居列表
            mutable std::shared_mutex m_mutex;

        public:
            // 搜索时只读（多个线程可并发）
            std::vector<int> GetNeighbors() const {
                std::shared_lock<std::shared_mutex> lock(m_mutex);
                return m_neighbors;
            }

            // 插入时需要写锁
            void AddNeighbor(int neighbor_id) {
                std::unique_lock<std::shared_mutex> lock(m_mutex);
                m_neighbors.push_back(neighbor_id);
            }

            // 性能: 搜索时多线程可并发读
        };

        // 整个图
        class GraphIndex {
        private:
            std::vector<std::unique_ptr<GraphNode>> m_nodes;

        public:
            // 搜索：并发读多个节点
            std::vector<int> Search(int start_node, int num_iterations) {
                std::vector<int> visited;

                int current = start_node;
                for (int i = 0; i < num_iterations; i++) {
                    // 获取邻居（并发读）
                    auto neighbors = m_nodes[current]->GetNeighbors();

                    // 选择下一个节点
                    if (!neighbors.empty()) {
                        current = neighbors[rand() % neighbors.size()];
                        visited.push_back(current);
                    }
                }

                return visited;
            }

            // 构建索引：需要独占访问
            void BuildIndex(const std::vector<float*>& vectors) {
                // 构建时通常不需要并发控制
                // 或者使用写锁保护整个图
                for (size_t i = 0; i < vectors.size(); i++) {
                    InsertNode(vectors[i], i);
                }
            }

        private:
            void InsertNode(float* vector, int node_id) {
                // 查找最近邻并连接
                // ...
            }
        };
    }
}
```

## 四、线程池设计

### 4.1 SPTAG中的线程池

**代码位置**: `AnnService/inc/Core/ThreadPool.h` (推断)

```cpp
namespace SPTAG {
    namespace COMMON {
        class ThreadPool {
        private:
            std::vector<std::thread> m_workers;
            std::queue<std::function<void()>> m_tasks;

            std::mutex m_queue_mutex;
            std::condition_variable m_condition;

            std::atomic<bool> m_stop{false};

        public:
            ThreadPool(size_t num_threads) {
                for (size_t i = 0; i < num_threads; i++) {
                    m_workers.emplace_back([this] {
                        while (true) {
                            std::function<void()> task;

                            {
                                std::unique_lock<std::mutex> lock(m_queue_mutex);

                                // 等待任务或停止信号
                                m_condition.wait(lock, [this] {
                                    return m_stop || !m_tasks.empty();
                                });

                                if (m_stop && m_tasks.empty()) {
                                    return;
                                }

                                task = std::move(m_tasks.front());
                                m_tasks.pop();
                            }

                            // 执行任务（锁外执行）
                            task();
                        }
                    });
                }
            }

            template<typename F>
            auto Enqueue(F&& f) -> std::future<typename std::result_of<F()>::type> {
                using ReturnType = typename std::result_of<F()>::type;

                auto task = std::make_shared<std::packaged_task<ReturnType()>>(
                    std::forward<F>(f)
                );

                std::future<ReturnType> result = task->get_future();

                {
                    std::unique_lock<std::mutex> lock(m_queue_mutex);
                    m_tasks.emplace([task]() { (*task)(); });
                }

                m_condition.notify_one();
                return result;
            }

            ~ThreadPool() {
                m_stop = true;
                m_condition.notify_all();

                for (std::thread& worker : m_workers) {
                    worker.join();
                }
            }
        };
    }
}
```

### 4.2 工作窃取线程池

```cpp
#include <deque>

class WorkStealingThreadPool {
private:
    struct Worker {
        std::deque<std::function<void()>> local_queue;
        std::thread thread;
        size_t id;
    };

    std::vector<Worker> m_workers;
    std::vector<std::unique_ptr<std::mutex>> m_mutexes;

    std::atomic<size_t> m_next_worker{0};

public:
    WorkStealingThreadPool(size_t num_threads)
        : m_workers(num_threads) {

        for (size_t i = 0; i < num_threads; i++) {
            m_mutexes.emplace_back(std::make_unique<std::mutex>());

            m_workers[i].id = i;
            m_workers[i].thread = std::thread([this, i]() {
                WorkerLoop(i);
            });
        }
    }

    void Enqueue(std::function<void()> task) {
        // 轮询分配给worker
        size_t worker_id = m_next_worker.fetch_add(1, std::memory_order_relaxed)
                          % m_workers.size();

        {
            std::lock_guard<std::mutex> lock(*m_mutexes[worker_id]);
            m_workers[worker_id].local_queue.push_back(task);
        }
    }

private:
    void WorkerLoop(size_t worker_id) {
        while (true) {
            std::function<void()> task;

            // 1. 尝试从本地队列取任务
            {
                std::lock_guard<std::mutex> lock(*m_mutexes[worker_id]);

                if (!m_workers[worker_id].local_queue.empty()) {
                    task = m_workers[worker_id].local_queue.front();
                    m_workers[worker_id].local_queue.pop_front();
                }
            }

            // 2. 如果本地队列为空，尝试从其他worker窃取
            if (!task) {
                for (size_t i = 0; i < m_workers.size(); i++) {
                    if (i == worker_id) continue;

                    std::lock_guard<std::mutex> lock(*m_mutexes[i]);

                    if (!m_workers[i].local_queue.empty()) {
                        // 从尾部窃取（LIFO，减少竞争）
                        task = m_workers[i].local_queue.back();
                        m_workers[i].local_queue.pop_back();
                        break;
                    }
                }
            }

            // 3. 执行任务
            if (task) {
                task();
            } else {
                // 没有任务，短暂休眠
                std::this_thread::yield();
            }
        }
    }

    // 工作窃取的优势:
    // - 减少锁竞争（本地队列无锁）
    // - 负载均衡（窃取机制）
    // - 更好的缓存局部性
};
```

## 五、性能分析

### 5.1 锁竞争分析

**使用perf分析锁竞争**：

```bash
# 记录锁竞争事件
perf record -e lock:lock_acquire -e lock:lock_release -e lock:contention \
    -a --call-graph dwarf ./SPTAGService

# 查看报告
perf report

# 查看特定函数的锁竞争
perf annotate -s lock:contention

# 重点关注:
# - lock:contention: 锁竞争次数
# - lock_acquire: 获取锁的次数
# - 竞争率 = contention / acquire
```

### 5.2 火焰图分析

**生成锁竞争火焰图**：

```bash
# 1. 收据数据
perf record -e lock:contention -a -g -- sleep 60

# 2. 生成火焰图
perf script | FlameGraph/stackcollapse-perf.pl | \
    FlameGraph/flamegraph.pl --color=red --title="Lock Contention" \
    > lock_contention.svg

# 3. 查看火焰图
# 宽度 = 锁竞争时间
# 颜色 = 热度（红色表示竞争严重）
```

## 六、实战练习

### 练习1: 实现无锁栈

```cpp
template<typename T>
class LockFreeStack {
private:
    struct Node {
        T data;
        Node* next;
    };

    std::atomic<Node*> m_head;

public:
    void Push(const T& value) {
        // TODO: 使用CAS实现无锁push
    }

    std::optional<T> Pop() {
        // TODO: 使用CAS实现无锁pop
    }
};
```

### 练习2: 优化读写锁

```cpp
// 实现一个优先读的读写锁
class ReaderPrefRWLock {
    // TODO: 实现
    // - 读者优先
    // - 避免写者饥饿
};
```

### 练习3: 并发基准测试

```cpp
void BenchmarkConcurrentStructures() {
    // 对比:
    // 1. std::mutex + std::map
    // 2. std::shared_mutex + std::map
    // 3. ShardedMap
    // 4. LockFreeQueue

    // 测试场景:
    // - 读多写少 (90% read, 10% write)
    // - 写多读少 (10% read, 90% write)
    // - 均衡读写 (50% read, 50% write)
}
```

## 七、总结

### 关键要点

1. **CAS**是无锁编程的基础
2. **分片锁**减少竞争
3. **读写锁**适合读多写少
4. **无锁数据结构**高并发性能好
5. **工作窃取**提升线程池效率

### 并发控制选择指南

```markdown
## 锁策略选择

用途: 读多写少?
是 → 使用读写锁 (shared_mutex)
否 →
用途: 高并发且操作简单?
是 → 考虑无锁数据结构
否 →
用途: 可以分片?
是 → 使用分片锁
否 → 使用普通互斥锁
```

### 扩展资源

- [C++ Concurrency in Action](https://www.manning.com/books/c-plus-plus-concurrency-in-action-second-edition)
- [Lock-Free Programming](https://preshing.com/20120612/an-introduction-to-lock-free-programming/)
- [Intel Threading Building Blocks](https://www.threadingbuildingblocks.org/)

---

**课程提醒**: 并发控制是高性能系统的核心，选择正确的并发策略可以将性能提升数倍。理解锁的本质和代价，才能设计出真正的高并发系统。

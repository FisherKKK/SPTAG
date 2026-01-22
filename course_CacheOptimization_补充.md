# 缓存系统优化 - 从LRU到多级缓存

## 课程目标

通过本课程，你将：
1. 深入理解缓存替换策略
2. 掌握多级缓存设计
3. 学习SPTAG中的缓存实现
4. 实战：构建高性能缓存系统

## 一、缓存替换策略

### 1.1 LRU (Least Recently Used)

**经典LRU实现**：

```cpp
#include <list>
#include <unordered_map>

template<typename Key, typename Value>
class LRUCache {
private:
    struct Node {
        Key key;
        Value value;
    };

    std::list<Node> m_cache_list;  // 维护访问顺序
    std::unordered_map<Key, typename std::list<Node>::iterator> m_cache_map;
    size_t m_capacity;

public:
    LRUCache(size_t capacity) : m_capacity(capacity) {}

    bool Get(const Key& key, Value* value) {
        auto it = m_cache_map.find(key);
        if (it == m_cache_map.end()) {
            return false;  // Cache miss
        }

        // Cache hit: 移动到链表头部 (最近使用)
        m_cache_list.splice(m_cache_list.begin(), m_cache_list, it->second);
        *value = it->second->value;
        return true;
    }

    void Put(const Key& key, const Value& value) {
        auto it = m_cache_map.find(key);

        if (it != m_cache_map.end()) {
            // Key已存在: 更新值并移到头部
            it->second->value = value;
            m_cache_list.splice(m_cache_list.begin(), m_cache_list, it->second);
        } else {
            // 新Key: 检查容量
            if (m_cache_list.size() >= m_capacity) {
                // 淘汰最久未使用的 (链表尾部)
                auto last = m_cache_list.back();
                m_cache_map.erase(last.key);
                m_cache_list.pop_back();
            }

            // 添加到头部
            m_cache_list.push_front({key, value});
            m_cache_map[key] = m_cache_list.begin();
        }
    }

    size_t Size() const {
        return m_cache_list.size();
    }
};
```

### 1.2 ARC (Adaptive Replacement Cache)

**ARC比LRU更智能**：

```cpp
// ARC结合了LRU和LFU的优点
// 动态调整这两种策略的比例

template<typename Key, typename Value>
class ARCCache {
private:
    // 4个列表
    std::list<Key> m_t1;  // 最近一次访问的Ghost entries
    std::list<Key> m_t2;  // 最近两次以上访问的entries
    std::list<Key> m_b1;  // 被淘汰的T1 entries (Ghost)
    std::list<Key> m_b2;  // 被淘汰的T2 entries (Ghost)

    std::unordered_map<Key, Value> m_t1_data;
    std::unordered_map<Key, Value> m_t2_data;

    size_t m_capacity;
    size_t m_p;  // T1的目标大小

public:
    bool Get(const Key& key, Value* value) {
        // 在T1中查找 (Ghost entries)
        auto it1 = m_t1_data.find(key);
        if (it1 != m_t1_data.end()) {
            // T1 hit: 移到T2
            *value = it1->second;
            m_t1_data.erase(it1);
            m_t1.remove(key);

            m_t2.push_front(key);
            m_t2_data[key] = *value;

            // 调整p值
            size_t delta = std::max(0L, (long)(m_b2.size() - m_b1.size()));
            m_p = std::min(m_capacity, m_p + std::max(delta, 1L));

            Replace(key);
            return true;
        }

        // 在T2中查找
        auto it2 = m_t2_data.find(key);
        if (it2 != m_t2_data.end()) {
            // T2 hit: 移到T2头部
            *value = it2->second;
            m_t2.remove(key);
            m_t2.push_front(key);
            return true;
        }

        // Cache miss
        return false;
    }

private:
    void Replace(const Key& key) {
        if (m_t1.size() > 0 &&
            ((m_t1.size() > m_p) ||
             (m_t1.size() == m_p && m_b2.find(key) != m_b2.end()))) {
            // 从T1淘汰
            Key old_key = m_t1.back();
            m_t1.pop_back();
            m_t1_data.erase(old_key);
            m_b1.push_front(old_key);
        } else {
            // 从T2淘汰
            Key old_key = m_t2.back();
            m_t2.pop_back();
            m_t2_data.erase(old_key);
            m_b2.push_front(old_key);
        }
    }
};
```

### 1.3 SPTAG中的LRU实现

**代码位置**: `AnnService/inc/Core/SPANN/FullCache.h` (推断)

```cpp
namespace SPTAG {
    namespace SPANN {
        // Posting List缓存
        class PostingListCache {
        private:
            struct CacheEntry {
                std::shared_ptr<void> m_data;    // Posting list数据
                size_t m_size;                    // 数据大小
                std::atomic<uint64_t> m_access_count;  // 访问计数
                std::chrono::system_clock::time_point m_last_access;

                // 缓存元数据
                int m_posting_id;
                bool m_dirty;                     // 是否需要写回
            };

            // Sharded LRU: 减少锁竞争
            static const int NUM_SHARDS = 16;

            struct CacheShard {
                std::list<int> m_lru_list;  // LRU链表
                std::unordered_map<int, typename std::list<int>::iterator>
                    m_lru_map;
                std::unordered_map<int, CacheEntry> m_entries;
                std::shared_mutex m_mutex;
                size_t m_capacity;

                CacheShard(size_t capacity) : m_capacity(capacity) {}

                bool Get(int posting_id, CacheEntry* entry) {
                    std::shared_lock<std::shared_mutex> lock(m_mutex);

                    auto it = m_entries.find(posting_id);
                    if (it == m_entries.end()) {
                        return false;
                    }

                    // 更新LRU状态
                    m_lru_list.splice(m_lru_list.begin(), m_lru_list,
                                     it->second.m_last_access);

                    *entry = it->second;
                    entry->m_access_count.fetch_add(1, std::memory_order_relaxed);

                    return true;
                }

                void Put(int posting_id, const CacheEntry& entry) {
                    std::unique_lock<std::shared_mutex> lock(m_mutex);

                    auto it = m_entries.find(posting_id);
                    if (it != m_entries.end()) {
                        // 更新现有条目
                        it->second = entry;
                        m_lru_list.splice(m_lru_list.begin(), m_lru_list,
                                         m_lru_map[posting_id]);
                    } else {
                        // 新条目: 检查容量
                        if (m_entries.size() >= m_capacity) {
                            Evict();
                        }

                        // 添加到缓存
                        m_lru_list.push_front(posting_id);
                        m_lru_map[posting_id] = m_lru_list.begin();
                        m_entries[posting_id] = entry;
                    }
                }

            private:
                void Evict() {
                    if (m_lru_list.empty()) return;

                    // 淘汰最久未使用的条目
                    int victim_id = m_lru_list.back();
                    m_lru_list.pop_back();
                    m_lru_map.erase(victim_id);

                    auto& entry = m_entries[victim_id];

                    // 如果dirty, 写回SSD
                    if (entry.m_dirty) {
                        WriteBackToSSD(victim_id, entry.m_data.get(), entry.m_size);
                    }

                    m_entries.erase(victim_id);
                }

                void WriteBackToSSD(int posting_id, void* data, size_t size) {
                    // 写回到SSD存储
                    // ExtraFileController::Write(posting_id, data, size);
                }
            };

            CacheShard m_shards[NUM_SHARDS];

        public:
            PostingListCache(size_t total_capacity) {
                size_t shard_capacity = total_capacity / NUM_SHARDS;
                for (int i = 0; i < NUM_SHARDS; i++) {
                    m_shards[i] = CacheShard(shard_capacity);
                }
            }

            bool Get(int posting_id, void** data, size_t* size) {
                // 计算shard
                int shard_id = posting_id % NUM_SHARDS;

                CacheEntry entry;
                if (m_shards[shard_id].Get(posting_id, &entry)) {
                    *data = entry.m_data.get();
                    *size = entry.m_size;
                    return true;
                }

                return false;
            }

            void Put(int posting_id, std::shared_ptr<void> data, size_t size) {
                int shard_id = posting_id % NUM_SHARDS;

                CacheEntry entry;
                entry.m_data = data;
                entry.m_size = size;
                entry.m_access_count = 0;
                entry.m_last_access = std::chrono::system_clock::now();
                entry.m_posting_id = posting_id;
                entry.m_dirty = false;

                m_shards[shard_id].Put(posting_id, entry);
            }
        };
    }
}
```

## 二、多级缓存设计

### 2.1 两级缓存架构

**L1 + L2缓存**：

```cpp
template<typename Key, typename Value>
class TwoLevelCache {
private:
    // L1: 小而快 (内存)
    LRUCache<Key, Value> m_l1_cache;

    // L2: 大而慢 (SSD)
    std::unordered_map<Key, Value> m_l2_cache;
    size_t m_l2_capacity;

public:
    TwoLevelCache(size_t l1_capacity, size_t l2_capacity)
        : m_l1_cache(l1_capacity), m_l2_capacity(l2_capacity) {}

    bool Get(const Key& key, Value* value) {
        // 尝试L1
        if (m_l1_cache.Get(key, value)) {
            return true;  // L1 hit
        }

        // L1 miss, 尝试L2
        auto it = m_l2_cache.find(key);
        if (it != m_l2_cache.end()) {
            *value = it->second;

            // 提升到L1 (promote)
            m_l1_cache.Put(key, *value);

            return true;  // L2 hit
        }

        return false;  // 完全miss
    }

    void Put(const Key& key, const Value& value) {
        // 同时写入L1和L2
        m_l1_cache.Put(key, value);
        m_l2_cache[key] = value;
    }

    // 统计信息
    struct Statistics {
        uint64_t l1_hits;
        uint64_t l2_hits;
        uint64_t misses;

        double l1_hit_rate() const {
            uint64_t total = l1_hits + l2_hits + misses;
            return total == 0 ? 0.0 : (double)l1_hits / total;
        }

        double overall_hit_rate() const {
            uint64_t total = l1_hits + l2_hits + misses;
            return total == 0 ? 0.0 : (double)(l1_hits + l2_hits) / total;
        }
    };
};
```

### 2.2 SPTAG中的多级缓存

**Head向量缓存 + Posting List缓存**：

```cpp
namespace SPTAG {
    namespace SPANN {
        class MultiLevelCache {
        private:
            // Level 1: Head向量缓存 (最热)
            LRUCache<int, float*> m_head_cache;

            // Level 2: Posting List缓存
            PostingListCache m_posting_cache;

            // Level 3: SSD存储 (最冷)
            std::unique_ptr<ExtraFileController> m_ssd_storage;

        public:
            struct CacheStats {
                uint64_t l1_hits;
                uint64_t l2_hits;
                uint64_t l3_hits;  // SSD访问
                double hit_rate;
            };

            // 获取向量数据
            float* GetVector(int vector_id) {
                // 尝试L1缓存
                float* data;
                if (m_head_cache.Get(vector_id, &data)) {
                    return data;  // L1 hit (最快)
                }

                // L1 miss, 从SSD加载
                data = LoadVectorFromSSD(vector_id);

                // 放入L1缓存
                m_head_cache.Put(vector_id, data);

                return data;
            }

            // 获取Posting List
            std::shared_ptr<PostingList> GetPostingList(int posting_id) {
                // 尝试L2缓存
                void* data;
                size_t size;
                if (m_posting_cache.Get(posting_id, &data, &size)) {
                    return std::make_shared<PostingList>(data, size);
                }

                // L2 miss, 从SSD加载
                auto posting_list = m_ssd_storage->ReadPostingList(posting_id);

                // 放入L2缓存
                m_posting_cache.Put(posting_id, posting_list->Data(),
                                   posting_list->Size());

                return posting_list;
            }
        };
    }
}
```

## 三、缓存预热策略

### 3.1 预热算法

**基于访问模式预热**：

```cpp
class CacheWarmer {
public:
    // 从访问日志预热缓存
    void WarmupFromAccessLog(LRUCache<int, float*>& cache,
                             const std::string& log_file) {
        std::ifstream log(log_file);
        std::unordered_map<int, int> access_counts;

        // 统计访问频率
        int vector_id;
        while (log >> vector_id) {
            access_counts[vector_id]++;
        }

        // 按频率排序
        std::vector<std::pair<int, int>> sorted_entries(
            access_counts.begin(), access_counts.end());

        std::sort(sorted_entries.begin(), sorted_entries.end(),
            [](const auto& a, const auto& b) {
                return a.second > b.second;
            });

        // 预热最热的entries
        for (const auto& entry : sorted_entries) {
            if (cache.Size() >= cache.Capacity()) {
                break;
            }

            // 加载数据到缓存
            float* data = LoadVectorFromSSD(entry.first);
            cache.Put(entry.first, data);
        }
    }

    // 在线预热: 查询时预热
    void OnlineWarmup(const std::vector<int>& query_vectors) {
        // 对于每个查询
        for (int qid : query_vectors) {
            // 执行查询
            auto results = PerformSearch(qid);

            // 预热查询过程中访问的vectors
            for (int vid : results.accessed_vectors) {
                PrefetchVector(vid);
            }
        }
    }
};
```

### 3.2 智能预取

**基于图结构的预取**：

```cpp
class GraphBasedPrefetcher {
private:
    struct Node {
        std::vector<int> neighbors;  // 图邻居
        int vector_id;
    };

    std::vector<Node> m_graph;

public:
    // 预取图的邻居节点
    void PrefetchNeighbors(int node_id, LRUCache<int, float*>& cache) {
        const auto& node = m_graph[node_id];

        // 预取所有邻居
        for (int neighbor_id : node.neighbors) {
            // 异步预取
            std::async(std::launch::async, [=, &cache]() {
                float* data;
                if (!cache.Get(neighbor_id, &data)) {
                    // Cache miss, 预加载
                    data = LoadVectorFromSSD(neighbor_id);
                    cache.Put(neighbor_id, data);
                }
            });
        }
    }

    // 查询时预取
    std::vector<int> SearchWithPrefetch(int query_id) {
        std::vector<int> results;

        // 搜索图
        int current = query_id;
        for (int iter = 0; iter < 10; iter++) {
            // 查找最近邻
            int neighbor = FindNearestNeighbor(current);

            results.push_back(neighbor);

            // 预取下一跳的邻居
            PrefetchNeighbors(neighbor, m_cache);

            current = neighbor;
        }

        return results;
    }
};
```

## 四、缓存一致性

### 4.1 Write-Through vs Write-Back

**写策略对比**：

```cpp
// Write-Through: 立即写回
class WriteThroughCache {
private:
    LRUCache<int, float*> m_cache;
    std::unique_ptr<SSDStorage> m_storage;

public:
    void Put(int key, float* value) {
        // 同时写缓存和SSD
        m_cache.Put(key, value);
        m_storage->Write(key, value, sizeof(float) * 128);  // 立即写SSD
    }

    // 优点: 数据一致性好
    // 缺点: 写性能差
};

// Write-Back: 延迟写回
class WriteBackCache {
private:
    struct CacheEntry {
        float* data;
        bool dirty;  // 标记是否需要写回
    };

    std::unordered_map<int, CacheEntry> m_cache;
    std::unique_ptr<SSDStorage> m_storage;

public:
    void Put(int key, float* value) {
        // 只写缓存，标记dirty
        m_cache[key] = {value, true};
    }

    void Evict(int key) {
        auto it = m_cache.find(key);
        if (it != m_cache.end()) {
            // 如果dirty, 写回SSD
            if (it->second.dirty) {
                m_storage->Write(key, it->second.data,
                                sizeof(float) * 128);
            }
            m_cache.erase(it);
        }
    }

    // 定期flush dirty entries
    void FlushDirtyEntries() {
        for (auto& entry : m_cache) {
            if (entry.second.dirty) {
                m_storage->Write(entry.first, entry.second.data,
                                sizeof(float) * 128);
                entry.second.dirty = false;
            }
        }
    }

    // 优点: 写性能好
    // 缺点: 一致性复杂
};
```

### 4.2 SPTAG中的缓存一致性

**代码位置**: `AnnService/inc/Core/SPANN/FullCache.h` (推断)

```cpp
namespace SPTAG {
    namespace SPANN {
        class ConsistentCache {
        private:
            std::shared_mutex m_cache_mutex;

            // 版本号: 检测数据过期
            struct VersionedEntry {
                std::shared_ptr<void> m_data;
                uint64_t m_version;
                std::chrono::system_clock::time_point m_timestamp;
            };

            std::unordered_map<int, VersionedEntry> m_cache;

        public:
            // 更新entry
            void Update(int key, std::shared_ptr<void> new_data,
                       uint64_t new_version) {
                std::unique_lock<std::shared_mutex> lock(m_cache_mutex);

                VersionedEntry entry;
                entry.m_data = new_data;
                entry.m_version = new_version;
                entry.m_timestamp = std::chrono::system_clock::now();

                m_cache[key] = entry;
            }

            // 读取entry (带版本检查)
            std::shared_ptr<void> Get(int key, uint64_t expected_version) {
                std::shared_lock<std::shared_mutex> lock(m_cache_mutex);

                auto it = m_cache.find(key);
                if (it != m_cache.end()) {
                    // 检查版本
                    if (it->second.m_version >= expected_version) {
                        return it->second.m_data;
                    }
                    // 版本过期, 返回空
                    return nullptr;
                }

                return nullptr;
            }

            // 清理过期entries
            void CleanupExpiredEntries(std::chrono::seconds max_age) {
                std::unique_lock<std::shared_mutex> lock(m_cache_mutex);

                auto now = std::chrono::system_clock::now();

                for (auto it = m_cache.begin(); it != m_cache.end();) {
                    auto age = std::chrono::duration_cast<std::chrono::seconds>(
                        now - it->second.m_timestamp);

                    if (age > max_age) {
                        it = m_cache.erase(it);
                    } else {
                        ++it;
                    }
                }
            }
        };
    }
}
```

## 五、缓存性能监控

### 5.1 缓存统计

```cpp
class MonitoredCache {
private:
    LRUCache<int, float*> m_cache;

    // 统计信息
    std::atomic<uint64_t> m_get_requests{0};
    std::atomic<uint64_t> m_hits{0};
    std::atomic<uint64_t> m_misses{0};

    std::atomic<uint64_t> m_put_requests{0};
    std::atomic<uint64_t> m_evictions{0};

public:
    bool Get(int key, float** value) {
        m_get_requests.fetch_add(1, std::memory_order_relaxed);

        if (m_cache.Get(key, value)) {
            m_hits.fetch_add(1, std::memory_order_relaxed);
            return true;
        }

        m_misses.fetch_add(1, std::memory_order_relaxed);
        return false;
    }

    void Put(int key, float* value) {
        m_put_requests.fetch_add(1, std::memory_order_relaxed);

        size_t old_size = m_cache.Size();
        m_cache.Put(key, value);

        if (m_cache.Size() < old_size) {
            // 发生了淘汰
            m_evictions.fetch_add(1, std::memory_order_relaxed);
        }
    }

    void PrintStatistics() {
        uint64_t gets = m_get_requests.load(std::memory_order_relaxed);
        uint64_t hits = m_hits.load(std::memory_order_relaxed);
        uint64_t misses = m_misses.load(std::memory_order_relaxed);
        uint64_t puts = m_put_requests.load(std::memory_order_relaxed);
        uint64_t evictions = m_evictions.load(std::memory_order_relaxed);

        double hit_rate = gets == 0 ? 0.0 : (double)hits / gets;

        std::cout << "=== Cache Statistics ===\n";
        std::cout << "Gets: " << gets << "\n";
        std::cout << "Hits: " << hits << "\n";
        std::cout << "Misses: " << misses << "\n";
        std::cout << "Hit Rate: " << (hit_rate * 100.0) << "%\n";
        std::cout << "Puts: " << puts << "\n";
        std::cout << "Evictions: " << evictions << "\n";
        std::cout << "Current Size: " << m_cache.Size() << "\n";
    }

    // 获取详细的命中直方图
    std::map<int, uint64_t> GetHitHistogram() {
        // 返回每个key的命中次数
        // 用于分析热点数据
        std::map<int, uint64_t> histogram;
        // TODO: 实现统计
        return histogram;
    }
};
```

### 5.2 性能调优

**动态调整缓存大小**：

```cpp
class AdaptiveCache {
private:
    LRUCache<int, float*> m_cache;
    size_t m_current_capacity;

    // 目标命中率
    static const double TARGET_HIT_RATE = 0.90;

public:
    void MonitorAndAdjust() {
        auto stats = m_cache.GetStatistics();
        double hit_rate = stats.hit_rate();

        if (hit_rate < TARGET_HIT_RATE) {
            // 命中率低: 增加缓存容量
            size_t new_capacity = m_current_capacity * 1.2;
            Resize(new_capacity);

            std::cout << "Increased capacity to " << new_capacity << "\n";
        } else if (hit_rate > TARGET_HIT_RATE + 0.05) {
            // 命中率高: 可以减少容量
            size_t new_capacity = m_current_capacity * 0.9;
            Resize(new_capacity);

            std::cout << "Decreased capacity to " << new_capacity << "\n";
        }
    }

    void Resize(size_t new_capacity) {
        // 创建新缓存
        LRUCache<int, float*> new_cache(new_capacity);

        // 迁移热数据
        auto hot_entries = m_cache.GetHotEntries(new_capacity);
        for (const auto& entry : hot_entries) {
            new_cache.Put(entry.key, entry.value);
        }

        m_cache = std::move(new_cache);
        m_current_capacity = new_capacity;
    }
};
```

## 六、实战练习

### 练习1: 实现Sharded LRU

```cpp
// 题目: 实现分片LRU缓存以提升并发性能
template<typename Key, typename Value>
class ShardedLRU {
    // TODO: 实现
    // - 使用N个shard分片
    // - 每个shard有独立的锁
    // - 根据key的hash选择shard
};
```

### 练习2: 实现Write-Back缓存

```cpp
// 题目: 实现Write-Back缓存策略
template<typename Key, typename Value>
class WriteBackCache {
    // TODO: 实现
    // - dirty标记
    // - 延迟写回
    // - 定期flush
};
```

### 练习3: 缓存性能测试

```bash
#!/bin/bash
# cache_benchmark.sh

# 测试不同缓存大小的命中率
for size in 1000 10000 100000 1000000; do
    echo "Testing cache size: $size"
    ./cache_test --cache_size=$size --access_log=queries.log
done

# 绘制命中率曲线
python plot_hit_rate.py results.txt
```

## 七、总结

### 关键要点

1. **LRU**是基础替换策略
2. **Sharded LRU**提升并发性能
3. **多级缓存**平衡速度和容量
4. **Write-Back**提升写性能
5. **监控和调优**确保缓存效率

### 缓存设计决策树

```markdown
## 缓存策略选择

用途: 读多写少?
是 → 使用Write-Through
否 →
用途: 写性能重要?
是 → 使用Write-Back
否 → 使用Write-Through

用途: 并发访问高?
是 → 使用Sharded缓存
否 → 使用单锁缓存

用途: 数据有冷热?
是 → 使用多级缓存
否 → 使用单级缓存
```

### 扩展资源

- [Cache Replacement Policies](https://en.wikipedia.org/wiki/Cache_replacement_policies)
- [Memcached Architecture](https://www.memcached.org/)

---

**课程提醒**: 缓存是高性能系统的关键，良好的缓存设计可以将性能提升10-100倍。理解缓存原理并选择合适的策略至关重要。

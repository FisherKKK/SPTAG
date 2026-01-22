# Day 9: 缓存系统设计 - LRU与多级缓存

## 课程目标

通过今天的学习，你将掌握：
1. LRU缓存的设计与实现
2. 多级缓存架构
3. 缓存一致性策略
4. Write-back与Write-through的选择

## 一、LRU缓存基础

### 1.1 为什么需要缓存？

**SPANN中的IO放大问题**：

```
无缓存场景：
查询 → Head搜索(内存) → Posting List 1(SSD读)
                            → Posting List 2(SSD读)
                            → Posting List 3(SSD读)
每次查询都触发多次SSD读取 → 高延迟

有缓存场景：
查询 → Head搜索(内存) → Posting List 1(缓存命中!)
                            → Posting List 2(缓存命中!)
                            → Posting List 3(SSD读)
缓存命中减少SSD访问 → 低延迟
```

### 1.2 LRU原理

**LRU (Least Recently Used)**：淘汰最近最少使用的项

```
访问序列：A B C D A E B

┌───┐
│ A │ ← 插入A
└───┘

┌───┬───┐
│ B │ A │ ← 插入B，A前移
└───┴───┘

┌───┬───┬───┐
│ C │ B │ A │ ← 插入C，A、B前移
└───┴───┴───┘

访问A：
┌───┬───┬───┐
│ A │ C │ B │ ← A移到头部（最近使用）
└───┴───┴───┘

插入E（容量已满）：
┌───┬───┬───┐
│ E │ A │ C │ ← 淘汰B（最久未使用）
└───┴───┴───┘
```

### 1.3 SPTAG中的LRU实现

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:210-385`

```cpp
class LRUCache {
private:
    int64_t capacity;   // 总容量（字节）
    int64_t size;       // 当前使用量
    std::list<SizeType> keys;  // 访问顺序列表

    std::unordered_map<SizeType,
        std::pair<std::string,
        std::list<SizeType>::iterator>> cache;

    int64_t queries;    // 总查询数
    std::atomic<int64_t> hits;  // 命中数

public:
    LRUCache(int64_t capacity, int64_t limit, FileIO* fileIO)
        : capacity(capacity),
          limit(min(capacity, (limit << PageSizeEx))),
          size(0),
          queries(0),
          hits(0),
          fileIO(fileIO) {}

    bool get(SizeType key, void* value, int& get_size) {
        queries++;
        auto it = cache.find(key);

        if (it == cache.end()) {
            return false;  // 未命中
        }

        // 检查大小
        if (get_size > it->second.first.size()) {
            get_size = (int)(it->second.first.size());
        }

        // 复制数据
        memcpy((char*)value, it->second.first.data(), get_size);

        // 更新访问顺序：移到链表头部
        keys.splice(keys.begin(), keys, it->second.second);
        it->second.second = keys.begin();

        hits++;
        return true;
    }

    bool put(SizeType key, void* value, int put_size) {
        auto it = cache.find(key);

        if (it != cache.end()) {
            // 键已存在
            if (put_size > limit) {
                evict(key, it->second.first.data(),
                       it->second.first.size(), it);
                return false;
            }

            // 更新访问顺序
            keys.splice(keys.begin(), keys, it->second.second);
            it->second.second = keys.begin();

            // 计算大小变化
            auto delta_size = put_size - (int)(it->second.first.size());

            // 确保有足够空间
            while ((int)(capacity - size) < delta_size && (keys.size() > 1)) {
                auto last = keys.back();
                auto lastit = cache.find(last);
                if (!evict(last, lastit->second.first.data(),
                          lastit->second.first.size(), lastit)) {
                    return false;
                }
            }

            // 更新数据
            it->second.first.resize(put_size);
            memcpy(it->second.first.data(), (char*)value, put_size);
            size += delta_size;
            hits++;
            return true;
        }

        // 新键
        if (put_size > limit) {
            return false;
        }

        // 淘汰旧数据直到有足够空间
        while (put_size > (int)(capacity - size) && (!keys.empty())) {
            auto last = keys.back();
            auto lastit = cache.find(last);
            if (!evict(last, lastit->second.first.data(),
                      lastit->second.first.size(), lastit)) {
                return false;
            }
        }

        // 插入新数据
        auto keys_it = keys.insert(keys.begin(), key);
        cache.insert({key,
            {std::string((char*)value, put_size), keys_it}});
        size += put_size;
        return true;
    }

private:
    bool evict(SizeType key, void* value, int vsize,
               std::unordered_map<SizeType,
               std::pair<std::string,
               std::list<SizeType>::iterator>>::iterator& it) {
        if (value != nullptr) {
            // 将数据写回SSD
            std::string valstr((char*)value, vsize);
            if (fileIO->Put(key, valstr, MaxTimeout, &reqs, false)
                != ErrorCode::Success) {
                return false;
            }
        }

        size -= it->second.first.size();
        keys.erase(it->second.second);
        cache.erase(it);
        return true;
    }
};
```

## 二、Sharded LRU

### 2.1 单LRU的瓶颈

```
单LRU的问题：
┌──────────────────┐
│   单个大LRU      │
│                  │
│  读写都需要加锁  │ ← 锁竞争
│                  │
└──────────────────┘
```

### 2.2 Sharded LRU设计

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:387-454`

```cpp
class ShardedLRUCache {
private:
    int shards;  // 分片数
    std::vector<LRUCache*> caches;
    std::unique_ptr<std::shared_timed_mutex[]> m_rwMutexs;

public:
    ShardedLRUCache(int shards, int64_t capacity, int64_t limit, FileIO* fileIO)
        : shards(shards) {
        caches.resize(shards);
        m_rwMutexs.reset(new std::shared_timed_mutex[shards]);

        for (int i = 0; i < shards; i++) {
            caches[i] = new LRUCache(capacity / shards, limit, fileIO);
        }
    }

    bool get(SizeType key, void* value, int& get_size) {
        SizeType cid = hash(key);  // 计算分片ID

        // 共享锁（允许多个读者）
        std::shared_lock<std::shared_timed_mutex> lock(m_rwMutexs[cid]);
        return caches[cid]->get(key, value, get_size);
    }

    bool put(SizeType key, void* value, int put_size) {
        SizeType cid = hash(key);

        // 注意：put需要独占锁
        // 实际实现中可能需要更细粒度的锁策略
        return caches[cid]->put(key, value, put_size);
    }

    std::shared_timed_mutex& getlock(SizeType key) {
        return m_rwMutexs[hash(key)];
    }

private:
    SizeType hash(SizeType key) const {
        return key % shards;
    }
};
```

**分片数量的选择**：

```cpp
// 经验公式
int optimal_shards = max(
    num_cores * 2,      // 通常为CPU核心数的2-4倍
    (int)(capacity / (1 << 30))  // 或者每GB一个分片
);

// 例如：16核CPU，64GB缓存
int shards = max(16 * 2, 64);  // 64个分片
```

## 三、多级缓存架构

### 3.1 两级缓存设计

```
┌─────────────────────────────────────────┐
│         L1: 热数据缓存                 │
│  - 容量: 1-2GB                          │
│  - 速度: 内存访问 (~100ns)              │
│  - 策略: ShardedLRU                     │
└──────────────┬──────────────────────────┘
               │ L1未命中
┌──────────────┴──────────────────────────┐
│         L2: 温数据缓存                 │
│  - 容量: 10-20GB                        │
│  - 速度: 内存访问 (~100ns)              │
│  - 策略: ShardedLRU                     │
└──────────────┬──────────────────────────┘
               │ L2未命中
┌──────────────┴──────────────────────────┐
│         L3: SSD存储                    │
│  - 容量: TB级别                         │
│  - 速度: SSD访问 (~100μs)               │
└─────────────────────────────────────────┘
```

### 3.2 写策略

**Write-through**：

```cpp
ErrorCode PutWriteThrough(SizeType key,
                          const std::string& value) {
    // 1. 写入缓存
    cache->put(key, value.data(), value.size());

    // 2. 同步写入SSD
    auto ret = ssd->Put(key, value, timeout);

    // 3. 如果SSD写入失败，从缓存移除
    if (ret != ErrorCode::Success) {
        cache->del(key);
        return ret;
    }

    return ErrorCode::Success;
}
```

**Write-back**（SPTAG使用）：

```cpp
ErrorCode PutWriteBack(SizeType key,
                       const std::string& value) {
    // 1. 只写入缓存
    if (!cache->put(key, value.data(), value.size())) {
        // 缓存满，触发淘汰
        // 淘汰时才写回SSD
    }

    // 2. 不立即写入SSD
    return ErrorCode::Success;
}

// 缓存淘汰时写回
bool evict(SizeType key, void* value, int vsize, ...) {
    if (value != nullptr) {
        // 淘汰时写回
        std::string valstr((char*)value, vsize);
        if (fileIO->Put(key, valstr, MaxTimeout, &reqs, false)
            != ErrorCode::Success) {
            return false;
        }
    }
    // ... 从缓存移除 ...
}
```

### 3.3 缓存一致性

**代码位置**: `AnnService/inc/Core/SPANN/ExtraFileController.h:878-995`

```cpp
ErrorCode Merge(const SizeType key,
               const std::string& value,
               const std::chrono::microseconds& timeout,
               std::vector<Helper::AsyncReadRequest>* reqs) {
    // 1. 获取锁
    std::shared_timed_mutex *lock = nullptr;
    if (m_pShardedLRUCache) {
        lock = &(m_pShardedLRUCache->getlock(key));
        lock->lock();
    }

    int64_t* postingSize = (int64_t*)At(key);

    // 2. 尝试从缓存merge
    if (m_pShardedLRUCache == nullptr ||
        !m_pShardedLRUCache->merge(key, (void*)(value.data()),
                                 value.size())) {
        // 3. 缓存miss，需要读-修改-写
        std::string newValue;
        AddressType readreq[] = { sizeInPage, *(postingSize + 1 + oldblocks) };
        if (!m_pBlockController.ReadBlocks(readreq, &newValue,
                                          timeout, reqs)) {
            return ErrorCode::DiskIOFail;
        }

        newValue += value;

        // 写入新块
        uintptr_t tmpblocks = 0xffffffffffffffff;
        while (!m_buffer.try_pop(tmpblocks));
        memcpy((AddressType*)tmpblocks, postingSize,
               sizeof(AddressType) * (oldblocks + 1));

        m_pBlockController.GetBlocks((AddressType*)tmpblocks + 1 + oldblocks,
                                    allocblocks);
        m_pBlockController.WriteBlocks((AddressType*)tmpblocks + 1 + oldblocks,
                                      allocblocks, newValue, timeout, reqs);

        // 原子更新指针
        while (InterlockedCompareExchange(&At(key), tmpblocks,
                                        (uintptr_t)postingSize)
               != (uintptr_t)postingSize) {
            postingSize = (int64_t*)At(key);
        }

        m_buffer.push((uintptr_t)postingSize);
    }

    if (lock) lock->unlock();
    return ErrorCode::Success;
}
```

## 四、缓存预热与淘汰

### 4.1 缓存预热

```cpp
class CacheWarmer {
public:
    void WarmCache(SPANN::Index* index,
                  const std::vector<SizeType>& frequent_keys) {
        for (SizeType key : frequent_keys) {
            // 触发加载（第一次miss后会加载到缓存）
            std::string value;
            index->GetPosting(key, value);

            // 确保在缓存中
            cache->put(key, value.data(), value.size());
        }
    }
};
```

### 4.2 自适应淘汰

```cpp
class AdaptiveLRUCache : public LRUCache {
private:
    std::map<SizeType, int> m_accessCount;

public:
    bool get(SizeType key, void* value, int& get_size) {
        bool hit = LRUCache::get(key, value, get_size);

        if (hit) {
            m_accessCount[key]++;
        }

        return hit;
    }

    // 淘汰时考虑访问频率
    bool evict(SizeType key, ...) {
        // 优先淘汰访问频率低的项
        // 而不仅仅是LRU
    }
};
```

## 五、实践练习

### 练习1：实现简单的LRU

**任务**：使用list和unordered_map实现LRU

```cpp
template<typename Key, typename Value>
class SimpleLRU {
private:
    size_t m_capacity;
    std::list<std::pair<Key, Value>> m_items;
    std::unordered_map<Key, decltype(m_items.begin())> m_index;

public:
    SimpleLRU(size_t capacity) : m_capacity(capacity) {}

    bool get(const Key& key, Value& value) {
        // TODO: 实现
    }

    void put(const Key& key, const Value& value) {
        // TODO: 实现
    }

    size_t size() const {
        return m_items.size();
    }
};
```

### 练习2：测试缓存命中率

**任务**：模拟查询负载，测试缓存效果

```cpp
double TestCacheHitRate(const std::vector<SizeType>& query_keys,
                       ShardedLRUCache& cache) {
    int hits = 0, total = 0;

    for (SizeType key : query_keys) {
        std::string value;
        int size = expected_size;

        total++;
        if (cache.get(key, value.data(), size)) {
            hits++;
        } else {
            // Miss - 模拟加载
            cache.put(key, data_from_ssd, size);
        }
    }

    return (double)hits / total;
}
```

### 练习3：优化分片数量

**任务**：测试不同分片数的性能

```cpp
void BenchmarkShards(int num_requests, int num_threads) {
    for (int shards : {1, 4, 8, 16, 32, 64}) {
        ShardedLRUCache cache(shards, capacity, limit, fileIO);

        auto start = std::chrono::high_resolution_clock::now();
        RunBenchmark(cache, num_requests, num_threads);
        auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::high_resolution_clock::now() - start).count();

        std::cout << "Shards=" << shards
                  << ", Time=" << duration << "ms\n";
    }
}
```

## 六、总结与思考

### 关键要点

1. **LRU**是最简单有效的缓存策略
2. **Sharding**减少锁竞争，提高并发
3. **Write-back**减少SSD写入
4. **多级缓存**平衡成本和性能

### 思考题

1. LRU vs LFU（最不常用）哪个更适合向量搜索？
   - 提示：访问模式

2. Write-back的一致性问题如何解决？
   - 提示：WAL、checkpoint

3. 缓存容量如何选择？
   - 提示：工作集大小、成本

### 明天预告

明天我们将深入探讨：
- **SPFresh: 在线更新机制**
- **增量索引构建**
- **向量的动态插入与删除**
- **版本管理与并发控制**

## 扩展阅读

- [LRU缓存实现](https://en.wikipedia.org/wiki/Cache_replacement_policies#LRU)
- [多级缓存设计](https://en.wikipedia.org/wiki/Multi-tier_cache)
- SPTAG缓存实现：`AnnService/inc/Core/SPANN/ExtraFileController.h:210-454`

---

**课程提醒**：缓存设计是系统性能的关键，理解缓存策略和一致性将帮助你在延迟和吞吐之间找到最佳平衡。

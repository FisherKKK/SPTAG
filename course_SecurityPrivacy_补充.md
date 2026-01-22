# 安全与隐私保护 - 向量数据安全最佳实践

## 课程目标

通过本课程，你将：
1. 理解向量搜索的安全威胁
2. 掌握数据加密技术
3. 学习隐私保护方法
4. 实战：构建安全的向量搜索系统

## 一、安全威胁分析

### 1.1 常见威胁

```cpp
// 威胁模型

namespace ThreatModel {

    // 威胁1: 数据泄露
    /*
    场景: 攻击者获取访问权限，下载整个向量数据库
    影响: 用户隐私暴露，知识产权泄露
    防护: 访问控制、数据加密、审计日志
    */

    // 威胁2: 推理攻击
    /*
    场景: 攻击者通过查询推断出敏感信息
    例如: 通过向量相似度判断是否为同一人
    影响: 隐私泄露
    防护: 差分隐私、查询分析、结果过滤
    */

    // 威胁3: 对抗样本
    /*
    场景: 攻击者构造恶意查询向量
    目的: 绕过检测、误导推荐
    影响: 系统可靠性下降
    防护: 输入验证、异常检测
    */

    // 威胁4: 拒绝服务
    /*
    场景: 攻击者发送大量查询请求
    目的: 耗尽系统资源
    影响: 服务不可用
    防护: 限流、缓存、请求验证
    */

    class ThreatAnalyzer {
    public:
        void Analyze() {
            std::vector<Threat> threats = {
                {
                    .name = "Data Exfiltration",
                    .severity = Severity::HIGH,
                    .mitigation = {"Encryption", "Access Control", "Audit Logging"}
                },
                {
                    .name = "Inference Attack",
                    .severity = Severity::MEDIUM,
                    .mitigation = {"Differential Privacy", "Query Analysis"}
                },
                {
                    .name = "DDoS",
                    .severity = Severity::HIGH,
                    .mitigation = {"Rate Limiting", "CDN", "Caching"}
                }
            };

            for (const auto& threat : threats) {
                PrintThreat(threat);
            }
        }
    };

}
```

### 1.2 安全最佳实践

```cpp
namespace SecurityBestPractices {

    // 输入验证
    class InputValidator {
    public:
        bool ValidateQuery(const float* query, int dimension) {
            // 1. 检查维度
            if (dimension <= 0 || dimension > 10000) {
                return false;
            }

            // 2. 检查数值范围
            for (int i = 0; i < dimension; i++) {
                if (std::isnan(query[i]) || std::isinf(query[i])) {
                    return false;
                }
                if (query[i] < -1e6 || query[i] > 1e6) {
                    return false;
                }
            }

            // 3. 检查向量范数
            float norm = std::sqrt(std::inner_product(query, query + dimension,
                                                      query, 0.0f));
            if (norm < 0.001f || norm > 1e6f) {
                return false;  // 异常范数
            }

            return true;
        }
    };

    // 访问控制
    class AccessController {
    private:
        enum class Permission {
            READ,
            WRITE,
            DELETE,
            ADMIN
        };

        struct User {
            std::string api_key;
            std::string tenant_id;
            std::vector<Permission> permissions;
            std::chrono::system_clock::time_point key_expires;
        };

        std::unordered_map<std::string, User> m_users;
        std::shared_mutex m_mutex;

    public:
        bool CheckPermission(const std::string& api_key, Permission perm) {
            std::shared_lock<std::shared_mutex> lock(m_mutex);

            auto it = m_users.find(api_key);
            if (it == m_users.end()) {
                return false;  // 无效API key
            }

            const User& user = it->second;

            // 检查过期
            if (std::chrono::system_clock::now() > user.key_expires) {
                return false;
            }

            // 检查权限
            return std::find(user.permissions.begin(),
                          user.permissions.end(),
                          perm) != user.permissions.end();
        }

        // 速率限制
        class RateLimiter {
        private:
            struct TokenBucket {
                std::atomic<int> tokens{0};
                int max_tokens;
                std::chrono::milliseconds refill_rate;
            };

            std::unordered_map<std::string, TokenBucket> m_buckets;
            std::mutex m_mutex;

        public:
            bool AllowRequest(const std::string& api_key, int cost = 1) {
                std::lock_guard<std::mutex> lock(m_mutex);

                auto& bucket = m_buckets[api_key];

                // Refill tokens
                int old_tokens = bucket.tokens.load(std::memory_order_relaxed);
                int new_tokens = std::min(bucket.max_tokens,
                                          old_tokens + 1);
                bucket.tokens.store(new_tokens, std::memory_order_relaxed);

                // Consume token
                int current = bucket.tokens.load(std::memory_order_relaxed);
                while (current >= cost) {
                    if (bucket.tokens.compare_exchange_weak(
                            current, current - cost,
                            std::memory_order_relaxed)) {
                        return true;
                    }
                }

                return false;  // Rate limited
            }
        };
    };

}
```

## 二、数据加密

### 2.1 向量加密

```cpp
namespace Encryption {

    // AES-GCM加密
    class VectorEncryption {
    private:
        const uint8_t* m_key;
        int m_key_size = 32;  // AES-256

    public:
        VectorEncryption(const std::string& key) {
            m_key = reinterpret_cast<const uint8_t*>(key.c_str());
        }

        // 加密向量
        std::vector<uint8_t> Encrypt(const std::vector<float>& vector) {
            // 1. 生成随机IV
            std::vector<uint8_t> iv(12);
            RAND_bytes(iv.data(), iv.size());

            // 2. 加密
            std::vector<uint8_t> ciphertext(vector.size() * sizeof(float) + 16);
            std::vector<uint8_t> tag(16);

            EVP_CIPHER_CTX* ctx = EVP_CIPHER_CTX_new();
            EVP_EncryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, NULL, NULL);

            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, iv.size(), NULL);
            EVP_EncryptInit_ex(ctx, NULL, NULL, (unsigned char*)m_key, iv.data());

            int len;
            EVP_EncryptUpdate(ctx,
                             ciphertext.data(), &len,
                             (unsigned char*)vector.data(),
                             vector.size() * sizeof(float));

            EVP_EncryptFinal_ex(ctx, ciphertext.data() + len, &len);
            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_GET_TAG, 16, tag.data());

            EVP_CIPHER_CTX_free(ctx);

            // 3. 返回 IV + Tag + Ciphertext
            std::vector<uint8_t> result;
            result.insert(result.end(), iv.begin(), iv.end());
            result.insert(result.end(), tag.begin(), tag.end());
            result.insert(result.end(), ciphertext.begin(), ciphertext.end());

            return result;
        }

        // 解密向量
        std::vector<float> Decrypt(const std::vector<uint8_t>& data) {
            // 1. 提取IV、Tag、Ciphertext
            std::vector<uint8_t> iv(data.begin(), data.begin() + 12);
            std::vector<uint8_t> tag(data.begin() + 12, data.begin() + 28);
            std::vector<uint8_t> ciphertext(data.begin() + 28, data.end());

            // 2. 解密
            std::vector<uint8_t> plaintext(ciphertext.size());

            EVP_CIPHER_CTX* ctx = EVP_CIPHER_CTX_new();
            EVP_DecryptInit_ex(ctx, EVP_aes_256_gcm(), NULL, NULL, NULL);

            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_IVLEN, iv.size(), NULL);
            EVP_DecryptInit_ex(ctx, NULL, NULL, (unsigned char*)m_key, iv.data());
            EVP_CIPHER_CTX_ctrl(ctx, EVP_CTRL_GCM_SET_TAG, 16, tag.data());

            int len;
            EVP_DecryptUpdate(ctx,
                             plaintext.data(), &len,
                             ciphertext.data(), ciphertext.size());

            int ret = EVP_DecryptFinal_ex(ctx, plaintext.data() + len, &len);

            EVP_CIPHER_CTX_free(ctx);

            if (ret <= 0) {
                throw std::runtime_error("Decryption failed");
            }

            // 3. 转换为float
            std::vector<float> vector(plaintext.size() / sizeof(float));
            std::memcpy(vector.data(), plaintext.data(), plaintext.size());

            return vector;
        }

        /*
        使用示例:
        VectorEncryption enc("0123456789abcdef0123456789abcdef");

        auto encrypted = enc.Encrypt(vector);
        auto decrypted = enc.Decrypt(encrypted);

        注意:
        - 加密会增加存储和计算开销
        - 搜索需要先解密 (或支持密文搜索)
        - 密钥管理是关键
        */
    };

}
```

### 2.2 密钥管理

```cpp
namespace KeyManagement {

    // 密钥派生
    class KeyDerivation {
    public:
        std::array<uint8_t, 32> DeriveKey(const std::string& password,
                                           const std::vector<uint8_t>& salt) {
            std::array<uint8_t, 32> key;

        // 使用PBKDF2派生密钥
        int iterations = 100000;

        PKCS5_PBKDF2_HMAC(
            (unsigned char*)password.c_str(), password.length(),
            salt.data(), salt.size(),
            iterations,
            EVP_sha256(),
            key.size(), key.data(),
            NULL
        );

        return key;
    }

        // 生成随机salt
        std::vector<uint8_t> GenerateSalt(size_t size = 16) {
            std::vector<uint8_t> salt(size);
            RAND_bytes(salt.data(), size);
            return salt;
        }
    };

    // 密钥轮换
    class KeyRotation {
    private:
        int m_key_version;
        std::unordered_map<int, std::vector<uint8_t>> m_keys;

    public:
        void RotateKey() {
            std::cout << "Rotating encryption key...\n";

            // 1. 生成新密钥
            int new_version = m_key_version + 1;
            m_keys[new_version] = GenerateKey();

            // 2. 重新加密数据 (后台进行)
            std::thread([this, new_version]() {
                this->ReencryptData(new_version);
            }).detach();

            // 3. 更新当前版本
            m_key_version = new_version;

            // 4. 归档旧密钥
            ArchiveOldKey(new_version - 1);
        }

    private:
        std::vector<uint8_t> GenerateKey() {
            std::vector<uint8_t> key(32);
            RAND_bytes(key.data(), key.size());
            return key;
        }

        void ReencryptData(int new_key_version) {
            // 逐个重新加密向量
            for (auto& [id, encrypted] : m_encrypted_vectors) {
                // 1. 用旧密钥解密
                auto decrypted = DecryptWithKey(encrypted, m_key_version - 1);

                // 2. 用新密钥加密
                auto reencrypted = EncryptWithKey(decrypted, new_key_version);

                // 3. 更新存储
                m_encrypted_vectors[id] = reencrypted;
            }
        }

        void ArchiveOldKey(int key_version) {
            // 将旧密钥归档到安全存储
            // 可以加密后保存到HSM或KMS
        }
    };

}
```

## 三、隐私保护

### 3.1 差分隐私

```cpp
namespace DifferentialPrivacy {

    /*
    差分隐私定义:
    算法M满足(ε, δ)-差分隐私，如果对于所有相邻数据集D和D'
    Pr[M(D) ∈ S] ≤ e^ε * Pr[M(D') ∈ S] + δ

    其中:
    - ε: 隐私预算 (越小越私密)
    - δ: 失败概率

    机制:
    - Laplace机制: 用于数值查询
    - 指数机制: 用于离散查询
    */

    class LaplaceMechanism {
    private:
        double m_epsilon;
        double m_sensitivity;  // 查询敏感度

    public:
        LaplaceMechanism(double epsilon, double sensitivity)
            : m_epsilon(epsilon), m_sensitivity(sensitivity) {}

        // 添加拉普拉斯噪声
        double AddNoise(double true_value) {
            // 生成拉普拉斯噪声
            std::random_device rd;
            std::mt19937 gen(rd());
            std::laplace_distribution<double> dist(
                0.0, m_sensitivity / m_epsilon
            );

            double noise = dist(gen);
            return true_value + noise;
        }

        // 隐私向量聚合
        std::vector<float> PrivateAggregate(
            const std::vector<std::vector<float>>& vectors) {

            if (vectors.empty()) return {};

            int dimension = vectors[0].size();
            std::vector<float> private_mean(dimension);

            for (int d = 0; d < dimension; d++) {
                double sum = 0.0;

                for (const auto& vec : vectors) {
                    sum += vec[d];
                }

                // 计算均值 (敏感度 = max_value / n)
                double mean = sum / vectors.size();

                // 添加噪声
                private_mean[d] = AddNoise(mean);
            }

            return private_mean;
        }
    };

    // Local Differential Privacy (本地差分隐私)
    class LocalDP {
    private:
        double m_epsilon;

    public:
        LocalDP(double epsilon) : m_epsilon(epsilon) {}

        // 客户端本地加噪
        std::vector<float> PerturbVector(const std::vector<float>& vector) {
            std::vector<float> perturbed(vector.size());

            for (size_t i = 0; i < vector.size(); i++) {
                // dX机制: randomized response
                // 每个维度独立加噪

                double sensitivity = 1.0;  // 假设向量归一化到[-1, 1]
                double scale = sensitivity / m_epsilon;

                std::random_device rd;
                std::mt19937 gen(rd());
                std::laplace_distribution<double> dist(0.0, scale);

                perturbed[i] = vector[i] + dist(gen);
            }

            return perturbed;
        }

        /*
        应用场景:
        1. 用户端加密向量 (本地加噪)
        2. 上传加噪后的向量
        3. 服务端无法恢复原始向量
        4. 但仍可进行有效搜索

        Trade-off:
        - 隐私越好 (ε小), 噪声越大, 搜索精度越低
        - 典型值: ε = 1.0
        */
    };

}
```

### 3.2 安全多方计算

```cpp
namespace SecureComputation {

    // 同态加密
    class HomomorphicEncryption {
    public:
        /*
        同态加密允许在密文上直接计算

        Paillier加密 (加法同态):
        - Enc(a) + Enc(b) = Enc(a + b)
        - Enc(a) * k = Enc(a * k)

        应用:
        - 客户端加密查询向量
        - 服务端在密文上计算距离
        - 返回加密结果
        - 客户端解密
        */

        // 简化的Paillier实现
        class PaillierCrypto {
        private:
            // 公钥: (n, g)
            // 私钥: (lambda, mu)
            BigInt m_n, m_g;
            BigInt m_lambda, m_mu;

        public:
            // 加密
            BigInt Encrypt(BigInt plaintext) {
                BigInt r = RandomNumber(m_n);

                // c = g^m * r^n mod n^2
                BigInt c = (PowMod(m_g, plaintext, m_n * m_n) *
                           PowMod(r, m_n, m_n * m_n)) % (m_n * m_n);

                return c;
            }

            // 解密
            BigInt Decrypt(BigInt ciphertext) {
                // m = L(c^λ mod n^2) / μ mod n
                BigInt c_pow = PowMod(ciphertext, m_lambda, m_n * m_n);
                BigInt L = (c_pow - 1) / m_n;

                BigInt m = (L * m_mu) % m_n;
                return m;
            }

            // 密文加法
            BigInt AddCipher(BigInt c1, BigInt c2) {
                // c1 * c2 mod n^2
                return (c1 * c2) % (m_n * m_n);
            }

            /*
            使用场景:
            EncryptedQuery q = Encrypt(query);

            // 在加密域计算距离 (简化)
            EncryptedDistance dist = ComputeDistanceEncrypted(q, vector);

            // 客户端解密
            Distance d = Decrypt(dist);

            注意:
            - 只能计算部分操作
            - 密文膨胀大
            - 计算开销大
            */
        };
    };

}
```

## 四、审计与监控

### 4.1 审计日志

```cpp
namespace Audit {

    // 审计日志
    class AuditLogger {
    private:
        struct AuditEntry {
            std::string user_id;
            std::string api_key;
            std::string operation;
            std::string resource;
            std::string ip_address;
            std::chrono::system_clock::time_point timestamp;
            bool success;
            std::string error_message;
        };

        std::ofstream m_log_file;
        std::mutex m_mutex;

    public:
        AuditLogger(const std::string& log_path) {
            m_log_file.open(log_path, std::ios::app);
        }

        void LogAccess(const std::string& user_id,
                       const std::string& operation,
                       const std::string& resource,
                       const std::string& ip,
                       bool success,
                       const std::string& error = "") {

            AuditEntry entry;
            entry.user_id = user_id;
            entry.operation = operation;
            entry.resource = resource;
            entry.ip_address = ip;
            entry.timestamp = std::chrono::system_clock::now();
            entry.success = success;
            entry.error_message = error;

            // 线程安全写入
            {
                std::lock_guard<std::mutex> lock(m_mutex);

                m_log_file << FormatEntry(entry) << "\n";
                m_log_file.flush();
            }

            // 异常检测
            if (IsAnomalous(entry)) {
                AlertSecurityTeam(entry);
            }
        }

    private:
        std::string FormatEntry(const AuditEntry& entry) {
            // JSON格式
            std::stringstream ss;
            ss << "{"
               << "\"user_id\":\"" << entry.user_id << "\","
               << "\"operation\":\"" << entry.operation << "\","
               << "\"resource\":\"" << entry.resource << "\","
               << "\"ip\":\"" << entry.ip_address << "\","
               << "\"success\":" << (entry.success ? "true" : "false")
               << "}";

            return ss.str();
        }

        bool IsAnomalous(const AuditEntry& entry) {
            // 检测异常行为:
            // 1. 大量失败请求
            // 2. 不寻常的时间访问
            // 3. 访问敏感资源
            // ...

            return false;
        }

        void AlertSecurityTeam(const AuditEntry& entry) {
            // 发送告警
            // ...
        }
    };

}
```

### 4.2 安全监控

```cpp
namespace SecurityMonitoring {

    // 安全事件监控
    class SecurityMonitor {
    private:
        struct SecurityEvent {
            std::string type;
            int severity;  // 1-10
            std::string description;
        };

        std::queue<SecurityEvent> m_events;
        std::mutex m_mutex;

    public:
        // 检测异常行为
        void MonitorQueries(const std::string& user_id) {
            // 1. 检查查询频率
            int qps = GetQueryRate(user_id);
            if (qps > 1000) {
                ReportEvent({
                    .type = "high_query_rate",
                    .severity = 5,
                    .description = "User " + user_id + " exceeded rate limit"
                });
            }

            // 2. 检查查询模式
            if (IsAnomalousPattern(user_id)) {
                ReportEvent({
                    .type = "anomalous_query_pattern",
                    .severity = 7,
                    .description = "Potential attack from " + user_id
                });
            }
        }

        // 入侵检测
        bool DetectInjection(const std::string& input) {
            // SQL注入检测
            if (input.find("' OR '1'='1") != std::string::npos) {
                return true;
            }

            // XSS检测
            if (input.find("<script>") != std::string::npos) {
                return true;
            }

            return false;
        }

    private:
        int GetQueryRate(const std::string& user_id) {
            // 计算过去1分钟的查询数
            return 0;
        }

        bool IsAnomalousPattern(const std::string& user_id) {
            // 分析查询模式
            // - 是否总是返回相同结果
            // - 是否遍历整个向量空间
            // - 是否在特定时间访问
            return false;
        }
    };

}
```

## 五、实战：构建安全系统

### 5.1 完整的安全实现

```cpp
namespace SecureVectorSearch {

    class SecureSearchSystem {
    private:
        std::shared_ptr<VectorEncryption> m_encryption;
        std::shared_ptr<AccessController> m_access_ctrl;
        std::shared_ptr<AuditLogger> m_audit;
        std::shared_ptr<SecurityMonitor> m_monitor;

    public:
        SecureSearchSystem() {
            // 初始化安全组件
            m_encryption = std::make_shared<VectorEncryption>(GetMasterKey());
            m_access_ctrl = std::make_shared<AccessController>();
            m_audit = std::make_shared<AuditLogger>("/var/log/sptag/audit.log");
            m_monitor = std::make_shared<SecurityMonitor>();

            // 启动监控线程
            std::thread([this]() {
                this->MonitoringLoop();
            }).detach();
        }

        SearchResponse Search(const SearchRequest& req,
                             const std::string& api_key) {

            std::string user_id = m_access_ctrl->GetUserID(api_key);

            // 1. 访问控制
            if (!m_access_ctrl->CheckPermission(api_key,
                                                Permission::READ)) {
                m_audit->LogAccess(user_id, "search", "", "", false, "Unauthorized");
                return SearchResponse::Error(401, "Unauthorized");
            }

            // 2. 限流
            if (!m_access_ctrl->AllowRequest(api_key)) {
                m_audit->LogAccess(user_id, "search", "", "", false, "Rate limited");
                return SearchResponse::Error(429, "Too Many Requests");
            }

            // 3. 输入验证
            if (!ValidateInput(req)) {
                m_audit->LogAccess(user_id, "search", "", "", false, "Invalid input");
                return SearchResponse::Error(400, "Bad Request");
            }

            // 4. 解密查询 (如果加密传输)
            std::vector<float> query = req.query;
            // if (req.encrypted) {
            //     query = m_encryption->Decrypt(req.query);
            // }

            // 5. 执行搜索
            auto results = m_index->Search(query.data(), req.k);

            // 6. 加密结果 (如果需要)
            // auto encrypted_results = m_encryption->EncryptResults(results);

            // 7. 记录审计
            m_audit->LogAccess(user_id, "search", "", "", true);

            // 8. 返回结果
            SearchResponse resp;
            resp.results = results;
            return resp;
        }

        InsertResponse Insert(const InsertRequest& req,
                             const std::string& api_key) {

            std::string user_id = m_access_ctrl->GetUserID(api_key);

            // 1. 检查权限
            if (!m_access_ctrl->CheckPermission(api_key,
                                                Permission::WRITE)) {
                m_audit->LogAccess(user_id, "insert", "", "", false, "Unauthorized");
                return InsertResponse::Error(401, "Unauthorized");
            }

            // 2. 加密向量存储
            auto encrypted = m_encryption->Encrypt(req.vector);

            // 3. 存储到索引
            m_index->InsertEncrypted(req.vector_id, encrypted);

            // 4. 记录审计
            m_audit->LogAccess(user_id, "insert",
                              "vector:" + std::to_string(req.vector_id),
                              "", true);

            return InsertResponse::OK();
        }

    private:
        void MonitoringLoop() {
            while (true) {
                // 定期检查安全事件
                for (const auto& user : GetActiveUsers()) {
                    m_monitor->MonitorQueries(user);
                }

                std::this_thread::sleep_for(std::chrono::seconds(60));
            }
        }
    };

}
```

## 六、实战练习

### 练习1: 实现加密搜索

```cpp
class EncryptedSearch {
public:
    // 支持在密文上进行搜索
    std::vector<int> Search(const std::vector<uint8_t>& encrypted_query, int k);

private:
    // 使用的加密方案需要支持距离计算
    // 例如: Order-Preserving Encryption 或 Homomorphic Encryption
};
```

### 练习2: 实现差分隐私

```cpp
class PrivateVectorSearch {
public:
    void InsertWithDP(const std::vector<float>& vector, double epsilon);
    std::vector<int> SearchWithDP(const std::vector<float>& query, int k, double epsilon);
};
```

### 练习3: 安全检查清单

```markdown
## 安全检查清单

### 数据保护:
- [ ] 敏感数据加密存储
- [ ] 传输层加密 (TLS)
- [ ] 密钥轮换机制
- [ ] 备份加密

### 访问控制:
- [ ] 强认证机制
- [ ] 基于角色的访问控制 (RBAC)
- [ ] API key管理
- [ ] 速率限制

### 审计与监控:
- [ ] 完整的审计日志
- [ ] 异常检测
- [ ] 入侵检测
- [ ] 安全告警

### 合规性:
- [ ] GDPR合规
- [ ] 数据最小化
- [ ] 隐私影响评估
- [ ] 用户同意机制
```

## 七、总结

### 关键要点

1. **安全**是系统的基础
2. **加密**保护数据泄露
3. **隐私**保护用户
4. **审计**追踪异常
5. **监控**主动防御

### 安全层次

```markdown
## Defense in Depth

Layer 1: 网络安全
- Firewall, IDS/IPS
- DDoS防护

Layer 2: 应用安全
- 认证授权
- 输入验证
- 速率限制

Layer 3: 数据安全
- 加密存储
- 传输加密
- 密钥管理

Layer 4: 物理安全
- 数据中心访问控制
- 硬件安全模块 (HSM)
```

### 扩展资源

- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [GDPR Compliance](https://gdpr.eu/)

---

**课程提醒**: 安全不是可选项，而是必需品。构建安全系统从第一天开始，而不是事后补救。

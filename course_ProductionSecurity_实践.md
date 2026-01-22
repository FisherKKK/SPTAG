# 生产环境安全加固 - 纵深防御体系

## 课程目标

通过本课程，你将：
1. 建立安全基线
2. 实施漏洞扫描
3. 配置安全策略
4. 实战：安全审计与合规

## 一、安全基线

### 1.1 CIS Benchmark

```bash
# CIS Benchmarks: 行业标准安全配置

# 1. 安装CIS Benchmarks
git clone https://github.com/DevSecHardening/CIS-Benchmarks.git

# 2. Ubuntu CIS Benchmark
./CIS_Ubuntu_Linux_20.04_L1_Benchmark_v1.0.0.sh

# 3. Docker CIS Benchmark
./CIS_Docker_Community_Edition_Linux_Benchmark_v1.2.0.sh

# 4. Kubernetes CIS Benchmark
./kube-bench run --targets node 1.20
```

### 1.2 SSH安全配置

```bash
# /etc/ssh/sshd_config

# 禁用root登录
PermitRootLogin no

# 禁用密码认证，只允许密钥
PasswordAuthentication no
PubkeyAuthentication yes

# 限制登录用户
AllowUsers vector-search-user

# 禁用空密码
PermitEmptyPasswords no

# 限制尝试次数
MaxAuthTries 3

# 限制并发连接
MaxSessions 2

# 禁用不安全算法
Ciphers aes256-gcm@openssh.com,chacha20-poly1305@openssh.com
MACs hmac-sha2-256-etm@openssh.com,hmac-sha2-512-etm@openssh.com

# 启用2FA
AuthenticationMethods publickey,keyboard-interactive

# 重启SSH
systemctl restart sshd
```

## 二、容器安全

### 2.1 Docker安全

```dockerfile
# Dockerfile安全最佳实践

# 1. 使用最小化基础镜像
FROM alpine:3.18
# 或
FROM gcr.io/distroless/static:latest

# 2. 非root用户运行
RUN addgroup -g 1001 appuser && \
    adduser -D -u 1001 -G appuser appuser
USER appuser

# 3. 只安装必要包
RUN apk add --no-cache ca-certificates

# 4. 不在镜像中包含密钥
# 不要COPY私钥、配置文件

# 5. 使用多阶段构建减少最终镜像大小
FROM builder AS build
RUN ...compile...

FROM runtime
COPY --from=build /app /app

# 6. 只读文件系统
RUN chmod -R 555 /app

# 7. 健康检查
HEALTHCHECK --interval=30s --timeout=3s \
  CMD curl -f http://localhost:8080/health || exit 1

# 8. 扫描漏洞
# trivy image vector-search:latest
```

### 2.2 Kubernetes安全上下文

```yaml
# Pod Security Context
apiVersion: v1
kind: Pod
metadata:
  name: vector-search
spec:
  securityContext:
    # 非root用户
    runAsUser: 1001
    runAsGroup: 1001

    # 只读根文件系统
    readOnlyRootFilesystem: true

    # 禁止特权提升
    allowPrivilegeEscalation: false

    # 禁用添加capabilities
    capabilities:
    drop:
      - ALL
    add:
      - NET_BIND_SERVICE

    # 强制非root
    runAsNonRoot: true

    # Seccomp配置
    seccompProfile:
      type: RuntimeDefault

  containers:
  - name: search
    securityContext:
      # 只读文件系统
      readOnlyRootFilesystem: true

      # 禁用特权
      privileged: false

      # 资源限制
      resources:
        requests:
          memory: "512Mi"
          cpu: "500m"
        limits:
          memory: "1Gi"
          cpu: "1000m"

      # 健康检查
      livenessProbe:
        httpGet:
          path: /health/live
          port: 8080
        initialDelaySeconds: 30
        periodSeconds: 10

      readinessProbe:
        httpGet:
          path: /health/ready
          port: 8080
        initialDelaySeconds: 5
        periodSeconds: 5

      # 安全上下文
      volumeMounts:
      - name: data
        mountPath: /data
        readOnly: true  # 只读挂载

  volumes:
  - name: data
    emptyDir: {}
```

## 三、网络安全

### 3.1 Network Policy

```yaml
# Kubernetes Network Policy
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: vector-search-policy
spec:
  podSelector:
    matchLabels:
      app: vector-search

  policyTypes:
  - Ingress
  - Egress

  # Ingress: 入站流量
  ingress:
  # 只允许来自API Gateway的流量
  - from:
    - podSelector:
        matchLabels:
          app: api-gateway
    ports:
    - protocol: TCP
      port: 8080

  # Egress: 出站流量
  egress:
  # 允许DNS查询
  - to:
    - namespaceSelector:
        matchLabels:
          name: kube-system
    ports:
    - protocol: UDP
      port: 53

  # 允许访问数据库
  - to:
    - podSelector:
        matchLabels:
          app: postgres
    ports:
    - protocol: TCP
      port: 5432

  # 允许访问外部API
  - to:
    - namespaceSelector: {}
    ports:
    - protocol: TCP
      port: 443

  # 默认拒绝所有其他流量
```

### 3.2 TLS配置

```cpp
namespace TLS {

    // TLS配置最佳实践
    class TLSConfig {
    public:
        /*
        ------------------------------------------------
        TLS安全配置:
        ------------------------------------------------

        1. 协议版本
        - 禁用SSLv2, SSLv3
        - 禁用TLS 1.0, 1.1
        - 只使用TLS 1.2, 1.3

        2. 密码套件
        - 使用强密码套件
        - 禁用弱套件 (RC4, DES, 3DES)
        - 优先使用AEAD (AES-GCM)

        3. 证书
        - 使用ECDSA (性能更好)
        - 至少2048位RSA
        - 有效期<1年

        4. HSTS
        - Strict-Transport-Security
        - max-age=31536000
        - includeSubDomains

        5. OCSP Stapling
        - 在线证书状态
        - 加速握手
        */

        // Nginx TLS配置
        std::string GetNginxTLSConfig() {
            return R"(
server {
    listen 443 ssl http2;

    # 证书
    ssl_certificate /etc/tls/cert.pem;
    ssl_certificate_key /etc/tls/key.pem;

    # 协议
    ssl_protocols TLSv1.2 TLSv1.3;

    # 密码套件
    ssl_ciphers 'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384';
    ssl_prefer_server_ciphers off;

    # DH参数
    ssl_dhparam /etc/tls/dhparam.pem;

    # 会话缓存
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # OCSP Stapling
    ssl_stapling on;
    ssl_stapling_verify on;

    # HSTS
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;

    # 安全头
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Content-Security-Policy "default-src 'self'" always;

    location / {
        # ...
    }
}
            )";
        }
    };

}
```

## 四、运行时安全

### 4.1 Falco安全监控

```yaml
# Falco: 云原生运行时安全

# 检测规则示例
- rule: Shell in container
  desc: Detect shell spawn in container
  condition: >
    spawned_process.name in (bash, sh, zsh, tcsh)
    and container
  output: >
    Shell spawned in container (user=%user.name container_id=%container.id shell=%spawned_process.name parent=%proc.pname cmdline=%proc.cmdline)

- rule: Unexpected file access
  desc: Detect unexpected file access
  condition: >
    open_read fd.type in (file, directory)
    and fd.name in (/etc/shadow, /etc/passwd, /root/.ssh, /var/log/auth.log)
    and container
  output: >
    Unexpected file access (user=%user.name container_id=%container.id file=%fd.name)

- rule: Unauthorized process
  desc: Detect unauthorized binary execution
  condition: >
    spawned_process.name in (nc, netcat, tcpdump, wireshark, tcpflow)
    and container
  output: >
    Network tool spawned (user=%user.name container_id=%container.id tool=%spawned_process.name)

# 告警集成
falco --output json | jq -c '. | select(.priority == "Critical") | .output' | while read event; do
  curl -X POST https://hooks.slack.com/services/YOUR/WEBHOOK \
    -H "Content-Type: application/json" \
    -d "{\"text\": \"Falco Alert: $event\"}"
done
```

## 五、安全扫描

### 5.1 容器镜像扫描

```bash
# Trivy: 全功能安全扫描器

# 1. 扫描镜像漏洞
trivy image vector-search:v1.0

# 2. 扫描文件系统
trivy fs /path/to/vector-search

# 3. 扫描配置
trivy config ./deployment.yaml

# 4. 只报告HIGH/CRITICAL漏洞
trivy image --severity HIGH,CRITICAL vector-search:v1.0

# 5. 输出JSON格式
trivy image -f json vector-search:v1.0 > scan-results.json

# 6. 在CI中集成
# 在GitHub Actions中:
- name: Run Trivy vulnerability scanner
  uses: aquasecurity/trivy-action@master
  with:
    image-ref: vector-search:v1.0
    format: 'sarif'
    output: 'trivy-results.sarif'

# 7. 设置失败阈值
- name: Check vulnerabilities
  run: |
    CRITICAL=$(trivy image --exit-code 0 --severity CRITICAL vector-search:v1.0 -o json | jq '.Results | length')
    if [ $CRITICAL -gt 0 ]; then
      echo "Found $CRITICAL critical vulnerabilities"
      exit 1
    fi
```

### 5.2 代码安全扫描

```bash
# SonarQube: 代码质量和安全扫描

# 1. 扫描C++代码
sonar-scanner \
  -Dsonar.projectKey=vector-search \
  -Dsonar.sources=src/ \
  -Dsonar.host.url=http://sonarqube:9000 \
  -Dsonar.login=admin=admin \
  -Dsonar.password=admin

# 2. 安全规则集 (Quality Profile)
# cpp: Sonar way
# Security Hotspot: Enabled

# 3. 在CI中集成
- name: SonarQube Scan
  run: |
    sonar-scanner \
      -Dsonar.projectKey=${{ secrets.SONAR_PROJECT_KEY }} \
      -Dsonar.host.url=${{ secrets.SONAR_HOST_URL }}

# 4. Quality Gate
# 新代码覆盖率: < 80% → 失败
# 新代码安全热点: > 0 → 失败
# 代码异味: > 5% → 失败
```

## 六、课程总结

### 关键要点

1. **安全基线**: CIS Benchmark、最小权限
2. **容器安全**: 最小镜像、非root、只读
3. **网络安全**: Network Policy、TLS、防火墙
4. **运行时安全**: Falco监控、审计日志
5. **安全扫描**: Trivy、SonarQube

### 安全检查清单

- [ ] 定期更新系统补丁
- [ ] 扫描容器镜像漏洞
- [ ] 扫描代码安全问题
- [ ] 配置Network Policy
- [ ] 启用Falco监控
- [ ] 配置日志审计
- [ ] 实施RBAC
- [ ] 定期安全审计

### DevSecOps流程

```
Code → Scan → Build → Test → Scan → Deploy → Monitor
   ↑                                          ↓
   └──────────────── Vulnerability Fix ────────┘
```

### 扩展资源

- [CIS Benchmarks](https://www.cisecurity.org/cis-benchmarks)
- [Falco](https://falco.org/)
- [Trivy](https://aquasecurity.github.io/trivy/)
- [NSA Kubernetes Hardening](https://www.nsa.gov/ia/mitigation-recommendation/tr-21-0095-2018)

---

**课程提醒**: 安全是持续的过程，不是一次性的任务。建议采用"纵深防御"策略：多层安全控制、最小权限原则、持续监控审计。记住：安全是每个人的责任。

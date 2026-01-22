# 云原生部署 - Kubernetes与DevOps实践

## 课程目标

通过本课程，你将：
1. 掌握容器化技术
2. 学习Kubernetes部署
3. 理解CI/CD流水线
4. 实战：构建云原生向量搜索服务

## 一、容器化部署

### 1.1 Docker优化

```dockerfile
# 多阶段构建优化Dockerfile

# 阶段1: 构建
FROM ubuntu:22.04 AS builder

# 安装构建依赖
RUN apt-get update && apt-get install -y \
    build-essential \
    cmake \
    git \
    libboost-all-dev \
    libaio-dev \
    libnuma-dev \
    rdma-core \
    && rm -rf /var/lib/apt/lists/*

# 克隆代码
WORKDIR /app
COPY . .

# 构建Release版本
RUN mkdir build && cd build && \
    cmake -DCMAKE_BUILD_TYPE=Release \
          -DUSE_GPU=OFF \
          -DUSE_SPDK=ON \
          .. && \
    make -j$(nproc)

# 阶段2: 运行时
FROM ubuntu:22.04 AS runtime

# 只安装运行时依赖
RUN apt-get update && apt-get install -y \
    libaio1 \
    libnuma1 \
    rdma-core \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# 复制构建产物
COPY --from=builder /app/build/Release /app/bin

# 设置hugepages挂载
VOLUME ["/dev/hugepages"]

# 暴露端口
EXPOSE 8000 8001

# 健康检查
HEALTHCHECK --interval=30s --timeout=3s \
  CMD curl -f http://localhost:8000/health || exit 1

# 非root用户
RUN useradd -m -u 1000 sptag
USER sptag

# 启动服务
CMD ["/app/bin/SPTAGService", "--config", "/etc/sptag/config.json"]

/*
优化要点:
1. 多阶段构建: 减小镜像大小
2. .dockerignore: 排除不需要的文件
3. 层缓存: 将不常变化的层放前面
4. 最小化依赖: 只安装运行时需要
5. 非root用户: 提升安全性
*/
```

### 1.2 Docker Compose编排

```yaml
# docker-compose.yml
version: '3.8'

services:
  # 主服务
  sptag-search:
    build:
      context: .
      dockerfile: Dockerfile
    image: sptag:latest
    container_name: sptag-search
    ports:
      - "8000:8000"
      - "8001:8001"
    volumes:
      - /dev/hugepages:/dev/hugepages
      - ./data:/data
      - ./config:/etc/sptag:ro
    environment:
      - SPTAG_CONFIG=/etc/sptag/config.json
      - OMP_NUM_THREADS=16
    devices:
      - /dev/infiniband:/dev/infiniband  # RDMA
    privileged: true  # SPDK需要
    cap_add:
      - IPC_LOCK
      - SYS_ADMIN
    deploy:
      resources:
        limits:
          memory: 64G
          cpus: '16'
    restart: unless-stopped

  # Sidecar: 监控
  prometheus-exporter:
    image: prom/prometheus-exporter:latest
    container_name: sptag-exporter
    ports:
      - "9090:9090"
    volumes:
      - /proc:/host/proc:ro
      - /sys:/host/sys:ro
    command:
      - '--path.procfs=/host/proc'
      - '--path.sysfs=/host/sys'
    restart: unless-stopped

  # Sidecar: 日志
  fluentd:
    image: fluent/fluentd:v1.16-1
    container_name: sptag-logs
    volumes:
      - ./fluentd/conf:/fluentd/etc:ro
      - /var/log:/var/log:ro
    restart: unless-stopped

volumes:
  data:
  config:

networks:
  default:
    driver: bridge
```

## 二、Kubernetes部署

### 2.1 核心资源

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  replicas: 3  # 初始副本数
  selector:
    matchLabels:
      app: sptag-search
  template:
    metadata:
      labels:
        app: sptag-search
        version: v1.0
    spec:
      # 亲和性: 调度到特定节点
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
            - matchExpressions:
              - key: node-role.kubernetes.io/feature-node
                operator: In
                values:
                - "true"  # 只调度到有特性节点的节点
        preferredDuringSchedulingIgnoredDuringExecution:
          weight: 100
          preference:
            - matchExpressions:
              - key: sptag.node
                operator: In
                values:
                - "optimized"  # 优先调度到优化节点

      # 容器配置
      containers:
      - name: sptag
        image: sptag:v1.0
        ports:
        - name: grpc
          containerPort: 8000
          protocol: TCP
        - name: http
          containerPort: 8001
          protocol: TCP

        # 资源限制
        resources:
          requests:
            memory: "32Gi"
            cpu: "8"
          limits:
            memory: "64Gi"
            cpu: "16"

        # 环境变量
        env:
        - name: SPTAG_INDEX_PATH
          value: "/data/index"
        - name: SPTAG_THREAD_POOL_SIZE
          value: "32"
        - name: OMP_NUM_THREADS
          valueFrom:
            configMapKeyRef:
              name: sptag-config
              key: num_threads

        # 挂载卷
        volumeMounts:
        - name: data
          mountPath: /data
        - name: hugepages
          mountPath: /dev/hugepages

        # 健康检查
        livenessProbe:
          httpGet:
            path: /health
            port: 8001
          initialDelaySeconds: 30
          periodSeconds: 10
          timeoutSeconds: 5
          failureThreshold: 3

        readinessProbe:
          httpGet:
            path: /ready
            port: 8001
          initialDelaySeconds: 10
          periodSeconds: 5
          timeoutSeconds: 3
          failureThreshold: 1

      # 卷
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: sptag-data-pvc
      - name: hugepages
        hostPath:
          path: /dev/hugepages
          type: Directory

      # HPA (水平自动扩缩容)
      # 详见下文
---
apiVersion: v1
kind: Service
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  type: ClusterIP
  selector:
    app: sptag-search
  ports:
  - name: grpc
    port: 8000
    targetPort: 8000
    protocol: TCP
  - name: http
    port: 8001
    targetPort: 8001
    protocol: TCP
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: sptag-data-pvc
  namespace: vector-search
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 500Gi
  storageClassName: ssd-ssd  # 使用SSD存储类
```

### 2.2 水平自动扩缩容 (HPA)

```yaml
# hpa.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sptag-search-hpa
  namespace: vector-search
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sptag-search

  # 最小/最大副本数
  minReplicas: 3
  maxReplicas: 100

  # 指标
  metrics:
  # CPU使用率
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70

  # 内存使用率
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80

  # 自定义指标 (QPS)
  - type: Pods
    pods:
      metric:
        name: search_qps_per_pod
      target:
        type: AverageValue
        averageValue: 5000

  # 行为
  behavior:
    scaleDown:
      stabilizationWindowSeconds: 300
      policies:
      - type: Percent
        value: 50
        periodSeconds: 60
      - type: Pods
        value: 10
        periodSeconds: 60
    scaleUp:
      stabilizationWindowSeconds: 60
      policies:
      - type: Percent
        value: 100
        periodSeconds: 30
      - type: Pods
        value: 5
        periodSeconds: 30

/*
扩缩容策略:
- CPU > 70%: 扩容
- QPS > 5000/pod: 扩容
- 冷却时间: 缩容后5分钟才能再缩容
- 快速扩容: 每次增加100%或5个pod
- 缓慢缩容: 每次减少50%或10个pod
*/
```

### 2.3 StatefulSet部署

```yaml
# statefulset.yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  serviceName: sptag-search-headless
  replicas: 3
  selector:
    matchLabels:
      app: sptag-search
  template:
    metadata:
      labels:
        app: sptag-search
    spec:
      containers:
      - name: sptag
        image: sptag:v1.0
        ports:
        - containerPort: 8000
          name: grpc

        env:
        - name: POD_NAME
          valueFrom:
            fieldRef:
              fieldPath: metadata.name
        - name: POD_NAMESPACE
          valueFrom:
            fieldRef:
              fieldPath: metadata.namespace

        volumeMounts:
        - name: data
          mountPath: /data

  volumeClaimTemplates:
  - metadata:
      name: data
    spec:
      accessModes: [ "ReadWriteOnce" ]
      storageClassName: ssd-ssd
      resources:
        requests:
          storage: 500Gi

/*
StatefulSet特点:
- 稳定的网络标识
- 有序的部署和扩缩容
- 稳定的持久化存储
- 适合有状态的应用 (如分布式索引)
*/
```

## 三、服务网格

### 3.1 Istio配置

```yaml
# istio.yaml
apiVersion: v1
kind: Service
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  ports:
  - port: 8000
    name: grpc
  selector:
    app: sptag-search
---
apiVersion: networking.istio.io/v1beta1
kind: VirtualService
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  hosts:
  - sptag-search
  http:
  - match:
    - uri:
        prefix: /v1/search
    route:
    - destination:
        host: sptag-search
        subset: v1  # 金丝雀发布
      weight: 90
    - destination:
        host: sptag-search
        subset: v2
      weight: 10
    retries:
      attempts: 3
      perTryTimeout: 1s
    timeout: 5s
---
apiVersion: networking.istio.io/v1beta1
kind: DestinationRule
metadata:
  name: sptag-search
  namespace: vector-search
spec:
  host: sptag-search
  subsets:
  - name: v1
    labels:
      version: v1.0
  - name: v2
    labels:
      version: v2.0
  trafficPolicy:
    loadBalancer:
      simple: LEAST_CONN
---
apiVersion: networking.istio.io/v1beta1
kind: EnvoyFilter
metadata:
  name: sptag-fault-injection
  namespace: vector-search
spec:
  workloadSelector:
    labels:
      app: sptag-search
  configPatches:
  - applyTo: HTTP_FILTER
    match:
      context: GATEWAY
      listener:
        filterChain:
          filter:
            name: envoy.filters.http.fault
    patch:
      operation: INSERT_BEFORE
      value:
        name: envoy.fault
        typed_config:
          "@type": type.googleapis.com/envoy.extensions.filters.http.fault.v3.FaultConfig
          delay:
            header_delay: 5ms
            percentage:
              numerator: 10  # 10%的请求延迟5ms (故障注入)
          abort:
            http_status: 503
            percentage:
              numerator: 1   # 1%的请求返回503
```

## 四、CI/CD流水线

### 4.1 GitOps实践

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production

on:
  push:
    branches: [main]

env:
  REGISTRY: ghcr.io
  IMAGE_NAME: ${{ github.repository }}/sptag

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
    - name: Checkout code
      uses: actions/checkout@v3

    - name: Set up Docker Buildx
      uses: docker/setup-buildx-action@v2

    - name: Log in to Container Registry
      uses: docker/login-action@v2
      with:
        registry: ${{ env.REGISTRY }}
        username: ${{ github.actor }}
        password: ${{ secrets.GITHUB_TOKEN }}

    - name: Build and push Docker image
      uses: docker/build-push-action@v3
      with:
        context: .
        push: true
        tags: |
          ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:latest
          ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }}

    - name: Run tests
      run: |
        docker run --rm ${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }} \
          /app/bin/SPTAGTest --unittest

  deploy-to-staging:
    needs: build-and-push
    runs-on: ubuntu-latest
    environment:
      KUBECONFIG: ${{ secrets.KUBE_CONFIG_STAGING }}
    steps:
    - name: Deploy to staging
      run: |
        kubectl set image deployment/sptag-search \
          sptag=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }} \
          --namespace=staging

        kubectl rollout status deployment/sptag-search --namespace=staging

    - name: Run integration tests
      run: |
        ./scripts/integration-test.sh staging

  deploy-to-production:
    needs: deploy-to-staging
    runs-on: ubuntu-latest
    environment:
      KUBECONFIG: ${{ secrets.KUBE_CONFIG_PROD }}
    steps:
    - name: Deploy to production
      run: |
        # 金丝雀发布: 10%流量到新版本
        kubectl patch deployment sptag-search \
          -p '{"spec":{"template":{"spec":{"containers":[{"name":"sptag","env":[{"name":"VERSION","value":"${{ github.sha }}"}]}]}}}}' \
          --namespace=production

        # 等待5分钟观察
        sleep 300

        # 检查指标
        ERROR_RATE=$(kubectl exec -n production deployment/sptag-search -- \
          curl -s http://localhost:8001/metrics | grep error_rate)

        if (( $(echo "$ERROR_RATE < 0.01" | bc -l) )); then
          echo "Deployment successful, routing 100% traffic"

          # 切换全部流量
          kubectl set image deployment/sptag-search \
            sptag=${{ env.REGISTRY }}/${{ env.IMAGE_NAME }}:${{ github.sha }} \
            --namespace=production
        else
          echo "Deployment failed, rolling back"

          # 回滚
          kubectl rollout undo deployment/sptag-search --namespace=production
          exit 1
        fi

    - name: Notify on success
      if: success()
      uses: 8398a7/action-slack@v3
      with:
        status: custom
        custom_payload: |
          {
            "text": "✅ SPTAG v${{ github.sha }} deployed to production"
          }

    - name: Notify on failure
      if: failure()
      uses: 8398a7/action-slack@v3
      with:
        status: custom
        custom_payload: |
          {
            "text": "❌ Deployment failed for commit ${{ github.sha }}"
          }
```

### 4.2 Helm Chart

```yaml
# Chart.yaml
apiVersion: v2
name: sptag
description: A Helm chart for SPTAG vector search
type: application
version: 1.0.0
appVersion: "1.0.0"

# values.yaml
replicaCount: 3

image:
  repository: sptag
  pullPolicy: IfNotPresent
  tag: "latest"

service:
  type: ClusterIP
  port: 8000

ingress:
  enabled: true
  className: nginx
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
  hosts:
    - host: search.example.com
      paths:
        - path: /
          pathType: Prefix

resources:
  limits:
    cpu: 16
    memory: 64Gi
  requests:
    cpu: 8
    memory: 32Gi

autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 100
  targetCPUUtilizationPercentage: 70
  targetMemoryUtilizationPercentage: 80

persistence:
  enabled: true
  size: 500Gi
  storageClass: ssd-ssd

# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: {{ include "sptag.fullname" . }}
  labels:
    {{- include "sptag.labels" . | nindent 4 }}
spec:
  replicas: {{ .Values.replicaCount }}
  selector:
    matchLabels:
      {{- include "sptag.selectorLabels" . | nindent 6 }}
  template:
    metadata:
      labels:
        {{- include "sptag.selectorLabels" . | nindent 8 }}
    spec:
      containers:
      - name: {{ .Chart.Name }}
        securityContext:
          {{- toYaml .Values.securityContext | nindent 12 }}
        image: "{{ .Values.image.repository }}:{{ .Values.image.tag | default .Chart.AppVersion }}"
        imagePullPolicy: {{ .Values.image.pullPolicy }}
        ports:
        - name: http
          containerPort: {{ .Values.service.port }}
          protocol: TCP
        livenessProbe:
          {{- toYaml .Values.livenessProbe | nindent 12 }}
        readinessProbe:
          {{- toYaml .Values.readinessProbe | nindent 12 }}
        resources:
          {{- toYaml .Values.resources | nindent 12 }}
        volumeMounts:
        - name: data
          mountPath: /data
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: {{ include "sptag.fullname" . }}-data
```

## 五、可观测性

### 5.1 Prometheus监控

```yaml
# prometheus.yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: prometheus-config
  namespace: monitoring
data:
  prometheus.yml: |
    global:
      scrape_interval: 15s

    scrape_configs:
    - job_name: 'sptag-search'
      kubernetes_sd_configs:
      - role: pod
      namespaces:
        names:
        - vector-search

      relabel_configs:
      - source_labels: [__meta_kubernetes_pod_label_app]
        regex: 'sptag-search'
        action: keep

      - source_labels: [__meta_kubernetes_pod_name]
        target_label: pod

      - source_labels: [__address__]
        target_label: __address__

    - job_name: 'kubernetes-nodes'
      kubernetes_sd_configs:
      - role: node
      relabel_configs:
      - source_labels: [__address__]
        regex: '(.*):10250'
        replacement: '${1}:9100'
        target_label: __address__

    - job_name: 'kubernetes-pods'
      kubernetes_sd_configs:
      - role: pod
      relabel_configs:
      - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_scrape]
        action: keep
        regex: true
      - source_labels: [__meta_kubernetes_pod_annotation_prometheus_io_scrape]
        action: labelmap
        regex: __meta_kubernetes_pod_label_(.+)
        replacement: $1

---
apiVersion: v1
kind: Service
metadata:
  name: prometheus
  namespace: monitoring
spec:
  ports:
  - port: 9090
    targetPort: 9090
  selector:
    app: prometheus

---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: prometheus
  namespace: monitoring
spec:
  replicas: 1
  selector:
    matchLabels:
      app: prometheus
  template:
    metadata:
      labels:
        app: prometheus
    spec:
      serviceAccountName: prometheus
      containers:
      - name: prometheus
        image: prom/prometheus:latest
        args:
        - '--config.file=/etc/prometheus/prometheus.yml'
        - '--storage.tsdb.path=/prometheus'
        - '--web.console.libraries=/etc/prometheus/console_libraries'
        - '--web.console.templates=/etc/prometheus/consoles'
        - '--storage.tsdb.retention.time=15d'
        - '--web.enable-lifecycle'
        ports:
        - containerPort: 9090
        volumeMounts:
        - name: config
          mountPath: /etc/prometheus
        - name: storage
          mountPath: /prometheus
        livenessProbe:
          httpGet:
            path: /-/healthy
            port: 9090
          initialDelaySeconds: 30
        readinessProbe:
          httpGet:
            path: /-/ready
            port: 9090
          initialDelaySeconds: 30
      volumes:
      - name: config
        configMap:
          name: prometheus-config
      - name: storage
        emptyDir: {}
```

### 5.2 Grafana仪表盘

```json
{
  "dashboard": {
    "title": "SPTAG Performance",
    "panels": [
      {
        "title": "QPS",
        "targets": [
          {
            "expr": "rate(search_requests_total[1m])",
            "legendFormat": "QPS"
          }
        ]
      },
      {
        "title": "P99 Latency",
        "targets": [
          {
            "expr": "histogram_quantile(0.99, sum(rate(search_latency_bucket[5m])) by (le)",
            "legendFormat": "P99"
          }
        ]
      },
      {
        "title": "Cache Hit Rate",
        "targets": [
          {
            "expr": "cache_hits / (cache_hits + cache_misses)",
            "legendFormat": "Hit Rate"
          }
        ]
      },
      {
        "title": "Memory Usage",
        "targets": [
          {
            "expr": "container_memory_working_set_bytes / container_spec_memory_limit_bytes",
            "legendFormat": "Memory"
          }
        ]
      },
      {
        "title": "CPU Usage",
        "targets": [
          {
            "expr": "rate(process_cpu_seconds_total[1m])",
            "legendFormat": "CPU"
          }
        ]
      }
    ]
  }
}
```

## 六、实战练习

### 练习1: 部署到Kubernetes

```bash
#!/bin/bash
# deploy.sh

# 构建镜像
docker build -t sptag:v1.0 .

# 推送到registry
docker tag sptag:v1.0 registry.example.com/sptag:v1.0
docker push registry.example.com/sptag:v1.0

# 部署
kubectl apply -f k8s/

# 验证
kubectl rollout status deployment/sptag-search
```

### 练习2: 配置HPA

```yaml
# 创建HPA
kubectl autoscale deployment sptag-search \
  --min=3 \
  --max=100 \
  --cpu-percent=70 \
  --memory-percent=80
```

### 练习3: 监控告警

```yaml
# alerting.yaml
groups:
- name: sptag
  rules:
  - alert: HighLatency
    expr: histogram_quantile(0.99, rate(search_latency_bucket[5m])) > 0.1
    for: 5m
    annotations:
      summary: "High P99 latency detected"

  - alert: LowHitRate
    expr: cache_hits / (cache_hits + cache_misses) < 0.8
    for: 10m
    annotations:
      summary: "Cache hit rate below 80%"
```

## 七、总结

### 关键要点

1. **容器化**简化部署
2. **Kubernetes**提供弹性
3. **服务网格**增强可观测性
4. **CI/CD**自动化交付
5. **监控告警**保障稳定性

### 云原生成熟度模型

```markdown
## Cloud Native Maturity

Level 1: 容器化
- Docker化应用
- 基础编排

Level 2: 编排与自动化
- Kubernetes部署
- 基础HPA

Level 3: 可观测性
- 监控告警
- 日志聚合
- 分布式追踪

Level 4: 持续交付
- CI/CD流水线
- GitOps
- 自动化测试

Level 5: 云原生
- 微服务
- 服务网格
- 弹性伸缩
```

### 扩展资源

- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [Istio Service Mesh](https://istio.io/)
- [Prometheus Monitoring](https://prometheus.io/)

---

**课程提醒**: 云原生是现代部署的标准。掌握Kubernetes和DevOps实践，你的系统就能在云上高效运行。

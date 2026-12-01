# SailCompass 华为云部署指南（M6a 预设）

> 本文只包含**可复制的命令与配置模板**，不含任何真实凭据。
> 所有 AK/SK、数据库密码、证书和模型 Key 都由「人工凭据」在目标环境注入，
> **禁止提交到仓库**（`.env` 已被 `.gitignore` / `.dockerignore` 忽略）。
> 区域、规格、镜像地址与产品能力以华为云控制台及官方文档为准；标「待人工核对」的
> 命令须在对应区域的控制台核对后再执行。真实云部署不在 M6a 范围（留 M6b）。

## 0. 通用变量

```bash
export REGION=cn-north-4                      # 待人工核对：选择业务所在区域
export SWR_ENDPOINT=swr.${REGION}.myhuaweicloud.com
export SWR_ORG=sailcompass
export TAG=m6a
export IMAGE=${SWR_ENDPOINT}/${SWR_ORG}/sailcompass:${TAG}
# 以下凭据只从环境变量注入，勿写入脚本或镜像
# export AK=<你的 AK>  SK=<你的 SK>
```

应用关键环境变量（写入 `.env`，参考仓库根 `.env.example`）：

| 变量 | 说明 |
| --- | --- |
| `API_BASE_URL` / `API_KEY` / `MODEL` | 文本模型（OpenAI 兼容端点） |
| `HUAWEICLOUD_BASE_URL` / `HUAWEICLOUD_API_KEY` / `HUAWEICLOUD_MODEL` | 华为云 ModelArts Studio（MaaS）预设，具体地址/模型待人工核对 |
| `SECURITY_APP_KEY` | 非空时写接口需带 `X-App-Key`，线上必须设置 |
| `SECURITY_CORS_ORIGINS` | 逗号分隔的来源白名单，线上填正式域名，禁止 `*` |
| `SECURITY_RATE_LIMIT` | `<llm>/<other>` 每分钟限流，建议 `10/120` |
| `STORAGE_BACKEND` | `local` 或 `obs`；obs 缺凭据会回落 local 并打 WARN |
| `OBS_ENDPOINT` / `OBS_BUCKET` / `OBS_AK` / `OBS_SK` | OBS 凭据（§6） |
| `LLM_IMAGE_HOST_ALLOWLIST` | 生成图下载白名单域名（逗号分隔） |
| `DATABASE_URL` | 默认 SQLite；RDS/GaussDB 见 §5 |

## 1. 构建镜像并推送 SWR

```bash
# 仓库根目录执行；Dockerfile 要求构建上下文为仓库根
docker build -f deploy/Dockerfile -t sailcompass:${TAG} .
docker tag sailcompass:${TAG} ${IMAGE}
```

登录 SWR：在控制台「容器镜像服务 → 我的镜像 → 登录指令」复制长期登录指令（**待人工核对**，
不同区域指令格式有差异）。

```bash
docker login -u "${REGION}@${AK}" -p "${SK}" ${SWR_ENDPOINT}
docker push ${IMAGE}
```

## 2. 路径 A：ECS + Docker Compose（单机最快）

```bash
# 1) 购买 ECS（建议 4 vCPU / 8 GiB，同 VPC 内可访问 RDS/OBS）
#    Ubuntu：apt / CentOS：yum，命令以官方安装文档为准（待人工核对）
sudo apt-get update && sudo apt-get install -y docker.io docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER" && newgrp docker

# 2) 上传/拉取代码到 /opt/sailcompass
sudo mkdir -p /opt/sailcompass && sudo chown "$USER" /opt/sailcompass
#   git clone <你的仓库> /opt/sailcompass  或  scp/制品下载
cd /opt/sailcompass

# 3) 准备环境变量（不要提交 .env）
cp .env.example .env && vi .env

# 4) 启动（方式一：使用 SWR 镜像）
SAILCOMPASS_IMAGE=${IMAGE} docker compose -f deploy/docker-compose.yml pull app
SAILCOMPASS_IMAGE=${IMAGE} docker compose -f deploy/docker-compose.yml up -d

#    方式二：本地构建
#    docker compose -f deploy/docker-compose.yml up -d --build

# 5) 验证
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/metrics | head -n 20
docker compose -f deploy/docker-compose.yml ps
```

数据持久化在两个命名卷：`sailcompass-data`（SQLite `/app/data`）与
`sailcompass-generated`（生图 `/app/frontend/generated`）。安全组**只放通** ELB 回源端口，
不要把 8000 直接暴露公网。

## 3. 路径 B：CCE 容器集群

```bash
# 1) 创建 CCE 集群（Turbo 或标准），获取 kubectl 配置（控制台下载 kubeconfig）
mkdir -p ~/.kube && cp /path/to/kubeconfig ~/.kube/config && kubectl get nodes

# 2) 命名空间与凭据
kubectl create namespace sailcompass
kubectl -n sailcompass create secret generic sailcompass-env --from-env-file=.env
kubectl -n sailcompass create secret docker-registry swr-cred \
  --docker-server=${SWR_ENDPOINT} \
  --docker-username="${REGION}@${AK}" \
  --docker-password="${SK}"

# 3) 工作负载（DATABASE_URL 走 §5 RDS/GaussDB；卷用 EVS/SFS，StorageClass 待人工核对）
kubectl -n sailcompass apply -f - <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: sailcompass
spec:
  replicas: 2
  selector:
    matchLabels:
      app: sailcompass
  template:
    metadata:
      labels:
        app: sailcompass
    spec:
      imagePullSecrets:
        - name: swr-cred
      securityContext:
        runAsNonRoot: true
        runAsUser: 1000
      containers:
        - name: app
          image: ${IMAGE}
          ports:
            - containerPort: 8000
          envFrom:
            - secretRef:
                name: sailcompass-env

          readinessProbe:
            httpGet:
              path: /api/v1/health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 10
          livenessProbe:
            httpGet:
              path: /api/v1/health
              port: 8000
            initialDelaySeconds: 30
            periodSeconds: 30
          volumeMounts:
            - name: data
              mountPath: /app/data
      volumes:
        - name: data
          emptyDir: {}
---
apiVersion: v1
kind: Service
metadata:
  name: sailcompass
spec:
  selector:
    app: sailcompass
  ports:
    - port: 8000
      targetPort: 8000
EOF

kubectl -n sailcompass get pods -w
```

> 多副本共享 SQLite 会冲突：CCE 多副本必须切 RDS for PostgreSQL / GaussDB（§5），
> 并把 `/app/data` 换成 SFS/EVS PVC。`emptyDir` 仅为单副本验证用示例。

## 4. ELB + HTTPS

1. 在「云证书管理服务 SCM」申请/上传域名证书，记录证书 ID。
2. ECS 路径：创建 ELB（共享型/独享型均可），添加 **HTTPS:443** 监听器并绑定证书，
   后端服务器组指向 ECS:8000，健康检查路径 `/api/v1/health`。
3. CCE 路径：使用 Ingress 对接 ELB（annotations 以 CCE 控制台生成的模板为准，**待人工核对**）：

```bash
kubectl -n sailcompass apply -f - <<EOF
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: sailcompass
  annotations:
    kubernetes.io/elb.class: union
    kubernetes.io/elb.port: "443"
    kubernetes.io/elb.tls-certificate-ids: "<证书ID，待人工核对>"
spec:
  tls:
    - hosts: ["sail.example.com"]
      secretName: sail-tls
  rules:
    - host: sail.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: sailcompass
                port:
                  number: 8000
EOF
```

4. 应用侧收尾：`SECURITY_CORS_ORIGINS=https://sail.example.com`（不要 `*`）。
   ELB 会透传 `X-Forwarded-For`，限流按首段 IP 计数。

## 5. RDS for PostgreSQL / GaussDB

```bash
# RDS for PostgreSQL：与 app 同 VPC，安全组放通 5432（仅应用侧网段）
psql "host=<rds_host> port=5432 dbname=sailcompass user=sailcompass sslmode=require" -c "select 1"
```

`.env` 中改为：

```bash
DATABASE_URL=postgresql+psycopg://sailcompass:<密码>@<rds_host>:5432/sailcompass?sslmode=require
```

- 当前 `backend/requirements.txt` 未包含 `psycopg`，切换前需在镜像中补装
  `psycopg[binary]`（M6b 处理；**待人工核对**驱动版本与 `sqlmodel` 兼容性）。
- GaussDB：优先使用官方推荐的 openGauss 兼容连接串；连接串格式与驱动以
  GaussDB 官方文档为准（**待人工核对**）。
- 建表由应用启动时 `init_db` 完成；若线上关闭自动建表，需在发布任务中执行一次迁移。

## 6. OBS 对象存储

```bash
# 创建桶（也可在控制台创建；区域与 app 同区，权限私有）
obsutil mb obs://sailcompass-assets-${REGION}
# 上传自检（可选）
obsutil ls obs://sailcompass-assets-${REGION}
```

```bash
# .env
STORAGE_BACKEND=obs
OBS_ENDPOINT=https://obs.${REGION}.myhuaweicloud.com
OBS_BUCKET=sailcompass-assets-${REGION}
OBS_AK=<子用户 AK>       # 仅授予该桶 obs:object:PutObject/GetObject
OBS_SK=<子用户 SK>
```

- **勿使用主账号 AK/SK**；缺任一凭据时后端会回落 `local` 并打 WARN 日志。
- 校验：调用一次生图接口后确认 `image_asset.storage == "obs"`，并可在桶内看到对象。

## 7. AOM / LTS 日志与指标

- **ECS**：在 LTS「主机管理 → 安装 ICAgent」按控制台生成命令安装（**待人工核对**下载地址）：

  ```bash
  # 示例：以控制台生成的命令为准
  cd /tmp && wget <ICAgent 安装包地址，控制台复制> \
    && tar -zxvf ICAgent_linux.tar.gz && sudo bash install.sh
  ```

  采集路径建议：`/var/lib/docker/containers/**/*-json.log`（容器 stdout）与
  `/opt/sailcompass/logs/**/*.log`（如启用文件日志）。
- **CCE**：在集群「插件管理」安装云原生日志插件，选择日志组/日志流后自动采集 Pod 日志。
- **AOM**：为 `https://<域名>/api/v1/metrics` 配置采集（ECS 用 exporter/脚本，CCE 用
  PodMonitor，均**待人工核对**），重点告警：
  - `sailcompass_requests_total` 5xx 比例；
  - `sailcompass_llm_latency_seconds` P95；
  - `sailcompass_tasks{status="failed"}` 持续增长。

## 8. CodeArts Pipeline → SWR → Deploy

1. 「代码托管」关联仓库，新建流水线，阶段依次为 **构建 → 推送 SWR → 部署**。
2. 凭据用「服务扩展点」管理（SWR / CCE / 主机组），**流水线脚本中不出现 AK/SK 明文**。
3. 构建阶段 Shell：

   ```bash
   docker build -f deploy/Dockerfile -t ${IMAGE} .
   docker push ${IMAGE}
   ```

   推荐流水线变量：`IMAGE=${SWR_ENDPOINT}/${SWR_ORG}/sailcompass:${PIPELINE_RUN_ID}`。
4. 部署阶段：
   - CCE：选「Kubernetes 部署」任务，命名空间 `sailcompass`、工作负载 `sailcompass`、
     镜像填 `${IMAGE}`。
   - ECS：选「主机部署」任务，目标主机组执行：

     ```bash
     cd /opt/sailcompass \
       && SAILCOMPASS_IMAGE=${IMAGE} docker compose -f deploy/docker-compose.yml pull app \
       && SAILCOMPASS_IMAGE=${IMAGE} docker compose -f deploy/docker-compose.yml up -d
     ```

5. 发布后自动执行 §9 自检。

## 9. 上线自检

```bash
curl -fsS https://sail.example.com/api/v1/health
curl -fsS https://sail.example.com/api/v1/metrics | grep -E "^sailcompass_(requests|llm|tasks)"
# 压测：默认演示模式（X-Force-Mode: demo）
python backend/scripts/loadtest.py --base-url https://sail.example.com --concurrency 10 --count 10
# 真实模式（会产生模型调用费用，按需执行）
LOADTEST_DEMO=0 python backend/scripts/loadtest.py --base-url https://sail.example.com
```

安全检查清单：

- [ ] `SECURITY_APP_KEY` 非空；写接口无 `X-App-Key` 返回 401；
- [ ] `SECURITY_CORS_ORIGINS` 为正式域名，不含 `*`；
- [ ] `SECURITY_RATE_LIMIT` 已配置（建议 `10/120`），超限返回 429；
- [ ] `STORAGE_BACKEND=obs` 且 `OBS_*` 由 Secret 注入，回落 local 时 WARN 已告警；
- [ ] `LLM_IMAGE_HOST_ALLOWLIST` 已收敛到实际图片域名；
- [ ] 容器以 uid 1000 非 root 运行，HTTPS 强制；
- [ ] 数据库为 RDS/GaussDB，多副本不再共享 SQLite；
- [ ] LTS/AOM 已采集日志与 `/api/v1/metrics` 指标。

> 需人工凭据，勿提交密钥：AK/SK、数据库密码、证书私钥、模型 Key 一律通过
> 控制台服务扩展点、K8s Secret 或 `.env`（不入库）注入。
# GoalGuardian 后台与混合 RAG 实施计划

## 1. 目标与定位

建设一个独立的中英双语 Web 管理后台，以及一套 Markdown 摄取、人工审核、pgvector 向量化、混合检索和 GRA 接入流程。

本系统定位为论文中的受控原型，实现真实的认证、审计、输入限制、来源追踪与错误恢复，但不扩展为企业级 CMS、多租户平台或临床知识系统。

总体架构：

```text
独立管理后台
Vue 3 + Vite + TypeScript + Element Plus
                   │
                   ▼
FastAPI Admin API
认证、反馈、文档、审核、配置、统计
                   │
          PostgreSQL + pgvector
                   │
      ┌────────────┴────────────┐
      ▼                         ▼
Markdown 摄取任务          混合检索服务
解析→Chunk→Embedding       词法 + Vector + RRF
      │                         │
      └────────────┬────────────┘
                   ▼
                  GRA
       注入有来源的审核知识内容
```

GRA 从共享 PostgreSQL 读取已发布 Chunk，不再依赖本地 `rag_corpus.json`。现有 `source_id`、检索结果契约和 `untrusted_data` 安全提示继续保留。

## 2. 后台功能范围

### 2.1 管理员认证

- 账户增加 `access_role`：`USER` 或 `ADMIN`，默认 `USER`。
- 继续使用现有 JWT 和 bcrypt 密码体系。
- 所有 `/api/v1/admin/**` 接口通过统一 `require_admin` 依赖检查数据库中的账号状态和角色。
- 后台不提供公开管理员注册。
- 提供交互式命令创建首个 ADMIN，密码不得出现在命令参数或日志中。
- 管理员页面支持查看管理员列表、创建 ADMIN、停用其他 ADMIN 和重置密码。
- 禁止管理员停用自己或最后一个有效 ADMIN。
- 不提供普通用户列表，也不允许管理员修改普通用户数据。

### 2.2 概览

显示以下匿名或聚合指标：

- 账户总数与近 7 日新增账户数；
- 各状态反馈数量；
- 各状态知识库文档数量；
- 已发布 Chunk 数量；
- 索引失败任务数；
- 近 7 日 RAG 检索次数；
- 无命中率；
- P95 检索耗时。

概览不显示普通用户身份、健康信息或原始查询。

### 2.3 反馈管理

现有反馈表增加：

- `status`：`PENDING`、`PROCESSING`、`RESOLVED`；
- `admin_note`；
- `handled_by`；
- `handled_at`；
- `update_time`。

后台支持列表、搜索、状态筛选、详情、状态更新和内部备注。不允许永久删除或修改原始反馈。

### 2.4 审计日志

记录以下操作：

- 管理员登录；
- 管理员创建、停用和密码重置；
- 反馈状态与备注更新；
- 文档上传、编辑、审核、索引、发布、归档；
- RAG 查询参数修改；
- 重建和任务重试。

日志包含操作者、动作、资源类型、资源 ID、结果、时间和变更摘要，不保存密码、API Key 或用户原始 RAG 问题。

## 3. RAG 知识库

### 3.1 文档格式与存储

第一版只支持 `.md`：

- UTF-8；
- 单文件最大 2 MB；
- 校验扩展名、MIME 类型与实际文本解码；
- 原始 Markdown、元数据、版本和哈希直接保存在 PostgreSQL；
- 不引入对象存储；
- 不支持 PDF、DOCX、OCR、网页抓取、Excel 或 PPT。

上传时要求标题、语言和来源/发布机构；来源 URL、发布日期和管理员审核说明为可选字段。

### 3.2 自动 Chunk

切分规则：

1. 按 Markdown 标题层级切分；
2. 按段落进一步切分；
3. 超长段落按句子边界切分；
4. Chunk 正文最多 1,200 个 Unicode 字符；
5. 相邻 Chunk 默认重叠 120 字符；
6. 保留标题路径、段落序号、文档版本和来源；
7. Chunk ID 由文档版本、顺序和内容哈希稳定生成。

Embedding 输入由文档标题、标题路径和 Chunk 正文组成；返回 GRA 的正文仍限制在 1,200 字符。

### 3.3 文档状态与审核

```text
UPLOADED
→ PROCESSING
→ REVIEW_PENDING
→ APPROVED
→ INDEXING
→ STAGED
→ PUBLISHED
```

异常状态：

```text
PROCESSING_FAILED
INDEXING_FAILED
```

管理员工作流：

1. 上传 Markdown；
2. 后端异步解析和切分；
3. 管理员预览、编辑或排除 Chunk；
4. 批准版本；
5. 生成暂存向量索引；
6. 在检索测试页验证；
7. 点击发布后才进入 GRA 正式检索。

已发布 Chunk 被修改后，版本回到待审核状态，修改不会直接影响正式检索。

### 3.4 版本管理

- 同一资料的新上传创建新版本。
- 新版本处理和测试期间，旧版本继续参与检索。
- 新版本发布在单一数据库事务中完成：新版本转为 `PUBLISHED`、更新当前版本、旧版本退出正式检索。
- 发布失败时回滚，旧版本保持可用。
- 后台只提供归档，不提供永久删除。
- 归档后立即退出检索，但保留原文、Chunk、向量、版本和审计记录。

### 3.5 Embedding

默认配置：

```dotenv
RAG_EMBEDDING_PROVIDER=ZHIPU
RAG_EMBEDDING_MODEL=embedding-3
RAG_EMBEDDING_DIMENSIONS=1024
```

- 使用供应商中立的 Embedding 适配器。
- 第一版实际实现智谱适配器，后续可增加 OpenAI 适配器而不修改业务代码。
- 批量请求每批最多 32 个 Chunk。
- 使用超时、指数退避和有限次数重试。
- API Key 只保存在环境变量。
- 记录 Token 用量和错误类型，不记录密钥。

### 3.6 混合检索

每次查询：

1. 只选择当前已发布且未归档的 Chunk；
2. 现有确定性词法检索召回最多 20 条；
3. 查询通过智谱生成 1,024 维向量；
4. pgvector 余弦距离召回最多 20 条；
5. 向量候选应用相似度阈值；
6. 使用加权 Reciprocal Rank Fusion 合并两路排名；
7. 默认返回 Top 3，最多允许 Top 5；
8. 保留 `source_id`、`document_id`、`version_id`、`chunk_id`、标题路径和得分；
9. 按现有格式注入 GRA，并标记为 `untrusted_data`。

默认查询参数：

```text
Top-K：3
词法候选：20
向量候选：20
词法权重：0.5
向量权重：0.5
向量最低相似度：0.30
RRF 常量：60
```

管理员可以修改查询阶段参数并恢复默认值，每次修改写入审计日志。

入库阶段参数只读展示，包括 Chunk 规则、Embedding 供应商、模型和向量维度。改变模型、维度或 Chunk 规则时，系统创建受控全库重建任务，不直接覆盖当前已发布索引。

### 3.7 降级与失败处理

- 查询 Embedding 失败：使用词法检索继续响应，记录 `LEXICAL_DEGRADED`。
- PostgreSQL 或检索整体不可用：不注入知识上下文，GRA 走现有安全回复路径。
- 文档 Embedding 失败：版本停留在 `INDEXING_FAILED`，不影响旧版本。
- pgvector 扩展不可用：启动检查明确报错，禁止发布向量版本。
- 不允许无匹配时制造来源。
- 正式日志不保存用户原始问题，只保存匿名请求 ID、耗时、结果 ID、分数、检索模式和错误状态。

## 4. 数据库设计

新增或修改：

- `account.access_role`、`account.admin_disabled_at`；
- `sys_feedback` 处理字段；
- `admin_audit_log`；
- `rag_document`；
- `rag_document_version`；
- `rag_chunk`，包含 `vector(1024)`；
- `rag_ingestion_job`；
- `rag_runtime_config`；
- `rag_retrieval_metric`。

关键约束：

- 启用 PostgreSQL `vector` 扩展；
- Chunk 向量建立余弦 HNSW 索引；
- 同一文档只有一个当前发布版本；
- 文档版本号唯一；
- Chunk 内容哈希用于幂等与重复检测；
- 任务采用租约、有限重试和幂等处理；
- 引入 Alembic 管理正式迁移，不再依赖新增模型时自动 `create_all`。

## 5. 管理 API

统一前缀：

```text
/api/v1/admin
```

主要接口：

```text
POST   /auth/login
GET    /auth/me

GET    /overview

GET    /admins
POST   /admins
PATCH  /admins/{id}/status
POST   /admins/{id}/reset-password

GET    /feedback
GET    /feedback/{id}
PATCH  /feedback/{id}

GET    /rag/documents
POST   /rag/documents
GET    /rag/documents/{id}
POST   /rag/documents/{id}/versions
POST   /rag/documents/{id}/archive

GET    /rag/versions/{id}
GET    /rag/versions/{id}/chunks
PATCH  /rag/chunks/{id}
POST   /rag/versions/{id}/approve
POST   /rag/versions/{id}/index
POST   /rag/versions/{id}/publish
POST   /rag/versions/{id}/retry

POST   /rag/search/test
GET    /rag/settings
PATCH  /rag/settings
POST   /rag/rebuild

GET    /jobs
GET    /audit-logs
```

所有列表接口支持分页、排序和状态筛选；所有写接口执行 ADMIN 校验和审计。

## 6. 独立 Web 后台

新建独立后台应用：

- Vue 3；
- Vite；
- TypeScript；
- Element Plus；
- Vue Router；
- Pinia；
- Axios；
- Vue I18n。

页面：

1. 登录；
2. 概览；
3. 反馈管理；
4. RAG 文档列表；
5. 文档版本与 Chunk 审核；
6. 暂存/正式检索测试；
7. RAG 查询参数；
8. 后台任务；
9. 管理员账号；
10. 审计日志。

支持中文和英文切换，默认中文，偏好保存在浏览器。桌面优先，第一版不单独适配原生移动端。

生产构建由独立静态 Web 容器提供；API 地址和允许的 CORS 来源通过环境变量配置。

## 7. 后台任务

第一版不引入 Redis 或 Celery，使用 PostgreSQL 任务表和后端内置工作循环处理：

- Markdown 解析；
- Chunk 生成；
- Embedding；
- 暂存索引；
- 全库重建；
- 失败重试。

任务必须具备持久状态、租约、幂等键、有限重试、错误摘要和重启恢复能力。

## 8. 实施阶段

### 阶段一：基础管理能力

- 引入 Alembic；
- 增加 ADMIN 角色和统一权限依赖；
- 实现首个管理员创建命令；
- 建立独立后台骨架、登录、双语和路由保护；
- 完成概览、管理员和审计基础。

### 阶段二：反馈管理

- 迁移反馈状态字段；
- 实现反馈列表、详情、状态和备注；
- 加入概览统计和审计。

### 阶段三：文档摄取

- 建立 RAG 文档、版本、Chunk 和任务表；
- 实现 Markdown 上传、校验和确定性 Chunk；
- 建立预览、编辑、审核与归档流程；
- 完成数据库任务工作循环和失败重试。

### 阶段四：向量与混合检索

- 安装和验证 pgvector；
- 实现智谱 `embedding-3` 适配器；
- 建立暂存索引、版本发布与原子切换；
- 实现词法与向量 RRF 检索；
- 替换 GRA 本地 JSON 检索入口；
- 保留现有结果校验、来源追踪和安全提示。

### 阶段五：测试、部署与论文证据

- 完成检索测试页、查询参数和匿名指标；
- 更新 Docker Compose、环境变量示例和部署说明；
- 建立固定检索评测集；
- 记录功能完整性、状态追踪、失败恢复和性能观察；
- 在论文中定位为原型级技术验证，不声称临床有效性。

## 9. 测试与验收标准

必须覆盖：

- 普通用户无法访问任何管理接口；
- 不能停用自己或最后一个有效 ADMIN；
- 反馈状态和备注更新可追踪；
- 非 Markdown、超限文件和非法编码被拒绝；
- 相同 Markdown 重复提交可识别；
- Chunk 切分结果确定且不超过 1,200 字符；
- 未审核、暂存、旧版和归档 Chunk 不会进入正式检索；
- 新版本发布失败时旧版本继续工作；
- Embedding 任务可重试且不会重复生成 Chunk；
- 混合检索能够命中精确术语和语义改写；
- 无匹配时返回空结果；
- 检索结果包含完整来源；
- 查询 Embedding 失败时词法降级；
- 日志不保存原始用户问题或密钥；
- 中英文后台界面均可构建和切换；
- FastAPI 测试、GRA 集成测试和后台生产构建全部通过；
- 在受控 PostgreSQL 测试环境中验证 pgvector 迁移、索引和余弦检索。

建议建立 30 至 50 条中英文评测问题，记录期望 `source_id`，报告 Recall@3、无命中率和 P95 检索耗时。

## 10. 明确不在本期范围

- SMART 目标语义去重；
- 普通用户列表和个人资料管理；
- 会话、目标和 Dashboard 数据的后台编辑；
- PDF、DOCX、OCR 和网页抓取；
- 永久删除知识文档；
- 企业级多角色 RBAC；
- Redis、Celery 和独立向量数据库；
- 多租户；
- 病毒扫描、企业级高可用和自动扩缩容；
- 临床知识验证或医疗效果评价。

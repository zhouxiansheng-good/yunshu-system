<!-- yunshu-summary:fc56fa3331188e39bbbb3a34f7d1e4e5205d5d1e006d0922203b76018bb2bf08 -->
先写清调用方能依赖什么，再设计服务接口。

- 明确资源关系、请求与响应、权限、分页、错误格式和兼容策略。
- 用真实请求检查正常返回、非法输入、越权和并发重复写入。
- 缓存、限流、版本和文档按实际用途配置；性能目标带测量条件，不把全部候选能力都当作必做功能。
<!-- /yunshu-summary -->
# API服务需求模板

> 按任务目标与风险选择相关维度；已有信息先填入，不强制新增全部功能或逐项询问。

**基础模板**：[同领域基础](_base.md)
**参考来源**: RESTful API设计、GraphQL最佳实践、OpenAPI规范

### 先确定核心目标
> 打断"用行业通常的API设计"的类比推理。从基本事实重新推导：这个API服务的核心契约是什么？调用方最依赖哪个不可替代的能力？

## 需求维度清单

### 维度A1：API风格 [优先检查]
- [ ] API风格？（REST/GraphQL/gRPC/RPC）
- [ ] 有多个风格共存吗？（如REST + WebSocket）
- [ ] 有BFF层吗？（Backend for Frontend）
- [ ] API是内部还是公开？

### 维度A2：资源设计 [优先检查]
- [ ] 有资源清单吗？（用户/订单/商品/...）
- [ ] 资源关系？（一对一/一对多/多对多）
- [ ] 有资源嵌套吗？（/users/{id}/orders）
- [ ] CRUD都支持吗？还是有部分限制？
- [ ] 有批量操作吗？（批量创建/批量删除）
- [ ] 资源有软删除吗？

### 维度A3：认证与授权 [优先检查]
- [ ] 认证方式？（JWT/Session/API Key/OAuth2/mTLS）
- [ ] 授权模型？（RBAC/ABAC/ACL）
- [ ] 有Token刷新机制吗？（Refresh Token）
- [ ] 有权限粒度吗？（资源级/字段级/操作级）
- [ ] 有API调用频率限制吗？（Rate Limiting）
- [ ] 有IP白名单吗？

### 维度A4：数据格式 [优先检查]
- [ ] 请求/响应格式？（JSON/XML/Protobuf）
- [ ] 有字段命名规范吗？（camelCase/snake_case）
- [ ] 有分页吗？（offset/limit/cursor）
- [ ] 有过滤/排序/字段选择吗？（?filter=&sort=&fields=）
- [ ] 有时间格式规范吗？（ISO 8601/Unix timestamp）
- [ ] 有错误响应格式吗？（{error: {code, message, details}}）

### 维度A5：版本控制 [优先检查]
- [ ] 版本策略？（URL路径/Header/查询参数）
- [ ] 当前版本号？
- [ ] 有版本废弃策略吗？（Deprecation notice/ Sunset header）
- [ ] 有向后兼容承诺吗？
- [ ] 有变更日志吗？（CHANGELOG）

### 维度A6：文档与SDK [优先检查]
- [ ] 有API文档吗？（OpenAPI/Swagger/Postman Collection）
- [ ] 文档是代码生成还是手写？
- [ ] 有交互式API测试吗？（Swagger UI/Postman）
- [ ] 有SDK吗？（哪些语言？）
- [ ] 有示例代码吗？
- [ ] 有Getting Started指南吗？

### 维度A7：性能与扩展 [优先检查]
- [ ] 响应时间目标？（P99 < 100ms? < 500ms?）
- [ ] 吞吐量目标？（QPS/TPS）
- [ ] 有缓存策略吗？（HTTP缓存/Redis/CDN）
- [ ] 有数据库优化吗？（索引/连接池/读写分离）
- [ ] 有水平扩展方案吗？（负载均衡/无状态）
- [ ] 有异步处理吗？（消息队列/后台任务）

---

## 常见遗漏（容易忘但重要的）

- **幂等性**：POST/PUT/PATCH的幂等设计（Idempotency-Key）
- **并发控制**：乐观锁（ETag/If-Match）/悲观锁
- **Webhook**：事件回调通知机制
- **长轮询/SSE/WebSocket**：实时数据推送
- **文件上传**：multipart/form-data/分片上传/直传OSS
- **大响应处理**：分页/流式响应/压缩
- **CORS**：跨域资源共享配置
- **HATEOAS**：超媒体作为应用状态引擎（REST成熟度模型）
- **健康检查**：/health /ready 端点
- **指标暴露**：/metrics 端点（Prometheus格式）

---

## 验收维度（按目标选取）

### 边界与失败场景检查
> 验收不只是逐条勾选。站在对立面：恶意调用方会怎样？超长请求体/SQL注入header/并发幂等击穿/越权访问——记录实际检查结果；发现问题则修复复验，未发现问题如实记录。

- [ ] API文档完整（OpenAPI规范）
- [ ] 认证授权机制完整
- [ ] CRUD操作全部可用
- [ ] 有分页/过滤/排序
- [ ] 错误处理规范（统一错误格式）
- [ ] 有版本控制
- [ ] 有Rate Limiting
- [ ] 有健康检查端点
- [ ] 有日志记录
- [ ] 性能达标（响应时间/QPS）

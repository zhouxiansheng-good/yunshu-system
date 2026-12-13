<!-- yunshu-summary:3deade071d1e7d4d5b8bbe50da1cd3f7f23225ea93b89fa5ab7cea243aa26c73 -->
让网络失败和重复操作都能被正确处理，避免请求卡住或一次点击产生多次写入。

- 设定超时，检查实际响应约定，区分连接、HTTP、业务和数据错误。
- 按钮防连点，重要写入还需服务端防重复。
- 只有重复执行安全的请求才重试，次数有限；缓存兜底应说明数据可能不是最新。
<!-- /yunshu-summary -->
# 网络请求规范

> 按任务目标与风险选择相关维度；已有信息先填入，不强制新增全部功能或逐项询问。

## Hard Rules

1. **所有网络调用必须设超时**——无超时的请求会挂死整个流程；按服务目标设定，长任务提供取消与适当超时
2. **禁止裸响应直用**——按实际客户端契约检查错误与结构；封装已处理的 HTTP 错误无需重复判断
3. **用户触发的写操作必须防重复提交**——按钮禁用可改善体验；订单、支付等副作用仍需服务端幂等
4. **错误必须分层处理**——网络错误/HTTP错误/业务错误三层的处理路径必须可区分
5. **禁止空 catch 网络异常**——网络失败必须反馈（UI提示/日志/重试），吞掉即缺陷

## 请求层写法

### async/await 标准结构

❌ 混用范式+裸用：

```javascript
async function getUser(id) {
  const res = await api.get('/user/' + id)
  return res.data.user.name  // 未判码直接下钻；URL参数未编码
}
```

✅ 示例结构（假设 api 封装已处理 HTTP 状态，业务响应含 code/data）：

```javascript
async function getUser(id) {
  const res = await api.get(`/users/${encodeURIComponent(id)}`, { timeout: 30000 })
  if (res.code !== 0) {
    throw new ApiError(res.code, res.message)  // 业务错误显式化
  }
  return res.data.user
}
```

| 规则                                    | 优先级 | 说明                       |
| ------------------------------------- | --- | ------------------------ |
| async 函数的错误路径必须处理（try-catch 或调用方处理契约） | 🔴  | await 的 rejection 不会自己消失 |
| 并行无依赖请求用 Promise.all/allSettled       | 🟠  | 独立请求在限流和资源约束允许时并发       |
| URL 拼接参数必须编码                          | 🟠  | `encodeURIComponent`     |
| 请求函数与调用方分离（api 层独立）                   | 🟠  | 重复调用或复杂错误逻辑集中管理    |

## 响应处理

| 规则                | 优先级 | 说明                       |
| ----------------- | --- | ------------------------ |
| 先判 HTTP 状态码，再判业务码 | 🔴  | 业务码仅在接口确有该字段时检查；遵循实际客户端封装  |
| 响应结构解构校验          | 🟠  | 关键字段缺失时报错而非 undefined 下钻 |
| 分页数据必须处理边界        | 🟠  | 空列表/最后一页/total=0         |

❌ 解构放行一切：

```javascript
const { list } = await fetchOrders()
setOrders(list)  // list 为 undefined 时组件崩溃
```

✅ 边界显式：

```javascript
const result = await fetchOrders()
if (!Array.isArray(result.list)) throw new Error("Invalid orders response")
setOrders(result.list)
```

## 错误分层

| 层级      | 判定         | 处理                          |
| ------- | ---------- | --------------------------- |
| 网络错误    | 请求未到达/连接断开 | 提示"网络异常"+ 重试入口              |
| HTTP 错误 | 4xx/5xx    | 401→登录流；403→权限提示；5xx→服务异常提示 |
| 业务错误    | code != 0  | 按 code 映射用户可读信息             |
| 数据错误    | 结构不符预期     | 记日志+兜底 UI，不崩溃               |

## 防重复提交

❌ 无防护：

```html
<button @click="submit">提交</button>
```

✅ 按钮级：

```html
<button :disabled="isSubmitting" @click="submit">提交</button>
```

| 手段                   | 适用           |
| -------------------- | ------------ |
| 按钮禁用（isSubmitting）   | 表单提交         |
| 请求去重（同 key 进行中请求复用）  | 搜索/查询        |
| 幂等键（idempotency key） | 支付/下单（服务端配合） |

## 重试与降级

| 规则        | 优先级 | 说明                    |
| --------- | --- | --------------------- |
| 重试只用于幂等请求 | 🔴  | POST 提交重试可能重复扣款       |
| 重试有上限+退避  | 🟠  | 3 次/指数退避；无限重试 = 故障放大器 |
| 降级路径显式    | 🟠  | 缓存兜底/默认数据，需在 UI 标注非实时 |

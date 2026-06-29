**ID**: references-performance-checklist
**Layer**: L1 领域框架层

# 性能清单

## Core Web Vitals 目标值

| 指标 | 良好 | 需改进 | 差 |
|------|------|--------|-----|
| LCP（最大内容绘制） | ≤ 2.5s | ≤ 4.0s | > 4.0s |
| INP（下次绘制交互） | ≤ 200ms | ≤ 500ms | > 500ms |
| CLS（累积布局偏移） | ≤ 0.1 | ≤ 0.25 | > 0.25 |

---

## TTFB 诊断（TTFB > 800ms 触发）

- [ ] DNS解析慢→为已知源添加`dns-prefetch`或`preconnect`
- [ ] TCP/TLS握手慢→启用HTTP/2、考虑边缘部署、验证keep-alive
- [ ] 服务器处理慢→剖析后端、检查慢查询、加缓存

---

## 前端性能检查项

### 图片
- [ ] 图片使用现代格式（WebP、AVIF）
- [ ] 图片响应式尺寸（`srcset`和`sizes`）
- [ ] 图片和`<source>`有显式`width`和`height`（防CLS）
- [ ] 折叠下方图片使用`loading="lazy"`和`decoding="async"`
- [ ] 首屏/LCP图片使用`fetchpriority="high"`且不懒加载

### JavaScript
- [ ] 包体积低于200KB gzip（初始加载）
- [ ] 路由和重组件用动态`import()`代码分割
- [ ] Tree shaking启用
- [ ] `<head>`中无阻塞JS（用`defer`或`async`）
- [ ] 重计算卸载到Web Workers
- [ ] 长任务（> 50ms）拆分以保持主线程可用——INP主杠杆
- [ ] 非关键工作移出事件处理器（如分析、日志）
- [ ] 第三方脚本用`async`/`defer`加载，审计体积，重组件用外观模式

### CSS与字体
- [ ] 关键CSS内联或预加载
- [ ] 无渲染阻塞CSS（非关键样式）
- [ ] 字体限2–3族、每族2–3字重
- [ ] 仅用WOFF2格式
- [ ] LCP关键字体预加载
- [ ] `font-display: swap`避免FOIT阻塞渲染
- [ ] 通过`unicode-range`子集化

### 网络与渲染
- [ ] 静态资源长`max-age`+内容哈希缓存
- [ ] API响应适当缓存（`Cache-Control`）
- [ ] HTTP/2或HTTP/3启用
- [ ] 已知源`preconnect`
- [ ] 无不必要重定向
- [ ] 无布局抖动（强制同步布局）
- [ ] 动画用`transform`和`opacity`（GPU加速）
- [ ] 长列表虚拟化
- [ ] 离屏区域用`content-visibility: auto`
- [ ] 无`unload`处理器且HTML无`Cache-Control: no-store`（保bfcache）

---

## 后端性能检查项

### 数据库
- [ ] 无N+1查询模式（用预加载/连接）
- [ ] 查询有适当索引
- [ ] 列表端点分页（绝不`SELECT *`）
- [ ] 连接池已配置
- [ ] 慢查询日志已启用

### API与基础设施
- [ ] 响应时间 < 200ms（p95）
- [ ] 请求处理器中无同步重计算
- [ ] 批量操作替代单调用循环
- [ ] 响应压缩（gzip/brotli）
- [ ] 适当缓存（内存、Redis、CDN）
- [ ] 静态资源走CDN
- [ ] 服务器靠近用户（或边缘部署）
- [ ] 水平扩展已配置（如需）
- [ ] 负载均衡器健康检查端点

---

## 常见反模式

| 反模式 | 影响 | 修复 |
|--------|------|------|
| N+1查询 | DB负载线性增长 | 用连接、预加载、批量加载 |
| 无界查询 | 内存耗尽、超时 | 始终分页、加LIMIT |
| 缺失索引 | 数据增长后慢读 | 为过滤/排序列加索引 |
| 布局抖动 | 卡顿、掉帧 | 批量DOM读，再批量写 |
| 未优化图片 | 慢LCP、浪费带宽 | WebP、响应式、懒加载 |
| 大包体积 | 慢可交互时间 | 代码分割、tree shake、审计依赖 |
| 阻塞主线程 | 差INP、无响应UI | 拆分长任务、卸载到Web Workers |
| 内存泄漏 | 内存增长、最终崩溃 | 清理监听器、定时器、引用 |

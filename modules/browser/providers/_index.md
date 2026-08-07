# 浏览器自动化提供者索引

> 本目录用于放置第三方优质浏览器自动化skill，实现专业场景特化加成。
> 每个提供者是一个独立的浏览器自动化skill，接受统一接口。

---

## 已注册提供者

| 提供者 | 场景 | 路径 | 状态 | 说明 |
|--------|------|------|------|------|
| (空) | — | — | — | 暂无第三方提供者 |

---

## 接入新提供者

1. 将浏览器自动化skill文件放入本目录（如 `e2e-test.md`）
2. 在上表注册（填写提供者名称/场景/路径/说明）
3. 确保skill接受 `{action, url?, selector?, value?}` 输入
4. 确保skill返回 `{success, content?, screenshot?, error?}` 输出
5. 在 `_module.md` 的提供者路由表中确认对应场景映射

---

## 接入示例：E2E测试skill

1. 获取优质E2E测试skill（如基于Playwright/Cypress的skill）
2. 放入 `providers/e2e-test.md`
3. 在本索引注册：
   ```
   | e2e-test | 网页测试 | providers/e2e-test.md | ✅ | Playwright端到端测试 |
   ```
4. 在 `_module.md` 路由表中确认 `场景=网页测试 → e2e-test`

---

## 推荐接入的提供者方向

| 方向 | 说明 | 参考工具 |
|------|------|---------|
| E2E测试 | 端到端UI测试自动化 | Playwright, Cypress, Selenium |
| 数据爬虫 | 结构化网页数据提取 | Scrapy, BeautifulSoup, Cheerio |
| 表单自动化 | 复杂表单自动填写 | Puppeteer, browser-use |
| 视觉回归 | UI视觉对比/回归测试 | Percy, BackstopJS, reg-suit |
| 性能测试 | 页面性能分析/监控 | Lighthouse, WebPageTest |
| 无障碍测试 | WCAG无障碍合规检查 | axe-core, Pa11y, Lighthouse |
| 反爬绕过 | 验证码处理/反检测 | undetected-chromedriver, stealth |
| 移动端模拟 | 移动设备/触屏模拟 | Device Mode, Mobile Emulation |

---

## 提供者接口规范

每个提供者文件必须包含：

```markdown
# <提供者名称>

## 接口
- input: { action: string, url?: string, selector?: string, value?: string, options?: object }
- output: { success: boolean, content?: string, screenshot?: string, error?: string }

## 能力
- <列出该提供者的浏览器自动化专长>

## 依赖
- <列出依赖的工具/库>

## 使用方法
- <如何调用该提供者>
```

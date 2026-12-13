<!-- yunshu-summary:753bf3e947cc39f1f95acdbe2b74d758a72ca61038b0205d5ce4bb4a9622b06a -->
让组件、页面状态和用户输入各有清楚的处理边界。

- 数据向下传，修改通过事件返回，列表使用稳定标识。
- 服务端数据与界面开关分开管理，颜色与间距沿用统一变量。
- 文本转义、富文本净化和网址校验分别处理；失败要反馈，性能优化依据实测，框架写法沿用项目版本。
<!-- /yunshu-summary -->
# 前端开发规范

> 按任务目标与风险选择相关维度；已有信息先填入，不强制新增全部功能或逐项询问。

## Hard Rules

1. **v-html/innerHTML/dangerouslySetInnerHTML 必须净化**——DOMPurify 或框架等价方案，用户内容直注入 = XSS
2. **列表渲染必须用稳定 key**——`v-for :key="item.id"`，用索引 key 在增删时引发渲染错误
3. **禁止直接修改 props/父组件传入的对象**——单向数据流；需修改时 emit 事件让父组件改
4. **禁止空 catch**——前端网络/存储/异步操作异常必须反馈（对照 network-api 空catch规则）
5. **按输出上下文防护**——URL 校验协议与目标并编码参数；文本用框架转义，必要富文本用 HTML 净化，三者不能互相替代

## 组件设计

| 规则                 | 优先级 | 说明                             |
| ------------------ | --- | ------------------------------ |
| 单组件单职责             | 🟠  | 数据、业务和显示难以独立理解时再拆分     |
| Props 只进不出         | 🔴  | 禁止子组件直接修改 props 对象             |
| 事件上行，数据下行          | 🟠  | 父→子传 props，子→父 emit/onCallback |
| 组件边界清晰 | 🟢 | 职责、复用或验证需要时拆分，不按固定行数 |
| 公共组件必写 props 类型/文档 | 🟠  | 签名/默认值/必填/可选                   |

❌ 父子双向绑定泄漏：

```vue
<!-- 子组件直接改父对象 -->
<script>defineProps(['user'])</script>
<template><input v-model="user.name" /></template>
```

✅ 事件上行：

```vue
<script>
const props = defineProps(['modelValue'])
const emit = defineEmits(['update:modelValue'])
</script>
<template>
  <input :value="modelValue" @input="emit('update:modelValue', $event.target.value)" />
</template>
```

## 状态管理

| 规则                      | 优先级 | 说明                                     |
| ----------------------- | --- | -------------------------------------- |
| 服务端数据与 UI 状态分离          | 🟠  | 请求缓存 vs 开关/loading，不同 store            |
| 全局状态按域切分                | 🟠  | 一个 mega-store 管 auth+cart+profile = 瓶颈 |
| 状态变更可追溯                 | 🟠  | Pinia action / Redux reducer，不裸改       |
| 派生数据用 computed/selector | 🟠  | 不在模板里写复杂逻辑表达式                          |

## 样式组织

| 规则              | 优先级 | 说明                                      |
| --------------- | --- | --------------------------------------- |
| 作用域样式优先         | 🟠  | scoped / CSS Modules / Tailwind utility |
| BEM 命名（无作用域时）   | 🟢  | `.block__element--modifier`             |
| 设计 token 优先于硬编码 | 🟠  | CSS 变量 / Tailwind config；颜色间距不散落        |
| 控制样式优先级 | 🟠 | 优先用清楚的层叠规则；必要覆盖说明作用范围 |
| 响应式断点统一         | 🟢  | 项目内一套断点（如 sm/md/lg/xl），不每个组件自造          |

❌ 硬编码颜色：

```css
.btn { background: #1890ff; color: white; }
```

✅ Token 引用：

```css
.btn { background: var(--color-primary); color: var(--color-text-on-primary); }
```

## 性能

| 规则                 | 优先级 | 说明                                    |
| ------------------ | --- | ------------------------------------- |
| 实测大列表渲染瓶颈时虚拟化 | 🟠  | react-window / vue-virtual-scroller   |
| 图片懒加载（首屏不可见图片）     | 🟠  | loading="lazy" / IntersectionObserver |
| 防抖节流（高频事件）         | 🟠  | scroll/resize/input 搜索                |
| 路由级代码分割            | 🟠  | 动态 import / lazy()                    |
| 避免深层响应式（大数组不响应化）   | 🟠  | shallowRef / Object.freeze 按框架选择      |

## 安全

| 规则                    | 优先级 | 说明                                           |
| --------------------- | --- | -------------------------------------------- |
| v-html/innerHTML 必净化  | 🔴  | DOMPurify / sanitize-html                    |
| 不在 localStorage 存敏感信息 | 🟠  | 按认证架构选择存储；可由脚本解密的客户端加密不能防 XSS |
| href 跳转校验协议           | 🟠  | 禁止 `javascript:` URL（防钓鱼）                    |
| 第三方依赖审查               | 🟢  | npm audit / 锁版本 / 查 license                  |

## 框架特定速查

### Vue 3

- `ref` vs `reactive`：基本类型用 ref，对象/数组选其一按项目惯例统一

- `watch` vs `watchEffect`：需要旧值比较用 watch；只追踪副作用用 watchEffect

- 新增组件沿用项目 Vue 版本与写法，不为语法偏好迁移组件

- `defineProps`/`defineEmits` 声明类型

### Vue 2

- 不使用 Vue3 API（`ref`/`reactive`/`<script setup>`）

- `data` 返回函数，组件间不共享引用

- `v-model` 默认 `value` + `input` 事件

### React

- 函数组件 + Hooks 优先；class 组件只在需要 ErrorBoundary 等场景

- `useEffect` 声明实际依赖并清理副作用；开发严格模式和重新挂载可能再次执行

- `key` 用稳定 id，不用数组索引

- 状态更新用不可变模式（`setArr([...arr, item])` 而非 `arr.push`）

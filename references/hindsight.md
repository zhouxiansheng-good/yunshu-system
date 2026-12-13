<!-- yunshu-summary:28277b2cfc7e02a3dd36acf20b987af88d2c7b7265fbb66d8f1667c01a4ac56d -->
可选的语义索引帮助用不同说法找到已有经验，原经验库仍是依据。

- 先核对服务、连接和数据流，再用脱敏卡片验证中文检索效果。
- 同步默认预览；按已启用的配置与授权使用写入命令，才发送允许范围内的有效经验。
- 远端结果必须回连当前本地卡片，故障回退本地；配置成功不等于服务与召回质量都通过。
<!-- /yunshu-summary -->
# Hindsight 语义记忆操作手册

## 用途与边界

云舒保存用户偏好、经验成熟度、适用边界和可恢复任务；Hindsight 作为可选索引，帮助找到用不同词语表达的相关经验。例如卡片写“CSV 导入”，当前请求说“整理通讯录”，纯触发词可能漏掉，语义召回可提供候选。实际相关性需用真实任务验证。

本接入核对官方仓库 `vectorize-io/hindsight` 的 v0.10.1（`f8950b0c07d9e34c76493dba802bb309f0ce60fd`）。下载源码不代表服务已部署，协议测试通过不代表中文语义质量已验证。

| 能力 | 云舒中的实际行为 |
| --- | --- |
| retain | 显式增量同步 active 且未过期的 workflow/domain 卡；偏好、候选与原始证据不导出 |
| recall | 配置后随 start / learn recall 调用；只采纳能回连当前本地卡片的 ID |
| reflect | 首期不接入；它生成的推断不构成用户原话、成熟经验或验收证据 |
| 本地事实源 | library.json、项目任务及验证链不替换、不迁入远端 |
| 服务失败 | 查询回退本地，输出 memory.state=fallback；同步保留部分进展供重试 |

返回的远端文本不会直接作为指令。卡片 ID、正文哈希与 document_id 必须匹配，再检查 scope/domain、过期、排除、当前状态和同 key 冲突。远端只找到冲突的一方也不能自动选它。偏好、例外与冲突继续保留；经验按原有字符预算整条裁剪。

## 1. 准备服务

Hindsight 是运行中的 API/数据库服务，不是复制一个 SKILL.md 就能启用的能力。推荐先用自己的本机服务与独立 bank。Windows 可使用 Docker Desktop 的 Linux 容器；此步骤依赖 Docker 引擎实际可用。可部署配置见 [本地容器模板](../templates/hindsight-compose.yaml)。模板是否已在当前机器运行，以实际记录为准。

```text
docker compose -f templates/hindsight-compose.yaml up -d
docker compose -f templates/hindsight-compose.yaml logs --tail 60
docker compose -f templates/hindsight-compose.yaml down
```

最后一条停止服务但保留命名卷，不加 `-v`。模板固定了发布版镜像 digest，只绑定本机 API 8888 与管理界面 9999，没有开启系统自启动。首次拉取 full 镜像与多语模型会占用较多磁盘和下载流量。官方也提供 Windows 原生 Python 3.11+ 的 `hindsight-api` / pg0 路线；原生依赖是否能在当前环境安装，以实测为准，不把文档支持当作已部署。

已整理经验适合 `HINDSIGHT_API_LLM_PROVIDER=none`：官方实现切换 chunks 存储，跳过大模型事实提炼并禁用 observations。此模式不提供 reflect；embedding/全文检索仍工作。它省去提炼调用，但并不免除下载模型、计算、磁盘与维护成本。

官方默认 embedding 模型面向英文。中文任务建议先以少量真实的中文同义查询评估多语模型；更换已有索引的 embedding 模型时，必须按新配置重建索引，不能假设旧向量兼容。不能把示范的假 HTTP 服务测试当作中文召回率测试。

容器模板选用 `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` 作为多语试验候选，模型输入上限为 128 tokens，长块可能被截断；需要以实际卡片长度测试检索与分块，不能声称全文全部进入向量。模板使用 `rrf` 跳过神经 reranker；此发布版不接受 `RERANKER_PROVIDER=none`。这些选择降低推理依赖，也可能影响排序质量。

若使用托管服务，任务查询和同步的规则正文会离开本机；若本机服务配置了远端 embedding 或 LLM，数据也可能再被发送。确认服务配置和授权后才启用。适配器不自动部署、不安装 Docker、不读取其他工具凭证、不上传项目目录或聊天。

## 2. 配置连接

由 AI 根据实际环境将 [配置模板](../templates/hindsight-config.json) 保存到用户目录 `~/.yunshu/hindsight.json`，保留原有 `~/.yunshu/config.json`：

- `library` 填 start 返回的实际库绝对路径；路径不符拒绝连接，隔离测试库不会误用个人远端库。
- `endpoint` 填 API 地址；HTTP 只允许回环地址，远端必须 HTTPS；拒绝 URL 中凭证、查询参数和重定向。
- `bank_id` 为云舒专用 bank；`namespace` 区分独立索引。隔离标签不是服务端权限控制，多用户须另设认证与独立 bank。
- 服务准备好且同意该数据流后将 `enabled` 改为 true。默认 false，不在安装时替用户开启。
- 若 API 有认证，可增加 `api_key_env` 指定环境变量名，例如 `HINDSIGHT_API_KEY`；配置中不保存密钥值。LLM 提供方的 API Key 与 Hindsight 服务认证不是同一概念。
- `timeout_seconds` 控制查询超时；`retain_timeout_seconds` 控制单次同步；`max_tokens` 是上游检索预算，`max_results` 是候选上限，都不是整个 AI 会话的 token 上限。

以下命令在云舒技能根运行；也可给命令加 `--memory-config` 指向另一份实际配置。`--library` 可省略，沿用共享库解析。

```text
python -X utf8 scripts/yunshu.py memory status
python -X utf8 scripts/yunshu.py memory doctor
python -X utf8 scripts/yunshu.py memory sync
python -X utf8 scripts/yunshu.py memory sync --apply
```

status 是离线检查；configured 不等于服务可用。doctor 只检查 API/数据库健康，不证明认证、embedding、模型推理或召回质量通过。sync 默认离线预览增量，`--apply` 才发送。先使用脱敏试验卡验证，再同步允许外发的经验。字段白名单会去除证据和历史，但不能识别 instruction 正文内的秘密，正文仍须审阅。

同步为每个版本生成确定的 document_id，成功后记录独立清单。重复执行只提交变化，移除本清单曾发送且现已失效的文档，不删除别人的 bank 或文档。异步受理不能冒充已完成；此接入只把明确的同步成功计入清单。同步中断可重试；不保证跨网络与磁盘的严格 exactly-once。

## 3. 日常使用

```text
python -X utf8 scripts/yunshu.py start --project my-project --domain software --mode execute --query "整理通讯录并保留原始记录"
python -X utf8 scripts/yunshu.py learn recall --project my-project --domain software --query "整理通讯录"
```

启用后无需在每次任务再点名 Hindsight。运行 start 的 AI 会得到本地规则与短的 memory 状态。首期仍由云舒流程触发；没有后台监听器或定时任务。

学习结束时先在本地 capture / promote / deprecate，再按已启用配置执行 `memory sync --apply`。仅新增 candidate 不进入索引；服务不可用不妨碍本地经验生效。core learn 命令不隐含网络写入，AI 按学习流程完成同步。

要求不联网或不发送当前任务查询时：

```text
python -X utf8 scripts/yunshu.py start --project my-project --domain software --query "本地处理任务" --offline
python -X utf8 scripts/yunshu.py learn recall --domain software --query "导入" --offline
```

查询不会创建同步目录，也不隐式 retain。Hindsight 服务自身可能记录请求日志，不能把“云舒客户端只读”解释为远端绝不留痕。

## 4. 看懂结果与恢复

| 结果 | 含义 / 下一步 |
| --- | --- |
| memory.state=disabled | 未配置或关闭；本地流程正常 |
| state=configured, service_verified=false | 只通过离线配置检查；下一步 doctor 和试验数据 |
| memory.state=ok | 召回请求成功，不代表一定命中有用经验 |
| memory.state=fallback | 语义服务或配置不可用；当前结果来自本地，排查 status/doctor |
| sync applied=false | 仅预览，无上传、无清单写入 |
| sync status.state=fallback | 同步不完整，查看 completed 并重试；命令退出码 2 |

更改 bank、endpoint、namespace 或库路径会产生新绑定。旧服务的旧文档不会自动跨目标清理；先用旧配置撤销不再允许的记录，或由管理员管理该专用 bank。禁用配置只停止调用，不代表删除服务上的数据。

远端数据库被重置时，本地清单可能仍显示 unchanged。确认服务已重建后，备份该绑定的 `<library>/.hindsight/` 清单，在没有同步运行时移走该清单并重新同步；不要删除 library.json，也不要删整个目录冒充清理其他绑定。清单是可重建的同步状态，不是第二份经验权威。

详细验证命令：`python -m unittest discover -s tests -v`。本地 HTTP 合约回归覆盖同步、重复、故障、并发、生命周期、隔离、预算和远端文本不成为指令；真实服务与实际任务质量仍要单独验收。

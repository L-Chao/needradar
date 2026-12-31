# 拾需 · NeedRadar

[English](README.en.md) · [v0.2 中文日报](examples/ai-coding-v2-2026-12-28.md) · [开发路线](docs/ROADMAP.md)

从公开讨论里找出用户已经为之花时间或花钱的问题，带着证据决定下一次访谈问什么。

NeedRadar 是面向独立开发者的本地需求研究工具。Python 采集 GitHub Issues、Ask HN 和可选的 V2EX 公开主帖，清洗、去重、筛选候选，校验引用并生成 Markdown 和 JSON。你的 Codex 或 Claude Code 会话负责理解痛点、归并相似需求、辨别购买意愿、寻找反例并设计验证实验。**无需另配大模型 API Key**，会消耗宿主额度。云端宿主能看到交给它的公开文本。

## 用 Skill 开始

在已安装 uv 的仓库根目录执行。uv 会按项目配置准备 Python 3.12。

```sh
uv sync --locked
uv run needradar init
uv run needradar doctor
uv run needradar topics
```

在能读写本地文件、运行命令和访问公开接口的 Codex 会话打开本项目。可直接指定 [项目 Skill](.agents/skills/needradar/SKILL.md)。

> 用 $needradar 采集过去七天 AI 编程工具的讨论。优先看自己写脚本解决问题的用户，合并同类需求，最多给我三条，附原帖、现有办法、付费证据、反例和下次访谈问题。生成中文日报。

> 只分析本地待处理材料，不联网。没有足够证据就给空结果。

Claude Code 入口使用同内容的普通文件，Windows 检出无需符号链接。宿主未自动发现 Skill 时，可要求它直接读取上述文件。Codex 已实测，Claude Code 尚未实机验证。可直接阅读[首次验收报告](examples/ai-coding-2026-12-28.md)。项目不启动 Web、调度器或独立模型。

### Windows PowerShell

在仓库根目录打开 PowerShell 7，以下示例把数据放在项目的私有目录。已有数据库请沿用原目录。新终端须重新设置相同的 `NEEDRADAR_HOME`。

```powershell
$env:NEEDRADAR_HOME = "$PWD\.needradar"
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
uv sync --locked
uv run needradar init
uv run needradar doctor
uv run needradar inspect
```

已安装环境可直接运行 `.venv\Scripts\needradar.exe`。导入时请用 `uv run needradar import-analysis --id BATCH_ID --file analysis.json`。复核 JSON 保存为 UTF-8，PowerShell 7.4 及以上可直接重定向命令输出。

## 逐步运行，或手动复筛

```sh
uv run needradar collect --topic ai-coding
uv run needradar prepare --topic ai-coding --limit 12 --format json > materials.json
```

检查材料后，把 materials.json 交给当前会话，要求它遵照 prompt 和 schema，仅返回结构化 JSON。将结果保存为 analysis.json。把下面的 BATCH_ID 换为材料最外层的 id。若 materials 为空，停止即可。

```sh
uv run needradar import-analysis --id BATCH_ID --stdin < analysis.json
uv run needradar report --topic ai-coding
```

也可使用 `--file analysis.json` 替代 `--stdin`。导入自动生成日报，返回路径和原帖链接。`report --id BATCH_ID` 可重建指定快照。每批独立归档，同一天新批次生成新修订。请勿将帖子或模型输出拼进 shell 命令。

- 每条事实只引用本批从 1 开始的 ref。付费判断必须指明服务或软件，引用匹配标签和逐字原文。基础套餐、广告和招聘不能证明购买意愿。程序校验引用和原文，仍需复核语义。
- 每批默认 12 条，长文从不同位置提取总计最多 1,200 字符的片段。excerpts.start 是清洗正文内的字符偏移，引文不能跨片段。中英文行为信号只影响优先级。名额允许时每个来源先取两条，单个 GitHub 仓库通常最多占一半，其他候选不足时放宽。未入选的候选留在队列，可能来自往期。再次 prepare 会先返回同配置未完成批次。只有成功导入才标记完成，包括合法的 `{"opportunities":[]}`。不要用空结果跳过故障。
- 同一来源与外部 ID 对应一帖。再次采到内容变化的帖子会保留新版本。创建时间窗和查询上限会限制更新覆盖。相同结果重复导入不新增日报。`prepare --force` 显式重审排名靠前的材料。
- 分数用于排序。痛点、行动、付费、可区分账号、可行性、触达权重依次为 25、20、20、15、10、10。证据从 E1 愿望到 E5 实际支出，详见[设计第 5 节](docs/DESIGN.md#5-ai-分析与证据)。

## 选择值得访谈的机会

[新版示例](examples/ai-coding-v2-2026-12-28.md)将个人开发适配度和证据分数分开。A 级有可引用的行动、明确访谈渠道、可在两周内验证。B 级需要补充验证。C 级证据较弱或个人难以落地。Markdown 优先展示 A，再展示 B，合计最多三条。完整卡片保存在 JSON。每项给出替代方案缺口、最小原型、商业化假设、访谈问题和停止条件。

```sh
uv run needradar history --days 7
uv run needradar opportunities --grade A
uv run needradar search "会话"
uv run needradar stats --days 14
```

在自己做出判断后，把下方 ID 换成机会编号。反馈仅保存在本机，使用同一证据集合重审会保留机会编号。每次反馈记录最新状态，历史操作保留。标为 ignored 或 rejected 的同证据机会不再进入新版本的 Markdown 推荐，仍可检索，已有日报保持原样。可选状态有 saved（收藏）、investigate（待调查）、validating（验证中）、validated（已验证）、rejected（已否定）、ignored（忽略）。已验证与已否定需加 `--reason`。统计以同一主题和证据版本集合计算重复推荐，不推断不同证据是否描述了同一个需求。

```sh
uv run needradar feedback ID --status investigate
uv run needradar opportunities --status investigate
```

用 `prepare --from-batch BATCH_ID` 重放已归档的原始材料和契约。首次打开旧库会自动升级反馈表结构，旧报告保留。待导入的原批次仍使用原来的 Schema。新版提示词单独计算处理进度，升级后同一材料可能进入新版队列。

## 跨日报追踪

```sh
uv run needradar track suggest --topic ai-coding
uv run needradar track list
uv run needradar track show 1
```

首次打开旧库时自动升级至迁移 004，已有卡片不会自动归组。建议仅比较同主题的不同日报批次，按痛点、场景、人群、现有办法和标题加权，分值至少 0.35，每张新卡最多三对。请根据原帖确认人群、任务和困难是否一致。建议不改变反馈和评分。

以下是相互独立的操作示例。请先替换编号，再按自己的判断执行。创建和拒绝使用机会编号，其他命令的第一个参数是追踪组编号。

```sh
uv run needradar track create 1 3 --name "额度异常诊断"
uv run needradar track add 1 5
uv run needradar track remove 1 5
uv run needradar track reject 1 4
uv run needradar track rename 1 --name "本地日志诊断"
uv run needradar track archive 1
uv run needradar track list --archived
uv run needradar track restore 1
```

每条机会只能属于一个活跃组。移除最后一条会自动归档，空组不能恢复。恢复已归档组时若成员已在其他活跃组，操作会整体取消。拒绝配对仅隐藏该建议，之后可手动确认。每张卡的个人反馈、证据和历史快照独立保留。

`track show` 按原帖去重，展示各平台可区分账号、行动、付费对象、来源及更新版本。近七天含今天，和此前七天按每帖首次在组内证据中归档的本地日期比较。日报只列出自上期以来首次纳入追踪的帖子和新增版本，以及本批待确认配对数。新纳入可能包含历史材料，重审或移除后重新加入同一证据不重复计数。组名会进入日报，请勿填写私密信息。

## 订阅其他领域

```sh
uv run needradar topic-import examples/dev-workflow.yaml
uv run needradar collect --topic dev-workflow
uv run needradar prepare --topic dev-workflow
uv run needradar topic-export --topic dev-workflow > my-topic.yaml
```

参考[默认主题](src/needradar/ai-coding.yaml)和[CI 示例](examples/dev-workflow.yaml)。新领域请换唯一 id。初始化后配置以 SQLite 为准。修改导出的 YAML，核对后运行 `uv run needradar topic-import my-topic.yaml --replace`。设 enabled 为 false 可停用，同时设 archived 为 true 可归档，保留历史。主题查询词会发送到对应平台，勿放密钥或私有数据。

### 模板和中文社区

```sh
uv run needradar templates
uv run needradar subscribe indie-hacker
uv run needradar subscribe ai-coding --v2ex
uv run needradar doctor --online
```

六个模板包括 ai-coding、indie-hacker、developer-tools、ai-agent、productivity 和 small-business。初始只启用 ai-coding。subscribe 只修改本机订阅，不启动定时任务。已有主题的自定义查询会保留。

V2EX 为可选来源。使用 [V2EX API 2.0](https://www.v2ex.com/help/api) 的个人访问令牌，在本机环境配置 V2EX_TOKEN，切勿粘贴到聊天或 YAML。令牌仅发给节点列表接口。每个节点最多取三页，关键词在本地匹配，仅保存能通过匿名公开主题接口确认的内容。缺令牌时显示 missing_token，默认两源仍可工作。可在导出的 YAML 中把 sources.v2ex.enabled 改为 false 后重新导入。doctor 默认本地检查，--online 用内置 AI 编程查询试连，配置了令牌时也检查 V2EX。

## 评估与试用

```sh
uv run needradar evaluate
uv run needradar evaluate --template BATCH_ID > review.json
uv run needradar evaluate --labels review.json
```

第一条在 90 条中英文合成样例上对比规则。后两条用于真实分析批次。按报告 JSON 中卡片顺序填写 relevant 布尔值，按材料编号为 payment_by_ref 填写 none、interest、request、budget 或 paid，记录宿主 model 和首次输出能否直接导入 first_parse。多个批次可合成一个数组。保留 materials 原样。首次解析率只覆盖最终完成且被复核的批次。

### 检查候选排序和漏选

用 `collect` 返回的数字 run 替换下面的 1。以下命令只查看本地数据，不创建分析批次。

```sh
uv run needradar inspect --topic ai-coding --limit 12
uv run needradar inspect --run 1 --limit 12
uv run needradar evaluate --compare-run 1
uv run needradar evaluate --candidate-template 1 > review-candidates.json
uv run needradar evaluate --candidate-labels review-candidates.json
```

`inspect` 默认按当前规则排列待处理队列。有未完成的冻结批次时，`prepare` 会先返回该批次。`--run` 只对该次采集去重后的原帖版本重新排序。输出含命中原词、标签、权重、排名和来源配额或仓库上限等原因。对比命令固定选 12 条，entered 和 dropped 列出相对于 v0.2.0 换入和换出的版本编号。

逐帖复核表含完整清洗正文，请私有保存。保留所有材料及顺序，人工填写四个字段后执行最后一条命令。

| 字段 | 取值 |
|---|---|
| relevant | 与主题相关且有具体需求时填 true，否则填 false |
| action | none、self_built、workaround、switching、other 中的主要行为 |
| payment_type | none、interest、request、budget、paid |
| payment_object | 无线索时填 unknown，有线索时填 software 或 service |

评估返回入选相关率、漏选相关帖数、采取行动的入选帖数，以及全体候选的购买信号精确率和召回率。预筛指标与日报付费判断分开统计。无分母时为 null。未标注时只能观察排序变化。

## 数据与排错

默认目录为 `~/.needradar/`。可在首次运行前设置 `NEEDRADAR_HOME`，所有步骤保持一致。数据库为 needradar.db，日报在 `reports/YYYY-MM-DD/<topic>/report-vN.md` 及同名 JSON。建议将运行数据和分析材料保存在私有目录。

| 现象 | 处理 |
|---|---|
| partial、truncated | 检查每条查询的状态。成功部分可用，统计仅代表抽样 |
| rate_limited、timeout、failed | 限流后停止该来源本轮查询，稍后再试。全源失败退出码 2，保留旧日报 |
| empty、no_pending | 前者是本次无匹配，后者是没有待处理材料 |
| 引用或字段错误 | 按提示修正原批次 JSON 再导入，勿自行补链接或数字 |
| 宿主不能联网 | 已采集时可直接用 .venv/bin/needradar prepare 和 import-analysis |

开发与检查见 [AGENTS.md](AGENTS.md)、[贡献指南](CONTRIBUTING.md)和[安全说明](SECURITY.md)。完整[设计稿](docs/DESIGN.md)还包含长期规划。项目名称和许可证待发布前确认。

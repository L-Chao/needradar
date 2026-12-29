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

Claude Code 可通过项目内的目录链接读取同一份 Skill。宿主未自动发现 Skill 时，可要求它读取上述文件并按步骤操作。已在本次 Codex 会话跑通，Claude Code 未实机验证。可直接阅读[首次验收报告](examples/ai-coding-2026-12-28.md)，无需联网或安装。项目不启动 Web、调度器或独立模型。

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

第一条对比新旧规则在 50 条**合成**单信号样例上的精确匹配。后两条用于真实批次，请先人工填写 review.json。按报告 JSON 中卡片顺序填写 relevant 布尔值，按原帖编号为 payment_by_ref 填写 none、interest、request、budget 或 paid，记录宿主 model 和首次输出能否直接导入 first_parse。多个批次可合成一个数组。模板含公开材料，请私有保存，保留 materials 原样。评估时会核对材料、引用编号与原帖链接。无分母时值为 null，不能据此宣称达标。首次解析率只覆盖最终完成且被复核的批次。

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

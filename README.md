# 拾需 · NeedRadar

[English](README.en.md) · [真实中文日报](examples/ai-coding-2026-12-28.md) · [开发路线](docs/ROADMAP.md)

从公开讨论里找出用户已经为之花时间或花钱的问题，带着证据决定下一次访谈问什么。

NeedRadar 是面向独立开发者的本地需求研究工具。Python 采集 GitHub Issues 和 Ask HN 主帖，清洗、去重、筛选候选，校验引用并生成 Markdown 和 JSON。你的 Codex 或 Claude Code 会话负责理解痛点、归并相似需求、辨别购买意愿、寻找反例并设计验证实验。**无需另配大模型 API Key**，会消耗宿主额度。云端宿主能看到交给它的公开文本。

## 用 Skill 开始

在已安装 uv 的仓库根目录执行。uv 会按项目配置准备 Python 3.12。

```sh
uv sync --locked
uv run needradar init
uv run needradar topics
```

在能读写本地文件、运行命令和访问公开接口的 Codex 会话打开本项目。可直接指定 [项目 Skill](.agents/skills/needradar/SKILL.md)。

> 用 $needradar 采集过去七天 AI 编程工具的讨论。优先看自己写脚本解决问题的用户，合并同类需求，最多给我三条，附原帖、现有办法、付费证据、反例和下次访谈问题。生成中文日报。

> 只分析本地待处理材料，不联网。没有足够证据就给空结果。

宿主未自动发现 Skill 时，可要求它读取上述文件并按步骤操作。已在本次 Codex 会话跑通，Claude Code 未实机验证。可直接阅读[首次验收报告](examples/ai-coding-2026-12-28.md)，无需联网或安装。项目不启动 Web、调度器或独立模型。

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
- 每批默认 12 条，每条正文最多 700 字符。关键词只决定排序。未入选的候选留在队列，可能来自往期。再次 prepare 会先返回同配置未完成批次。只有成功导入才标记完成，包括合法的 `{"opportunities":[]}`。不要用空结果跳过故障。
- 同一来源与外部 ID 对应一帖。再次采到内容变化的帖子会保留新版本。创建时间窗和查询上限会限制更新覆盖。相同结果重复导入不新增日报。`prepare --force` 显式重审排名靠前的材料。
- 分数用于排序。痛点、行动、付费、可区分账号、可行性、触达权重依次为 25、20、20、15、10、10。证据从 E1 愿望到 E5 实际支出，详见[设计第 5 节](docs/DESIGN.md#5-ai-分析与证据)。

## 订阅其他领域

```sh
uv run needradar topic-import examples/dev-workflow.yaml
uv run needradar collect --topic dev-workflow
uv run needradar prepare --topic dev-workflow
uv run needradar topic-export --topic dev-workflow > my-topic.yaml
```

参考[默认主题](src/needradar/ai-coding.yaml)和[CI 示例](examples/dev-workflow.yaml)。新领域请换唯一 id。初始化后配置以 SQLite 为准。修改导出的 YAML，核对后运行 `uv run needradar topic-import my-topic.yaml --replace`。设 enabled 为 false 可停用，同时设 archived 为 true 可归档，保留历史。主题查询词会发送到对应平台，勿放密钥或私有数据。

## 数据与排错

默认目录为 `~/.needradar/`。可在首次运行前设置 `NEEDRADAR_HOME`，所有步骤保持一致。数据库为 needradar.db，日报在 `reports/YYYY-MM-DD/<topic>/report-vN.md` 及同名 JSON。建议将运行数据和分析材料保存在私有目录。

| 现象 | 处理 |
|---|---|
| partial、truncated | 检查每条查询的状态。成功部分可用，统计仅代表抽样 |
| rate_limited、timeout、failed | 限流后停止该来源本轮查询，稍后再试。全源失败退出码 2，保留旧日报 |
| empty、no_pending | 前者是本次无匹配，后者是没有待处理材料 |
| 引用或字段错误 | 按提示修正原批次 JSON 再导入，勿自行补链接或数字 |
| 宿主不能联网 | 已采集时可直接用 .venv/bin/needradar prepare 和 import-analysis |

开发与检查见 [AGENTS.md](AGENTS.md)。完整[设计稿](docs/DESIGN.md)还包含长期规划。项目名称和许可证待发布前确认。

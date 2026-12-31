import html
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from .storage import home

PAYMENT = {
    "none": "无针对该方案的明确付费证据",
    "interest": "表达兴趣",
    "request": "明确求购",
    "budget": "明确预算",
    "paid": "已有实际支出",
}
TARGET = {"unknown": "", "service": "服务", "software": "软件"}
LABELS = {
    "pain": "痛点",
    "action": "行动",
    "payment": "付费",
    "independence": "独立证据",
    "feasibility": "可行性",
    "reachability": "触达",
}
STATUS = {
    "ok": "成功",
    "empty": "零匹配",
    "truncated": "达上限或结果不完整",
    "partial": "部分可用",
    "failed": "失败",
    "missing_token": "未配置来源令牌",
    "partial_rate_limited": "部分采集后限流",
    "rate_limited": "限流",
    "skipped_limit": "限流后跳过",
    "timeout": "超时",
    "invalid_response": "响应异常",
    "network_error": "网络错误",
    "forbidden": "拒绝访问",
}


def safe(value):
    text = html.escape(" ".join(value.split()), quote=False)
    return re.sub(r"([\\`*_{}\[\]()#!|~])", r"\\\1", text)


def card_lines(c, index):
    lines = [
        f"## {index}. {safe(c['title'])} · {c['score']} 分 · {c['level']} · {c['priority']}",
        "",
        f"**{safe(c['audience'])}**　{safe(c['scenario'])}",
        "",
        f"- 困难　{safe(c['pain'])}",
        f"- 现有办法　{safe(c['workaround'])}",
        "",
        "### 原帖自述",
        "",
    ]
    if "grade" in c:
        lines[0] += f" · 适配 {c['grade']} · ID {c['id']}"
        lines.insert(5, f"- 替代方案缺口　{safe(c['alternative_gap'])}")
    for e in c["evidence"]:
        label = {"github": "GitHub", "hackernews": "Ask HN", "v2ex": "V2EX"}[e["source"]]
        lines.append(
            f"- [材料 {e['ref']} · {label} · {e['created'][:10]}]({e['url']})　{safe(e['claim'])}"
        )
        if e["quote"]:
            lines.append(f"  - 原文片段　「{safe(e['quote'])}」")
    p = c["payment"]
    payment = PAYMENT[p["type"]]
    if p["refs"]:
        payment += f"（{TARGET[p['target']]}，材料 {', '.join(map(str, p['refs']))}）"
    lines.extend(
        [
            "",
            f"**付费线索**　{payment}",
            "",
            "### 产品假设与验证",
            "",
            f"- 假设　{safe(c['hypothesis'])}",
            f"- 反证与风险　{safe(c['risk'])}",
            f"- 最小实验　{safe(c['experiment'])}",
            f"- 访谈问题　{safe(c['interview_question'])}",
            "",
            f"**评分依据**　可区分账号 {c['authors']} 个，缺失作者 {c['missing_authors']} 条。",
            "",
            " · ".join(f"{label} {c['points'][k]}" for k, label in LABELS.items()),
            "",
        ]
    )
    if "grade" in c:
        at = next(i for i, line in enumerate(lines) if line.startswith("- 假设"))
        lines[at + 1 : at + 1] = [
            f"- {label}　{safe(c[key])}"
            for key, label in [
                ("mvp", "两周原型"),
                ("channel", "访谈渠道"),
                ("business", "商业化假设"),
                ("stop_if", "停止条件"),
            ]
        ]
    for k in ("pain", "action", "feasibility", "reachability"):
        a = c["assessment"][k]
        lines.append(f"- {LABELS[k]} {a['value']}/5　{safe(a['reason'])}")
    return lines + [""]


def markdown(data):
    s = data["collection"]
    cards = data["opportunities"]
    pay_refs = {ref for c in cards for ref in c["payment"]["refs"]}
    excerpt_note = (
        "正文按信号选取原文片段，合计最多 1,200 字符"
        if "recommended" in data
        else "正文最多取前 700 字符"
    )
    lines = [
        f"# 拾需日报 · {safe(data['name'])}",
        "",
        f"{data['day']} · 第 {data['revision']} 版 · {data['version']}",
        "",
        f"本批分析 **{data['analyzed']}** 条，提炼 **{len(cards)}** 项需求，含付费线索的原帖 **{len(pay_refs)}** 条。",
        "",
        f"最近采集窗口（UTC）为 {s['since'][:16]} 至 {s['until'][:16]}。共命中 {s['hits']} 次，去重后 {s['unique']} 条，新增 {s['new']} 条，更新 {s['updated']} 条。",
        "",
        f"仅抽样公开主帖，分析可包含往期积压材料。{excerpt_note}，账号按平台统计。原帖自述未经独立复现，排序用于安排访谈，不能推算市场规模。",
        "",
        "## 采集范围",
        "",
    ]
    if "recommended" in data:
        lines.append(
            "本批入选　"
            + " · ".join(f"{k} {v} 条" for k, v in sorted(data["selected"].items()))
            + "。"
        )
        lines.append(f"按个人开发适配度推荐 {len(data['recommended'])} 项。完整归档见 JSON。")
        lines.append("")
        cards = [c for c in cards if c["id"] in data["recommended"]]
    for q in s["queries"]:
        state = STATUS.get(q["status"], q["status"])
        lines.append(
            f"- {q['source']} · {safe(q['query'])} · {q['count']} 条（{state}，异常跳过 {q['skipped']} 条）"
        )
    lines.append("")
    tracking = data.get("tracking", {})
    if tracking.get("changes"):
        lines.extend(["## 持续关注", ""])
        for change in tracking["changes"]:
            lines.append(
                f"- **{safe(change['name'])}**（组 {change['id']}）"
                f"　新纳入 {change['new_posts']} 条原帖，更新 {change['updates']} 个版本，"
                f"当前共 {change['total_posts']} 条原帖。"
                f"本期纳入的证据中，{change['action_posts']} 条有绕行、切换或购买行为，"
                f"{change['payment_posts']} 条有付费线索。"
            )
        lines.extend(["", "仅统计已确认关联。新纳入的原帖可能来自往期日报。", ""])
    if tracking.get("suggestions"):
        lines.extend(
            [
                "## 待确认关联",
                "",
                f"本批有 {tracking['suggestions']} 对相似机会待确认，"
                f"可用 `needradar track suggest --topic {data['topic']}` 查看。",
                "",
            ]
        )
    if not cards:
        lines.append(
            "本批未发现证据足够的需求。"
            if not data["opportunities"]
            else "本批暂无推荐，候选仍可在 JSON 归档中查阅。"
        )
    for i, c in enumerate(cards, 1):
        lines.extend(card_lines(c, i))
    return "\n".join(lines).rstrip() + "\n"


def write(data):
    folder = home() / "reports" / data["day"] / data["topic"]
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for ext, body in [
        ("md", markdown(data)),
        ("json", json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n"),
    ]:
        path = folder / f"report-v{data['revision']}.{ext}"
        with NamedTemporaryFile("w", dir=folder, encoding="utf8", delete_on_close=False) as tmp:
            tmp.write(body)
            tmp.close()
            Path(tmp.name).replace(path)
        paths[ext] = str(path)
    return dict(
        id=data["batch"],
        **paths,
        sources=sorted({e["url"] for c in data["opportunities"] for e in c["evidence"]}),
    )

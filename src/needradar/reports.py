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
    for e in c["evidence"]:
        label = "GitHub" if e["source"] == "github" else "Ask HN"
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
    for k in ("pain", "action", "feasibility", "reachability"):
        a = c["assessment"][k]
        lines.append(f"- {LABELS[k]} {a['value']}/5　{safe(a['reason'])}")
    return lines + [""]


def markdown(data):
    s = data["collection"]
    cards = data["opportunities"]
    pay_refs = {ref for c in cards for ref in c["payment"]["refs"]}
    lines = [
        f"# 拾需日报 · {safe(data['name'])}",
        "",
        f"{data['day']} · 第 {data['revision']} 版 · {data['version']}",
        "",
        f"本批分析 **{data['analyzed']}** 条，提炼 **{len(cards)}** 项需求，含付费线索的原帖 **{len(pay_refs)}** 条。",
        "",
        f"最近采集窗口（UTC）为 {s['since'][:16]} 至 {s['until'][:16]}。共命中 {s['hits']} 次，去重后 {s['unique']} 条，新增 {s['new']} 条，更新 {s['updated']} 条。",
        "",
        "仅抽样公开主帖，分析可包含往期积压材料。正文最多取前 700 字符，账号按平台统计。原帖自述未经独立复现，排序用于安排访谈，不能推算市场规模。",
        "",
        "## 采集范围",
        "",
    ]
    for q in s["queries"]:
        state = STATUS.get(q["status"], q["status"])
        lines.append(
            f"- {q['source']} · {safe(q['query'])} · {q['count']} 条（{state}，异常跳过 {q['skipped']} 条）"
        )
    lines.append("")
    if not cards:
        lines.append("本批未发现证据足够的需求。")
    for i, c in enumerate(cards, 1):
        lines.extend(card_lines(c, i))
    return "\n".join(lines).rstrip() + "\n"


def write(data):
    folder = home() / "reports" / data["day"] / data["topic"]
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for ext, body in [
        ("md", markdown(data)),
        ("json", json.dumps(data, ensure_ascii=False, indent=2) + "\n"),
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

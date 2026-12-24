#!/usr/bin/env python3
"""检查精读成稿的内容与证据契约；结构检查不替代原文语义核验。"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sys
from typing import Any

READING_FIELDS = (
    "one_sentence_summary",
    "summary",
    "public_resources",
    "method",
    "experiments",
    "limitations",
)
LOGIC_LEVELS = ("摘要到结论的连续行文分析",)
BUCKETED_LOGIC_HEADINGS = ("论证主线与章节转折", "图文证据单元", "关键位置细读")
FORMULAIC_LOGIC_PHRASE = "在行文上，"
DIRECTORY_LOGIC_LINE = re.compile(r"^\*\*[^*]{1,90}\*\*\s{1,}[^。\n]{1,140}。在行文上，", re.M)
ASSESSMENT_WEIGHTS = (Decimal(10), Decimal(20), Decimal(25), Decimal(20), Decimal(25))
ASSESSMENT_DIMENSIONS = (
    "问题价值与贡献", "行文逻辑与清晰度", "方法完整性与可复现性",
    "验证设计与比较", "结果一致性与结论边界",
)
ASSESSMENT_ANCHOR = re.compile(
    r"第\s*\d+[^\n。]{0,12}页|\bp\.?\s*\d+|§\s*\d+|(?:图|表|式|定理|引理)\s*\d+",
    re.I,
)
INNOVATION_FIELDS = ("title", "design", "contribution", "evidence")
LIMITATION_SUBSECTIONS = ("实验设计硬伤", "前提假设", "论文未详细说明", "图表瑕疵")
PLACEHOLDER_PATTERNS = ("（请补充", "（请根据", "[待补充", "（待补充", "需人工补充", "{{")
FORBIDDEN_OUTPUTS = (
    "reading_date:",
    "本篇笔记的全部 Obsidian 双链集中于此",
    "核心信息与阅读结论",
)
FORBIDDEN_HEADINGS = ("阅读结论", "一句话判断", "大白话理解", "对 GRACE TWSA 数据重建的启发")
REQUIRED_SECTIONS = (
    "核心信息",
    "公开资源与补充材料定位",
    "全文总结",
    "论文结构与行文逻辑",
    "方法与技术路线",
    "实验证据与结果",
    "论文不足、适用边界与复现条件",
    "论文自身创新点",
)
CHART_TYPE_PATTERN = re.compile(
    r"(?:折线散点图|六边形密度散点图|折线带状图|组合柱状箱线图|"
    r"折线图|散点图|柱状图|箱线图|小提琴图|直方图|热力图|密度图|"
    r"分布图|地图|示意图|流程图|结构图|对比图|组合图|带状图|标识图)"
)
FIGURE_REFERENCE_PATTERN = re.compile(
    r"(?:图|fig(?:ure)?\.?)\s*(?:([A-Za-z]{1,3})\s*)?0*(\d+)([A-Za-z]?)"
    r"(?:\s*[-—–~～至]\s*(?:图|fig(?:ure)?\.?)?\s*(?:([A-Za-z]{1,3})\s*)?0*(\d+)([A-Za-z]?))?",
    re.I,
)
FIGURE_FALLBACK_NAME_PATTERN = re.compile(
    r"(?:图|fig(?:ure)?\.?)[ _-]*(?:[A-Za-z]{1,3}[ _-]*)?0*\d+[A-Za-z]?",
    re.I,
)
FIGURE_ENTRY_PATTERN = re.compile(
    r"^###\s+图\s*((?:[A-Za-z]{1,3})?0*\d+)([A-Za-z]?)\s*[｜|]\s*(\S.*)$",
    re.M | re.I,
)
SOURCE_LOCATION_PATTERN = re.compile(
    r"第\s*\d+[^\n。]{0,12}页|\bp\.?\s*\d+|§\s*[A-Za-z]?\d+(?:\.\d+)*|第\s*\d+(?:\.\d+)*\s*节",
    re.I,
)
FIGURE_NARRATIVE_FIELDS = (
    "研究主张", "实际证据", "正文位置", "安排理由",
    "承接前文", "引向后续", "创新作用", "证据强度与边界",
)
FIGURE_DESIGN_FIELDS = (
    "研究问题", "数据与统计口径", "面板与阅读顺序", "图片类型", "视觉编码",
    "坐标、量纲与单位", "标注与参考信息", "主要读数或结构信息",
    "结论与证据边界", "可借鉴原则", "论文特定限制",
)
NO_FIGURE_FIELDS = ("编号图核验", "替代证据与叙事链", "证据边界", "无编号图说明", "替代证据定位")
RESULT_LIMITATION_PATTERNS = (
    r"(?:未|没有)(?:提供|报告|说明|交代|公开|披露|给出)[^。\n]{0,40}"
    r"(?:基线|消融|代码|流程|算法|定义|样本|训练|复现|检验设定|输入|输出|衔接|不确定性)",
    r"缺少[^。\n]{0,40}(?:基线|消融|代码|流程|算法|定义|样本|复现|实验|检验)",
    r"(?:无法|不能)(?:独立)?复现",
)
EARLY_PAPER_BOUNDARY_PATTERNS = (
    r"^#{3,6}\s+[^\n]*(?:论文[^\n]*不足|结论[^\n]*(?:前提|如何理解)|适用边界|复现条件)",
    r"(?:论文|本文|原文|正文|主文|作者)(?:仍|尚|也)?(?:未|没有)"
    r"(?:提供|报告|说明|交代|公开|披露|给出|纳入|采用|解释|展开)",
    r"(?:缺少|缺乏)[^。\n]{0,40}(?:基线|消融|代码|流程|定义|数据|不确定性|验证|证据)",
    r"(?:只有|在|如果)[^。\n]{0,80}(?:继续成立|继续适用)(?:的)?(?:条件|前提)?",
    r"(?:该|这些|上述|本)?(?:实验|测试数值|数值|结果|结论|投影)[^。\n]{0,50}"
    r"(?:只能|不能|无法)(?:直接)?(?:代表|检验|证明|替代|排除|当作)",
)
VAGUE_STYLE_PATTERNS = (
    r"(?:这项工作|本文|本研究)的(?:核心)?(?:价值|意义)在于",
    r"(?:把|将)[^。\n]{0,80}(?:串成|连接成)[^。\n]{0,30}(?:应用链|完整链条|技术链)",
    r"(?:本文|本研究|这项工作)[^。\n]{0,8}(?:构建|搭建|形成)[^。\n]{0,24}"
    r"(?:完整|系统|一体化)[^。\n]{0,12}(?:框架|链条)",
)
INLINE_CODE_PATTERN = re.compile(r"`[^`\n]*`")
FENCE_PATTERN = re.compile(r"^\s*(`{3,}|~{3,})")
MAX_MATH_ISSUES = 10


def _plain(text: str) -> str:
    text = re.sub(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", lambda m: m[2] or m[1], text)
    return re.sub(r"\s+", "", text)


def _figure_label(prefix: str | None, number: str) -> str:
    return (prefix or "").upper() + str(int(number))


def _figure_sort_key(label: str) -> tuple[str, int]:
    match = re.fullmatch(r"([A-Z]*)(\d+)", label)
    return (match.group(1), int(match.group(2))) if match else (label, 0)


def _figure_text(numbers: set[str] | list[str]) -> str:
    return "、".join(sorted(numbers, key=_figure_sort_key))


def _figure_numbers(text: str) -> set[str]:
    numbers: set[str] = set()
    for match in FIGURE_REFERENCE_PATTERN.finditer(text):
        start_prefix, start, _start_panel, end_prefix, end, _end_panel = match.groups()
        start_label = _figure_label(start_prefix, start)
        if end is None:
            numbers.add(start_label)
            continue
        end_label = _figure_label(end_prefix or start_prefix, end)
        start_number, end_number = int(start), int(end)
        if (end_prefix or start_prefix or "") == (start_prefix or "") and start_number <= end_number and end_number - start_number <= 200:
            numbers.update(_figure_label(start_prefix, str(number)) for number in range(start_number, end_number + 1))
        else:
            numbers.update((start_label, end_label))
    return numbers


def _embedded_figure_numbers(markdown_text: str) -> set[str]:
    numbers: set[str] = set()
    for alt, filename in re.findall(r"!\[([^\]]*)\]\(images/([^\)]+)\)", markdown_text):
        numbers.update(_figure_numbers(f"{alt} {Path(filename).stem}"))
    return numbers


def _inventory_figure_numbers(inventory: list[Any], issues: list[str]) -> list[str]:
    numbers: list[str] = []
    for index, item in enumerate(inventory, 1):
        raw_number: Any = item
        if isinstance(item, dict):
            raw_number = item.get("number", item.get("label", item.get("figure_id")))
        if isinstance(raw_number, int) and not isinstance(raw_number, bool):
            number = str(raw_number)
        elif isinstance(raw_number, str):
            matched = re.fullmatch(
                r"\s*(?:(?:图|fig(?:ure)?\.?)\s*)?([A-Za-z]{1,3})?\s*0*(\d+)\s*",
                raw_number,
                re.I,
            )
            if not matched:
                issues.append(f"图件清单第 {index} 项缺少唯一整图图号，子面板不能代替整图")
                continue
            number = _figure_label(matched.group(1), matched.group(2))
        else:
            issues.append(f"图件清单第 {index} 项缺少图号")
            continue
        if number in numbers:
            issues.append(f"图件清单存在重复图号：图{number}")
        else:
            numbers.append(number)
    return numbers


def _assessment_table_rows(text: str) -> list[list[str]]:
    rows = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 5 and re.fullmatch(r"\d+(?:\.\d+)?%", cells[1]):
            rows.append(cells)
    return rows


def _paper_assessment_issues(logic_text: str) -> list[str]:
    """仅核验人工评分的结构、定位和算术，不推断科研质量。"""
    issues: list[str] = []
    opening = re.search(r"^## 论文评分与总评\s*$", logic_text, re.M)
    continuation = re.search(r"^## 摘要到结论的连续行文分析\s*$", logic_text, re.M)
    if not opening or not continuation or opening.start() >= continuation.start():
        return ["行文逻辑必须先写论文评分与总评，再写摘要到结论的连续行文分析"]
    prefix = re.sub(r"^#(?!#)[^\n]*$", "", logic_text[:opening.start()], flags=re.M)
    if prefix.strip():
        issues.append("论文评分与总评必须位于行文逻辑开头，H1之后不得先放其他正文")
    assessment = logic_text[opening.end():continuation.start()]
    fields: dict[str, str] = {}
    for name in ("评分结论", "评分状态", "评价对象", "评分信心"):
        match = re.search(rf"^\*\*{name}\*\*[：:]\s*(.+)$", assessment, re.M)
        if not match:
            issues.append(f"开篇评分缺少字段：{name}")
        else:
            fields[name] = match.group(1).strip()
    headings = list(re.finditer(r"^### (.+)$", assessment, re.M))
    sections = {
        match.group(1).strip(): assessment[match.end():headings[i + 1].start()
                                         if i + 1 < len(headings) else len(assessment)]
        for i, match in enumerate(headings)
    }
    for name in ("优点", "主要扣分项", "评分明细", "评分依据与判断边界"):
        if not sections.get(name, "").strip():
            issues.append(f"开篇评分缺少实质内容：{name}")
    deferred = fields.get("评分状态", "").startswith("暂缓")
    for name in ("优点", "主要扣分项"):
        if deferred and name == "主要扣分项":
            continue  # 材料受限时没有正式扣分，不强迫为其制造原文缺陷。
        if sections.get(name) and not ASSESSMENT_ANCHOR.search(sections[name]):
            issues.append(f"评分的{name}须标出原文页码、节号或图表等证据位置")
    conclusion = fields.get("评分结论", "")
    if deferred:
        if not all(re.search(rf"{name}\s+暂缓", conclusion) for name in ("行文逻辑", "综合质量")):
            issues.append("材料不足暂缓时，两种评分均须明确暂缓，不能补造数值或及格判定")
        if re.search(r"\d+(?:\.\d+)?\s*/\s*10", assessment):
            issues.append("暂缓评分块不得混入正式十分制分数")
        if re.search(r"[（(](?:未)?及格[）)]", conclusion):
            issues.append("暂缓评分不得判定及格或未及格")
        for cells in _assessment_table_rows(sections.get("评分明细", "")):
            try:
                Decimal(cells[2])
            except InvalidOperation:
                continue
            issues.append("暂缓评分明细不得混入正式数值评分行")
            break
        return issues
    if not fields.get("评分状态", "").startswith("正式评分"):
        issues.append("评分状态须明确为正式评分或材料不足暂缓")
    scores: dict[str, Decimal] = {}
    for name in ("行文逻辑", "综合质量"):
        match = re.search(rf"{name}\s+(\d+(?:\.\d+)?)\s*/\s*10\s*[（(](及格|未及格)[）)]", conclusion)
        if not match:
            issues.append(f"评分结论缺少{name}的十分制分数和及格判定")
            continue
        value = Decimal(match.group(1))
        scores[name] = value
        if not 0 <= value <= 10:
            issues.append(f"{name}分数超出0—10范围")
        if match.group(2) != ("及格" if value >= 6 else "未及格"):
            issues.append(f"{name}的及格判定与6分线不符")
    rows: list[tuple[str, Decimal, Decimal, Decimal]] = []
    for cells in _assessment_table_rows(sections.get("评分明细", "")):
        try:
            weight, value, weighted = Decimal(cells[1][:-1]), Decimal(cells[2]), Decimal(cells[3])
        except InvalidOperation:
            issues.append("评分明细含未填写或无效的数值")
            continue
        if not all(number.is_finite() for number in (weight, value, weighted)):
            issues.append("评分明细数值必须有限")
            continue
        if not 0 <= value <= 10:
            issues.append(f"评分维度超出0—10范围：{cells[0]}")
        if abs(value * weight / 100 - weighted) > Decimal("0.005"):
            issues.append(f"评分明细的加权分计算错误：{cells[0]}")
        if not ASSESSMENT_ANCHOR.search(cells[4]):
            issues.append(f"评分明细缺少原文依据位置：{cells[0]}")
        rows.append((cells[0].strip("* "), weight, value, weighted))
    if tuple(row[0] for row in rows) != ASSESSMENT_DIMENSIONS:
        issues.append("评分明细须按规定列出五个不同维度，不得重复或替换维度")
    if tuple(row[1] for row in rows) != ASSESSMENT_WEIGHTS:
        issues.append("评分明细须完整列出五个维度，权重依次为10%、20%、25%、20%、25%")
    elif rows:
        total = sum(row[1] * row[2] / 100 for row in rows).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if scores.get("综合质量") != total:
            issues.append("综合质量分数与明细加权结果不一致")
        if "行文" not in rows[1][0] or scores.get("行文逻辑") != rows[1][2]:
            issues.append("行文逻辑分数与行文维度明细不一致")
    return issues


def _continuous_logic_text(logic_text: str) -> str:
    match = re.search(r"^## 摘要到结论的连续行文分析\s*$", logic_text, re.M)
    return logic_text[match.start():] if match else logic_text


def _logic_quality_issues(logic_text: str) -> list[str]:
    issues = _paper_assessment_issues(logic_text)
    logic_text = _continuous_logic_text(logic_text)
    if "| 原文章节" in logic_text:
        issues.append("行文逻辑不得保留旧逻辑表或逐行转写")
    formulaic_count = logic_text.count(FORMULAIC_LOGIC_PHRASE)
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", logic_text) if part.strip()]
    if formulaic_count >= 2 and paragraphs and formulaic_count / len(paragraphs) >= 0.2:
        issues.append("行文逻辑存在连续模板句；应直接解释作者写作目的和前后承接，不得套用在行文上句式")
    directory_lines = DIRECTORY_LOGIC_LINE.findall(logic_text)
    if len(directory_lines) >= 2:
        issues.append("行文逻辑不得由加粗目录短句连续堆叠；应按原文顺序展开连续分析")
    return issues


def _route_evaluation_body(method_body: str) -> str:
    match = re.search(r"^### 技术路线评价\s*$", method_body, re.M)
    if not match:
        return ""
    following = re.search(r"^###\s+", method_body[match.end():], re.M)
    end = match.end() + following.start() if following else len(method_body)
    return method_body[match.end():end]


def _method_route_issues(method_body: str) -> list[str]:
    """检查数据流路线的可读结构；模块语义及创新归属仍须对照原文。"""
    issues: list[str] = []
    route_matches = list(re.finditer(r"^### 技术路线总览\s*$", method_body, re.M))
    evaluation_matches = list(re.finditer(r"^### 技术路线评价\s*$", method_body, re.M))
    if len(route_matches) != 1 or len(evaluation_matches) != 1:
        return ["方法章必须各含一个技术路线总览和技术路线评价"]
    route = route_matches[0]
    evaluation = evaluation_matches[0]
    if route.start() >= evaluation.start():
        return ["技术路线评价必须紧接在技术路线总览之后"]
    overview = method_body[route.end():evaluation.start()]
    if re.search(r"^###\s+", overview, re.M):
        issues.append("技术路线评价必须紧接完整路线，详细公式和方法小节放在评价之后")
    steps = list(re.finditer(r"^####\s+(\d+)\.\s+(.+)$", overview, re.M))
    if not steps:
        issues.append("技术路线总览必须按真实执行顺序拆分重要步骤")
    elif [int(step.group(1)) for step in steps] != list(range(1, len(steps) + 1)):
        issues.append("技术路线步骤必须从1开始连续编号，保持真实执行顺序")
    if steps and not re.search(r"(?:数据|资料|文献|证据).*(?:获取|来源|下载|收集)", steps[0].group(2)):
        issues.append("技术路线必须从数据或资料获取/来源开始，不能直接从模型组件开始")
    for index, step in enumerate(steps):
        end = steps[index + 1].start() if index + 1 < len(steps) else len(overview)
        body = overview[step.end():end]
        fields = re.findall(r"^\*\*(输入|处理|输出|目的)\*\*[：:]\s*(\S.*)$", body, re.M)
        if tuple(field for field, _ in fields) != ("输入", "处理", "输出", "目的"):
            issues.append(f"路线第{step.group(1)}步必须依次写清输入、处理、输出和目的，且内容不能为空")
    evaluation_body = _route_evaluation_body(method_body)
    if (
        len(_plain(evaluation_body)) < 80
        or any(topic not in evaluation_body for topic in ("衔接", "创新", "证据", "边界"))
        or not ASSESSMENT_ANCHOR.search(evaluation_body)
    ):
        issues.append("技术路线评价须具体说明路线衔接、创新作用、原文证据和适用边界，不能只写路线合理")
    return issues


def _figure_narrative_issues(text: str, inventory: list[str]) -> list[str]:
    """核验图表叙事的两部分结构；图件内容是否忠实仍须对照原文。"""
    issues: list[str] = []
    if any(pattern in text for pattern in PLACEHOLDER_PATTERNS):
        issues.append("图表叙事仍含未填模板或占位内容")
    if re.search(r"论文评分与总评|行文逻辑分|综合质量分", text):
        issues.append("图表叙事不得重复行文逻辑文件中的论文双评分")
    headings = {
        name: list(re.finditer(rf"^##\s+{re.escape(name)}\s*$", text, re.M))
        for name in ("整套图表叙事链", "逐图设计证据")
    }
    if any(len(matches) != 1 for matches in headings.values()):
        issues.append("图表叙事必须且只能包含整套图表叙事链、逐图设计证据两部分")
        return issues
    chain_match = headings["整套图表叙事链"][0]
    design_match = headings["逐图设计证据"][0]
    if chain_match.start() >= design_match.start():
        issues.append("图表叙事必须先写整套图表叙事链，再写逐图设计证据")
        return issues
    parts = {
        "整套图表叙事链": (text[chain_match.end():design_match.start()], FIGURE_NARRATIVE_FIELDS),
        "逐图设计证据": (text[design_match.end():], FIGURE_DESIGN_FIELDS),
    }
    if not inventory:
        values: dict[str, str] = {}
        no_figure_parts = (
            ("整套图表叙事链", ("编号图核验", "替代证据与叙事链", "证据边界")),
            ("逐图设计证据", ("无编号图说明", "替代证据定位")),
        )
        for part_name, required_names in no_figure_parts:
            fields = re.findall(r"^\*\*([^*\n]+)\*\*[：:]\s*(.*)$", parts[part_name][0], re.M)
            for field, _value in fields:
                if field in NO_FIGURE_FIELDS and field not in required_names:
                    issues.append(f"{part_name}含放错部分的无编号图字段：{field}")
            for name in required_names:
                matched = [(field, value.strip()) for field, value in fields if field == name]
                if len(matched) != 1 or not matched[0][1]:
                    issues.append(f"{part_name}必须完整填写且不得留空：{name}")
                else:
                    values[name] = matched[0][1]
        for name in ("替代证据与叙事链", "替代证据定位"):
            if values.get(name) and not SOURCE_LOCATION_PATTERN.search(values[name]):
                issues.append(f"无编号图论文的{name}必须给出页码、节号等可回查位置")
        if re.search(r"^###\s+图", text, re.M):
            issues.append("无编号图论文不得伪造逐图条目")
        return issues

    summaries = list(re.finditer(r"^###\s+整体叙事收束\s*$", parts["整套图表叙事链"][0], re.M))
    summary_body = parts["整套图表叙事链"][0][summaries[0].end():] if summaries else ""
    if len(summaries) != 1 or not _plain(summary_body):
        issues.append("整套图表叙事链末尾必须概括全套图件如何推进论证")
    elif re.search(r"^###\s+", summary_body, re.M):
        issues.append("整体叙事收束必须位于整套图表叙事链末尾，后续不得再添加图表条目")
    for part_name, (body, required_fields) in parts.items():
        all_headings = list(re.finditer(r"^###\s+.*$", body, re.M))
        matches = list(FIGURE_ENTRY_PATTERN.finditer(body))
        if len(re.findall(r"^###\s+图", body, re.M)) != len(matches):
            issues.append(f"{part_name}存在格式不正确的图件条目；须使用图号与具体主题")
        labels: list[str] = []
        entries: dict[str, str] = {}
        for match in matches:
            raw_label, panel, _title = match.groups()
            label_match = re.fullmatch(r"([A-Za-z]{0,3})0*(\d+)", raw_label, re.I)
            label = _figure_label(label_match.group(1), label_match.group(2)) if label_match else raw_label.upper()
            if panel:
                issues.append(f"{part_name}的子面板图{label}{panel}不能代替整图图{label}条目")
                continue
            if label in entries:
                issues.append(f"{part_name}存在重复图件条目：图{label}")
                continue
            labels.append(label)
            following = [heading for heading in all_headings if heading.start() > match.start()]
            end = following[0].start() if following else len(body)
            entries[label] = body[match.end():end]
        missing = [label for label in inventory if label not in labels]
        unexpected = [label for label in labels if label not in inventory]
        if missing:
            issues.append(f"{part_name}缺少独立图件条目：图{_figure_text(missing)}")
        if unexpected:
            issues.append(f"{part_name}含清单外虚构图件：图{_figure_text(unexpected)}")
        if not missing and not unexpected and labels != inventory:
            issues.append(f"{part_name}必须按figure_inventory的原文安排顺序逐图展开，不得错序或重复")
        for label, entry in entries.items():
            if label not in inventory:
                continue
            fields = re.findall(r"^\*\*([^*\n]+)\*\*[：:]\s*(.*)$", entry, re.M)
            relevant = [(name, value.strip()) for name, value in fields if name in required_fields]
            if tuple(name for name, _ in relevant) != required_fields:
                issues.append(f"{part_name}的图{label}必须按规定顺序完整填写全部字段")
            for name, value in relevant:
                if not value:
                    issues.append(f"{part_name}的图{label}字段不得为空：{name}")
            if part_name == "整套图表叙事链":
                location = next((value for name, value in relevant if name == "正文位置"), "")
                if location and not SOURCE_LOCATION_PATTERN.search(location):
                    issues.append(f"整套图表叙事链的图{label}正文位置必须包含页码、节号等原文锚点")
    return issues


def _math_format_issues(markdown_text: str) -> list[str]:
    """拦截 Obsidian 无法按块级公式渲染的写法；跳过 frontmatter 与代码块/行内代码。"""
    issues: list[str] = []
    lines = markdown_text.split("\n")
    frontmatter_end = -1
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                frontmatter_end = idx
                break
    in_math = False
    open_lineno = 0
    in_fence = False
    fence_char, fence_len = "", 0
    for idx, line in enumerate(lines):
        if idx <= frontmatter_end:
            continue
        lineno = idx + 1
        fm = FENCE_PATTERN.match(line)
        if in_fence:
            if fm:
                token = fm.group(1)
                if token[0] == fence_char and len(token) >= fence_len and set(line.strip()) == {fence_char}:
                    in_fence = False
            continue
        if fm:
            token = fm.group(1)
            in_fence, fence_char, fence_len = True, token[0], len(token)
            continue
        visible = INLINE_CODE_PATTERN.sub("", line)
        if line != "$$" and "$$" in visible:
            issues.append(f"公式格式错误：第 {lineno} 行的 $$ 未顶格独占一行（禁止单行 $$...$$ 或与文字同行）")
            continue
        if line == "$$":
            if not in_math:
                if idx > 0 and lines[idx - 1].strip() != "":
                    issues.append(f"公式格式错误：第 {lineno} 行开始 $$ 前必须留空行（不得紧贴正文）")
                in_math, open_lineno = True, lineno
            else:
                if lineno == open_lineno + 1:
                    issues.append(f"公式格式错误：第 {lineno} 行 $$ 公式块为空")
                if idx + 1 < len(lines) and lines[idx + 1].strip() != "":
                    issues.append(f"公式格式错误：第 {lineno} 行闭合 $$ 后必须留空行（不得紧贴正文）")
                in_math = False
            continue
        if in_math:
            if not line.strip():
                issues.append(f"公式格式错误：第 {lineno} 行 $$ 公式块内部含空行（会截断块级公式）")
            elif "$" in visible:
                issues.append(f"公式格式错误：第 {lineno} 行 $$ 公式块内部含单个 $")
        else:
            if "$" in visible:
                issues.append(f"公式格式错误：第 {lineno} 行正文含 $（禁止行内 $...$ 或裸露 $，显示公式用独占行 $$）")
    if in_math:
        issues.append(f"公式格式错误：第 {open_lineno} 行开始的 $$ 公式块未闭合")
    if len(issues) > MAX_MATH_ISSUES:
        hidden = len(issues) - MAX_MATH_ISSUES
        return issues[:MAX_MATH_ISSUES] + [f"公式格式错误：另有 {hidden} 处 $$ 格式问题从略"]
    return issues


def _result(issues: list[str], placeholder_count: int = 0) -> dict[str, Any]:
    # score 仅兼容旧调用接口，不是论文质量或迁移价值评分。
    return {
        "pass": not issues,
        "score": 0 if issues else 100,
        "issues": issues,
        "should_retry": False,
        "quality_fail": bool(issues),
        "placeholder_count": placeholder_count,
        "requires_semantic_review": True,
    }


def review_math_format(markdown_text: str) -> dict[str, Any]:
    """单独检查任意一段 Markdown 的 $$ 公式排版是否符合 Obsidian 块级三行格式。"""
    if not isinstance(markdown_text, str) or not markdown_text.strip():
        return _result(["未提供待检查公式格式的 Markdown 文本"])
    return _result(_math_format_issues(markdown_text))


def review_markdown_only(markdown_text: str) -> dict[str, Any]:
    """检测空章节、未填模板、公式分隔符格式、草稿状态及重复段落，不能证明科学事实正确。"""
    issues: list[str] = _math_format_issues(markdown_text)
    placeholder_count = sum(markdown_text.count(x) for x in PLACEHOLDER_PATTERNS)
    if not markdown_text.strip():
        return _result(["未提供成稿，无法检查最终输出"])
    opening_summaries = re.findall(r"(?m)^\*\*一句话总结\*\*：[^\n]+$", markdown_text)
    if len(opening_summaries) != 1:
        issues.append("开篇必须且只能有一句话总结，直接说明方法、工作和结论")
    if placeholder_count:
        issues.append(f"成稿仍含未填模板（{placeholder_count} 处）")
    for forbidden in FORBIDDEN_OUTPUTS:
        if forbidden in markdown_text:
            issues.append(f"成稿仍含已取消的阅读记录或结构说明：{forbidden}")
    if any(re.search(pattern, markdown_text) for pattern in VAGUE_STYLE_PATTERNS):
        issues.append("成稿含抽象评价；应直接说明输入、处理、输出或证据结论")
    image_refs = re.findall(r"!\[([^\]]*)\]\(images/([^\)]+)\)", markdown_text)
    for _alt, filename in image_refs:
        stem = Path(filename).stem
        if FIGURE_FALLBACK_NAME_PATTERN.fullmatch(stem):
            continue
        semantic_stem = re.sub(r"^图?(?:[A-Za-z]{1,3})?\d+[A-Za-z]?[_-]*", "", stem)
        chart_type = CHART_TYPE_PATTERN.search(semantic_stem)
        purpose = semantic_stem[:chart_type.start()].strip("_- ") if chart_type else ""
        if not chart_type or len(purpose) < 2:
            issues.append(f"图表文件名须包含实验目的和图表类型：{filename}")
    prose = re.sub(r"!\[[^\]]*\]\([^\)]+\)", "", markdown_text)
    mentioned_figures = _figure_numbers(prose)
    embedded_figures = _embedded_figure_numbers(markdown_text)
    missing_figures = sorted(mentioned_figures - embedded_figures, key=_figure_sort_key)
    if missing_figures:
        issues.append(f"缺少原文编号图：图{_figure_text(missing_figures)}；所有编号图都必须提取并在正文引用")
    if re.search(r"^status:\s*['\"]?draft\b", markdown_text, re.M):
        issues.append("当前文档标记为草稿，不能作为精读成稿")
    date_match = re.search(r"^date:\s*(.*?)\s*$", markdown_text, re.M)
    if not date_match or date_match.group(1).strip(" '\"").lower() in {"", "null", "none", "~"}:
        issues.append("frontmatter 的 date 必须至少填写已核实的发表年份")
    headings = list(re.finditer(r"^##(?!#)\s+(.+)$", markdown_text, re.M))
    for heading in headings:
        title = heading[1].strip()
        if any(title.endswith(forbidden) for forbidden in FORBIDDEN_HEADINGS):
            issues.append(f"成稿含有全文总结之外的重复结论章节：{title}")
    section_bodies: dict[str, str] = {}
    for required in REQUIRED_SECTIONS:
        matched = [i for i, heading in enumerate(headings) if heading[1].strip().endswith(required)]
        if len(matched) != 1:
            issues.append(f"必需章节缺失或重复：{required}")
            continue
        i = matched[0]
        end = headings[i + 1].start() if i + 1 < len(headings) else len(markdown_text)
        body = markdown_text[headings[i].end():end]
        section_bodies[required] = body
        substantive = re.sub(r"^\s*#{1,6}[^\n]*$", "", body, flags=re.M)
        if not re.sub(r"[\s\-*|>]+", "", substantive):
            issues.append(f"章节没有实质内容：{required}")
    ordered_positions: list[int] = []
    for required in REQUIRED_SECTIONS:
        matched = [heading.start() for heading in headings if heading[1].strip().endswith(required)]
        if len(matched) == 1:
            ordered_positions.append(matched[0])
    if ordered_positions != sorted(ordered_positions):
        issues.append("章节顺序不符合规范；公开资源应位于全文总结之前")
    result_body = section_bodies.get("实验证据与结果", "")
    issues.extend(_method_route_issues(section_bodies.get("方法与技术路线", "")))
    if any(re.search(pattern, result_body) for pattern in RESULT_LIMITATION_PATTERNS):
        issues.append("实验结果章混入方法缺项或复现不足；应移至论文不足章节")
    for section in ("全文总结", "论文结构与行文逻辑", "方法与技术路线", "实验证据与结果"):
        body = section_bodies.get(section, "")
        if section == "方法与技术路线":
            # 路线评价允许讨论证据边界；详细论文级不足仍留在第8章。
            body = body.replace(_route_evaluation_body(body), "")
        if any(re.search(pattern, body, re.M) for pattern in EARLY_PAPER_BOUNDARY_PATTERNS):
            issues.append(f"{section}混入论文不足或成立假设；应统一移至第 8 章")
    limitation_body = section_bodies.get("论文不足、适用边界与复现条件", "")
    logic_body = section_bodies.get("论文结构与行文逻辑", "")
    if not re.search(r"(?<!!)\[[^\]\n]+\]\((?:\./)?行文逻辑\.md\)", logic_body):
        issues.append("行文逻辑必须独立保存为行文逻辑.md，主笔记仅保留普通链接")
    if not re.search(r"(?<!!)\[[^\]\n]+\]\((?:\./)?图表叙事\.md\)", logic_body):
        issues.append("图表叙事必须独立保存为图表叙事.md，主笔记仅保留普通链接")
    limitation_headings = {
        re.sub(r"^\d+[.、]\s*", "", title.strip())
        for title in re.findall(r"^###\s+(.+)$", limitation_body, re.M)
    }
    for subsection in LIMITATION_SUBSECTIONS:
        if subsection not in limitation_headings:
            issues.append(f"论文不足章节缺少分类：{subsection}")
    seen: set[str] = set()
    for paragraph in re.split(r"\n\s*\n", markdown_text):
        # 短字段/图注的自然重复不算整段复述。
        normalized = _plain(paragraph)
        if len(normalized) >= 80 and not paragraph.lstrip().startswith(("#", "|", "$$")):
            if normalized in seen:
                issues.append("存在重复的正文段落，应保留一次完整说明")
                break
            seen.add(normalized)
    return _result(issues, placeholder_count)


def review_analysis(
    analysis_data: dict[str, Any],
    markdown_text: str = "",
    logic_text: str | None = None,
    figure_text: str | None = None,
) -> dict[str, Any]:
    """区分原文提取资料与 Agent 精读结果，按内容与证据检查成稿。"""
    markdown_result = review_markdown_only(markdown_text)
    issues = list(markdown_result["issues"])
    inventory = analysis_data.get("figure_inventory")
    inventory_figures: list[str] = []
    if not isinstance(inventory, list):
        issues.append("尚未建立原文编号图清单：figure_inventory")
    else:
        inventory_figures = _inventory_figure_numbers(inventory, issues)
        missing_inventory_figures = sorted(set(inventory_figures) - _embedded_figure_numbers(markdown_text), key=_figure_sort_key)
        if missing_inventory_figures:
            issues.append(f"图件清单尚未全部嵌入：图{_figure_text(missing_inventory_figures)}")
    reading = analysis_data.get("reading", {})
    if not isinstance(reading, dict):
        reading = {}
    rendered = _plain(markdown_text)
    for field in READING_FIELDS:
        value = reading.get(field)
        if not isinstance(value, str) or not value.strip():
            issues.append(f"尚未完成精读内容：reading.{field}；原文提取资料不能替代成稿")
        elif any(p in value for p in PLACEHOLDER_PATTERNS):
            issues.append(f"精读字段仍为未填模板：reading.{field}")
        elif _plain(value) not in rendered:
            issues.append(f"精读内容未完整呈现在成稿：reading.{field}")
        if field == "one_sentence_summary" and isinstance(value, str):
            if len(value.strip().splitlines()) != 1 or len(re.findall(r"[。！？]", value)) > 1:
                issues.append("reading.one_sentence_summary 必须是一句单行中文总结")
    other_reading = "\n".join(
        value for key, value in reading.items()
        if key != "figure_narrative" and isinstance(value, str)
    )
    unlisted_figures = (
        _figure_numbers(other_reading) | _embedded_figure_numbers(markdown_text)
    ) - set(inventory_figures)
    if unlisted_figures:
        issues.append(f"图件清单遗漏了其他分析或正文引用中的编号图：图{_figure_text(unlisted_figures)}")
    figure_narrative = reading.get("figure_narrative")
    if not isinstance(figure_narrative, str) or not figure_narrative.strip():
        issues.append("尚未完成精读内容：reading.figure_narrative；无法生成独立图表叙事")
    else:
        issues.extend(_figure_narrative_issues(figure_narrative, inventory_figures))
        if figure_text is not None:
            if not figure_text.strip():
                issues.append("缺少独立的图表叙事.md 文件或文件为空")
            else:
                metadata = analysis_data.get("metadata", {})
                title = metadata.get("title", "") if isinstance(metadata, dict) else ""
                expected_figure = f"# 图表叙事：{title}\n\n{figure_narrative.strip()}\n"
                if _plain(expected_figure) != _plain(figure_text):
                    issues.append("图表叙事.md 未完整呈现 reading.figure_narrative，或 H1/正文含额外改动")
                issues.extend(_figure_narrative_issues(figure_text, inventory_figures))
    argument_flow = reading.get("argument_flow")
    if not isinstance(argument_flow, str) or not argument_flow.strip():
        issues.append("尚未完成精读内容：reading.argument_flow；无法生成独立行文逻辑")
    else:
        for level in LOGIC_LEVELS:
            if level not in argument_flow:
                issues.append(f"独立行文逻辑缺少层次：{level}")
        issues.extend(_logic_quality_issues(argument_flow))
        if any(
            re.search(rf"^##\s+{re.escape(heading)}", argument_flow, re.M)
            for heading in BUCKETED_LOGIC_HEADINGS
        ):
            issues.append("行文逻辑不得拆成论证主线、图文证据单元、关键位置三个并列部分；应按原文顺序连续行文分析")
        if logic_text is not None:
            if not logic_text.strip():
                issues.append("缺少独立的行文逻辑.md 文件")
            else:
                if _plain(argument_flow) not in _plain(logic_text):
                    issues.append("行文逻辑.md 未完整呈现 reading.argument_flow")
                for level in LOGIC_LEVELS:
                    if level not in logic_text:
                        issues.append(f"行文逻辑.md 缺少层次：{level}")
                issues.extend(_logic_quality_issues(logic_text))
                if any(
                    re.search(rf"^##\s+{re.escape(heading)}", logic_text, re.M)
                    for heading in BUCKETED_LOGIC_HEADINGS
                ):
                    issues.append("行文逻辑.md 不得拆成论证主线、图文证据单元、关键位置三个并列部分；应按原文顺序连续行文分析")
        logic_for_figures = logic_text if logic_text is not None else argument_flow
        missing_logic_figures = sorted(set(inventory_figures) - _figure_numbers(_continuous_logic_text(logic_for_figures)), key=_figure_sort_key)
        if missing_logic_figures:
            issues.append(f"独立行文逻辑尚未逐图讲解：图{_figure_text(missing_logic_figures)}")
    points = analysis_data.get("innovation_points")
    if not isinstance(points, list):
        issues.append("尚未提供有论文依据的论文创新点；不能由模型标签补造创新")
    elif not points:
        reason = analysis_data.get("innovation_note", "")
        if analysis_data.get("innovation_status") != "not_applicable" or not isinstance(reason, str) or not reason.strip():
            issues.append("创新点为空时须明确不适用判定和具体论文依据")
        elif _plain(reason) not in rendered:
            issues.append("不适用原因未写入成稿")
    else:
        seen_points: set[str] = set()
        for index, point in enumerate(points, 1):
            if not isinstance(point, dict):
                issues.append(f"创新点 {index} 不是字段完整的记录")
                continue
            for field in INNOVATION_FIELDS:
                value = point.get(field)
                if not isinstance(value, str) or not value.strip():
                    issues.append(f"创新点 {index} 缺少 {field}")
                elif any(p in value for p in PLACEHOLDER_PATTERNS):
                    issues.append(f"创新点 {index} 的 {field} 仍为模板")
                elif _plain(value) not in rendered:
                    issues.append(f"创新点 {index} 的 {field} 未写入成稿")
            design = point.get("design", "")
            contribution = point.get("contribution", "")
            evidence = point.get("evidence", "")
            signature = (
                _plain(design + contribution + evidence)
                if all(isinstance(value, str) for value in (design, contribution, evidence))
                else ""
            )
            if signature and signature in seen_points:
                issues.append(f"创新点 {index} 与已有条目重复")
            seen_points.add(signature)
        method_body = reading.get("method", "")
        if isinstance(method_body, str):
            if "[本文创新]" not in method_body:
                issues.append("技术路线未标出[本文创新]的实际流程落点；须与论文自身创新点对应")
    if isinstance(points, list) and not points and analysis_data.get("innovation_status") == "not_applicable":
        method_body = reading.get("method", "")
        if isinstance(method_body, str) and "[本文创新]" in method_body:
            issues.append("已判定无本文创新时，技术路线不得给常规步骤添加[本文创新]标记")
    for side_text in (
        logic_text if logic_text is not None else argument_flow,
        figure_text if figure_text is not None else figure_narrative,
    ):
        if isinstance(side_text, str) and side_text.strip():
            issues.extend(_math_format_issues(side_text))
    return _result(issues, markdown_result["placeholder_count"])


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        print("用法：python review_analysis.py analysis.json [note.md]")
        sys.exit(1)
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    note_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    markdown = note_path.read_text(encoding="utf-8-sig") if note_path else ""
    logic_path = note_path.parent / "行文逻辑.md" if note_path else None
    logic = logic_path.read_text(encoding="utf-8-sig") if logic_path and logic_path.exists() else ""
    figure_path = note_path.parent / "图表叙事.md" if note_path else None
    figure = figure_path.read_text(encoding="utf-8-sig") if figure_path and figure_path.exists() else ""
    result = review_analysis(data, markdown, logic, figure)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["pass"] else 1)

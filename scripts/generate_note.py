#!/usr/bin/env python3
"""
Deep Read Paper - Markdown笔记生成脚本
根据分析结果生成主笔记、独立的行文逻辑文件和图表叙事文件
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from filelock import FileLock
from review_analysis import review_analysis

# 默认输出路径
DEFAULT_OUTPUT_DIR = Path(os.environ.get("DEEP_READ_OUTPUT_DIR", str(Path.cwd() / "paper-notes")))
SUMMARY_CSV = DEFAULT_OUTPUT_DIR / "论文汇总.csv"
SUMMARY_JSON = DEFAULT_OUTPUT_DIR / "论文汇总.json"
SUMMARY_LOCK = DEFAULT_OUTPUT_DIR / "论文汇总.lock"
TEMP_BACKUP_DIR = Path(os.environ.get("DEEP_READ_TEMP_BACKUP_DIR", str(Path.home() / "Desktop" / "temp")))


JUNK_TITLE_PATTERNS = [
    r"manuscript submitted to",
    r"Microsoft Word\s*-",
    r"In this study,?\s+we exemplify",
    r"TWSA estimates into daily values",
    r"^\s*$",
]


def _is_junk_title(title: str) -> bool:
    """判断 deeppapernote 提取的标题是否为无意义的占位/模板文本。"""
    if not title:
        return True
    return any(re.search(p, title, re.IGNORECASE) for p in JUNK_TITLE_PATTERNS)


def _looks_like_path(text: str) -> bool:
    """判断文本是否为文件路径。"""
    if not text:
        return False
    return bool(re.search(r"[A-Za-z]:[\\/]|\\|\.(pdf|pptx?|docx?|zip|rar)\s*$", text, re.IGNORECASE))


def _extract_title_from_filename(path_text: str) -> Optional[str]:
    """从文件路径中尝试提取论文标题。"""
    try:
        name = Path(path_text).name
    except Exception:
        return None
    name = re.sub(r"\.(pdf|pptx?|docx?|zip|rar)$", "", name, flags=re.IGNORECASE)
    if " " not in name and "_" in name:
        name = name.replace("_", " ")
    name = name.strip()
    if len(name) >= 12 and not _looks_like_path(name):
        return name
    return None


def generate_note(
    analysis_data: dict[str, Any],
    output_dir: Optional[str] = None,
    images: list[dict[str, Any]] = None,
    source_pdf_path: Optional[str] = None,
    temp_backup: bool = False,
    attempt: int = 1
) -> str:
    """保存精读笔记；通过结构与证据审查后才复制 PDF、更新汇总和按需导出路线。

    返回论文目录，兼容旧入口。审查未通过时只保存明确标注的草稿。
    """
    metadata = analysis_data.get("metadata", {})
    title = metadata.get("title", "未知标题")
    if source_pdf_path and (_looks_like_path(title) or _is_junk_title(title)):
        filename_title = _extract_title_from_filename(source_pdf_path)
        if filename_title:
            title = filename_title
            metadata["title"] = title

    base_dir = Path(output_dir).absolute() if output_dir else DEFAULT_OUTPUT_DIR.absolute()
    title_zh = metadata.get("title_zh", "").strip()
    if not title_zh and re.search(r"[\u3400-\u9fff]", title):
        title_zh = title.strip()
    if not title_zh or not re.search(r"[\u3400-\u9fff]", title_zh):
        raise ValueError("metadata.title_zh 必须提供经原文核实的完整中文译名，不能用英文题名建立结果目录")
    folder_name = _clean_folder_name(title_zh, base_dir)
    if os.name == "nt" and max(
        len(str(get_note_path(base_dir / folder_name)).encode("utf-16-le")) // 2,
        len(str(base_dir / folder_name / (_title_filename_stem(title, ".pdf") + ".pdf")).encode("utf-16-le")) // 2,
    ) >= 260:
        base_dir = _filesystem_path(base_dir)
    paper_dir = base_dir / folder_name
    paper_dir.mkdir(parents=True, exist_ok=True)
    output_file = get_note_path(paper_dir)

    md_content = _build_markdown(
        title=title,
        authors=metadata.get("authors", []),
        year=metadata.get("year", ""),
        doi=metadata.get("doi", ""),
        arxiv_id=metadata.get("arxiv_id", ""),
        abstract=metadata.get("abstract", ""),
        venue=metadata.get("venue", ""),
        publication_date=metadata.get("publication_date"),
        institution=metadata.get("institution", ""),
        sections=analysis_data.get("sections", {}),
        tables=analysis_data.get("tables", []),
        limitations=analysis_data.get("limitations", []),
        images=images or [],
        tags=analysis_data.get("tags", {}),
        attempt=attempt,
        analysis_data=analysis_data,
    )
    reading = analysis_data.get("reading", {})
    if not isinstance(reading, dict):
        reading = {}
    logic_content = (
        f"# 行文逻辑：{title}\n\n"
        + _plain_wikilinks(_reading_content(reading, "argument_flow"))
        + "\n"
    )
    logic_file = paper_dir / "行文逻辑.md"
    figure_content = (
        f"# 图表叙事：{title}\n\n"
        + _plain_wikilinks(_reading_content(reading, "figure_narrative"))
        + "\n"
    )
    figure_file = paper_dir / "图表叙事.md"
    quality = review_analysis(analysis_data, md_content, logic_content, figure_content)
    if not quality["pass"]:
        md_content = md_content.replace("status: pending", "status: draft", 1)
        reasons = "；".join(quality.get("issues", [])) or "精读内容或证据尚不完整"
        notice = (
            "> [!warning] 待精读草稿：质量审查未通过\n"
            f"> {_plain_wikilinks(reasons)}。尚未归档 PDF 或更新汇总。\n\n"
        )
        md_content = md_content.replace(f"# {title}\n\n", f"# {title}\n\n{notice}", 1)
        output_file.write_text(md_content, encoding="utf-8")
        logic_file.write_text(logic_content, encoding="utf-8")
        figure_file.write_text(figure_content, encoding="utf-8")
        print(f"[草稿] 待精读，质量审查未通过：{output_file}")
        return str(paper_dir)

    md_content = md_content.replace("status: pending", "status: ready", 1)
    output_file.write_text(md_content, encoding="utf-8")
    logic_file.write_text(logic_content, encoding="utf-8")
    figure_file.write_text(figure_content, encoding="utf-8")
    if images:
        (paper_dir / "images").mkdir(parents=True, exist_ok=True)
    if analysis_data.get("export_workflow") is True:
        generate_workflow_document(analysis_data, paper_dir)
    archived_pdf = _archive_source_pdf(source_pdf_path, paper_dir, title, temp_backup=temp_backup)
    update_summary_table(analysis_data, paper_dir, archived_pdf, summary_dir=base_dir)
    print(f"[信息] 成稿结构与证据字段检查通过，原文语义核验仍需阅读审查：{output_file}")
    return str(paper_dir)


def _plain_wikilinks(text: str) -> str:
    """正文保留双链显示文本，链接只由文首总览提供。"""
    return re.sub(r"\[\[([^\]\n]+)\]\]", lambda match: match.group(1).split("|")[-1], text)


def _build_markdown(
    title: str,
    authors: list[str],
    year: str,
    doi: str,
    arxiv_id: str,
    abstract: str,
    venue: str,
    publication_date: str,
    institution: str,
    sections: dict[str, Any],
    tables: list[dict[str, Any]],
    limitations: list[dict[str, Any]],
    images: list[dict[str, Any]] = None,
    tags: dict[str, Any] = None,
    attempt: int = 1,
    analysis_data: Optional[dict[str, Any]] = None,
) -> str:
    """渲染结构化精读稿；保留旧参数，提取资料不能充当已精读结论。"""
    images = images or []
    tags = tags or {}
    analysis_data = analysis_data or {}
    reading = analysis_data.get("reading", {})
    if not isinstance(reading, dict):
        reading = {}
    metadata = analysis_data.get("metadata", {})
    frontmatter_date = publication_date or year
    date_value = json.dumps(str(frontmatter_date), ensure_ascii=False) if frontmatter_date else "null"
    publication_date_value = (
        json.dumps(str(publication_date), ensure_ascii=False) if publication_date else "null"
    )
    lines = [
        "---",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"date: {date_value}",
        f"publication_date: {publication_date_value}",
        "status: pending",
        "tags:",
        "  - papers/GRACE",
        "  - reading/深度精读",
    ]
    if tags.get("task_type"):
        lines.append(f'  - task/{tags["task_type"]}')
    for model in tags.get("model_names", []):
        lines.append(f"  - model/{model}")
    for feature in tags.get("features", []):
        lines.append(f"  - feature/{feature}")
    lines.extend([
        "aliases:",
        f"  - {json.dumps(_slugify(title[:20]), ensure_ascii=False)}",
        "cssclasses:",
        "  - paper-note",
        "---", "", f"# {title}", "",
        f'**一句话总结**：{_plain_wikilinks(_reading_content(reading, "one_sentence_summary"))}',
        "",
    ])
    lines.extend(_build_wikilink_overview(tags))
    body = ["## 核心信息", ""]
    if metadata.get("title_zh"):
        body.append(f'- **中文标题**：{metadata["title_zh"]}')
    body.append(f'- **作者**：{", ".join(authors) if authors else "未知"}')
    corresponding = metadata.get("corresponding_author")
    if corresponding:
        corresponding = ", ".join(corresponding) if isinstance(corresponding, list) else corresponding
        body.append(f"- **通讯作者**：{corresponding}")
    for label, value in (("机构", institution), ("发表年份", year), ("发表渠道", venue),
                         ("发表日期", publication_date), ("DOI", doi), ("arXiv", arxiv_id)):
        if value:
            body.append(f"- **{label}**：{value}")
    paper_url = metadata.get("paper_url") or (f"https://doi.org/{doi}" if doi else
                                              f"https://arxiv.org/abs/{arxiv_id}" if arxiv_id else "")
    body.extend(["", "## 公开资源与补充材料定位", ""])
    resource_text = _reading_content(reading, "public_resources")
    for label, value in (("论文入口", paper_url), ("原文 PDF", metadata.get("pdf_url")),
                         ("代码/项目", metadata.get("code_url")),
                         ("数据/资源", metadata.get("data_url"))):
        if value and value not in resource_text:
            body.append(f"- [{label}]({value})")
    body.extend([resource_text, "", "## 全文总结", "", _reading_content(reading, "summary"), "",
                 "## 论文结构与行文逻辑", "", "[摘要到结论的连续行文分析](行文逻辑.md)", "",
                 "[整套图表叙事与逐图设计证据](图表叙事.md)", ""])
    for heading, key in (("方法与技术路线", "method"),
                         ("实验证据与结果", "experiments"),
                         ("论文不足、适用边界与复现条件", "limitations")):
        body.extend([f"## {heading}", "", _reading_content(reading, key), ""])
        selected = [img for img in images if
                    (key == "method" and img.get("section") == "method") or
                    (key == "experiments" and img.get("section") != "method")]
        for img in selected:
            filename = img.get("filename", "")
            if filename:
                caption = img.get("caption") or filename
                body.extend([f"![{caption}](images/{filename})",
                             f'*{caption}（原文第 {img.get("page", "未知")} 页）*', ""])
        if key == "limitations" and limitations:
            body.extend(["### 资料与分析限制", ""])
            for limitation in limitations:
                reason = limitation.get("reason", "")
                impact = limitation.get("impact", "")
                if reason or impact:
                    body.extend([f"{reason}" + (f"；影响：{impact}" if impact else ""), ""])
        if key == "limitations":
            next_steps = reading.get("next_steps")
            if isinstance(next_steps, str) and next_steps.strip():
                body.extend(["### 需要进一步核实的事项", "", next_steps.strip(), ""])
    body.extend(_build_innovation_points(analysis_data))
    related_work = reading.get("related_work")
    if isinstance(related_work, str) and related_work.strip():
        body.extend(["## 关键文献", "", related_work.strip(), ""])
    # 原始 sections、tables 和 abstract 是提取资料，不能替代 reading 语义稿。
    lines.extend(_plain_wikilinks("\n".join(body)).splitlines())
    return "\n".join(lines) + "\n"


def _reading_content(reading: dict[str, Any], key: str) -> str:
    value = reading.get(key)
    if isinstance(value, str) and value.strip():
        return value.strip()
    return "待精读：未提供此部分的完整阅读分析；原始提取资料不能代替已经核验的解释。"


def _build_innovation_points(analysis_data: dict[str, Any]) -> list[str]:
    """解释论文自身创新，不从模型标签或通用研究方向补造内容。"""
    lines = ["## 论文自身创新点", ""]
    points = analysis_data.get("innovation_points")
    if not isinstance(points, list) or not points:
        note = analysis_data.get("innovation_note")
        if analysis_data.get("innovation_status") == "not_applicable" and isinstance(note, str) and note.strip():
            lines.extend(["未发现有论文证据支持的明确创新点。", "", note.strip(), ""])
        else:
            lines.extend(["待精读：论文依据未提供，尚不能判断论文自身创新点。", ""])
        return lines
    for index, point in enumerate(points, 1):
        if not isinstance(point, dict):
            lines.extend([f"### 创新点 {index}：待精读", "", "论文依据未提供：创新点条目格式不完整。", ""])
            continue
        title = point.get("title")
        lines.extend([f'### {title if isinstance(title, str) and title.strip() else "待精读创新点"}', ""])
        for label, field in (("创新设计", "design"), ("具体作用", "contribution"),
                             ("论文证据", "evidence")):
            value = point.get(field)
            content = value.strip() if isinstance(value, str) and value.strip() else "依据未提供，待精读核实。"
            lines.extend([f"**{label}**：{content}", ""])
    return lines


def _build_wikilink_overview(tags: dict[str, Any]) -> list[str]:
    """构建开头「🔗 双链总览」章节，集中列出全部双链（正文不再穿插双链）。

    双链来源为自动识别标签 tags；任务组额外并入对应的 TWSA 对齐任务。
    只列出非空分组，组内用 ` · ` 连接。
    """
    task = tags.get("task_type")
    models = tags.get("model_names", [])
    features = tags.get("features", [])

    twsa_align_map = {
        "重建": "GRACE TWSA 重建",
        "预测": "TWSA 预测",
        "降尺度": "TWSA 降尺度",
        "插补": "TWSA 插补",
        "同化": "TWSA 同化",
    }

    task_links = []
    if task:
        task_links.append(f"[[{task}]]")
        if task in twsa_align_map:
            task_links.append(f"[[{twsa_align_map[task]}]]")

    groups = []
    if task_links:
        groups.append("- **任务**：" + " · ".join(task_links))
    if models:
        groups.append("- **模型**：" + " · ".join(f"[[{m}]]" for m in models))
    if features:
        groups.append("- **特点**：" + " · ".join(f"[[{f}]]" for f in features))

    lines = [
        "## 🔗 双链总览",
        "",
    ]
    lines.extend(groups if groups else ["- （未识别到双链标签）"])
    lines.append("")
    return lines


def _slugify(text: str) -> str:
    """生成文件名友好的短标题"""
    slug = re.sub(r'[^\w\s]', '', text)
    slug = re.sub(r'\s+', '_', slug)
    return slug.strip('_')[:30]


def _clean_folder_name(title: str, base_dir: Optional[Path] = None) -> str:
    """生成完整中文目录名，目录组件不为其他文件的扩展名预留空间。"""
    return _title_filename_stem(title)


def get_note_path(paper_dir: Path) -> Path:
    """主笔记独立计算组件长度，保留目录能够容纳的完整中文题名。"""
    return paper_dir / (_title_filename_stem(paper_dir.name, ".md") + ".md")


def _title_filename_stem(title: str, suffix: str = "") -> str:
    """尽量保留题名，仅替换 Windows 非法字符并服从 NTFS 组件上限。"""
    cleaned = re.sub(r"\s+", " ", title).strip()
    cleaned = cleaned.translate(str.maketrans('\\/:*?"<>|', '＼／：＊？＂＜＞｜'))
    cleaned = re.sub(r"[\x00-\x1f]", "", cleaned)
    cleaned = re.sub(r"\.+$", lambda match: "．" * len(match.group()), cleaned)
    if not cleaned:
        raise ValueError("题名清理后为空，必须先核实完整论文题名")
    if re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?", cleaned, re.I):
        cleaned = "＿" + cleaned
    # NTFS 的单组件上限为 255 个 UTF-16 单位；扩展字符占两个单位。
    available = 255 - len(suffix.encode("utf-16-le")) // 2
    encoded = cleaned.encode("utf-16-le")
    if len(encoded) > available * 2:
        cleaned = encoded[:available * 2].decode("utf-16-le", errors="ignore").rstrip(" .")
    return cleaned


def _filesystem_path(path: Path) -> Path:
    """Windows 长路径使用扩展路径，不靠截短论文题名绕过 MAX_PATH。"""
    absolute = os.path.normpath(os.path.abspath(path))
    if os.name != "nt" or absolute.startswith("\\\\?\\"):
        return Path(absolute)
    if absolute.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + absolute[2:])
    return Path("\\\\?\\" + absolute)


def generate_workflow_document(analysis_data: dict[str, Any], paper_dir: Path) -> None:
    """按显式需求导出精读稿中的完整方法，不构造通用路线或填空模板。"""
    method = analysis_data.get("reading", {}).get("method", "")
    if not isinstance(method, str) or not method.strip():
        return
    title = analysis_data.get("metadata", {}).get("title", "未知标题")
    content = f"# 技术路线：{title}\n\n" + _plain_wikilinks(method.strip()) + "\n"
    (paper_dir / "技术路线.md").write_text(content, encoding="utf-8")


def _archive_source_pdf(source_pdf_path: Optional[str], paper_dir: Path, original_title: str, temp_backup: bool = False) -> Optional[str]:
    """
    将原 PDF 复制到中文结果目录，文件名使用完整原文题名。
    默认不在桌面 temp 目录保留备份；传入 temp_backup=True 时保留一份与目标文件名一致的备份。
    """
    if not source_pdf_path:
        (paper_dir / "PDF_未找到.txt").write_text(
            "未提供原始 PDF 路径或 deeppapernote 未能下载 PDF。\n",
            encoding='utf-8'
        )
        return None

    src = _filesystem_path(Path(source_pdf_path))
    if not src.exists():
        (paper_dir / "PDF_未找到.txt").write_text(
            f"原始 PDF 路径不存在：{source_pdf_path}\n",
            encoding='utf-8'
        )
        return None

    safe_name = _title_filename_stem(original_title, ".pdf")
    dst_name = f"{safe_name}.pdf"
    dst = paper_dir / dst_name

    try:
        # 可选：桌面 temp 备份
        if temp_backup:
            _filesystem_path(TEMP_BACKUP_DIR).mkdir(parents=True, exist_ok=True)
            backup_path = _filesystem_path(TEMP_BACKUP_DIR / dst_name)
            shutil.copy2(str(src), str(backup_path))

        # 如果源 PDF 已在目标位置，保留现有输入并避免同路径复制报错
        if src.resolve() == dst.resolve():
            pass
        else:
            shutil.copy2(str(src), str(dst))

        filesystem_dst = _filesystem_path(dst)
        filesystem_default = _filesystem_path(DEFAULT_OUTPUT_DIR)
        if filesystem_dst.is_relative_to(filesystem_default):
            return str(filesystem_dst.relative_to(filesystem_default))
        return str(dst.resolve())
    except Exception as e:
        (paper_dir / "PDF_归档失败.txt").write_text(
            f"复制 PDF 时出错：{e}\n源路径：{source_pdf_path}\n",
            encoding='utf-8'
        )
        return None


def update_summary_table(
    analysis_data: dict[str, Any],
    paper_dir: Path,
    archived_pdf_relative: Optional[str],
    summary_dir: Optional[Path] = None,
) -> None:
    """
    更新全局汇总 CSV 和 JSON（使用文件锁避免并发写冲突）。
    """
    summary_base = Path(summary_dir) if summary_dir is not None else DEFAULT_OUTPUT_DIR
    summary_json = summary_base / "论文汇总.json" if summary_dir is not None else SUMMARY_JSON
    summary_csv = summary_base / "论文汇总.csv" if summary_dir is not None else SUMMARY_CSV
    summary_lock = summary_base / "论文汇总.lock" if summary_dir is not None else SUMMARY_LOCK
    summary_base.mkdir(parents=True, exist_ok=True)

    metadata = analysis_data.get("metadata", {})
    tags = analysis_data.get("tags", {})

    title = metadata.get("title", "未知标题")
    authors = metadata.get("authors", [])
    first_author = authors[0] if authors else "（待补充）"
    corresponding_author_raw = metadata.get("corresponding_author", "")
    if isinstance(corresponding_author_raw, list):
        corresponding_author = ";".join(corresponding_author_raw) if corresponding_author_raw else "（待补充）"
    else:
        corresponding_author = corresponding_author_raw or "（待补充）"
    year = metadata.get("year", "")
    venue = metadata.get("venue", "（待补充）")
    doi = metadata.get("doi", "")
    arxiv_id = metadata.get("arxiv_id", "")
    institution = metadata.get("institution", "")

    folder_name = paper_dir.name
    note_path = f"{folder_name}/{get_note_path(paper_dir).name}"
    pdf_path = archived_pdf_relative or "（未归档）"
    if archived_pdf_relative:
        archive_path = Path(archived_pdf_relative)
        if archive_path.is_absolute() and _filesystem_path(archive_path).is_relative_to(_filesystem_path(summary_base)):
            pdf_path = str(_filesystem_path(archive_path).relative_to(_filesystem_path(summary_base)))

    task_type = tags.get("task_type", "")
    models = ";".join(tags.get("model_names", []))
    features = ";".join(tags.get("features", []))

    new_record = {
        "序号": 0,
        "分析日期": datetime.now().strftime("%Y-%m-%d"),
        "标题": title,
        "第一作者": first_author,
        "通讯作者": corresponding_author,
        "机构": institution,
        "发表年份": year,
        "期刊/会议": venue,
        "DOI": doi,
        "arXiv ID": arxiv_id,
        "任务类型": task_type,
        "模型": models,
        "特点": features,
        "笔记路径": note_path,
        "PDF路径": pdf_path,
    }

    summary_lock.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(summary_lock), timeout=120):
        records = []
        if summary_json.exists():
            try:
                with open(summary_json, 'r', encoding='utf-8') as f:
                    records = json.load(f)
                    # 兼容旧数据：移除已废弃的"文件夹名"字段
                    for r in records:
                        r.pop("文件夹名", None)
                        r.setdefault("机构", "")
            except Exception:
                records = []

        # 去重并更新
        existing_idx = None
        for i, r in enumerate(records):
            if r.get("DOI") == doi and doi:
                existing_idx = i
                break
            if r.get("标题") == title:
                existing_idx = i
                break

        if existing_idx is not None:
            new_record["序号"] = records[existing_idx].get("序号", existing_idx + 1)
            records[existing_idx] = new_record
        else:
            new_record["序号"] = len(records) + 1
            records.append(new_record)

        # 重新编号
        for i, r in enumerate(records, start=1):
            r["序号"] = i

        # 写 JSON
        with open(summary_json, 'w', encoding='utf-8') as f:
            json.dump(records, f, ensure_ascii=False, indent=2)

        # 写 CSV
        headers = [
            "序号", "分析日期", "标题", "第一作者", "通讯作者", "机构",
            "发表年份", "期刊/会议", "DOI", "arXiv ID", "任务类型", "模型",
            "特点", "笔记路径", "PDF路径"
        ]
        try:
            with open(summary_csv, 'w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                writer.writerows(records)
        except PermissionError:
            print(f"[WARN] 无法写入 {summary_csv}，文件可能被 Excel 等程序占用。请关闭后手动重新运行，或稍后汇总表会自动更新。")
        except Exception as e:
            print(f"[WARN] 写入 {summary_csv} 时出错: {e}")


def main() -> int:
    parser = argparse.ArgumentParser(description="生成论文阅读笔记")
    parser.add_argument("--input", required=True, help="Agent 已完成精读的分析 JSON 路径；原始提取资料只生成草稿")
    parser.add_argument("--output", default="", help="笔记与汇总的输出目录（可选）")
    parser.add_argument("--pdf", default="", help="原始PDF路径（可选）")

    args = parser.parse_args()

    print(f"[信息] 加载分析结果: {args.input}")
    with open(args.input, 'r', encoding='utf-8') as f:
        analysis_data = json.load(f)

    print(f"[信息] 生成Markdown笔记...")
    output_file = generate_note(
        analysis_data,
        args.output or None,
        source_pdf_path=args.pdf or None
    )

    print(f"[信息] 笔记输出目录: {output_file}")
    paper_dir = Path(output_file)
    note_text = get_note_path(paper_dir).read_text(encoding="utf-8")
    return 1 if re.search(r"(?m)^status: draft$", note_text.split("---", 2)[1]) else 0


if __name__ == "__main__":
    raise SystemExit(main())

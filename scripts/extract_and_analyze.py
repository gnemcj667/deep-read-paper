#!/usr/bin/env python3
"""
Deep Read Paper - 内容提取与分析脚本（方案B：保守增强）
复用 deeppapernote 的 pipeline 进行内容提取，并增强：
1. 表格提取：默认策略 + 线条策略 fallback
2. 公式检测：启发式规则检测公式图片
3. 扫描版检测：识别扫描版PDF并标注限制
4. 增强限制检测：更全面的限制识别
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

# 设置标准输出编码（不关闭底层文件描述符，避免在子进程中误关）
try:
    sys.stdout = io.open(sys.stdout.fileno(), mode='w', encoding='utf-8', closefd=False)
    sys.stderr = io.open(sys.stderr.fileno(), mode='w', encoding='utf-8', closefd=False)
except Exception:
    pass

# deeppapernote 脚本路径
DEEPPAPERNOTE_DIR = Path(os.environ.get("DEEPPAPERNOTE_DIR", str(Path(__file__).resolve().parents[2] / "deeppapernote")))
DEEPPAPERNOTE_SCRIPTS = DEEPPAPERNOTE_DIR / "scripts"

# 输出路径
OUTPUT_DIR = Path(os.environ.get("DEEP_READ_OUTPUT_DIR", str(Path.cwd() / "paper-notes")))


def run_deeppapernote_pipeline(input_source: str, workdir: Path) -> dict[str, Any]:
    """
    调用 deeppapernote 的 pipeline 提取论文内容
    
    Args:
        input_source: 用户输入（PDF路径/DOI/标题/arXiv ID）
        workdir: 临时工作目录
    
    Returns:
        包含所有提取结果路径的字典
    """
    workdir.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    
    results = {}
    
    # 1. 解析论文身份
    resolve_json = workdir / "resolve.json"
    _run_script(
        py, DEEPPAPERNOTE_SCRIPTS / "resolve_paper.py",
        "--input", input_source,
        "--output", str(resolve_json)
    )
    results["resolve"] = str(resolve_json)
    
    # 2. 收集元数据
    metadata_json = workdir / "metadata.json"
    _run_script(
        py, DEEPPAPERNOTE_SCRIPTS / "collect_metadata.py",
        "--input", input_source,
        "--output", str(metadata_json)
    )
    results["metadata"] = str(metadata_json)
    
    # 3. 获取PDF
    fetch_json = workdir / "fetch.json"
    _run_script(
        py, DEEPPAPERNOTE_SCRIPTS / "fetch_pdf.py",
        "--input", input_source,
        "--output", str(fetch_json)
    )
    results["fetch"] = str(fetch_json)
    
    # 4. 提取文本
    source_manifest_json = workdir / "source_manifest.json"
    raw_sections_jsonl = workdir / "raw_sections.jsonl"
    full_text_md = workdir / "full_text.md"
    _run_script(
        py, DEEPPAPERNOTE_SCRIPTS / "extract_source_text.py",
        "--input", str(fetch_json),
        "--output", str(source_manifest_json),
        "--raw-sections-output", str(raw_sections_jsonl),
        "--full-text-output", str(full_text_md)
    )
    results["source_manifest"] = str(source_manifest_json)
    results["raw_sections"] = str(raw_sections_jsonl)
    results["full_text"] = str(full_text_md)
    
    # 5. 提取资源（使用短路径临时目录，避免 Windows 长路径错误）
    assets_json = workdir / "assets.json"
    assets_dir = workdir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    _run_script(
        py, DEEPPAPERNOTE_SCRIPTS / "extract_pdf_assets.py",
        "--input", str(fetch_json),
        "--output", str(assets_json),
        "--assets-dir", str(assets_dir)
    )
    results["assets"] = str(assets_json)

    return results


def extract_tables_with_pdfplumber(pdf_path: str) -> list[dict[str, Any]]:
    """
    使用 pdfplumber 提取表格（方案B：保守增强）
    策略1：默认策略
    策略2（fallback）：显式线条策略
    
    Args:
        pdf_path: PDF文件路径
        
    Returns:
        表格列表，每个表格包含页码和数据
    """
    try:
        import pdfplumber
    except ImportError:
        print("[WARNING] pdfplumber not installed, skipping table extraction")
        return []
    
    tables = []
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages):
                page_tables = []
                
                # 策略1：默认策略（提取最多表格，但可能有误检）
                try:
                    page_tables = page.extract_tables()
                except Exception:
                    page_tables = []
                
                # 策略2（fallback）：显式线条策略（针对有明确边框的表格）
                if not page_tables:
                    try:
                        page_tables = page.extract_tables({
                            "vertical_strategy": "lines",
                            "horizontal_strategy": "lines",
                            "intersection_tolerance": 5,
                        })
                    except Exception:
                        page_tables = []
                
                # 过滤假阳性：排除单行或单列的"表格"
                for j, table in enumerate(page_tables):
                    if table and len(table) >= 2:  # 至少2行
                        # 检查列数
                        col_counts = [len(row) for row in table if row]
                        if col_counts and max(col_counts) >= 2:  # 至少2列
                            tables.append({
                                "page": i + 1,
                                "table_index": j + 1,
                                "data": table,
                                "row_count": len(table),
                                "col_count": max(col_counts),
                                "extraction_strategy": "default" if j < len(page_tables) else "lines"
                            })
                            
    except Exception as e:
        print(f"[WARNING] pdfplumber table extraction failed: {e}")
    
    return tables


def detect_formula_images(pdf_path: str) -> list[dict[str, Any]]:
    """
    检测PDF中的公式图片（启发式规则）
    
    规则：
    1. 图片宽度 > 高度 × 3（横向长条）
    2. 图片高度 < 50像素（较小）
    3. 图片宽度在50-600像素之间
    
    Args:
        pdf_path: PDF文件路径
        
    Returns:
        公式候选列表
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        print("[WARNING] PyMuPDF not available, skipping formula detection")
        return []
    
    formula_candidates = []
    
    try:
        doc = fitz.open(pdf_path)
        for page_num, page in enumerate(doc):
            images = page.get_images(full=True)
            
            for img_index, img in enumerate(images):
                xref = img[0]
                base_image = doc.extract_image(xref)
                
                if base_image:
                    width = base_image["width"]
                    height = base_image["height"]
                    
                    # 启发式规则检测公式
                    is_formula = (
                        width > height * 2.5  # 横向长条
                        and height < 60  # 高度较小
                        and width > 40  # 不太小
                        and width < 700  # 不太大
                        and height > 8  # 排除线条
                    )
                    
                    if is_formula:
                        formula_candidates.append({
                            "page": page_num + 1,
                            "image_index": img_index,
                            "width": width,
                            "height": height,
                            "aspect_ratio": width / height if height > 0 else 0,
                            "confidence": "medium"  # 启发式规则，非100%准确
                        })
        
        doc.close()
        
    except Exception as e:
        print(f"[WARNING] Formula detection failed: {e}")
    
    return formula_candidates


def extract_images_from_pdf(
    pdf_path: str, 
    output_dir: Path,
    raw_sections: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    从PDF中提取图片并按章节归类
    
    Args:
        pdf_path: PDF文件路径
        output_dir: 图片输出目录
        raw_sections: 章节结构信息
        
    Returns:
        提取的图片信息列表
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        print("[WARNING] PyMuPDF not available, skipping image extraction")
        return []
    
    # 构建页码到章节的映射
    page_to_section = _build_page_section_map(raw_sections)
    
    extracted_images = []
    
    try:
        doc = fitz.open(pdf_path)
        
        # 每页的图片计数器（按章节）
        section_image_counters: dict[str, int] = {}
        
        for page_num, page in enumerate(doc):
            page_idx = page_num + 1  # 1-based page number
            
            # 获取当前页所属章节
            section_kind = page_to_section.get(page_idx, "unknown")
            
            # 获取页面上的图片
            images = page.get_images(full=True)
            
            for img_index, img in enumerate(images):
                xref = img[0]
                
                try:
                    base_image = doc.extract_image(xref)
                    
                    if base_image:
                        width = base_image["width"]
                        height = base_image["height"]
                        
                        # 筛选：只保留 >100×100 像素的图片
                        if width < 100 or height < 100:
                            continue
                        
                        # 获取图片扩展名
                        ext = base_image["ext"]
                        if not ext:
                            ext = "png"
                        
                        # 生成图片编号
                        if section_kind not in section_image_counters:
                            section_image_counters[section_kind] = 0
                        section_image_counters[section_kind] += 1
                        img_num = section_image_counters[section_kind]
                        
                        # 生成文件名: 章节名_序号.扩展名
                        filename = f"{section_kind}_{img_num:03d}.{ext}"
                        output_path = output_dir / filename
                        
                        # 保存图片
                        output_path.write_bytes(base_image["image"])
                        
                        extracted_images.append({
                            "filename": filename,
                            "page": page_idx,
                            "section": section_kind,
                            "width": width,
                            "height": height,
                            "path": str(output_path)
                        })
                        
                except Exception as e:
                    print(f"[WARNING] Failed to extract image {img_index} on page {page_idx}: {e}")
        
        doc.close()
        
        print(f"[OK] Extracted {len(extracted_images)} image(s) to {output_dir}")
        
    except Exception as e:
        print(f"[WARNING] Image extraction failed: {e}")
    
    return extracted_images


def _build_page_section_map(raw_sections: list[dict[str, Any]]) -> dict[int, str]:
    """
    构建页码到章节的映射
    
    Args:
        raw_sections: 章节结构信息
        
    Returns:
        页码(1-based) -> 章节kind 的映射
    """
    page_to_section: dict[int, str] = {}
    
    for section in raw_sections:
        kind = section.get("kind", "unknown")
        page_start = section.get("page_start", 0)
        page_end = section.get("page_end", 0)
        
        if page_start > 0 and page_end >= page_start:
            for page in range(page_start, page_end + 1):
                # 如果该页已经有章节映射，保留第一个（通常是更具体的子章节）
                if page not in page_to_section:
                    page_to_section[page] = kind
    
    return page_to_section


def detect_scanned_pdf(pdf_path: str) -> tuple[bool, str]:
    """
    检测PDF是否为扫描版
    
    策略：
    1. 抽样检查前3页
    2. 如果某页文本长度 < 100字符，且包含图片，则判定为扫描版
    3. 如果多页文本极少，则高度怀疑为扫描版
    
    Args:
        pdf_path: PDF文件路径
        
    Returns:
        (是否为扫描版, 检测理由)
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return False, "PyMuPDF not available, cannot detect"
    
    try:
        doc = fitz.open(pdf_path)
        scanned_pages = 0
        total_checked = min(3, len(doc))
        
        for i in range(total_checked):
            page = doc[i]
            text = page.get_text("text").strip()
            images = page.get_images()
            
            # 扫描版特征：文本极少但有图片
            if len(text) < 150 and len(images) > 0:
                scanned_pages += 1
            # 或者文本极少（即使无图片，也可能是纯扫描）
            elif len(text) < 50:
                scanned_pages += 1
        
        doc.close()
        
        # 如果超过一半检查的页面疑似扫描版
        if scanned_pages >= total_checked / 2:
            return True, f"{scanned_pages}/{total_checked} pages have very little text with images (likely scanned)"
        elif scanned_pages > 0:
            return False, f"Some pages may have scanned content ({scanned_pages}/{total_checked}), but overall appears to be text-based"
        else:
            return False, "Text content detected, appears to be a text-based PDF"
            
    except Exception as e:
        return False, f"Detection failed: {e}"


def load_json_file(path: str) -> dict[str, Any]:
    """加载JSON文件"""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def load_jsonl_file(path: str) -> list[dict[str, Any]]:
    """加载JSONL文件"""
    records = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def _clean_paper_title(raw_title: str, full_text: str = "") -> str:
    """
    清洗论文标题，剔除文件路径、版权说明等非标题文本。

    规则：
    1. 如果标题是文件路径，优先从文件名字符串提取标题。
    2. 否则从 full_text 中提取最像论文标题的行。
    3. 返回长度合适、语义合理的标题；无法提取时返回 "未知标题"。
    """
    raw_title = (raw_title or "").strip()

    # 已经是正常标题则直接返回
    if raw_title and len(raw_title) < 200 and _looks_like_real_title(raw_title):
        return raw_title

    # 策略1：raw_title 是路径，从文件名提取
    if raw_title and _looks_like_path(raw_title):
        filename_title = _extract_title_from_filename(raw_title)
        if filename_title:
            return filename_title

    # 策略2：从 full_text 中按行扫描候选标题
    candidates = []
    lines = full_text.splitlines()
    n = len(lines)
    i = 0
    while i < n:
        line = lines[i].strip()
        if not _is_title_candidate(line, i):
            i += 1
            continue

        # 尝试与下一行合并成跨行标题
        merged = line
        j = i + 1
        merged_count = 0
        while j < n and _could_be_title_continuation(merged, lines[j].strip(), merged_count):
            merged = f"{merged} {lines[j].strip()}"
            j += 1
            merged_count += 1

        # 单个行也作为候选；跨行合并后也作为候选
        for candidate in {line, merged}:
            candidate = candidate.strip()
            if not _is_valid_title_length(candidate):
                continue
            # 位置越靠前、长度越长、含冒号或破折号越像标题
            score = len(candidate) + (100 if re.search(r"[:：]", candidate) else 0) - i * 0.5
            candidates.append((score, i, candidate))

        i = j if j > i + 1 else i + 1

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][2].strip()

    # 策略3：无法提取则返回清洗后的原值
    cleaned = _looks_like_path_or_copyright(raw_title)
    return cleaned.strip() or "未知标题"


def _is_valid_title_length(text: str) -> bool:
    """标题长度是否在合理范围内。"""
    if not text:
        return False
    return 12 <= len(text) <= 220


def _is_title_candidate(line: str, idx: int) -> bool:
    """单行是否满足标题候选的基本条件。"""
    line = line.strip()
    if not line:
        return False
    if not _is_valid_title_length(line):
        return False
    if not _looks_like_real_title(line):
        return False
    if not re.match(r"^[A-Z0-9À-ſĀ-ɏ]", line):
        return False
    # 避免章节标题
    if re.match(r"^(Abstract|Introduction|Methods?|Results?|Discussion|Conclusion|References?|Acknowledgements?|Data|Figure|Table|Supplementary)\b", line, re.IGNORECASE):
        return False
    # 避免句子结尾
    if re.search(r"[.!?]$", line):
        return False
    return True


def _could_be_title_continuation(current: str, next_line: str, merged_count: int = 0) -> bool:
    """判断 next_line 是否可能是当前标题的续行。"""
    if not next_line:
        return False
    if merged_count >= 2:
        return False
    # 续行不能是禁止的非标题文本
    if not _looks_like_real_title(next_line):
        return False
    # 续行不能是章节标题
    if re.match(r"^(Abstract|Introduction|Methods?|Results?|Discussion|Conclusion|References?|Acknowledgements?|Data|Figure|Table|Supplementary)\b", next_line, re.IGNORECASE):
        return False
    # 合并后长度合理
    merged = f"{current} {next_line}".strip()
    if len(merged) > 220:
        return False
    # 当前行末尾不能是句末标点（表示句子结束，不是标题跨行）
    if re.search(r"[.!?]$", current):
        return False
    # 续行末尾不能是句末标点
    if re.search(r"[.!?]$", next_line):
        return False
    # 续行不能包含明显的作者/机构标记
    if re.search(r"\b(University|Institute|Laboratory|Department|School|College|Center|Centre)\b", next_line, re.IGNORECASE):
        return False
    if re.search(r"\b(State Key|Ministry|NASA|ESA|NOAA|USGS)\b", next_line, re.IGNORECASE):
        return False
    # 作者常见模式：名字 + 数字上标、逗号分隔的多个名字
    if re.search(r"[A-Za-z][\d,]+", next_line) and "," in next_line:
        return False

    # 情况1：当前行末尾是续接词/冒号/逗号
    continuation_markers = r"(?:[:：;；,，]|\b(of|in|for|from|with|by|and|or|the|a|an|to|into|over|under|on|at|between|among|through|during|using|via|based|towards?))$"
    if re.search(continuation_markers, current, re.IGNORECASE):
        return True

    # 情况2：续行以小写字母开头（很可能是 PDF 换行造成的续行）
    if re.match(r"^[a-z]", next_line):
        return True

    return False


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
    # 移除扩展名
    name = re.sub(r"\.(pdf|pptx?|docx?|zip|rar)$", "", name, flags=re.IGNORECASE)
    # 将下划线替换为空格（如果原本没有空格）
    if " " not in name and "_" in name:
        name = name.replace("_", " ")
    name = name.strip()
    if len(name) >= 12 and _looks_like_real_title(name):
        return name
    return None


def _looks_like_real_title(text: str) -> bool:
    """判断文本是否看起来像真正的论文标题（而非路径/版权/说明文字）。"""
    if not text:
        return False

    # 路径
    if _looks_like_path(text):
        return False

    # 版权 / 分发 / 投稿说明等
    non_title_patterns = [
        r"^©\s+",
        r"^\(?\s*©\s+",
        r"This work is distributed under",
        r"All rights reserved",
        r"^Author\(s\)\s*\d+",
        r"For manuscripts\b",
        r"software must be made available",
        r"published literature",
        r"Declaration of\s+",
        r"^Competing interests\b",
        r"^Funding\b",
        r"^Acknowledgements?\b",
        r"^Data availability\b",
        r"^Code availability\b",
        r"^Ethics\b",
        r"^Supplementary information\b",
        r"^Correspondence\b",
        r"\bRevised\s*:",
        r"\bAccepted\s*:",
        r"\bPublished\s*:",
        r"\bReceived\s*:",
        r"\bDiscussion started\s*:",
    ]
    for p in non_title_patterns:
        if re.search(p, text, re.IGNORECASE):
            return False

    return True


def _looks_like_path_or_copyright(text: str) -> str:
    """
    判断文本是否为文件路径或版权说明。返回清洗后的文本（去除路径/版权前缀）。
    """
    if not text:
        return ""

    # Windows / Unix 路径
    if _looks_like_path(text):
        return ""

    # 版权 / 分发声明
    copyright_patterns = [
        r"^©\s+.*",
        r"^\(?\s*©\s+.*",
        r".*This work is distributed under.*",
        r".*All rights reserved.*",
        r".*License.*",
        r"^Author\(s\)\s*\d+.*",
    ]
    for p in copyright_patterns:
        if re.search(p, text, re.IGNORECASE):
            return ""

    return text


def _extract_publication_date(metadata: dict[str, Any], full_text: str) -> str:
    """
    从 metadata 或正文中提取论文发表日期，并保留已核实的精度。

    日、月、年分别返回 YYYY-MM-DD、YYYY-MM、YYYY；不补造月或日。
    """
    published = metadata.get("published") or metadata.get("publication_date") or ""
    if published:
        s = str(published).strip()
        if re.match(r"^\d{4}-\d{2}-\d{2}$", s):
            return s
        if re.match(r"^\d{4}-\d{2}-\d{2}T", s):
            return s[:10]
        m = re.match(r"(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})", s)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        m = re.match(r"(\d{4})[年/-](\d{1,2})", s)
        if m:
            return f"{m.group(1)}-{int(m.group(2)):02d}"
        if re.match(r"^\d{4}$", s):
            return s

    # 从正文前部搜索常见发表日期格式
    early = "\n".join(full_text.splitlines()[:120])
    patterns = [
        r"(?:Published|Published online|Publication date|Date of publication)[:：]?\s*(\d{4}[年/-]\d{1,2}[月/-]\d{1,2})",
        r"(?:Published|Published online|Publication date)[:：]?\s*(\d{4}[年/-]\d{1,2})",
        r"(?:Published|Published online)[:：]?\s*(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
    ]
    for pat in patterns:
        m = re.search(pat, early, re.IGNORECASE)
        if not m:
            continue
        raw = m.group(1)
        m2 = re.match(r"(\d{4})[年/-](\d{1,2})[月/-](\d{1,2})", raw)
        if m2:
            return f"{m2.group(1)}-{int(m2.group(2)):02d}-{int(m2.group(3)):02d}"
        m2 = re.match(r"(\d{4})[年/-](\d{1,2})", raw)
        if m2:
            return f"{m2.group(1)}-{int(m2.group(2)):02d}"
        yr = re.search(r"(\d{4})", raw)
        if yr:
            return yr.group(1)

    year = metadata.get("year", "")
    if year:
        return str(year).strip()
    return ""


def _extract_first_institution(metadata: dict[str, Any], full_text: str) -> str:
    """
    提取第一个机构名称。优先使用 deeppapernote 返回的 affiliations 列表第一项，
    否则从正文前部启发式匹配第一个机构。
    """
    affs = metadata.get("affiliations") or []
    if affs and isinstance(affs, list) and len(affs) > 0:
        name = str(affs[0]).strip()
        name = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        if len(name) >= 4:
            return name

    early = " ".join(full_text.splitlines()[:80])
    patterns = [
        r"([^\n,;]{4,100}(?:University|Institute|Laboratory|Department|School|College|Center|Centre|Academy|Bureau|Observatory)[^\n,;]{0,60})",
        r"([^\n,;]{4,100}(?:大学|学院|研究所|实验室|中心|系|局|院)[^\n,;]{0,60})",
    ]
    for pat in patterns:
        m = re.search(pat, early, re.IGNORECASE)
        if m:
            name = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+", "", m.group(1))
            name = re.sub(r"\s+", " ", name).strip()
            if len(name) >= 4:
                return name
    return ""


def analyze_paper_content(
    metadata: dict[str, Any],
    raw_sections: list[dict[str, Any]],
    full_text: str,
    tables: list[dict[str, Any]],
    formula_candidates: list[dict[str, Any]],
    is_scanned: bool,
    scanned_reason: str
) -> dict[str, Any]:
    """
    分析论文内容，提取关键信息（方案B增强版）

    Returns:
        结构化的分析结果
    """
    # 清洗标题，避免文件路径或版权说明污染
    raw_title = metadata.get("title", "")
    cleaned_title = _clean_paper_title(raw_title, full_text)
    if cleaned_title != raw_title:
        metadata["title"] = cleaned_title

    # 补充发表日期与机构后处理
    metadata["publication_date"] = _extract_publication_date(metadata, full_text)
    metadata["institution"] = _extract_first_institution(metadata, full_text)

    analysis = {
        "metadata": metadata,
        "sections": {},
        "tables": tables,
        "formula_candidates": formula_candidates,
        "is_scanned_pdf": is_scanned,
        "limitations": [],
        "has_twsa_relevance": True,
        "analysis_notes": []
    }

    # 分析各部分内容
    for section in raw_sections:
        kind = section.get("kind", "")
        title = section.get("title", "")
        text = section.get("text", "")

        # 分类存储：同 kind 下保留文本最长的 section，避免表格碎片覆盖正文
        if kind in ["abstract", "introduction", "related work", "method",
                     "experiments", "results", "discussion", "conclusion"]:
            existing = analysis["sections"].get(kind, {})
            if len(text) > len(existing.get("text", "")):
                analysis["sections"][kind] = {
                    "title": title,
                    "text": text,
                    "page_start": section.get("page_start"),
                    "page_end": section.get("page_end")
                }
    
    # 检测限制
    _detect_limitations(analysis, raw_sections, tables, formula_candidates, is_scanned, scanned_reason)

    # 提取论文标签（任务类型、模型、特点）
    analysis["tags"] = extract_paper_tags(full_text)

    # 提取通讯作者
    authors = metadata.get("authors", [])
    corresponding_author = extract_corresponding_author(authors, full_text)
    if corresponding_author:
        analysis["metadata"]["corresponding_author"] = corresponding_author

    return analysis


def _detect_limitations(
    analysis: dict[str, Any],
    raw_sections: list[dict[str, Any]],
    tables: list[dict[str, Any]],
    formula_candidates: list[dict[str, Any]],
    is_scanned: bool,
    scanned_reason: str
) -> None:
    """检测分析限制（方案B增强版）"""
    limitations = []
    
    # 1. 扫描版检测（新增）
    if is_scanned:
        limitations.append({
            "code": "SCANNED_PDF",
            "reason": f"PDF appears to be scanned: {scanned_reason}",
            "impact": "Text extraction may be incomplete. OCR was NOT performed to avoid introducing errors. Please provide a text-based PDF if available."
        })
    
    # 2. 检查是否有摘要
    has_abstract = any(s.get("kind") == "abstract" for s in raw_sections)
    if not has_abstract:
        limitations.append({
            "code": "MISSING_SECTION",
            "reason": "No abstract section detected",
            "impact": "Quick assessment may be inaccurate"
        })
    
    # 3. 检查是否有方法部分
    has_method = any(s.get("kind") == "method" for s in raw_sections)
    if not has_method:
        limitations.append({
            "code": "MISSING_SECTION",
            "reason": "No method section detected",
            "impact": "Technical details analysis limited"
        })
    
    # 4. 表格提取情况（增强）
    if not tables:
        limitations.append({
            "code": "NO_TABLES",
            "reason": "No tables extracted after trying default and line-based strategies",
            "impact": "Experimental results may be in image format. Key quantitative comparisons may be missing."
        })
    else:
        # 检查是否有实验结果表格（通常有多个表格）
        if len(tables) < 2:
            limitations.append({
                "code": "FEW_TABLES",
                "reason": f"Only {len(tables)} table(s) extracted, paper likely has more tables",
                "impact": "Some experimental results may be missing. Complex tables (merged cells, cross-page) may not be captured."
            })
    
    # 5. 公式图片检测（新增）
    if formula_candidates:
        limitations.append({
            "code": "IMAGE_FORMULA",
            "reason": f"Detected {len(formula_candidates)} potential formula images (heuristic-based, not 100% accurate)",
            "impact": "Formula content cannot be extracted as LaTeX. The analysis will note '[formula image]' where detected, but specific mathematical expressions may be missing."
        })
    
    # 6. 检查全文长度
    total_text = " ".join(s.get("text", "") for s in raw_sections)
    if len(total_text) < 1000:
        limitations.append({
            "code": "SHORT_PAPER",
            "reason": "Text content is very short, may be an abstract or short paper",
            "impact": "Some sections may be missing"
        })
    elif len(total_text) < 5000:
        limitations.append({
            "code": "PARTIAL_EXTRACTION",
            "reason": "Text content is relatively short for a full paper",
            "impact": "Some sections may be in image format or extraction may be incomplete"
        })
    
    # 7. 检查是否有结果部分
    has_results = any(s.get("kind") in ["results", "experiments"] for s in raw_sections)
    if not has_results:
        limitations.append({
            "code": "MISSING_SECTION",
            "reason": "No results/experiments section detected",
            "impact": "Experimental validation cannot be assessed"
        })
    
    analysis["limitations"] = limitations


def _run_script(py: str, script: Path, *args) -> None:
    """运行脚本"""
    cmd = [py, str(script)] + list(args)
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as e:
        print(f"[ERROR] Script execution failed: {script.name}")
        print(f"[ERROR] {e.stderr}")
        raise



# 通讯作者常见符号（按置信度排序：✉ 几乎一定是通讯作者；* 也常表示 equal contribution，置信度最低）
_CORR_SYMBOLS = "✉†‡§¶♠♦*"


def _normalize_author_name(name: str) -> str:
    """归一化作者名用于去重比较。"""
    if not name:
        return ""
    cleaned = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+", "", name)
    cleaned = re.sub(r"[^\w\s]", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip().lower()


def _last_name(author: str) -> str:
    """取作者姓氏（最后一个词）。"""
    parts = author.strip().split()
    if not parts:
        return ""
    return re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]+$", "", parts[-1]).lower()


def _first_initial(author: str) -> str:
    """取作者名首字母。"""
    parts = author.strip().split()
    if not parts:
        return ""
    first = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]", "", parts[0])
    if not first:
        return ""
    return first[0].lower()


def _match_author_in_list(name: str, authors: list[str]) -> Optional[str]:
    """
    将提取到的名字与 authors 列表匹配，返回完整作者名。
    支持全名匹配、姓氏匹配、缩写匹配。
    """
    name_norm = _normalize_author_name(name)
    name_last = _last_name(name)
    name_first_initial = _first_initial(name)

    for author in authors:
        author_norm = _normalize_author_name(author)
        if author_norm == name_norm:
            return author
        if name_last and _last_name(author) == name_last:
            if not name_first_initial or _first_initial(author) == name_first_initial:
                return author
            # 若 name 是全名而 author 是缩写，如 Yifan Hu vs Y. Hu
            if len(name.split()) >= 2 and len(author.split()) == 2:
                if author.split()[0].lower().startswith(name_first_initial + "."):
                    return author
    return None


def _extract_corresponding_symbols_from_footnotes(text: str) -> list[str]:
    """
    从论文前部的脚注/页脚文本中提取表示 "Corresponding author" 的符号。
    例如 "* Equal contribution\n† Corresponding author" -> ['†']。
    """
    lines = text.splitlines()
    early_text = "\n".join(lines[:150])
    symbols = []

    # 按行解析：某行包含 Corresponding/Correspondence 含义时，取该行中的符号
    for line in early_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if not re.search(r"Corresponding|Correspondence", stripped, re.IGNORECASE):
            continue
        # 取该行中出现的第一个通讯作者符号
        for sym in _CORR_SYMBOLS:
            if sym in stripped:
                symbols.append(sym)
                break

    # 去重并保持顺序
    seen = set()
    unique = []
    for s in symbols:
        if s not in seen:
            seen.add(s)
            unique.append(s)
    return unique


def _find_authors_with_symbol(authors: list[str], text: str, symbol: str) -> list[str]:
    """在论文前部文本中查找名字后带有指定符号的作者。"""
    lines = text.splitlines()
    early_text = "\n".join(lines[:80])
    found = []
    for author in authors:
        escaped = re.escape(author)
        # 作者名后可能跟上标数字、逗号、再跟符号；符号后接非字母或行尾
        pattern = rf"\b{escaped}\s*[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]*\s*,?\s*{re.escape(symbol)}(?=\s|$|[^\w])"
        if re.search(pattern, early_text, re.IGNORECASE):
            found.append(author)
            continue
        last = _last_name(author)
        if last:
            pattern2 = rf"\b{re.escape(last)}\s*[⁰¹²³⁴⁵⁶⁷⁸⁹0-9]*\s*,?\s*{re.escape(symbol)}(?=\s|$|[^\w])"
            if re.search(pattern2, early_text, re.IGNORECASE):
                found.append(author)
    return found


def _extract_from_correspondence_statements(authors: list[str], text: str) -> list[str]:
    """从 'Correspondence:' / 'Corresponding author:' 等文本声明中提取通讯作者。"""
    found = []
    patterns = [
        r"(?i)Correspondence\s*[:：]\s*([^\n]{2,120})",
        r"(?i)Corresponding\s+author[s]?\s*[:：]\s*([^\n]{2,120})",
        r"(?i)Correspondence\s+(?:to|by)\s*[:：]?\s*([^\n]{2,120})",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            block = match.group(1)
            for author in authors:
                if author in block:
                    found.append(author)
                else:
                    author_last = _last_name(author)
                    if author_last and re.search(rf"\b{re.escape(author_last)}\b", block, re.IGNORECASE):
                        if re.search(r"\S+@\S+\.\S+", block):
                            found.append(author)

    # 在 "Corresponding author" 关键词周围搜索作者名
    for match in re.finditer(r"(?i)Corresponding\s+author", text):
        start = max(0, match.start() - 150)
        end = min(len(text), match.end() + 150)
        block = text[start:end]
        for author in authors:
            if author in block:
                found.append(author)
            else:
                author_last = _last_name(author)
                if author_last and re.search(rf"\b{re.escape(author_last)}\b", block, re.IGNORECASE):
                    if re.search(r"\S+@\S+\.\S+", block):
                        found.append(author)
    return found


def _extract_from_generic_symbols(authors: list[str], text: str) -> list[str]:
    """无脚注解析结果时，按通用符号匹配（按置信度顺序，找到即停止降低优先级）。"""
    lines = text.splitlines()
    early_text = "\n".join(lines[:80])
    found = []
    for symbol in _CORR_SYMBOLS:
        for author in _find_authors_with_symbol(authors, early_text, symbol):
            found.append(author)
        if found:
            break
    return found


def _extract_from_email_proximity(authors: list[str], text: str) -> list[str]:
    """通过作者名与邮箱的邻近关系推断通讯作者。"""
    found = []
    email_pattern = r"[\w.\-+]+@[\w.\-]+\.[a-zA-Z]{2,}"
    for match in re.finditer(email_pattern, text):
        email = match.group(0)
        local = email.split("@")[0].lower()
        start = max(0, match.start() - 200)
        end = min(len(text), match.end() + 50)
        context = text[start:end]
        for author in authors:
            author_last = _last_name(author)
            if author_last and author_last in local:
                found.append(author)
            elif author in context:
                found.append(author)
            elif len(author.split()) >= 2:
                initials_parts = [_first_initial(a) for a in author.split() if _first_initial(a)]
                initials = "".join(initials_parts)
                if initials and initials in local:
                    found.append(author)
    return found


def extract_corresponding_author(authors: list[str], full_text: str) -> list[str]:
    """
    从PDF全文中提取通讯作者，支持多种标记方式：
    - 符号：* † ‡ § ¶ ✉ ♠ ♦ 等
    - 文本声明：Correspondence / Corresponding author
    - 脚注解析：区分 * 是 equal contribution 还是 corresponding author
    - 邮箱邻近检测

    返回通讯作者列表，可能为空。
    """
    if not authors:
        return []

    # 清理文本：把常见非断空格替换为空格
    text = re.sub(r"[\s ­]+", " ", full_text)

    results: list[str] = []
    seen: set[str] = set()

    def add_result(name: str) -> None:
        matched = _match_author_in_list(name, authors)
        if matched:
            norm = _normalize_author_name(matched)
            if norm not in seen:
                seen.add(norm)
                results.append(matched)

    # 策略1：符号 + 脚注解析（最可靠，可区分 * 的含义）
    symbols = _extract_corresponding_symbols_from_footnotes(text)
    if symbols:
        for symbol in symbols:
            for author in _find_authors_with_symbol(authors, text, symbol):
                add_result(author)

    # 策略2：文本声明直接匹配
    for author in _extract_from_correspondence_statements(authors, text):
        add_result(author)

    # 策略3：通用符号匹配（无脚注时退化使用）
    if not results:
        for author in _extract_from_generic_symbols(authors, text):
            add_result(author)

    # 策略4：邮箱邻近检测
    for author in _extract_from_email_proximity(authors, text):
        add_result(author)

    return results


def main():
    parser = argparse.ArgumentParser(description="Extract and analyze paper content (Enhanced v2)")
    parser.add_argument("--input", required=True, help="Paper input (PDF path/DOI/title/arXiv ID)")
    parser.add_argument("--output", default="", help="Analysis result JSON output path")
    parser.add_argument("--workdir", default="", help="Temporary working directory")
    
    args = parser.parse_args()
    
    # 创建临时工作目录
    if args.workdir:
        workdir = Path(args.workdir)
    else:
        workdir = Path(tempfile.gettempdir()) / "deep-read-paper"
    
    workdir.mkdir(parents=True, exist_ok=True)
    
    print(f"[INFO] Starting extraction: {args.input}")
    print(f"[INFO] Working directory: {workdir}")
    
    # 调用 deeppapernote pipeline
    try:
        pipeline_results = run_deeppapernote_pipeline(args.input, workdir)
        print(f"[OK] deeppapernote pipeline completed")
    except Exception as e:
        print(f"[ERROR] Pipeline execution failed: {e}")
        sys.exit(1)
    
    # 加载结果
    metadata = load_json_file(pipeline_results["metadata"])
    raw_sections = load_jsonl_file(pipeline_results["raw_sections"])
    
    with open(pipeline_results["full_text"], 'r', encoding='utf-8') as f:
        full_text = f.read()
    
    # 获取PDF路径
    pdf_path = _get_pdf_path(pipeline_results["fetch"])
    
    tables = []
    formula_candidates = []
    is_scanned = False
    scanned_reason = ""
    
    if pdf_path:
        print(f"[INFO] PDF found: {Path(pdf_path).name}")
        
        # 1. 扫描版检测
        print(f"[INFO] Detecting PDF type...")
        is_scanned, scanned_reason = detect_scanned_pdf(pdf_path)
        if is_scanned:
            print(f"[WARNING] Scanned PDF detected: {scanned_reason}")
            print(f"[INFO] OCR will NOT be performed to avoid introducing errors")
        else:
            print(f"[OK] {scanned_reason}")
        
        # 2. 表格提取（增强版）
        print(f"[INFO] Extracting tables with fallback strategies...")
        tables = extract_tables_with_pdfplumber(pdf_path)
        print(f"[OK] Extracted {len(tables)} table(s)")
        
        # 3. 公式检测
        print(f"[INFO] Detecting formula images...")
        formula_candidates = detect_formula_images(pdf_path)
        if formula_candidates:
            print(f"[WARNING] Detected {len(formula_candidates)} potential formula image(s)")
        else:
            print(f"[OK] No formula images detected")
    else:
        print(f"[WARNING] PDF path not found, skipping table and formula detection")
    
    # 分析内容
    print(f"[INFO] Analyzing paper content...")
    analysis = analyze_paper_content(
        metadata, raw_sections, full_text, 
        tables, formula_candidates, is_scanned, scanned_reason
    )
    
    # 添加 pipeline 路径
    analysis["pipeline_results"] = pipeline_results
    
    # 输出结果
    output_path = args.output or str(workdir / "analysis.json")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)
    
    print(f"[DONE] Analysis saved: {output_path}")
    print(f"[DONE] Detected {len(analysis['limitations'])} limitation(s)")
    for i, lim in enumerate(analysis['limitations'], 1):
        print(f"       {i}. [{lim['code']}] {lim['reason']}")


def _get_pdf_path(fetch_json_path: str) -> Optional[str]:
    """从fetch结果中获取PDF路径"""
    try:
        data = load_json_file(fetch_json_path)
        # 检查各种可能的PDF路径字段
        for key in ["pdf_path", "local_pdf_path", "downloaded_pdf"]:
            if key in data and data[key]:
                path = Path(data[key])
                if path.exists():
                    return str(path)
    except Exception:
        pass
    return None


def extract_paper_tags(full_text: str) -> dict[str, Any]:
    """
    从论文全文中提取任务类型、模型名和论文特点标签。
    """
    text = full_text.lower()
    tags: dict[str, Any] = {
        "task_type": None,
        "model_names": [],
        "features": []
    }

    # 任务类型：只取第一个命中的
    task_keywords = [
        ("重建", ["reconstruction", "reconstruct", "重建"]),
        ("预测", ["forecast", "forecasting", "prediction", "predict", "预测"]),
        ("降尺度", ["downscaling", "downscale", "降尺度"]),
        ("插补", ["interpolation", "gap filling", "gap-filling", "插补", "填补"]),
        ("同化", ["assimilation", "assimilate", "同化"]),
    ]
    for name, keywords in task_keywords:
        if any(k in text for k in keywords):
            tags["task_type"] = name
            break

    # 模型名：可多个命中
    model_patterns = {
        "Transformer": [r"\btransformers?\b"],
        "LSTM": [r"\blstm\b"],
        "GRU": [r"\bgru\b"],
        "CNN": [r"\bcnn\b", r"\bconvolutional\b"],
        "MLP": [r"\bmlp\b", r"\bmulti[- ]?layer perceptron\b"],
        "ResNet": [r"\bresnet\b"],
        "U-Net": [r"\bu[- ]?net\b"],
    }
    for model, patterns in model_patterns.items():
        if any(re.search(p, text, re.IGNORECASE) for p in patterns):
            tags["model_names"].append(model)

    # 论文特点：可多个命中
    feature_patterns = {
        "模型创新": [r"novel", r"innovative", r"new model", r"proposed model", r"模型创新", r"新模型"],
        "考虑因子间时延": [r"time[- ]?lag", r"temporal lag", r"time delay", r"时延", r"滞后"],
        "过拟合": [r"overfit", r"overfitting", r"过拟合", r"dropout", r"regularization", r"正则化"],
        "极值修复": [r"extreme", r"outlier", r"anomaly repair", r"极值", r"异常值", r"修复"],
        "使用 transformers": [r"\btransformers?\b", r"\battention\b", r"\bself[- ]?attention\b"],
        "分区": [r"regional", r"partition", r"zone", r"basin", r"分区", r"区域"],
        "物理约束": [r"physics[- ]?guided", r"physical constraint", r"physics[- ]?informed", r"物理约束", r"物理引导"],
    }
    for feature, patterns in feature_patterns.items():
        if any(re.search(p, text, re.IGNORECASE) for p in patterns):
            tags["features"].append(feature)

    return tags


if __name__ == "__main__":
    main()


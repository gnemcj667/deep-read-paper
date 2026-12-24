#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Deep Read Paper - 统一调用脚本
提取资料时生成待精读草稿；Agent 已完成的阅读分析可直接格式化为笔记。
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

# 设置标准输出编码（不关闭底层文件描述符，避免在子进程中误关）
try:
    sys.stdout = io.open(sys.stdout.fileno(), mode='w', encoding='utf-8', closefd=False)
    sys.stderr = io.open(sys.stderr.fileno(), mode='w', encoding='utf-8', closefd=False)
except Exception:
    pass

# 添加脚本目录到路径
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))


def main():
    parser = argparse.ArgumentParser(
        description="深度阅读论文并生成Obsidian Markdown笔记",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py --input "https://arxiv.org/abs/2301.12345"
  python run.py --input "10.1234/example.doi"
  python run.py --input "论文标题"
  python run.py --input "C:/path/to/paper.pdf"
        """
    )
    parser.add_argument(
        "--input", "-i",
        default="",
        help="论文输入：PDF路径、DOI、arXiv ID、论文标题或URL"
    )
    parser.add_argument(
        "--output", "-o",
        default="",
        help="笔记与汇总的输出目录（可选）"
    )
    parser.add_argument(
        "--workdir", "-w",
        default="",
        help="临时工作目录（可选）"
    )
    parser.add_argument(
        "--temp-backup",
        action="store_true",
        help="在桌面 temp 目录额外保留一份 PDF 备份（默认不保留）"
    )
    parser.add_argument("--analysis", "-a", default="", help="Agent 已完成精读的分析 JSON；提供后直接成稿，不重新提取 PDF")
    parser.add_argument("--workflow", action="store_true", help="按明确需求另外导出技术路线，默认仅在主笔记中说明")

    args = parser.parse_args()
    if args.analysis:
        return _render_prepared_analysis(args)
    if not args.input:
        parser.error("需要提供 --input 或 --analysis")
    
    print("=" * 60)
    print("Deep Read Paper - 论文深度阅读工具")
    print("=" * 60)
    print()
    
    # 确定工作目录
    if args.workdir:
        workdir = Path(args.workdir)
    else:
        import tempfile
        workdir = Path(tempfile.mkdtemp(prefix="deep-read-paper-"))
    owns_workdir = not args.workdir
    
    workdir.mkdir(parents=True, exist_ok=True)
    
    print(f"[信息] 输入: {args.input}")
    print(f"[信息] 工作目录: {workdir}")
    print()
    
    # 步骤1：提取内容
    print(f"[步骤1/3] 提取论文内容...")
    
    # 初始化变量，确保步骤2可用
    pdf_path = None
    raw_sections = []
    
    try:
        from extract_and_analyze import (
            analyze_paper_content,
            extract_tables_with_pdfplumber,
            load_json_file,
            load_jsonl_file,
            run_deeppapernote_pipeline,
        )
        
        pipeline_results = run_deeppapernote_pipeline(args.input, workdir)
        print(f"  [OK] deeppapernote pipeline 完成")
        
        # 加载结果
        metadata = load_json_file(pipeline_results["metadata"])
        raw_sections = load_jsonl_file(pipeline_results["raw_sections"])
        
        with open(pipeline_results["full_text"], 'r', encoding='utf-8') as f:
            full_text = f.read()
        
        # 补充表格提取
        from extract_and_analyze import (
            _get_pdf_path,
            detect_formula_images,
            detect_scanned_pdf,
        )
        pdf_path = _get_pdf_path(pipeline_results["fetch"])
        tables = []
        formula_candidates = []
        is_scanned = False
        scanned_reason = ""
        if pdf_path:
            print(f"  [信息] 补充提取表格: {Path(pdf_path).name}")
            tables = extract_tables_with_pdfplumber(pdf_path)
            print(f"  [OK] 提取到 {len(tables)} 个表格")
            print(f"  [信息] 检测公式图片与扫描版...")
            formula_candidates = detect_formula_images(pdf_path)
            is_scanned, scanned_reason = detect_scanned_pdf(pdf_path)
            if is_scanned:
                print(f"  [WARNING] 疑似扫描版: {scanned_reason}")
        
        # 分析内容
        print(f"  [信息] 分析论文内容...")
        analysis = analyze_paper_content(
            metadata, raw_sections, full_text,
            tables, formula_candidates, is_scanned, scanned_reason
        )
        analysis["pipeline_results"] = pipeline_results

        # 保存分析结果（同时保留 full_text 供重试使用）
        analysis_json = workdir / "analysis.json"
        with open(pipeline_results["full_text"], 'r', encoding='utf-8') as f:
            analysis["full_text"] = f.read()
        with open(analysis_json, 'w', encoding='utf-8') as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)
        print(f"  [OK] 分析结果已保存: {analysis_json}")
        
    except Exception as e:
        print(f"  [错误] 提取失败: {e}")
        import traceback
        traceback.print_exc()
        
        # 如果输入是本地 PDF，保留 PDF 路径以便后续归档
        input_path = Path(args.input)
        if input_path.suffix.lower() == ".pdf" and input_path.exists():
            pdf_path = str(input_path)
        analysis_json = workdir / "analysis.json"
        analysis = _create_fallback_analysis(args.input)
        analysis["full_text"] = ""
        with open(analysis_json, 'w', encoding='utf-8') as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)
        print(f"  [OK] 基础分析已保存: {analysis_json}")
    
    # 步骤2：提取图片
    print()
    print(f"[步骤2/3] 提取图片...")
    
    extracted_images = []
    if pdf_path and raw_sections:
        try:
            from extract_and_analyze import extract_images_from_pdf
            
            # 图片临时目录（之后会被移动到最终输出目录）
            temp_images_dir = workdir / "images"
            temp_images_dir.mkdir(parents=True, exist_ok=True)
            
            extracted_images = extract_images_from_pdf(pdf_path, temp_images_dir, raw_sections)
            print(f"  [OK] 提取了 {len(extracted_images)} 张图片")
            
        except Exception as e:
            print(f"  [WARNING] 图片提取失败: {e}")
    
    # 步骤3：Agent 二次审查与笔记生成（含重试）
    print()
    print(f"[步骤3/3] 生成Markdown笔记并审查质量...")

    try:
        from generate_note import generate_note, get_note_path
        from review_analysis import review_analysis

        # 加载分析结果
        with open(analysis_json, 'r', encoding='utf-8') as f:
            analysis_data = json.load(f)
        analysis_data["export_workflow"] = args.workflow

        # 确保 source_pdf_path 不为空
        if not pdf_path:
            input_path = Path(args.input)
            if input_path.suffix.lower() == ".pdf" and input_path.exists():
                pdf_path = str(input_path)

        output_dir = args.output or None
        max_retries = 2
        attempt = 0
        paper_folder = None
        review_result = None

        while attempt <= max_retries:
            attempt += 1
            print(f"  [信息] 第 {attempt}/{max_retries + 1} 次尝试生成笔记...")

            # 生成笔记
            paper_folder = generate_note(
                analysis_data,
                output_dir,
                extracted_images,
                source_pdf_path=pdf_path,
                temp_backup=args.temp_backup,
                attempt=attempt
            )

            # 读取生成的 Markdown 进行审查
            md_path = get_note_path(Path(paper_folder))
            md_text = ""
            if md_path.exists():
                md_text = md_path.read_text(encoding='utf-8')

            logic_path = Path(paper_folder) / "行文逻辑.md"
            logic_text = logic_path.read_text(encoding="utf-8") if logic_path.exists() else ""
            figure_path = Path(paper_folder) / "图表叙事.md"
            figure_text = figure_path.read_text(encoding="utf-8") if figure_path.exists() else ""
            review_result = review_analysis(analysis_data, md_text, logic_text, figure_text)
            print(f"  [信息] 结构与字段检查：{'通过' if review_result['pass'] else '未通过'}，未填模板: {review_result['placeholder_count']}")

            if review_result["pass"]:
                print(f"  [OK] 审查通过")
                break

            if attempt <= max_retries and review_result["should_retry"]:
                print(f"  [WARNING] 审查不通过，问题: {'; '.join(review_result['issues'])}")
                print(f"  [信息] 使用增强策略重新准备内容...")
                # 重试策略：尝试从 full_text 重新切分 section，填充缺失部分
                analysis_data = _enhance_analysis_for_retry(analysis_data)
            else:
                print("  [WARNING] 提取资料尚未形成有证据的精读，需要 Agent 先完成内容分析")
                # 标记 quality_fail
                _mark_quality_fail(paper_folder, review_result)
                break

        if paper_folder:
            print(f"  [OK] 笔记已生成: {paper_folder}")

            # 移动图片到最终目录
            if extracted_images and paper_folder:
                final_images_dir = Path(paper_folder) / "images"
                final_images_dir.mkdir(parents=True, exist_ok=True)

                # 复制图片到最终目录
                import shutil
                copied_count = 0
                for img in extracted_images:
                    src = Path(img.get("path", ""))
                    if src.exists():
                        dst = final_images_dir / img.get("filename", src.name)
                        shutil.copy2(str(src), str(dst))
                        copied_count += 1

                print(f"  [OK] 复制了 {copied_count} 张图片到输出目录")

    except Exception as e:
        print(f"  [错误] 生成失败: {e}")
        import traceback
        traceback.print_exc()
        _cleanup_workdir(workdir, owns_workdir)
        return 1

    if not review_result or not review_result["pass"]:
        print("[未完成精读] 已保存草稿；未归档 PDF、未更新汇总。请使用 --analysis 提交完成的精读数据。")
        _cleanup_workdir(workdir, owns_workdir)
        return 1
    
    # 完成
    print()
    print("=" * 60)
    print("成稿结构与证据字段检查通过；原文语义与数字仍需逐项核验。")
    print("=" * 60)
    print()
    print(f"输出文件夹: {paper_folder}")
    print(f"  - Markdown文件: {get_note_path(Path(paper_folder))}")
    if extracted_images:
        print(f"  - 图片目录: {paper_folder}/images/ ({len(extracted_images)} 张图片)")
    print()
    if args.temp_backup:
        print("  - PDF 已复制归档，并按请求保留备份")
    else:
        print("  - PDF 复制归档，原始输入保留")
    print()
    _cleanup_workdir(workdir, owns_workdir)
    return 0


def _render_prepared_analysis(args) -> int:
    """已精读数据直接成稿，结构失败按草稿交付，不冒充已完成。"""
    from generate_note import generate_note, get_note_path
    from review_analysis import review_analysis
    try:
        data = json.loads(Path(args.analysis).read_text(encoding="utf-8-sig"))
        if args.workflow:
            data["export_workflow"] = True
        source_pdf = None
        if args.input and Path(args.input).suffix.lower() == ".pdf":
            source_pdf = args.input
        folder = Path(generate_note(data, args.output or None, source_pdf_path=source_pdf, temp_backup=args.temp_backup))
        markdown = get_note_path(folder).read_text(encoding="utf-8")
        logic_path = folder / "行文逻辑.md"
        logic = logic_path.read_text(encoding="utf-8") if logic_path.exists() else ""
        figure_path = folder / "图表叙事.md"
        figure = figure_path.read_text(encoding="utf-8") if figure_path.exists() else ""
        result = review_analysis(data, markdown, logic, figure)
        print(f"笔记路径：{get_note_path(folder)}")
        if not result["pass"]:
            print("[未完成精读] 草稿没有归档 PDF 或更新汇总。")
            for issue in result["issues"]:
                print(f"  - {issue}")
            return 1
        print("成稿结构与证据字段检查通过；原文语义和数字需由阅读审查核验。")
        return 0
    except (OSError, ValueError, TypeError) as error:
        print(f"[错误] 无法生成精读成稿：{error}")
        return 1


def _cleanup_workdir(workdir: Path, owned: bool) -> None:
    """只删除本次创建的独立临时目录，保留用户指定工作目录。"""
    if not owned:
        return
    import shutil
    import tempfile
    target = workdir.resolve()
    if target.parent != Path(tempfile.gettempdir()).resolve() or not target.name.startswith("deep-read-paper-"):
        print(f"[WARN] 临时目录不在本次预期范围，保留：{target}")
        return
    try:
        shutil.rmtree(target)
        print(f"[CLEAN] 已清理临时工作目录：{target}")
    except OSError as error:
        print(f"[WARN] 临时目录清理失败：{error}")


def _create_fallback_analysis(input_source: str) -> dict:
    """创建基础分析结果（当deeppapernote不可用时）"""
    return {
        "metadata": {
            "title": input_source,
            "authors": [],
            "year": "",
            "publication_date": "",
            "institution": "",
            "doi": "",
            "arxiv_id": "",
            "abstract": "",
            "venue": ""
        },
        "sections": {},
        "tables": [],
        "limitations": [
            {
                "code": "EXTRACTION_FAILED",
                "reason": "deeppapernote pipeline 执行失败，使用降级方案",
                "impact": "元数据和结构化内容可能不完整"
            }
        ],
        "has_twsa_relevance": True,
        "analysis_notes": ["使用降级方案生成"]
    }


def _enhance_analysis_for_retry(analysis_data: dict) -> dict:
    """
    重试前增强 analysis_data：尝试从 full_text 或 pipeline_results 中恢复缺失 section。
    """
    sections = analysis_data.setdefault("sections", {})

    # 尝试从 full_text 提取（如果 analysis_data 中保留了 full_text）
    full_text = analysis_data.get("full_text", "")
    if not full_text and "pipeline_results" in analysis_data:
        full_text_path = analysis_data["pipeline_results"].get("full_text")
        if full_text_path:
            try:
                with open(full_text_path, 'r', encoding='utf-8') as f:
                    full_text = f.read()
            except Exception:
                full_text = ""

    if full_text:
        # 简单启发式：按章节标题切分
        if "abstract" not in sections or len(sections.get("abstract", {}).get("text", "")) < 100:
            abstract_match = re.search(r"(?i)abstract[\s:]*(.{200,5000}?)(?=\n\s*(?:1\s+|introduction|keywords|1\.\s+Introduction))", full_text, re.DOTALL)
            if abstract_match:
                sections["abstract"] = {"title": "Abstract", "text": abstract_match.group(1).strip()[:3000]}

        if "introduction" not in sections or len(sections.get("introduction", {}).get("text", "")) < 200:
            intro_match = re.search(r"(?i)(?:introduction|1\s+introduction)[\s:]*(.{500,8000}?)(?=\n\s*(?:2\s+|methods?|materials?\s+and\s+methods?|related\s+work|study\s+area))", full_text, re.DOTALL)
            if intro_match:
                sections["introduction"] = {"title": "Introduction", "text": intro_match.group(1).strip()[:5000]}

        if "method" not in sections or len(sections.get("method", {}).get("text", "")) < 200:
            method_match = re.search(r"(?i)(?:methods?|methodology|materials?\s+and\s+methods?)[\s:]*(.{500,10000}?)(?=\n\s*(?:3\s+|results?|experiments?|data|study\s+area|discussion))", full_text, re.DOTALL)
            if method_match:
                sections["method"] = {"title": "Method", "text": method_match.group(1).strip()[:6000]}

        if "results" not in sections or len(sections.get("results", {}).get("text", "")) < 200:
            results_match = re.search(r"(?i)(?:results?|experiments?|experimental\s+results)[\s:]*(.{500,10000}?)(?=\n\s*(?:4\s+|discussion|conclusion|conclusions|references?))", full_text, re.DOTALL)
            if results_match:
                sections["results"] = {"title": "Results", "text": results_match.group(1).strip()[:6000]}

    # 标记为重试生成
    analysis_data.setdefault("analysis_notes", []).append("retry_enhanced")
    return analysis_data


def _mark_quality_fail(paper_folder: str, review_result: dict) -> None:
    """在输出文件夹中标记 quality_fail。"""
    folder = Path(paper_folder)
    if not folder.exists():
        return
    marker = folder / "quality_fail.txt"
    lines = [
        "quality_fail: 自动审查未通过",
        f"score: {review_result.get('score', 0)}",
        f"issues: {'; '.join(review_result.get('issues', []))}",
        "",
        "仅提取资料或结构检查无法证明精读已完成；需要按原文写入 reading 与有论文依据的重建启发。",
    ]
    marker.write_text("\n".join(lines), encoding='utf-8')
    print(f"  [WARNING] 已标记 quality_fail: {marker}")


if __name__ == "__main__":
    sys.exit(main())

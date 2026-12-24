#!/usr/bin/env python3
"""
批量重新生成 deep-read-paper 笔记。
输入：不合格论文标题列表（每行一个）。
输出：重新运行 run.py 并汇总结果。
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

# deep-read-paper 脚本路径
RUN_PY = Path(__file__).resolve().parent / "run.py"
BASE_ANALYSIS_DIR = Path(os.environ.get("DEEP_READ_INPUT_DIR", str(Path.cwd() / "paper-notes")))


def find_pdf_path(title: str) -> Path | None:
    """在论文分析目录下查找对应 PDF，支持标题截断后的模糊匹配。"""
    # 直接子文件夹
    folder = BASE_ANALYSIS_DIR / title
    if folder.exists():
        pdf = folder / f"{title}.pdf"
        if pdf.exists():
            return pdf

    # 模糊匹配：标题前 30/60/90 字符与目录名前缀匹配
    candidates = []
    for d in BASE_ANALYSIS_DIR.iterdir():
        if not d.is_dir():
            continue
        name = d.name
        pdf = d / f"{name}.pdf"
        if not pdf.exists():
            continue
        # 计算最长公共前缀长度
        prefix_len = 0
        for a, b in zip(title, name):
            if a == b:
                prefix_len += 1
            else:
                break
        # 归一化：也忽略标点和空格后比较
        norm_title = _normalize_for_match(title)
        norm_name = _normalize_for_match(name)
        norm_prefix_len = 0
        for a, b in zip(norm_title, norm_name):
            if a == b:
                norm_prefix_len += 1
            else:
                break
        score = max(prefix_len, norm_prefix_len)
        if score >= 20:
            candidates.append((score, pdf))

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]

    return None


def _normalize_for_match(text: str) -> str:
    """归一化文本用于模糊匹配：小写、移除多余空格和常见标点。"""
    import re
    text = text.lower()
    text = re.sub(r"[\s\-–—_:;,.()]+", "", text)
    text = text.replace("ä", "a").replace("ö", "o").replace("ü", "u")
    return text


def run_one(title: str) -> dict:
    pdf = find_pdf_path(title)
    if not pdf:
        return {"title": title, "status": "pdf_not_found", "error": "未找到 PDF"}

    # 每个任务使用独立工作目录，避免并发冲突
    workdir = Path(tempfile.gettempdir()) / f"deep-read-paper-{uuid.uuid4().hex[:8]}"
    cmd = [
        sys.executable, str(RUN_PY),
        "--input", str(pdf),
        "--workdir", str(workdir),
        "--temp-backup"
    ]
    start = time.time()
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600
        )
        elapsed = time.time() - start
        if result.returncode == 0:
            # 解析质量评分
            score = None
            placeholder_count = None
            for line in result.stdout.splitlines():
                if "质量评分:" in line:
                    try:
                        score = int(line.split("质量评分:")[1].split("/100")[0].strip())
                    except Exception:
                        pass
                if "占位符:" in line:
                    try:
                        placeholder_count = int(line.split("占位符:")[1].strip())
                    except Exception:
                        pass
            return {
                "title": title,
                "status": "ok",
                "score": score,
                "placeholder_count": placeholder_count,
                "elapsed": elapsed,
            }
        else:
            return {
                "title": title,
                "status": "error",
                "returncode": result.returncode,
                "stderr": result.stderr[-500:],
                "elapsed": elapsed,
            }
    except subprocess.TimeoutExpired:
        return {"title": title, "status": "timeout", "elapsed": 600}
    except Exception as e:
        return {"title": title, "status": "exception", "error": str(e)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--titles", required=True, help="不合格论文标题列表文件（每行一个）")
    parser.add_argument("--output", default="batch_rerun_report.json", help="结果报告 JSON 路径")
    parser.add_argument("--workers", type=int, default=3, help="并发数")
    args = parser.parse_args()

    titles = [line.strip() for line in Path(args.titles).read_text(encoding="utf-8").splitlines() if line.strip()]
    print(f"[INFO] 共 {len(titles)} 篇待重新生成，并发数 {args.workers}")

    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        future_to_title = {executor.submit(run_one, t): t for t in titles}
        for future in as_completed(future_to_title):
            res = future.result()
            results.append(res)
            status_icon = "[OK]" if res["status"] == "ok" else "[FAIL]"
            score_str = f" 评分={res.get('score')}"
            print(f"{status_icon} {res['title'][:60]}{score_str if res.get('score') else ''}")

    # 汇总
    ok_count = sum(1 for r in results if r["status"] == "ok")
    fail_count = len(results) - ok_count
    summary = {
        "total": len(titles),
        "ok": ok_count,
        "fail": fail_count,
        "results": results,
    }
    Path(args.output).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[INFO] 完成：成功 {ok_count}，失败 {fail_count}。报告保存至 {args.output}")


if __name__ == "__main__":
    main()

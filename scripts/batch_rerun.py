#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量重新分析论文分析目录下的所有 PDF。

用法：
    python batch_rerun.py [--input-dir DIR] [--resume] [--jobs N]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Optional

DEFAULT_INPUT_DIR = Path(os.environ.get("DEEP_READ_INPUT_DIR", str(Path.cwd() / "paper-notes")))
DEFAULT_PROGRESS_FILE = DEFAULT_INPUT_DIR / "batch_rerun_progress.json"
DEFAULT_LOG_FILE = DEFAULT_INPUT_DIR / "batch_rerun.log"
RUN_PY = Path(__file__).resolve().parent / "run.py"


def _is_git_repo(path: Path) -> bool:
    return (path / ".git").is_dir()


def _git_commit_backup(repo_dir: Path, message: str) -> None:
    try:
        result = subprocess.run(
            ["git", "add", "."],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            print(f"[WARN] git add 失败: {result.stderr.strip()}")
            return
        result = subprocess.run(
            ["git", "commit", "-m", message],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            print(f"[OK] Git 备份提交: {message}")
        else:
            print(f"[WARN] git commit 失败: {result.stderr.strip()}")
    except Exception as e:
        print(f"[WARN] Git 备份失败: {e}")


def _collect_paper_pdfs(input_dir: Path) -> list[Path]:
    """扫描 input_dir 下一层子文件夹，返回每个子文件夹中第一个 .pdf 的路径。"""
    pdfs: list[Path] = []
    if not input_dir.exists():
        print(f"[ERROR] 输入目录不存在: {input_dir}")
        return pdfs

    for item in sorted(input_dir.iterdir()):
        if not item.is_dir():
            continue
        # 排除隐藏目录和临时目录
        if item.name.startswith(".") or item.name.startswith("_"):
            continue
        pdf_files = sorted(item.glob("*.pdf"))
        if pdf_files:
            pdfs.append(pdf_files[0])
        else:
            print(f"[WARN] 未找到 PDF: {item}")
    return pdfs


def _load_progress(progress_file: Path) -> dict[str, dict]:
    if not progress_file.exists():
        return {}
    try:
        with open(progress_file, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[WARN] 无法加载进度文件: {e}")
        return {}


def _save_progress(progress_file: Path, progress: dict[str, dict]) -> None:
    try:
        with open(progress_file, "w", encoding="utf-8") as f:
            json.dump(progress, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[WARN] 无法保存进度文件: {e}")


def _run_single(pdf_path: Path, workdir_base: Path) -> dict:
    """调用 run.py 分析单个 PDF。"""
    result = {
        "pdf": str(pdf_path),
        "status": "ok",
        "message": "",
    }

    # run.py 会移动源 PDF；为避免同一文件移动冲突，先复制到临时工作目录
    temp_pdf = workdir_base / pdf_path.name
    workdir = workdir_base / f"work_{pdf_path.stem[:30]}"
    workdir.mkdir(parents=True, exist_ok=True)

    try:
        import shutil
        shutil.copy2(str(pdf_path), str(temp_pdf))
    except Exception as e:
        result["status"] = "error"
        result["message"] = f"复制 PDF 失败: {e}"
        return result

    cmd = [
        sys.executable,
        str(RUN_PY),
        "--input", str(temp_pdf),
        "--workdir", str(workdir),
    ]

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=600,
        )
        if proc.returncode == 0:
            result["status"] = "ok"
            result["message"] = "成功"
        else:
            result["status"] = "error"
            result["message"] = f"run.py 返回 {proc.returncode}: {proc.stderr[-500:]}"
    except subprocess.TimeoutExpired:
        result["status"] = "error"
        result["message"] = "超时（>600秒）"
    except Exception as e:
        result["status"] = "error"
        result["message"] = f"运行异常: {e}"
    finally:
        # 清理临时 PDF 和工作目录
        try:
            if temp_pdf.exists():
                temp_pdf.unlink()
        except Exception:
            pass
        try:
            import shutil
            shutil.rmtree(str(workdir), ignore_errors=True)
        except Exception:
            pass

    return result


def main():
    parser = argparse.ArgumentParser(description="批量重新分析论文 PDF")
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=DEFAULT_INPUT_DIR,
        help=f"论文分析根目录（默认: {DEFAULT_INPUT_DIR}）",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="读取进度文件，跳过已成功处理的 PDF",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=1,
        help="并发数（默认 1，建议不超过 3）",
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="跳过 Git 备份提交",
    )
    args = parser.parse_args()

    input_dir: Path = args.input_dir
    progress_file = input_dir / "batch_rerun_progress.json"
    log_file = input_dir / "batch_rerun.log"
    workdir_base = input_dir / ".batch_rerun_tmp"
    workdir_base.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Deep Read Paper - 批量重新分析")
    print("=" * 60)
    print(f"输入目录: {input_dir}")
    print(f"并发数: {args.jobs}")
    print()

    # Git 备份
    if not args.no_backup and _is_git_repo(input_dir):
        _git_commit_backup(input_dir, "backup before deep-read-paper v2 batch rerun")

    # 加载进度
    progress = _load_progress(progress_file) if args.resume else {}

    # 收集 PDF
    pdfs = _collect_paper_pdfs(input_dir)
    total = len(pdfs)
    print(f"共发现 {total} 个 PDF")

    pending_pdfs = [
        p for p in pdfs
        if str(p) not in progress or progress.get(str(p), {}).get("status") != "ok"
    ]
    skipped = total - len(pending_pdfs)
    if skipped:
        print(f"已跳过 {skipped} 个已成功的 PDF")
    print(f"待处理 {len(pending_pdfs)} 个 PDF")
    print()

    # 处理
    start_time = time.time()
    completed = 0
    failed = 0

    with open(log_file, "a", encoding="utf-8") as log_f:
        log_f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] 开始批量分析\n")

        def process_one(pdf: Path) -> tuple[Path, dict]:
            print(f"[处理] {pdf.parent.name}")
            res = _run_single(pdf, workdir_base)
            return pdf, res

        if args.jobs > 1:
            with ProcessPoolExecutor(max_workers=args.jobs) as executor:
                futures = {executor.submit(process_one, pdf): pdf for pdf in pending_pdfs}
                for future in as_completed(futures):
                    pdf, res = future.result()
                    progress[str(pdf)] = res
                    _save_progress(progress_file, progress)
                    if res["status"] == "ok":
                        completed += 1
                        print(f"[OK] {pdf.parent.name}")
                    else:
                        failed += 1
                        print(f"[ERROR] {pdf.parent.name}: {res['message']}")
                    log_f.write(f"{res['status'].upper()}: {pdf}\n")
                    if res["message"]:
                        log_f.write(f"  {res['message']}\n")
        else:
            for pdf in pending_pdfs:
                pdf, res = process_one(pdf)
                progress[str(pdf)] = res
                _save_progress(progress_file, progress)
                if res["status"] == "ok":
                    completed += 1
                    print(f"[OK] {pdf.parent.name}")
                else:
                    failed += 1
                    print(f"[ERROR] {pdf.parent.name}: {res['message']}")
                log_f.write(f"{res['status'].upper()}: {pdf}\n")
                if res["message"]:
                    log_f.write(f"  {res['message']}\n")

        elapsed = time.time() - start_time
        log_f.write(
            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
            f"完成: 成功 {completed}, 失败 {failed}, 跳过 {skipped}, 耗时 {elapsed:.1f}s\n"
        )

    # 清理临时目录
    try:
        import shutil
        shutil.rmtree(str(workdir_base), ignore_errors=True)
    except Exception as e:
        print(f"[WARN] 清理临时目录失败: {e}")

    print()
    print("=" * 60)
    print("批量分析完成")
    print(f"总计: {total}, 成功: {completed}, 失败: {failed}, 跳过: {skipped}")
    print(f"耗时: {elapsed:.1f}s")
    print(f"日志: {log_file}")
    print("=" * 60)


if __name__ == "__main__":
    main()

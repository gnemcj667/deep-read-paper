"""精读入口必须区分已分析的数据与未完成的提取资料。"""
import copy
from pathlib import Path
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_note
import run
from test_quality_review import complete_analysis


class PreparedRunTests(unittest.TestCase):
    def summary_patch(self, root):
        summary = root / "summary"
        return patch.multiple(
            generate_note,
            DEFAULT_OUTPUT_DIR=summary,
            SUMMARY_CSV=summary / "papers.csv",
            SUMMARY_JSON=summary / "papers.json",
            SUMMARY_LOCK=summary / "papers.lock",
        )

    def run_analysis(self, root, data, corrupt_figure=False):
        analysis = root / "analysis.json"
        analysis.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        stdout = io.StringIO()
        argv = ["run.py", "--analysis", str(analysis), "--output", str(root / "notes")]
        real_generate = generate_note.generate_note

        def generate_then_truncate(*args, **kwargs):
            folder = Path(real_generate(*args, **kwargs))
            (folder / "图表叙事.md").write_text("# 图表叙事：闭合验证研究\n\n## 整套图表叙事链\n", encoding="utf-8")
            return str(folder)

        corruption = patch.object(generate_note, "generate_note", generate_then_truncate) if corrupt_figure else contextlib.nullcontext()
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout), self.summary_patch(root), corruption:
            try:
                status = run.main()
            except SystemExit as error:
                status = error.code
        folder = root / "notes" / data["metadata"].get("title_zh", data["metadata"]["title"])
        note_path = generate_note.get_note_path(folder)
        figure_path = folder / "图表叙事.md"
        return status, stdout.getvalue(), note_path, figure_path

    def invoke(self, data):
        with tempfile.TemporaryDirectory(prefix="deep_read_cli_") as directory:
            root = Path(directory)
            status, output, note_path, _ = self.run_analysis(root, data)
            content = note_path.read_text(encoding="utf-8") if note_path.exists() else ""
            return status, output, content

    def test_prepared_analysis_runs_without_pdf_extraction(self):
        status, output, content = self.invoke(complete_analysis())
        self.assertEqual(status, 0, output)
        self.assertIn("双参考闭合评价", content)
        self.assertNotIn("status: draft", content)

    def test_raw_analysis_is_a_draft_and_returns_failure(self):
        data = complete_analysis()
        del data["reading"]
        status, output, content = self.invoke(data)
        self.assertEqual(status, 1, output)
        self.assertIn("draft", content)
        self.assertNotIn("完成！", output)

    def test_analysis_entry_writes_three_files_and_rejects_truncated_figure_file(self):
        data = complete_analysis()
        with tempfile.TemporaryDirectory(prefix="deep_read_figure_cli_") as directory:
            root = Path(directory)
            status, output, note_path, figure_path = self.run_analysis(root, data)
            self.assertEqual(status, 0, output)
            self.assertTrue(figure_path.exists())
            self.assertTrue(figure_path.read_text(encoding="utf-8").startswith("# 图表叙事："))
            self.assertIn("[整套图表叙事与逐图设计证据](图表叙事.md)", note_path.read_text(encoding="utf-8"))
            status, output, _, _ = self.run_analysis(root, data, corrupt_figure=True)
            self.assertEqual(status, 1, output)
            self.assertIn("图表叙事", output)

    def run_input(self, root, data, corrupt_figure=False):
        workdir = root / "work"
        workdir.mkdir(exist_ok=True)
        metadata_path = workdir / "metadata.json"
        metadata_path.write_text(json.dumps(data["metadata"], ensure_ascii=False), encoding="utf-8")
        sections_path = workdir / "sections.jsonl"
        sections_path.write_text("", encoding="utf-8")
        full_text_path = workdir / "full_text.txt"
        full_text_path.write_text("", encoding="utf-8")
        pipeline = {
            "metadata": str(metadata_path),
            "raw_sections": str(sections_path),
            "full_text": str(full_text_path),
            "fetch": {},
        }
        extractor = types.ModuleType("extract_and_analyze")
        extractor.run_deeppapernote_pipeline = lambda *_: pipeline
        extractor.load_json_file = lambda path: json.loads(Path(path).read_text(encoding="utf-8"))
        extractor.load_jsonl_file = lambda _: []
        extractor.analyze_paper_content = lambda *_: copy.deepcopy(data)
        extractor._get_pdf_path = lambda _: None
        extractor.extract_tables_with_pdfplumber = lambda _: []
        extractor.detect_formula_images = lambda _: []
        extractor.detect_scanned_pdf = lambda _: (False, "")
        stdout = io.StringIO()
        argv = ["run.py", "--input", "synthetic local paper", "--output", str(root / "notes")]
        real_generate = generate_note.generate_note

        def generate_then_truncate(*args, **kwargs):
            folder = Path(real_generate(*args, **kwargs))
            (folder / "图表叙事.md").write_text("# 图表叙事：闭合验证研究\n\n## 整套图表叙事链\n", encoding="utf-8")
            return str(folder)

        corruption = patch.object(generate_note, "generate_note", generate_then_truncate) if corrupt_figure else contextlib.nullcontext()
        with patch.dict(sys.modules, {"extract_and_analyze": extractor}), patch.object(sys, "argv", argv), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stdout), self.summary_patch(root), corruption:
            status = run.main()
        folder = root / "notes" / data["metadata"].get("title_zh", data["metadata"]["title"])
        return status, stdout.getvalue(), folder / "图表叙事.md"

    def test_input_entry_rechecks_actual_figure_file_after_generation(self):
        data = complete_analysis()
        with tempfile.TemporaryDirectory(prefix="deep_read_input_figure_") as directory:
            root = Path(directory)
            status, output, figure_path = self.run_input(root, data)
            self.assertEqual(status, 0, output)
            self.assertTrue(figure_path.exists())
            status, output, figure_path = self.run_input(root, data, corrupt_figure=True)
            self.assertEqual(status, 1, output)
            marker = (figure_path.parent / "quality_fail.txt").read_text(encoding="utf-8")
            self.assertIn("图表叙事", marker)


if __name__ == "__main__":
    unittest.main()

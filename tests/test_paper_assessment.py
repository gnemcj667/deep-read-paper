"""评分门禁须阻止无评审、误算和不诚实评级进入ready或归档。"""
from __future__ import annotations

from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_note
from review_analysis import review_analysis
from test_quality_review import complete_analysis, complete_markdown
from assessment_examples import DEFERRED_ASSESSMENT, VALID_ASSESSMENT


class PaperAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.data = complete_analysis()
        flow = self.data["reading"]["argument_flow"]
        self.body = flow[flow.index("## 摘要到结论的连续行文分析"):]

    def review(self, assessment=VALID_ASSESSMENT, body=None):
        self.data["reading"]["argument_flow"] = assessment + "\n\n" + (body or self.body)
        return review_analysis(self.data, complete_markdown(self.data))

    def test_missing_assessment_cannot_be_ready(self):
        self.assertFalse(self.review("")["pass"])

    def test_valid_assessment_keeps_separate_scores_and_semantic_review(self):
        result = self.review()
        self.assertTrue(result["pass"], result["issues"])
        self.assertTrue(result["requires_semantic_review"])

    def test_assessment_after_continuous_analysis_is_rejected(self):
        self.data["reading"]["argument_flow"] = self.body + "\n\n" + VALID_ASSESSMENT
        result = review_analysis(self.data, complete_markdown(self.data))
        self.assertFalse(result["pass"])

    def test_wrong_overall_or_weighted_row_cannot_pass(self):
        for old, new in (("综合质量 6.4/10", "综合质量 8.4/10"),
                         ("| 6.0 | 0.60 |", "| 6.0 | 0.90 |"),
                         ("| 10% |", "| 15% |")):
            with self.subTest(replacement=new):
                result = self.review(VALID_ASSESSMENT.replace(old, new, 1))
                self.assertFalse(result["pass"])

    def test_logic_score_must_match_its_dimension(self):
        result = self.review(VALID_ASSESSMENT.replace("行文逻辑 8.0/10", "行文逻辑 9.0/10", 1))
        self.assertFalse(result["pass"])

    def test_grade_must_follow_six_point_threshold(self):
        result = self.review(VALID_ASSESSMENT.replace("6.4/10（及格）", "6.4/10（未及格）", 1))
        self.assertFalse(result["pass"])

    def test_out_of_range_score_is_rejected(self):
        result = self.review(VALID_ASSESSMENT.replace("| 6.0 | 0.60 |", "| 11.0 | 1.10 |", 1))
        self.assertFalse(result["pass"])

    def test_score_section_cannot_omit_strengths_concerns_or_basis(self):
        for heading in ("优点", "主要扣分项", "评分明细", "评分依据与判断边界"):
            with self.subTest(heading=heading):
                result = self.review(VALID_ASSESSMENT.replace("### " + heading, "### 其他", 1))
                self.assertFalse(result["pass"])

    def test_unlocated_praise_and_criticism_cannot_pass(self):
        start = VALID_ASSESSMENT.index("### 优点")
        end = VALID_ASSESSMENT.index("### 评分明细")
        invalid = VALID_ASSESSMENT[:start] + "### 优点\n写得好。\n\n### 主要扣分项\n实验不够。\n\n" + VALID_ASSESSMENT[end:]
        self.assertFalse(self.review(invalid)["pass"])

    def test_material_limited_assessment_is_explicit_instead_of_fabricating_scores(self):
        result = self.review(DEFERRED_ASSESSMENT)
        self.assertTrue(result["pass"], result["issues"])
        result = self.review(DEFERRED_ASSESSMENT.replace("综合质量 暂缓", "综合质量 8.0/10（及格）", 1))
        self.assertFalse(result["pass"])

    def test_assessment_does_not_dilute_continuous_prose_template_detection(self):
        body = ("## 摘要到结论的连续行文分析\n\n"
                "### 引言\n作者提出参考误差。在行文上，先写数据问题再讲研究需求。\n\n"
                "### 结果\n作者比较两套数据。在行文上，再写结果并收束到参考选择。")
        result = self.review(body=body)
        self.assertFalse(result["pass"])
        self.assertTrue(any("模板句" in issue for issue in result["issues"]))

    def test_assessment_figures_do_not_satisfy_continuous_figure_coverage(self):
        self.data["figure_inventory"] = [{"number": 1}, {"number": 2}]
        flow = VALID_ASSESSMENT.replace("### 优点", "评分核查图1和图2。\n\n### 优点", 1)
        flow += "\n\n## 摘要到结论的连续行文分析\n\n### 引言\n作者先定义问题，再用方法检验参考差异。"
        self.data["reading"]["argument_flow"] = flow
        markdown = complete_markdown(self.data) + "\n![图1](images/图1.png)\n![图2](images/图2.png)\n"
        for logic_file in (None, "# 行文逻辑\n\n" + flow):
            with self.subTest(has_logic_file=logic_file is not None):
                result = review_analysis(self.data, markdown, logic_file)
                self.assertFalse(result["pass"])
                self.assertTrue(any("逐图讲解" in issue for issue in result["issues"]))

    def test_deferred_assessment_cannot_hide_numeric_rows_or_grade(self):
        table = VALID_ASSESSMENT.split("### 评分明细", 1)[1].split("### 评分依据", 1)[0]
        variants = (
            DEFERRED_ASSESSMENT.replace("各维度暂缓，不补造分数；取得完整方法与结果后再审。", table),
            DEFERRED_ASSESSMENT.replace("行文逻辑 暂缓", "行文逻辑 暂缓（及格）", 1),
        )
        for invalid in variants:
            with self.subTest(assessment=invalid[:90]):
                self.assertFalse(self.review(invalid)["pass"])

    def test_deferred_material_limit_does_not_need_invented_criticism(self):
        start = DEFERRED_ASSESSMENT.index("### 主要扣分项")
        end = DEFERRED_ASSESSMENT.index("### 评分明细")
        assessment = (DEFERRED_ASSESSMENT[:start]
                      + "### 主要扣分项\n尚未形成完整研究的扣分判断，缺少全文只限制本次评分。\n\n"
                      + DEFERRED_ASSESSMENT[end:])
        result = self.review(assessment)
        self.assertTrue(result["pass"], result["issues"])

    def test_deferred_numeric_table_does_not_depend_on_optional_pipe_format(self):
        table = VALID_ASSESSMENT.split("### 评分明细", 1)[1].split("### 评分依据", 1)[0]
        variants = (
            "\n".join("  " + line if line.startswith("|") else line for line in table.splitlines()),
            "\n".join(line.strip().strip("|") for line in table.splitlines()),
        )
        for numeric_table in variants:
            with self.subTest(table=numeric_table[:100]):
                invalid = DEFERRED_ASSESSMENT.replace(
                    "各维度暂缓，不补造分数；取得完整方法与结果后再审。", numeric_table)
                self.assertFalse(self.review(invalid)["pass"])

    def test_dimension_names_cannot_be_duplicated_or_replaced(self):
        variants = (
            VALID_ASSESSMENT.replace("问题价值与贡献", "行文逻辑与清晰度", 1),
            VALID_ASSESSMENT.replace("验证设计与比较", "其他指标", 1),
        )
        for invalid in variants:
            with self.subTest(assessment=invalid[:90]):
                self.assertFalse(self.review(invalid)["pass"])

    def test_missing_assessment_saves_draft_without_pdf_or_summary(self):
        self.data["reading"]["argument_flow"] = self.body
        with tempfile.TemporaryDirectory(prefix="paper-assessment-") as directory:
            root = Path(directory)
            source = root / "original.pdf"
            source.write_bytes(b"%PDF-1.4\ncontrolled test input\n")
            output = root / "output"
            with redirect_stdout(io.StringIO()):
                folder = Path(generate_note.generate_note(
                    self.data, output_dir=str(output), source_pdf_path=str(source)))
            note = (folder / (folder.name + ".md")).read_text(encoding="utf-8")
            self.assertIn("status: draft", note)
            self.assertTrue((folder / "行文逻辑.md").is_file())
            self.assertFalse((folder / (folder.name + ".pdf")).exists())
            self.assertFalse((output / "论文汇总.json").exists())
            self.assertTrue(source.exists())


if __name__ == "__main__":
    unittest.main()

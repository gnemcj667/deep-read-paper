"""验证成稿结构、证据边界和通过审查后的真实文件副作用。"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

from assessment_examples import VALID_ASSESSMENT
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generate_note as generator
import extract_and_analyze as extractor
from extract_and_analyze import _extract_publication_date


NO_FIGURE_NARRATIVE = (
    "## 整套图表叙事链\n\n"
    "**编号图核验**：经全文图注和正文引用核对，本文没有编号图。\n\n"
    "**替代证据与叙事链**：第2页§2的表1交代双参考样本，第6页表2比较封存月份误差；"
    "证据由实验设置推进到参考选择对评价的影响。\n\n"
    "**证据边界**：表2只支持所用双参考闭合体系内的误差比较，不能替代独立观测验证。\n\n"
    "## 逐图设计证据\n\n"
    "**无编号图说明**：本文没有编号图，因此不设置逐图面板、视觉编码和读数条目。\n\n"
    "**替代证据定位**：第6页表2按同一测试月份和误差单位比较两套参考；"
    "此处仅核验表格证据，不虚构图件设计。\n"
)


def valid_analysis() -> dict:
    """手工构造一篇数据与验证类论文的精读稿，不依赖生成器推导期望。"""
    return {
        "metadata": {
            "title": "Reference uncertainty in water storage reconstruction",
            "title_zh": "水储量重建中的参考不确定性",
            "authors": ["A. Reader"],
            "year": "2020",
            "publication_date": None,
            "institution": "Water Institute",
            "doi": "10.0000/example",
            "abstract": "An English abstract extracted from the paper, not a Chinese translation.",
        },
        "tags": {"task_type": "重建", "model_names": ["随机森林"], "features": ["独立验证"]},
        "sections": {"method": {"text": "未经精读的原始方法段落不等于完整技术解释。"}},
        "figure_inventory": [],
        "reading": {
            "one_sentence_summary": "用统一异常基准和双参考闭合实验比较两套水储量产品的重建误差，结果表明参考选择会改变精度评价。",
            "summary": "### 任务类型\n**重建。** 论文比较不同参考产品下的水储量重建结论。\n\n"
                       "### 数据、方法与结果\n作者对齐两套月度产品并在封存月份比较误差，"
                       "结果表明精度取决于参考对象（第 1 节，第 2 页）。",
            "argument_flow": VALID_ASSESSMENT + "\n\n" + "## 摘要到结论的连续行文分析\n"
                             "### 引言与数据\n引言先提出参考产品并非真值，数据章随后补足两套产品的来源和对齐。\n\n"
                             "### 方法与结果\n方法章先固定异常基准，表1说明闭合实验设置；随后比较重建与独立参考，"
                             "表2与误差统计一起说明参考选择改变结果。",
            "figure_narrative": NO_FIGURE_NARRATIVE,
            "plain_language": "这段旧字段不得再单独渲染成大白话章节。",
            "method": "### 技术路线总览\n\n"
                      "#### 1. 数据获取\n"
                      "**输入**：两套月度参考产品。\n"
                      "**处理**：读取并核验产品时间与空间定义。\n"
                      "**输出**：带来源信息的月度序列。\n"
                      "**目的**：提供统一重建流程的数据起点。\n\n"
                      "#### 2. 预处理与样本组织\n"
                      "**输入**：两套月度序列。\n"
                      "**处理**：按日期和坐标配对，固定观测期异常基准。\n"
                      "**输出**：对齐样本和统一异常序列。\n"
                      "**目的**：消除基准差异对比较的干扰。\n\n"
                      "#### 3. [本文创新] 双参考闭合比较\n"
                      "**输入**：对齐样本和统一异常序列。\n"
                      "**处理**：采用唯一主方法标记完成重建，再与封存月份的两套参考比较。\n"
                      "**输出**：两组重建序列。\n"
                      "**目的**：直接检验参考选择对评价结论的影响。\n\n"
                      "#### 4. 输出与误差计算\n"
                      "**输入**：两组重建序列及封存参考。\n"
                      "**处理**：计算误差并汇总跨产品差异。\n"
                      "**输出**：重建结果、误差和跨产品差异。\n"
                      "**目的**：把路线终点转化为可核验证据。\n\n"
                      "### 技术路线评价\n"
                      "路线衔接清楚，双参考设计是创新在数据流中的实际落点。"
                      "预处理后的样本依次进入重建和误差计算，数据衔接覆盖输入到证据终点。"
                      "第4页§3给出实现，表2给出比较证据；"
                      "证据边界限于所用参考体系，不能由单一整体指标证明每个组件独立有效。\n\n"
                      "### 关键设置与公式\n"
                      "时间和坐标对齐按第2节执行，误差单位为原文所报单位。",
            "experiments": "表 2（第 6 页）在封存月份比较同一模型与两套参考数据，"
                           "报告 RMSE 的目标变量单位及误差变化。测试期结果支持参考选择会影响评价。",
            "limitations": "### 实验设计硬伤\n测试参考包含上游补值，不能整体视为独立观测。\n\n"
                           "### 前提假设\n结论以训练期关系在目标时期仍适用为前提。\n\n"
                           "### 论文未详细说明\n论文未交代完整样本边界和标准化区间。\n\n"
                           "### 图表瑕疵\n正文与图表的误差统计口径不一致。",
            "public_resources": "### 本文自身\n- [论文入口](https://doi.org/10.0000/example)\n"
                                "- 代码、权重和补充材料：未找到可核实入口。\n\n"
                                "### 数据与上游成果\n"
                                "- [上游数据产品](https://example.org/upstream-data)\n"
                                "- [上游代码](https://example.org/upstream-code)",
        },
        "innovation_points": [{
            "title": "双参考闭合评价",
            "design": "论文在同一重建流程中并列使用两套参考产品评价测试期结果。",
            "contribution": "这一设计把参考产品差异直接纳入结果解释，而不是把单一参考视为无误差真值。",
            "evidence": "两套参考数据得到不同的测试误差，论文据此说明评价结果依赖参考对象。",
        }],
    }


class DefaultOutputConfigurationTests(unittest.TestCase):
    def test_default_output_uses_improved_paper_directory(self) -> None:
        expected = Path(os.environ.get("DEEP_READ_OUTPUT_DIR", str(Path.cwd() / "paper-notes")))
        self.assertEqual(generator.DEFAULT_OUTPUT_DIR, expected)
        self.assertEqual(extractor.OUTPUT_DIR, expected)


class NoteGenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="note-generation-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "output"
        self.summary_json = self.output / "论文汇总.json"
        self.summary_csv = self.output / "论文汇总.csv"
        self.backup = self.root / "backup"
        self.paths = patch.multiple(
            generator,
            DEFAULT_OUTPUT_DIR=self.output,
            SUMMARY_JSON=self.summary_json,
            SUMMARY_CSV=self.summary_csv,
            SUMMARY_LOCK=self.output / "论文汇总.lock",
            TEMP_BACKUP_DIR=self.backup,
        )
        self.paths.start()
        self.addCleanup(self.paths.stop)
        self.source = self.root / "original.pdf"
        self.source.write_bytes(b"%PDF-1.4\ncontrolled original input\n")

    def generate(self, data: dict, **kwargs) -> tuple[Path, str, str]:
        messages = io.StringIO()
        with redirect_stdout(messages):
            paper_dir = Path(generator.generate_note(data, source_pdf_path=str(self.source), **kwargs))
        note = paper_dir / (paper_dir.name + ".md")
        return paper_dir, note.read_text(encoding="utf-8"), messages.getvalue()

    def test_paper_innovations_explain_design_contribution_and_evidence(self) -> None:
        # 创新点必须围绕论文本身，解释设计、作用和证据。
        data = valid_analysis()
        second = {
            "title": "统一异常基准的产品融合",
            "design": "论文先统一两套月度TWSA产品的异常基准，再进行时间拼接。",
            "contribution": "该处理使不同来源序列能够进入同一监督学习任务。",
            "evidence": "拼接后的连续标签被用于模型训练和封存时段评价。",
        }
        data["innovation_points"].append(second)
        _, note, _ = self.generate(data)
        self.assertIn("论文自身创新点", note)
        self.assertNotIn("对 GRACE TWSA 数据重建的启发", note)
        for point in data["innovation_points"]:
            for field in ("title", "design", "contribution", "evidence"):
                self.assertIn(point[field], note)
        self.assertIn("创新设计", note)
        self.assertIn("具体作用", note)
        self.assertIn("论文证据", note)
        self.assertNotIn("研究方向", note)
        self.assertNotIn("综合评分", note)
        self.assertNotIn("```python", note)

    def test_tags_without_evidence_never_create_components(self) -> None:
        # 标签可以参与索引，却不能生成文中没有提供的技术知识。
        data = valid_analysis()
        data["tags"]["model_names"] = ["Transformer", "LSTM", "CNN"]
        data["tags"]["features"] = ["物理约束", "分区"]
        data["innovation_points"] = []
        _, note, _ = self.generate(data)
        body = note.split("## 全文总结", 1)[-1]
        for invented in ("时序编码器", "空间特征提取器", "物理约束损失/正则化", "可迁移组件识别"):
            self.assertNotIn(invented, body)
        self.assertIn("论文依据未提供", note)
        self.assertIn("status: draft", note)

    def test_one_supported_innovation_point_is_enough(self) -> None:
        # 不按模板强制凑够多条创新。
        data = valid_analysis()
        paper_dir, note, _ = self.generate(data)
        self.assertIn("status: ready", note)
        self.assertEqual(note.count(data["innovation_points"][0]["title"]), 1)
        self.assertNotIn("组件2", note)
        self.assertTrue((paper_dir / "Reference uncertainty in water storage reconstruction.pdf").is_file())

    def test_explicit_not_applicable_keeps_reason_and_can_archive(self) -> None:
        # 有依据的不适用不能被强制填成通用预处理或损失函数。
        data = valid_analysis()
        data["innovation_points"] = []
        data["innovation_status"] = "not_applicable"
        data["innovation_note"] = "论文复用了已有电子电路，没有提出或验证可辨认的新设计。"
        data["reading"]["method"] = data["reading"]["method"].replace("[本文创新] ", "")
        paper_dir, note, _ = self.generate(data)
        self.assertIn(data["innovation_note"], note)
        self.assertIn("status: ready", note)
        self.assertTrue((paper_dir / "Reference uncertainty in water storage reconstruction.pdf").exists())

    def test_method_is_written_once_without_repeated_old_chapters(self) -> None:
        # 重复拼接方法模板会重复主要方法或留下旧章节。
        _, note, _ = self.generate(valid_analysis())
        self.assertEqual(note.count("唯一主方法标记"), 1)
        self.assertIn("方法与技术路线", note)
        self.assertIn("实验证据与结果", note)
        self.assertIn("论文不足、适用边界与复现条件", note)
        for obsolete in ("技术模型详解与局限", "批判与总结", "个人笔记", "技术流程通俗版"):
            self.assertNotIn(obsolete, note)

    def test_frontmatter_date_falls_back_to_publication_year_without_reading_log(self) -> None:
        # 不知道月日时至少写已有年份，但不能用当天日期或伪造月日。
        _, note, _ = self.generate(valid_analysis())
        self.assertIn("publication_date: null", note)
        self.assertIn('date: "2020"', note)
        self.assertNotIn("\ndate: null", note)
        self.assertNotIn("reading_date:", note)
        self.assertNotIn("阅读日期", note)
        self.assertNotIn("未知；不以收稿日或修回日代替", note)

    def test_frontmatter_date_preserves_verified_month_precision(self) -> None:
        data = valid_analysis()
        data["metadata"]["publication_date"] = "2026-04"
        _, note, _ = self.generate(data)
        self.assertIn('date: "2026-04"', note)
        self.assertIn('publication_date: "2026-04"', note)

    def test_publication_date_extraction_does_not_invent_month_or_day(self) -> None:
        self.assertEqual(_extract_publication_date({"published": "2026年4月"}, ""), "2026-04")
        self.assertEqual(_extract_publication_date({"year": "2026"}, ""), "2026")

    def test_note_has_opening_summary_external_logic_and_silent_wikilink_overview(self) -> None:
        paper_dir, note, _ = self.generate(valid_analysis())
        logic = (paper_dir / "行文逻辑.md").read_text(encoding="utf-8")
        self.assertIn("## 核心信息", note)
        self.assertIn("## 全文总结", note)
        self.assertIn("## 论文结构与行文逻辑", note)
        self.assertIn(valid_analysis()["reading"]["summary"], note)
        self.assertIn(valid_analysis()["reading"]["one_sentence_summary"], note)
        self.assertLess(note.index("**一句话总结**"), note.index("## 🔗 双链总览"))
        self.assertGreater(note.index("**一句话总结**"), note.index("---", 4))
        self.assertLess(note.index("# Reference uncertainty in water storage reconstruction"), note.index("**一句话总结**"))
        self.assertIn("[摘要到结论的连续行文分析](行文逻辑.md)", note)
        self.assertIn("[整套图表叙事与逐图设计证据](图表叙事.md)", note)
        self.assertNotIn(valid_analysis()["reading"]["argument_flow"], note)
        self.assertNotIn(valid_analysis()["reading"]["figure_narrative"], note)
        self.assertIn(valid_analysis()["reading"]["argument_flow"], logic)
        figures = (paper_dir / "图表叙事.md").read_text(encoding="utf-8")
        data_title = valid_analysis()["metadata"]["title"]
        self.assertTrue(figures.startswith(f"# 图表叙事：{data_title}\n\n"))
        self.assertEqual(figures, f"# 图表叙事：{data_title}\n\n" + valid_analysis()["reading"]["figure_narrative"])
        self.assertIn("行文逻辑 8.0/10", logic)
        self.assertIn("综合质量 6.4/10", logic)
        self.assertNotIn("行文逻辑 8.0/10", figures)
        self.assertNotIn("综合质量 6.4/10", figures)
        for heading in ("摘要到结论的连续行文分析", "引言与数据", "方法与结果"):
            self.assertIn(heading, logic)
        self.assertNotIn("论证主线与章节转折", logic)
        self.assertNotIn("## 核心信息与阅读结论", note)
        self.assertNotIn("本篇笔记的全部 Obsidian 双链集中于此", note)
        self.assertNotIn("## 大白话理解", note)
        self.assertNotIn(valid_analysis()["reading"]["plain_language"], note)

    def test_missing_figure_narrative_saves_draft_without_side_effects(self):
        data = valid_analysis()
        del data["reading"]["figure_narrative"]
        paper_dir, note, messages = self.generate(data)
        self.assertIn("status: draft", note)
        self.assertFalse((paper_dir / "Reference uncertainty in water storage reconstruction.pdf").exists())
        self.assertFalse(self.summary_json.exists())
        self.assertFalse(self.summary_csv.exists())
        self.assertIn("[草稿]", messages)
        self.assertIn("图表叙事", note)

    def test_figure_narrative_file_covers_main_appendix_and_supplementary_figures(self):
        from test_quality_review import figure_images, synthetic_figure_analysis

        data = synthetic_figure_analysis(("1", "A1", "S1"))
        paper_dir, note, messages = self.generate(data, images=figure_images(data))
        self.assertIn("status: ready", note)
        figures = (paper_dir / "图表叙事.md").read_text(encoding="utf-8")
        self.assertEqual(figures, f"# 图表叙事：{data['metadata']['title']}\n\n" + data["reading"]["figure_narrative"])
        self.assertIn("### 图1｜", figures)
        self.assertIn("### 图A1｜", figures)
        self.assertIn("### 图S1｜", figures)
        self.assertNotIn(data["reading"]["figure_narrative"], note)
        self.assertIn("成稿结构与证据字段检查通过", messages)

    def test_public_resources_precede_the_full_summary(self) -> None:
        _, note, _ = self.generate(valid_analysis())
        self.assertLess(note.index("## 公开资源与补充材料定位"), note.index("## 全文总结"))
        self.assertLess(note.index("## 全文总结"), note.index("## 论文结构与行文逻辑"))

    def test_results_limitations_and_public_resources_have_separate_sections(self) -> None:
        data = valid_analysis()
        _, note, _ = self.generate(data)
        result_start = note.index("## 实验证据与结果")
        limitation_start = note.index("## 论文不足、适用边界与复现条件")
        resource_start = note.index("## 公开资源与补充材料定位")
        summary_start = note.index("## 全文总结")
        result_body = note[result_start:limitation_start]
        limitation_body = note[limitation_start:]
        resource_body = note[resource_start:summary_start]
        method_body = note[note.index("## 方法与技术路线"):result_start]
        self.assertIn(data["reading"]["experiments"], result_body)
        self.assertNotIn(data["reading"]["limitations"], result_body)
        self.assertIn(data["reading"]["limitations"], limitation_body)
        self.assertIn("上游数据产品", resource_body)
        self.assertIn("上游代码", resource_body)
        self.assertNotIn("example.org/upstream", method_body)

    def test_reproduction_followups_stay_in_section_eight(self) -> None:
        data = valid_analysis()
        data["reading"]["next_steps"] = "核实长期预测滚动方式，并复算测试期指标。"
        _, note, _ = self.generate(data)
        limitation_start = note.index("## 论文不足、适用边界与复现条件")
        innovation_start = note.index("## 论文自身创新点")
        limitation_body = note[limitation_start:innovation_start]
        self.assertIn(data["reading"]["next_steps"], limitation_body)
        self.assertNotIn("## 关键文献与下一步", note)

    def test_wikilinks_stay_in_the_opening_overview(self) -> None:
        # 成稿中的双链不能绕过 Claude 原有的开头集中规则。
        data = valid_analysis()
        data["reading"]["method"] += "\n关联 [[异常基准|异常零点]] 和 [[参考误差]]。"
        data["innovation_points"][0]["contribution"] += " 参考 [[闭合评价]]。"
        _, note, _ = self.generate(data)
        self.assertIn("## 核心信息", note)
        overview, body = note.split("## 核心信息", 1)
        self.assertIn("[[随机森林]]", overview)
        self.assertNotIn("[[", body)
        self.assertIn("异常零点", body)
        self.assertIn("参考误差", body)

    def test_reconstruction_index_does_not_assume_historical_backcasting(self) -> None:
        data = valid_analysis()
        data["tags"]["task_type"] = "重建"
        _, note, _ = self.generate(data)
        self.assertIn("[[GRACE TWSA 重建]]", note)
        self.assertNotIn("[[TWSA 历史回推]]", note)

    def test_failed_review_saves_draft_without_archive_summary_or_workflow(self) -> None:
        # 任何必要阅读内容缺失都必须在归档和汇总之前把关。
        data = valid_analysis()
        data["reading"].pop("experiments")
        data["export_workflow"] = True
        paper_dir, note, messages = self.generate(data, temp_backup=True)
        self.assertIn("status: draft", note)
        self.assertIn("待精读", note)
        self.assertFalse(list(paper_dir.glob("*.pdf")))
        self.assertFalse(self.summary_json.exists())
        self.assertFalse(self.summary_csv.exists())
        self.assertFalse(self.backup.exists())
        self.assertFalse((paper_dir / "技术路线.md").exists())
        self.assertFalse((paper_dir / "workflow.mmd").exists())
        self.assertNotIn("[完成]", messages)
        self.assertTrue(self.source.exists())

    def test_default_does_not_export_workflow_or_empty_images(self) -> None:
        # 无明确导出开关或无图时不应产生冗余文档和空目录。
        paper_dir, _, _ = self.generate(valid_analysis())
        self.assertFalse((paper_dir / "技术路线.md").exists())
        self.assertFalse((paper_dir / "workflow.mmd").exists())
        self.assertFalse((paper_dir / "images").exists())

    def test_explicit_workflow_exports_complete_method_not_a_template(self) -> None:
        # 显式导出应保留精读的完整方法，而不是截断原文和填空模板。
        data = valid_analysis()
        data["reading"]["method"] += "\n" + "这是一段解释基准定义的完整补充。" * 130 + "\n完整路线终点。"
        data["export_workflow"] = True
        paper_dir, _, _ = self.generate(data)
        workflow = (paper_dir / "技术路线.md").read_text(encoding="utf-8")
        self.assertIn("完整路线终点。", workflow)
        self.assertIn("唯一主方法标记", workflow)
        self.assertNotIn("待补充", workflow)
        self.assertNotIn("未经精读的原始方法段落", workflow)

    def test_valid_note_copies_source_and_writes_real_summary(self) -> None:
        # 通过审查后仍须保持复制输入 PDF 和汇总指向实际成稿的行为。
        original = self.source.read_bytes()
        paper_dir, note, _ = self.generate(valid_analysis())
        archive = paper_dir / "Reference uncertainty in water storage reconstruction.pdf"
        self.assertIn("status: ready", note)
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual(self.source.read_bytes(), original)
        record = json.loads(self.summary_json.read_text(encoding="utf-8"))[0]
        self.assertEqual(record["标题"], "Reference uncertainty in water storage reconstruction")
        self.assertEqual(record["PDF路径"], str(archive.relative_to(self.output)))
        self.assertEqual(record["笔记路径"], f"{paper_dir.name}/{paper_dir.name}.md")
        self.assertTrue(self.summary_csv.is_file())

    def test_only_selected_images_are_rendered(self) -> None:
        # 图表展示不得扩充未由调用方选择的图片。
        data = valid_analysis()
        data["images"] = [{"filename": "unselected.png", "section": "method", "page": 8}]
        _, note, _ = self.generate(data, images=[{"filename": "特征处理流程示意图.png", "section": "method", "page": 4}])
        self.assertIn("images/特征处理流程示意图.png", note)
        self.assertNotIn("unselected.png", note)

    def test_generic_chart_filename_cannot_pass_as_a_finished_note(self) -> None:
        # data_001 一类名字不能说明实验目的和图表类型。
        _, note, _ = self.generate(
            valid_analysis(),
            images=[{"filename": "data_001.jpeg", "section": "experiments", "page": 9}],
        )
        self.assertIn("status: draft", note)
        self.assertIn("图表文件名", note)

    def test_custom_output_keeps_summary_with_its_note(self) -> None:
        # --output 必须隔离成稿及其汇总，不能仍写入默认输出目录。
        custom_output = self.root / "custom-output"
        paper_dir, note, _ = self.generate(valid_analysis(), output_dir=str(custom_output))
        self.assertIn("status: ready", note)
        custom_summary = custom_output / "论文汇总.json"
        self.assertTrue(custom_summary.exists())
        self.assertFalse(self.summary_json.exists())
        record = json.loads(custom_summary.read_text(encoding="utf-8"))[0]
        self.assertEqual(record["笔记路径"], f"{paper_dir.name}/{paper_dir.name}.md")
        self.assertEqual(record["PDF路径"], str(Path(paper_dir.name) / "Reference uncertainty in water storage reconstruction.pdf"))
        self.assertFalse((paper_dir / "PDF_归档失败.txt").exists())

    def test_temp_backup_does_not_delete_preexisting_user_files(self) -> None:
        # 备份功能不得按可疑名字删除用户目录已有 PDF。
        self.backup.mkdir()
        user_file = self.backup / "CUsersExampleDesktop manuscript.pdf"
        user_file.write_bytes(b"user original")
        self.generate(valid_analysis(), temp_backup=True)
        self.assertTrue(user_file.exists(), "备份不得删除用户已有 PDF")
        self.assertEqual(user_file.read_bytes(), b"user original")

    def test_legacy_build_call_does_not_claim_raw_sections_are_deep_reading(self) -> None:
        # 兼容旧调用仅给提取资料时，不能生成完整精读结论或冒称摘要翻译。
        note = generator._build_markdown(
            "Legacy title", [], "", "", "", "English raw abstract", "", "", "",
            {"method": {"text": "RAW_METHOD_ONLY"}}, [], [],
        )
        self.assertIn("待精读", note)
        self.assertNotIn("RAW_METHOD_ONLY", note)
        self.assertNotIn("原文摘要翻译", note)
        self.assertNotIn("时序编码器", note)

    def test_generator_cli_returns_failure_for_a_draft(self) -> None:
        # 独立 CLI 质量未通过时不能用成功退出码掩盖草稿状态。
        data = valid_analysis()
        data["reading"].pop("method")
        input_json = self.root / "analysis.json"
        input_json.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(Path(generator.__file__)),
             "--input", str(input_json), "--output", str(self.root / "cli-output"),
             "--pdf", str(self.source)],
            capture_output=True, encoding="utf-8", check=False,
        )
        self.assertEqual(completed.returncode, 1, completed.stdout + completed.stderr)
        self.assertIn("草稿", completed.stdout)
        self.assertNotIn("[完成]", completed.stdout)
        self.assertFalse((self.root / "cli-output" / "论文汇总.json").exists())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)

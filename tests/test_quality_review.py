"""检验成稿与提取资料的边界，以及有来源的重建知识。"""
from __future__ import annotations

import copy
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from assessment_examples import VALID_ASSESSMENT

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from review_analysis import review_analysis, review_markdown_only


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


def complete_analysis():
    return {
        "metadata": {"title": "闭合验证研究", "year": "2020", "abstract": "资料" * 300},
        "sections": {key: {"text": "原文资料" * 300} for key in ("introduction", "method", "results")},
        "figure_inventory": [],
        "reading": {
            "one_sentence_summary": "用双参考闭合实验比较同一重建流程的测试误差，结果表明参考产品选择会影响误差结论。",
            "summary": "### 任务类型\n**重建。** 本文检验闭合实验中的参考误差。方法把细网格模拟聚合为粗网格，再重建并与留存细网格比较。"
                       "结果显示指定参考下误差下降。",
            "argument_flow": VALID_ASSESSMENT + "\n\n" + "## 摘要到结论的连续行文分析\n"
                             "### 引言与方法\n引言提出参考误差问题，方法构建闭合实验，表1说明实验设置。\n\n"
                             "### 结果与讨论\n结果报告同源误差，表2与误差统计合并解释不同参考的影响；"
                             "讨论随后限定结论适用的参考系统。",
            "figure_narrative": NO_FIGURE_NARRATIVE,
            "method": "### 技术路线总览\n\n"
                      "#### 1. 数据获取\n"
                      "**输入**：细网格模拟序列与参考产品。\n"
                      "**处理**：读取原文指定的月度数据并核对时间范围。\n"
                      "**输出**：带统一时间键的原始序列。\n"
                      "**目的**：为闭合重建和独立比较提供数据起点。\n\n"
                      "#### 2. 预处理与样本组织\n"
                      "**输入**：原始月度序列。\n"
                      "**处理**：按日期和坐标配对，再按原文规则划分样本。\n"
                      "**输出**：对齐后的训练输入和留存参考。\n"
                      "**目的**：保证比较使用相同时空对象。\n\n"
                      "#### 3. [本文创新] 双参考闭合比较\n"
                      "**输入**：对齐后的训练输入和留存参考。\n"
                      "**处理**：聚合为粗网格后重建，再分别与两套留存参考逐月比较。\n"
                      "**输出**：两套参考对应的重建序列。\n"
                      "**目的**：把参考选择对评价的影响纳入同一流程。\n\n"
                      "#### 4. 输出与误差计算\n"
                      "**输入**：重建序列和留存参考。\n"
                      "**处理**：逐月计算误差并汇总测试期指标。\n"
                      "**输出**：重建结果和误差指标。\n"
                      "**目的**：形成可由实验章检验的结果。\n\n"
                      "### 技术路线评价\n"
                      "路线的数据衔接与样本组织围绕参考选择这一问题展开；双参考比较是创新在流程中的具体落点，"
                      "而非给成熟组件更换名称。原文第4页§3给出实现，表2提供比较证据；其证据边界是结论只适用于所比较的参考体系。\n\n"
                      "### 关键设置与公式\n"
                      "误差按逐月序列计算，具体口径见第3页。",
            "experiments": "表2显示测试期同源闭合实验误差下降，并报告了目标、参考和误差单位。",
            "limitations": "### 实验设计硬伤\n测试参考并非独立观测。\n\n"
                           "### 前提假设\n结论以训练关系在目标时期继续适用为前提。\n\n"
                           "### 论文未详细说明\n样本边界和标准化区间未完整披露。\n\n"
                           "### 图表瑕疵\n图表与正文的误差统计口径不一致。",
            "public_resources": "### 本文自身\n- [论文入口](https://doi.org/10.0000/closure)\n"
                                "- 代码与补充材料：未找到可核实入口。\n\n"
                                "### 数据与上游成果\n- 数据入口：原文未提供公开网址。",
        },
        "innovation_points": [{
            "title": "双参考闭合评价",
            "design": "论文在同一闭合流程中并列使用两套参考产品评价重建结果。",
            "contribution": "该设计直接检验参考选择对精度结论的影响。",
            "evidence": "两套参考产品对应的测试误差不同。",
        }],
    }


def complete_markdown(data):
    reading = data["reading"]
    point = data["innovation_points"][0] if data["innovation_points"] else None
    innovation = (
        f"### {point['title']}\n\n"
        f"**创新设计**：{point['design']}\n\n"
        f"**具体作用**：{point['contribution']}\n\n"
        f"**论文证据**：{point['evidence']}"
        if point else data.get("innovation_note", "")
    )
    return (
        "---\ntitle: 闭合验证研究\ndate: \"2020\"\nstatus: ready\n---\n\n"
        f"**一句话总结**：{reading['one_sentence_summary']}\n\n"
        "## 核心信息\n\n- **作者**：A. Reader\n\n"
        f"## 公开资源与补充材料定位\n\n{reading['public_resources']}\n\n"
        f"## 全文总结\n\n{reading['summary']}\n\n"
        "## 论文结构与行文逻辑\n\n[逐句、逐图与逐章节讲解](行文逻辑.md)\n\n"
        "[整套图表叙事与逐图设计证据](图表叙事.md)\n\n"
        f"## 方法与技术路线\n\n{reading['method']}\n\n"
        f"## 实验证据与结果\n\n{reading['experiments']}\n\n"
        f"## 论文不足、适用边界与复现条件\n\n{reading['limitations']}\n\n"
        f"## 论文自身创新点\n\n{innovation}\n"
    )


class QualityReviewTests(unittest.TestCase):
    def test_long_raw_extraction_is_not_a_finished_reading(self):
        data = complete_analysis()
        del data["reading"]
        del data["innovation_points"]
        result = review_analysis(data, "原文资料" * 2000)
        self.assertFalse(result["pass"])
        self.assertTrue(result["issues"])

    def test_one_evidence_based_validation_lesson_can_pass(self):
        data = complete_analysis()
        data["metadata"]["abstract"] = "短摘要"
        data["sections"] = {}
        self.assertTrue(review_analysis(data, complete_markdown(data))["pass"])

    def test_missing_basis_is_rejected_even_when_source_text_is_long(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        data["innovation_points"][0]["design"] = ""
        self.assertFalse(review_analysis(data, markdown)["pass"])

    def test_all_innovation_fields_are_required(self):
        original = complete_analysis()
        markdown = complete_markdown(original)
        for field in ("design", "contribution", "evidence"):
            with self.subTest(field=field):
                data = copy.deepcopy(original)
                del data["innovation_points"][0][field]
                self.assertFalse(review_analysis(data, markdown)["pass"])

    def test_explicit_not_applicable_is_allowed_but_silent_empty_is_not(self):
        data = complete_analysis()
        data["innovation_points"] = []
        data["innovation_status"] = "not_applicable"
        data["innovation_note"] = "论文仅复用现有闭合实验，没有提出可辨认的新设计。"
        data["reading"]["method"] = data["reading"]["method"].replace("[本文创新] ", "")
        markdown = complete_markdown(data)
        self.assertTrue(review_analysis(data, markdown)["pass"])
        del data["innovation_status"]
        self.assertFalse(review_analysis(data, markdown)["pass"])

    def test_empty_markdown_sections_cannot_pass_by_heading_only(self):
        markdown = "\n\n".join("## " + x for x in (
            "方法与技术路线", "实验证据", "论文自身创新点"))
        self.assertFalse(review_markdown_only(markdown)["pass"])

    def test_unfilled_template_and_draft_cannot_pass(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        for invalid in (markdown + "\n[待补充：参考数据]\n", markdown.replace("status: ready", "status: draft")):
            with self.subTest(markdown=invalid[-80:]):
                self.assertFalse(review_analysis(data, invalid)["pass"])

    def test_reading_log_wikilink_meta_text_and_old_summary_heading_are_rejected(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        invalid_variants = (
            markdown.replace("status: ready", 'status: ready\nreading_date: "2026-10-16"'),
            markdown.replace("## 核心信息", "## 🔗 双链总览\n\n"
                             "> 本篇笔记的全部 Obsidian 双链集中于此，正文一律使用纯文本不写双链；"
                             "修改双链只需改本节。\n\n## 核心信息"),
            markdown.replace("## 核心信息", "## 核心信息与阅读结论"),
            markdown + "\n\n## 一句话判断\n\n模型有效，但仍有不足。\n",
        )
        for invalid in invalid_variants:
            with self.subTest(invalid=invalid[:120]):
                self.assertFalse(review_analysis(data, invalid)["pass"])

    def test_result_section_cannot_contain_missing_design_or_reproduction_items(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        invalid = markdown.replace(
            data["reading"]["experiments"],
            data["reading"]["experiments"]
            + "\n\n论文未说明长期延长算法，且缺少基线、消融和复现代码。",
        )
        self.assertFalse(review_analysis(data, invalid)["pass"])

        data["reading"]["limitations"] += "论文未说明长期延长算法，且缺少基线、消融和复现代码。"
        moved = complete_markdown(data)
        self.assertTrue(review_analysis(data, moved)["pass"])

    def test_paper_limitations_and_assumptions_must_be_in_section_eight(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        misplaced = (
            ("全文总结", "### 论文的主要不足\n\n论文未提供统一数据条件下的消融实验。"),
            ("论文结构与行文逻辑", "只有历史响应关系继续成立，未来结果才适用。"),
            ("方法与技术路线", "正文没有说明长期滚动预测怎样延伸。"),
            ("实验证据与结果", "这些测试数值不能代表未来期预测精度。"),
        )
        for section, text in misplaced:
            with self.subTest(section=section):
                invalid = markdown.replace(f"## {section}\n\n", f"## {section}\n\n{text}\n\n", 1)
                result = review_markdown_only(invalid)
                self.assertFalse(result["pass"])
                self.assertTrue(any("第 8 章" in issue for issue in result["issues"]))

        moved = markdown.replace(
            data["reading"]["limitations"],
            data["reading"]["limitations"] + "\n\n" + "\n\n".join(text for _, text in misplaced),
        )
        self.assertTrue(review_markdown_only(moved)["pass"])

    def test_date_resource_order_and_removed_plain_language_heading_are_enforced(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        resource_block = f"## 公开资源与补充材料定位\n\n{data['reading']['public_resources']}\n\n"
        summary_block = f"## 全文总结\n\n{data['reading']['summary']}\n\n"
        wrong_order = markdown.replace(resource_block, "__RESOURCE_BLOCK__", 1)
        wrong_order = wrong_order.replace(summary_block, resource_block, 1)
        wrong_order = wrong_order.replace("__RESOURCE_BLOCK__", summary_block, 1)
        invalid_variants = (
            markdown.replace('date: "2020"', "date: null"),
            wrong_order,
            markdown.replace("## 方法与技术路线", "## 大白话理解\n\n旧章节。\n\n## 方法与技术路线"),
        )
        for invalid in invalid_variants:
            with self.subTest(invalid=invalid[:160]):
                self.assertFalse(review_markdown_only(invalid)["pass"])

    def test_limitation_section_requires_four_distinct_categories(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        for heading in ("实验设计硬伤", "前提假设", "论文未详细说明", "图表瑕疵"):
            with self.subTest(heading=heading):
                invalid = markdown.replace(f"### {heading}", f"### 其他问题：{heading}", 1)
                result = review_markdown_only(invalid)
                self.assertFalse(result["pass"])
                self.assertTrue(any(heading in issue for issue in result["issues"]))

    def test_vague_value_chain_language_is_rejected(self):
        data = complete_analysis()
        variants = (
            "这项工作的价值在于把有限的卫星记录、气候情景和深度模型串成一条完整应用链。",
            "本文构建了完整的技术框架，为长期水储量研究提供支撑。",
        )
        for vague_summary in variants:
            with self.subTest(vague_summary=vague_summary):
                markdown = complete_markdown(data).replace(data["reading"]["summary"], vague_summary)
                result = review_markdown_only(markdown)
                self.assertFalse(result["pass"])
                self.assertTrue(any("抽象评价" in issue for issue in result["issues"]))

    def test_duplicate_innovations_cannot_be_used_to_pad_content(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        data["innovation_points"].append(copy.deepcopy(data["innovation_points"][0]))
        self.assertFalse(review_analysis(data, markdown)["pass"])

    def test_removed_reconstruction_inspiration_heading_is_rejected(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        invalid = markdown + "\n## 对 GRACE TWSA 数据重建的启发\n\n旧内容。\n"
        result = review_markdown_only(invalid)
        self.assertFalse(result["pass"])

    def test_chart_filename_requires_purpose_and_chart_type(self):
        data = complete_analysis()
        markdown = complete_markdown(data).replace(
            "## 论文自身创新点",
            "![图](images/data_001.jpeg)\n\n## 论文自身创新点",
            1,
        )
        result = review_markdown_only(markdown)
        self.assertFalse(result["pass"])
        self.assertTrue(any("图表文件名" in issue for issue in result["issues"]))

    def test_all_numbered_figures_mentioned_in_note_must_be_embedded(self):
        data = complete_analysis()
        data["reading"]["method"] += "\n方法与模型结构见图1和图2。"
        data["reading"]["experiments"] = "实验结果见图3—5。"
        markdown = complete_markdown(data).replace(
            "## 实验证据与结果",
            "![模型结构](images/图01_模型结构示意图.png)\n\n"
            "![主要结果](images/图04_重建结果折线图.png)\n\n"
            "## 实验证据与结果",
            1,
        )

        result = review_markdown_only(markdown)

        self.assertFalse(result["pass"])
        self.assertTrue(
            any("缺少原文编号图" in issue and "2、3、5" in issue for issue in result["issues"])
        )

    def test_figure_number_only_filename_is_allowed_as_fallback(self):
        data = complete_analysis()
        data["reading"]["method"] += "\n方法与模型结构见图1。"
        markdown = complete_markdown(data).replace(
            "## 实验证据与结果",
            "![图1](images/图1.png)\n\n## 实验证据与结果",
            1,
        )

        result = review_markdown_only(markdown)

        self.assertTrue(result["pass"], result["issues"])

    def test_figure_inventory_must_be_fully_embedded_even_if_prose_omits_numbers(self):
        data = complete_analysis()
        data["figure_inventory"] = [
            {"number": number, "caption": f"图{number}图注", "page": number + 2}
            for number in range(1, 6)
        ]
        markdown = complete_markdown(data).replace(
            "## 实验证据与结果",
            "![模型结构](images/图01_模型结构示意图.png)\n\n"
            "![主要结果](images/图04_重建结果折线图.png)\n\n"
            "## 实验证据与结果",
            1,
        )

        result = review_analysis(data, markdown)

        self.assertFalse(result["pass"])
        self.assertTrue(
            any("图件清单尚未全部嵌入" in issue and "2、3、5" in issue for issue in result["issues"])
        )

    def test_absent_markdown_does_not_certify_final_output(self):
        self.assertFalse(review_analysis(complete_analysis())["pass"])

    def test_logic_document_uses_continuous_reading_form(self):
        data = complete_analysis()
        result = review_analysis(data, complete_markdown(data))
        self.assertTrue(result["pass"])
        self.assertIn("摘要到结论的连续行文分析", data["reading"]["argument_flow"])

    def test_bucketed_logic_layout_is_rejected(self):
        data = complete_analysis()
        data["reading"]["argument_flow"] = (
            "## 论证主线与章节转折\n引言提出问题。\n\n"
            "## 图文证据单元\n图1给出证据。\n\n"
            "## 关键位置细读\n方法给出实验。"
        )
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("连续行文" in issue for issue in result["issues"]))

    def test_formulaic_converted_logic_rows_are_rejected(self):
        data = complete_analysis()
        data["reading"]["argument_flow"] = (
            "## 摘要到结论的连续行文分析\n\n"
            "**摘要** 给出任务和模型。在行文上，先交代方法。\n\n"
            "**§I** 给出研究区。在行文上，确定研究空间。 [图1](images/图01_研究区地图.png)\n\n"
            "**§II** 给出模型。在行文上，说明模型结构。\n\n"
            "**§III** 给出结果。在行文上，报告精度。"
        )
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("模板" in issue or "目录" in issue for issue in result["issues"]))

    def test_component_only_method_is_rejected(self):
        data = complete_analysis()
        data["reading"]["method"] = (
            "模型使用编码器、注意力和前馈网络，输出预测值（第3页）。"
        )
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("技术路线总览" in issue for issue in result["issues"]))

    def test_route_steps_require_four_fields_and_data_first_order(self):
        original = complete_analysis()
        variants = (
            original["reading"]["method"].replace("**目的**：为闭合重建和独立比较提供数据起点。", ""),
            original["reading"]["method"].replace("#### 2. 预处理与样本组织", "#### 4. 预处理与样本组织"),
            original["reading"]["method"].replace("#### 1. 数据获取", "#### 1. 编码器"),
        )
        for method in variants:
            with self.subTest(method=method[:100]):
                data = copy.deepcopy(original)
                data["reading"]["method"] = method
                result = review_analysis(data, complete_markdown(data))
                self.assertFalse(result["pass"])
                self.assertTrue(any("路线" in issue for issue in result["issues"]))

    def test_route_evaluation_must_immediately_follow_and_assess_the_route(self):
        original = complete_analysis()
        separated = original["reading"]["method"].replace(
            "### 技术路线评价", "### 关键公式先行\n\n公式细节。\n\n### 技术路线评价"
        )
        empty_evaluation = original["reading"]["method"].replace(
            "路线的数据衔接与样本组织围绕参考选择这一问题展开；双参考比较是创新在流程中的具体落点，"
            "而非给成熟组件更换名称。原文第4页§3给出实现，表2提供比较证据；其证据边界是结论只适用于所比较的参考体系。",
            "路线合理。",
        )
        for method in (separated, empty_evaluation):
            with self.subTest(method=method[-220:]):
                data = copy.deepcopy(original)
                data["reading"]["method"] = method
                result = review_analysis(data, complete_markdown(data))
                self.assertFalse(result["pass"])
                self.assertTrue(any("评价" in issue for issue in result["issues"]))

    def test_route_innovation_marker_must_match_evidence_based_innovations(self):
        data = complete_analysis()
        data["reading"]["method"] = data["reading"]["method"].replace("[本文创新] ", "")
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("创新" in issue for issue in result["issues"]))

        data = complete_analysis()
        data["innovation_points"] = []
        data["innovation_status"] = "not_applicable"
        data["innovation_note"] = "论文仅复用现有闭合实验，没有提出可辨认的新设计。"
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("创新" in issue for issue in result["issues"]))

    def test_poyang_style_data_led_training_route_is_supported(self):
        data = complete_analysis()
        data["reading"]["method"] = (
            "### 技术路线总览\n\n"
            "#### 1. 数据获取\n"
            "**输入**：历史TWSA及CMIP6双情景气候数据。\n"
            "**处理**：取得原文指定的历史与未来情景产品。\n"
            "**输出**：历史监督序列和双情景驱动序列。\n"
            "**目的**：同时支撑模型训练和不同排放路径下的未来预测。\n\n"
            "#### 2. 预处理与样本组织\n"
            "**输入**：历史监督序列和双情景驱动序列。\n"
            "**处理**：统一时间、空间与样本窗口。\n"
            "**输出**：可供网络读取的样本张量。\n"
            "**目的**：使不同来源的数据按同一预测任务对齐。\n\n"
            "#### 3. [本文创新] 特征投影与可学习权重\n"
            "**输入**：样本张量中的各类驱动变量。\n"
            "**处理**：先线性映射，再按数据类别乘可学习权重。\n"
            "**输出**：加权特征表示。\n"
            "**目的**：在统一维度的同时缓解多类驱动之间的共线性。\n\n"
            "#### 4. 嵌入与非传统交叉注意力编码器\n"
            "**输入**：加权特征表示。\n"
            "**处理**：加入时间和位置编码，经过交叉注意力、残差连接、自注意力与前馈网络，并循环六层。\n"
            "**输出**：融合时序关系的编码表示。\n"
            "**目的**：提取跨变量和长时序依赖；创新落在交叉注意力组合，成熟子层只交代连接关系。\n\n"
            "#### 5. 解码与预测输出\n"
            "**输入**：编码表示及解码器所需历史状态。\n"
            "**处理**：由解码器生成未来序列。\n"
            "**输出**：双情景未来TWSA预测。\n"
            "**目的**：把编码表示转换为任务目标。\n\n"
            "#### 6. 损失计算与反向传播\n"
            "**输入**：训练期预测值与监督标签。\n"
            "**处理**：计算损失，梯度下降并反向传播更新网络参数。\n"
            "**输出**：训练后的模型参数。\n"
            "**目的**：使预测逐步逼近训练目标。\n\n"
            "#### 7. 干旱指标后处理\n"
            "**输入**：训练后模型产生的双情景TWSA预测。\n"
            "**处理**：按原文定义计算干旱指标并分类统计。\n"
            "**输出**：未来干旱风险结果。\n"
            "**目的**：将水储量预测转换为应用层证据。\n\n"
            "### 技术路线评价\n"
            "路线的衔接从双情景数据一直闭合到训练与干旱应用；可学习权重和交叉注意力组合是创新的具体位置。"
            "原文第4页§3与模型结构图支撑实现，但组件独立贡献仍须由消融证据判断；评价边界不扩展到未展示的任务。"
        )
        data["innovation_points"] = [{
            "title": "可学习权重与交叉注意力组合",
            "design": "论文在特征投影后加入类别权重，并改变编码器中的注意力组合。",
            "contribution": "该设计面向多驱动共线性和跨变量时序依赖。",
            "evidence": "原文结构图和模型公式给出实现位置。",
        }]
        result = review_analysis(data, complete_markdown(data))
        self.assertTrue(result["pass"], result["issues"])


def figure_filename(label, index):
    prefix = f"{int(label):02d}" if label.isdigit() else label
    chart = "闭合实验流程图" if index == 0 else "参考误差折线图"
    return f"图{prefix}_{chart}.png"


def synthetic_figure_narrative(labels=("1", "2")):
    narrative = ["## 整套图表叙事链", ""]
    designs = ["## 逐图设计证据", ""]
    for index, label in enumerate(labels):
        page = index + 3
        section = index + 2
        if index == 0:
            title = "闭合实验流程"
            narrative.extend([
                f"### 图{label}｜{title}",
                "**研究主张**：双参考闭合流程能够在同一输入下比较参考选择对评价的影响。",
                "**实际证据**：节点和箭头显示同一重建输出分别连接两套封存参考，不提供精度读数。",
                f"**正文位置**：第{page}页§{section}，紧接样本划分说明。",
                "**安排理由**：先界定比较对象和控制变量，读者才能解释后续误差差异。",
                "**承接前文**：把前一段的两套月度参考和封存月份落实为可执行的数据分支。",
                "**引向后续**：两个比较分支为下一张误差图规定曲线含义和统计口径。",
                "**创新作用**：标出双参考评价在流程中的位置，但不把流程结构当作独立有效性证明。",
                "**证据强度与边界**：这是实现设计的直接证据，不能证明任一模块独立有效。",
                "",
            ])
            designs.extend([
                f"### 图{label}｜{title}",
                "**研究问题**：同一重建结果如何在两套参考下形成可比较的证据。",
                "**数据与统计口径**：两套月度参考产品和同一重建序列，样本为封存月份；原文未公开绘图数组，只记录图中数据语义。",
                "**面板与阅读顺序**：单面板流程图，从左到右阅读共享输入后的两个并行分支。",
                "**图片类型**：方法流程图。",
                "**视觉编码**：蓝色矩形表示数据、橙色菱形表示比较、实线箭头表示流向，无点型或纹理。",
                "**坐标、量纲与单位**：不适用：流程图没有数值坐标或量纲，节点文字说明数据与误差单位。",
                "**标注与参考信息**：箭头标注执行方向，图例区分输入、重建和参考，无统计阈值或参考线。",
                "**主要读数或结构信息**：无数值读数；两个分支共享同一重建输出，分别连接两套封存参考。",
                "**结论与证据边界**：支持流程连接和比较对象，不能证明模块独立贡献。",
                "**可借鉴原则**：读者总结：共享输入后再分支可呈现控制变量，仅适用于确有并行比较的设计。",
                "**论文特定限制**：参考名称、封存月份和节点顺序属于原论文实验，不能直接变成其他论文的图件清单。",
                "",
            ])
        else:
            narrative.extend([
                f"### 图{label}｜双参考误差比较",
                "**研究主张**：参考产品选择会改变同一重建流程的测试误差结论。",
                f"**实际证据**：第{20 + index}月两条误差曲线分别为0.8 mm与1.3 mm，方向与统计表一致。",
                f"**正文位置**：第{page}页§{section}的结果段，位于误差统计表之后。",
                "**安排理由**：流程已经固定比较口径，此处用逐月结果检验参考差异是否实际出现。",
                "**承接前文**：沿用上一图的共享重建输出和两个参考分支，不引入新的实验对象。",
                "**引向后续**：把曲线差异交给讨论章解释适用范围，并收束到参考依赖性。",
                "**创新作用**：直接检验双参考设计所针对的评价问题，而不是证明模型组件有独立增益。",
                "**证据强度与边界**：对封存月份闭合实验是直接结果证据，不能外推为独立观测期精度。",
                "",
            ])
            designs.extend([
                f"### 图{label}｜双参考误差比较",
                "**研究问题**：相同重建序列在不同参考下的逐月误差是否分离。",
                "**数据与统计口径**：封存月份逐月RMSE，两套参考分别计算，不做跨月平滑；原文未公开绘图文件，数值仅从图中读取。",
                "**面板与阅读顺序**：单面板折线图，先比较同月两条曲线，再读全程变化。",
                "**图片类型**：双系列折线图。",
                "**视觉编码**：蓝色实线圆点对应参考甲、橙色虚线方点对应参考乙，颜色与线型双重编码。",
                "**坐标、量纲与单位**：横轴为封存月份序号，纵轴为RMSE（mm），线性坐标且不做变换。",
                "**标注与参考信息**：图例标明参考名称，1.0 mm水平虚线为原文阈值，图注说明测试口径。",
                f"**主要读数或结构信息**：第{20 + index}月参考甲为0.8 mm、参考乙为1.3 mm，阈值线为1.0 mm。",
                "**结论与证据边界**：支持该闭合样本内参考影响误差，不支持其他区域或独立期的同等差异。",
                "**可借鉴原则**：读者总结：颜色、线型和点型冗余编码便于灰度阅读，适合系列较少的误差比较。",
                "**论文特定限制**：月份、阈值、单位和参考名称依赖原论文设置，不能作为通用绘图参数照搬。",
                "",
            ])
        if index == 0 and len(labels) > 1:
            narrative.extend([
                "### 表1｜样本与参考设置",
                f"第{page + 1}页表1在两张图之间核对样本和参考名称；它是关键口径表，不替代任何编号图。",
                "",
            ])
    narrative.extend([
        "### 整体叙事收束",
        "作者由研究对象和数据设置进入双参考方法流程，再由逐月误差结果回到参考选择这一创新主张；没有稳健性图时不补造该环节。",
        "",
    ])
    return "\n".join(narrative + designs).rstrip() + "\n"


def add_synthetic_figures(data, labels=("1", "2")):
    data["figure_inventory"] = [{
        "number": int(label) if label.isdigit() else label,
        "caption": f"图{label}闭合实验证据",
        "page": index + 3,
        "filename": figure_filename(label, index),
    } for index, label in enumerate(labels)]
    data["reading"]["figure_narrative"] = synthetic_figure_narrative(labels)
    data["reading"]["argument_flow"] += (
        "\n\n### 图件证据\n"
        + "；".join(
            f"图{label}在第{index + 3}页§{index + 2}承担{('流程说明' if index == 0 else '结果检验')}"
            for index, label in enumerate(labels)
        )
        + "；这些图依次把方法连接和误差结果带回研究主张。"
    )
    return data


def synthetic_figure_analysis(labels=("1", "2")):
    return add_synthetic_figures(complete_analysis(), labels)


def figure_images(data):
    images = []
    for index, item in enumerate(data["figure_inventory"]):
        images.append({
            "filename": item["filename"],
            "caption": item["caption"],
            "page": item["page"],
            "section": "method" if index == 0 else "experiments",
        })
    return images


def synthetic_figure_markdown(data):
    embedded = "\n\n".join(
        f"![{image['caption']}](images/{image['filename']})"
        for image in figure_images(data)
    )
    return complete_markdown(data).replace(
        "## 实验证据与结果", embedded + "\n\n## 实验证据与结果", 1
    )


class FigureNarrativeReviewTests(unittest.TestCase):
    def test_true_no_figure_paper_has_explicit_alternative_evidence(self):
        data = complete_analysis()
        result = review_analysis(data, complete_markdown(data))
        self.assertTrue(result["pass"], result["issues"])

    def test_missing_figure_narrative_field_is_rejected(self):
        data = complete_analysis()
        del data["reading"]["figure_narrative"]
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("figure_narrative" in issue for issue in result["issues"]))

    def test_figure_narrative_requires_a_real_markdown_link(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        link = "[整套图表叙事与逐图设计证据](图表叙事.md)"
        variants = (
            markdown.replace(link + "\n\n", ""),
            markdown.replace(link, "图表叙事.md"),
            markdown.replace(link, "![图表叙事](图表叙事.md)"),
        )
        for invalid in variants:
            with self.subTest(invalid=invalid[invalid.index("## 论文结构与行文逻辑"):][:180]):
                result = review_analysis(data, invalid)
                self.assertFalse(result["pass"])
                self.assertTrue(any("图表叙事.md" in issue for issue in result["issues"]))

    def test_no_figure_statement_requires_nonempty_fields_and_source_locations(self):
        data = complete_analysis()
        data["reading"]["figure_narrative"] = data["reading"]["figure_narrative"].replace(
            "**替代证据定位**：第6页表2按同一测试月份和误差单位比较两套参考；",
            "**替代证据定位**：",
        )
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("替代证据定位" in issue for issue in result["issues"]))

    def test_no_figure_fields_must_stay_in_their_respective_parts(self):
        data = complete_analysis()
        text = data["reading"]["figure_narrative"]
        chain, design = text.split("## 逐图设计证据", 1)
        data["reading"]["figure_narrative"] = (
            chain + design.strip() + "\n\n## 逐图设计证据\n\n本部分没有填写规定字段。\n"
        )
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("逐图设计证据" in issue for issue in result["issues"]))

    def test_inventory_cannot_omit_figures_mentioned_elsewhere(self):
        data = complete_analysis()
        data["reading"]["argument_flow"] += "\n\n### 补充讨论\n作者另以图7说明正文未交代的比较。"
        result = review_analysis(data, complete_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("清单遗漏" in issue and "7" in issue for issue in result["issues"]))

    def test_every_figure_needs_an_independent_entry_in_both_parts(self):
        original = synthetic_figure_analysis()
        text = original["reading"]["figure_narrative"]
        narrative_start = text.index("### 图2｜", text.index("## 整套图表叙事链"))
        narrative_end = text.index("### 整体叙事收束", narrative_start)
        missing_narrative = text[:narrative_start] + text[narrative_end:]
        design_start = text.index("### 图2｜", text.index("## 逐图设计证据"))
        missing_design = text[:design_start]
        for invalid in (missing_narrative, missing_design):
            with self.subTest(part="叙事链" if invalid is missing_narrative else "逐图设计"):
                data = copy.deepcopy(original)
                data["reading"]["figure_narrative"] = invalid
                result = review_analysis(data, synthetic_figure_markdown(data))
                self.assertFalse(result["pass"])
                self.assertTrue(any("图2" in issue for issue in result["issues"]))

    def test_entry_order_duplicates_and_unexpected_figures_are_rejected(self):
        original = synthetic_figure_analysis()
        text = original["reading"]["figure_narrative"]
        reordered = text.replace("### 图1｜", "### 图X｜", 1).replace(
            "### 图2｜", "### 图1｜", 1
        ).replace("### 图X｜", "### 图2｜", 1)
        duplicated = text.replace("### 图2｜双参考误差比较", "### 图1｜双参考误差比较", 1)
        unexpected = text.replace(
            "### 整体叙事收束", "### 图3｜清单外图件\n\n### 整体叙事收束", 1
        )
        for label, invalid in (("错序", reordered), ("重复", duplicated), ("清单外", unexpected)):
            with self.subTest(case=label):
                data = copy.deepcopy(original)
                data["reading"]["figure_narrative"] = invalid
                result = review_analysis(data, synthetic_figure_markdown(data))
                self.assertFalse(result["pass"])

    def test_subpanel_heading_does_not_replace_a_whole_figure_entry(self):
        data = synthetic_figure_analysis()
        data["reading"]["figure_narrative"] = data["reading"]["figure_narrative"].replace(
            "### 图2｜双参考误差比较", "### 图2a｜双参考误差比较", 1
        )
        result = review_analysis(data, synthetic_figure_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("图2" in issue for issue in result["issues"]))

    def test_entry_fields_are_complete_nonempty_and_anchored(self):
        original = synthetic_figure_analysis()
        text = original["reading"]["figure_narrative"]
        variants = {
            "缺字段": re.sub(r"^\*\*创新作用\*\*：.*\n", "", text, count=1, flags=re.M),
            "空字段": re.sub(r"^\*\*数据与统计口径\*\*：.*$", "**数据与统计口径**：", text, count=1, flags=re.M),
            "无页节": re.sub(r"^\*\*正文位置\*\*：.*$", "**正文位置**：图1。", text, count=1, flags=re.M),
            "占位": re.sub(r"^\*\*视觉编码\*\*：.*$", "**视觉编码**：（待补充）", text, count=1, flags=re.M),
        }
        for label, invalid in variants.items():
            with self.subTest(case=label):
                data = copy.deepcopy(original)
                data["reading"]["figure_narrative"] = invalid
                result = review_analysis(data, synthetic_figure_markdown(data))
                self.assertFalse(result["pass"])

    def test_non_numeric_flowchart_and_interleaved_key_table_are_supported(self):
        data = synthetic_figure_analysis()
        result = review_analysis(data, synthetic_figure_markdown(data))
        self.assertTrue(result["pass"], result["issues"])
        self.assertIn("### 表1｜样本与参考设置", data["reading"]["figure_narrative"])

    def test_overall_chain_is_required_and_assessment_is_not_repeated(self):
        original = synthetic_figure_analysis()
        text = original["reading"]["figure_narrative"]
        without_summary = text[:text.index("### 整体叙事收束")] + text[text.index("## 逐图设计证据"):]
        repeated_assessment = VALID_ASSESSMENT + "\n\n" + text
        for invalid in (without_summary, repeated_assessment):
            with self.subTest(case="缺收束" if invalid is without_summary else "重复评分"):
                data = copy.deepcopy(original)
                data["reading"]["figure_narrative"] = invalid
                result = review_analysis(data, synthetic_figure_markdown(data))
                self.assertFalse(result["pass"])

    def test_overall_chain_must_be_the_last_entry(self):
        data = synthetic_figure_analysis()
        data["reading"]["figure_narrative"] = data["reading"]["figure_narrative"].replace(
            "\n## 逐图设计证据",
            "\n### 表2｜收束后的额外表格\n第7页表2不能放在整体叙事收束之后。\n\n## 逐图设计证据",
            1,
        )
        result = review_analysis(data, synthetic_figure_markdown(data))
        self.assertFalse(result["pass"])
        self.assertTrue(any("末尾" in issue for issue in result["issues"]))

    def test_appendix_and_supplementary_figures_remain_distinct(self):
        data = synthetic_figure_analysis(("1", "A1", "S1"))
        result = review_analysis(data, synthetic_figure_markdown(data))
        self.assertTrue(result["pass"], result["issues"])

    def test_review_cli_checks_actual_figure_file_presence_content_and_truncation(self):
        data = complete_analysis()
        with tempfile.TemporaryDirectory(prefix="figure-review-cli-") as directory:
            root = Path(directory)
            analysis_path = root / "analysis.json"
            note_path = root / "note.md"
            logic_path = root / "行文逻辑.md"
            figure_path = root / "图表叙事.md"
            analysis_path.write_text(__import__("json").dumps(data, ensure_ascii=False), encoding="utf-8")
            note_path.write_text(complete_markdown(data), encoding="utf-8")
            logic_path.write_text("# 行文逻辑：闭合验证研究\n\n" + data["reading"]["argument_flow"], encoding="utf-8")
            figure_text = "# 图表叙事：闭合验证研究\n\n" + data["reading"]["figure_narrative"]
            figure_path.write_text(figure_text, encoding="utf-8")
            script = Path(__file__).resolve().parents[1] / "scripts" / "review_analysis.py"

            def invoke():
                return subprocess.run(
                    [sys.executable, "-B", "-X", "utf8", str(script), str(analysis_path), str(note_path)],
                    capture_output=True, encoding="utf-8", check=False,
                )

            valid = invoke()
            self.assertEqual(valid.returncode, 0, valid.stdout + valid.stderr)
            figure_path.unlink()
            missing = invoke()
            self.assertEqual(missing.returncode, 1, missing.stdout + missing.stderr)
            self.assertIn("图表叙事.md", missing.stdout)
            figure_path.write_text("# 图表叙事：闭合验证研究\n\n## 整套图表叙事链\n", encoding="utf-8")
            truncated = invoke()
            self.assertEqual(truncated.returncode, 1, truncated.stdout + truncated.stderr)
            figure_path.write_text(figure_text.replace("第6页表2", "第7页表3"), encoding="utf-8")
            changed = invoke()
            self.assertEqual(changed.returncode, 1, changed.stdout + changed.stderr)
            self.assertIn("未完整呈现", changed.stdout)
            figure_path.write_text(figure_text + "\n分析输入之外的追加内容。\n", encoding="utf-8")
            appended = invoke()
            self.assertEqual(appended.returncode, 1, appended.stdout + appended.stderr)
            self.assertIn("未完整呈现", appended.stdout)


class MathBlockFormatReviewTests(unittest.TestCase):
    """Obsidian 显示数学必须三行独占行 $$，禁止单行 $$...$$ 与行内 $...$。"""

    @staticmethod
    def _has_math_issue(result):
        return any("$$" in issue for issue in result["issues"])

    def _check_markdown(self, extra_text):
        data = complete_analysis()
        data["reading"]["experiments"] += "\n\n" + extra_text
        markdown = complete_markdown(data)
        return review_markdown_only(markdown), review_analysis(data, markdown)

    def test_valid_three_line_math_and_variable_blocks_pass(self):
        valid = (
            "Pearson 相关按去均值序列计算。\n\n"
            "$$\n"
            "R = \\frac{\\sum (x_i - \\bar{x})(y_i - \\bar{y})}{\\sqrt{\\sum (x_i - \\bar{x})^2}}\n"
            "$$\n\n"
            "$$\n"
            "R \\text{ — 输出块与参考的相关系数，只度量线性共变而非振幅一致性}\n"
            "$$"
        )
        md_only, full = self._check_markdown(valid)
        self.assertTrue(md_only["pass"], md_only["issues"])
        self.assertTrue(full["pass"], full["issues"])

    def test_single_line_dollar_blocks_are_rejected(self):
        for bad in (
            "$$TWSC = P - ET - R$$",
            "$$R \\text{ — 输出块与 WGHM 块的二维 Pearson 相关系数}$$",
            "$$E=mc^2$$",
            "前缀文字 $$x+y$$ 后缀文字",
        ):
            with self.subTest(bad=bad):
                md_only, full = self._check_markdown(bad)
                self.assertFalse(md_only["pass"])
                self.assertFalse(full["pass"])
                self.assertTrue(self._has_math_issue(md_only), md_only["issues"])
                self.assertTrue(self._has_math_issue(full), full["issues"])

    def test_math_format_checked_in_logic_and_figure_side_files(self):
        data = complete_analysis()
        markdown = complete_markdown(data)
        good_logic = "# 行文逻辑：闭合验证研究\n\n" + data["reading"]["argument_flow"]
        good_figure = "# 图表叙事：闭合验证研究\n\n" + data["reading"]["figure_narrative"]

        bad_logic = good_logic + "\n\n$$L_{\\mathrm{loss}} = \\frac{1}{N}\\sum l_i$$\n"
        result_logic = review_analysis(data, markdown, logic_text=bad_logic, figure_text=good_figure)
        self.assertFalse(result_logic["pass"])
        self.assertTrue(self._has_math_issue(result_logic), result_logic["issues"])

        bad_figure = good_figure + "\n\n$$F = m a$$\n"
        result_figure = review_analysis(data, markdown, logic_text=good_logic, figure_text=bad_figure)
        self.assertFalse(result_figure["pass"])
        self.assertTrue(self._has_math_issue(result_figure), result_figure["issues"])

    def test_inline_single_dollar_and_bare_dollar_rejected(self):
        for bad in ("其中 $x+y$ 为模型输入。", "成本 $5 与售价 $10 不可混用。", "单个游离 $ 符号。"):
            with self.subTest(bad=bad):
                md_only, full = self._check_markdown(bad)
                self.assertFalse(md_only["pass"])
                self.assertFalse(full["pass"])
                self.assertTrue(self._has_math_issue(md_only), md_only["issues"])

    def test_unclosed_empty_and_blank_line_inside_math_rejected(self):
        for bad in (
            "$$\nE = mc^2",
            "$$\n$$",
            "$$\n\\frac{a}{b}\n\n= c\n$$",
            "$$\na = b $ c\n$$",
        ):
            with self.subTest(bad=bad):
                md_only, full = self._check_markdown(bad)
                self.assertFalse(md_only["pass"])
                self.assertFalse(full["pass"])
                self.assertTrue(self._has_math_issue(md_only), md_only["issues"])

    def test_delimiter_indent_and_missing_surrounding_blank_lines_rejected(self):
        for bad in (
            "  $$\nE = mc^2\n$$",
            "$$  \nE = mc^2\n$$",
            "公式紧接上文：\n$$\nE = mc^2\n$$",
            "$$\nE = mc^2\n$$\n紧跟下文没有空行。",
        ):
            with self.subTest(bad=bad):
                md_only, full = self._check_markdown(bad)
                self.assertFalse(md_only["pass"])
                self.assertFalse(full["pass"])
                self.assertTrue(self._has_math_issue(md_only), md_only["issues"])

    def test_dollar_inside_code_spans_and_fences_is_allowed(self):
        allowed = (
            "行内代码 `$$x$$` 与 `$HOME` 只是字面字符串。\n\n"
            "```bash\n"
            "echo \"$HOME\"\n"
            "$$not_math$$\n"
            "```"
        )
        md_only, full = self._check_markdown(allowed)
        self.assertTrue(md_only["pass"], md_only["issues"])
        self.assertTrue(full["pass"], full["issues"])

    def test_review_cli_rejects_single_line_math_with_exit_code_one(self):
        data = complete_analysis()
        data["reading"]["experiments"] += "\n\n$$TWSC = P - ET - R$$\n"
        with tempfile.TemporaryDirectory(prefix="math-review-cli-") as directory:
            root = Path(directory)
            analysis_path = root / "analysis.json"
            note_path = root / "note.md"
            analysis_path.write_text(__import__("json").dumps(data, ensure_ascii=False), encoding="utf-8")
            note_path.write_text(complete_markdown(data), encoding="utf-8")
            (root / "行文逻辑.md").write_text(
                "# 行文逻辑：闭合验证研究\n\n" + data["reading"]["argument_flow"], encoding="utf-8"
            )
            (root / "图表叙事.md").write_text(
                "# 图表叙事：闭合验证研究\n\n" + data["reading"]["figure_narrative"], encoding="utf-8"
            )
            script = Path(__file__).resolve().parents[1] / "scripts" / "review_analysis.py"
            proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script), str(analysis_path), str(note_path)],
                capture_output=True, encoding="utf-8", check=False,
            )
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            import json
            result = json.loads(proc.stdout)
            self.assertFalse(result["pass"])
            self.assertTrue(self._has_math_issue(result), result["issues"])

    def test_skill_documents_require_three_line_math_blocks(self):
        skill_root = Path(__file__).resolve().parents[1]
        skill_md = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        contract_md = (skill_root / "references" / "analysis-format.md").read_text(encoding="utf-8")
        for name, text in (("SKILL.md", skill_md), ("analysis-format.md", contract_md)):
            with self.subTest(doc=name):
                self.assertTrue("独占一行" in text, f"{name} 缺少 $$ 独占一行要求")
                self.assertTrue("三行" in text, f"{name} 缺少三行块要求")
                self.assertTrue("禁止单行 $$...$$" in text, f"{name} 缺少禁止单行 $$...$$ 硬约束")
        self.assertTrue(
            re.search(r"(?m)^\$\$\n[^\n$]+\n\$\$$", skill_md) is not None,
            "SKILL.md 缺少真实三行独占行 $$ 示例",
        )

    def test_public_review_math_format_api(self):
        from review_analysis import review_math_format
        self.assertTrue(review_math_format("$$\nE = mc^2\n$$")["pass"])
        bad = review_math_format("$$E = mc^2$$")
        self.assertFalse(bad["pass"])
        self.assertTrue(self._has_math_issue(bad), bad["issues"])


if __name__ == "__main__":
    unittest.main()

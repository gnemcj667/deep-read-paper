# deep-read-paper

面向 AI Agent 与 Obsidian 的单篇学术论文深度精读 Skill。它围绕原文证据将一篇论文拆解为结构清晰、口径严谨的三份 Markdown 成稿，并提取全部编号图件，配套自动化结构与公式排版质检脚本。

默认领域示例集中在 GRACE/TWSA 及水文遥感，但其分析契约、行文拆解与图表叙事框架同样适用于其他学科的实证与方法论文。

## 核心特性

- **三文件分工体系**：
  - **主笔记**：一句话总结、文首集中双链、核心信息、公开资源定位、因果链式全文总结、按数据流拆解的技术路线与路线评价、实验证据与结果、集中归类的不足/假设/复现缺项、论文自身创新点。
  - **行文逻辑（`行文逻辑.md`）**：开篇给出基于原文证据的十分制双评分（行文逻辑分 + 综合质量分）与五维加权明细，随后按原文顺序逐句段拆解修辞动作、图件插入位置与前后呼应。
  - **图表叙事（`图表叙事.md`）**：整套图表的论证叙事链 + 逐图设计证据（区分作者事实、读者可借鉴原则与论文特定限制）。
- **批判性阅读密度与口径边界**：要求对指标口径、物理量口径、情景编号、单位累计方式、百分点与百分比、统计基准期及多口径舍入差异给出明确边界说明，并在实验结果后收束结论边界。
- **Obsidian 原生排版规范**：所有显示公式与变量说明均强制使用三行独占行 `$$` 块级公式（块前后空行，避免单行 `$$...$$` 与行内 `$...$` 在 Live Preview/阅读视图中解析异常）；图件统一使用标准 Markdown 相对路径 `![图N：...](images/文件名)`。
- **自动化质检门禁**：提供 `scripts/review_analysis.py` 对结构、创新字段、图件覆盖、技术路线四要素、三文件分工与公式定界符做自动检查，附 112 项单元测试。

## Obsidian 知识网络效果

主笔记将 `[[...]]` 双链集中在文首总览区，接入 Obsidian 后可按方法、约束、主题自动聚合出跨论文的知识图谱。下图展示真实文献库中以 `物理约束` 为中心节点的局部关系网（多篇相关精读笔记围绕同一概念互联）：

![Obsidian 知识图谱示例](assets/obsidian-graph-view.jpg)

## 完整分析示例

仓库在 [`examples/`](examples/README.md) 中直接收录了 2 篇完整的精读输出目录（**不含原论文 PDF**，仅保留 3 份 Markdown 与 `images/`），而不是只放几张文件夹截图——你可以直接在 GitHub 点开浏览成稿排版，也可以拖进 Obsidian Vault 体验双链、块级公式与图件引用。

| 示例论文（CC BY 4.0） | 期刊与年份 | 主笔记 | 行文逻辑与双评分 | 图表叙事与逐图设计 | 图件数 |
| --- | --- | --- | --- | --- | --- |
| 利用深度学习算法进行自监督数据同化得到的全球高分辨率总水储量异常 | *Nature Water*, 2024 | [精读笔记.md](examples/利用深度学习算法进行自监督数据同化得到的全球高分辨率总水储量异常/精读笔记.md) | [行文逻辑.md](examples/利用深度学习算法进行自监督数据同化得到的全球高分辨率总水储量异常/行文逻辑.md) | [图表叙事.md](examples/利用深度学习算法进行自监督数据同化得到的全球高分辨率总水储量异常/图表叙事.md) | 13 |
| 基于动态软约束深度学习的卫星重力陆地水储量空间降尺度 | *Journal of Hydrology*, 2026 | [主笔记.md](examples/基于动态软约束深度学习的卫星重力陆地水储量空间降尺度/基于动态软约束深度学习的卫星重力陆地水储量空间降尺度.md) | [行文逻辑.md](examples/基于动态软约束深度学习的卫星重力陆地水储量空间降尺度/行文逻辑.md) | [图表叙事.md](examples/基于动态软约束深度学习的卫星重力陆地水储量空间降尺度/图表叙事.md) | 14 |

## 目录结构

```text
deep-read-paper/
├── SKILL.md                 # Skill 主规范（Agent 入口）
├── references/              # 分析数据契约、开篇评分与样板质量基准
│   ├── analysis-format.md
│   ├── exemplar-quality.md
│   └── paper-assessment.md
├── scripts/                 # 笔记生成、提取辅助、质量审查与批量脚本
│   ├── run.py
│   ├── extract_and_analyze.py
│   ├── generate_note.py
│   ├── review_analysis.py
│   ├── batch_rerun.py
│   └── batch_rerun_failed.py
├── tests/                   # 112 项单元测试
├── assets/
│   └── obsidian-graph-view.jpg
├── examples/                # 2 篇完整的 CC BY 4.0 论文精读示例（无 PDF）
├── LICENSE
└── README.md
```

## 安装与使用

### 1. 安装 Skill 到 AI Agent

将仓库克隆到你使用的 Agent Skill 目录即可：

```bash
# Claude Code
git clone https://github.com/gnemcj667/deep-read-paper.git ~/.claude/skills/deep-read-paper

# Codex
git clone https://github.com/gnemcj667/deep-read-paper.git ~/.codex/skills/deep-read-paper

# Antigravity
git clone https://github.com/gnemcj667/deep-read-paper.git ~/.gemini/config/skills/deep-read-paper
```

### 2. Python 依赖

脚本使用的第三方包如下（仅 3 个）：

```bash
pip install pymupdf pdfplumber filelock
```

> 注：`extract_and_analyze.py` 复用可选的 `deeppapernote` 提取流水线（默认查找同级 `../deeppapernote` 目录，可通过 `DEEPPAPERNOTE_DIR` 覆盖）。即使未安装该上游 Skill，仍可直接使用 `--analysis` 将 Agent 完成阅读后的 JSON 成稿，或直接按 `SKILL.md` 规范写作后用 `review_analysis.py` 质检。

### 3. 环境变量（可选）

| 环境变量 | 作用 | 默认值 |
| --- | --- | --- |
| `DEEP_READ_OUTPUT_DIR` | 默认成稿输出根目录 | `./paper-notes` |
| `DEEP_READ_INPUT_DIR` | 批量脚本默认输入目录 | `./paper-notes` |
| `DEEP_READ_TEMP_BACKUP_DIR` | 启用 `--temp-backup` 时的 PDF 备份目录 | `~/Desktop/temp` |
| `DEEPPAPERNOTE_DIR` | 可选的 `deeppapernote` Skill 路径 | `scripts/../../deeppapernote` |

### 4. 常用命令

```bash
# 使用 Agent 完成的分析 JSON 生成三份成稿并执行自动质检
python scripts/run.py --analysis analysis.json --output ./paper-notes

# 从本地 PDF / DOI / 标题 / arXiv ID 提取资料（需配合可选依赖 deeppapernote）
python scripts/run.py --input "path/to/paper.pdf" --output ./paper-notes

# 单独校验已有分析 JSON 与生成笔记
python scripts/review_analysis.py analysis.json path/to/note.md

# 运行全部单元测试
python -m unittest discover -s tests -v
```

## 许可说明

- 本仓库的 Skill 规范、脚本、测试与文档采用 [MIT License](LICENSE)。
- `examples/` 目录中的两篇示例所包含的原论文编号图件均提取自对应的 **CC BY 4.0** 开放获取论文，版权归原作者与出版方所有，详情与 DOI 见 [examples/README.md](examples/README.md)。

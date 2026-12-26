<!-- Sync note: this page mirrors README.md section for section; English is authoritative. Update both in the same commit. -->
# Econ Paper Review Skill（经济学论文 AI 审稿）

**在真正的审稿人看到之前，先给你的经济学论文一份严格而公允的审稿报告。**

这是 Claude Code 和 Codex 的附加组件（Agent Skill，智能体技能）。把一段提示词粘贴到其中任意一个即可[安装](#安装)，然后提出评审请求。

[![License: PolyForm Noncommercial](https://img.shields.io/badge/License-PolyForm%20Noncommercial-blue.svg)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-ready-8A2BE2.svg)](#安装)
[![Codex](https://img.shields.io/badge/Codex-ready-brightgreen.svg)](#安装)
[![en](https://img.shields.io/badge/lang-English-red.svg)](./README.md)
[![中文](https://img.shields.io/badge/语言-中文-yellow.svg)](./README.zh-CN.md)

*源代码公开，学术、个人及其他非商业研究用途免费——详见[许可证](#许可证)。中英文如有出入，以[英文版](./README.md)为准。*

| 审稿报告 | 详细意见 |
|---|---|
| ![示例 AI 审稿报告首页：总体评价与主要优点](docs/images/sample-referee-report.png) | ![详细意见页：每条意见引用稿件原文、说明问题所在，并给出具体修改建议](docs/images/sample-detailed-comments.png) |

*以上两页选自随仓库附带的[完整示例评审（PDF，39 条意见）](docs/sample-review/paper-review.pdf)。该示例由 0.4.0 版以 full 模式生成，目标设为领域顶级期刊（leading field journal），所评的[演示稿件](docs/sample-review/demo-paper.pdf)中，国家和数据均为虚构，并故意植入了错误。随后另由四个 AI 核查者将评审与稿件及其引用的文献逐一比对，共带来约 60 处更正，既有对所引文献细节的误述，也有说得过强的结论；现在公布的版本已包含这些更正。拿到对你自己论文的评审后，请先核实其中引用的稿件原文、数字以及对所引文献的表述，再据此修改。*

`econ-review` 像一位严谨的期刊审稿人那样阅读你的论文：先厘清你的核心主张以及证据如何支撑这些主张，再逐项核查一切可以验证的内容——识别策略、表格、证明、数值、参考文献、行文——然后给出一份审稿报告，外加一份逐步修改计划，告诉你如何解决发现的问题。它从不代你改写论文；那一部分始终由你完成。

*为经济学而生，也同样适用于金融、会计、政治经济学，以及其他依赖数据、因果推断或形式化模型的社会科学论文。*

## 你会得到什么

评审完成后，成果会整齐地存放在论文旁边的 `review/` 文件夹中。如果该文件夹处于同步目录（例如 Dropbox 中的 Overleaf 项目、iCloud 云盘、OneDrive、Box）或受 git 管理，智能体会先征求你的意见，因为评审内容属于保密材料。文件夹中包括：

- **`paper-review.pdf`** — 主报告：专业排版、带书签的 PDF，包含审稿报告、全部详细意见、编辑性意见和修改计划。
- **`reports/`** — 上述报告的 Markdown 版本。其中的修改计划是一份按优先级排序的待办清单，可直接交给你的 AI 智能体去执行。
- **`README.md`** — 一页纸摘要，告诉你应该先读什么。
- **`supporting/`** — 供 Review Desk 与后续评审轮次使用的工作文件。其中的 `README.md` 概述了本次评审未能核实的内容；其余文件多数作者都用不到。

每条意见都会引用稿件中的相关原文——如果问题出自交叉核对或计算，则直接说明依据——然后解释它为何重要、应当如何处理。示例如下（审稿报告以英文生成）：

> ### 8. Section 4.2, p. 5: Table 1 reports a mean above the maximum for employment, the denominator of productivity
>
> **Issue**: Table 1 gives a mean of 23.40 employees and a maximum of 19.00, which no sample can satisfy.
>
> **Relevant text**: Table 1, employees: mean 23.40, standard deviation 7.31, minimum 3.00, maximum 19.00.
>
> **Concern**: Employment is the denominator of the outcome, value added per worker, so an error in the variable itself, and not only in the table, would reach every estimate in the paper. The sample rule admits firms with 3 to 49 employees in 2008, so a maximum of 19 would be surprising in itself. Figure 4 adds a third picture: if panel (a) shows mean employment, all three sectors stand near 12, and no average of them can be 23.40. Section 4.2 repeats the mean in the text (“The average firm has 23 employees”), so this is probably not a slip in one table cell. The data file behind Table 1 decides which number is wrong; the paper alone cannot.
>
> **Suggestions**: Recompute the employment row from the estimation file, correct whichever entry is wrong, and confirm that the regressions use the same employment variable. A wrong maximum needs one correction in the table; a wrong mean also changes the text and the description of the sample. If the employment variable itself is at fault, compute productivity again and re-estimate every table. State what panel (a) of Figure 4 measures and reconcile it with Table 1.

*（原文照录随附示例评审中的第 8 条意见。完整评审会保留每一条通过验证的问题——最多 100 条实质性意见和 30 条编辑性意见。）*

**[阅读完整示例评审（PDF）](docs/sample-review/paper-review.pdf)**——全部 39 条意见，而不只是上面的节选。

## 安装

支持 macOS、Windows 和 Linux。推荐以独立技能（standalone skill）方式安装，可在 Claude Code 中保留简短的 `/econ-review` 命令、在 Codex 中保留 `$econ-review` 调用方式。将以下内容原样粘贴到任一客户端即可（安装指令面向智能体，请保持英文原文）：

```text
Install or update Econ Review as a standalone skill for this client. Clone
https://github.com/hanlulong/econ-paper-review-skill to a temporary folder, read
INSTALL.md in that copy from start to finish, and follow its agent installation
contract. Do not work from a summary of the web page. Handle installation,
same-client migration, and verification yourself; keep exactly one active copy
for this client, do not change the other client, and do not ask me to run
commands. Report completion or the one genuine blocker.
```

以后需要更新时，粘贴同一段话即可；安装流程是幂等的，并会复用兼容的运行环境。更新还会修复 v0.3.0 之前安装的独立副本：这些副本带有插件清单，因而在 Claude Code 中显示为 `econ-review@skills-dir`、在 Codex 中显示为 `econ-review:econ-review`。

安装需要 `git`（Mac 上如果没有，先运行 `xcode-select --install`）、约 100 MB 磁盘空间、网络连接，以及本机已有的 Python 3.10+（`venv` 与 pip 引导可用）。安装过程会写入项目以外的目录，因此在沙箱中运行的智能体（例如 Codex）会先请你批准；请予以批准，否则安装无法完成。macOS 自带的 `python3` 是 3.9；请先从 [python.org](https://www.python.org/downloads/macos/) 安装 Python 3.13 或 3.14（3.15 也可以），或运行 `brew install python@3.12` 或 `uv python install 3.12`，再粘贴上面的提示词。

评审 PDF 稿件还需要 `PATH` 中有 [Poppler](https://poppler.freedesktop.org/)，上面的提示词不会安装它。请运行 `brew install poppler`（Homebrew）或 `conda install -c conda-forge poppler`（Conda，适用于各系统），也可以让智能体代为安装。如果论文是扫描件，还需要 [Tesseract](https://tesseract-ocr.github.io/) 以及与论文语言对应的语言包。不需要 TeX、Pandoc、Node.js，也不需要管理员权限。

<details>
<summary>从本地代码副本直接安装独立技能</summary>

```bash
git clone https://github.com/hanlulong/econ-paper-review-skill.git
cd econ-paper-review-skill
python3 scripts/install_econ_review.py --dry-run --global --all --with-review-desk
python3 scripts/install_econ_review.py --global --all --with-review-desk
```

在 macOS 上，如果安装新版 Python 后 `python3 --version` 仍显示 3.9，请改用带版本号的解释器运行这些命令，例如用 `python3.12` 代替 `python3`。

只为单个客户端安装时，用 `--claude` 或 `--codex` 替换 `--all`。在原生 Windows 上，请在 PowerShell 中运行 `python scripts\install_econ_review.py --global --all --with-review-desk`。使用本机可用的 Python 3.10+ 命令即可，无需可选的 `py` 启动器。如果本机有可用且兼容的 LuaLaTeX 或 Tectonic 渲染器，报告会优先使用；否则使用持续维护的内置 PDF 渲染器。Review Desk 为预构建版本，不需要 Node.js 或 npm。迁移、更新、源码安装、项目级安装，以及 `~/.claude` 是符号链接或依赖包下载失败时的处理办法，见 [INSTALL.md](INSTALL.md)。

</details>

<details>
<summary>可选：原生插件安装</summary>

偏好由插件市场统一管理更新的用户，仍可使用原生插件。请勿在同一客户端同时安装独立技能和原生插件。插件技能带命名空间：在 Claude Code 中使用 `/econ-review:econ-review`，在 Codex 中使用 `$econ-review:econ-review`。

Claude Code：

```text
/plugin marketplace add OpenEconAI/plugins
/plugin install econ-review@openeconai
```

Codex：

```bash
codex plugin marketplace add OpenEconAI/plugins
codex plugin add econ-review@openeconai
```

插件客户端没有可移植、可信的安装后自动步骤。直接安装插件后，请新开一个会话，向智能体发送这一条消息：

```text
Run econ-review-setup now and finish its user-level setup with Review Desk.
```

插件本身已包含完整的评审工作流和安装工具。上述设置消息至多只会向 Econ Review 的私有环境下载声明过的核心 Python 包；绝不会上传稿件，也不会静默安装系统软件。每次更新插件后，请在新会话中再发送一次同样的消息，以便同步更新 Review Desk。迁移、卸载与故障排查见[安装指南](INSTALL.md)。

切勿将令牌（token）或包索引凭据粘贴到对话或命令行中。

</details>

## 使用

以普通的论文评审请求即可自动触发本技能。把稿件放进工作目录——PDF，如有 LaTeX 或 Markdown 源文件一并放入——然后发送一条请求，例如以下任意一条（中文提问同样有效；示例为英文原文）：

```text
Review this paper in full mode for a leading field journal.
Review this paper in quick mode and identify the three largest submission risks.
Reconstruct the theory and empirical design before giving detailed comments.
```

要显式调用独立技能，在 Claude Code 中使用 `/econ-review`，在 Codex 中使用 `$econ-review`。

中文、日文和韩文论文同样可以评审：报告用英文撰写，摘引稿件文字时保留原文。不支持阿拉伯文和希伯来文论文。

`quick` 模式快速给出最大的风险点；`full` 模式（默认）逐一检查每个章节、表格、图形、公式、脚注和附录。如果希望得到"拒稿"或"修改后重投"之类的处理建议，请在请求中写明目标期刊或期刊层次。完成后打开 `review/paper-review.pdf`；`review/README.md` 提供文件导览、在 Review Desk 中打开评审的方法，以及下一轮评审的步骤。

> [!IMPORTANT]
> **完整评审通常需要 30 分钟或更久**；篇幅长、技术性强、需要联网核对文献的论文，耗时可能明显更长。请让它运行到底——保证意见可信的验证环节发生在运行后期。如果中途停止，请让智能体继续这份未完成的评审，它会从第一个未完成的阶段接着做。需要快速把握最大风险时，请使用 `quick` 模式。
>
> **完整评审刚开始时，请先别离开。** 智能体可能会先问你是不是论文作者、评审结果要存放在哪里；接着它会说明自己如何理解论文的问题、研究设计和主要结果，等你确认或纠正之后，才开始写意见。要是它理解有误，这时纠正最省事。运行途中，客户端还可能请你批准执行命令或写入文件，这取决于你的权限设置。
>
> **如果想让它独自跑完，** 请在请求里事先回答上述问题，并加上一句 "run unattended; do not stop for confirmation"（无人值守运行，不必停下来等我确认）。评审记录会注明你没有确认过它对论文的理解。另外，请选用不会停下来等待批准的权限模式：Claude Code 的 [auto 模式](https://code.claude.com/docs/en/permission-modes)适合长时间任务；accept-edits 模式只自动批准文件编辑和少数常用命令，其余命令仍需你批准。

然后把待办清单交给你的智能体。其中 P0 是投稿前必须解决的问题，P1 是其他实质性修改，P2 是文字编辑与润色。

```text
Implement the P0 items in review/reports/revision-plan.md. Follow each instruction,
never invent results or citations, and report what changed where.
```

你来决策，智能体来修改，下一轮评审会复核每一处改动。只做一轮评审时，[Review Desk](#review-desk可选) 可用可不用；但下一轮评审需要你从中导出的决定，具体步骤见 `review/README.md`。

## 为什么这些意见值得信任

AI 同行评审通常败在两点之一：要么凭空捏造，要么给你一份放之四海而皆准的检查清单。本技能正是针对这两点而构建：

- **先读懂，再评判。** 它先重构论文的论证结构，并在所给材料允许的范围内重新推导关键公式、追踪报告的结果。意见来自对论文的理解，而不是对关键词的模式匹配。
- **每条意见对照原文核验。** 引文、公式、表格和图形都会与所提供的源文件或渲染后的 PDF 页面核对；由评审方自行推算的比较和计算会用平实语言注明，而不会伪装成引文。
- **先和自己辩论，再和你辩论。** 重要意见进入报告之前，技能会在你的正文和附录中搜寻你可能给出的最强回应。如果你的回应站得住脚，这条意见就会被删除。
- **对照最新文献核查论文的贡献。** 在 `full` 模式下，每一项关于创新性和引用的重要论断都会转化为定向检索，除非你不允许检索，或检索会泄露你的论文；候选文献经过筛选、作者与版本确认、可获取的全文阅读之后，评审才会断言"漏引"或"贡献夸大"。证据不足以下定论时，它会如实说明。对于未发表的论文，除非你允许，检索时不会带上标题、作者和有辨识度的语句。

此外，每份评审在标记完成之前，还要通过一组自动一致性检查。

## 覆盖范围

任何类型的经济学论文：实证、实验、描述性、预测与机器学习、结构式、理论、宏观以及混合型。评审会适配论文的实际路数——识别策略、统计推断、逻辑与证明、量级解读、贡献定位、术语、图表、参考文献和可复现性。

七类研究设计有专门的核查清单，仅当论文确实依赖该设计时才启用：双重差分、工具变量、断点回归、随机实验与调查实验、shift-share 与审查员（法官）工具变量、合成控制，以及局部投影与 VAR。每份清单也写明审稿人不应提出哪些要求。

**不止经济学。** 这些核查针对的是"证据如何支撑论断"——研究设计、因果推断、估计与推断、形式化模型与证明、表格与图形、可复现性——因此金融、会计、管理学、政治学、公共政策及其他实证社会科学的论文也能获得同样深度的评审。期刊规范与文献检索目前以经济学为先，检索对英文文献的覆盖也最为全面；无法评估的领域特有问题会明确说明，而不是妄加猜测。

## 它不做什么

它不会代写论文、不会估计录用概率、不会编造引文。遇到无法核实的内容——拿不到的数据集、读不了的图——它会如实说明，而不是装作已经核实；概述见 `review/supporting/README.md`。它也不声称胜过人类审稿人：请把它当作投稿前多出的一位严格读者，而不是同行评审的替代品。它也不会猜测论文是否借助 AI 写成：它评审的是论文本身，而不是写作过程。

正在为期刊审稿？请先查阅该期刊关于审稿人使用 AI 的政策。许多期刊禁止把投稿上传到 AI 工具，或要求披露 AI 的使用；对于并非由你撰写的稿件，本技能会在评审前先向你确认。

## 与 Refine.ink 及其他 AI 审稿服务的比较

[Refine](https://www.refine.ink/) 让经济学界认识到"AI 投稿前评审"值得认真对待，这一点值得肯定。两种工具做的是同一件事，但取舍不同，有些作者会两者都用：

| | econ-review（本技能） | Refine.ink |
|---|---|---|
| **费用** | 非商业用途免费，源代码公开（source-available）——使用你自己的 Claude Code 或 Codex 订阅 | 首份文档免费，之后每次评审 $49.99（套餐价每次 $30–40，2026 年 12 月价格） |
| **多轮迭代** | 为多轮修改而设计：评审 → 在 Review Desk 中逐条决策 → 智能体修改 → 下一轮复核每项决定 | 可将修改稿与上一次评审逐条对照（测试版）；每次评审消耗一个付费额度（单次购买、套餐或月度订阅，订阅起价每月 $40 含 1 次评审） |
| **交付物** | 审稿报告 + 经验证的详细意见 + 编辑性意见 + 面向智能体的修改计划 | 总体评价 + 针对推理、数值、证据和行文的详细意见（定位到原文段落，并标注严重程度与修改工作量）+ 可就意见追问的对话功能 + API |
| **论文去向** | 由你自己的智能体发送给你的 AI 服务商，适用你与该服务商的现有条款；不向我们上传任何内容 | 上传至其服务（通过 ISO 27001 认证和 SOC 2 Type 2 审计；Refine 称不用论文训练模型） |
| **开放程度** | 全部提示词、核查规则与评分标准都在本仓库——可阅读、可派生、可按领域调校 | 闭源流水线 |
| **上手门槛** | 需要 Claude Code 或 Codex | 无——上传 PDF 即可 |

2026 年 8 月，Refine [宣布](https://www.refine.ink/blog/economics-journal-partnerships)美国经济学会（AEA）和计量经济学会（Econometric Society）已在出版流程中使用其服务，主要用于在论文发表前核查技术细节与行文表述。

另一项托管审稿服务是斯坦福的 [PaperReview.ai](https://paperreview.ai/)：免费，分析论文的前 15 页。

如果你无法使用 Claude Code 或 Codex，托管服务是当下更实际的选择——或者等待本技能的[托管版本](#路线图)。本页不作任何质量对比结论：随仓库附带的测评用例只检验应做的核查是否都已执行，并不衡量一次评审能发现多少真实错误。

## Review Desk（可选）

一个本地网页查看器，把一份长评审变成一份逐条决策、可跟踪的修改计划：

![评审工作流：论文变成审稿报告，你在 Review Desk 中逐条决策，智能体按待办清单修改，下一轮复核每项决定](docs/images/review-desk-flow.png)

1. **先读报告。** Review Desk 默认打开审稿报告，每个关注点都直接链接到对应的详细意见。
2. **逐条决策。** 对照稿件证据阅读每条意见，写下你的处理指示或反驳，设定你自己的 P0/P1/P2 优先级，并做出一个明确决定——保持**待处理（Open）**、修改或有理有据回应后标记**待复核（Ready for review）**，或**搁置（Set aside）**。
3. **移交计划。** Review Desk 把你的决定汇编成按优先级排序的待办清单和结构化回应模板，交给你的智能体。
4. **闭环复核。** 请把每条意见都标记为已读并作出决定。计划显示 **Ready to hand off** 后，点击 **Download decisions** 和 **Advanced task file**，把导出的两个文件保存到 `review/`。下一轮评审会核查每项决定，并对全文重新扫描新问题。

![Review Desk 演示：阅读审稿报告，跳转到某条意见，做出决策，移交修改计划](docs/images/review-desk.gif)

一切都在你的电脑上完成——无上传、无账号。

推荐安装方式附带经过校验的预构建版本。要打开它，可以对智能体说 "open this review in Review Desk"（在 Review Desk 中打开这份评审），或运行安装时输出的启动命令；地址是 `http://127.0.0.1:48127/`。再次启动会复用已校验的本地服务；`--port PORT` 可换用其他回环端口。你的决定保存在浏览器中、且只对应该地址，切换浏览器或端口前请先导出。想在第一次评审完成前先试用 Review Desk，可选择 **Open review folder**，并在本仓库的本地副本中选中 `docs/sample-review/review`（可让智能体克隆仓库，或在 GitHub 上使用 **Code → Download ZIP**）：这是一个只有两条意见的小例子，不是上文那份 39 条意见的示例评审。只有修改或重新构建查看器才需要 Node.js；见 [review-viewer/README.md](review-viewer/README.md)。

## 路线图

- 盲测基准：错误嵌入稿件而非在文中自述，并附密封的答案；在此之前不发布查准率、查全率或任何对比性结论
- 更多针对具体研究设计的核查（结构估计、校准的宏观模型）
- 面向"作者—执行智能体—复审"多轮交接的易用性改进
- **托管版本**——上传 PDF 即可获得完整评审，无需命令行。后续推出。

## 相关项目

- [econ-writing-skill](https://github.com/hanlulong/econ-writing-skill) — 写作侧的姊妹技能：本技能评判论文，它帮你写好论文
- [econ-slides-skill](https://github.com/hanlulong/econ-slides-skill) — 修改完成之后：把论文变成一套专业 Beamer 演讲及配套讲稿
- [stata-mcp](https://github.com/hanlulong/stata-mcp) — 让 AI 智能体运行 Stata
- [awesome-ai-for-economists](https://github.com/hanlulong/awesome-ai-for-economists) — 更全面的工具索引

## 开发与高级安装

PDF 渲染后端、输出契约、验证套件与发布流程见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

## 许可证

Econ Paper Review 以源代码公开的 [PolyForm Noncommercial License 1.0.0](LICENSE) 发布：个人研究、学习及其他非商业用途可自由使用、修改和分享。PolyForm 明确允许慈善组织、教育机构、公共研究机构、公共安全或卫生机构、环境保护组织及政府机构使用，与其经费来源或相关经费义务无关。

超出上述许可的使用（包括其他组织的商业使用）需另行授权。商业授权请联系 [hanlulong@gmail.com](mailto:hanlulong@gmail.com)。版权持有人也可能以其他条款提供本软件，并保留运营付费托管服务（包括未来的高级版服务）的权利。

除非单个文件或第三方声明另有说明，公共许可证覆盖本仓库的第一方源代码、文档、提示词、模式定义、测试、设计及随附的第一方材料。第三方组件仍适用其各自许可证；见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。

欢迎贡献，贡献者保留其作品的所有权。提交代码或文档改动之前，请先阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)。

---

如果它抓住了一个本会被审稿人抓住的问题，请为仓库点一颗星，让更多经济学者找到它；如果它说错了什么或漏掉了什么，请开一个 issue。在这里，糟糕的意见是 bug，不是观点分歧。

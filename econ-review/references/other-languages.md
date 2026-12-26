# Papers in Chinese, Japanese, or Korean

Read this file at Stage 0 when the paper, or a part of it, is not in English. The rules on evidence, fairness, severity, and verification stay as they are. Give a delegated worker the section it needs.

Papers in Arabic or Hebrew are not supported: the scripts cannot read or print text that runs from right to left. Say so at the start, and offer to review an English version if there is one. For a paper in another language, such as French, sections 1, 5, and 6 apply as well.

## 1. Which language goes where

Write the report in English. Quote the paper in its own language. In the Issue or Concern say in English what each quotation states. Give replacement wording, search terms and section names in the paper's language. Talk with the user in the user's language.

- The headings and fixed sentences of the reports are English, so a report in another language would mix two languages. If the user asks for one, say that it is not available, and explain the finished report in the chat.
- Copy these from the paper without translating or romanizing them, and without changing simplified into traditional characters: `paper_title`, the `content` of a quotation, `fix.patch.before`, `claim_text`, and the terms in the terminology map. `content` must equal the source as the anchor stores it, full-width digits and letters included (２０１６年, not 2016年). Say in `issue` or `why_it_matters` what it states, and in `assessment_note` what `claim_text` states.
- A line of a Korean paper can end inside a word. In a quotation that runs over several blocks, write the word whole: 참여율을, where the blocks read 참여 and 율을. The check accepts this. Inside one block, copy the text as it is stored.
- Write these in the paper's language, with the terms that the paper uses: `fix.patch.after`, `fix.claim_narrowing_alternative`, `fair_restatement`, and a suggested title. Say in English in `minimum_repair` what the new wording changes.
- Name places as the paper does: `第三节`, `第3節`, `제3절`, `表1`, `附表A1`, `図2`, `그림 3`. The scripts understand these and compare them with the audit files. In a locator with a page, write `PDF p. 5, 第三节`: the scripts do not read `三、研究设计` there.
- Use Latin letters for IDs, allowed values, and the names of files you create, such as `sources/paper.md`.

## 2. The source

- The scripts read UTF-8 only. If a text or TeX file is in GB18030, Big5, Shift JIS, or EUC-KR, register a UTF-8 copy as the source and say so in `assessment_boundary.notes`.
- The scripts cannot read `.caj`, `.nh`, and `.kdh` files from CNKI, or `.hwp` files. Ask for a PDF.
- For a scan, pass `--ocr-language chi_sim+eng`, `chi_tra+eng`, `jpn+eng`, or `kor+eng`; `tesseract --list-langs` shows which data are installed. If the data are missing, say what is needed and ask before you install anything. Never review text that the English setting read from such a page.
- Compare the list of tables and figures with the pages. A caption that reads like a sentence can be missed.
- Read numbers in the paper's units: 万 (萬, 만) is 10,000 and 亿 (億, 억) is 100 million; 12.4% and 12.4个百分点 differ; 同比 compares with the same period a year earlier and 环比 with the period before; a Japanese 年度 usually starts in April. For `stat_recompute.py`, leave out 万, 亿, and %, and give all numbers in the largest unit among them: 3400万 beside 1.2亿 is `"0.3400"`. If 1.2亿 becomes `"12000"`, the script takes it as exact to the last digit and can call a correct sum a mismatch.

## 3. Names of methods

Load a gate for the design, whatever the language of its name. The entries are short forms, which `absence` also finds inside longer names. The list is not complete.

| Method (gate) | Chinese | Japanese | Korean |
|---|---|---|---|
| Difference-in-differences (`did`) | 双重差分, 倍差法, 多期 (多时点, 交错) 双重差分, 事件研究, 平行趋势, 共同趋势 | 差の差, 差分の差分, イベントスタディ, 平行トレンド, 並行トレンド, 共通トレンド | 이중 차분, 평행 추세, 사건 연구 |
| Instrumental variables (`iv`) | 工具变量, 两阶段最小二乘, 排他性, 弱工具变量 | 操作変数, 二段階最小二乗, 2段階最小二乗, 除外制約, 弱操作変数 | 도구 변수, 2단계 최소 자승, 2단계 최소 제곱, 배제 제약, 약한 도구 변수 |
| Regression discontinuity (`rdd`) | 断点回归, 配置变量, 驱动变量, 带宽 | 回帰不連続, 不連続回帰, ランニング変数, バンド幅 | 회귀 불연속, 회귀 단절, 밴드폭 |
| Experiments (`rct`) | 随机对照试验, 随机实地实验, 田野实验, 调查实验 | ランダム化比較試験, フィールド実験 | 무작위 통제, 무작위 대조 |
| Shift-share (`shift-share`) | 移动份额, 份额移动, Bartik 工具变量 | シフトシェア, バーティク | 변이 할당, 바틱 |
| Synthetic control (`synthetic-control`) | 合成控制 | 合成コントロール, 合成対照 | 통제 집단 합성, 합성 통제 |
| Local projections, VARs (`lp-svar`) | 局部投影, 结构向量自回归, 脉冲响应 | 構造VAR, インパルス応答 | 국소 투영, 국지 투영, 구조 VAR, 충격 반응 |
| Panel fixed effects | 固定效应, 双向固定效应 | 固定効果 | 고정 효과 |
| Endogeneity | 内生性 | 内生性 | 내생성 |
| Clustered standard errors | 聚类标准误, 聚类稳健标准误 | クラスター標準誤差, クラスター頑健, クラスターロバスト | 군집 강건, 군집 표준 오차, 클러스터 표준 오차 |
| Robustness and placebo | 稳健性检验, 安慰剂 | 頑健性, プラセボ | 강건성, 위약, 플라시보 |

Papers from Taiwan write 差異中之差異, 差異中的差異, or 雙重差分, 工具變數, 斷點迴歸, 固定效果, 內生性, and 安慰劑.

Some names mislead:

- 准自然实验 is the authors' label. Many such papers compare policy pilots (试点) with other places: load `did` and ask how the pilots were chosen.
- A section called 内生性处理 or 内生性检验 may hold an instrument, lagged regressors, matching, or a selection model. Judge each for what it is.
- 中介效应 in three steps (三步法, 逐步法) adds the mediator as a control. The rule on mediator controls in [design-presets.md](design-presets.md#empirical-causal-and-experimental) applies.
- 显著, 有意, and 유의 often mean statistically significant. Look at the table before you call the word an overclaim.

## 4. Searching for an omission

Give `absence` the paper's own word, a synonym, and the English name or abbreviation: 平行趋势, 共同趋势, `parallel trend`; 聚类, `cluster`; 安慰剂, `placebo`. A search with Latin letters only is refused for such a paper. Short terms work, but they also match inside longer words, as 聚类 does in 聚类分析 (cluster analysis), so read each place. A Korean name of four or more syllables is found with or without its space; type a shorter one as the paper does. The search does not match simplified with traditional characters or 二段階 with 2段階: use the form that the paper prints.

## 5. The writing pass

Section 1 of [writing-reference-venue-audit.md](writing-reference-venue-audit.md#1-language-mechanics-pass) lists the checks for English. Leave out what the paper's language does not have, such as articles, and check instead:

- Chinese: wrong characters (错别字; 的, 地, 得), words that do not go together (搭配不当), missing or mixed sentence parts (成分残缺, 句式杂糅), full-width punctuation, and one Chinese name for each foreign term;
- Japanese: である and です・ます mixed, particles, a predicate that does not fit its subject, and one spelling for each term (表記ゆれ);
- Korean: spacing (띄어쓰기), particles, a predicate that does not fit its subject, and one spelling for each loanword.

In `writing.json`, a wrong character is `spelling_typo`, a faulty sentence `sentence_structure`, and anything without a value of its own `other`. Correct only what breaks a rule that you can name.

Give the English title and abstract the full English pass, and compare them with the abstract in the paper's language. A different number, sign, or strength of claim is a substance finding. For references, follow the named journal's instructions, or else the form that most entries have. Forms under the Chinese standard GB/T 7714, such as `[J]` after an article title, are not errors.

## 6. The literature search

- Search in the paper's language and in English. The indexes named in [literature-frontier.md](literature-frontier.md#2-search-through-complementary-routes) cover English best, so finding nothing there proves nothing about work in Chinese, Japanese, or Korean. If you could not search an index in the paper's language, record a claim such as 国内首次 (first in China) or 填补空白 (fills a gap) as `bounded`: name the index that you did not reach.
- Access, from the services' pages and library guides on 2026-12-25. Without a login: search in J-STAGE (Japan), whose API needs no application for noncommercial use, in KCI (Korea), and in RISS (Korea), which also shows theses and some articles. With a free registration: full texts in the National Center for Philosophy and Social Sciences Documentation (`ncpssd.org`, China) and the API of CiNii Research (Japan). With a login and payment or a subscription: downloads from CNKI (China) and Airiti (Taiwan). Wanfang and VIP were not checked.
- Some of these sites refuse automated requests. Do not register, sign in, or get around a robot check: say what you did not reach, and ask the user for the article or treat it as a work read only as an abstract.
- A DOI may be registered with ISTIC, CNKI, JaLC, KISTI, or Airiti instead of Crossref; `https://doi.org/doiRA/` followed by the DOI names the registry. A reference that an index does not list may still exist. Look at the journal's own contents page, and otherwise report only where you looked.
- A translated title or phrase identifies the paper as well as the original does, so it needs the same permission.
- Record authors and titles as the source prints them. Two authors with the same romanized name may be different people. A Chinese article and its English version are one work family.

## 7. Journals

- Use the journal's own name in `target.venue`, such as `经济研究`. Set a tier only if the user names one, not from a list such as CSSCI, 北大核心, or KCI.
- Read the journal's current instructions (投稿须知, 投稿規程, 투고규정) before you apply its rules on length, abstracts, data, or AI. The policies in [red-lines.md](red-lines.md#check-the-users-role-before-refereeing-someone-elses-manuscript) are those of other publishers, but the question about the user's role applies.
- A section of policy advice (政策建议, 政策启示) is customary in many Chinese journals. Check whether the advice follows from the estimates, not whether the section belongs there.

from __future__ import annotations

import re
import sys
import time
import unicodedata
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "econ-review" / "scripts"))

import east_asian  # noqa: E402
from east_asian import (  # noqa: E402
    columns, east_asian_letters, is_unspaced, join_lines, main_script, may_break, missing_characters,
    mostly_east_asian, mostly_right_to_left, one_line, one_width, place_in_english, printable_form, running_text,
    script_of, title_problem, whole_letters, whole_phrase, with_full_stop, word_count,
)


class CharacterClassTests(unittest.TestCase):
    def test_every_named_character_is_in_exactly_one_class(self) -> None:
        classes = [
            re.compile(f"[{ranges}]")
            for ranges in (east_asian.HAN, east_asian.KANA, east_asian.HANGUL, east_asian.WIDE_MARKS)
        ]
        blocks = [(0x2E80, 0x4DBF), (0x4E00, 0x9FFF), (0xAC00, 0xD7A3), (0xF900, 0xFAFF), (0xFE10, 0xFE1F), (0xFE30, 0xFE4F), (0xFF01, 0xFFEE)]
        for first, last in blocks:
            for code in range(first, last + 1):
                if unicodedata.name(chr(code), ""):
                    found = sum(bool(pattern.match(chr(code))) for pattern in classes)
                    self.assertEqual(found, 1, f"U+{code:04X} {unicodedata.name(chr(code))}")

    def test_no_character_of_another_script_is_in_a_class(self) -> None:
        for character in "aé’“”—…αЖ٣אक①☆≥":
            self.assertFalse(east_asian.has_east_asian(character), character)

    def test_unspaced_characters_are_chinese_and_japanese_with_their_marks(self) -> None:
        self.assertTrue(all(map(is_unspaced, "数ー，（︒")))
        self.assertFalse(any(map(is_unspaced, "한aβ—")))

    def test_a_few_words_from_right_to_left_do_not_make_a_text(self) -> None:
        self.assertTrue(mostly_right_to_left("تدرس هذه الورقة GDP 2020"))
        self.assertTrue(mostly_right_to_left("שכר המינימום"))
        for text in ("The word الأجور means wages.", "数据", "", "12.5"):
            self.assertFalse(mostly_right_to_left(text), text)


class OtherTextIsUnchangedTests(unittest.TestCase):
    TEXTS = ("The effect is 0.05  (s.e. 0.02).", "labor-\nmarket", "Table 1, col. 3", "Élasticité à la\nmarge", "")

    def test_text_without_these_characters_gets_the_old_answer(self) -> None:
        for text in self.TEXTS:
            self.assertEqual(running_text(text), " ".join(text.split()))
            self.assertEqual(word_count(text), len(text.split()))
            self.assertEqual(columns(text), len(text))
            self.assertEqual(one_width(text), text)
            self.assertEqual(place_in_english(text), text)
            self.assertEqual(join_lines(text), text.replace("\n", " "))
            self.assertEqual(one_line(text), " ".join(text.split()))
        self.assertEqual(with_full_stop("See [Table 1.]"), "See [Table 1.].")

    def test_the_language_of_a_paper(self) -> None:
        for text, expected in (
            ("本文研究数字金融。References: Smith (2020)", True), ("본 연구는 환율을 다룬다. OLS", True),
            ("The term 户口 means household registration.", False), ("", False),
        ):
            self.assertEqual(mostly_east_asian(text), expected, text)


class PassageTests(unittest.TestCase):
    def test_a_space_beside_a_chinese_character_says_nothing(self) -> None:
        self.assertEqual(running_text("数字金融 对企业\n创新 DID 模型"), "数字金融对企业创新DID模型")

    def test_a_space_beside_a_quoted_chinese_word_says_nothing(self) -> None:
        self.assertEqual(running_text("缩小“数字鸿沟”\n“十三五”\n2016年"), "缩小“数字鸿沟”“十三五”2016年")
        self.assertEqual(running_text("采用 GMM\n“系统”估计"), "采用GMM“系统”估计")
        self.assertEqual(running_text("the “digital divide” in"), "the “digital divide” in")

    def test_a_whole_phrase_may_touch_a_chinese_character(self) -> None:
        for phrase, text, expected in (
            ("Table 1", "如Table 1所示", True), ("Table 1", "Table 10", False), ("聚类", "DID聚类标准误", True), ("GDP", "GDPs", False),
        ):
            self.assertEqual(bool(re.search(whole_phrase(phrase), text)), expected, text)

    def test_a_korean_space_counts(self) -> None:
        self.assertNotEqual(running_text("경제 주체는"), running_text("경제주체는"))

    def test_lines_meet_as_their_script_wants(self) -> None:
        self.assertEqual(join_lines("数字金融对企业\n创新的影响"), "数字金融对企业创新的影响")
        self.assertEqual(join_lines("한국 경제\n성장"), "한국 경제 성장")
        self.assertEqual(join_lines("第一段。\n\n第二段。"), "第一段。\n\n第二段。")
        self.assertEqual(join_lines("采用 DID\n“营改增”"), "采用 DID“营改增”")
        self.assertEqual(one_line("增加约 12.5%，对企\r\n业创新"), "增加约 12.5%，对企业创新")

    def test_an_english_passage_keeps_the_space_beside_a_chinese_word(self) -> None:
        self.assertEqual(join_lines("the reform of the\n户口 system"), "the reform of the 户口 system")
        self.assertEqual(join_lines("the product 〈x, y〉\nis zero"), "the product 〈x, y〉 is zero")
        self.assertEqual(
            join_lines("The title of the paper, “数字金融与\n企业创新”,\nis too long"), "The title of the paper, “数字金融与企业创新”, is too long",
        )

    def test_a_range_may_be_divided_at_its_dash(self) -> None:
        for lines in ("基于2011—\n2020年", "基于2011\n—2020年", "2011~\n2020년 자료", "5%\n~10% 상승"):
            whole = lines.replace("\n", "")
            self.assertEqual(join_lines(lines), whole)
            self.assertEqual(running_text(lines), whole)
        self.assertEqual(join_lines("系数 — 0.5"), "系数 — 0.5")

    def test_width_changes_no_position(self) -> None:
        text = "表１，（３）列　⼯业︑产业︒"
        self.assertEqual(one_width(text), "表1,(3)列 工业、产业。")
        self.assertEqual(len(one_width(text)), len(text))
        self.assertEqual(whole_letters(one_width("ﾊﾟﾈﾙ｡")), "パネル。")

    def test_long_runs_of_one_kind_take_no_time(self) -> None:
        start = time.process_time()
        for text in ("数" + " " * 50_000 + "1", "a" + " " * 50_000 + "b"):
            self.assertEqual(one_line(text), " ".join(text.split()))
            place_in_english(text)
        for text in ("一、" * 5_000, "数" + "1" * 10_000, "数" + "1." * 5_000):
            place_in_english(text)
        self.assertEqual(with_full_stop("a" + "“" * 100_000)[-1], ".")
        self.assertLess(time.process_time() - start, 2)


class CountingTests(unittest.TestCase):
    def test_letters_without_signs_and_other_scripts(self) -> None:
        self.assertEqual(east_asian_letters("数字金融，データ 한국 DID（1）"), 9)

    def test_two_unspaced_characters_are_a_word(self) -> None:
        self.assertEqual(word_count("数字金融与企业创新"), 5)
        self.assertEqual(word_count("使用DID模型"), 3)
        self.assertEqual(word_count("환율과 수출"), 2)

    def test_real_titles_pass_and_fragments_do_not(self) -> None:
        for title in ("数字金融与企业创新", "货币政策", "GDP增长", "環境規制と企業の生産性", "환율과 수출", "통화정책", "Trade and Growth"):
            self.assertFalse(title_problem(title), title)
        for title in ("摘要", "通貨", "서론", "Trade", "Growth", "A = B + C_t", "", "数" * 241):
            self.assertTrue(title_problem(title), title)


class SentenceTests(unittest.TestCase):
    def test_a_full_stop_follows_the_script(self) -> None:
        self.assertEqual(with_full_stop("结果见表1"), "结果见表1。")
        self.assertEqual(with_full_stop("The paper says “影响”"), "The paper says “影响”.")
        for quotation in ("“边界处的均衡行动不唯一”", '"边界处的均衡行动不唯一"', "《数字普惠金融与企业创新》", "『資本と労働の代替』"):
            self.assertEqual(with_full_stop(f"Explain {quotation}"), f"Explain {quotation}.")
        for text in ("结果稳健。", "结果稳健吗？", "他说：“稳健。”", "Robust.", ""):
            self.assertEqual(with_full_stop(text), text)


class PlaceTests(unittest.TestCase):
    def test_places_in_english(self) -> None:
        for written, english in {
            "第三节，第2段": "section 3, paragraph 2", "第3章第2节": "section 3.2, section 2", "附表A1": "appendix table A1",
            "<표 1>": "table 1", "[그림 1]": "figure 1", "図 2": "figure 2", "第1表": "table 1", "式（3）": "equation (3)",
            "第三至五页": "page 3-5", "第十二节": "section 12", "제3절 2문단": "section 3, paragraph 2", "三、研究设计": "section 3, 研究设计",
            "p. 4, 第3节": "p. 4, section 3", "付録": "appendix", "附录二": "appendix 2", "附录一般说明": "appendix 一般说明",
            "<부표 1>": "appendix table 1", "〈표 Ⅳ-1〉": "table IV-1", "그림 Ⅱ": "figure II", "제Ⅲ장": "section III",
            "Ⅲ. 실증분석": "section III, 실증분석", "(4)式": "equation (4)",
            "图1A": "figure 1A", "图1A股收益": "figure 1 A股收益", "第三章，第二节": "section 3.2, section 2",
            "第一百二十页": "第一百二十页",
            "第5—6页": "page 5-6", "表3—1": "table 3-1", "第(6)式": "equation (6)",
            "參、實證結果": "section 3, 實證結果", "第伍章": "section 5", "圖參照": "圖參照",
            "要約": "abstract", "補論1": "appendix 1",
            "第2页至第4页": "page 2-4", "第2節から第4節": "section 2-4", "제2절부터 제4절까지": "section 2-4",
            "式（1）～（3）": "equation (1)-(3)", "第2章第2节至第4节": "section 2.2-2.4, section 2-4",
            "第2章第2～4节": "section 2.2-2.4, section 2-4", "제2장 제2절부터 제4절까지": "section 2.2-2.4, section 2-4",
            "第2页，第4页": "page 2, page 4",
        }.items():
            self.assertEqual(place_in_english(written), english)

    def test_a_word_that_only_looks_like_a_place_is_none(self) -> None:
        for text in ("代表3", "2段階最小二乗法"):
            self.assertEqual(place_in_english(text), text)


class TypesettingTests(unittest.TestCase):
    def test_line_breaks(self) -> None:
        for before, after in ("业创", "用D", "D模", "。企", "한국"):
            self.assertTrue(may_break(before, after), before + after)
        for before, after in ("业。", "（企", "ータ"[::-1], "——", "ab", "。”"):
            self.assertFalse(may_break(before, after), before + after)

    def test_characters_of_a_pdf_text_layer_become_printable(self) -> None:
        for text, printed in {
            unicodedata.normalize("NFD", "한국 경제"): "한국 경제", "か\u3099": "が", "⼯資": "工資", "⻓期⻛险": "长期风险", "葛\U000e0100城": "葛城",
            "Cle\u0301ment": "Cle\u0301ment", "Trade": "Trade",
        }.items():
            self.assertEqual(printable_form(text), printed)

    def test_a_missing_letter_is_an_error_and_a_missing_sign_a_note(self) -> None:
        self.assertEqual(missing_characters("report.md, EMP-01", ""), ("", ""))
        error, note = missing_characters("report.md, EMP-01", "ก㊙ก")
        self.assertEqual(error, (
            "report.md, EMP-01: the PDF cannot show ก (U+0E01); "
            "quote a passage without it, and in your own sentences write it in Latin letters"
        ))
        self.assertEqual(note, "report.md, EMP-01: the PDF cannot show ㊙ (U+3299); write this in words")
        self.assertIn("ฃ (U+0E03), ค (U+0E04), ฅ (U+0E05), and 1 more;", missing_characters("", "กขฃคฅฆ")[0])
        for letter in "صש":
            self.assertIn("Arabic and Hebrew are not supported", missing_characters("", letter)[0])

    def test_language_of_a_run(self) -> None:
        for run, language in {
            "显示": "hans", "数据": "", "產業": "hant", "這們": "", "国際貿易": "ja", "データ": "ja", "환율": "ko", "人口": "", "Trade": "",
        }.items():
            self.assertEqual(script_of(run), language, run)

    def test_the_report_decides_for_shared_characters(self) -> None:
        self.assertEqual(main_script(["人口 and 数据显示", "人口"]), "hans")
        self.assertEqual(main_script(["人口", "企業データの分析"]), "ja")
        self.assertEqual(main_script(["人口"]), "hans")
        self.assertEqual(main_script(["企業"]), "hant")

    def test_space_between_two_characters(self) -> None:
        for space, pairs in {
            0.16: ("用D", "3年", "系x", "デA"), -0.35: ("》（", "，《", "）。", "』」", "（《"),
            0.0: ("创新", "ab", "한D", "用，", "（企", "企）", "。“", "——"),
        }.items():
            for before, after in pairs:
                self.assertEqual(east_asian.space_between(before, after), space, before + after)


if __name__ == "__main__":
    unittest.main()

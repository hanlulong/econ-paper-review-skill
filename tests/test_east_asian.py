from __future__ import annotations

import re
import sys
import unicodedata
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "econ-review" / "scripts"))

import east_asian  # noqa: E402
from east_asian import (  # noqa: E402
    columns, east_asian_letters, is_unspaced, join_lines, join_sentences, main_script, may_break, mostly_right_to_left,
    one_width, place_in_english, rare, running_text, script_of, title_problem, with_full_stop, word_count,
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


class PassageTests(unittest.TestCase):
    def test_a_space_beside_a_chinese_character_says_nothing(self) -> None:
        self.assertEqual(running_text("数字金融 对企业\n创新 DID 模型"), "数字金融对企业创新DID模型")

    def test_a_korean_space_counts(self) -> None:
        self.assertNotEqual(running_text("경제 주체는"), running_text("경제주체는"))

    def test_lines_meet_as_their_script_wants(self) -> None:
        self.assertEqual(join_lines("数字金融对企业\n创新的影响"), "数字金融对企业创新的影响")
        self.assertEqual(join_lines("한국 경제\n성장"), "한국 경제 성장")
        self.assertEqual(join_lines("第一段。\n\n第二段。"), "第一段。\n\n第二段。")

    def test_width_changes_no_position(self) -> None:
        text = "表１，（３）列　⼯业︑产业︒"
        self.assertEqual(one_width(text), "表1,(3)列 工业、产业。")
        self.assertEqual(len(one_width(text)), len(text))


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
        for text in ("结果稳健。", "结果稳健吗？", "他说：“稳健。”", "Robust.", ""):
            self.assertEqual(with_full_stop(text), text)

    def test_only_two_chinese_sentences_touch(self) -> None:
        self.assertEqual(join_sentences(["增加变量。", "报告标准误。"]), "增加变量。报告标准误。")
        self.assertEqual(join_sentences(["增加变量。", "See Table 1.", "说明。"]), "增加变量。 See Table 1. 说明。")


class PlaceTests(unittest.TestCase):
    def test_places_in_english(self) -> None:
        for written, english in {
            "第三节，第2段": "section 3, paragraph 2", "第3章第2节": "section 3.2, section 2", "附表A1": "appendix table A1",
            "<표 1>": "table 1", "[그림 1]": "figure 1", "図 2": "figure 2", "第1表": "table 1", "式（3）": "equation (3)",
            "第三至五页": "page 3-5", "第十二节": "section 12", "제3절 2문단": "section 3, paragraph 2", "三、研究设计": "section 3, 研究设计",
            "p. 4, 第3节": "p. 4, section 3", "付録": "appendix",
            "參、實證結果": "section 3, 實證結果", "第伍章": "section 5", "圖參照": "圖參照",
            "要約": "abstract", "補論1": "appendix 1",
        }.items():
            self.assertEqual(place_in_english(written), english)

    def test_a_word_that_ends_in_the_sign_for_table_is_no_table(self) -> None:
        self.assertEqual(place_in_english("代表3"), "代表3")


class TypesettingTests(unittest.TestCase):
    def test_line_breaks(self) -> None:
        for before, after in ("业创", "用D", "D模", "。企", "한국"):
            self.assertTrue(may_break(before, after), before + after)
        for before, after in ("业。", "（企", "ータ"[::-1], "——", "ab", "。”"):
            self.assertFalse(may_break(before, after), before + after)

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

    def test_rare_characters(self) -> None:
        self.assertTrue(rare("镕", "hans"))
        self.assertFalse(rare("企", "hans"))
        self.assertFalse(rare("。", "hans"))


if __name__ == "__main__":
    unittest.main()

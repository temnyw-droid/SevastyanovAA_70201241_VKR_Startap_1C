#!/usr/bin/env python3
"""Проверки правил подсчёта логических строк BSL."""

import unittest

from tools.count_bsl import classify_line, count_text


class LineClassificationTests(unittest.TestCase):
    def test_blank(self):
        self.assertEqual(classify_line(" \t "), "blank")

    def test_comment(self):
        self.assertEqual(classify_line("  // Пояснение"), "comment")

    def test_directive(self):
        self.assertEqual(classify_line(" #Если Сервер Тогда"), "directive")

    def test_control_only(self):
        self.assertEqual(classify_line(" ; { } "), "control")

    def test_code_with_trailing_comment(self):
        self.assertEqual(classify_line("Значение = 1; // комментарий"), "logical")

    def test_query_line(self):
        self.assertEqual(classify_line("|Проекты.Ссылка КАК Проект"), "logical")

    def test_block_end(self):
        self.assertEqual(classify_line("КонецЕсли;"), "logical")

    def test_counters(self):
        text = "\n".join(
            [
                "",
                "// Комментарий",
                "#Область Служебные",
                ";",
                "Процедура Проверить()",
                "Значение = 1; // комментарий",
                "КонецПроцедуры",
            ]
        )
        result = count_text(text)
        self.assertEqual(result["physical"], 7)
        self.assertEqual(result["blank"], 1)
        self.assertEqual(result["comment"], 1)
        self.assertEqual(result["directive"], 1)
        self.assertEqual(result["control"], 1)
        self.assertEqual(result["logical"], 3)


if __name__ == "__main__":
    unittest.main()

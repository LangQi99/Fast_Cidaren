import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from answer_questions.answer_questions import answer, random_answer


class RandomAnswerTests(unittest.TestCase):
    def test_choice_question_returns_random_option_index(self):
        public_info = SimpleNamespace(exam={
            "options": [
                {"content": "first"},
                {"content": "second"},
                {"content": "third"},
            ]
        })

        with patch("answer_questions.answer_questions.random.randrange", return_value=2):
            self.assertEqual(random_answer(public_info, 15), 2)
            self.assertEqual(answer(public_info, 15, random_mode=True), 2)

    def test_related_words_returns_one_random_index_per_relation(self):
        public_info = SimpleNamespace(exam={
            "stem": {"remark": [{"relation": "first"}, {"relation": "second"}]},
            "options": [{"content": "a"}, {"content": "b"}, {"content": "c"}],
        })

        with patch("answer_questions.answer_questions.random.randrange", side_effect=[0, 2]):
            self.assertEqual(random_answer(public_info, 31), {"first": 0, "second": 2})

    def test_fill_in_phrase_uses_number_of_template_slots(self):
        public_info = SimpleNamespace(exam={
            "stem": {"content": "We _ _."},
            "options": [{"content": "word"}, {"content": "phrase"}],
        })

        with patch("answer_questions.answer_questions.random.choice", side_effect=["word", "phrase"]):
            self.assertEqual(random_answer(public_info, 32), "word,phrase")

    def test_sentence_question_uses_valid_nested_answer_tag_format(self):
        public_info = SimpleNamespace(exam={
            "options": [
                {"content": "one", "answer_tag": "0", "sub_options": None},
                {
                    "content": "two",
                    "answer_tag": "1",
                    "sub_options": [{"content": "sub", "answer_tag": 2}],
                },
            ]
        })

        with patch("answer_questions.answer_questions.random.choice", side_effect=[
                public_info.exam["options"][1],
                public_info.exam["options"][1]["sub_options"][0],
        ]):
            self.assertEqual(random_answer(public_info, 41), "12")

    def test_word_completion_uses_matching_prefix_and_length(self):
        public_info = SimpleNamespace(
            exam={"w_tip": "ca", "w_lens": [6], "options": []},
            word_list=["candle", "cannot", "dog"],
        )

        with patch("answer_questions.answer_questions.random.choice", return_value="cannot") as choose:
            self.assertEqual(random_answer(public_info, 51), "cannot")
        choose.assert_called_once_with(["candle", "cannot"])

    def test_multi_blank_completion_returns_json_list(self):
        public_info = SimpleNamespace(
            exam={
                "stem": {"content": "{ca} and {do}"},
                "w_lens": [6, 3],
                "options": [],
            },
            word_list=["candle", "cannot", "dog", "dove"],
        )

        with patch("answer_questions.answer_questions.random.choice", side_effect=["candle", "dog"]):
            self.assertEqual(json.loads(random_answer(public_info, 73)), ["candle", "dog"])


if __name__ == "__main__":
    unittest.main()

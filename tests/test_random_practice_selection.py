import unittest
from types import SimpleNamespace
from unittest.mock import patch

import main
from log.log import Log


class RandomPracticeSelectionTests(unittest.TestCase):
    def test_completed_practice_selects_only_unmastered_words_before_retry(self):
        public_info = SimpleNamespace(
            get_word_list_result={},
            course_id="course",
            task_id=42,
            word_list=[],
        )
        worker = main.TaskWorker(
            [],
            public_info=public_info,
            random_answer_mode=True,
        )
        worker.current_index = 1
        worker.current_total = 1
        worker.current_task_name = "练习任务"

        with patch("main.get_unit_words"), \
                patch("main.handle_word_result"), \
                patch("main.select_unmastered_words", return_value=0) as select_words, \
                patch("main.get_exam") as get_exam, \
                patch("main.main", SimpleNamespace(logger=Log("random-practice-selection-test").logger),
                      create=True):
            worker.complete_practice("unit", progress=100, task_id=42)

        select_words.assert_called_once_with(public_info, 42)
        get_exam.assert_not_called()
        self.assertTrue(worker.no_wrong_words)


if __name__ == "__main__":
    unittest.main()

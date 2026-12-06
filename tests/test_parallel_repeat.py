import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import main
from log.log import Log


class ParallelRepeatTests(unittest.TestCase):
    def test_loop_retries_only_tasks_below_100_until_all_are_perfect(self):
        scores_by_task = {1: [100], 2: [92, 100]}
        calls_by_task = {1: 0, 2: 0}
        calls_lock = threading.Lock()

        def complete_test(worker, task):
            worker.public_info.task_id = task["task_id"]

        def get_score(public_info):
            with calls_lock:
                task_id = public_info.task_id
                calls_by_task[task_id] += 1
                scores = scores_by_task[task_id]
                return scores[min(calls_by_task[task_id] - 1, len(scores) - 1)]

        public_info = SimpleNamespace(task_id=None)
        tasks = [
            {"task_id": 1, "task_name": "满分任务", "progress": 100, "score": 100},
            {"task_id": 2, "task_name": "待提分任务", "progress": 100, "score": 92},
        ]
        worker = main.TaskWorker(
            tasks,
            batch_mode=True,
            public_info=public_info,
            parallel_mode=True,
            repeat_until_perfect=True,
        )

        with patch.object(main.TaskWorker, "complete_test", complete_test), \
                patch.object(main, "get_task_score", get_score), \
                patch.object(main, "main", SimpleNamespace(logger=Log("parallel-repeat-test").logger),
                             create=True):
            worker._run_parallel()

        self.assertEqual(calls_by_task, {1: 0, 2: 2})

    def test_random_answer_mode_is_passed_to_each_retry_worker(self):
        worker_modes = []
        public_info = SimpleNamespace(task_id=None)

        def complete_test(worker, task):
            worker_modes.append(worker.random_answer_mode)
            worker.public_info.task_id = task["task_id"]

        worker = main.TaskWorker(
            [{"task_id": 1, "task_name": "随机任务", "score": 95}],
            batch_mode=True,
            public_info=public_info,
            parallel_mode=True,
            repeat_until_perfect=True,
            random_answer_mode=True,
        )

        with patch.object(main.TaskWorker, "complete_test", complete_test), \
                patch.object(main, "get_task_score", return_value=100), \
                patch.object(main, "main", SimpleNamespace(logger=Log("random-repeat-test").logger),
                             create=True):
            worker._run_parallel()

        self.assertEqual(worker_modes, [True])

    def test_random_retry_stops_when_no_unmastered_words_remain(self):
        complete_calls = []
        public_info = SimpleNamespace(task_id=None)
        task = {"task_id": 1, "task_name": "没有错词", "score": 99}
        worker = main.TaskWorker(
            [task],
            batch_mode=True,
            public_info=public_info,
            parallel_mode=True,
            repeat_until_perfect=True,
            random_answer_mode=True,
        )
        summaries = []
        worker.batch_finished.connect(summaries.append)

        def complete_test(child, task_info):
            complete_calls.append(task_info["task_id"])
            child.public_info.task_id = task_info["task_id"]
            child.no_wrong_words = True

        with patch.object(main.TaskWorker, "complete_test", complete_test), \
                patch.object(main, "get_task_score", return_value=99), \
                patch.object(main, "main", SimpleNamespace(logger=Log("no-wrong-words-test").logger),
                             create=True):
            worker._run_parallel()

        self.assertEqual(complete_calls, [1])
        self.assertIn("没有未满分词条可选", summaries[0])


if __name__ == "__main__":
    unittest.main()

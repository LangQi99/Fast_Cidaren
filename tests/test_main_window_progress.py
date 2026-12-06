from pathlib import Path
from types import SimpleNamespace
import unittest
from contextlib import nullcontext
from unittest.mock import patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QTableWidgetItem

from publicInfo.publicInfo import PublicInfo
from view.main_window import TaskListRefreshWorker, UiMainWindow


class MainWindowProgressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.root = Path(__file__).resolve().parents[1]

    def setUp(self):
        self.public_info = PublicInfo(str(self.root))
        logger = SimpleNamespace(warning=lambda message: None, info=lambda message: None)
        self.window = UiMainWindow(self.public_info, str(self.root), logger, object)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.close()

    def test_window_can_toggle_fullscreen(self):
        self.assertGreaterEqual(self.window.minimumWidth(), 980)
        self.assertGreaterEqual(self.window.minimumHeight(), 650)

        self.window.action_fullscreen.trigger()
        self.app.processEvents()
        self.assertTrue(self.window.isFullScreen())

        self.window.action_fullscreen.trigger()
        self.app.processEvents()
        self.assertFalse(self.window.isFullScreen())

    def test_parallel_progress_and_task_scores_update_live(self):
        tasks = [
            {"task_name": "第一课", "task_id": 1, "score": 92},
            {"task_name": "第二课", "task_id": 2, "score": "87.5"},
        ]
        self.public_info.task_list = tasks
        for row, task in enumerate(tasks):
            self.window.task_list.insertRow(row)
            item = QTableWidgetItem(task["task_name"])
            item.setData(Qt.ItemDataRole.UserRole, task)
            self.window.task_list.setItem(row, 1, item)
            self.window.task_list.setItem(row, 3, QTableWidgetItem(str(task["score"])))

        self.window._update_total_score()
        self.assertEqual(self.window.total_score_label.text(), "总分：179.5（已获取 2/2 项）")

        self.window._prepare_task_progress(tasks, parallel=True)
        self.window.update_progress("4/10|3|1|0|2/2|第二课")
        progress = self.window.task_progress_table.cellWidget(1, 1)
        self.assertEqual((progress.value(), progress.maximum()), (4, 10))
        self.assertIn("正确 3", self.window.task_progress_table.item(1, 2).text())

        self.window.on_task_score("2|2|第二课|95")
        self.assertEqual(self.window.total_score_label.text(), "总分：187（已获取 2/2 项）")
        self.assertEqual(self.public_info.task_list[1]["score"], 95)

    def test_running_tasks_keep_task_list_scrollable_and_show_cycle_state(self):
        self.window.set_ui_enabled(False)
        self.assertTrue(self.window.task_list.isEnabled())
        self.assertFalse(self.window.parallel_all_start.isEnabled())
        self.assertFalse(self.window.parallel_until_perfect_start.isEnabled())
        self.assertFalse(self.window.random_answer_start.isEnabled())
        self.assertTrue(self.window.stop_task.isEnabled())

        self.window._prepare_task_progress([{"task_name": "循环课"}], parallel=True)
        self.window.on_task_notice("[1/1] 第 2 轮开始执行：循环课")
        self.assertEqual(self.window.task_progress_table.item(0, 2).text(), "第 2 轮开始执行：循环课")
        self.assertEqual(self.window.task_progress_table.cellWidget(0, 1).value(), 0)

    def test_periodic_refresh_worker_fetches_latest_task_list_off_ui_thread(self):
        worker = TaskListRefreshWorker(self.public_info)
        refreshed = []
        worker.task_list_ready.connect(refreshed.append)

        def fetch_page(public_info, page):
            self.assertEqual(page, 1)
            public_info.task_total_count = 1

        def load_tasks(public_info):
            public_info.task_list = [{"task_id": 7, "task_name": "刷新任务", "score": 88}]

        with patch("view.main_window.requests.isolated_session_context", return_value=nullcontext()), \
                patch("view.main_window.get_class_task", side_effect=fetch_page) as fetch, \
                patch("view.main_window.get_all_task", side_effect=load_tasks):
            worker.run()

        fetch.assert_called_once()
        self.assertEqual(refreshed, [[{"task_id": 7, "task_name": "刷新任务", "score": 88}]])


if __name__ == "__main__":
    unittest.main()

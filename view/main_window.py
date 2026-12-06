import copy
import os
import sys
import subprocess
import threading
import time
from decimal import Decimal, InvalidOperation

try:
    import winsound
except ImportError:
    winsound = None
from playsound import playsound

from PyQt6.QtGui import QAction, QIcon
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtWidgets import QMainWindow, QApplication, QMessageBox

import api.request_header as requests
import view.setting, view.introduce, view.error
from api.login import verify_token
from api.main_api import get_class_task
from util.basic_util import get_all_task, check_task_window, format_task_time
from publicInfo.publicInfo import PublicInfo
from api.geuuid import get_uuid


class TaskListRefreshWorker(QtCore.QThread):
    task_list_ready = QtCore.pyqtSignal(object)
    refresh_error = QtCore.pyqtSignal(str)

    def __init__(self, public_info):
        super().__init__()
        self.public_info = copy.deepcopy(public_info)

    def run(self):
        try:
            self.public_info.class_task = []
            with requests.isolated_session_context():
                page = 1
                get_class_task(self.public_info, page)
                while self.public_info.task_total_count > page * 10:
                    page += 1
                    get_class_task(self.public_info, page)
                get_all_task(self.public_info)
            self.task_list_ready.emit(self.public_info.task_list)
        except Exception as e:
            self.refresh_error.emit(str(e))


class UiMainWindow(QMainWindow):
    output = "软件初始化成功！"

    def __init__(self, public_info, root_path, main_logger, task_worker_class):
        super(UiMainWindow, self).__init__()
        self.public_info = public_info
        self.root_path = root_path
        self.main_logger = main_logger
        self.task_worker_class = task_worker_class
        self.token = ''
        self.task_worker = None
        self._batch_mode = False
        self._parallel_mode = False
        self._progress_rows = {}
        self._progress_stats = {}
        self._task_list_refresh_worker = None
        self.setupUi(self)
        self._task_state_timer = QtCore.QTimer(self)
        self._task_state_timer.setInterval(30000)
        self._task_state_timer.timeout.connect(self._refresh_periodically)

    def setupUi(self, MainWindow):
        MainWindow.setObjectName("MainWindow")
        MainWindow.setMinimumSize(980, 650)
        MainWindow.resize(1280, 850)
        icon_path = os.path.join(self.root_path, 'assets', 'icon.ico')
        if os.path.exists(icon_path):
            MainWindow.setWindowIcon(QIcon(icon_path))
        self.centralwidget = QtWidgets.QWidget(parent=MainWindow)
        self.centralwidget.setObjectName("centralwidget")
        self.main_layout = QtWidgets.QVBoxLayout(self.centralwidget)
        self.main_layout.setContentsMargins(14, 12, 14, 12)
        self.main_layout.setSpacing(8)

        login_row = QtWidgets.QHBoxLayout()
        self.label = QtWidgets.QLabel(parent=self.centralwidget)
        self.token_input = QtWidgets.QLineEdit(parent=self.centralwidget)
        self.token_input.setMinimumWidth(280)
        self.login = QtWidgets.QPushButton(parent=self.centralwidget)
        self.login.clicked.connect(self.token_login)
        self.btn_get_token = QtWidgets.QPushButton(parent=self.centralwidget)
        self.btn_get_token.clicked.connect(self.open_builtin_token_dialog)
        login_row.addWidget(self.label)
        login_row.addWidget(self.token_input, 1)
        login_row.addWidget(self.login)
        login_row.addWidget(self.btn_get_token)
        self.main_layout.addLayout(login_row)

        self.warn_info = QtWidgets.QLabel(parent=self.centralwidget)
        self.main_layout.addWidget(self.warn_info)
        user_row = QtWidgets.QHBoxLayout()
        self.label_4 = QtWidgets.QLabel(parent=self.centralwidget)
        self.user_info = QtWidgets.QLabel(parent=self.centralwidget)
        user_row.addWidget(self.label_4)
        user_row.addWidget(self.user_info, 1)
        self.main_layout.addLayout(user_row)

        self.label_6 = QtWidgets.QLabel(parent=self.centralwidget)
        self.formLayoutWidget = QtWidgets.QWidget(parent=self.centralwidget)
        self.formLayout = QtWidgets.QHBoxLayout(self.formLayoutWidget)
        self.formLayout.setContentsMargins(0, 0, 0, 0)
        self.learn_task = QtWidgets.QRadioButton(parent=self.formLayoutWidget)
        self.learn_task.setChecked(True)
        self.learn_task.clicked.connect(self.get_task_list)
        self.test_task = QtWidgets.QRadioButton(parent=self.formLayoutWidget)
        self.test_task.clicked.connect(self.get_task_list)
        self.formLayout.addWidget(self.learn_task)
        self.formLayout.addWidget(self.test_task)

        task_filter_row = QtWidgets.QHBoxLayout()
        task_filter_row.addWidget(self.label_6)
        task_filter_row.addWidget(self.formLayoutWidget)
        task_filter_row.addStretch(1)
        self.task_heading_label = QtWidgets.QLabel("任务列表", parent=self.centralwidget)
        self.task_heading_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.total_score_label = QtWidgets.QLabel("总分：0（已获取 0/0 项）", parent=self.centralwidget)
        self.total_score_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #176b3a;")
        task_heading = QtWidgets.QHBoxLayout()
        task_heading.addWidget(self.task_heading_label)
        task_heading.addStretch(1)
        task_heading.addWidget(self.total_score_label)

        self.task_list = QtWidgets.QTableWidget(parent=self.centralwidget)
        self.task_list.setColumnCount(4)
        self.task_list.setHorizontalHeaderLabels(["", "任务名称", "进度", "得分"])
        self.task_list.verticalHeader().setVisible(False)
        self.task_list.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.task_list.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.task_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.task_list.setShowGrid(False)
        self.task_list.setWordWrap(False)
        self.task_list.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        header = self.task_list.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.task_radio_group = QtWidgets.QButtonGroup(self)
        self.task_radio_group.setExclusive(True)
        self.task_list.itemClicked.connect(self._on_task_item_clicked)
        self.task_list.installEventFilter(self)

        self.start_task = QtWidgets.QPushButton(parent=self.centralwidget)
        self.start_task.clicked.connect(self.start)
        self.batch_start = QtWidgets.QPushButton("一键刷题", parent=self.centralwidget)
        self.batch_start.clicked.connect(self.start_batch)
        self.parallel_batch_start = QtWidgets.QPushButton("并行一键刷题", parent=self.centralwidget)
        self.parallel_batch_start.clicked.connect(self.start_parallel_batch)
        self.parallel_all_start = QtWidgets.QPushButton("并行一键全部刷题", parent=self.centralwidget)
        self.parallel_all_start.clicked.connect(self.start_parallel_all)
        self.parallel_until_perfect_start = QtWidgets.QPushButton(
            "循环并行一键全部刷题", parent=self.centralwidget)
        self.parallel_until_perfect_start.clicked.connect(self.start_parallel_until_perfect)
        self.random_answer_start = QtWidgets.QPushButton("随机答题", parent=self.centralwidget)
        self.random_answer_start.clicked.connect(self.start_random_answer)
        self.stop_task = QtWidgets.QPushButton(parent=self.centralwidget)
        self.stop_task.clicked.connect(self.stop_current_task)
        self.stop_task.setEnabled(False)
        self.progress_toggle_button = QtWidgets.QPushButton("显示进度", parent=self.centralwidget)
        self.progress_toggle_button.clicked.connect(self.toggle_task_progress)
        task_actions = QtWidgets.QVBoxLayout()
        primary_actions = QtWidgets.QHBoxLayout()
        primary_actions.addWidget(self.start_task)
        primary_actions.addWidget(self.batch_start)
        primary_actions.addWidget(self.parallel_batch_start)
        primary_actions.addStretch(1)
        secondary_actions = QtWidgets.QHBoxLayout()
        secondary_actions.addWidget(self.parallel_all_start)
        secondary_actions.addWidget(self.parallel_until_perfect_start)
        secondary_actions.addWidget(self.random_answer_start)
        secondary_actions.addWidget(self.stop_task)
        secondary_actions.addWidget(self.progress_toggle_button)
        secondary_actions.addStretch(1)
        task_actions.addLayout(primary_actions)
        task_actions.addLayout(secondary_actions)

        task_panel = QtWidgets.QWidget(self.centralwidget)
        task_panel_layout = QtWidgets.QVBoxLayout(task_panel)
        task_panel_layout.setContentsMargins(0, 0, 0, 0)
        task_panel_layout.setSpacing(6)
        task_panel_layout.addLayout(task_filter_row)
        task_panel_layout.addLayout(task_heading)
        task_panel_layout.addWidget(self.task_list, 1)
        task_panel_layout.addLayout(task_actions)

        self.label_3 = QtWidgets.QLabel(parent=self.centralwidget)
        self.output_info = QtWidgets.QTextBrowser(parent=self.centralwidget)
        self.output_info.setObjectName("textBrowser")
        self.follow_output = QtWidgets.QRadioButton(parent=self.centralwidget)
        self.follow_output.setChecked(True)
        output_panel = QtWidgets.QWidget(self.centralwidget)
        output_panel_layout = QtWidgets.QVBoxLayout(output_panel)
        output_panel_layout.setContentsMargins(0, 0, 0, 0)
        output_heading = QtWidgets.QHBoxLayout()
        output_heading.addWidget(self.label_3)
        output_heading.addStretch(1)
        output_heading.addWidget(self.follow_output)
        output_panel_layout.addLayout(output_heading)
        output_panel_layout.addWidget(self.output_info, 1)

        main_splitter = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal, self.centralwidget)
        main_splitter.addWidget(task_panel)
        main_splitter.addWidget(output_panel)
        main_splitter.setStretchFactor(0, 3)
        main_splitter.setStretchFactor(1, 2)

        self.progress_group = QtWidgets.QGroupBox("答题进度", self.centralwidget)
        progress_layout = QtWidgets.QVBoxLayout(self.progress_group)
        progress_summary = QtWidgets.QHBoxLayout()
        self.progress_task_label = QtWidgets.QLabel(parent=self.centralwidget)
        self.progress_task_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.progress_task_label.setStyleSheet("color: #404040; font-weight: bold;")
        self.progress_task_label.setText("")
        self.progress_bar = QtWidgets.QProgressBar(parent=self.centralwidget)
        self.progress_bar.setObjectName("progress_bar")
        self.progress_bar.setValue(0)
        self.progress_label = QtWidgets.QLabel(parent=self.centralwidget)
        self.progress_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.progress_right_label = QtWidgets.QLabel(parent=self.centralwidget)
        self.progress_right_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.progress_right_label.setStyleSheet("color: #2e9e44; font-weight: bold;")
        self.progress_right_label.setText("")
        self.progress_wrong_label = QtWidgets.QLabel(parent=self.centralwidget)
        self.progress_wrong_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.progress_wrong_label.setStyleSheet("color: #d0342c; font-weight: bold;")
        self.progress_wrong_label.setText("")
        self.progress_skip_label = QtWidgets.QLabel(parent=self.centralwidget)
        self.progress_skip_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.progress_skip_label.setStyleSheet("color: #808080; font-weight: bold;")
        self.progress_skip_label.setText("")
        progress_summary.addWidget(self.progress_task_label, 1)
        progress_summary.addWidget(self.progress_bar, 2)
        progress_summary.addWidget(self.progress_label)
        progress_summary.addWidget(self.progress_right_label)
        progress_summary.addWidget(self.progress_wrong_label)
        progress_summary.addWidget(self.progress_skip_label)
        progress_layout.addLayout(progress_summary)
        self.task_progress_table = QtWidgets.QTableWidget(self.progress_group)
        self.task_progress_table.setColumnCount(3)
        self.task_progress_table.setHorizontalHeaderLabels(["任务", "答题进度", "统计 / 状态"])
        self.task_progress_table.verticalHeader().setVisible(False)
        self.task_progress_table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.task_progress_table.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.task_progress_table.setShowGrid(False)
        progress_header = self.task_progress_table.horizontalHeader()
        progress_header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        progress_header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        progress_header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        progress_layout.addWidget(self.task_progress_table, 1)
        self.main_layout.addWidget(main_splitter, 3)
        self.main_layout.addWidget(self.progress_group, 2)
        self.progress_group.hide()
        MainWindow.setCentralWidget(self.centralwidget)
        self.menubar = QtWidgets.QMenuBar(parent=MainWindow)
        self.menubar.setEnabled(True)
        self.menubar.setObjectName("menubar")
        self.menubar.setStyleSheet("""
            QMenuBar {
                background-color: palette(menu);
                color: palette(text);
                border: none;
            }
            QMenuBar::item {
                background: transparent;
                color: palette(text);
            }
            QMenuBar::item:selected {
                background: palette(highlight);
            }
            QMenuBar::item:pressed {
                background: palette(highlight);
            }
            QMenu {
                background-color: palette(menu);
                color: palette(text);
            }
            QMenu::item {
                color: palette(text);
            }
            QMenu::item:selected {
                background-color: palette(highlight);
            }
        """)

        self.menu = QtWidgets.QMenu(parent=self.menubar)
        self.menu.setObjectName("menu")
        self.menu_2 = QtWidgets.QMenu(parent=self.menubar)
        self.menu_2.setObjectName("menu_2")
        MainWindow.setMenuBar(self.menubar)

        self.statusbar = QtWidgets.QStatusBar(parent=MainWindow)
        self.statusbar.setObjectName("statusbar")
        MainWindow.setStatusBar(self.statusbar)
        self.action = QtGui.QAction(parent=MainWindow)
        self.action.setObjectName("action")
        self.action_3 = QtGui.QAction(parent=MainWindow)
        self.action_3.setObjectName("action_3")
        self.action_4 = QtGui.QAction(parent=MainWindow)
        self.action_4.setObjectName("action_4")
        self.action_6 = QtGui.QAction(parent=MainWindow)
        self.action_6.setObjectName("action_6")
        self.action_7 = QtGui.QAction(parent=MainWindow)
        self.action_7.setObjectName("action_7")
        self.menu_get_token = QtWidgets.QMenu(parent=self.menubar)
        self.menu_get_token.setObjectName("menu_get_token")
        self.action_builtin = QtGui.QAction(parent=MainWindow)
        self.action_builtin.setObjectName("action_builtin")
        self.action_third_party = QtGui.QAction(parent=MainWindow)
        self.action_third_party.setObjectName("action_third_party")
        self.action_8 = QtGui.QAction(parent=MainWindow)
        self.action_8.setObjectName("action_8")
        self.action_open_logs = QtGui.QAction(parent=MainWindow)
        self.action_open_logs.setObjectName("action_open_logs")
        self.action_about = QtGui.QAction(parent=MainWindow)
        self.action_about.setObjectName("action_about")
        self.action_fullscreen = QtGui.QAction("切换全屏", parent=MainWindow)
        self.action_fullscreen.setShortcut(QtGui.QKeySequence("F11"))
        self.action_fullscreen.triggered.connect(self.toggle_fullscreen)
        MainWindow.addAction(self.action_fullscreen)
        self.menu.addAction(self.action)
        self.menu.triggered[QAction].connect((self.open_settings))
        self.menu_2.addAction(self.action_4)
        self.menu_2.addSeparator()
        self.menu_2.addAction(self.action_6)
        self.menu_2.addAction(self.action_7)
        self.menu_2.addAction(self.action_about)
        self.menu_2.addSeparator()
        self.menu_2.addMenu(self.menu_get_token)
        self.menu_get_token.addAction(self.action_builtin)
        self.menu_get_token.addAction(self.action_third_party)
        self.action_builtin.triggered.connect(self.open_builtin_token_dialog)
        self.action_third_party.triggered.connect(self.get_token)
        # 注意：不要把 menu_get_token / menu_2 的 triggered 再连到 open_helper 处理「内置」「第三方」。
        # macOS 原生菜单栏下子项不向父菜单冒泡，而 Windows 下会冒泡——两种行为叠加会让同一次点击
        # 打开多个 Token 对话框（每个都会起 mitmdump、抢 8888 端口、改系统代理）。
        # 这两个菜单项只由上面两条 action 的直接连接负责，跨平台行为一致。
        self.action_open_logs.setText("导出日志文件")
        self.menu_2.addAction(self.action_open_logs)
        self.menu_2.addAction(self.action_fullscreen)
        self.menu_2.triggered[QAction].connect((self.open_helper))
        self.menubar.addAction(self.menu.menuAction())
        self.menubar.addAction(self.menu_2.menuAction())
        self.retranslate_ui(MainWindow)
        QtCore.QMetaObject.connectSlotsByName(MainWindow)

    def retranslate_ui(self, MainWindow):
        _translate = QtCore.QCoreApplication.translate
        MainWindow.setWindowTitle(
            _translate("MainWindow", f"EasyCidaren_v{self.public_info.version}（github免费开源，严禁倒卖，作者ularch）"))
        self.output_info.setHtml(_translate("MainWindow", f"<pre>{UiMainWindow.output}</pre>"))
        self.label.setText(_translate("MainWindow", "用户token："))
        self.login.setText(_translate("MainWindow", "登录"))
        self.btn_get_token.setText(_translate("MainWindow", "获取Token"))
        self.label_3.setText(_translate("MainWindow", "输出信息："))
        self.label_4.setText(_translate("MainWindow", "用户信息："))
        self.user_info.setText(_translate("MainWindow", "未获取"))
        self.label_6.setText(_translate("MainWindow", "待完成任务："))
        self.learn_task.setText(_translate("MainWindow", "班级自学任务"))
        self.test_task.setText(_translate("MainWindow", "班级测试任务"))
        self.start_task.setText(_translate("MainWindow", "开始任务"))
        self.stop_task.setText(_translate("MainWindow", "中止任务"))
        self.follow_output.setText(_translate("MainWindow", "随新消息滚动"))
        self.menu.setTitle(_translate("MainWindow", "设置"))
        self.menu_2.setTitle(_translate("MainWindow", "帮助"))
        self.action.setText(_translate("MainWindow", "首选项..."))
        self.action_4.setText(_translate("MainWindow", "使用教程"))
        self.action_6.setText(_translate("MainWindow", "项目首页"))
        self.action_7.setText(_translate("MainWindow", "作者首页"))
        self.menu_get_token.setTitle(_translate("MainWindow", "获取 token"))
        self.action_builtin.setText(_translate("MainWindow", "内置"))
        self.action_third_party.setText(_translate("MainWindow", "第三方"))
        self.action_open_logs.setText(_translate("MainWindow", "导出日志文件"))
        self.action_about.setText(_translate("MainWindow", "关于"))
        self.action_fullscreen.setText(_translate("MainWindow", "切换全屏 (F11)"))

    def toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def eventFilter(self, watched, event):
        if watched is self.task_list and self.task_worker and self.task_worker.isRunning():
            if event.type() in (
                    QtCore.QEvent.Type.MouseButtonPress,
                    QtCore.QEvent.Type.MouseButtonRelease,
                    QtCore.QEvent.Type.MouseButtonDblClick):
                return True
        return super().eventFilter(watched, event)

    def toggle_task_progress(self):
        visible = not self.progress_group.isVisible()
        self.progress_group.setVisible(visible)
        self.progress_toggle_button.setText("隐藏进度" if visible else "显示进度")

    def update_output_info(self, info):
        """
        刷新前端输出信息
        :param info:
        :return:
        """
        self.output = self.output + f"\n{info}"
        self.output_info.setHtml(f"<pre style='white-space:pre-wrap;word-wrap:break-word;'>{self.output}</pre>")
        if self.follow_output.isChecked():
            scrollbar = self.output_info.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())

    def token_login(self):
        """
        登录
        :return:
        """
        self.warn_info.setText("")
        input_text = self.token_input.text()
        if '\n' in input_text:
            self.token = input_text.split('\n')[0].strip()
        else:
            self.token = input_text.strip()
        if self.token == '':
            self.warn_info.setStyleSheet("color: red;")
            self.warn_info.setText("登录失败！请输入token！")
        else:
            result = verify_token(self.token)
            self.warn_info.setStyleSheet("color: red;")
            if result == 1:
                self.warn_info.setText("登录失败！token已过期，请重新获取！")
            elif result == 2:
                self.warn_info.setText("登录失败！HTTP请求错误！")
            elif result == 3:
                self.warn_info.setText("登录失败！请检查网络连接！")
            elif result == 4:
                self.warn_info.setText("登录失败！响应内容不是有效的JSON格式！")
            elif result == 5:
                self.warn_info.setText("登录失败！请检查token获取软件是否关闭！")
            elif result == 6:
                self.warn_info.setText("登录失败！请检查或关闭代理软件！")
            elif result == 7:
                self.warn_info.setText("登录失败！请检查网络连接！")
            else:
                self.warn_info.setStyleSheet("color: green;")
                self.warn_info.setText("登录成功！")
                self.update_output_info("登录成功！")
                student_name = result['data']['user_info']['student_name']
                student_code = result['data']['user_info']['student_code']
                school_name = result['data']['user_info']['school_name']
                class_name = result['data']['user_info']['class_name']
                self.user_info.setText(f"{student_name} {student_code} {school_name} {class_name}")
                self.update_output_info("用户信息获取成功！")
                requests.set_token(self.token)
                self.get_task_list()

    def get_task_list(self):
        """
        获取任务列表
        :return:
        """
        self.task_list.setRowCount(0)
        if not self.user_info.text() == "未获取":
            if self.learn_task.isChecked():
                self.public_info._task_choices = 1
                self.update_output_info("开始获取：班级学习任务")
                self.main_logger.info("开始获取：班级学习任务")
            elif self.test_task.isChecked():
                self.public_info._task_choices = 2
                self.update_output_info("开始获取：班级测试任务")
                self.main_logger.info("开始获取：班级测试任务")
            self.public_info.class_task = []
            PublicInfo.task_type = 'ClassTask'
            PublicInfo.task_type_int = 2
            try:
                now_page = 1
                get_class_task(self.public_info, now_page)
                while self.public_info.task_total_count > now_page * 10:
                    now_page += 1
                    get_class_task(self.public_info, now_page)
                get_all_task(self.public_info)
            except Exception as e:
                # 网络请求失败(如服务端 11003 风控)时提示而非崩溃闪退
                self.main_logger.error(f"获取任务列表失败: {e}")
                self.update_output_info(f"获取任务列表失败: {e}")
                QtWidgets.QMessageBox.warning(self, "获取任务列表失败", str(e))
                return
            if not self.public_info.task_list == []:
                task_names = [task['task_name'] for task in self.public_info.task_list]
                self.main_logger.info(f'{task_names}')
                for task in self.public_info.task_list:
                    row = self.task_list.rowCount()
                    self.task_list.insertRow(row)
                    self._build_task_row(row, task)
                    self._apply_task_row_state(row, task)
                    self.task_list.setRowHeight(row, 30)
                self._update_total_score()
                self.update_output_info("获取成功！")
                # 启动定时刷新: 未开始的任务到点后自动点亮(不重新请求接口)
                if not self._task_state_timer.isActive():
                    self._task_state_timer.start()
            else:
                self._update_total_score()
                self.update_output_info("获取失败！没有任务！")

    def _update_total_score(self):
        tasks = self.public_info.task_list or []
        total = Decimal(0)
        scored = 0
        for task in tasks:
            score = task.get('score')
            if score is None or score == '':
                continue
            try:
                total += Decimal(str(score))
                scored += 1
            except (InvalidOperation, ValueError):
                self.main_logger.warning(f"忽略无法解析的任务分数: {score!r}")
        total_text = format(total.normalize(), 'f')
        self.total_score_label.setText(
            f"总分：{total_text}（已获取 {scored}/{len(tasks)} 项）")

    def _build_task_row(self, row, task):
        """建立任务行的控件骨架: 单选框 + 禁用态灰点(默认隐藏), 可用性由 _apply_task_row_state 决定"""
        radio_container = QtWidgets.QWidget(self.task_list)
        radio_layout = QtWidgets.QHBoxLayout(radio_container)
        radio_layout.setContentsMargins(0, 0, 0, 0)
        radio_layout.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        radio = QtWidgets.QRadioButton(radio_container)
        radio.clicked.connect(lambda checked, r=row: self._select_task_row(r))
        radio_layout.addWidget(radio)
        self.task_radio_group.addButton(radio)

        dot = QtWidgets.QLabel(radio_container)
        dot.setFixedSize(20, 20)
        dot_pixmap = QtGui.QPixmap(20, 20)
        dot_pixmap.fill(QtCore.Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(dot_pixmap)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor("#999999"))
        painter.drawEllipse(1, 1, 17, 17)
        painter.end()
        dot.setPixmap(dot_pixmap)
        dot.hide()
        radio_layout.addWidget(dot)

        self.task_list.setCellWidget(row, 0, radio_container)

    def _apply_task_row_state(self, row, task):
        """
        按当前时间重算本行可用性: 未开放/已过期/已完成 -> 移除单选框、显示灰点、整行置灰
        可重复调用(定时刷新时复用)
        """
        progress = task.get('progress', 0) or 0
        done = self.test_task.isChecked() and progress >= 100
        reason = '已完成的测试任务不可重试' if done else check_task_window(task)
        disabled = bool(reason)

        radio_container = self.task_list.cellWidget(row, 0)
        if radio_container is not None:
            radio = radio_container.findChild(QtWidgets.QRadioButton)
            dots = radio_container.findChildren(QtWidgets.QLabel)
            dot = dots[0] if dots else None
            if disabled:
                if radio is not None:
                    self.task_radio_group.removeButton(radio)   # 移出按钮组后无法再被选中
                    radio.setChecked(False)
                    radio.hide()
                if dot is not None:
                    dot.show()
                radio_container.setToolTip(reason)
            else:
                if dot is not None:
                    dot.hide()
                if radio is not None:
                    radio.show()
                    if radio.group() is None:
                        self.task_radio_group.addButton(radio)
                radio_container.setToolTip('')

        score = task.get('score') or 0
        score_text = str(score)
        if task.get('over_status') == 1:
            try:
                start_ms = int(task.get('start_time') or 0)
            except (TypeError, ValueError):
                start_ms = 0
            score_text += f" ({format_task_time(start_ms)} 开放)" if start_ms else " (未开始)"

        # 任务数据存入三个数据列单元格，点任意列都能取到任务
        for col, text in enumerate([task['task_name'], f"{progress}%", score_text], start=1):
            cell = self.task_list.item(row, col)
            if cell is None:
                cell = QtWidgets.QTableWidgetItem()
                self.task_list.setItem(row, col, cell)
            cell.setText(text)
            cell.setData(QtCore.Qt.ItemDataRole.UserRole, task)
            # 已完成的任务显示绿色
            if progress >= 100:
                cell.setForeground(QtGui.QColor("green"))
            # 不可执行(未开放/已过期)的任务置灰
            elif disabled:
                cell.setForeground(QtGui.QColor("#808080"))
            else:
                cell.setData(QtCore.Qt.ItemDataRole.ForegroundRole, None)   # 恢复默认颜色
            cell.setToolTip(reason or '')

    def _refresh_task_rows(self):
        """定时重算每行可用性: 未开始的任务到点后自动点亮"""
        if self.task_worker is not None and self.task_worker.isRunning():
            return
        for row in range(self.task_list.rowCount()):
            item = self.task_list.item(row, 1)
            if item is None:
                continue
            task = item.data(QtCore.Qt.ItemDataRole.UserRole)
            if isinstance(task, dict):
                self._apply_task_row_state(row, task)

    def _refresh_periodically(self):
        self._refresh_task_rows()
        if self.user_info.text() == "未获取" or self._task_list_refresh_worker is not None:
            return
        worker = TaskListRefreshWorker(self.public_info)
        worker.task_list_ready.connect(self._merge_refreshed_task_list)
        worker.refresh_error.connect(self._on_task_list_refresh_error)
        worker.finished.connect(self._on_task_list_refresh_finished)
        self._task_list_refresh_worker = worker
        worker.start()

    def _merge_refreshed_task_list(self, refreshed_tasks):
        if not isinstance(refreshed_tasks, list):
            self.main_logger.warning("自动刷新任务列表失败：服务端返回格式无效")
            return

        current_tasks = self.public_info.task_list
        if not isinstance(current_tasks, list):
            current_tasks = []
            self.public_info.task_list = current_tasks
        rows_by_key = {}
        for row in range(self.task_list.rowCount()):
            item = self.task_list.item(row, 1)
            task = item.data(QtCore.Qt.ItemDataRole.UserRole) if item else None
            if isinstance(task, dict):
                rows_by_key[str(task.get("task_id", task.get("task_name")))] = row

        for refreshed in refreshed_tasks:
            key = str(refreshed.get("task_id", refreshed.get("task_name")))
            existing = next(
                (task for task in current_tasks
                 if str(task.get("task_id", task.get("task_name"))) == key),
                None
            )
            if existing is None:
                existing = refreshed
                current_tasks.append(existing)
                row = self.task_list.rowCount()
                self.task_list.insertRow(row)
                self._build_task_row(row, existing)
                self.task_list.setRowHeight(row, 30)
                rows_by_key[key] = row
            else:
                existing.update(refreshed)
                row = rows_by_key.get(key)
                if row is None:
                    continue
            self._apply_task_row_state(row, existing)

        self._update_total_score()
        self.statusBar().showMessage("任务和分数已自动刷新", 5000)

    def _on_task_list_refresh_error(self, error):
        self.main_logger.warning(f"自动刷新任务列表失败：{error}")
        self.statusBar().showMessage(f"自动刷新任务列表失败：{error}", 10000)

    def _on_task_list_refresh_finished(self):
        worker = self._task_list_refresh_worker
        self._task_list_refresh_worker = None
        if worker is not None:
            worker.deleteLater()

    def _select_task_row(self, row):
        """
        勾选单选框时同步选中表格行
        :param row:
        :return:
        """
        item = self.task_list.item(row, 1)
        if item:
            self.task_list.setCurrentItem(item)

    def _on_task_item_clicked(self, item):
        """
        点击任务行时自动勾选该行单选框
        :param item:
        :return:
        """
        try:
            task = item.data(QtCore.Qt.ItemDataRole.UserRole)
            if self.test_task.isChecked() and task and task.get('progress', 0) >= 100:
                return
            reason = check_task_window(task) if isinstance(task, dict) else None
            if reason:
                self.update_output_info(f"{task.get('task_name')} {reason}，暂不可选")
                return
            row = item.row()
            widget = self.task_list.cellWidget(row, 0)
            radio = widget.findChild(QtWidgets.QRadioButton) if widget else None
            if radio and not radio.isChecked():
                radio.setChecked(True)
        except Exception as e:
            self.main_logger.error(f"选择任务行失败: {e}")

    def start(self):
        try:
            current_item = self.task_list.currentItem()
            if not self.public_info.task_list == [] and not self.public_info.class_task == [] and current_item:
                if self.learn_task.isChecked():
                    self.main_logger.info("开始班级学习任务")
                else:
                    self.main_logger.info("开始班级测试任务")
                task_info = current_item.data(QtCore.Qt.ItemDataRole.UserRole)
                if self.test_task.isChecked() and task_info.get('progress', 0) >= 100:
                    self.update_output_info("已完成的测试任务不可重试")
                    QMessageBox.warning(self, "提示", "已完成的测试任务不可重试")
                    return
                task_name = task_info['task_name']
                # 未开放/已过期的任务不允许开始(界面已置灰, 这里再兜一层)
                reason = check_task_window(task_info)
                if reason:
                    self.update_output_info(f"{task_name} {reason}，无法开始")
                    QMessageBox.warning(self, "任务不可开始", f"{task_name}\n{reason}")
                    return
                self.public_info._task_name = task_name
                self.public_info.class_task = [task_info]
                self.update_output_info(f"开始任务{task_name}")
                reply = QMessageBox.question(self, f"开始任务{task_name}",
                                             f"确认开始任务{task_name}吗？\n任务开始后，主页面将无法操作，可点击“中止任务”按钮手动中止任务\n系统将在后台自动执行刷题\n运行期间请勿关闭程序窗口",
                                             QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                             QMessageBox.StandardButton.Yes)
                if reply == QMessageBox.StandardButton.Yes:
                    task_info = self.public_info.class_task[0]
                    self.public_info.is_self_built = False
                    self._batch_mode = False
                    # 开启新任务周期: 清空上一轮对错/跳过计数
                    self.public_info.right_count = 0
                    self.public_info.wrong_count = 0
                    self.public_info.skip_count = 0
                    self.set_ui_enabled(False)
                    self._prepare_task_progress([task_info], parallel=False)
                    self.task_worker = self.task_worker_class(
                        [task_info], batch_mode=False, public_info=self.public_info)
                    self.task_worker.task_finished.connect(self.on_task_finished)
                    self.task_worker.task_score.connect(self.on_task_score)
                    self.task_worker.task_error.connect(self.on_task_error)
                    self.task_worker.task_progress.connect(self.update_progress)
                    self.task_worker.task_notice.connect(self.on_task_notice)
                    self.task_worker.start()
                    self.update_output_info("任务已在后台开始执行...")
            else:
                self.update_output_info("没有可执行的任务")
        except Exception as e:
            self.main_logger.error(f"运行出错，错误信息：{e}")
            self.update_output_info(f"运行出错，错误信息：{e}")

    def start_batch(self):
        """一键刷题：按顺序自动执行列表中所有未完成的任务"""
        self._start_batch(parallel=False)

    def start_parallel_batch(self):
        """并行一键刷题：同时执行所有未完成的任务"""
        self._start_batch(parallel=True, include_completed=False)

    def start_parallel_all(self):
        """并行执行所有未过期任务，包括已完成但分数不足的任务"""
        self._start_batch(parallel=True, include_completed=True)

    def start_parallel_until_perfect(self):
        """并行重复执行所有未满分任务，直到全部达到100分"""
        self._start_batch(parallel=True, include_completed=True, repeat_until_perfect=True)

    def start_random_answer(self):
        """随机作答，并重复执行低于100分的任务直到满分"""
        self._start_batch(
            parallel=True,
            include_completed=True,
            repeat_until_perfect=True,
            random_answer_mode=True
        )

    def _start_batch(self, parallel, include_completed=False, repeat_until_perfect=False,
                     random_answer_mode=False):
        try:
            if self.user_info.text() == "未获取":
                self.update_output_info("请先登录后再使用一键刷题")
                return
            runnable, pending = [], []
            for t in self.public_info.task_list:
                if not include_completed and t.get('progress', 0) >= 100:
                    continue
                if repeat_until_perfect:
                    try:
                        if float(t.get('score') or 0) >= 100:
                            continue
                    except (TypeError, ValueError):
                        pass
                reason = check_task_window(t)
                if reason:
                    pending.append((t.get('task_name'), reason))
                else:
                    runnable.append(t)
            tasks = runnable
            if not tasks:
                self.update_output_info(f"没有可执行的任务（{len(pending)} 个尚未开放或已过期）")
                return
            skipped = len(self.public_info.task_list) - len(tasks) - len(pending)
            pending_text = ""
            if pending:
                pending_text = f"\n其中 {len(pending)} 个尚未开放或已过期，将跳过：\n" + "\n".join(
                    f"  · {name} {reason}" for name, reason in pending[:4])
                if len(pending) > 4:
                    pending_text += f"\n  · …等共 {len(pending)} 个"
            reply = QMessageBox.question(
                self,
                ("随机答题" if random_answer_mode else
                 "循环并行一键全部刷题" if repeat_until_perfect else
                 "并行一键全部刷题" if include_completed else
                 "并行一键刷题" if parallel else "一键刷题"),
                (f"将对 {len(tasks)} 个任务随机作答；练习任务每轮只勾选词库中低于 10 分的单词，"
                 "并循环重刷低于 100 分的任务。"
                 if random_answer_mode else
                 f"将同时执行 {len(tasks)} 个任务，并循环重刷低于 100 分的任务，直到全部满分。"
                 if repeat_until_perfect else
                 f"将同时执行全部 {len(tasks)} 个可执行任务，包括进度已完成的任务。"
                 if include_completed else
                 f"将同时执行 {len(tasks)} 个任务" if parallel else f"将按顺序自动执行 {len(tasks)} 个任务")
                + (f"（已跳过 {skipped} 个已完成任务）" if skipped else "")
                + pending_text
                + ("\n并行请求可能增加服务端负载或触发限制。" if parallel else "")
                + ("\n循环模式会持续运行，直到每个任务分数均达到 100；随机作答不保证能够达到满分，可随时点击“中止任务”。"
                   if repeat_until_perfect else "")
                + "\n任务开始后，主页面将无法操作，可点击“中止任务”按钮手动中止任务\n运行期间请勿关闭程序窗口",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self.public_info.is_self_built = False
            self._batch_mode = True
            self._parallel_mode = parallel
            # 开启新一轮一键刷题: 清空上一轮对错/跳过计数
            self.public_info.right_count = 0
            self.public_info.wrong_count = 0
            self.public_info.skip_count = 0
            self.set_ui_enabled(False)
            self._prepare_task_progress(tasks, parallel=parallel)
            self.task_worker = self.task_worker_class(
                tasks,
                batch_mode=True,
                public_info=self.public_info,
                parallel_mode=parallel,
                repeat_until_perfect=repeat_until_perfect,
                random_answer_mode=random_answer_mode
            )
            self.task_worker.task_finished.connect(self.on_task_finished)
            self.task_worker.task_score.connect(self.on_task_score)
            self.task_worker.task_error.connect(self.on_task_error)
            self.task_worker.task_progress.connect(self.update_progress)
            self.task_worker.task_notice.connect(self.on_task_notice)
            self.task_worker.batch_finished.connect(self.on_batch_finished)
            self.task_worker.start()
            mode = ("随机答题" if random_answer_mode else
                    "循环并行一键全部刷题" if repeat_until_perfect else
                    "并行一键全部刷题" if include_completed else
                    "并行一键刷题" if parallel else "一键刷题")
            self.update_output_info(f"开始{mode}：共 {len(tasks)} 个任务")
        except Exception as e:
            self.main_logger.error(f"一键刷题启动失败: {e}")
            self.update_output_info(f"运行出错，错误信息：{e}")

    def update_progress(self, progress_text):
        """
        更新进度
        :param progress_text: 格式 "done/total|right|wrong|skip|index/total|task_name"
        :return:
        """
        # 先按 | 切分(避免 index/total 段中的 / 破坏 done/total 解析)
        segments = progress_text.split('|')
        dt = segments[0].split('/')
        if len(dt) == 2:
            try:
                done = int(dt[0])
                total = int(dt[1])
                right = int(segments[1]) if len(segments) > 1 else 0
                wrong = int(segments[2]) if len(segments) > 2 else 0
                skipped = int(segments[3]) if len(segments) > 3 else 0
                task_index = int(segments[4].split('/')[0]) if len(segments) > 4 else 1
                task_name = segments[5] if len(segments) > 5 else ""
                self._progress_stats[task_index] = {
                    "done": done,
                    "total": total,
                    "right": right,
                    "wrong": wrong,
                    "skip": skipped,
                }
                row = self._progress_rows.get(task_index)
                if row is not None:
                    bar = self.task_progress_table.cellWidget(row, 1)
                    if bar is not None:
                        bar.setMaximum(max(total, 1))
                        bar.setValue(min(done, max(total, 1)))
                        bar.setFormat(f"{done}/{total} 题（%p%）")
                    state = self.task_progress_table.item(row, 2)
                    if state is not None:
                        state.setText(f"正确 {right} · 错误 {wrong} · 跳过 {skipped}")
                self._refresh_progress_summary(task_name)
            except ValueError:
                pass

    def _prepare_task_progress(self, tasks, parallel):
        self.progress_group.show()
        self.progress_toggle_button.setText("隐藏进度")
        self._progress_rows.clear()
        self._progress_stats.clear()
        self.task_progress_table.setRowCount(0)
        for index, task in enumerate(tasks, start=1):
            row = self.task_progress_table.rowCount()
            self.task_progress_table.insertRow(row)
            task_name = task.get("task_name", f"任务 {index}")
            self.task_progress_table.setItem(
                row, 0,
                QtWidgets.QTableWidgetItem(f"{index}. {task_name}" if parallel else task_name))
            progress = QtWidgets.QProgressBar(self.task_progress_table)
            progress.setRange(0, 100)
            progress.setValue(0)
            progress.setFormat("正在启动")
            self.task_progress_table.setCellWidget(row, 1, progress)
            self.task_progress_table.setItem(row, 2, QtWidgets.QTableWidgetItem("正在启动"))
            self.task_progress_table.setRowHeight(row, 30)
            self._progress_rows[index] = row
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("0/0")
        self.progress_task_label.setText(
            f"并行执行：{len(tasks)} 个任务" if parallel else (tasks[0].get("task_name", "") if tasks else ""))
        self.progress_right_label.setText("正确 0")
        self.progress_wrong_label.setText("错误 0")
        self.progress_skip_label.setText("跳过 0")

    def _refresh_progress_summary(self, task_name=""):
        totals = {
            key: sum(stat[key] for stat in self._progress_stats.values())
            for key in ("done", "total", "right", "wrong", "skip")
        }
        self.progress_bar.setMaximum(max(totals["total"], 1))
        self.progress_bar.setValue(min(totals["done"], max(totals["total"], 1)))
        self.progress_label.setText(f"{totals['done']}/{totals['total']}")
        self.progress_right_label.setText(f"正确 {totals['right']}")
        self.progress_wrong_label.setText(f"错误 {totals['wrong']}")
        self.progress_skip_label.setText(f"跳过 {totals['skip']}")
        if self._parallel_mode:
            self.progress_task_label.setText(f"并行任务：{len(self._progress_stats)}/{len(self._progress_rows)} 个有进度")
        elif task_name:
            self.progress_task_label.setText(task_name)

    def on_task_score(self, score_update):
        try:
            task_index, task_id, task_name, score = score_update.split("|", 3)
            task_index = int(task_index)
        except (ValueError, TypeError):
            self.main_logger.warning(f"无法解析任务分数更新: {score_update}")
            return
        if not score:
            self._set_progress_state(task_index, "已完成 · 分数暂不可用")
            return
        try:
            parsed_score = Decimal(score)
        except InvalidOperation:
            self.main_logger.warning(f"忽略无法解析的任务分数: {score!r}")
            return

        task_record = None
        if isinstance(self.public_info.task_list, list):
            task_record = next(
                (task for task in self.public_info.task_list
                 if str(task.get("task_id", "")) == task_id or
                 (not task_id and task.get("task_name") == task_name)),
                None
            )
        for row in range(self.task_list.rowCount()):
            item = self.task_list.item(row, 1)
            if item is None:
                continue
            task = item.data(QtCore.Qt.ItemDataRole.UserRole)
            if not isinstance(task, dict):
                continue
            if (str(task.get("task_id", "")) != task_id and item.text() != task_name):
                continue
            if task_record is None:
                task_record = task
                task_record["score"] = float(parsed_score)
            score_item = self.task_list.item(row, 3)
            if score_item is None:
                score_item = QtWidgets.QTableWidgetItem()
                self.task_list.setItem(row, 3, score_item)
            score_item.setText(format(parsed_score.normalize(), "f"))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, task_record)
            score_item.setData(QtCore.Qt.ItemDataRole.UserRole, task_record)
            break
        if task_record is not None:
            task_record["score"] = float(parsed_score)
        self._update_total_score()
        self._set_progress_state(task_index, f"已完成 · 得分 {format(parsed_score.normalize(), 'f')}")

    def _set_progress_state(self, task_index, state_text):
        row = self._progress_rows.get(task_index)
        if row is None:
            return
        state = self.task_progress_table.item(row, 2)
        if state is not None:
            state.setText(state_text)

    def on_task_finished(self, message):
        """
        任务完成
        :param message:
        :return:
        """
        self.main_logger.info(f'{message}')
        if message.startswith("[") and "]" in message:
            try:
                task_index = int(message[1:message.index("]")].split("/")[0])
                row = self._progress_rows.get(task_index)
                if row is not None:
                    bar = self.task_progress_table.cellWidget(row, 1)
                    if bar is not None:
                        bar.setValue(bar.maximum())
                    self._set_progress_state(task_index, "已完成")
            except ValueError:
                pass
        if self._batch_mode:
            # 批量模式：不弹窗，输出信息并刷新任务列表，自动继续下一个任务
            self.update_output_info(message)
            if not self._parallel_mode:
                self.progress_bar.setValue(0)
                self.progress_label.setText("")
                self.progress_task_label.setText("")
                self.progress_right_label.setText("")
                self.progress_wrong_label.setText("")
                self.progress_skip_label.setText("")
                self.get_task_list()
            return
        self.set_ui_enabled(True)
        self.progress_bar.setValue(self.progress_bar.maximum())
        music_thread = threading.Thread(target=self.play_music)
        music_thread.start()
        QtWidgets.QMessageBox.information(self, "任务完成！", message)
        task_name = self.public_info.class_task[0]['task_name']
        self.update_output_info(f"{task_name}运行完成")
        self.update_output_info(message)
        # 自动刷新任务列表，显示最新进度和得分
        time.sleep(1)
        self.get_task_list()
        if self.task_worker:
            self.task_worker.deleteLater()
            self.task_worker = None

    def on_batch_finished(self, summary):
        """
        一键刷题全部任务执行结束
        :param summary:
        :return:
        """
        self._batch_mode = False
        was_parallel = self._parallel_mode
        self._parallel_mode = False
        self.set_ui_enabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("")
        self.progress_task_label.setText("")
        self.progress_right_label.setText("")
        self.progress_wrong_label.setText("")
        self.progress_skip_label.setText("")
        self.main_logger.info(summary)
        self.update_output_info(summary)
        music_thread = threading.Thread(target=self.play_music)
        music_thread.start()
        QtWidgets.QMessageBox.information(
            self, "并行一键刷题完成" if was_parallel else "一键刷题完成", summary)
        # 等服务端进度落库后再刷新
        time.sleep(1)
        self.get_task_list()
        if self.task_worker:
            self.task_worker.deleteLater()
            self.task_worker = None

    def on_task_notice(self, message):
        """
        任务执行中的提示信息
        :param message:
        :return:
        """
        self.main_logger.info(message)
        self.update_output_info(message)
        if message.startswith("[") and "]" in message:
            try:
                task_index = int(message[1:message.index("]")].split("/")[0])
                state_text = message[message.index("]") + 1:].strip()
                if "轮开始执行" in state_text:
                    self._progress_stats.pop(task_index, None)
                    row = self._progress_rows.get(task_index)
                    if row is not None:
                        bar = self.task_progress_table.cellWidget(row, 1)
                        if bar is not None:
                            bar.setRange(0, 100)
                            bar.setValue(0)
                            bar.setFormat("准备开始")
                self._set_progress_state(task_index, state_text)
                self._refresh_progress_summary()
            except ValueError:
                pass

    def on_task_error(self, error_message):
        """
        任务出错
        :param error_message:
        :return:
        """
        self._batch_mode = False
        self._parallel_mode = False
        self.set_ui_enabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("")
        self.progress_right_label.setText("")
        self.progress_wrong_label.setText("")
        self.progress_skip_label.setText("")
        self.main_logger.error(f"运行出错，错误信息：{error_message}")
        self.update_output_info(f"运行出错，错误信息：{error_message}")
        error = view.error.Ui_Form()
        error.exec()
        if self.task_worker:
            self.task_worker.deleteLater()
            self.task_worker = None

    def open_settings(self, m):
        """
        打开设置
        :param m:
        :return:
        """
        if m.text() == "首选项...":
            self.settings = view.setting.Ui_Form(self.public_info)
            self.settings.show()

    def open_helper(self, m):
        """
        打开帮助
        :param m:
        :return:
        """
        if m.text() == "使用教程":
            self.use_introduction = view.introduce.Ui_Form()
            self.use_introduction.show()
        elif m.text() == "关于Easy_Cidaren":
            QtGui.QDesktopServices.openUrl(QtCore.QUrl('https://github.com/ularch/Easy_Cidaren'))
        elif m.text() == "关于作者":
            QtGui.QDesktopServices.openUrl(QtCore.QUrl('https://github.com/ularch'))
        elif m.text() == "关于":
            uid = get_uuid()
            msg_box = QMessageBox()
            msg_box.setWindowTitle("关于")
            msg_box.setText(f"EasyCidaren\n版本: {self.public_info.version}\n作者: ularch\n开源地址: https://github.com/ularch/Easy_Cidaren\n唯一设备ID: {uid}")
            msg_box.setIcon(QMessageBox.Icon.Information)
            copy_button = msg_box.addButton("复制", QMessageBox.ButtonRole.ActionRole)
            close_button = msg_box.addButton("关闭", QMessageBox.ButtonRole.AcceptRole)
            msg_box.setDefaultButton(close_button)
            msg_box.exec()
            if msg_box.clickedButton() == copy_button:
                clipboard = QApplication.clipboard()
                info_text = f"EasyCidaren\n版本: {self.public_info.version}\n作者: ularch\n开源地址: https://github.com/ularch/Easy_Cidaren\n唯一设备ID: {uid}"
                clipboard.setText(info_text)
                QMessageBox.information(self, "复制成功", "已将相关信息复制到剪贴板")
        # 「内置」「第三方」不在此处理：它们只由 action_builtin / action_third_party 的
        # 直接 triggered 连接负责（见 setupUi），此处若再处理会在菜单信号冒泡时重复弹窗
        elif m.text() == "导出日志文件":
            from log.log import export_logs
            export_logs(self)

    def play_music(self):
        """
        播放音乐
        :return:
        """
        if hasattr(self.public_info, 'music_path') and self.public_info.music_path:
            if os.path.exists(self.public_info.music_path):
                music_path = self.public_info.music_path
            else:
                music_path = self.root_path + "/assets/music.wav"
                self.main_logger.error("自定义音乐文件不存在，使用默认音乐")
        else:
            music_path = self.root_path + "/assets/music.wav"
        try:
            playsound(music_path)
        except Exception as e:
            self.main_logger.info(f"playsound播放失败: {e}")
            if winsound:
                try:
                    winsound.PlaySound(music_path, winsound.SND_FILENAME)
                except Exception as e2:
                    self.main_logger.info(f"winsound播放失败: {e2}")
            elif sys.platform == 'darwin':
                try:
                    subprocess.Popen(['afplay', music_path])
                except Exception as e2:
                    self.main_logger.info(f"afplay播放失败: {e2}")

    def get_token(self):
        """
        打开获取 token 界面
        :return:
        """
        if sys.platform != 'win32':
            QMessageBox.information(
                self,
                "提示",
                "第三方 exe 工具仅支持 Windows。\nmacOS 用户请点击「获取 token」->「内置」进行抓包，或直接粘贴 Token。"
            )
            return
        exe_path = os.path.join(self.root_path, "get token", "词达人token获取.exe")
        try:
            subprocess.Popen([exe_path], shell=True)
        except:
            self.main_logger.info("词达人token获取.exe打开失败")

    def open_builtin_token_dialog(self):
        """
        打开内置 token 获取功能
        :return:
        """
        self.main_logger.info("点击打开内置 Token 获取窗口")
        try:
            from view.builtin_token import BuiltinTokenDialog
            fetch_token_path = os.path.join(self.root_path, "get token", "fetch_token")
            if not os.path.exists(fetch_token_path):
                QMessageBox.critical(self, "错误", f"fetch_token 目录不存在：{fetch_token_path}")
                return
            self.builtin_dialog = BuiltinTokenDialog(parent=self, fetch_token_path=fetch_token_path)
            self.builtin_dialog.captured.connect(self.on_builtin_token_captured)
            self.builtin_dialog.exec()
        except ImportError as e:
            QMessageBox.critical(self, "错误", f"无法导入 builtin_token 模块：{e}")
            self.main_logger.error(f"导入 builtin_token 模块失败: {e}")
        except Exception as e:
            QMessageBox.critical(self, "错误", f"打开内置 token 获取功能失败：{e}")
            self.main_logger.error(f"打开内置 token 获取功能失败: {e}", exc_info=True)

    def on_builtin_token_captured(self, token):
        """
        内置 token 获取功能捕获 token
        :param token:
        :return:
        """
        if token:
            self.token_input.setText(token)
            self.update_output_info("Token 已自动填充到输入框")
            self.main_logger.info("内置 token 捕获成功，已自动填充")
            reply = QMessageBox.question(
                self,
                "自动登录",
                "Token 已捕获成功！是否立即登录？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.token_login()

    def set_ui_enabled(self, enabled):
        self.token_input.setEnabled(enabled)
        self.login.setEnabled(enabled)
        self.learn_task.setEnabled(enabled)
        self.test_task.setEnabled(enabled)
        # Keep the task list scrollable while workers run; launching controls stay disabled.
        self.task_list.setEnabled(True)
        self.start_task.setEnabled(enabled)
        self.batch_start.setEnabled(enabled)
        self.parallel_batch_start.setEnabled(enabled)
        self.parallel_all_start.setEnabled(enabled)
        self.parallel_until_perfect_start.setEnabled(enabled)
        self.random_answer_start.setEnabled(enabled)
        self.menu.setEnabled(enabled)
        self.menu_2.setEnabled(enabled)
        self.stop_task.setEnabled(not enabled)

    def stop_current_task(self):
        """
        停止当前任务
        :return:
        """
        if self.task_worker and self.task_worker.isRunning():
            reply = QMessageBox.question(
                self,
                "确认停止",
                "确定要停止当前任务吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.task_worker.stop()
                self.task_worker.quit()
                self.task_worker.wait()
                self._batch_mode = False
                self._parallel_mode = False
                self.set_ui_enabled(True)
                self.progress_bar.setValue(0)
                self.progress_label.setText("")
                self.progress_right_label.setText("")
                self.progress_wrong_label.setText("")
                self.progress_skip_label.setText("")
                self.update_output_info("任务已手动停止")
                QMessageBox.information(self, "任务停止", "任务已安全停止")
                self.task_worker.deleteLater()
                self.task_worker = None
                self.main_logger.info("任务已手动停止")
        else:
            return

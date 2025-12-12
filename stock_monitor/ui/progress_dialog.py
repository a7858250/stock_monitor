# -*- coding: utf-8 -*-
"""
进度对话框模块
用于显示任务进度，避免界面假死
"""

import time
from typing import Optional, Callable
from datetime import datetime

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QTextEdit, QWidget
)
from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, QTimer, QSize,
    QMutex, QWaitCondition
)
from PyQt6.QtGui import QFont, QTextCursor, QColor


class WorkerThread(QThread):
    """工作线程，执行耗时任务"""

    # 信号定义
    progress_updated = pyqtSignal(int, str)  # 进度值, 消息
    task_started = pyqtSignal(str)  # 任务名称
    task_completed = pyqtSignal(str)  # 任务名称
    error_occurred = pyqtSignal(str)  # 错误消息
    finished = pyqtSignal()  # 完成信号

    def __init__(self, task_func: Callable, *args, **kwargs):
        super().__init__()
        self.task_func = task_func
        self.args = args
        self.kwargs = kwargs
        self.is_running = True
        self.mutex = QMutex()
        self.condition = QWaitCondition()

    def run(self):
        """执行任务"""
        try:
            # 调用任务函数
            result = self.task_func(
                progress_callback=self._progress_callback,
                *self.args, **self.kwargs
            )
            self.result = result
        except Exception as e:
            self.error_occurred.emit(str(e))
        finally:
            self.finished.emit()

    def _progress_callback(self, message: str, is_waiting: bool = False):
        """进度回调"""
        if not self.is_running:
            return

        # 发送进度更新信号
        self.progress_updated.emit(0, message)

        # 如果是等待状态，暂停线程
        if is_waiting:
            self.mutex.lock()
            self.condition.wait(self.mutex)
            self.mutex.unlock()

    def resume(self):
        """恢复线程执行"""
        self.condition.wakeAll()

    def stop(self):
        """停止线程"""
        self.is_running = False
        self.condition.wakeAll()


class ProgressDialog(QDialog):
    """进度对话框"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("处理中...")
        self.setMinimumSize(500, 300)
        self.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.CustomizeWindowHint |
            Qt.WindowType.WindowTitleHint
        )

        self.worker_thread = None
        self.tasks = []
        self.current_task_index = 0

        self._init_ui()
        self._setup_styles()

    def _init_ui(self):
        """初始化界面"""
        # 主布局
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(15, 15, 15, 15)

        # 标题
        self.title_label = QLabel("正在处理，请稍候...")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setPointSize(11)
        title_font.setBold(True)
        self.title_label.setFont(title_font)
        layout.addWidget(self.title_label)

        # 进度条
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        layout.addWidget(self.progress_bar)

        # 进度标签
        self.progress_label = QLabel("准备开始...")
        self.progress_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.progress_label)

        # 详细信息
        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        self.details_text.setMaximumHeight(150)
        self.details_text.setFont(QFont("Courier New", 9))
        layout.addWidget(self.details_text)

        # 时间信息
        time_layout = QHBoxLayout()
        self.start_time_label = QLabel("开始时间: --:--:--")
        self.elapsed_time_label = QLabel("已用时间: --:--:--")
        time_layout.addWidget(self.start_time_label)
        time_layout.addStretch()
        time_layout.addWidget(self.elapsed_time_label)
        layout.addLayout(time_layout)

        # 按钮
        button_layout = QHBoxLayout()
        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.on_cancel_clicked)
        self.cancel_button.setEnabled(False)
        button_layout.addStretch()
        button_layout.addWidget(self.cancel_button)
        layout.addLayout(button_layout)

        # 计时器
        self.start_time = None
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_elapsed_time)

    def _setup_styles(self):
        """设置样式"""
        self.setStyleSheet("""
            ProgressDialog {
                background-color: #f5f5f5;
            }
            QLabel {
                color: #333333;
            }
            QProgressBar {
                border: 1px solid #cccccc;
                border-radius: 5px;
                text-align: center;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 5px;
            }
            QTextEdit {
                border: 1px solid #cccccc;
                border-radius: 5px;
                background-color: white;
                padding: 5px;
            }
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3d8b40;
            }
            QPushButton:disabled {
                background-color: #cccccc;
                color: #666666;
            }
        """)

    def set_title(self, title: str):
        """设置标题"""
        self.title_label.setText(title)

    def set_progress(self, value: int, message: str = ""):
        """
        设置进度

        Args:
            value: 进度值 (0-100)
            message: 进度消息
        """
        self.progress_bar.setValue(value)
        if message:
            self.progress_label.setText(message)

    def add_detail_message(self, message: str, level: str = "info"):
        """
        添加详细信息

        Args:
            message: 消息内容
            level: 消息级别 (info/warning/error/success)
        """
        # 根据级别设置颜色
        colors = {
            "info": "#333333",
            "warning": "#ff9900",
            "error": "#ff4444",
            "success": "#44aa44"
        }

        color = colors.get(level, "#333333")
        timestamp = datetime.now().strftime("%H:%M:%S")

        html = f'<span style="color:{color}">[{timestamp}] {message}</span><br>'

        # 添加到文本编辑框
        cursor = self.details_text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(html)

        # 滚动到底部
        self.details_text.ensureCursorVisible()

    def execute_task(self, task_func: Callable, *args, **kwargs):
        """
        执行任务

        Args:
            task_func: 任务函数
            *args: 位置参数
            **kwargs: 关键字参数
        """
        # 设置开始时间
        self.start_time = datetime.now()
        self.start_time_label.setText(
            f"开始时间: {self.start_time.strftime('%H:%M:%S')}"
        )

        # 启动计时器
        self.timer.start(1000)  # 每秒更新一次

        # 创建并启动工作线程
        self.worker_thread = WorkerThread(task_func, *args, **kwargs)

        # 连接信号
        self.worker_thread.task_started.connect(self.on_task_started)
        self.worker_thread.task_completed.connect(self.on_task_completed)
        self.worker_thread.progress_updated.connect(self.on_progress_updated)
        self.worker_thread.error_occurred.connect(self.on_error_occurred)
        self.worker_thread.finished.connect(self.on_task_finished)

        # 启用取消按钮
        self.cancel_button.setEnabled(True)

        # 启动线程
        self.worker_thread.start()

        # 显示对话框（模态）
        self.exec_()

    def execute_tasks_sequentially(self, tasks: list):
        """
        顺序执行多个任务

        Args:
            tasks: 任务列表，每个任务为 (任务名称, 任务函数, 参数)
        """
        self.tasks = tasks
        self.current_task_index = 0

        if not self.tasks:
            return

        # 执行第一个任务
        self._execute_next_task()

        # 显示对话框
        self.exec_()

    def _execute_next_task(self):
        """执行下一个任务"""
        if self.current_task_index >= len(self.tasks):
            self.accept()  # 所有任务完成，关闭对话框
            return

        task_name, task_func, args, kwargs = self.tasks[self.current_task_index]
        self.current_task_index += 1

        # 更新标题
        self.set_title(f"正在处理: {task_name} ({self.current_task_index}/{len(self.tasks)})")

        # 添加开始消息
        self.add_detail_message(f"开始任务: {task_name}", "info")

        # 执行任务
        self.execute_task(task_func, *args, **kwargs)

    def on_progress_updated(self, value: int, message: str):
        """处理进度更新"""
        # 计算总体进度
        if self.tasks:
            task_progress = (self.current_task_index - 1) / len(self.tasks) * 100
            current_task_progress = value / len(self.tasks)
            total_progress = int(task_progress + current_task_progress)
            self.set_progress(total_progress, message)
        else:
            self.set_progress(value, message)

        # 添加详细信息
        if message:
            self.add_detail_message(message, "info")

    def on_task_started(self, task_name: str):
        """任务开始"""
        self.add_detail_message(f"任务开始: {task_name}", "info")

    def on_task_completed(self, task_name: str):
        """任务完成"""
        self.add_detail_message(f"任务完成: {task_name}", "success")

    def on_error_occurred(self, error_message: str):
        """发生错误"""
        self.add_detail_message(f"错误: {error_message}", "error")

        # 可以在这里决定是否继续执行下一个任务
        # 如果发生错误，可以选择停止或继续

    def on_task_finished(self):
        """单个任务完成"""
        # 停止计时器
        self.timer.stop()

        # 禁用取消按钮
        self.cancel_button.setEnabled(False)

        # 如果有多个任务，执行下一个
        if self.tasks and self.current_task_index < len(self.tasks):
            QTimer.singleShot(500, self._execute_next_task)
        else:
            # 所有任务完成，等待用户确认
            self.set_progress(100, "所有任务已完成")
            self.add_detail_message("所有任务已完成", "success")

            # 3秒后自动关闭
            QTimer.singleShot(3000, self.accept)

    def update_elapsed_time(self):
        """更新已用时间"""
        if self.start_time:
            elapsed = datetime.now() - self.start_time
            hours = elapsed.seconds // 3600
            minutes = (elapsed.seconds % 3600) // 60
            seconds = elapsed.seconds % 60

            time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
            self.elapsed_time_label.setText(f"已用时间: {time_str}")

    def on_cancel_clicked(self):
        """取消按钮点击"""
        if self.worker_thread and self.worker_thread.isRunning():
            self.worker_thread.stop()
            self.add_detail_message("用户取消了操作", "warning")

            # 等待线程结束
            self.worker_thread.wait(2000)

        self.reject()

    def closeEvent(self, event):
        """关闭事件"""
        # 防止在任务执行时意外关闭
        if self.worker_thread and self.worker_thread.isRunning():
            event.ignore()
            self.on_cancel_clicked()
        else:
            event.accept()


def show_progress_dialog(parent, title: str, task_func: Callable, *args, **kwargs):
    """
    显示进度对话框（便捷函数）

    Args:
        parent: 父窗口
        title: 对话框标题
        task_func: 任务函数
        *args: 位置参数
        **kwargs: 关键字参数

    Returns:
        任务结果
    """
    dialog = ProgressDialog(parent)
    dialog.set_title(title)
    dialog.execute_task(task_func, *args, **kwargs)

    # 返回任务结果（如果可用）
    if dialog.worker_thread and hasattr(dialog.worker_thread, 'result'):
        return dialog.worker_thread.result

    return None
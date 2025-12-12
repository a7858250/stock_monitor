# -*- coding: utf-8 -*-
"""
主窗口模块
程序的主窗口界面
"""

import sys
import time
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTabWidget, QMessageBox, QMenuBar, QMenu, QStatusBar,
    QToolBar, QAction, QApplication, QSplitter, QLabel
)
from PyQt6.QtCore import (
    Qt, QTimer, pyqtSignal, QSize, QSettings, QThread
)
from PyQt6.QtGui import (
    QIcon, QFont, QActionEvent, QCloseEvent, QKeySequence,
    QPixmap, QColor, QPalette
)

from .monitor_tab import MonitorTab
from .simulation_tab import SimulationTab
from .statistics_tab import StatisticsTab
from .log_tab import LogTab
from .settings_tab import SettingsTab
from .components import StatusBarWidget
from .progress_dialog import ProgressDialog
from core.database import Database
from core.config import Config
from core.logger import get_logger
from core.data_fetcher import DataFetcher
from core.trader import Trader
from core.email_sender import EmailSender
from core.backup import BackupManager


class MainWindow(QMainWindow):
    """主窗口类"""

    # 信号定义
    data_updated = pyqtSignal()  # 数据更新信号
    trade_executed = pyqtSignal()  # 交易执行信号

    def __init__(self):
        super().__init__()
        self.logger = get_logger()
        self.config = Config()
        self.db = Database()

        self.data_fetcher = None
        self.trader = None
        self.email_sender = None
        self.backup_manager = None

        # 初始化标志
        self.initialized = False
        self.auto_update_enabled = self.config.get('auto_update', True)
        self.auto_trade_enabled = self.config.get('auto_trade', True)

        # 定时器
        self.update_timer = QTimer()
        self.email_timer = QTimer()
        self.backup_timer = QTimer()

        # 初始化UI
        self._init_ui()
        self._setup_menu_bar()
        self._setup_tool_bar()
        self._setup_status_bar()
        self._setup_connections()

        # 设置窗口属性
        self.setWindowTitle("股票监测与模拟交易系统")
        self.resize(1400, 900)

        # 加载样式
        self._load_styles()

        self.logger.info("主窗口初始化完成")

    def _init_ui(self):
        """初始化UI"""
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 主布局
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 创建标签页
        self.tab_widget = QTabWidget()

        # 监控中心标签页
        self.monitor_tab = MonitorTab()
        self.tab_widget.addTab(self.monitor_tab, "监控中心")

        # 模拟交易标签页
        self.simulation_tab = SimulationTab()
        self.tab_widget.addTab(self.simulation_tab, "模拟交易")

        # 账户统计标签页
        self.statistics_tab = StatisticsTab()
        self.tab_widget.addTab(self.statistics_tab, "账户统计")

        # 系统日志标签页
        self.log_tab = LogTab()
        self.tab_widget.addTab(self.log_tab, "系统日志")

        # 系统设置标签页
        self.settings_tab = SettingsTab()
        self.tab_widget.addTab(self.settings_tab, "系统设置")

        main_layout.addWidget(self.tab_widget)

        # 创建状态栏部件
        self.status_widget = StatusBarWidget()
        main_layout.addWidget(self.status_widget)

        # 设置标签页切换信号
        self.tab_widget.currentChanged.connect(self.on_tab_changed)

    def _setup_menu_bar(self):
        """设置菜单栏"""
        menubar = self.menuBar()

        # 文件菜单
        file_menu = menubar.addMenu("文件(&F)")

        # 数据更新
        update_action = QAction("更新数据", self)
        update_action.setShortcut(QKeySequence("Ctrl+U"))
        update_action.triggered.connect(self.on_update_data)
        file_menu.addAction(update_action)

        # 刷新页面
        refresh_action = QAction("刷新页面", self)
        refresh_action.setShortcut(QKeySequence("F5"))
        refresh_action.triggered.connect(self.on_refresh_pages)
        file_menu.addAction(refresh_action)

        file_menu.addSeparator()

        # 退出
        exit_action = QAction("退出", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # 工具菜单
        tools_menu = menubar.addMenu("工具(&T)")

        # 手动交易
        manual_trade_action = QAction("手动交易", self)
        manual_trade_action.setShortcut(QKeySequence("Ctrl+M"))
        manual_trade_action.triggered.connect(self.on_manual_trade)
        tools_menu.addAction(manual_trade_action)

        # 检查数据
        check_data_action = QAction("检查数据", self)
        check_data_action.triggered.connect(self.on_check_data)
        tools_menu.addAction(check_data_action)

        # 备份数据
        backup_action = QAction("备份数据", self)
        backup_action.triggered.connect(self.on_backup_data)
        tools_menu.addAction(backup_action)

        # 恢复数据
        restore_action = QAction("恢复数据", self)
        restore_action.triggered.connect(self.on_restore_data)
        tools_menu.addAction(restore_action)

        tools_menu.addSeparator()

        # 发送测试邮件
        test_email_action = QAction("发送测试邮件", self)
        test_email_action.triggered.connect(self.on_test_email)
        tools_menu.addAction(test_email_action)

        # 发送日报
        daily_report_action = QAction("发送日报", self)
        daily_report_action.triggered.connect(self.on_send_daily_report)
        tools_menu.addAction(daily_report_action)

        # 帮助菜单
        help_menu = menubar.addMenu("帮助(&H)")

        # 关于
        about_action = QAction("关于", self)
        about_action.triggered.connect(self.on_about)
        help_menu.addAction(about_action)

        # 使用说明
        help_action = QAction("使用说明", self)
        help_action.triggered.connect(self.on_help)
        help_menu.addAction(help_action)

    def _setup_tool_bar(self):
        """设置工具栏"""
        toolbar = QToolBar("工具栏")
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)

        # 更新数据按钮
        self.update_action = QAction("更新数据", self)
        self.update_action.triggered.connect(self.on_update_data)
        toolbar.addAction(self.update_action)

        toolbar.addSeparator()

        # 刷新按钮
        self.refresh_action = QAction("刷新", self)
        self.refresh_action.triggered.connect(self.on_refresh_pages)
        toolbar.addAction(self.refresh_action)

        toolbar.addSeparator()

        # 监控中心
        self.monitor_action = QAction("监控中心", self)
        self.monitor_action.triggered.connect(lambda: self.tab_widget.setCurrentIndex(0))
        toolbar.addAction(self.monitor_action)

        # 模拟交易
        self.simulation_action = QAction("模拟交易", self)
        self.simulation_action.triggered.connect(lambda: self.tab_widget.setCurrentIndex(1))
        toolbar.addAction(self.simulation_action)

        # 系统设置
        self.settings_action = QAction("系统设置", self)
        self.settings_action.triggered.connect(lambda: self.tab_widget.setCurrentIndex(4))
        toolbar.addAction(self.settings_action)

    def _setup_status_bar(self):
        """设置状态栏"""
        # 已经在_init_ui中创建了自定义状态栏部件
        pass

    def _setup_connections(self):
        """设置信号连接"""
        # 连接标签页信号
        self.monitor_tab.data_updated.connect(self.on_data_updated)
        self.monitor_tab.trade_executed.connect(self.on_trade_executed)
        self.simulation_tab.data_updated.connect(self.on_data_updated)
        self.settings_tab.config_updated.connect(self.on_config_updated)

        # 连接内部信号
        self.data_updated.connect(self.on_data_updated_signal)
        self.trade_executed.connect(self.on_trade_executed_signal)

    def _load_styles(self):
        """加载样式"""
        # 设置应用样式
        if self.config.get('theme', 'light') == 'dark':
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #2b2b2b;
                }
                QTabWidget::pane {
                    border: 1px solid #444444;
                    background-color: #3c3c3c;
                }
                QTabBar::tab {
                    background-color: #3c3c3c;
                    color: #cccccc;
                    padding: 8px 16px;
                    margin-right: 2px;
                }
                QTabBar::tab:selected {
                    background-color: #2b2b2b;
                    border-bottom: 2px solid #4CAF50;
                }
                QTabBar::tab:hover {
                    background-color: #4c4c4c;
                }
            """)
        else:
            self.setStyleSheet("""
                QMainWindow {
                    background-color: #f5f5f5;
                }
                QTabWidget::pane {
                    border: 1px solid #cccccc;
                    background-color: white;
                }
                QTabBar::tab {
                    background-color: #f0f0f0;
                    color: #333333;
                    padding: 8px 16px;
                    margin-right: 2px;
                }
                QTabBar::tab:selected {
                    background-color: white;
                    border-bottom: 2px solid #4CAF50;
                }
                QTabBar::tab:hover {
                    background-color: #e0e0e0;
                }
            """)

    def on_startup_tasks(self):
        """启动时执行的任务"""
        self.logger.info("开始执行启动任务")

        # 显示进度对话框
        from .progress_dialog import ProgressDialog
        dialog = ProgressDialog(self)
        dialog.set_title("系统初始化")

        # 执行启动任务
        tasks = [
            ("初始化数据源", self._init_data_fetcher, (), {}),
            ("初始化交易器", self._init_trader, (), {}),
            ("初始化邮件服务", self._init_email_sender, (), {}),
            ("初始化备份管理", self._init_backup_manager, (), {}),
            ("检查数据完整性", self._check_data_integrity, (), {}),
            ("启动定时任务", self._start_timers, (), {})
        ]

        dialog.execute_tasks_sequentially(tasks)

        # 更新状态
        self.status_widget.set_operation("系统初始化完成")
        self.status_widget.set_update_time(datetime.now())

        self.initialized = True
        self.logger.info("启动任务执行完成")

    def _init_data_fetcher(self, progress_callback=None):
        """初始化数据源"""
        if progress_callback:
            progress_callback("正在初始化数据源...")

        try:
            self.data_fetcher = DataFetcher()
            if progress_callback:
                progress_callback("数据源初始化成功")
            return True
        except Exception as e:
            self.logger.error(f"初始化数据源失败: {e}")
            if progress_callback:
                progress_callback(f"数据源初始化失败: {str(e)}", "error")
            return False

    def _init_trader(self, progress_callback=None):
        """初始化交易器"""
        if progress_callback:
            progress_callback("正在初始化交易器...")

        try:
            self.trader = Trader()
            if progress_callback:
                progress_callback("交易器初始化成功")
            return True
        except Exception as e:
            self.logger.error(f"初始化交易器失败: {e}")
            if progress_callback:
                progress_callback(f"交易器初始化失败: {str(e)}", "error")
            return False

    def _init_email_sender(self, progress_callback=None):
        """初始化邮件服务"""
        if progress_callback:
            progress_callback("正在初始化邮件服务...")

        try:
            self.email_sender = EmailSender()
            if progress_callback:
                progress_callback("邮件服务初始化成功")
            return True
        except Exception as e:
            self.logger.warning(f"初始化邮件服务失败: {e}")
            if progress_callback:
                progress_callback(f"邮件服务初始化失败: {str(e)}", "warning")
            return True  # 邮件服务不是必需的，继续初始化

    def _init_backup_manager(self, progress_callback=None):
        """初始化备份管理"""
        if progress_callback:
            progress_callback("正在初始化备份管理...")

        try:
            self.backup_manager = BackupManager()
            if progress_callback:
                progress_callback("备份管理初始化成功")
            return True
        except Exception as e:
            self.logger.warning(f"初始化备份管理失败: {e}")
            if progress_callback:
                progress_callback(f"备份管理初始化失败: {str(e)}", "warning")
            return True  # 备份管理不是必需的，继续初始化

    def _check_data_integrity(self, progress_callback=None):
        """检查数据完整性"""
        if progress_callback:
            progress_callback("正在检查数据完整性...")

        try:
            # 检查股票数据
            stocks = self.db.get_stocks()
            if progress_callback:
                progress_callback(f"找到 {len(stocks)} 只股票")

            # 检查K线数据连续性
            for i, stock in enumerate(stocks):
                if progress_callback:
                    progress_callback(f"检查股票数据: {stock.code} ({i + 1}/{len(stocks)})")

                # 检查日线数据
                missing_dates = self.db.check_data_continuity(stock.code, 'day')
                if missing_dates:
                    self.logger.warning(f"股票 {stock.code} 日线数据缺失 {len(missing_dates)} 天")

                # 检查周线数据
                missing_weeks = self.db.check_data_continuity(stock.code, 'week')
                if missing_weeks:
                    self.logger.warning(f"股票 {stock.code} 周线数据缺失 {len(missing_weeks)} 周")

            if progress_callback:
                progress_callback("数据完整性检查完成")
            return True

        except Exception as e:
            self.logger.error(f"检查数据完整性失败: {e}")
            if progress_callback:
                progress_callback(f"数据完整性检查失败: {str(e)}", "error")
            return False

    def _start_timers(self, progress_callback=None):
        """启动定时任务"""
        if progress_callback:
            progress_callback("正在启动定时任务...")

        try:
            # 数据更新定时器（每分钟检查一次）
            self.update_timer.timeout.connect(self.check_auto_update)
            self.update_timer.start(60000)  # 1分钟

            # 邮件报告定时器（每分钟检查一次）
            self.email_timer.timeout.connect(self.check_email_report)
            self.email_timer.start(60000)  # 1分钟

            # 备份定时器（每小时检查一次）
            self.backup_timer.timeout.connect(self.check_auto_backup)
            self.backup_timer.start(3600000)  # 1小时

            if progress_callback:
                progress_callback("定时任务启动成功")
            return True

        except Exception as e:
            self.logger.error(f"启动定时任务失败: {e}")
            if progress_callback:
                progress_callback(f"启动定时任务失败: {str(e)}", "error")
            return False

    def check_auto_update(self):
        """检查自动更新"""
        if not self.auto_update_enabled or not self.initialized:
            return

        try:
            update_time = self.config.get('update_time', '16:00')
            current_time = datetime.now().strftime('%H:%M')

            if current_time == update_time:
                self.logger.info("触发自动数据更新")
                self.on_update_data(show_progress=False)

        except Exception as e:
            self.logger.error(f"检查自动更新失败: {e}")

    def check_email_report(self):
        """检查邮件报告"""
        if not self.initialized or not self.email_sender:
            return

        try:
            self.email_sender.check_and_send_report()
        except Exception as e:
            self.logger.error(f"检查邮件报告失败: {e}")

    def check_auto_backup(self):
        """检查自动备份"""
        if not self.initialized or not self.backup_manager:
            return

        try:
            self.backup_manager.auto_backup_if_needed()
        except Exception as e:
            self.logger.error(f"检查自动备份失败: {e}")

    def on_update_data(self, show_progress: bool = True):
        """更新数据"""
        if not self.initialized or not self.data_fetcher:
            QMessageBox.warning(self, "警告", "系统尚未初始化完成")
            return

        try:
            if show_progress:
                # 使用进度对话框
                from .progress_dialog import ProgressDialog
                dialog = ProgressDialog(self)
                dialog.set_title("更新数据")

                # 执行更新任务
                tasks = [
                    ("获取股票数据", self._update_stock_data, (), {}),
                    ("执行自动交易", self._execute_auto_trades, (), {}),
                    ("刷新所有页面", self._refresh_all_pages, (), {})
                ]

                dialog.execute_tasks_sequentially(tasks)
            else:
                # 直接执行
                self._update_stock_data()
                if self.auto_trade_enabled:
                    self._execute_auto_trades()
                self._refresh_all_pages()

            # 更新状态
            self.status_widget.set_operation("数据更新完成")
            self.status_widget.set_update_time(datetime.now())

            # 发送数据更新信号
            self.data_updated.emit()

            self.logger.info("数据更新完成")

        except Exception as e:
            self.logger.error(f"更新数据失败: {e}")
            QMessageBox.critical(self, "错误", f"更新数据失败: {str(e)}")

    def _update_stock_data(self, progress_callback=None):
        """更新股票数据"""
        try:
            if progress_callback:
                progress_callback("开始更新股票数据...")

            # 获取所有股票
            stocks = self.db.get_stocks()
            if progress_callback:
                progress_callback(f"共 {len(stocks)} 只股票需要更新")

            # 遍历更新每只股票
            for i, stock in enumerate(stocks):
                if progress_callback:
                    progress_callback(f"更新股票: {stock.code} - {stock.name} ({i + 1}/{len(stocks)})")

                try:
                    # 获取增量数据
                    last_date = self.db.get_latest_kline_date(stock.code, 'day')
                    kline_data = self.data_fetcher.get_incremental_data(
                        stock.code, last_date, 'day'
                    )

                    if kline_data:
                        # 计算技术指标
                        ma_short = self.config.get('ma_short', 5)
                        ma_long = self.config.get('ma_long', 10)
                        kline_with_indicators = self.data_fetcher.calculate_technical_indicators(
                            kline_data, ma_short, ma_long
                        )

                        # 保存数据
                        self.db.save_kline_data(stock.code, kline_with_indicators, 'day')

                        # 更新股票最后更新时间
                        stock.last_update = datetime.now()
                        session = self.db.get_session()
                        session.add(stock)
                        session.commit()

                        if progress_callback:
                            progress_callback(f"股票 {stock.code} 更新完成，新增 {len(kline_data)} 条数据")

                except Exception as e:
                    self.logger.error(f"更新股票 {stock.code} 失败: {e}")
                    if progress_callback:
                        progress_callback(f"股票 {stock.code} 更新失败: {str(e)}", "error")

            # 更新配置中的最后更新时间
            self.config.update_last_data_update()

            if progress_callback:
                progress_callback("股票数据更新完成")

            return True

        except Exception as e:
            self.logger.error(f"更新股票数据失败: {e}")
            if progress_callback:
                progress_callback(f"更新股票数据失败: {str(e)}", "error")
            return False

    def _execute_auto_trades(self, progress_callback=None):
        """执行自动交易"""
        if not self.auto_trade_enabled:
            if progress_callback:
                progress_callback("自动交易已禁用，跳过")
            return True

        try:
            if progress_callback:
                progress_callback("开始执行自动交易...")

            if not self.trader:
                if progress_callback:
                    progress_callback("交易器未初始化，跳过")
                return True

            # 获取所有股票
            stocks = self.db.get_stocks()
            if progress_callback:
                progress_callback(f"共 {len(stocks)} 只股票需要检查交易")

            # 批量检查交易
            stock_codes = [stock.code for stock in stocks]
            results = self.trader.batch_check_and_execute_trades(stock_codes, progress_callback)

            # 统计结果
            total_trades = 0
            successful_trades = 0

            for stock_code, trade_results in results.items():
                for result in trade_results:
                    total_trades += 1
                    if result.get('success', False):
                        successful_trades += 1

            if progress_callback:
                progress_callback(f"自动交易完成: 共 {total_trades} 笔交易，成功 {successful_trades} 笔")

            # 发送交易执行信号
            if total_trades > 0:
                self.trade_executed.emit()

            return True

        except Exception as e:
            self.logger.error(f"执行自动交易失败: {e}")
            if progress_callback:
                progress_callback(f"执行自动交易失败: {str(e)}", "error")
            return False

    def _refresh_all_pages(self, progress_callback=None):
        """刷新所有页面"""
        try:
            if progress_callback:
                progress_callback("开始刷新页面数据...")

            # 刷新监控中心
            if progress_callback:
                progress_callback("刷新监控中心...")
            self.monitor_tab.refresh_data()

            # 刷新模拟交易
            if progress_callback:
                progress_callback("刷新模拟交易...")
            self.simulation_tab.refresh_data()

            # 刷新账户统计
            if progress_callback:
                progress_callback("刷新账户统计...")
            self.statistics_tab.refresh_data()

            # 刷新系统日志
            if progress_callback:
                progress_callback("刷新系统日志...")
            self.log_tab.refresh_logs()

            if progress_callback:
                progress_callback("所有页面刷新完成")

            return True

        except Exception as e:
            self.logger.error(f"刷新页面失败: {e}")
            if progress_callback:
                progress_callback(f"刷新页面失败: {str(e)}", "error")
            return False

    def on_refresh_pages(self):
        """刷新所有页面"""
        try:
            # 刷新所有标签页
            self.monitor_tab.refresh_data()
            self.simulation_tab.refresh_data()
            self.statistics_tab.refresh_data()
            self.log_tab.refresh_logs()

            self.status_widget.set_operation("页面刷新完成")

            self.logger.info("页面刷新完成")

        except Exception as e:
            self.logger.error(f"刷新页面失败: {e}")
            QMessageBox.critical(self, "错误", f"刷新页面失败: {str(e)}")

    def on_check_data(self):
        """检查数据"""
        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("检查数据")

            dialog.execute_task(self._check_data_integrity)

        except Exception as e:
            self.logger.error(f"检查数据失败: {e}")
            QMessageBox.critical(self, "错误", f"检查数据失败: {str(e)}")

    def on_backup_data(self):
        """备份数据"""
        if not self.backup_manager:
            QMessageBox.warning(self, "警告", "备份管理器未初始化")
            return

        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("备份数据")

            def backup_task(progress_callback):
                backup_file = self.backup_manager.create_backup('manual')
                if backup_file:
                    progress_callback(f"备份创建成功: {backup_file}", "success")
                    return backup_file
                else:
                    progress_callback("备份创建失败", "error")
                    return None

            result = dialog.execute_task(backup_task)

            if result:
                QMessageBox.information(self, "成功", f"备份创建成功: {result}")
                self.status_widget.set_operation("数据备份完成")

        except Exception as e:
            self.logger.error(f"备份数据失败: {e}")
            QMessageBox.critical(self, "错误", f"备份数据失败: {str(e)}")

    def on_restore_data(self):
        """恢复数据"""
        if not self.backup_manager:
            QMessageBox.warning(self, "警告", "备份管理器未初始化")
            return

        try:
            from PyQt6.QtWidgets import QFileDialog

            # 选择备份文件
            backup_file, _ = QFileDialog.getOpenFileName(
                self, "选择备份文件", "data/backups",
                "备份文件 (*.zip);;所有文件 (*.*)"
            )

            if not backup_file:
                return

            # 确认恢复
            reply = QMessageBox.question(
                self, "确认",
                "确定要恢复备份吗？这将覆盖当前数据。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply != QMessageBox.StandardButton.Yes:
                return

            # 执行恢复
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("恢复数据")

            def restore_task(progress_callback):
                success, message = self.backup_manager.restore_backup(backup_file)
                if success:
                    progress_callback("数据恢复成功", "success")
                else:
                    progress_callback(f"数据恢复失败: {message}", "error")
                return success

            result = dialog.execute_task(restore_task)

            if result:
                QMessageBox.information(self, "成功", "数据恢复成功，需要重启程序")
                self.status_widget.set_operation("数据恢复完成")
                # 可以在这里提示重启

        except Exception as e:
            self.logger.error(f"恢复数据失败: {e}")
            QMessageBox.critical(self, "错误", f"恢复数据失败: {str(e)}")

    def on_manual_trade(self):
        """手动交易"""
        try:
            # 这里可以实现手动交易对话框
            QMessageBox.information(self, "提示", "手动交易功能暂未实现")

        except Exception as e:
            self.logger.error(f"手动交易失败: {e}")
            QMessageBox.critical(self, "错误", f"手动交易失败: {str(e)}")

    def on_test_email(self):
        """测试邮件"""
        if not self.email_sender:
            QMessageBox.warning(self, "警告", "邮件服务未初始化")
            return

        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("发送测试邮件")

            def test_email_task(progress_callback):
                success, message = self.email_sender.send_test_email()
                if success:
                    progress_callback("测试邮件发送成功", "success")
                else:
                    progress_callback(f"测试邮件发送失败: {message}", "error")
                return success

            result = dialog.execute_task(test_email_task)

            if result:
                QMessageBox.information(self, "成功", "测试邮件发送成功")
                self.status_widget.set_operation("测试邮件发送成功")

        except Exception as e:
            self.logger.error(f"发送测试邮件失败: {e}")
            QMessageBox.critical(self, "错误", f"发送测试邮件失败: {str(e)}")

    def on_send_daily_report(self):
        """发送日报"""
        if not self.email_sender:
            QMessageBox.warning(self, "警告", "邮件服务未初始化")
            return

        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("发送日报")

            def send_report_task(progress_callback):
                success, message = self.email_sender.send_daily_report()
                if success:
                    progress_callback("日报发送成功", "success")
                else:
                    progress_callback(f"日报发送失败: {message}", "error")
                return success

            result = dialog.execute_task(send_report_task)

            if result:
                QMessageBox.information(self, "成功", "日报发送成功")
                self.status_widget.set_operation("日报发送成功")

        except Exception as e:
            self.logger.error(f"发送日报失败: {e}")
            QMessageBox.critical(self, "错误", f"发送日报失败: {str(e)}")

    def on_about(self):
        """关于"""
        about_text = """
        <h2>股票监测与模拟交易系统</h2>
        <p>版本: 1.0.0</p>
        <p>作者: 股票监测系统开发团队</p>
        <p>Python版本: 3.11</p>
        <p>技术支持: stock.monitor@example.com</p>
        <p>版权 © 2024 股票监测系统 版权所有</p>
        """

        QMessageBox.about(self, "关于", about_text)

    def on_help(self):
        """使用说明"""
        help_text = """
        <h2>使用说明</h2>

        <h3>1. 监控中心</h3>
        <p>• 查看股票列表和实时数据</p>
        <p>• 查看K线图表和技术指标</p>
        <p>• 筛选和搜索股票</p>

        <h3>2. 模拟交易</h3>
        <p>• 查看账户持仓和交易记录</p>
        <p>• 手动执行交易操作</p>
        <p>• 查看交易统计信息</p>

        <h3>3. 账户统计</h3>
        <p>• 查看账户盈亏统计</p>
        <p>• 分析交易表现</p>
        <p>• 生成统计图表</p>

        <h3>4. 系统日志</h3>
        <p>• 查看系统运行日志</p>
        <p>• 导出日志文件</p>
        <p>• 清理旧日志</p>

        <h3>5. 系统设置</h3>
        <p>• 配置数据源和交易参数</p>
        <p>• 设置邮件通知</p>
        <p>• 管理备份和系统选项</p>

        <h3>快捷键</h3>
        <p>• Ctrl+U: 更新数据</p>
        <p>• F5: 刷新页面</p>
        <p>• Ctrl+M: 手动交易</p>
        <p>• Ctrl+Q: 退出程序</p>
        """

        QMessageBox.information(self, "使用说明", help_text)

    def on_data_updated(self):
        """处理数据更新"""
        self.logger.info("数据已更新")

    def on_trade_executed(self):
        """处理交易执行"""
        self.logger.info("交易已执行")

    def on_config_updated(self):
        """处理配置更新"""
        self.logger.info("配置已更新，重新加载配置")

        # 重新加载配置
        self.config._load_config()

        # 更新实例变量
        self.auto_update_enabled = self.config.get('auto_update', True)
        self.auto_trade_enabled = self.config.get('auto_trade', True)

        # 重新加载样式
        self._load_styles()

        # 刷新页面
        self.on_refresh_pages()

        self.status_widget.set_operation("配置更新完成")

    def on_data_updated_signal(self):
        """处理数据更新信号"""
        # 可以在这里添加额外的处理逻辑
        pass

    def on_trade_executed_signal(self):
        """处理交易执行信号"""
        # 可以在这里添加额外的处理逻辑
        pass

    def on_tab_changed(self, index: int):
        """标签页切换"""
        tab_names = ["监控中心", "模拟交易", "账户统计", "系统日志", "系统设置"]
        if 0 <= index < len(tab_names):
            self.status_widget.set_operation(f"切换到 {tab_names[index]}")

    def closeEvent(self, event: QCloseEvent):
        """关闭事件"""
        try:
            # 停止所有定时器
            self.update_timer.stop()
            self.email_timer.stop()
            self.backup_timer.stop()

            # 关闭数据库连接
            self.db.close()

            # 记录日志
            self.logger.info("应用程序关闭")

            # 确认关闭
            reply = QMessageBox.question(
                self, "确认",
                "确定要退出程序吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply == QMessageBox.StandardButton.Yes:
                event.accept()
            else:
                event.ignore()

        except Exception as e:
            self.logger.error(f"关闭程序时发生错误: {e}")
            event.accept()
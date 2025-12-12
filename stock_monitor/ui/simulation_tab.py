# -*- coding: utf-8 -*-
"""
模拟交易标签页
显示账户持仓、交易记录和模拟交易功能
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, date, timedelta

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QGridLayout,
    QPushButton, QComboBox, QLabel, QLineEdit, QTableWidget,
    QTableWidgetItem, QMessageBox, QMenu, QHeaderView, QGroupBox,
    QTextEdit, QCheckBox, QSpinBox, QDoubleSpinBox, QProgressBar,
    QTabWidget, QFrame, QSizePolicy
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QTimer, QDate, QPoint
)
from PyQt6.QtGui import (
    QAction, QCursor, QFont, QColor, QBrush, QIcon
)

from .components import AccountTableWidget, TradeTableWidget
from .progress_dialog import ProgressDialog
from core.database import Database
from core.trader import Trader
from core.logger import get_logger
from core.config import Config
from utils.helpers import format_number, format_currency


class SimulationTab(QWidget):
    """模拟交易标签页"""

    # 信号定义
    data_updated = pyqtSignal()  # 数据更新信号

    def __init__(self):
        super().__init__()
        self.logger = get_logger()
        self.db = Database()
        self.config = Config()
        self.trader = None

        # 当前选中的账户
        self.current_account_id = None

        # 定时器用于自动更新
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.auto_update_positions)
        self.update_timer.start(30000)  # 每30秒更新一次持仓价值

        # 初始化UI
        self._init_ui()
        self._setup_connections()
        self._load_initial_data()

    def _init_ui(self):
        """初始化UI"""
        # 主布局
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)

        # 控制面板
        control_panel = self._create_control_panel()
        main_layout.addWidget(control_panel)

        # 主内容区域
        content_splitter = QSplitter(Qt.Orientation.Vertical)

        # 上部分：账户持仓表格
        top_widget = QWidget()
        top_layout = QVBoxLayout(top_widget)
        top_layout.setContentsMargins(0, 0, 0, 0)

        # 账户表格标题
        account_title_layout = QHBoxLayout()
        account_title_layout.addWidget(QLabel("账户持仓列表"))
        account_title_layout.addStretch()

        # 账户统计信息
        self.account_stats_label = QLabel("持仓账户: 0 | 盈利账户: 0 | 亏损账户: 0")
        account_title_layout.addWidget(self.account_stats_label)

        top_layout.addLayout(account_title_layout)

        # 账户表格
        self.account_table = AccountTableWidget()
        top_layout.addWidget(self.account_table)

        content_splitter.addWidget(top_widget)

        # 下部分：交易记录和详情
        bottom_widget = QWidget()
        bottom_layout = QHBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(0, 0, 0, 0)
        bottom_layout.setSpacing(10)

        # 左侧：交易记录
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # 交易记录标题
        trade_title_layout = QHBoxLayout()
        trade_title_layout.addWidget(QLabel("账户交易记录"))
        trade_title_layout.addStretch()

        # 交易记录筛选
        self.trade_filter_combo = QComboBox()
        self.trade_filter_combo.addItems(["全部交易", "仅买入", "仅卖出"])
        trade_title_layout.addWidget(QLabel("筛选:"))
        trade_title_layout.addWidget(self.trade_filter_combo)

        left_layout.addLayout(trade_title_layout)

        # 交易记录表格
        self.trade_table = TradeTableWidget()
        left_layout.addWidget(self.trade_table)

        bottom_layout.addWidget(left_widget, 2)

        # 右侧：交易详情和统计
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        # 交易详情
        detail_group = QGroupBox("交易详情")
        detail_layout = QVBoxLayout(detail_group)

        # 交易详情内容
        self.trade_detail_text = QTextEdit()
        self.trade_detail_text.setReadOnly(True)
        self.trade_detail_text.setMaximumHeight(200)
        detail_layout.addWidget(self.trade_detail_text)

        right_layout.addWidget(detail_group)

        # 账户统计
        stats_group = QGroupBox("账户统计")
        stats_layout = QGridLayout(stats_group)

        # 统计项
        stats_layout.addWidget(QLabel("初始资金:"), 0, 0)
        self.initial_balance_label = QLabel("0.00")
        stats_layout.addWidget(self.initial_balance_label, 0, 1)

        stats_layout.addWidget(QLabel("当前余额:"), 1, 0)
        self.current_balance_label = QLabel("0.00")
        stats_layout.addWidget(self.current_balance_label, 1, 1)

        stats_layout.addWidget(QLabel("总盈亏:"), 2, 0)
        self.total_profit_loss_label = QLabel("0.00")
        stats_layout.addWidget(self.total_profit_loss_label, 2, 1)

        stats_layout.addWidget(QLabel("总盈亏比例:"), 3, 0)
        self.total_profit_loss_rate_label = QLabel("0.00%")
        stats_layout.addWidget(self.total_profit_loss_rate_label, 3, 1)

        stats_layout.addWidget(QLabel("交易次数:"), 0, 2)
        self.total_trades_label = QLabel("0")
        stats_layout.addWidget(self.total_trades_label, 0, 3)

        stats_layout.addWidget(QLabel("胜率:"), 1, 2)
        self.win_rate_label = QLabel("0.00%")
        stats_layout.addWidget(self.win_rate_label, 1, 3)

        stats_layout.addWidget(QLabel("盈利次数:"), 2, 2)
        self.win_trades_label = QLabel("0")
        stats_layout.addWidget(self.win_trades_label, 2, 3)

        stats_layout.addWidget(QLabel("亏损次数:"), 3, 2)
        self.loss_trades_label = QLabel("0")
        stats_layout.addWidget(self.loss_trades_label, 3, 3)

        right_layout.addWidget(stats_group)

        # 系统状态
        status_group = QGroupBox("系统状态")
        status_layout = QVBoxLayout(status_group)

        # 自动交易开关
        self.auto_trade_check = QCheckBox("启用自动交易")
        self.auto_trade_check.setChecked(self.config.get('auto_trade', True))
        status_layout.addWidget(self.auto_trade_check)

        # 状态信息
        self.system_status_label = QLabel("状态: 正常")
        status_layout.addWidget(self.system_status_label)

        # 最后检查时间
        self.last_check_label = QLabel("最后检查: --:--:--")
        status_layout.addWidget(self.last_check_label)

        right_layout.addWidget(status_group)

        bottom_layout.addWidget(right_widget, 1)

        content_splitter.addWidget(bottom_widget)

        # 设置分割比例
        content_splitter.setSizes([400, 300])

        main_layout.addWidget(content_splitter, 1)

        # 状态栏
        status_bar = self._create_status_bar()
        main_layout.addWidget(status_bar)

    def _create_control_panel(self) -> QWidget:
        """创建控制面板"""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        # 检查持仓数据按钮
        self.check_positions_button = QPushButton("检查持仓数据")
        self.check_positions_button.setMinimumWidth(120)
        layout.addWidget(self.check_positions_button)

        # 手动交易按钮
        self.manual_trade_button = QPushButton("手动交易")
        self.manual_trade_button.setMinimumWidth(100)
        layout.addWidget(self.manual_trade_button)

        # 暂停/恢复账户按钮
        self.toggle_account_button = QPushButton("暂停账户")
        self.toggle_account_button.setMinimumWidth(100)
        layout.addWidget(self.toggle_account_button)

        # 关闭账户按钮
        self.close_account_button = QPushButton("关闭账户")
        self.close_account_button.setMinimumWidth(100)
        layout.addWidget(self.close_account_button)

        layout.addStretch()

        # 账户筛选
        layout.addWidget(QLabel("账户状态:"))
        self.account_filter_combo = QComboBox()
        self.account_filter_combo.addItems(["全部", "运行中", "已暂停", "已关闭"])
        layout.addWidget(self.account_filter_combo)

        return panel

    def _create_status_bar(self) -> QWidget:
        """创建状态栏"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 自动交易状态
        self.auto_trade_status_label = QLabel(
            "自动交易: 开启" if self.config.get('auto_trade', True) else "自动交易: 关闭")
        layout.addWidget(self.auto_trade_status_label)

        # 总账户数
        self.total_accounts_label = QLabel("总账户数: 0")
        layout.addWidget(self.total_accounts_label)

        # 有持仓账户数
        self.positions_accounts_label = QLabel("有持仓账户: 0")
        layout.addWidget(self.positions_accounts_label)

        layout.addStretch()

        # 刷新时间
        self.refresh_time_label = QLabel("最后刷新: --:--:--")
        layout.addWidget(self.refresh_time_label)

        return widget

    def _setup_connections(self):
        """设置信号连接"""
        # 按钮连接
        self.check_positions_button.clicked.connect(self.on_check_positions)
        self.manual_trade_button.clicked.connect(self.on_manual_trade)
        self.toggle_account_button.clicked.connect(self.on_toggle_account)
        self.close_account_button.clicked.connect(self.on_close_account)

        # 筛选连接
        self.account_filter_combo.currentIndexChanged.connect(self.on_account_filter_changed)
        self.trade_filter_combo.currentIndexChanged.connect(self.on_trade_filter_changed)

        # 表格连接
        self.account_table.selection_changed.connect(self.on_account_selected)

        # 自动交易开关
        self.auto_trade_check.stateChanged.connect(self.on_auto_trade_changed)

    def _load_initial_data(self):
        """加载初始数据"""
        # 加载账户数据
        self.load_account_data()

        # 初始化交易器
        try:
            self.trader = Trader()
        except Exception as e:
            self.logger.error(f"初始化交易器失败: {e}")

        # 更新系统状态
        self.update_system_status()

    def load_account_data(self, status_filter: str = None):
        """加载账户数据"""
        try:
            # 转换状态筛选
            status_map = {
                "全部": None,
                "运行中": "running",
                "已暂停": "paused",
                "已关闭": "closed"
            }

            status = status_map.get(status_filter) if status_filter else None

            # 更新表格
            self.account_table.load_account_data(status)

            # 更新统计信息
            self._update_account_statistics()

            # 更新状态栏
            self.update_status_bar()

        except Exception as e:
            self.logger.error(f"加载账户数据失败: {e}")
            QMessageBox.critical(self, "错误", f"加载账户数据失败: {str(e)}")

    def _update_account_statistics(self):
        """更新账户统计信息"""
        try:
            # 获取所有账户
            accounts = self.db.get_accounts()
            total_accounts = len(accounts)

            # 统计持仓账户、盈利账户、亏损账户
            position_accounts = 0
            profitable_accounts = 0
            losing_accounts = 0

            for account in accounts:
                # 检查是否有持仓
                position = self.db.get_position(account.account_id)
                if position and position.quantity > 0:
                    position_accounts += 1

                    # 检查盈亏
                    if position.profit_loss > 0:
                        profitable_accounts += 1
                    elif position.profit_loss < 0:
                        losing_accounts += 1

            # 更新标签
            self.account_stats_label.setText(
                f"持仓账户: {position_accounts} | "
                f"盈利账户: {profitable_accounts} | "
                f"亏损账户: {losing_accounts}"
            )

            # 更新状态栏
            self.total_accounts_label.setText(f"总账户数: {total_accounts}")
            self.positions_accounts_label.setText(f"有持仓账户: {position_accounts}")

        except Exception as e:
            self.logger.error(f"更新账户统计失败: {e}")

    def update_status_bar(self):
        """更新状态栏"""
        try:
            # 更新自动交易状态
            auto_trade_enabled = self.config.get('auto_trade', True)
            self.auto_trade_status_label.setText(
                "自动交易: 开启" if auto_trade_enabled else "自动交易: 关闭"
            )

            # 更新刷新时间
            current_time = datetime.now().strftime("%H:%M:%S")
            self.refresh_time_label.setText(f"最后刷新: {current_time}")

        except Exception as e:
            self.logger.error(f"更新状态栏失败: {e}")

    def update_system_status(self):
        """更新系统状态"""
        try:
            # 获取系统状态
            if self.trader:
                summary = self.trader.get_trading_summary()

                if summary:
                    status_text = "状态: 正常"
                    if summary.get('running_accounts', 0) == 0:
                        status_text = "状态: 无运行账户"

                    self.system_status_label.setText(status_text)

            # 更新最后检查时间
            current_time = datetime.now().strftime("%H:%M:%S")
            self.last_check_label.setText(f"最后检查: {current_time}")

        except Exception as e:
            self.logger.error(f"更新系统状态失败: {e}")

    def on_check_positions(self):
        """检查持仓数据"""
        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("检查持仓数据")

            def check_task(progress_callback):
                # 获取所有账户
                accounts = self.db.get_accounts()
                total_accounts = len(accounts)

                progress_callback(f"开始检查 {total_accounts} 个账户的持仓数据")

                errors_found = 0
                for i, account in enumerate(accounts):
                    progress_callback(f"检查账户: {account.account_id} ({i + 1}/{total_accounts})")

                    # 检查持仓数据一致性
                    position = self.db.get_position(account.account_id)

                    if position:
                        # 检查数量是否为正整数且是100的倍数
                        if position.quantity < 0 or position.quantity % 100 != 0:
                            errors_found += 1
                            self.logger.error(f"账户 {account.account_id} 持仓数量异常: {position.quantity}")

                        # 检查成本价是否为正数
                        if position.cost_price <= 0:
                            errors_found += 1
                            self.logger.error(f"账户 {account.account_id} 成本价异常: {position.cost_price}")

                        # 检查市值计算是否正确
                        expected_market_value = position.quantity * position.current_price
                        if abs(position.market_value - expected_market_value) > 0.01:
                            errors_found += 1
                            self.logger.error(
                                f"账户 {account.account_id} 市值计算异常: "
                                f"实际 {position.market_value}, 预期 {expected_market_value}"
                            )

                    # 检查余额是否为非负数
                    if account.balance < 0:
                        errors_found += 1
                        self.logger.error(f"账户 {account.account_id} 余额异常: {account.balance}")

                if errors_found == 0:
                    progress_callback("所有持仓数据检查完成，未发现问题", "success")
                else:
                    progress_callback(f"检查完成，发现 {errors_found} 个问题", "warning")

                return errors_found

            result = dialog.execute_task(check_task)

            if result == 0:
                QMessageBox.information(self, "成功", "持仓数据检查完成，未发现问题")
            else:
                QMessageBox.warning(self, "警告", f"持仓数据检查完成，发现 {result} 个问题")

            # 刷新数据
            self.refresh_data()

        except Exception as e:
            self.logger.error(f"检查持仓数据失败: {e}")
            QMessageBox.critical(self, "错误", f"检查持仓数据失败: {str(e)}")

    def on_manual_trade(self):
        """手动交易"""
        try:
            # 如果没有选中账户，提示选择
            if not self.current_account_id:
                QMessageBox.warning(self, "警告", "请先选择一个账户")
                return

            # 创建手动交易对话框
            from PyQt6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QComboBox

            dialog = QDialog(self)
            dialog.setWindowTitle("手动交易")
            dialog.setMinimumWidth(400)

            layout = QFormLayout(dialog)

            # 账户信息
            account = self.db.get_account_by_id(self.current_account_id)
            layout.addRow(QLabel(f"账户ID: {account.account_id}"))
            layout.addRow(QLabel(f"股票: {account.stock_name} ({account.stock_code})"))
            layout.addRow(QLabel(f"当前余额: {format_currency(account.balance)}"))

            # 持仓信息
            position = self.db.get_position(self.current_account_id)
            if position and position.quantity > 0:
                layout.addRow(QLabel(f"持仓数量: {position.quantity}"))
                layout.addRow(QLabel(f"成本价: {format_currency(position.cost_price)}"))
                layout.addRow(QLabel(f"当前价: {format_currency(position.current_price)}"))

            layout.addRow(QLabel(""))  # 空行

            # 交易类型
            trade_type_combo = QComboBox()
            trade_type_combo.addItems(["买入", "卖出"])
            layout.addRow("交易类型:", trade_type_combo)

            # 交易价格
            price_spin = QDoubleSpinBox()
            price_spin.setRange(0.01, 10000)
            price_spin.setDecimals(2)
            price_spin.setSuffix(" 元")
            layout.addRow("交易价格:", price_spin)

            # 交易数量
            quantity_spin = QSpinBox()
            quantity_spin.setRange(100, 1000000)
            quantity_spin.setSingleStep(100)
            layout.addRow("交易数量:", quantity_spin)

            # 交易原因
            reason_edit = QLineEdit()
            reason_edit.setPlaceholderText("输入交易原因...")
            layout.addRow("交易原因:", reason_edit)

            # 计算按钮
            calc_button = QPushButton("计算金额")
            layout.addRow(calc_button)

            # 金额显示
            amount_label = QLabel("0.00")
            layout.addRow("交易金额:", amount_label)

            # 计算金额函数
            def calculate_amount():
                price = price_spin.value()
                quantity = quantity_spin.value()
                amount = price * quantity
                amount_label.setText(format_currency(amount))

            price_spin.valueChanged.connect(calculate_amount)
            quantity_spin.valueChanged.connect(calculate_amount)
            calc_button.clicked.connect(calculate_amount)

            # 初始化计算
            calculate_amount()

            # 按钮
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok |
                QDialogButtonBox.StandardButton.Cancel
            )
            layout.addRow(buttons)

            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)

            if dialog.exec() == QDialog.DialogCode.Accepted:
                trade_type = "buy" if trade_type_combo.currentText() == "买入" else "sell"
                price = price_spin.value()
                quantity = quantity_spin.value()
                reason = reason_edit.text().strip() or "手动交易"

                # 验证交易
                if trade_type == "buy":
                    # 检查余额是否足够
                    amount = price * quantity
                    if amount > account.balance:
                        QMessageBox.warning(self, "警告", "余额不足，无法买入")
                        return

                    # 检查是否已有持仓
                    if position and position.quantity > 0:
                        QMessageBox.warning(self, "警告", "已有持仓，不能重复买入")
                        return

                elif trade_type == "sell":
                    # 检查是否有持仓
                    if not position or position.quantity == 0:
                        QMessageBox.warning(self, "警告", "没有持仓，无法卖出")
                        return

                    # 检查卖出数量是否超过持仓
                    if quantity > position.quantity:
                        QMessageBox.warning(self, "警告", "卖出数量超过持仓数量")
                        return

                # 执行交易
                self.execute_manual_trade(trade_type, price, quantity, reason)

        except Exception as e:
            self.logger.error(f"手动交易失败: {e}")
            QMessageBox.critical(self, "错误", f"手动交易失败: {str(e)}")

    def execute_manual_trade(self, trade_type: str, price: float, quantity: int, reason: str):
        """执行手动交易"""
        try:
            if not self.trader:
                QMessageBox.warning(self, "警告", "交易器未初始化")
                return

            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("执行手动交易")

            def trade_task(progress_callback):
                stock_code = self.current_account_id.split('_')[0]

                if trade_type == "buy":
                    progress_callback(f"执行买入: {stock_code}, 价格: {price}, 数量: {quantity}")
                    result = self.trader.execute_buy(stock_code, price, reason)
                else:
                    progress_callback(f"执行卖出: {stock_code}, 价格: {price}, 数量: {quantity}")
                    result = self.trader.execute_sell(stock_code, price, reason)

                if result.get('success', False):
                    progress_callback("交易执行成功", "success")
                    # 发射数据更新信号
                    self.data_updated.emit()
                else:
                    progress_callback(f"交易执行失败: {result.get('message', '未知错误')}", "error")

                return result

            result = dialog.execute_task(trade_task)

            if result.get('success', False):
                QMessageBox.information(self, "成功", "交易执行成功")

                # 刷新数据
                self.refresh_data()

                # 更新选中的账户详情
                if self.current_account_id:
                    self.load_account_details(self.current_account_id)
            else:
                QMessageBox.warning(self, "失败", result.get('message', '交易执行失败'))

        except Exception as e:
            self.logger.error(f"执行手动交易失败: {e}")
            QMessageBox.critical(self, "错误", f"执行手动交易失败: {str(e)}")

    def on_toggle_account(self):
        """暂停/恢复账户"""
        try:
            if not self.current_account_id:
                QMessageBox.warning(self, "警告", "请先选择一个账户")
                return

            account = self.db.get_account_by_id(self.current_account_id)
            if not account:
                return

            session = self.db.get_session()
            try:
                if account.status == 'running':
                    # 暂停账户
                    account.status = 'paused'
                    self.toggle_account_button.setText("恢复账户")
                    QMessageBox.information(self, "成功", f"账户 {self.current_account_id} 已暂停")
                else:
                    # 恢复账户
                    account.status = 'running'
                    self.toggle_account_button.setText("暂停账户")
                    QMessageBox.information(self, "成功", f"账户 {self.current_account_id} 已恢复")

                session.commit()

                # 刷新数据
                self.refresh_data()

            except Exception as e:
                session.rollback()
                raise
            finally:
                session.close()

        except Exception as e:
            self.logger.error(f"切换账户状态失败: {e}")
            QMessageBox.critical(self, "错误", f"切换账户状态失败: {str(e)}")

    def on_close_account(self):
        """关闭账户"""
        try:
            if not self.current_account_id:
                QMessageBox.warning(self, "警告", "请先选择一个账户")
                return

            # 确认关闭
            reply = QMessageBox.question(
                self, "确认",
                f"确定要关闭账户 {self.current_account_id} 吗？\n"
                "关闭账户后将无法进行交易，但数据会保留。",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply != QMessageBox.StandardButton.Yes:
                return

            account = self.db.get_account_by_id(self.current_account_id)
            if not account:
                return

            session = self.db.get_session()
            try:
                account.status = 'closed'
                session.commit()

                QMessageBox.information(self, "成功", f"账户 {self.current_account_id} 已关闭")

                # 刷新数据
                self.refresh_data()

            except Exception as e:
                session.rollback()
                raise
            finally:
                session.close()

        except Exception as e:
            self.logger.error(f"关闭账户失败: {e}")
            QMessageBox.critical(self, "错误", f"关闭账户失败: {str(e)}")

    def on_account_filter_changed(self, index: int):
        """账户筛选条件变化"""
        filter_text = self.account_filter_combo.currentText()
        self.load_account_data(filter_text)

    def on_trade_filter_changed(self, index: int):
        """交易筛选条件变化"""
        if not self.current_account_id:
            return

        filter_text = self.trade_filter_combo.currentText()
        limit = 100  # 限制显示数量

        if filter_text == "全部交易":
            self.load_trade_data(self.current_account_id, limit)
        elif filter_text == "仅买入":
            self.load_trade_data_by_type(self.current_account_id, 'buy', limit)
        elif filter_text == "仅卖出":
            self.load_trade_data_by_type(self.current_account_id, 'sell', limit)

    def on_account_selected(self, account_id: str):
        """账户选中"""
        self.current_account_id = account_id

        if account_id:
            # 更新账户详情
            self.load_account_details(account_id)

            # 更新交易记录
            self.load_trade_data(account_id)

            # 更新按钮状态
            self.update_button_states(account_id)
        else:
            # 清空详情
            self.clear_account_details()

    def update_button_states(self, account_id: str):
        """更新按钮状态"""
        try:
            account = self.db.get_account_by_id(account_id)
            if not account:
                return

            if account.status == 'running':
                self.toggle_account_button.setText("暂停账户")
                self.toggle_account_button.setEnabled(True)
                self.close_account_button.setEnabled(True)
            elif account.status == 'paused':
                self.toggle_account_button.setText("恢复账户")
                self.toggle_account_button.setEnabled(True)
                self.close_account_button.setEnabled(True)
            else:  # closed
                self.toggle_account_button.setText("账户已关闭")
                self.toggle_account_button.setEnabled(False)
                self.close_account_button.setEnabled(False)

        except Exception as e:
            self.logger.error(f"更新按钮状态失败: {e}")

    def load_account_details(self, account_id: str):
        """加载账户详情"""
        try:
            account = self.db.get_account_by_id(account_id)
            if not account:
                return

            # 获取持仓信息
            position = self.db.get_position(account_id)

            # 获取交易统计
            trades = self.db.get_trades(account_id)

            # 更新账户统计
            self.initial_balance_label.setText(format_currency(account.initial_balance))
            self.current_balance_label.setText(format_currency(account.balance))

            if position:
                self.total_profit_loss_label.setText(format_currency(position.profit_loss))
                self.total_profit_loss_rate_label.setText(f"{position.profit_loss_rate:.2f}%")
            else:
                self.total_profit_loss_label.setText(format_currency(0))
                self.total_profit_loss_rate_label.setText("0.00%")

            # 交易统计
            total_trades = len(trades)
            win_trades = sum(1 for t in trades if t.profit_loss > 0)
            loss_trades = sum(1 for t in trades if t.profit_loss < 0)
            win_rate = (win_trades / total_trades * 100) if total_trades > 0 else 0

            self.total_trades_label.setText(str(total_trades))
            self.win_trades_label.setText(str(win_trades))
            self.loss_trades_label.setText(str(loss_trades))
            self.win_rate_label.setText(f"{win_rate:.2f}%")

            # 更新交易详情
            self.update_trade_detail(account, position)

        except Exception as e:
            self.logger.error(f"加载账户详情失败: {e}")

    def update_trade_detail(self, account, position):
        """更新交易详情"""
        try:
            detail_text = f"账户ID: {account.account_id}\n"
            detail_text += f"股票: {account.stock_name} ({account.stock_code})\n"
            detail_text += f"账户状态: {account.status}\n"
            detail_text += f"创建时间: {account.created_date.strftime('%Y-%m-%d %H:%M:%S') if account.created_date else '未知'}\n\n"

            if position:
                detail_text += "持仓信息:\n"
                detail_text += f"  持仓数量: {position.quantity} 股\n"
                detail_text += f"  成本价格: {format_currency(position.cost_price)}\n"
                detail_text += f"  当前价格: {format_currency(position.current_price)}\n"
                detail_text += f"  持仓市值: {format_currency(position.market_value)}\n"
                detail_text += f"  盈亏金额: {format_currency(position.profit_loss)}\n"
                detail_text += f"  盈亏比例: {position.profit_loss_rate:.2f}%\n"
                detail_text += f"  持仓天数: {position.position_days} 天\n"
                detail_text += f"  买入日期: {position.buy_date.strftime('%Y-%m-%d') if position.buy_date else '未知'}\n"
            else:
                detail_text += "持仓信息: 无持仓\n"

            self.trade_detail_text.setPlainText(detail_text)

        except Exception as e:
            self.logger.error(f"更新交易详情失败: {e}")

    def clear_account_details(self):
        """清空账户详情"""
        self.trade_detail_text.clear()

        self.initial_balance_label.setText("0.00")
        self.current_balance_label.setText("0.00")
        self.total_profit_loss_label.setText("0.00")
        self.total_profit_loss_rate_label.setText("0.00%")
        self.total_trades_label.setText("0")
        self.win_trades_label.setText("0")
        self.loss_trades_label.setText("0")
        self.win_rate_label.setText("0.00%")

    def load_trade_data(self, account_id: str, limit: int = 100):
        """加载交易数据"""
        try:
            self.trade_table.load_trade_data(account_id, limit)
        except Exception as e:
            self.logger.error(f"加载交易数据失败: {e}")

    def load_trade_data_by_type(self, account_id: str, trade_type: str, limit: int = 100):
        """按类型加载交易数据"""
        try:
            trades = self.db.get_trades(account_id, limit * 2)  # 获取更多数据用于筛选

            # 筛选指定类型的交易
            filtered_trades = [t for t in trades if t.type == trade_type]

            # 更新表格
            self.trade_table.setRowCount(0)
            self.trade_table.setRowCount(min(len(filtered_trades), limit))

            for row, trade in enumerate(filtered_trades[:limit]):
                # 获取账户信息
                account = self.db.get_account_by_id(trade.account_id)
                stock_name = account.stock_name if account else ""

                # 日期
                date_item = QTableWidgetItem(trade.trade_date.strftime("%Y-%m-%d %H:%M"))
                self.trade_table.setItem(row, 0, date_item)

                # 账户ID
                account_item = QTableWidgetItem(trade.account_id)
                self.trade_table.setItem(row, 1, account_item)

                # 类型
                type_text = "买入" if trade.type == 'buy' else "卖出"
                type_item = QTableWidgetItem(type_text)
                if trade.type == 'buy':
                    type_item.setForeground(QBrush(QColor("#ff4444")))
                else:
                    type_item.setForeground(QBrush(QColor("#44aa44")))
                self.trade_table.setItem(row, 2, type_item)

                # 股票
                stock_item = QTableWidgetItem(stock_name)
                self.trade_table.setItem(row, 3, stock_item)

                # 价格
                price_item = QTableWidgetItem(f"{trade.price:.2f}")
                price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 4, price_item)

                # 数量
                quantity_item = QTableWidgetItem(str(trade.quantity))
                quantity_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 5, quantity_item)

                # 金额
                amount_item = QTableWidgetItem(f"{trade.amount:.2f}")
                amount_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 6, amount_item)

                # 手续费
                fee_item = QTableWidgetItem(f"{trade.fee:.2f}")
                fee_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 7, fee_item)

                # 印花税
                tax_item = QTableWidgetItem(f"{trade.tax:.2f}")
                tax_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 8, tax_item)

                # 盈亏
                profit_loss_text = f"{trade.profit_loss:.2f}"
                profit_loss_item = QTableWidgetItem(profit_loss_text)
                profit_loss_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if trade.profit_loss > 0:
                    profit_loss_item.setForeground(QBrush(QColor("#ff4444")))
                elif trade.profit_loss < 0:
                    profit_loss_item.setForeground(QBrush(QColor("#44aa44")))

                self.trade_table.setItem(row, 9, profit_loss_item)

                # 持仓天数
                days_item = QTableWidgetItem(str(trade.position_days))
                days_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.trade_table.setItem(row, 10, days_item)

        except Exception as e:
            self.logger.error(f"按类型加载交易数据失败: {e}")

    def on_auto_trade_changed(self, state: int):
        """自动交易开关变化"""
        try:
            enabled = (state == Qt.CheckState.Checked.value)
            self.config.set('auto_trade', enabled)

            # 更新状态标签
            self.auto_trade_status_label.setText(
                "自动交易: 开启" if enabled else "自动交易: 关闭"
            )

            self.logger.info(f"自动交易设置已更新: {'开启' if enabled else '关闭'}")

        except Exception as e:
            self.logger.error(f"更新自动交易设置失败: {e}")

    def auto_update_positions(self):
        """自动更新持仓价值"""
        try:
            if not self.trader:
                return

            # 获取所有有持仓的账户
            accounts = self.db.get_accounts()
            for account in accounts:
                position = self.db.get_position(account.account_id)
                if position and position.quantity > 0:
                    # 更新持仓价值
                    self.trader.update_position_values(account.stock_code)

            # 如果当前选中的账户有持仓，更新详情
            if self.current_account_id:
                self.load_account_details(self.current_account_id)

        except Exception as e:
            self.logger.error(f"自动更新持仓价值失败: {e}")

    def refresh_data(self):
        """刷新数据（供外部调用）"""
        try:
            # 重新加载账户数据
            filter_text = self.account_filter_combo.currentText()
            self.load_account_data(filter_text)

            # 重新加载选中的账户详情
            if self.current_account_id:
                self.load_account_details(self.current_account_id)

                # 重新加载交易记录
                filter_text = self.trade_filter_combo.currentText()
                self.on_trade_filter_changed(0)  # 触发筛选更新

            # 更新系统状态
            self.update_system_status()

            # 更新状态栏
            self.update_status_bar()

            self.logger.info("模拟交易页面数据已刷新")

        except Exception as e:
            self.logger.error(f"刷新数据失败: {e}")
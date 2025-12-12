# -*- coding: utf-8 -*-
"""
账户统计标签页
显示账户统计信息和详细交易分析
"""

from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, date, timedelta

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QGridLayout,
    QPushButton, QComboBox, QLabel, QLineEdit, QTableWidget,
    QTableWidgetItem, QMessageBox, QHeaderView, QGroupBox,
    QTextEdit, QCheckBox, QSpinBox, QDoubleSpinBox, QProgressBar,
    QTabWidget, QFrame, QSizePolicy, QDateEdit, QFormLayout,
    QScrollArea, QToolButton, QMenu, QDialog, QDialogButtonBox
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QDate, QTimer, QPoint, QSize
)
from PyQt6.QtGui import (
    QAction, QCursor, QFont, QColor, QBrush, QIcon, QPen, QPainter
)
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
import pandas as pd
import numpy as np

from .components import AccountTableWidget, TradeTableWidget
from .progress_dialog import ProgressDialog
from core.database import Database
from core.config import Config
from core.logger import get_logger
from utils.helpers import format_number, format_currency, format_date


class StatisticsTab(QWidget):
    """账户统计标签页"""

    def __init__(self):
        super().__init__()
        self.logger = get_logger()
        self.db = Database()
        self.config = Config()

        # 当前选中的账户
        self.current_account_id = None

        # 时间范围
        self.start_date = date.today() - timedelta(days=30)
        self.end_date = date.today()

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

        # 时间范围控制面板
        time_panel = self._create_time_panel()
        main_layout.addWidget(time_panel)

        # 主内容分割器
        content_splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：账户列表
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # 账户列表标题
        account_title_layout = QHBoxLayout()
        account_title_layout.addWidget(QLabel("账户列表"))
        account_title_layout.addStretch()

        # 账户筛选
        self.account_filter_combo = QComboBox()
        self.account_filter_combo.addItems(["全部账户", "运行中", "已暂停", "已关闭"])
        account_title_layout.addWidget(QLabel("筛选:"))
        account_title_layout.addWidget(self.account_filter_combo)

        left_layout.addLayout(account_title_layout)

        # 账户表格
        self.account_table = AccountTableWidget()
        left_layout.addWidget(self.account_table)

        content_splitter.addWidget(left_widget)

        # 右侧：统计详情
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        # 创建标签页
        self.tab_widget = QTabWidget()

        # 交易明细标签页
        self.trade_detail_tab = self._create_trade_detail_tab()
        self.tab_widget.addTab(self.trade_detail_tab, "交易明细")

        # 统计图表标签页
        self.chart_tab = self._create_chart_tab()
        self.tab_widget.addTab(self.chart_tab, "统计图表")

        # 详细统计标签页
        self.detail_stats_tab = self._create_detail_stats_tab()
        self.tab_widget.addTab(self.detail_stats_tab, "详细统计")

        right_layout.addWidget(self.tab_widget)

        content_splitter.addWidget(right_widget)

        # 设置分割比例
        content_splitter.setSizes([400, 600])

        main_layout.addWidget(content_splitter, 1)

        # 底部统计栏
        bottom_stats = self._create_bottom_stats()
        main_layout.addWidget(bottom_stats)

    def _create_time_panel(self) -> QWidget:
        """创建时间范围控制面板"""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        # 开始日期
        layout.addWidget(QLabel("开始日期:"))
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setDate(QDate.currentDate().addDays(-30))
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("yyyy-MM-dd")
        layout.addWidget(self.start_date_edit)

        # 结束日期
        layout.addWidget(QLabel("结束日期:"))
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setDate(QDate.currentDate())
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("yyyy-MM-dd")
        layout.addWidget(self.end_date_edit)

        # 应用按钮
        self.apply_button = QPushButton("应用")
        layout.addWidget(self.apply_button)

        # 今天按钮
        self.today_button = QPushButton("今天")
        layout.addWidget(self.today_button)

        # 最近7天按钮
        self.week_button = QPushButton("最近7天")
        layout.addWidget(self.week_button)

        # 最近30天按钮
        self.month_button = QPushButton("最近30天")
        layout.addWidget(self.month_button)

        layout.addStretch()

        # 导出按钮
        self.export_button = QPushButton("导出数据")
        layout.addWidget(self.export_button)

        return panel

    def _create_trade_detail_tab(self) -> QWidget:
        """创建交易明细标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 交易明细表格
        self.detail_trade_table = TradeTableWidget()
        layout.addWidget(self.detail_trade_table)

        return widget

    def _create_chart_tab(self) -> QWidget:
        """创建统计图表标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 图表控制面板
        chart_control_layout = QHBoxLayout()

        # 图表类型选择
        chart_control_layout.addWidget(QLabel("图表类型:"))
        self.chart_type_combo = QComboBox()
        self.chart_type_combo.addItems([
            "账户余额走势",
            "盈亏分布图",
            "交易次数统计",
            "胜率变化趋势",
            "持仓天数分布"
        ])
        chart_control_layout.addWidget(self.chart_type_combo)

        # 刷新图表按钮
        self.refresh_chart_button = QPushButton("刷新图表")
        chart_control_layout.addWidget(self.refresh_chart_button)

        chart_control_layout.addStretch()

        layout.addLayout(chart_control_layout)

        # 图表区域
        chart_frame = QFrame()
        chart_frame.setFrameStyle(QFrame.Shape.StyledPanel | QFrame.Shadow.Sunken)
        chart_layout = QVBoxLayout(chart_frame)

        # 创建图表画布
        self.figure = Figure(figsize=(10, 6), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        chart_layout.addWidget(self.canvas)

        layout.addWidget(chart_frame, 1)

        return widget

    def _create_detail_stats_tab(self) -> QWidget:
        """创建详细统计标签页"""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 创建滚动区域
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)

        # 创建内容部件
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)

        # 交易统计
        trade_stats_group = QGroupBox("交易统计")
        trade_stats_layout = QGridLayout(trade_stats_group)

        # 统计项
        stats_labels = [
            ("交易次数:", "total_trades_label"),
            ("盈利次数:", "win_trades_label"),
            ("亏损次数:", "loss_trades_label"),
            ("胜率:", "win_rate_label"),
            ("平均盈利:", "avg_profit_label"),
            ("平均亏损:", "avg_loss_label"),
            ("最大盈利:", "max_profit_label"),
            ("最大亏损:", "max_loss_label"),
            ("累计盈亏:", "total_profit_loss_label"),
            ("累计盈亏比例:", "total_profit_loss_rate_label"),
        ]

        for i, (label_text, label_name) in enumerate(stats_labels):
            row = i // 2
            col = (i % 2) * 2

            trade_stats_layout.addWidget(QLabel(label_text), row, col)
            label = QLabel("0")
            setattr(self, label_name, label)
            trade_stats_layout.addWidget(label, row, col + 1)

        content_layout.addWidget(trade_stats_group)

        # 持仓统计
        position_stats_group = QGroupBox("持仓统计")
        position_stats_layout = QGridLayout(position_stats_group)

        position_labels = [
            ("持仓账户数:", "position_accounts_label"),
            ("平均持仓天数:", "avg_position_days_label"),
            ("最长持仓天数:", "max_position_days_label"),
            ("最短持仓天数:", "min_position_days_label"),
            ("平均持仓市值:", "avg_market_value_label"),
            ("最大持仓市值:", "max_market_value_label"),
        ]

        for i, (label_text, label_name) in enumerate(position_labels):
            row = i // 2
            col = (i % 2) * 2

            position_stats_layout.addWidget(QLabel(label_text), row, col)
            label = QLabel("0")
            setattr(self, label_name, label)
            position_stats_layout.addWidget(label, row, col + 1)

        content_layout.addWidget(position_stats_group)

        # 账户统计
        account_stats_group = QGroupBox("账户统计")
        account_stats_layout = QGridLayout(account_stats_group)

        account_labels = [
            ("总账户数:", "total_accounts_label"),
            ("运行中账户:", "running_accounts_label"),
            ("已暂停账户:", "paused_accounts_label"),
            ("已关闭账户:", "closed_accounts_label"),
            ("平均账户余额:", "avg_account_balance_label"),
            ("总账户余额:", "total_account_balance_label"),
        ]

        for i, (label_text, label_name) in enumerate(account_labels):
            row = i // 2
            col = (i % 2) * 2

            account_stats_layout.addWidget(QLabel(label_text), row, col)
            label = QLabel("0")
            setattr(self, label_name, label)
            account_stats_layout.addWidget(label, row, col + 1)

        content_layout.addWidget(account_stats_group)

        # 添加弹性空间
        content_layout.addStretch()

        # 设置滚动区域内容
        scroll_area.setWidget(content_widget)
        layout.addWidget(scroll_area)

        return widget

    def _create_bottom_stats(self) -> QWidget:
        """创建底部统计栏"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 总统计信息
        self.total_stats_label = QLabel("统计期间: -- 至 -- | 交易次数: 0 | 总盈亏: ¥0.00")
        layout.addWidget(self.total_stats_label)

        layout.addStretch()

        # 更新时间
        self.update_time_label = QLabel("更新时间: --:--:--")
        layout.addWidget(self.update_time_label)

        return widget

    def _setup_connections(self):
        """设置信号连接"""
        # 时间范围按钮
        self.apply_button.clicked.connect(self.on_apply_date_range)
        self.today_button.clicked.connect(self.on_today_clicked)
        self.week_button.clicked.connect(self.on_week_clicked)
        self.month_button.clicked.connect(self.on_month_clicked)
        self.export_button.clicked.connect(self.on_export_data)

        # 账户筛选
        self.account_filter_combo.currentIndexChanged.connect(self.on_account_filter_changed)

        # 图表相关
        self.refresh_chart_button.clicked.connect(self.on_refresh_chart)
        self.chart_type_combo.currentIndexChanged.connect(self.on_chart_type_changed)

        # 账户表格
        self.account_table.selection_changed.connect(self.on_account_selected)

    def _load_initial_data(self):
        """加载初始数据"""
        # 加载账户数据
        self.load_account_data()

        # 设置默认时间范围
        self.update_time_range()

        # 更新总统计信息
        self.update_total_stats()

        # 初始显示图表
        self.refresh_chart_data()

    def load_account_data(self, status_filter: str = None):
        """加载账户数据"""
        try:
            # 转换状态筛选
            status_map = {
                "全部账户": None,
                "运行中": "running",
                "已暂停": "paused",
                "已关闭": "closed"
            }

            status = status_map.get(status_filter) if status_filter else None

            # 更新表格
            self.account_table.load_account_data(status)

        except Exception as e:
            self.logger.error(f"加载账户数据失败: {e}")
            QMessageBox.critical(self, "错误", f"加载账户数据失败: {str(e)}")

    def update_time_range(self):
        """更新时间范围"""
        try:
            # 从日期编辑框获取时间范围
            start_date = self.start_date_edit.date().toPyDate()
            end_date = self.end_date_edit.date().toPyDate()

            # 确保结束日期不早于开始日期
            if start_date > end_date:
                QMessageBox.warning(self, "警告", "开始日期不能晚于结束日期")
                self.start_date_edit.setDate(self.end_date_edit.date().addDays(-30))
                start_date = self.start_date_edit.date().toPyDate()

            self.start_date = start_date
            self.end_date = end_date

            # 更新总统计信息
            self.update_total_stats()

        except Exception as e:
            self.logger.error(f"更新时间范围失败: {e}")

    def update_total_stats(self):
        """更新总统计信息"""
        try:
            # 获取时间范围内的交易
            trades = self.get_trades_in_date_range()

            # 计算统计信息
            total_trades = len(trades)
            total_profit_loss = sum(t.profit_loss for t in trades)

            # 更新标签
            start_str = self.start_date.strftime("%Y-%m-%d")
            end_str = self.end_date.strftime("%Y-%m-%d")
            self.total_stats_label.setText(
                f"统计期间: {start_str} 至 {end_str} | "
                f"交易次数: {total_trades} | "
                f"总盈亏: {format_currency(total_profit_loss)}"
            )

            # 更新时间标签
            current_time = datetime.now().strftime("%H:%M:%S")
            self.update_time_label.setText(f"更新时间: {current_time}")

        except Exception as e:
            self.logger.error(f"更新总统计失败: {e}")

    def get_trades_in_date_range(self, account_id: str = None) -> List:
        """获取时间范围内的交易"""
        try:
            # 获取所有交易
            if account_id:
                trades = self.db.get_trades(account_id)
            else:
                trades = self.db.get_trades()

            # 筛选时间范围内的交易
            filtered_trades = []
            for trade in trades:
                trade_date = trade.trade_date.date() if isinstance(trade.trade_date, datetime) else trade.trade_date
                if self.start_date <= trade_date <= self.end_date:
                    filtered_trades.append(trade)

            return filtered_trades

        except Exception as e:
            self.logger.error(f"获取时间范围内交易失败: {e}")
            return []

    def on_apply_date_range(self):
        """应用日期范围"""
        self.update_time_range()

        # 刷新当前选中的账户数据
        if self.current_account_id:
            self.on_account_selected(self.current_account_id)

        # 刷新图表
        self.refresh_chart_data()

    def on_today_clicked(self):
        """今天按钮点击"""
        today = QDate.currentDate()
        self.start_date_edit.setDate(today)
        self.end_date_edit.setDate(today)
        self.on_apply_date_range()

    def on_week_clicked(self):
        """最近7天按钮点击"""
        today = QDate.currentDate()
        week_ago = today.addDays(-7)
        self.start_date_edit.setDate(week_ago)
        self.end_date_edit.setDate(today)
        self.on_apply_date_range()

    def on_month_clicked(self):
        """最近30天按钮点击"""
        today = QDate.currentDate()
        month_ago = today.addDays(-30)
        self.start_date_edit.setDate(month_ago)
        self.end_date_edit.setDate(today)
        self.on_apply_date_range()

    def on_export_data(self):
        """导出数据"""
        try:
            from PyQt6.QtWidgets import QFileDialog
            import pandas as pd

            # 选择保存路径
            file_path, _ = QFileDialog.getSaveFileName(
                self, "导出统计数据", "statistics_export.xlsx",
                "Excel文件 (*.xlsx);;CSV文件 (*.csv);;所有文件 (*.*)"
            )

            if not file_path:
                return

            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("导出统计数据")

            def export_task(progress_callback):
                progress_callback("正在准备数据...")

                # 创建Excel写入器
                if file_path.endswith('.xlsx'):
                    writer = pd.ExcelWriter(file_path, engine='openpyxl')
                else:
                    # 如果不是Excel文件，默认导出为CSV
                    if not file_path.endswith('.csv'):
                        file_path_with_ext = file_path + '.csv'
                    else:
                        file_path_with_ext = file_path

                # 1. 导出账户数据
                progress_callback("导出账户数据...")
                accounts = self.db.get_accounts()
                account_data = []
                for account in accounts:
                    position = self.db.get_position(account.account_id)
                    account_data.append({
                        '账户ID': account.account_id,
                        '股票代码': account.stock_code,
                        '股票名称': account.stock_name,
                        '初始资金': account.initial_balance,
                        '当前余额': account.balance,
                        '总盈亏': account.total_profit_loss,
                        '交易次数': account.total_trades,
                        '盈利次数': account.win_trades,
                        '胜率': (account.win_trades / account.total_trades * 100) if account.total_trades > 0 else 0,
                        '账户状态': account.status,
                        '创建时间': account.created_date,
                        '最后交易时间': account.last_trade_date,
                        '持仓数量': position.quantity if position else 0,
                        '持仓市值': position.market_value if position else 0,
                        '持仓盈亏': position.profit_loss if position else 0
                    })

                df_accounts = pd.DataFrame(account_data)

                # 2. 导出交易数据
                progress_callback("导出交易数据...")
                trades = self.get_trades_in_date_range()
                trade_data = []
                for trade in trades:
                    account = self.db.get_account_by_id(trade.account_id)
                    trade_data.append({
                        '交易时间': trade.trade_date,
                        '账户ID': trade.account_id,
                        '股票名称': account.stock_name if account else trade.account_id.split('_')[0],
                        '交易类型': trade.type,
                        '价格': trade.price,
                        '数量': trade.quantity,
                        '金额': trade.amount,
                        '手续费': trade.fee,
                        '印花税': trade.tax,
                        '持仓天数': trade.position_days,
                        '盈亏金额': trade.profit_loss,
                        '盈亏比例': trade.profit_loss_rate,
                        '买入价格': trade.buy_price,
                        '卖出价格': trade.sell_price
                    })

                df_trades = pd.DataFrame(trade_data)

                # 3. 导出统计摘要
                progress_callback("导出统计摘要...")
                summary_data = {
                    '统计项目': [
                        '统计开始日期', '统计结束日期', '总账户数', '运行中账户数',
                        '已暂停账户数', '已关闭账户数', '交易总次数', '盈利交易次数',
                        '亏损交易次数', '胜率', '总盈亏金额', '平均每笔盈亏',
                        '最大盈利', '最大亏损', '平均持仓天数'
                    ],
                    '数值': [
                        self.start_date.strftime('%Y-%m-%d'),
                        self.end_date.strftime('%Y-%m-%d'),
                        len(accounts),
                        sum(1 for a in accounts if a.status == 'running'),
                        sum(1 for a in accounts if a.status == 'paused'),
                        sum(1 for a in accounts if a.status == 'closed'),
                        len(trades),
                        sum(1 for t in trades if t.profit_loss > 0),
                        sum(1 for t in trades if t.profit_loss < 0),
                        f"{(sum(1 for t in trades if t.profit_loss > 0) / len(trades) * 100) if len(trades) > 0 else 0:.2f}%",
                        sum(t.profit_loss for t in trades),
                        f"{(sum(t.profit_loss for t in trades) / len(trades)) if len(trades) > 0 else 0:.2f}",
                        max((t.profit_loss for t in trades), default=0),
                        min((t.profit_loss for t in trades), default=0),
                        f"{(sum(t.position_days for t in trades) / len(trades)) if len(trades) > 0 else 0:.1f}"
                    ]
                }

                df_summary = pd.DataFrame(summary_data)

                # 保存数据
                progress_callback("保存数据到文件...")
                if file_path.endswith('.xlsx'):
                    df_accounts.to_excel(writer, sheet_name='账户数据', index=False)
                    df_trades.to_excel(writer, sheet_name='交易数据', index=False)
                    df_summary.to_excel(writer, sheet_name='统计摘要', index=False)
                    writer.close()
                else:
                    # 保存为CSV
                    df_accounts.to_csv(file_path_with_ext.replace('.csv', '_accounts.csv'), index=False,
                                       encoding='utf-8-sig')
                    df_trades.to_csv(file_path_with_ext.replace('.csv', '_trades.csv'), index=False,
                                     encoding='utf-8-sig')
                    df_summary.to_csv(file_path_with_ext.replace('.csv', '_summary.csv'), index=False,
                                      encoding='utf-8-sig')

                progress_callback(f"数据导出完成: {file_path}", "success")
                return file_path

            result = dialog.execute_task(export_task)

            if result:
                QMessageBox.information(self, "成功", f"统计数据已导出到 {result}")

        except Exception as e:
            self.logger.error(f"导出数据失败: {e}")
            QMessageBox.critical(self, "错误", f"导出数据失败: {str(e)}")

    def on_account_filter_changed(self, index: int):
        """账户筛选条件变化"""
        filter_text = self.account_filter_combo.currentText()
        self.load_account_data(filter_text)

    def on_account_selected(self, account_id: str):
        """账户选中"""
        self.current_account_id = account_id

        if account_id:
            # 更新交易明细
            self.load_trade_details(account_id)

            # 更新详细统计
            self.update_detail_stats(account_id)

            # 刷新图表
            self.refresh_chart_data()
        else:
            # 清空数据
            self.clear_trade_details()
            self.clear_detail_stats()

    def load_trade_details(self, account_id: str):
        """加载交易明细"""
        try:
            # 获取时间范围内的交易
            trades = self.get_trades_in_date_range(account_id)

            # 更新交易明细表格
            self.detail_trade_table.setRowCount(0)
            self.detail_trade_table.setRowCount(len(trades))

            for row, trade in enumerate(trades):
                # 获取账户信息
                account = self.db.get_account_by_id(trade.account_id)
                stock_name = account.stock_name if account else ""

                # 日期
                date_item = QTableWidgetItem(trade.trade_date.strftime("%Y-%m-%d %H:%M"))
                self.detail_trade_table.setItem(row, 0, date_item)

                # 账户ID
                account_item = QTableWidgetItem(trade.account_id)
                self.detail_trade_table.setItem(row, 1, account_item)

                # 类型
                type_text = "买入" if trade.type == 'buy' else "卖出"
                type_item = QTableWidgetItem(type_text)
                if trade.type == 'buy':
                    type_item.setForeground(QBrush(QColor("#ff4444")))
                else:
                    type_item.setForeground(QBrush(QColor("#44aa44")))
                self.detail_trade_table.setItem(row, 2, type_item)

                # 股票
                stock_item = QTableWidgetItem(stock_name)
                self.detail_trade_table.setItem(row, 3, stock_item)

                # 价格
                price_item = QTableWidgetItem(f"{trade.price:.2f}")
                price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 4, price_item)

                # 数量
                quantity_item = QTableWidgetItem(str(trade.quantity))
                quantity_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 5, quantity_item)

                # 金额
                amount_item = QTableWidgetItem(f"{trade.amount:.2f}")
                amount_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 6, amount_item)

                # 手续费
                fee_item = QTableWidgetItem(f"{trade.fee:.2f}")
                fee_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 7, fee_item)

                # 印花税
                tax_item = QTableWidgetItem(f"{trade.tax:.2f}")
                tax_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 8, tax_item)

                # 盈亏
                profit_loss_text = f"{trade.profit_loss:.2f}"
                profit_loss_item = QTableWidgetItem(profit_loss_text)
                profit_loss_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if trade.profit_loss > 0:
                    profit_loss_item.setForeground(QBrush(QColor("#ff4444")))
                elif trade.profit_loss < 0:
                    profit_loss_item.setForeground(QBrush(QColor("#44aa44")))

                self.detail_trade_table.setItem(row, 9, profit_loss_item)

                # 持仓天数
                days_item = QTableWidgetItem(str(trade.position_days))
                days_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.detail_trade_table.setItem(row, 10, days_item)

                # 买入价格（对于卖出交易）
                if trade.type == 'sell':
                    buy_price_item = QTableWidgetItem(f"{trade.buy_price:.2f}")
                    buy_price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    if row < self.detail_trade_table.columnCount():
                        self.detail_trade_table.setItem(row, 11, buy_price_item)

                # 卖出价格（对于买入交易）
                if trade.type == 'buy':
                    sell_price_item = QTableWidgetItem("0.00")
                    sell_price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    if row < self.detail_trade_table.columnCount():
                        self.detail_trade_table.setItem(row, 12, sell_price_item)

        except Exception as e:
            self.logger.error(f"加载交易明细失败: {e}")

    def clear_trade_details(self):
        """清空交易明细"""
        self.detail_trade_table.setRowCount(0)

    def update_detail_stats(self, account_id: str):
        """更新详细统计"""
        try:
            # 获取账户信息
            account = self.db.get_account_by_id(account_id)
            if not account:
                return

            # 获取时间范围内的交易
            trades = self.get_trades_in_date_range(account_id)

            if not trades:
                # 如果没有交易，显示默认值
                self.clear_detail_stats()
                return

            # 计算交易统计
            total_trades = len(trades)
            win_trades = sum(1 for t in trades if t.profit_loss > 0)
            loss_trades = sum(1 for t in trades if t.profit_loss < 0)
            win_rate = (win_trades / total_trades * 100) if total_trades > 0 else 0

            # 计算盈利亏损统计
            profit_trades = [t for t in trades if t.profit_loss > 0]
            loss_trades_list = [t for t in trades if t.profit_loss < 0]

            avg_profit = sum(t.profit_loss for t in profit_trades) / len(profit_trades) if profit_trades else 0
            avg_loss = sum(t.profit_loss for t in loss_trades_list) / len(loss_trades_list) if loss_trades_list else 0
            max_profit = max((t.profit_loss for t in profit_trades), default=0)
            max_loss = min((t.profit_loss for t in loss_trades_list), default=0)

            total_profit_loss = sum(t.profit_loss for t in trades)
            total_profit_loss_rate = (
                        total_profit_loss / account.initial_balance * 100) if account.initial_balance > 0 else 0

            # 更新交易统计标签
            self.total_trades_label.setText(str(total_trades))
            self.win_trades_label.setText(str(win_trades))
            self.loss_trades_label.setText(str(loss_trades))
            self.win_rate_label.setText(f"{win_rate:.2f}%")
            self.avg_profit_label.setText(format_currency(avg_profit))
            self.avg_loss_label.setText(format_currency(avg_loss))
            self.max_profit_label.setText(format_currency(max_profit))
            self.max_loss_label.setText(format_currency(max_loss))
            self.total_profit_loss_label.setText(format_currency(total_profit_loss))
            self.total_profit_loss_rate_label.setText(f"{total_profit_loss_rate:.2f}%")

            # 计算持仓统计
            position = self.db.get_position(account_id)
            all_positions = []
            for acc in self.db.get_accounts():
                pos = self.db.get_position(acc.account_id)
                if pos and pos.quantity > 0:
                    all_positions.append(pos)

            if all_positions:
                avg_position_days = sum(p.position_days for p in all_positions) / len(all_positions)
                max_position_days = max(p.position_days for p in all_positions)
                min_position_days = min(p.position_days for p in all_positions)
                avg_market_value = sum(p.market_value for p in all_positions) / len(all_positions)
                max_market_value = max(p.market_value for p in all_positions)
            else:
                avg_position_days = 0
                max_position_days = 0
                min_position_days = 0
                avg_market_value = 0
                max_market_value = 0

            # 更新持仓统计标签
            self.position_accounts_label.setText(str(len(all_positions)))
            self.avg_position_days_label.setText(f"{avg_position_days:.1f} 天")
            self.max_position_days_label.setText(f"{max_position_days} 天")
            self.min_position_days_label.setText(f"{min_position_days} 天")
            self.avg_market_value_label.setText(format_currency(avg_market_value))
            self.max_market_value_label.setText(format_currency(max_market_value))

            # 计算账户统计
            accounts = self.db.get_accounts()
            total_accounts = len(accounts)
            running_accounts = sum(1 for a in accounts if a.status == 'running')
            paused_accounts = sum(1 for a in accounts if a.status == 'paused')
            closed_accounts = sum(1 for a in accounts if a.status == 'closed')

            avg_account_balance = sum(a.balance for a in accounts) / total_accounts if total_accounts > 0 else 0
            total_account_balance = sum(a.balance for a in accounts)

            # 更新账户统计标签
            self.total_accounts_label.setText(str(total_accounts))
            self.running_accounts_label.setText(str(running_accounts))
            self.paused_accounts_label.setText(str(paused_accounts))
            self.closed_accounts_label.setText(str(closed_accounts))
            self.avg_account_balance_label.setText(format_currency(avg_account_balance))
            self.total_account_balance_label.setText(format_currency(total_account_balance))

        except Exception as e:
            self.logger.error(f"更新详细统计失败: {e}")

    def clear_detail_stats(self):
        """清空详细统计"""
        # 交易统计
        self.total_trades_label.setText("0")
        self.win_trades_label.setText("0")
        self.loss_trades_label.setText("0")
        self.win_rate_label.setText("0.00%")
        self.avg_profit_label.setText("0.00")
        self.avg_loss_label.setText("0.00")
        self.max_profit_label.setText("0.00")
        self.max_loss_label.setText("0.00")
        self.total_profit_loss_label.setText("0.00")
        self.total_profit_loss_rate_label.setText("0.00%")

        # 持仓统计
        self.position_accounts_label.setText("0")
        self.avg_position_days_label.setText("0.0 天")
        self.max_position_days_label.setText("0 天")
        self.min_position_days_label.setText("0 天")
        self.avg_market_value_label.setText("0.00")
        self.max_market_value_label.setText("0.00")

        # 账户统计
        self.total_accounts_label.setText("0")
        self.running_accounts_label.setText("0")
        self.paused_accounts_label.setText("0")
        self.closed_accounts_label.setText("0")
        self.avg_account_balance_label.setText("0.00")
        self.total_account_balance_label.setText("0.00")

    def on_refresh_chart(self):
        """刷新图表"""
        self.refresh_chart_data()

    def on_chart_type_changed(self, index: int):
        """图表类型变化"""
        self.refresh_chart_data()

    def refresh_chart_data(self):
        """刷新图表数据"""
        try:
            # 清空图表
            self.figure.clear()

            # 获取图表类型
            chart_type = self.chart_type_combo.currentText()

            if chart_type == "账户余额走势":
                self.plot_account_balance_chart()
            elif chart_type == "盈亏分布图":
                self.plot_profit_distribution_chart()
            elif chart_type == "交易次数统计":
                self.plot_trade_count_chart()
            elif chart_type == "胜率变化趋势":
                self.plot_win_rate_chart()
            elif chart_type == "持仓天数分布":
                self.plot_position_days_chart()

            # 调整布局并绘制
            self.figure.tight_layout()
            self.canvas.draw()

        except Exception as e:
            self.logger.error(f"刷新图表失败: {e}")
            # 显示错误信息
            ax = self.figure.add_subplot(111)
            ax.text(0.5, 0.5, f"图表生成失败: {str(e)}",
                    ha='center', va='center', transform=ax.transAxes,
                    fontsize=12, color='red')
            self.figure.tight_layout()
            self.canvas.draw()

    def plot_account_balance_chart(self):
        """绘制账户余额走势图"""
        try:
            ax = self.figure.add_subplot(111)

            if self.current_account_id:
                # 单个账户的余额走势
                account = self.db.get_account_by_id(self.current_account_id)
                if not account:
                    ax.text(0.5, 0.5, "账户不存在",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                # 获取账户的交易记录
                trades = self.get_trades_in_date_range(self.current_account_id)
                if not trades:
                    ax.text(0.5, 0.5, "没有交易记录",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                # 按时间排序
                trades.sort(key=lambda x: x.trade_date)

                # 计算余额变化
                dates = []
                balances = []
                current_balance = account.initial_balance

                for trade in trades:
                    dates.append(trade.trade_date)
                    if trade.type == 'buy':
                        current_balance -= trade.amount + trade.fee
                    else:  # sell
                        current_balance += trade.amount - trade.fee - trade.tax
                    balances.append(current_balance)

                # 绘制折线图
                ax.plot(dates, balances, 'b-', linewidth=2, marker='o', markersize=4)
                ax.set_xlabel('日期')
                ax.set_ylabel('账户余额 (元)')
                ax.set_title(f'账户余额走势 - {account.account_id}')
                ax.grid(True, alpha=0.3)

                # 设置x轴日期格式
                self.figure.autofmt_xdate()

            else:
                # 所有账户的初始余额和当前余额对比
                accounts = self.db.get_accounts()
                if not accounts:
                    ax.text(0.5, 0.5, "没有账户数据",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                account_ids = [acc.account_id for acc in accounts]
                initial_balances = [acc.initial_balance for acc in accounts]
                current_balances = [acc.balance for acc in accounts]

                x = range(len(account_ids))
                width = 0.35

                ax.bar([i - width / 2 for i in x], initial_balances, width, label='初始余额', color='lightblue')
                ax.bar([i + width / 2 for i in x], current_balances, width, label='当前余额', color='lightgreen')

                ax.set_xlabel('账户')
                ax.set_ylabel('余额 (元)')
                ax.set_title('账户余额对比')
                ax.set_xticks(x)
                ax.set_xticklabels([aid[:8] + '...' for aid in account_ids], rotation=45, ha='right')
                ax.legend()
                ax.grid(True, alpha=0.3)

        except Exception as e:
            self.logger.error(f"绘制账户余额走势图失败: {e}")
            raise

    def plot_profit_distribution_chart(self):
        """绘制盈亏分布图"""
        try:
            ax = self.figure.add_subplot(111)

            if self.current_account_id:
                # 单个账户的盈亏分布
                trades = self.get_trades_in_date_range(self.current_account_id)
                if not trades:
                    ax.text(0.5, 0.5, "没有交易记录",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                profits = [t.profit_loss for t in trades if t.type == 'sell']

                if not profits:
                    ax.text(0.5, 0.5, "没有卖出交易",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                # 绘制直方图
                ax.hist(profits, bins=20, edgecolor='black', alpha=0.7)
                ax.set_xlabel('盈亏金额 (元)')
                ax.set_ylabel('频次')
                ax.set_title('盈亏分布直方图')
                ax.grid(True, alpha=0.3)

                # 添加统计信息
                mean_profit = np.mean(profits)
                median_profit = np.median(profits)
                ax.axvline(mean_profit, color='red', linestyle='--', linewidth=2, label=f'均值: {mean_profit:.2f}')
                ax.axvline(median_profit, color='green', linestyle='--', linewidth=2,
                           label=f'中位数: {median_profit:.2f}')
                ax.legend()

            else:
                # 所有账户的总盈亏分布
                accounts = self.db.get_accounts()
                if not accounts:
                    ax.text(0.5, 0.5, "没有账户数据",
                            ha='center', va='center', transform=ax.transAxes)
                    return

                total_profits = []
                account_names = []

                for account in accounts:
                    trades = self.get_trades_in_date_range(account.account_id)
                    total_profit = sum(t.profit_loss for t in trades if t.type == 'sell')
                    total_profits.append(total_profit)
                    account_names.append(account.stock_name[:10])

                # 绘制条形图
                colors = ['green' if p >= 0 else 'red' for p in total_profits]
                bars = ax.bar(account_names, total_profits, color=colors, edgecolor='black')

                ax.set_xlabel('账户')
                ax.set_ylabel('总盈亏 (元)')
                ax.set_title('账户总盈亏分布')
                ax.set_xticklabels(account_names, rotation=45, ha='right')
                ax.grid(True, alpha=0.3, axis='y')

                # 添加数值标签
                for bar in bars:
                    height = bar.get_height()
                    if height >= 0:
                        ax.text(bar.get_x() + bar.get_width() / 2., height + 0.01,
                                f'{height:.0f}', ha='center', va='bottom', fontsize=8)
                    else:
                        ax.text(bar.get_x() + bar.get_width() / 2., height - 0.01,
                                f'{height:.0f}', ha='center', va='top', fontsize=8)

        except Exception as e:
            self.logger.error(f"绘制盈亏分布图失败: {e}")
            raise

    def plot_trade_count_chart(self):
        """绘制交易次数统计图"""
        try:
            ax = self.figure.add_subplot(111)

            # 获取所有交易
            trades = self.get_trades_in_date_range(self.current_account_id)
            if not trades:
                ax.text(0.5, 0.5, "没有交易记录",
                        ha='center', va='center', transform=ax.transAxes)
                return

            # 按日期统计交易次数
            trade_dates = {}
            for trade in trades:
                trade_date = trade.trade_date.date() if isinstance(trade.trade_date, datetime) else trade.trade_date
                date_str = trade_date.strftime('%Y-%m-%d')
                if date_str not in trade_dates:
                    trade_dates[date_str] = {'buy': 0, 'sell': 0, 'total': 0}

                trade_dates[date_str][trade.type] += 1
                trade_dates[date_str]['total'] += 1

            # 按日期排序
            dates = sorted(trade_dates.keys())
            buy_counts = [trade_dates[d]['buy'] for d in dates]
            sell_counts = [trade_dates[d]['sell'] for d in dates]
            total_counts = [trade_dates[d]['total'] for d in dates]

            x = range(len(dates))

            # 绘制堆叠条形图
            ax.bar(x, buy_counts, label='买入', color='lightcoral')
            ax.bar(x, sell_counts, bottom=buy_counts, label='卖出', color='lightgreen')

            ax.set_xlabel('日期')
            ax.set_ylabel('交易次数')
            ax.set_title('每日交易次数统计')
            ax.set_xticks(x)
            ax.set_xticklabels(dates, rotation=45, ha='right')
            ax.legend()
            ax.grid(True, alpha=0.3, axis='y')

            # 添加总数标签
            for i, total in enumerate(total_counts):
                ax.text(i, total + 0.1, str(total), ha='center', va='bottom', fontsize=8)

        except Exception as e:
            self.logger.error(f"绘制交易次数统计图失败: {e}")
            raise

    def plot_win_rate_chart(self):
        """绘制胜率变化趋势图"""
        try:
            ax = self.figure.add_subplot(111)

            if not self.current_account_id:
                ax.text(0.5, 0.5, "请先选择一个账户",
                        ha='center', va='center', transform=ax.transAxes)
                return

            # 获取账户的交易记录
            trades = self.get_trades_in_date_range(self.current_account_id)
            if not trades:
                ax.text(0.5, 0.5, "没有交易记录",
                        ha='center', va='center', transform=ax.transAxes)
                return

            # 只考虑卖出交易
            sell_trades = [t for t in trades if t.type == 'sell']
            if not sell_trades:
                ax.text(0.5, 0.5, "没有卖出交易",
                        ha='center', va='center', transform=ax.transAxes)
                return

            # 按时间排序
            sell_trades.sort(key=lambda x: x.trade_date)

            # 计算累计胜率
            dates = []
            win_rates = []
            win_count = 0
            total_count = 0

            for trade in sell_trades:
                trade_date = trade.trade_date.date() if isinstance(trade.trade_date, datetime) else trade.trade_date
                dates.append(trade_date)

                total_count += 1
                if trade.profit_loss > 0:
                    win_count += 1

                win_rate = (win_count / total_count * 100) if total_count > 0 else 0
                win_rates.append(win_rate)

            # 绘制折线图
            ax.plot(dates, win_rates, 'b-', linewidth=2, marker='o', markersize=4)
            ax.set_xlabel('日期')
            ax.set_ylabel('胜率 (%)')
            ax.set_title('胜率变化趋势')
            ax.grid(True, alpha=0.3)

            # 设置y轴范围
            ax.set_ylim([0, 100])

            # 设置x轴日期格式
            self.figure.autofmt_xdate()

            # 添加最终胜率标签
            final_win_rate = win_rates[-1] if win_rates else 0
            ax.text(0.02, 0.98, f'最终胜率: {final_win_rate:.1f}%',
                    transform=ax.transAxes, fontsize=10,
                    verticalalignment='top',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        except Exception as e:
            self.logger.error(f"绘制胜率变化趋势图失败: {e}")
            raise

    def plot_position_days_chart(self):
        """绘制持仓天数分布图"""
        try:
            ax = self.figure.add_subplot(111)

            # 获取所有持仓记录
            positions = []
            for account in self.db.get_accounts():
                position = self.db.get_position(account.account_id)
                if position and position.quantity > 0 and position.position_days > 0:
                    positions.append(position)

            if not positions:
                ax.text(0.5, 0.5, "没有持仓记录",
                        ha='center', va='center', transform=ax.transAxes)
                return

            # 提取持仓天数
            position_days = [p.position_days for p in positions]

            # 绘制直方图
            ax.hist(position_days, bins=20, edgecolor='black', alpha=0.7)
            ax.set_xlabel('持仓天数')
            ax.set_ylabel('频次')
            ax.set_title('持仓天数分布')
            ax.grid(True, alpha=0.3)

            # 添加统计信息
            mean_days = np.mean(position_days)
            median_days = np.median(position_days)
            ax.axvline(mean_days, color='red', linestyle='--', linewidth=2, label=f'均值: {mean_days:.1f}天')
            ax.axvline(median_days, color='green', linestyle='--', linewidth=2, label=f'中位数: {median_days:.1f}天')
            ax.legend()

        except Exception as e:
            self.logger.error(f"绘制持仓天数分布图失败: {e}")
            raise

    def refresh_data(self):
        """刷新数据（供外部调用）"""
        try:
            # 重新加载账户数据
            filter_text = self.account_filter_combo.currentText()
            self.load_account_data(filter_text)

            # 更新时间范围
            self.update_time_range()

            # 更新总统计信息
            self.update_total_stats()

            # 重新加载选中的账户详情
            if self.current_account_id:
                self.on_account_selected(self.current_account_id)

            # 刷新图表
            self.refresh_chart_data()

            self.logger.info("账户统计页面数据已刷新")

        except Exception as e:
            self.logger.error(f"刷新数据失败: {e}")
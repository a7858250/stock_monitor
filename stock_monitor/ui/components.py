# -*- coding: utf-8 -*-
"""
通用组件模块
包含各种可重用的UI组件
"""

from typing import List, Dict, Optional, Any, Callable
from datetime import datetime, date
import pandas as pd

from PyQt6.QtWidgets import (
    QWidget, QTableWidget, QTableWidgetItem, QHeaderView,
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QLineEdit, QDateEdit, QSpinBox, QDoubleSpinBox, QCheckBox,
    QGroupBox, QFrame, QScrollArea, QTextEdit, QMessageBox,
    QDialog, QDialogButtonBox, QFormLayout, QGridLayout,
    QTabWidget, QSplitter, QToolBar, QToolButton, QMenu,
    QApplication, QStyle
)
from PyQt6.QtCore import (
    Qt, QDate, QTimer, QSize, pyqtSignal, QEvent,
    QSortFilterProxyModel, QAbstractTableModel, QModelIndex
)
from PyQt6.QtGui import (
    QFont, QColor, QBrush, QPalette, QAction, QCursor,
    QPainter, QPen, QIcon, QPixmap
)
import mplfinance as mpf
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure

from core.database import Database
from core.config import Config
from core.logger import get_logger
from utils.helpers import format_number, format_currency, format_date


class StockTableWidget(QTableWidget):
    """股票表格组件"""

    # 信号定义
    selection_changed = pyqtSignal(list)  # 选中的股票代码列表
    item_double_clicked = pyqtSignal(str)  # 股票代码
    context_menu_requested = pyqtSignal(list, QPoint)  # 选中的股票代码列表, 鼠标位置

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.logger = get_logger()
        self.db = Database()
        self.config = Config()

        self._init_table()
        self._setup_connections()

        # 数据缓存
        self.stock_data = []
        self.filtered_stock_data = []

    def _init_table(self):
        """初始化表格"""
        # 设置列
        columns = [
            ("代码", 80),
            ("名称", 100),
            ("最新价", 80),
            ("涨跌幅", 80),
            ("日线状态", 100),
            ("周线状态", 100),
            ("日K线数", 80),
            ("周K线数", 80),
            ("持仓", 60),
            ("状态", 80),
            ("最后更新", 120)
        ]

        self.setColumnCount(len(columns))
        for i, (name, width) in enumerate(columns):
            self.setHorizontalHeaderItem(i, QTableWidgetItem(name))
            self.setColumnWidth(i, width)

        # 表格设置
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.ExtendedSelection)
        self.setSortingEnabled(True)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        # 设置样式
        self.setStyleSheet("""
            QTableWidget {
                gridline-color: #cccccc;
                selection-background-color: #e6f3ff;
                selection-color: #000000;
            }
            QTableWidget::item {
                padding: 5px;
            }
            QTableWidget::item:selected {
                background-color: #e6f3ff;
            }
            QHeaderView::section {
                background-color: #f0f0f0;
                padding: 5px;
                border: 1px solid #cccccc;
                font-weight: bold;
            }
        """)

        # 设置行高
        self.verticalHeader().setDefaultSectionSize(30)
        self.verticalHeader().setVisible(False)

    def _setup_connections(self):
        """设置信号连接"""
        self.itemSelectionChanged.connect(self._on_selection_changed)
        self.itemDoubleClicked.connect(self._on_item_double_clicked)

    def load_stock_data(self, filter_status: str = None):
        """加载股票数据"""
        try:
            # 清空表格
            self.setRowCount(0)

            # 获取股票数据
            stocks = self.db.get_stocks(status=filter_status)
            self.stock_data = []

            for stock in stocks:
                # 获取K线数据统计
                daily_kline = self.db.get_kline_data(stock.code, interval='day', limit=1)
                weekly_kline = self.db.get_kline_data(stock.code, interval='week', limit=1)

                # 获取持仓信息
                account_id = f"{stock.code}_ZH"
                position = self.db.get_position(account_id)
                has_position = position is not None and position.quantity > 0

                # 获取最新价格和信号
                latest_price = 0
                daily_signal = "无信号"
                weekly_signal = "无信号"

                if daily_kline:
                    latest_price = daily_kline[0].close if daily_kline else 0
                    daily_signal = self._get_signal_display(daily_kline[0].signal)

                if weekly_kline:
                    weekly_signal = self._get_signal_display(weekly_kline[0].signal)

                # 计算涨跌幅（如果有前一天数据）
                change_percent = 0
                if len(daily_kline) > 1:
                    prev_close = daily_kline[1].close
                    if prev_close > 0:
                        change_percent = ((latest_price - prev_close) / prev_close) * 100

                stock_info = {
                    'code': stock.code,
                    'name': stock.name,
                    'price': latest_price,
                    'change_percent': change_percent,
                    'daily_signal': daily_signal,
                    'weekly_signal': weekly_signal,
                    'daily_count': len(daily_kline),
                    'weekly_count': len(weekly_kline),
                    'has_position': has_position,
                    'status': stock.status,
                    'last_update': stock.last_update
                }

                self.stock_data.append(stock_info)

            # 显示数据
            self._display_stock_data()
            self.filtered_stock_data = self.stock_data.copy()

            self.logger.info(f"加载了 {len(self.stock_data)} 只股票数据")

        except Exception as e:
            self.logger.error(f"加载股票数据失败: {e}")
            QMessageBox.critical(self, "错误", f"加载股票数据失败: {str(e)}")

    def _display_stock_data(self):
        """显示股票数据"""
        self.setRowCount(len(self.stock_data))

        for row, stock in enumerate(self.stock_data):
            # 代码
            code_item = QTableWidgetItem(stock['code'])
            code_item.setData(Qt.ItemDataRole.UserRole, stock['code'])
            self.setItem(row, 0, code_item)

            # 名称
            name_item = QTableWidgetItem(stock['name'])
            self.setItem(row, 1, name_item)

            # 最新价
            price_item = QTableWidgetItem(f"{stock['price']:.2f}")
            price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.setItem(row, 2, price_item)

            # 涨跌幅
            change_text = f"{stock['change_percent']:+.2f}%"
            change_item = QTableWidgetItem(change_text)
            change_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # 设置颜色
            if stock['change_percent'] > 0:
                change_item.setForeground(QBrush(QColor("#ff4444")))  # 红色
            elif stock['change_percent'] < 0:
                change_item.setForeground(QBrush(QColor("#44aa44")))  # 绿色

            self.setItem(row, 3, change_item)

            # 日线状态
            daily_item = QTableWidgetItem(stock['daily_signal'])
            self._set_signal_color(daily_item, stock['daily_signal'])
            self.setItem(row, 4, daily_item)

            # 周线状态
            weekly_item = QTableWidgetItem(stock['weekly_signal'])
            self._set_signal_color(weekly_item, stock['weekly_signal'])
            self.setItem(row, 5, weekly_item)

            # 日K线数
            daily_count_item = QTableWidgetItem(str(stock['daily_count']))
            daily_count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.setItem(row, 6, daily_count_item)

            # 周K线数
            weekly_count_item = QTableWidgetItem(str(stock['weekly_count']))
            weekly_count_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.setItem(row, 7, weekly_count_item)

            # 持仓
            position_text = "是" if stock['has_position'] else "否"
            position_item = QTableWidgetItem(position_text)
            if stock['has_position']:
                position_item.setForeground(QBrush(QColor("#4444ff")))  # 蓝色
            self.setItem(row, 8, position_item)

            # 状态
            status_item = QTableWidgetItem(stock['status'])
            self.setItem(row, 9, status_item)

            # 最后更新
            update_text = ""
            if stock['last_update']:
                update_text = stock['last_update'].strftime("%Y-%m-%d %H:%M")
            update_item = QTableWidgetItem(update_text)
            self.setItem(row, 10, update_item)

    def _get_signal_display(self, signal: str) -> str:
        """获取信号显示文本"""
        signal_map = {
            'golden_cross': '金叉',
            'death_cross': '死叉',
            'none': '无信号'
        }
        return signal_map.get(signal, '未知')

    def _set_signal_color(self, item: QTableWidgetItem, signal: str):
        """设置信号颜色"""
        if signal == '金叉':
            item.setForeground(QBrush(QColor("#ff4444")))  # 红色
        elif signal == '死叉':
            item.setForeground(QBrush(QColor("#44aa44")))  # 绿色
        else:
            item.setForeground(QBrush(QColor("#666666")))  # 灰色

    def filter_stocks(self, filter_type: str, filter_value: str = None):
        """筛选股票"""
        try:
            if not self.stock_data:
                return

            if filter_type == "all":
                self.filtered_stock_data = self.stock_data.copy()
            elif filter_type == "has_position":
                self.filtered_stock_data = [
                    s for s in self.stock_data if s['has_position']
                ]
            elif filter_type == "has_signal":
                self.filtered_stock_data = [
                    s for s in self.stock_data
                    if s['daily_signal'] != '无信号' or s['weekly_signal'] != '无信号'
                ]
            elif filter_type == "golden_cross":
                self.filtered_stock_data = [
                    s for s in self.stock_data
                    if s['daily_signal'] == '金叉' or s['weekly_signal'] == '金叉'
                ]
            elif filter_type == "death_cross":
                self.filtered_stock_data = [
                    s for s in self.stock_data
                    if s['daily_signal'] == '死叉' or s['weekly_signal'] == '死叉'
                ]
            elif filter_type == "code":
                if filter_value:
                    self.filtered_stock_data = [
                        s for s in self.stock_data
                        if filter_value in s['code']
                    ]
                else:
                    self.filtered_stock_data = self.stock_data.copy()
            elif filter_type == "name":
                if filter_value:
                    self.filtered_stock_data = [
                        s for s in self.stock_data
                        if filter_value.lower() in s['name'].lower()
                    ]
                else:
                    self.filtered_stock_data = self.stock_data.copy()
            else:
                self.filtered_stock_data = self.stock_data.copy()

            # 更新显示
            self._display_filtered_data()

        except Exception as e:
            self.logger.error(f"筛选股票失败: {e}")

    def _display_filtered_data(self):
        """显示筛选后的数据"""
        self.setRowCount(len(self.filtered_stock_data))

        for row, stock in enumerate(self.filtered_stock_data):
            # 更新表格行（复用_display_stock_data的逻辑）
            # 这里简化处理，实际应该重用显示逻辑
            self._update_table_row(row, stock)

    def _update_table_row(self, row: int, stock: Dict):
        """更新表格行"""
        # 代码
        if not self.item(row, 0):
            self.setItem(row, 0, QTableWidgetItem(stock['code']))
        else:
            self.item(row, 0).setText(stock['code'])

        # 名称
        if not self.item(row, 1):
            self.setItem(row, 1, QTableWidgetItem(stock['name']))
        else:
            self.item(row, 1).setText(stock['name'])

        # 其他列类似...
        # 这里简化处理，实际应该更新所有列

    def get_selected_stocks(self) -> List[str]:
        """获取选中的股票代码"""
        selected_items = self.selectedItems()
        selected_rows = set()

        for item in selected_items:
            selected_rows.add(item.row())

        stocks = []
        for row in selected_rows:
            item = self.item(row, 0)
            if item:
                stocks.append(item.text())

        return stocks

    def _on_selection_changed(self):
        """选中项变化"""
        selected_stocks = self.get_selected_stocks()
        self.selection_changed.emit(selected_stocks)

    def _on_item_double_clicked(self, item):
        """双击项"""
        row = item.row()
        code_item = self.item(row, 0)
        if code_item:
            self.item_double_clicked.emit(code_item.text())

    def contextMenuEvent(self, event):
        """上下文菜单事件"""
        selected_stocks = self.get_selected_stocks()
        if selected_stocks:
            self.context_menu_requested.emit(selected_stocks, event.globalPos())

        event.accept()

    def refresh_table(self):
        """刷新表格"""
        self.load_stock_data()


class TradeTableWidget(QTableWidget):
    """交易表格组件"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.logger = get_logger()
        self.db = Database()

        self._init_table()

    def _init_table(self):
        """初始化表格"""
        columns = [
            ("日期", 120),
            ("账户ID", 100),
            ("类型", 60),
            ("股票", 80),
            ("价格", 80),
            ("数量", 80),
            ("金额", 100),
            ("手续费", 80),
            ("印花税", 80),
            ("盈亏", 100),
            ("持仓天数", 80)
        ]

        self.setColumnCount(len(columns))
        for i, (name, width) in enumerate(columns):
            self.setHorizontalHeaderItem(i, QTableWidgetItem(name))
            self.setColumnWidth(i, width)

        # 表格设置
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSortingEnabled(True)

        # 设置样式
        self.setStyleSheet("""
            QTableWidget {
                gridline-color: #cccccc;
            }
            QHeaderView::section {
                background-color: #f0f0f0;
                padding: 5px;
                border: 1px solid #cccccc;
                font-weight: bold;
            }
        """)

        self.verticalHeader().setVisible(False)

    def load_trade_data(self, account_id: str = None, limit: int = 100):
        """加载交易数据"""
        try:
            # 清空表格
            self.setRowCount(0)

            # 获取交易数据
            trades = self.db.get_trades(account_id, limit)

            self.setRowCount(len(trades))

            for row, trade in enumerate(trades):
                # 获取账户信息
                account = self.db.get_account_by_id(trade.account_id)
                stock_name = account.stock_name if account else ""

                # 日期
                date_item = QTableWidgetItem(trade.trade_date.strftime("%Y-%m-%d %H:%M"))
                self.setItem(row, 0, date_item)

                # 账户ID
                account_item = QTableWidgetItem(trade.account_id)
                self.setItem(row, 1, account_item)

                # 类型
                type_text = "买入" if trade.type == 'buy' else "卖出"
                type_item = QTableWidgetItem(type_text)
                if trade.type == 'buy':
                    type_item.setForeground(QBrush(QColor("#ff4444")))
                else:
                    type_item.setForeground(QBrush(QColor("#44aa44")))
                self.setItem(row, 2, type_item)

                # 股票
                stock_item = QTableWidgetItem(stock_name)
                self.setItem(row, 3, stock_item)

                # 价格
                price_item = QTableWidgetItem(f"{trade.price:.2f}")
                price_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 4, price_item)

                # 数量
                quantity_item = QTableWidgetItem(str(trade.quantity))
                quantity_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 5, quantity_item)

                # 金额
                amount_item = QTableWidgetItem(f"{trade.amount:.2f}")
                amount_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 6, amount_item)

                # 手续费
                fee_item = QTableWidgetItem(f"{trade.fee:.2f}")
                fee_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 7, fee_item)

                # 印花税
                tax_item = QTableWidgetItem(f"{trade.tax:.2f}")
                tax_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 8, tax_item)

                # 盈亏
                profit_loss_text = f"{trade.profit_loss:.2f}"
                profit_loss_item = QTableWidgetItem(profit_loss_text)
                profit_loss_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if trade.profit_loss > 0:
                    profit_loss_item.setForeground(QBrush(QColor("#ff4444")))
                elif trade.profit_loss < 0:
                    profit_loss_item.setForeground(QBrush(QColor("#44aa44")))

                self.setItem(row, 9, profit_loss_item)

                # 持仓天数
                days_item = QTableWidgetItem(str(trade.position_days))
                days_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 10, days_item)

            self.logger.info(f"加载了 {len(trades)} 条交易记录")

        except Exception as e:
            self.logger.error(f"加载交易数据失败: {e}")


class AccountTableWidget(QTableWidget):
    """账户表格组件"""

    selection_changed = pyqtSignal(str)  # 选中的账户ID

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.logger = get_logger()
        self.db = Database()

        self._init_table()
        self._setup_connections()

    def _init_table(self):
        """初始化表格"""
        columns = [
            ("账户ID", 120),
            ("股票代码", 80),
            ("股票名称", 100),
            ("持仓数量", 80),
            ("成本价", 80),
            ("当前价", 80),
            ("持仓市值", 100),
            ("盈亏金额", 100),
            ("盈亏比例", 80),
            ("持仓天数", 80),
            ("账户状态", 80),
            ("余额", 100)
        ]

        self.setColumnCount(len(columns))
        for i, (name, width) in enumerate(columns):
            self.setHorizontalHeaderItem(i, QTableWidgetItem(name))
            self.setColumnWidth(i, width)

        # 表格设置
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.setSortingEnabled(True)

        self.verticalHeader().setVisible(False)

    def _setup_connections(self):
        """设置信号连接"""
        self.itemSelectionChanged.connect(self._on_selection_changed)

    def load_account_data(self, status: str = None):
        """加载账户数据"""
        try:
            # 清空表格
            self.setRowCount(0)

            # 获取账户数据
            accounts = self.db.get_accounts(status)

            self.setRowCount(len(accounts))

            for row, account in enumerate(accounts):
                # 获取持仓信息
                position = self.db.get_position(account.account_id)

                # 账户ID
                account_item = QTableWidgetItem(account.account_id)
                account_item.setData(Qt.ItemDataRole.UserRole, account.account_id)
                self.setItem(row, 0, account_item)

                # 股票代码
                code_item = QTableWidgetItem(account.stock_code)
                self.setItem(row, 1, code_item)

                # 股票名称
                name_item = QTableWidgetItem(account.stock_name)
                self.setItem(row, 2, name_item)

                # 持仓数量
                quantity = position.quantity if position else 0
                quantity_item = QTableWidgetItem(str(quantity))
                quantity_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if quantity > 0:
                    quantity_item.setForeground(QBrush(QColor("#4444ff")))
                self.setItem(row, 3, quantity_item)

                # 成本价
                cost_price = position.cost_price if position else 0
                cost_item = QTableWidgetItem(f"{cost_price:.2f}")
                cost_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 4, cost_item)

                # 当前价
                current_price = position.current_price if position else 0
                current_item = QTableWidgetItem(f"{current_price:.2f}")
                current_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 5, current_item)

                # 持仓市值
                market_value = position.market_value if position else 0
                market_item = QTableWidgetItem(f"{market_value:.2f}")
                market_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 6, market_item)

                # 盈亏金额
                profit_loss = position.profit_loss if position else 0
                profit_item = QTableWidgetItem(f"{profit_loss:.2f}")
                profit_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if profit_loss > 0:
                    profit_item.setForeground(QBrush(QColor("#ff4444")))
                elif profit_loss < 0:
                    profit_item.setForeground(QBrush(QColor("#44aa44")))

                self.setItem(row, 7, profit_item)

                # 盈亏比例
                profit_rate = position.profit_loss_rate if position else 0
                rate_item = QTableWidgetItem(f"{profit_rate:.2f}%")
                rate_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if profit_rate > 0:
                    rate_item.setForeground(QBrush(QColor("#ff4444")))
                elif profit_rate < 0:
                    rate_item.setForeground(QBrush(QColor("#44aa44")))

                self.setItem(row, 8, rate_item)

                # 持仓天数
                position_days = position.position_days if position else 0
                days_item = QTableWidgetItem(str(position_days))
                days_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 9, days_item)

                # 账户状态
                status_map = {
                    'running': '运行中',
                    'paused': '已暂停',
                    'closed': '已关闭'
                }
                status_text = status_map.get(account.status, account.status)
                status_item = QTableWidgetItem(status_text)
                self.setItem(row, 10, status_item)

                # 余额
                balance_item = QTableWidgetItem(f"{account.balance:.2f}")
                balance_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.setItem(row, 11, balance_item)

            self.logger.info(f"加载了 {len(accounts)} 个账户数据")

        except Exception as e:
            self.logger.error(f"加载账户数据失败: {e}")

    def _on_selection_changed(self):
        """选中项变化"""
        selected_items = self.selectedItems()
        if selected_items:
            row = selected_items[0].row()
            account_item = self.item(row, 0)
            if account_item:
                account_id = account_item.data(Qt.ItemDataRole.UserRole)
                self.selection_changed.emit(account_id)

    def get_selected_account_id(self) -> Optional[str]:
        """获取选中的账户ID"""
        selected_items = self.selectedItems()
        if selected_items:
            row = selected_items[0].row()
            account_item = self.item(row, 0)
            if account_item:
                return account_item.data(Qt.ItemDataRole.UserRole)
        return None


class KLineChartWidget(QWidget):
    """K线图表组件"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.logger = get_logger()
        self.db = Database()
        self.config = Config()

        self.current_stock_code = None
        self.current_interval = 'day'

        self._init_ui()

    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        # 控制栏
        control_layout = QHBoxLayout()

        # 股票选择
        control_layout.addWidget(QLabel("股票代码:"))
        self.code_combo = QComboBox()
        self.code_combo.setFixedWidth(100)
        self.code_combo.currentTextChanged.connect(self.on_stock_changed)
        control_layout.addWidget(self.code_combo)

        # 周期选择
        control_layout.addWidget(QLabel("周期:"))
        self.interval_combo = QComboBox()
        self.interval_combo.addItems(["日线", "周线"])
        self.interval_combo.currentIndexChanged.connect(self.on_interval_changed)
        control_layout.addWidget(self.interval_combo)

        # 显示天数
        control_layout.addWidget(QLabel("显示天数:"))
        self.days_spin = QSpinBox()
        self.days_spin.setRange(10, 500)
        self.days_spin.setValue(self.config.get('kline_display_days', 100))
        self.days_spin.valueChanged.connect(self.on_days_changed)
        control_layout.addWidget(self.days_spin)

        control_layout.addStretch()

        # 刷新按钮
        self.refresh_button = QPushButton("刷新")
        self.refresh_button.clicked.connect(self.refresh_chart)
        control_layout.addWidget(self.refresh_button)

        layout.addLayout(control_layout)

        # 图表区域
        self.figure = Figure(figsize=(10, 6), dpi=100)
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)

        # 状态标签
        self.status_label = QLabel("准备就绪")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)

        # 加载股票列表
        self.load_stock_list()

    def load_stock_list(self):
        """加载股票列表"""
        try:
            stocks = self.db.get_stocks()
            self.code_combo.clear()

            for stock in stocks:
                self.code_combo.addItem(f"{stock.code} - {stock.name}", stock.code)

            if self.code_combo.count() > 0:
                self.code_combo.setCurrentIndex(0)

        except Exception as e:
            self.logger.error(f"加载股票列表失败: {e}")

    def on_stock_changed(self, text: str):
        """股票代码变化"""
        if text:
            code = self.code_combo.currentData()
            if code:
                self.current_stock_code = code
                self.refresh_chart()

    def on_interval_changed(self, index: int):
        """周期变化"""
        intervals = ['day', 'week']
        if 0 <= index < len(intervals):
            self.current_interval = intervals[index]
            self.refresh_chart()

    def on_days_changed(self, days: int):
        """显示天数变化"""
        self.refresh_chart()

    def refresh_chart(self):
        """刷新图表"""
        if not self.current_stock_code:
            self.status_label.setText("请选择股票")
            return

        try:
            # 清空图表
            self.figure.clear()

            # 获取K线数据
            days = self.days_spin.value()
            kline_data = self.db.get_kline_data(
                self.current_stock_code,
                self.current_interval,
                limit=days
            )

            if not kline_data:
                self.status_label.setText(f"{self.current_stock_code} 没有K线数据")
                return

            # 转换为DataFrame格式
            data = []
            for kline in kline_data:
                data.append({
                    'Date': kline.date,
                    'Open': kline.open,
                    'High': kline.high,
                    'Low': kline.low,
                    'Close': kline.close,
                    'Volume': kline.volume
                })

            df = pd.DataFrame(data)
            df.set_index('Date', inplace=True)

            # 创建子图
            ax1 = self.figure.add_subplot(2, 1, 1)
            ax2 = self.figure.add_subplot(2, 1, 2, sharex=ax1)

            # 绘制K线图
            mpf.plot(
                df,
                type='candle',
                style='yahoo',
                title=f"{self.current_stock_code} - {self.current_interval}线",
                ylabel='价格',
                volume=ax2,
                ax=ax1,
                volume_panel=1,
                panel_ratios=(4, 1),
                show_nontrading=False,
                datetime_format='%Y-%m-%d'
            )

            # 调整布局
            self.figure.tight_layout()

            # 更新画布
            self.canvas.draw()

            # 更新状态
            latest_date = kline_data[0].date
            self.status_label.setText(
                f"最新K线日期: {latest_date.strftime('%Y-%m-%d')} | "
                f"共 {len(kline_data)} 条数据"
            )

        except Exception as e:
            self.logger.error(f"刷新图表失败: {e}")
            self.status_label.setText(f"刷新失败: {str(e)}")

    def load_stock(self, stock_code: str):
        """加载指定股票"""
        index = self.code_combo.findData(stock_code)
        if index >= 0:
            self.code_combo.setCurrentIndex(index)


class StatusBarWidget(QWidget):
    """状态栏组件"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._init_ui()

        # 定时器
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_time)
        self.timer.start(1000)  # 每秒更新一次

    def _init_ui(self):
        """初始化界面"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(20)

        # 最近操作
        self.operation_label = QLabel("最近操作: 无")
        self.operation_label.setMinimumWidth(300)
        layout.addWidget(self.operation_label)

        layout.addStretch()

        # 数据更新时间
        self.update_label = QLabel("最后更新: --:--:--")
        layout.addWidget(self.update_label)

        # 当前时间
        self.time_label = QLabel("当前时间: --:--:--")
        layout.addWidget(self.time_label)

        # 系统状态
        self.status_label = QLabel("状态: 正常")
        layout.addWidget(self.status_label)

        # 设置样式
        self.setStyleSheet("""
            StatusBarWidget {
                background-color: #f0f0f0;
                border-top: 1px solid #cccccc;
            }
            QLabel {
                color: #666666;
                font-size: 12px;
            }
        """)

    def set_operation(self, operation: str):
        """设置最近操作"""
        self.operation_label.setText(f"最近操作: {operation}")

    def set_update_time(self, update_time: datetime = None):
        """设置最后更新时间"""
        if update_time:
            time_str = update_time.strftime("%Y-%m-%d %H:%M:%S")
            self.update_label.setText(f"最后更新: {time_str}")
        else:
            self.update_label.setText("最后更新: --:--:--")

    def update_time(self):
        """更新时间显示"""
        current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.time_label.setText(f"当前时间: {current_time}")

    def set_status(self, status: str, is_error: bool = False):
        """设置系统状态"""
        self.status_label.setText(f"状态: {status}")

        if is_error:
            self.status_label.setStyleSheet("color: #ff4444;")
        else:
            self.status_label.setStyleSheet("color: #44aa44;")


class ConfigDialog(QDialog):
    """配置对话框"""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle("系统配置")
        self.setMinimumSize(600, 500)

        self.config = Config()
        self.logger = get_logger()

        self._init_ui()
        self._load_config()

    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)

        # 创建标签页
        self.tab_widget = QTabWidget()

        # 数据源配置页
        self.data_tab = self._create_data_tab()
        self.tab_widget.addTab(self.data_tab, "数据源配置")

        # 交易配置页
        self.trade_tab = self._create_trade_tab()
        self.tab_widget.addTab(self.trade_tab, "交易配置")

        # 邮件配置页
        self.email_tab = self._create_email_tab()
        self.tab_widget.addTab(self.email_tab, "邮件配置")

        # 系统配置页
        self.system_tab = self._create_system_tab()
        self.tab_widget.addTab(self.system_tab, "系统配置")

        layout.addWidget(self.tab_widget)

        # 按钮
        button_layout = QHBoxLayout()

        self.save_button = QPushButton("保存")
        self.save_button.clicked.connect(self.on_save_clicked)
        button_layout.addWidget(self.save_button)

        self.cancel_button = QPushButton("取消")
        self.cancel_button.clicked.connect(self.reject)
        button_layout.addWidget(self.cancel_button)

        self.test_button = QPushButton("测试邮件")
        self.test_button.clicked.connect(self.on_test_email_clicked)
        button_layout.addWidget(self.test_button)

        self.default_button = QPushButton("恢复默认")
        self.default_button.clicked.connect(self.on_default_clicked)
        button_layout.addWidget(self.default_button)

        button_layout.addStretch()

        layout.addLayout(button_layout)

    def _create_data_tab(self) -> QWidget:
        """创建数据源配置页"""
        tab = QWidget()
        layout = QFormLayout(tab)

        # Tushare Token
        self.token_edit = QLineEdit()
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("Tushare Token:", self.token_edit)

        # 默认K线天数
        self.kline_days_spin = QSpinBox()
        self.kline_days_spin.setRange(10, 2000)
        layout.addRow("默认K线获取天数:", self.kline_days_spin)

        # 数据更新时间
        self.update_time_edit = QLineEdit()
        layout.addRow("每日数据更新时间 (HH:MM):", self.update_time_edit)

        # 重试次数
        self.retry_spin = QSpinBox()
        self.retry_spin.setRange(1, 10)
        layout.addRow("数据获取重试次数:", self.retry_spin)

        # 自动交易
        self.auto_trade_check = QCheckBox("获取数据后自动交易")
        layout.addRow(self.auto_trade_check)

        return tab

    def _create_trade_tab(self) -> QWidget:
        """创建交易配置页"""
        tab = QWidget()
        layout = QFormLayout(tab)

        # 短期均线
        self.ma_short_spin = QSpinBox()
        self.ma_short_spin.setRange(1, 100)
        layout.addRow("短期均线周期:", self.ma_short_spin)

        # 长期均线
        self.ma_long_spin = QSpinBox()
        self.ma_long_spin.setRange(1, 200)
        layout.addRow("长期均线周期:", self.ma_long_spin)

        # 止损类型
        self.stop_loss_combo = QComboBox()
        self.stop_loss_combo.addItems(["百分比", "固定金额", "无"])
        layout.addRow("止损类型:", self.stop_loss_combo)

        # 止损值
        self.stop_loss_spin = QDoubleSpinBox()
        self.stop_loss_spin.setRange(0, 100)
        self.stop_loss_spin.setSuffix("%")
        layout.addRow("止损值:", self.stop_loss_spin)

        # 止盈类型
        self.take_profit_combo = QComboBox()
        self.take_profit_combo.addItems(["百分比", "固定金额", "无"])
        layout.addRow("止盈类型:", self.take_profit_combo)

        # 止盈值
        self.take_profit_spin = QDoubleSpinBox()
        self.take_profit_spin.setRange(0, 100)
        self.take_profit_spin.setSuffix("%")
        layout.addRow("止盈值:", self.take_profit_spin)

        # 连续亏损限制
        self.max_loss_spin = QSpinBox()
        self.max_loss_spin.setRange(1, 10)
        layout.addRow("最大连续亏损次数:", self.max_loss_spin)

        # 手续费率
        self.commission_spin = QDoubleSpinBox()
        self.commission_spin.setRange(0, 0.1)
        self.commission_spin.setDecimals(5)
        layout.addRow("手续费率:", self.commission_spin)

        # 印花税率
        self.tax_spin = QDoubleSpinBox()
        self.tax_spin.setRange(0, 0.1)
        self.tax_spin.setDecimals(5)
        layout.addRow("印花税率:", self.tax_spin)

        return tab

    def _create_email_tab(self) -> QWidget:
        """创建邮件配置页"""
        tab = QWidget()
        layout = QFormLayout(tab)

        # 启用邮件
        self.email_check = QCheckBox("启用邮件通知")
        layout.addRow(self.email_check)

        # SMTP服务器
        self.smtp_edit = QLineEdit()
        layout.addRow("SMTP服务器:", self.smtp_edit)

        # SMTP端口
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1, 65535)
        layout.addRow("SMTP端口:", self.port_spin)

        # 发件邮箱
        self.sender_edit = QLineEdit()
        layout.addRow("发件邮箱:", self.sender_edit)

        # 邮箱密码
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        layout.addRow("邮箱密码:", self.password_edit)

        # 收件邮箱
        self.receiver_edit = QLineEdit()
        layout.addRow("收件邮箱:", self.receiver_edit)

        # 报告时间
        self.report_time_edit = QLineEdit()
        layout.addRow("邮件报告时间 (HH:MM):", self.report_time_edit)

        # SSL
        self.ssl_check = QCheckBox("使用SSL")
        layout.addRow(self.ssl_check)

        return tab

    def _create_system_tab(self) -> QWidget:
        """创建系统配置页"""
        tab = QWidget()
        layout = QFormLayout(tab)

        # 界面主题
        self.theme_combo = QComboBox()
        self.theme_combo.addItems(["淡色主题", "暗色主题"])
        layout.addRow("界面主题:", self.theme_combo)

        # K线显示天数
        self.display_days_spin = QSpinBox()
        self.display_days_spin.setRange(10, 500)
        layout.addRow("K线显示天数:", self.display_days_spin)

        # 开机自启
        self.auto_start_check = QCheckBox("开机自启")
        layout.addRow(self.auto_start_check)

        # 备份启用
        self.backup_check = QCheckBox("启用备份")
        layout.addRow(self.backup_check)

        # 备份频率
        self.backup_freq_combo = QComboBox()
        self.backup_freq_combo.addItems(["每日", "每周", "每月"])
        layout.addRow("备份频率:", self.backup_freq_combo)

        # 备份保留天数
        self.backup_retain_spin = QSpinBox()
        self.backup_retain_spin.setRange(1, 365)
        layout.addRow("备份保留天数:", self.backup_retain_spin)

        # 日志保留天数
        self.log_retain_spin = QSpinBox()
        self.log_retain_spin.setRange(1, 365)
        layout.addRow("日志保留天数:", self.log_retain_spin)

        return tab

    def _load_config(self):
        """加载配置"""
        try:
            # 数据源配置
            self.token_edit.setText(self.config.get('tushare_token', ''))
            self.kline_days_spin.setValue(self.config.get('default_kline_days', 365))
            self.update_time_edit.setText(self.config.get('update_time', '16:00'))
            self.retry_spin.setValue(self.config.get('retry_count', 3))
            self.auto_trade_check.setChecked(self.config.get('auto_trade', True))

            # 交易配置
            self.ma_short_spin.setValue(self.config.get('ma_short', 5))
            self.ma_long_spin.setValue(self.config.get('ma_long', 10))

            stop_loss_type = self.config.get('stop_loss_type', 'percentage')
            self.stop_loss_combo.setCurrentText({
                                                    'percentage': '百分比',
                                                    'fixed': '固定金额',
                                                    'none': '无'
                                                }.get(stop_loss_type, '百分比'))

            self.stop_loss_spin.setValue(self.config.get('stop_loss_value', 10.0))

            take_profit_type = self.config.get('take_profit_type', 'percentage')
            self.take_profit_combo.setCurrentText({
                                                      'percentage': '百分比',
                                                      'fixed': '固定金额',
                                                      'none': '无'
                                                  }.get(take_profit_type, '百分比'))

            self.take_profit_spin.setValue(self.config.get('take_profit_value', 20.0))
            self.max_loss_spin.setValue(self.config.get('max_consecutive_losses', 3))
            self.commission_spin.setValue(self.config.get('commission_rate', 0.0005))
            self.tax_spin.setValue(self.config.get('stamp_tax_rate', 0.0001))

            # 邮件配置
            self.email_check.setChecked(self.config.get('email_enabled', False))
            self.smtp_edit.setText(self.config.get('smtp_server', ''))
            self.port_spin.setValue(self.config.get('smtp_port', 25))
            self.sender_edit.setText(self.config.get('email_sender', ''))
            self.password_edit.setText(self.config.get('email_password', ''))
            self.receiver_edit.setText(self.config.get('email_receiver', ''))
            self.report_time_edit.setText(self.config.get('email_report_time', '19:00'))
            self.ssl_check.setChecked(self.config.get('email_ssl', False))

            # 系统配置
            self.theme_combo.setCurrentText({
                                                'light': '淡色主题',
                                                'dark': '暗色主题'
                                            }.get(self.config.get('theme', 'light'), '淡色主题'))

            self.display_days_spin.setValue(self.config.get('kline_display_days', 100))
            self.auto_start_check.setChecked(self.config.get('auto_start', False))
            self.backup_check.setChecked(self.config.get('backup_enabled', True))

            backup_freq = self.config.get('backup_frequency', 'weekly')
            self.backup_freq_combo.setCurrentText({
                                                      'daily': '每日',
                                                      'weekly': '每周',
                                                      'monthly': '每月'
                                                  }.get(backup_freq, '每周'))

            self.backup_retain_spin.setValue(self.config.get('backup_retention_days', 30))
            self.log_retain_spin.setValue(self.config.get('log_retention_days', 15))

        except Exception as e:
            self.logger.error(f"加载配置失败: {e}")
            QMessageBox.warning(self, "警告", f"加载配置失败: {str(e)}")

    def on_save_clicked(self):
        """保存配置"""
        try:
            # 数据验证
            errors = []

            # 验证时间格式
            import re
            time_pattern = r'^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$'

            update_time = self.update_time_edit.text().strip()
            if not re.match(time_pattern, update_time):
                errors.append("数据更新时间格式无效 (HH:MM)")

            report_time = self.report_time_edit.text().strip()
            if not re.match(time_pattern, report_time):
                errors.append("邮件报告时间格式无效 (HH:MM)")

            # 验证邮箱
            if self.email_check.isChecked():
                import re
                email_pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'

                sender = self.sender_edit.text().strip()
                if not re.match(email_pattern, sender):
                    errors.append("发件邮箱格式无效")

                receiver = self.receiver_edit.text().strip()
                if not re.match(email_pattern, receiver):
                    errors.append("收件邮箱格式无效")

            if errors:
                QMessageBox.warning(self, "验证错误", "\n".join(errors))
                return

            # 保存配置
            config_updates = {
                # 数据源配置
                'tushare_token': self.token_edit.text().strip(),
                'default_kline_days': self.kline_days_spin.value(),
                'update_time': update_time,
                'retry_count': self.retry_spin.value(),
                'auto_trade': self.auto_trade_check.isChecked(),

                # 交易配置
                'ma_short': self.ma_short_spin.value(),
                'ma_long': self.ma_long_spin.value(),
                'stop_loss_type': {
                    '百分比': 'percentage',
                    '固定金额': 'fixed',
                    '无': 'none'
                }.get(self.stop_loss_combo.currentText(), 'percentage'),
                'stop_loss_value': self.stop_loss_spin.value(),
                'take_profit_type': {
                    '百分比': 'percentage',
                    '固定金额': 'fixed',
                    '无': 'none'
                }.get(self.take_profit_combo.currentText(), 'percentage'),
                'take_profit_value': self.take_profit_spin.value(),
                'max_consecutive_losses': self.max_loss_spin.value(),
                'commission_rate': self.commission_spin.value(),
                'stamp_tax_rate': self.tax_spin.value(),

                # 邮件配置
                'email_enabled': self.email_check.isChecked(),
                'smtp_server': self.smtp_edit.text().strip(),
                'smtp_port': self.port_spin.value(),
                'email_sender': self.sender_edit.text().strip(),
                'email_password': self.password_edit.text().strip(),
                'email_receiver': self.receiver_edit.text().strip(),
                'email_report_time': report_time,
                'email_ssl': self.ssl_check.isChecked(),

                # 系统配置
                'theme': {
                    '淡色主题': 'light',
                    '暗色主题': 'dark'
                }.get(self.theme_combo.currentText(), 'light'),
                'kline_display_days': self.display_days_spin.value(),
                'auto_start': self.auto_start_check.isChecked(),
                'backup_enabled': self.backup_check.isChecked(),
                'backup_frequency': {
                    '每日': 'daily',
                    '每周': 'weekly',
                    '每月': 'monthly'
                }.get(self.backup_freq_combo.currentText(), 'weekly'),
                'backup_retention_days': self.backup_retain_spin.value(),
                'log_retention_days': self.log_retain_spin.value()
            }

            # 更新配置
            self.config.update(config_updates)

            # 保存到文件
            self.config.save()

            QMessageBox.information(self, "成功", "配置保存成功")
            self.accept()

        except Exception as e:
            self.logger.error(f"保存配置失败: {e}")
            QMessageBox.critical(self, "错误", f"保存配置失败: {str(e)}")

    def on_test_email_clicked(self):
        """测试邮件"""
        if not self.email_check.isChecked():
            QMessageBox.warning(self, "警告", "请先启用邮件功能")
            return

        # 临时保存配置用于测试
        from core.email_sender import EmailSender
        try:
            email_sender = EmailSender()
            success, message = email_sender.send_test_email()

            if success:
                QMessageBox.information(self, "成功", "测试邮件发送成功")
            else:
                QMessageBox.warning(self, "失败", f"测试邮件发送失败: {message}")

        except Exception as e:
            QMessageBox.critical(self, "错误", f"测试邮件发送失败: {str(e)}")

    def on_default_clicked(self):
        """恢复默认配置"""
        reply = QMessageBox.question(
            self, "确认",
            "确定要恢复默认配置吗？这将丢失所有自定义设置。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            self.config.reset_to_defaults()
            self._load_config()
            QMessageBox.information(self, "成功", "已恢复默认配置")
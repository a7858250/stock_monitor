# -*- coding: utf-8 -*-
"""
监控中心标签页
显示股票列表和K线图表
"""

from typing import List, Optional, Dict, Any
from datetime import datetime

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QPushButton, QComboBox, QLabel, QLineEdit,
    QMessageBox, QMenu, QTableWidgetItem, QProgressBar,
    QGroupBox, QFormLayout, QCheckBox, QDateEdit,
    QSizePolicy, QHeaderView
)
from PyQt6.QtCore import (
    Qt, pyqtSignal, QDate, QTimer, QPoint
)
from PyQt6.QtGui import (
    QAction, QCursor, QFont, QColor, QBrush
)

from .components import StockTableWidget, KLineChartWidget
from .progress_dialog import ProgressDialog
from core.database import Database
from core.data_fetcher import DataFetcher
from core.trader import Trader
from core.logger import get_logger
from utils.helpers import parse_stock_list_file


class MonitorTab(QWidget):
    """监控中心标签页"""

    # 信号定义
    data_updated = pyqtSignal()  # 数据更新信号
    trade_executed = pyqtSignal()  # 交易执行信号

    def __init__(self):
        super().__init__()
        self.logger = get_logger()
        self.db = Database()
        self.data_fetcher = None
        self.trader = None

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

        # 分割器（股票列表和图表）
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：股票列表
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)

        # 筛选控件
        filter_widget = self._create_filter_widget()
        left_layout.addWidget(filter_widget)

        # 股票表格
        self.stock_table = StockTableWidget()
        left_layout.addWidget(self.stock_table)

        splitter.addWidget(left_widget)

        # 右侧：K线图表
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.chart_widget = KLineChartWidget()
        right_layout.addWidget(self.chart_widget)

        splitter.addWidget(right_widget)

        # 设置分割比例
        splitter.setSizes([600, 400])

        main_layout.addWidget(splitter, 1)

        # 状态信息
        status_widget = self._create_status_widget()
        main_layout.addWidget(status_widget)

    def _create_control_panel(self) -> QWidget:
        """创建控制面板"""
        panel = QWidget()
        layout = QHBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)

        # 更新数据按钮
        self.update_button = QPushButton("更新数据")
        self.update_button.setMinimumWidth(100)
        layout.addWidget(self.update_button)

        # 删除选中按钮
        self.delete_selected_button = QPushButton("删除选中")
        self.delete_selected_button.setMinimumWidth(100)
        layout.addWidget(self.delete_selected_button)

        # 删除全部按钮
        self.delete_all_button = QPushButton("删除全部")
        self.delete_all_button.setMinimumWidth(100)
        layout.addWidget(self.delete_all_button)

        # 检查数据按钮
        self.check_data_button = QPushButton("检查数据")
        self.check_data_button.setMinimumWidth(100)
        layout.addWidget(self.check_data_button)

        layout.addStretch()

        # 手动添加股票
        self.add_stock_button = QPushButton("手动添加股票")
        self.add_stock_button.setMinimumWidth(120)
        layout.addWidget(self.add_stock_button)

        # 导入股票
        self.import_button = QPushButton("导入股票")
        self.import_button.setMinimumWidth(100)
        layout.addWidget(self.import_button)

        # 导出股票
        self.export_button = QPushButton("导出股票")
        self.export_button.setMinimumWidth(100)
        layout.addWidget(self.export_button)

        return panel

    def _create_filter_widget(self) -> QWidget:
        """创建筛选控件"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 筛选标签
        layout.addWidget(QLabel("筛选:"))

        # 筛选条件
        self.filter_combo = QComboBox()
        self.filter_combo.addItems([
            "全部股票",
            "有持仓",
            "有信号",
            "金叉",
            "死叉",
            "运行中",
            "已暂停"
        ])
        self.filter_combo.setMinimumWidth(120)
        layout.addWidget(self.filter_combo)

        # 搜索框
        layout.addWidget(QLabel("搜索:"))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("代码/名称")
        self.search_edit.setMinimumWidth(150)
        layout.addWidget(self.search_edit)

        # 搜索类型
        self.search_type_combo = QComboBox()
        self.search_type_combo.addItems(["代码", "名称"])
        self.search_type_combo.setMinimumWidth(80)
        layout.addWidget(self.search_type_combo)

        layout.addStretch()

        # 刷新按钮
        self.refresh_button = QPushButton("刷新列表")
        layout.addWidget(self.refresh_button)

        return widget

    def _create_status_widget(self) -> QWidget:
        """创建状态信息控件"""
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(5, 5, 5, 5)

        # 股票统计
        self.stock_count_label = QLabel("股票总数: 0")
        layout.addWidget(self.stock_count_label)

        # 持仓统计
        self.position_count_label = QLabel("持仓股票: 0")
        layout.addWidget(self.position_count_label)

        # 信号统计
        self.signal_count_label = QLabel("有信号股票: 0")
        layout.addWidget(self.signal_count_label)

        layout.addStretch()

        # 最后更新时间
        self.last_update_label = QLabel("最后更新: --:--:--")
        layout.addWidget(self.last_update_label)

        return widget

    def _setup_connections(self):
        """设置信号连接"""
        # 按钮连接
        self.update_button.clicked.connect(self.on_update_data)
        self.delete_selected_button.clicked.connect(self.on_delete_selected)
        self.delete_all_button.clicked.connect(self.on_delete_all)
        self.check_data_button.clicked.connect(self.on_check_data)
        self.add_stock_button.clicked.connect(self.on_add_stock)
        self.import_button.clicked.connect(self.on_import_stocks)
        self.export_button.clicked.connect(self.on_export_stocks)
        self.refresh_button.clicked.connect(self.on_refresh_list)

        # 筛选连接
        self.filter_combo.currentIndexChanged.connect(self.on_filter_changed)
        self.search_edit.textChanged.connect(self.on_search_changed)

        # 表格连接
        self.stock_table.selection_changed.connect(self.on_stock_selected)
        self.stock_table.item_double_clicked.connect(self.on_stock_double_clicked)
        self.stock_table.context_menu_requested.connect(self.on_context_menu_requested)

    def _load_initial_data(self):
        """加载初始数据"""
        # 加载股票列表
        self.load_stock_list()

        # 初始化数据获取器和交易器
        try:
            from core.data_fetcher import DataFetcher
            from core.trader import Trader
            self.data_fetcher = DataFetcher()
            self.trader = Trader()
        except Exception as e:
            self.logger.error(f"初始化失败: {e}")

    def load_stock_list(self, filter_type: str = None, filter_value: str = None):
        """加载股票列表"""
        try:
            # 更新表格
            self.stock_table.load_stock_data(filter_type)

            # 更新统计信息
            self._update_statistics()

            # 更新最后更新时间
            stocks = self.db.get_stocks()
            if stocks:
                latest_update = max(stock.last_update for stock in stocks if stock.last_update)
                if latest_update:
                    self.last_update_label.setText(
                        f"最后更新: {latest_update.strftime('%Y-%m-%d %H:%M:%S')}"
                    )

        except Exception as e:
            self.logger.error(f"加载股票列表失败: {e}")
            QMessageBox.critical(self, "错误", f"加载股票列表失败: {str(e)}")

    def _update_statistics(self):
        """更新统计信息"""
        try:
            # 获取所有股票
            stocks = self.db.get_stocks()
            total_count = len(stocks)

            # 统计持仓数量
            position_count = 0
            signal_count = 0

            for stock in stocks:
                account_id = f"{stock.code}_ZH"
                position = self.db.get_position(account_id)
                if position and position.quantity > 0:
                    position_count += 1

                # 检查是否有信号
                kline_data = self.db.get_kline_data(stock.code, interval='day', limit=1)
                if kline_data and kline_data[0].signal != 'none':
                    signal_count += 1

            # 更新标签
            self.stock_count_label.setText(f"股票总数: {total_count}")
            self.position_count_label.setText(f"持仓股票: {position_count}")
            self.signal_count_label.setText(f"有信号股票: {signal_count}")

        except Exception as e:
            self.logger.error(f"更新统计信息失败: {e}")

    def on_update_data(self):
        """更新数据按钮点击"""
        try:
            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("更新股票数据")

            # 执行更新任务
            tasks = [
                ("获取股票数据", self._update_all_stock_data, (), {}),
                ("执行自动交易", self._execute_auto_trades, (), {}),
                ("刷新股票列表", self._refresh_stock_list, (), {})
            ]

            dialog.execute_tasks_sequentially(tasks)

            # 发射信号
            self.data_updated.emit()

            self.logger.info("数据更新完成")

        except Exception as e:
            self.logger.error(f"更新数据失败: {e}")
            QMessageBox.critical(self, "错误", f"更新数据失败: {str(e)}")

    def _update_all_stock_data(self, progress_callback=None):
        """更新所有股票数据"""
        if not self.data_fetcher:
            if progress_callback:
                progress_callback("数据获取器未初始化", "error")
            return False

        try:
            # 获取所有股票
            stocks = self.db.get_stocks()
            total_stocks = len(stocks)

            if progress_callback:
                progress_callback(f"开始更新 {total_stocks} 只股票的数据")

            # 遍历更新每只股票
            for i, stock in enumerate(stocks):
                if progress_callback:
                    progress_callback(f"更新股票: {stock.code} - {stock.name} ({i + 1}/{total_stocks})")

                try:
                    # 检查API限制
                    self.data_fetcher.wait_for_api_limit('tushare', progress_callback)

                    # 获取增量数据
                    last_date = self.db.get_latest_kline_date(stock.code, 'day')
                    kline_data = self.data_fetcher.get_incremental_data(
                        stock.code, last_date, 'day'
                    )

                    if kline_data:
                        # 计算技术指标
                        from core.config import Config
                        config = Config()
                        ma_short = config.get('ma_short', 5)
                        ma_long = config.get('ma_long', 10)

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
                    else:
                        if progress_callback:
                            progress_callback(f"股票 {stock.code} 没有新数据")

                except Exception as e:
                    self.logger.error(f"更新股票 {stock.code} 失败: {e}")
                    if progress_callback:
                        progress_callback(f"股票 {stock.code} 更新失败: {str(e)}", "error")

            if progress_callback:
                progress_callback("所有股票数据更新完成", "success")

            return True

        except Exception as e:
            self.logger.error(f"更新所有股票数据失败: {e}")
            if progress_callback:
                progress_callback(f"更新所有股票数据失败: {str(e)}", "error")
            return False

    def _execute_auto_trades(self, progress_callback=None):
        """执行自动交易"""
        if not self.trader:
            if progress_callback:
                progress_callback("交易器未初始化", "error")
            return False

        try:
            from core.config import Config
            config = Config()

            if not config.get('auto_trade', True):
                if progress_callback:
                    progress_callback("自动交易已禁用，跳过")
                return True

            if progress_callback:
                progress_callback("开始执行自动交易...")

            # 获取所有股票
            stocks = self.db.get_stocks()
            stock_codes = [stock.code for stock in stocks]

            # 批量执行交易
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
                progress_callback(f"自动交易完成: 共 {total_trades} 笔交易，成功 {successful_trades} 笔", "success")

            # 发射交易执行信号
            if total_trades > 0:
                self.trade_executed.emit()

            return True

        except Exception as e:
            self.logger.error(f"执行自动交易失败: {e}")
            if progress_callback:
                progress_callback(f"执行自动交易失败: {str(e)}", "error")
            return False

    def _refresh_stock_list(self, progress_callback=None):
        """刷新股票列表"""
        if progress_callback:
            progress_callback("刷新股票列表...")

        try:
            self.load_stock_list()

            if progress_callback:
                progress_callback("股票列表刷新完成", "success")

            return True

        except Exception as e:
            self.logger.error(f"刷新股票列表失败: {e}")
            if progress_callback:
                progress_callback(f"刷新股票列表失败: {str(e)}", "error")
            return False

    def on_delete_selected(self):
        """删除选中股票"""
        selected_stocks = self.stock_table.get_selected_stocks()
        if not selected_stocks:
            QMessageBox.warning(self, "警告", "请先选择要删除的股票")
            return

        # 确认删除
        reply = QMessageBox.question(
            self, "确认",
            f"确定要删除选中的 {len(selected_stocks)} 只股票吗？\n"
            "这将删除股票的所有相关数据（K线数据、交易记录等）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("删除股票")

            def delete_task(progress_callback):
                total = len(selected_stocks)
                for i, stock_code in enumerate(selected_stocks):
                    progress_callback(f"删除股票: {stock_code} ({i + 1}/{total})")
                    self.db.delete_stock(stock_code)

                progress_callback(f"成功删除 {total} 只股票", "success")
                return True

            dialog.execute_task(delete_task)

            # 刷新列表
            self.load_stock_list()

            # 清空图表
            self.chart_widget.clear_chart()

            self.logger.info(f"删除了 {len(selected_stocks)} 只股票")

        except Exception as e:
            self.logger.error(f"删除股票失败: {e}")
            QMessageBox.critical(self, "错误", f"删除股票失败: {str(e)}")

    def on_delete_all(self):
        """删除全部股票"""
        # 确认删除
        reply = QMessageBox.question(
            self, "确认",
            "确定要删除所有股票吗？\n"
            "这将删除所有股票数据，包括K线数据、交易记录等。\n"
            "此操作不可恢复！",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            # 获取所有股票
            stocks = self.db.get_stocks()
            stock_codes = [stock.code for stock in stocks]

            if not stock_codes:
                QMessageBox.information(self, "提示", "没有股票可删除")
                return

            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("删除所有股票")

            def delete_all_task(progress_callback):
                total = len(stock_codes)
                for i, stock_code in enumerate(stock_codes):
                    progress_callback(f"删除股票: {stock_code} ({i + 1}/{total})")
                    self.db.delete_stock(stock_code)

                progress_callback(f"成功删除 {total} 只股票", "success")
                return True

            dialog.execute_task(delete_all_task)

            # 刷新列表
            self.load_stock_list()

            # 清空图表
            self.chart_widget.clear_chart()

            self.logger.info("删除了所有股票")

        except Exception as e:
            self.logger.error(f"删除所有股票失败: {e}")
            QMessageBox.critical(self, "错误", f"删除所有股票失败: {str(e)}")

    def on_check_data(self):
        """检查数据按钮点击"""
        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("检查数据完整性")

            def check_task(progress_callback):
                # 检查股票数据
                stocks = self.db.get_stocks()
                progress_callback(f"检查 {len(stocks)} 只股票的数据完整性")

                total_errors = 0
                for i, stock in enumerate(stocks):
                    progress_callback(f"检查股票: {stock.code} ({i + 1}/{len(stocks)})")

                    # 检查K线数据连续性
                    missing_dates = self.db.check_data_continuity(stock.code, 'day')
                    if missing_dates:
                        total_errors += 1
                        self.logger.warning(f"股票 {stock.code} 日线数据缺失 {len(missing_dates)} 天")

                    # 检查周线数据连续性
                    missing_weeks = self.db.check_data_continuity(stock.code, 'week')
                    if missing_weeks:
                        total_errors += 1
                        self.logger.warning(f"股票 {stock.code} 周线数据缺失 {len(missing_weeks)} 周")

                if total_errors == 0:
                    progress_callback("所有数据检查完成，未发现问题", "success")
                else:
                    progress_callback(f"数据检查完成，发现 {total_errors} 个问题", "warning")

                return total_errors

            dialog.execute_task(check_task)

            # 刷新页面
            self.on_refresh_list()

        except Exception as e:
            self.logger.error(f"检查数据失败: {e}")
            QMessageBox.critical(self, "错误", f"检查数据失败: {str(e)}")

    def on_add_stock(self):
        """手动添加股票"""
        try:
            from PyQt6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox

            dialog = QDialog(self)
            dialog.setWindowTitle("添加股票")
            dialog.setMinimumWidth(300)

            layout = QFormLayout(dialog)

            # 股票代码输入
            code_edit = QLineEdit()
            code_edit.setPlaceholderText("例如：000001")
            layout.addRow("股票代码:", code_edit)

            # 股票名称输入
            name_edit = QLineEdit()
            name_edit.setPlaceholderText("自动获取")
            layout.addRow("股票名称:", name_edit)

            # 按钮
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok |
                QDialogButtonBox.StandardButton.Cancel
            )
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            layout.addRow(buttons)

            if dialog.exec() == QDialog.DialogCode.Accepted:
                stock_code = code_edit.text().strip()
                stock_name = name_edit.text().strip()

                if not stock_code:
                    QMessageBox.warning(self, "警告", "股票代码不能为空")
                    return

                # 验证股票代码格式
                from utils.helpers import validate_stock_code
                if not validate_stock_code(stock_code):
                    QMessageBox.warning(self, "警告", "股票代码格式无效")
                    return

                # 检查是否已存在
                existing = self.db.get_stock_by_code(stock_code)
                if existing:
                    QMessageBox.warning(self, "警告", f"股票 {stock_code} 已存在")
                    return

                # 添加股票
                self.db.add_stock(stock_code, stock_name if stock_name else None)

                # 刷新列表
                self.load_stock_list()

                QMessageBox.information(self, "成功", f"股票 {stock_code} 添加成功")
                self.logger.info(f"手动添加股票: {stock_code}")

        except Exception as e:
            self.logger.error(f"添加股票失败: {e}")
            QMessageBox.critical(self, "错误", f"添加股票失败: {str(e)}")

    def on_import_stocks(self):
        """导入股票"""
        try:
            from PyQt6.QtWidgets import QFileDialog

            # 选择文件
            file_path, _ = QFileDialog.getOpenFileName(
                self, "选择股票列表文件", "",
                "文本文件 (*.txt);;CSV文件 (*.csv);;Excel文件 (*.xlsx *.xls)"
            )

            if not file_path:
                return

            # 解析文件
            stock_codes = parse_stock_list_file(file_path)
            if not stock_codes:
                QMessageBox.warning(self, "警告", "文件中没有找到有效的股票代码")
                return

            # 确认导入
            reply = QMessageBox.question(
                self, "确认",
                f"确定要导入 {len(stock_codes)} 只股票吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )

            if reply != QMessageBox.StandardButton.Yes:
                return

            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("导入股票")

            def import_task(progress_callback):
                total = len(stock_codes)
                imported = 0
                skipped = 0

                for i, stock_code in enumerate(stock_codes):
                    progress_callback(f"导入股票: {stock_code} ({i + 1}/{total})")

                    # 检查是否已存在
                    existing = self.db.get_stock_by_code(stock_code)
                    if existing:
                        skipped += 1
                        continue

                    # 添加股票
                    self.db.add_stock(stock_code)
                    imported += 1

                progress_callback(f"导入完成: 成功 {imported} 只，跳过 {skipped} 只", "success")
                return imported

            result = dialog.execute_task(import_task)

            if result > 0:
                # 刷新列表
                self.load_stock_list()
                QMessageBox.information(self, "成功", f"成功导入 {result} 只股票")
                self.logger.info(f"导入股票: {result} 只")

        except Exception as e:
            self.logger.error(f"导入股票失败: {e}")
            QMessageBox.critical(self, "错误", f"导入股票失败: {str(e)}")

    def on_export_stocks(self):
        """导出股票"""
        try:
            from PyQt6.QtWidgets import QFileDialog
            import pandas as pd

            # 选择保存路径
            file_path, _ = QFileDialog.getSaveFileName(
                self, "保存股票列表", "stock_list.csv",
                "CSV文件 (*.csv);;文本文件 (*.txt);;Excel文件 (*.xlsx)"
            )

            if not file_path:
                return

            # 获取股票列表
            stocks = self.db.get_stocks()
            if not stocks:
                QMessageBox.warning(self, "警告", "没有股票可导出")
                return

            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("导出股票")

            def export_task(progress_callback):
                progress_callback("正在准备数据...")

                # 准备数据
                data = []
                for stock in stocks:
                    data.append({
                        'code': stock.code,
                        'name': stock.name,
                        'status': stock.status,
                        'added_date': stock.added_date.strftime('%Y-%m-%d') if stock.added_date else '',
                        'last_update': stock.last_update.strftime('%Y-%m-%d %H:%M:%S') if stock.last_update else ''
                    })

                df = pd.DataFrame(data)

                # 根据文件类型保存
                if file_path.endswith('.csv'):
                    df.to_csv(file_path, index=False, encoding='utf-8-sig')
                elif file_path.endswith('.txt'):
                    with open(file_path, 'w', encoding='utf-8') as f:
                        for item in data:
                            f.write(f"{item['code']}\n")
                elif file_path.endswith('.xlsx'):
                    df.to_excel(file_path, index=False)
                else:
                    # 默认保存为CSV
                    df.to_csv(file_path + '.csv', index=False, encoding='utf-8-sig')

                progress_callback(f"成功导出 {len(stocks)} 只股票到 {file_path}", "success")
                return file_path

            dialog.execute_task(export_task)

            QMessageBox.information(self, "成功", f"股票列表已导出到 {file_path}")

        except Exception as e:
            self.logger.error(f"导出股票失败: {e}")
            QMessageBox.critical(self, "错误", f"导出股票失败: {str(e)}")

    def on_refresh_list(self):
        """刷新列表"""
        self.load_stock_list()
        self.logger.info("股票列表已刷新")

    def on_filter_changed(self, index: int):
        """筛选条件变化"""
        filter_text = self.filter_combo.currentText()
        filter_map = {
            "全部股票": None,
            "有持仓": "has_position",
            "有信号": "has_signal",
            "金叉": "golden_cross",
            "死叉": "death_cross",
            "运行中": "running",
            "已暂停": "paused"
        }

        filter_type = filter_map.get(filter_text)
        self.load_stock_list(filter_type)

    def on_search_changed(self, text: str):
        """搜索内容变化"""
        search_text = text.strip()
        search_type = self.search_type_combo.currentText()

        if not search_text:
            self.load_stock_list()
            return

        filter_type = "code" if search_type == "代码" else "name"
        self.stock_table.filter_stocks(filter_type, search_text)
        self._update_statistics()

    def on_stock_selected(self, stock_codes: List[str]):
        """股票选中"""
        if stock_codes:
            # 显示第一只选中的股票的图表
            stock_code = stock_codes[0]
            self.chart_widget.load_stock(stock_code)

    def on_stock_double_clicked(self, stock_code: str):
        """股票双击"""
        # 切换到该股票的详细视图
        self.chart_widget.load_stock(stock_code)

    def on_context_menu_requested(self, stock_codes: List[str], pos: QPoint):
        """上下文菜单请求"""
        if not stock_codes:
            return

        # 创建上下文菜单
        menu = QMenu(self)

        # 手动判断交易
        judge_action = QAction("手动判断交易", self)
        judge_action.triggered.connect(lambda: self.on_manual_judge(stock_codes))
        menu.addAction(judge_action)

        # 手动更新数据
        update_action = QAction("手动更新数据", self)
        update_action.triggered.connect(lambda: self.on_manual_update(stock_codes))
        menu.addAction(update_action)

        # 生成图表
        chart_action = QAction("生成图表", self)
        chart_action.triggered.connect(lambda: self.on_generate_chart(stock_codes))
        menu.addAction(chart_action)

        menu.addSeparator()

        # 删除选中股票
        delete_action = QAction("删除选中股票", self)
        delete_action.triggered.connect(lambda: self.on_delete_selected_stocks(stock_codes))
        menu.addAction(delete_action)

        # 显示菜单
        menu.exec(pos)

    def on_manual_judge(self, stock_codes: List[str]):
        """手动判断交易"""
        if not self.trader:
            QMessageBox.warning(self, "警告", "交易器未初始化")
            return

        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("手动判断交易")

            def judge_task(progress_callback):
                total = len(stock_codes)
                trade_results = []

                for i, stock_code in enumerate(stock_codes):
                    progress_callback(f"判断股票: {stock_code} ({i + 1}/{total})")

                    results = self.trader.check_and_execute_trades(stock_code, progress_callback)
                    trade_results.extend(results)

                # 统计结果
                successful_trades = sum(1 for r in trade_results if r.get('success', False))
                total_trades = len(trade_results)

                if total_trades > 0:
                    progress_callback(f"交易判断完成: 共 {total_trades} 笔交易，成功 {successful_trades} 笔", "success")
                    # 发射交易执行信号
                    self.trade_executed.emit()
                else:
                    progress_callback("没有符合条件的交易", "info")

                return trade_results

            dialog.execute_task(judge_task)

        except Exception as e:
            self.logger.error(f"手动判断交易失败: {e}")
            QMessageBox.critical(self, "错误", f"手动判断交易失败: {str(e)}")

    def on_manual_update(self, stock_codes: List[str]):
        """手动更新数据"""
        if not self.data_fetcher:
            QMessageBox.warning(self, "警告", "数据获取器未初始化")
            return

        try:
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("手动更新股票数据")

            def update_task(progress_callback):
                total = len(stock_codes)
                updated = 0

                for i, stock_code in enumerate(stock_codes):
                    progress_callback(f"更新股票: {stock_code} ({i + 1}/{total})")

                    try:
                        # 检查API限制
                        self.data_fetcher.wait_for_api_limit('tushare', progress_callback)

                        # 获取增量数据
                        last_date = self.db.get_latest_kline_date(stock_code, 'day')
                        kline_data = self.data_fetcher.get_incremental_data(
                            stock_code, last_date, 'day'
                        )

                        if kline_data:
                            # 计算技术指标
                            from core.config import Config
                            config = Config()
                            ma_short = config.get('ma_short', 5)
                            ma_long = config.get('ma_long', 10)

                            kline_with_indicators = self.data_fetcher.calculate_technical_indicators(
                                kline_data, ma_short, ma_long
                            )

                            # 保存数据
                            self.db.save_kline_data(stock_code, kline_with_indicators, 'day')

                            # 更新股票最后更新时间
                            stock = self.db.get_stock_by_code(stock_code)
                            if stock:
                                stock.last_update = datetime.now()
                                session = self.db.get_session()
                                session.add(stock)
                                session.commit()

                            updated += 1
                            progress_callback(f"股票 {stock_code} 更新完成，新增 {len(kline_data)} 条数据")
                        else:
                            progress_callback(f"股票 {stock_code} 没有新数据")

                    except Exception as e:
                        self.logger.error(f"更新股票 {stock_code} 失败: {e}")
                        progress_callback(f"股票 {stock_code} 更新失败: {str(e)}", "error")

                progress_callback(f"手动更新完成: 成功更新 {updated}/{total} 只股票", "success")
                return updated

            dialog.execute_task(update_task)

            # 刷新列表
            self.load_stock_list()

            # 发射数据更新信号
            self.data_updated.emit()

        except Exception as e:
            self.logger.error(f"手动更新数据失败: {e}")
            QMessageBox.critical(self, "错误", f"手动更新数据失败: {str(e)}")

    def on_generate_chart(self, stock_codes: List[str]):
        """生成图表"""
        if stock_codes:
            stock_code = stock_codes[0]
            self.chart_widget.load_stock(stock_code)

    def on_delete_selected_stocks(self, stock_codes: List[str]):
        """删除选中股票（从上下文菜单）"""
        # 确认删除
        reply = QMessageBox.question(
            self, "确认",
            f"确定要删除选中的 {len(stock_codes)} 只股票吗？\n"
            "这将删除股票的所有相关数据（K线数据、交易记录等）。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            # 使用进度对话框
            from .progress_dialog import ProgressDialog
            dialog = ProgressDialog(self)
            dialog.set_title("删除股票")

            def delete_task(progress_callback):
                total = len(stock_codes)
                for i, stock_code in enumerate(stock_codes):
                    progress_callback(f"删除股票: {stock_code} ({i + 1}/{total})")
                    self.db.delete_stock(stock_code)

                progress_callback(f"成功删除 {total} 只股票", "success")
                return True

            dialog.execute_task(delete_task)

            # 刷新列表
            self.load_stock_list()

            # 清空图表
            self.chart_widget.clear_chart()

            self.logger.info(f"删除了 {len(stock_codes)} 只股票")

        except Exception as e:
            self.logger.error(f"删除股票失败: {e}")
            QMessageBox.critical(self, "错误", f"删除股票失败: {str(e)}")

    def refresh_data(self):
        """刷新数据（供外部调用）"""
        self.load_stock_list()
        self._update_statistics()

        # 刷新选中的股票的图表
        selected_stocks = self.stock_table.get_selected_stocks()
        if selected_stocks:
            self.chart_widget.load_stock(selected_stocks[0])
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票监测与模拟交易系统 - 主程序入口
版本: 1.0.0
作者: Stock Monitor System
Python: 3.11
"""

import sys
import os
import traceback
from pathlib import Path

# 添加项目路径到系统路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# 检查Python版本
if sys.version_info < (3, 11):
    print("错误: 需要Python 3.11或更高版本")
    sys.exit(1)

try:
    from PyQt6.QtWidgets import QApplication, QMessageBox, QSplashScreen
    from PyQt6.QtGui import QPixmap, QFont
    from PyQt6.QtCore import Qt, QTimer
    from ui.main_window import MainWindow
    from core.logger import setup_logger
    from core.config import Config
    from ui.progress_dialog import ProgressDialog
except ImportError as e:
    print(f"导入模块失败: {e}")
    print("请确保已安装所有依赖包: pip install -r requirements.txt")
    sys.exit(1)


class StockMonitorApp:
    """主应用程序类"""

    def __init__(self):
        self.app = None
        self.main_window = None
        self.splash = None
        self.logger = None

    def setup_directories(self):
        """创建必要的目录结构"""
        directories = [
            'data',
            'data/logs',
            'data/backups',
            'data/charts',
            'resources',
            'resources/icons'
        ]

        for directory in directories:
            path = Path(directory)
            if not path.exists():
                path.mkdir(parents=True, exist_ok=True)

    def show_splash_screen(self):
        """显示启动画面"""
        # 创建简单的启动画面
        self.splash = QSplashScreen()
        self.splash.setPixmap(QPixmap(400, 300))
        self.splash.showMessage(
            "正在启动股票监测系统...\n"
            "初始化系统组件...",
            Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignCenter,
            Qt.GlobalColor.white
        )
        self.splash.show()

        # 处理事件，确保画面显示
        self.app.processEvents()

    def initialize_system(self):
        """初始化系统组件"""
        try:
            # 设置目录
            self.setup_directories()

            # 初始化日志
            self.logger = setup_logger()
            self.logger.info("=" * 60)
            self.logger.info("股票监测与模拟交易系统启动")
            self.logger.info(f"Python版本: {sys.version}")
            self.logger.info(f"工作目录: {os.getcwd()}")

            # 初始化配置
            config = Config()
            self.logger.info(f"配置文件: {config.config_file}")

            # 显示初始化进度
            if self.splash:
                self.splash.showMessage(
                    "正在加载配置...\n"
                    "准备主界面...",
                    Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignCenter,
                    Qt.GlobalColor.white
                )
                self.app.processEvents()

            return True

        except Exception as e:
            self.logger.error(f"系统初始化失败: {e}")
            self.logger.error(traceback.format_exc())
            return False

    def run(self):
        """运行应用程序"""
        try:
            # 创建应用实例
            self.app = QApplication(sys.argv)
            self.app.setApplicationName("股票监测系统")
            self.app.setApplicationVersion("1.0.0")

            # 设置应用字体
            font = QFont("Microsoft YaHei", 9)
            self.app.setFont(font)

            # 显示启动画面
            self.show_splash_screen()

            # 初始化系统
            if not self.initialize_system():
                QMessageBox.critical(
                    None,
                    "初始化错误",
                    "系统初始化失败，请检查日志文件。"
                )
                return 1

            # 创建主窗口
            if self.splash:
                self.splash.showMessage(
                    "正在创建主界面...\n"
                    "请稍候...",
                    Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignCenter,
                    Qt.GlobalColor.white
                )
                self.app.processEvents()

            self.main_window = MainWindow()

            # 关闭启动画面
            if self.splash:
                self.splash.finish(self.main_window)

            # 显示主窗口
            self.main_window.show()
            self.main_window.raise_()
            self.main_window.activateWindow()

            self.logger.info("主窗口显示完成")

            # 延迟执行启动任务（在主窗口显示后）
            QTimer.singleShot(100, self.main_window.on_startup_tasks)

            # 运行应用
            return_code = self.app.exec()

            self.logger.info("应用程序正常退出")
            return return_code

        except Exception as e:
            error_msg = f"应用程序运行异常: {e}\n{traceback.format_exc()}"
            print(error_msg)

            # 尝试记录日志
            try:
                if self.logger:
                    self.logger.error(error_msg)
            except:
                pass

            # 显示错误对话框
            if self.app:
                QMessageBox.critical(
                    None,
                    "运行错误",
                    f"程序运行遇到严重错误:\n{str(e)}\n\n请查看日志文件获取详细信息。"
                )
            return 1


def main():
    """主函数"""
    # 设置高DPI支持
    if hasattr(Qt, 'HighDpiScaleFactorRoundingPolicy'):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    # 创建并运行应用
    app = StockMonitorApp()
    sys.exit(app.run())


if __name__ == "__main__":
    main()
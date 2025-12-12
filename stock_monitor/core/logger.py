# -*- coding: utf-8 -*-
"""
日志系统模块
负责系统日志的记录和管理
"""

import logging
import logging.handlers
import sys
from datetime import datetime, timedelta
from pathlib import Path
import traceback
from typing import Optional

from .config import Config


class Logger:
    """日志管理器"""

    def __init__(self):
        self.config = Config()
        self.logger = None
        self._setup_logging()

    def _setup_logging(self):
        """设置日志配置"""
        # 创建日志目录
        log_dir = Path("data/logs")
        log_dir.mkdir(parents=True, exist_ok=True)

        # 创建日志文件名（按日期）
        log_date = datetime.now().strftime("%Y%m%d")
        log_file = log_dir / f"stock_monitor_{log_date}.log"

        # 创建logger
        self.logger = logging.getLogger("StockMonitor")
        self.logger.setLevel(logging.DEBUG)

        # 避免重复添加handler
        if not self.logger.handlers:
            # 控制台handler
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(logging.INFO)
            console_format = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                datefmt='%H:%M:%S'
            )
            console_handler.setFormatter(console_format)
            self.logger.addHandler(console_handler)

            # 文件handler
            file_handler = logging.handlers.RotatingFileHandler(
                log_file,
                maxBytes=10 * 1024 * 1024,  # 10MB
                backupCount=30,
                encoding='utf-8'
            )
            file_handler.setLevel(logging.DEBUG)
            file_format = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(module)s - %(message)s',
                datefmt='%Y-%m-%d %H:%M:%S'
            )
            file_handler.setFormatter(file_format)
            self.logger.addHandler(file_handler)

            # 错误日志handler（单独记录ERROR及以上级别）
            error_handler = logging.handlers.RotatingFileHandler(
                log_dir / f"error_{log_date}.log",
                maxBytes=5 * 1024 * 1024,  # 5MB
                backupCount=30,
                encoding='utf-8'
            )
            error_handler.setLevel(logging.ERROR)
            error_handler.setFormatter(file_format)
            self.logger.addHandler(error_handler)

    def debug(self, message: str, exc_info: bool = False):
        """记录调试日志"""
        if exc_info:
            self.logger.debug(message, exc_info=True)
        else:
            self.logger.debug(message)

        # 同时记录到数据库
        self._log_to_db('DEBUG', message)

    def info(self, message: str):
        """记录信息日志"""
        self.logger.info(message)
        self._log_to_db('INFO', message)

    def warning(self, message: str, exc_info: bool = False):
        """记录警告日志"""
        if exc_info:
            self.logger.warning(message, exc_info=True)
        else:
            self.logger.warning(message)
        self._log_to_db('WARNING', message)

    def error(self, message: str, exc_info: bool = False):
        """记录错误日志"""
        if exc_info:
            self.logger.error(message, exc_info=True)
        else:
            self.logger.error(message)
        self._log_to_db('ERROR', message)

    def critical(self, message: str, exc_info: bool = False):
        """记录严重错误日志"""
        if exc_info:
            self.logger.critical(message, exc_info=True)
        else:
            self.logger.critical(message)
        self._log_to_db('CRITICAL', message)

    def _log_to_db(self, level: str, message: str):
        """将日志记录到数据库"""
        try:
            from .database import Database
            db = Database()
            module_name = traceback.extract_stack()[-3].name if len(traceback.extract_stack()) > 3 else 'unknown'
            db.add_system_log(level, module_name, message)
        except Exception as e:
            # 如果数据库记录失败，至少记录到文件
            self.logger.error(f"记录日志到数据库失败: {e}", exc_info=True)

    def cleanup_old_logs(self, days: int = None):
        """清理旧日志文件"""
        if days is None:
            days = int(self.config.get('log_retention_days', 15))

        log_dir = Path("data/logs")
        if not log_dir.exists():
            return

        cutoff_date = datetime.now() - timedelta(days=days)

        deleted_files = 0
        for log_file in log_dir.glob("*.log"):
            try:
                # 从文件名提取日期
                if log_file.stem.startswith("stock_monitor_"):
                    date_str = log_file.stem.replace("stock_monitor_", "")
                elif log_file.stem.startswith("error_"):
                    date_str = log_file.stem.replace("error_", "")
                else:
                    continue

                file_date = datetime.strptime(date_str[:8], "%Y%m%d")

                if file_date < cutoff_date:
                    log_file.unlink()
                    deleted_files += 1
                    self.info(f"删除旧日志文件: {log_file.name}")

            except Exception as e:
                self.warning(f"处理日志文件失败 {log_file}: {e}")

        # 清理数据库中的旧日志
        try:
            from .database import Database
            db = Database()
            db.cleanup_old_logs(days)
        except Exception as e:
            self.error(f"清理数据库旧日志失败: {e}")

        return deleted_files

    def get_recent_logs(self, days: int = 7, level: str = None) -> list:
        """获取最近日志"""
        try:
            from .database import Database
            db = Database()
            logs = db.get_system_logs(days, level)

            log_list = []
            for log in logs:
                log_list.append({
                    'timestamp': log.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                    'level': log.level,
                    'module': log.module,
                    'message': log.message,
                    'details': log.details
                })

            return log_list

        except Exception as e:
            self.error(f"获取日志失败: {e}")
            return []

    def export_logs_to_csv(self, days: int = 15, output_file: str = None) -> Optional[str]:
        """导出日志到CSV文件"""
        try:
            import pandas as pd

            logs = self.get_recent_logs(days)
            if not logs:
                return None

            df = pd.DataFrame(logs)

            if output_file is None:
                export_dir = Path("data/exports")
                export_dir.mkdir(parents=True, exist_ok=True)
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = export_dir / f"logs_export_{timestamp}.csv"

            df.to_csv(output_file, index=False, encoding='utf-8-sig')

            self.info(f"日志导出完成: {output_file}")
            return str(output_file)

        except Exception as e:
            self.error(f"导出日志失败: {e}")
            return None


def setup_logger() -> Logger:
    """设置并返回日志管理器"""
    return Logger()


# 全局日志实例
logger: Optional[Logger] = None


def get_logger() -> Logger:
    """获取全局日志实例"""
    global logger
    if logger is None:
        logger = setup_logger()
    return logger
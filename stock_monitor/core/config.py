# -*- coding: utf-8 -*-
"""
配置管理模块
负责系统配置的读取、保存和管理
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from ..utils.helpers import Singleton
from .logger import get_logger


@Singleton
class Config:
    """配置管理器"""

    def __init__(self):
        self.config_file = Path("data/config.json")
        self.config_file.parent.mkdir(parents=True, exist_ok=True)
        self.logger = get_logger()
        self._config = {}
        self._load_config()

    def _load_config(self):
        """加载配置文件"""
        try:
            if self.config_file.exists():
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
            else:
                self._config = self._get_default_config()
                self._save_config()

            self.logger.info(f"配置文件加载完成: {self.config_file}")

        except Exception as e:
            self.logger.error(f"加载配置文件失败: {e}")
            self._config = self._get_default_config()

    def _get_default_config(self) -> Dict[str, Any]:
        """获取默认配置"""
        return {
            # 系统配置
            'version': '1.0.0',
            'last_startup': datetime.now().isoformat(),

            # 数据源配置
            'tushare_token': '',
            'data_source_priority': ['tushare', 'akshare'],
            'default_kline_days': 365,
            'retry_count': 3,
            'consecutive_fail_stop': 5,

            # 交易配置
            'strategy': 'five_day_cross',
            'ma_short': 5,
            'ma_long': 10,
            'stop_loss_type': 'percentage',
            'stop_loss_value': 10.0,
            'take_profit_type': 'percentage',
            'take_profit_value': 20.0,
            'max_consecutive_losses': 3,

            # 手续费配置
            'commission_rate': 0.0005,
            'stamp_tax_rate': 0.0001,
            'min_commission': 5.0,

            # 定时任务配置
            'auto_update': True,
            'update_time': '16:00',
            'auto_trade': True,
            'trade_delay': 1,

            # 邮件配置
            'email_enabled': False,
            'smtp_server': '',
            'smtp_port': 25,
            'email_sender': '',
            'email_password': '',
            'email_receiver': '',
            'email_report_time': '19:00',
            'email_ssl': False,

            # 界面配置
            'theme': 'light',
            'kline_display_days': 100,
            'chart_style': 'yahoo',

            # 数据管理配置
            'auto_clean_kline': False,
            'kline_retention_days': 730,
            'backup_enabled': True,
            'backup_frequency': 'weekly',
            'backup_retention_days': 30,
            'backup_location': 'local',
            'log_retention_days': 15,

            # 系统功能
            'auto_start': False,
            'check_data_on_startup': True,
            'notify_on_error': True,

            # 筛选配置
            'filter_stocks_with_position': False,
            'filter_stocks_with_signal': False,
            'filter_stocks_status': 'all',

            # 其他配置
            'last_data_update': '',
            'last_backup': '',
            'last_email_report': ''
        }

    def _save_config(self):
        """保存配置文件"""
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, ensure_ascii=False, indent=2)

            self.logger.debug(f"配置文件已保存: {self.config_file}")

        except Exception as e:
            self.logger.error(f"保存配置文件失败: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        return self._config.get(key, default)

    def set(self, key: str, value: Any, save: bool = True):
        """设置配置值"""
        self._config[key] = value
        if save:
            self._save_config()

    def update(self, config_dict: Dict[str, Any], save: bool = True):
        """批量更新配置"""
        self._config.update(config_dict)
        if save:
            self._save_config()

    def get_all(self) -> Dict[str, Any]:
        """获取所有配置"""
        return self._config.copy()

    def save(self):
        """保存配置到文件"""
        self._save_config()

    def reset_to_defaults(self):
        """重置为默认配置"""
        self._config = self._get_default_config()
        self._save_config()
        self.logger.info("配置已重置为默认值")

    def validate(self) -> Dict[str, str]:
        """验证配置有效性，返回错误信息"""
        errors = {}

        # 检查必要配置
        required_fields = ['tushare_token']
        for field in required_fields:
            if not self.get(field):
                errors[field] = f"{field} 不能为空"

        # 检查数值范围
        numeric_fields = {
            'default_kline_days': (1, 2000),
            'retry_count': (1, 10),
            'ma_short': (1, 100),
            'ma_long': (1, 200),
            'commission_rate': (0, 0.1),
            'stamp_tax_rate': (0, 0.1),
            'min_commission': (0, 100),
        }

        for field, (min_val, max_val) in numeric_fields.items():
            value = self.get(field)
            if not isinstance(value, (int, float)):
                errors[field] = f"{field} 必须是数字"
            elif not (min_val <= value <= max_val):
                errors[field] = f"{field} 必须在 {min_val} 到 {max_val} 之间"

        # 检查时间格式
        time_fields = ['update_time', 'email_report_time']
        for field in time_fields:
            value = self.get(field, '')
            if value and not self._is_valid_time(value):
                errors[field] = f"{field} 时间格式无效 (HH:MM)"

        return errors

    def _is_valid_time(self, time_str: str) -> bool:
        """验证时间格式"""
        try:
            from datetime import datetime
            datetime.strptime(time_str, '%H:%M')
            return True
        except ValueError:
            return False

    def get_trading_settings(self) -> Dict[str, Any]:
        """获取交易相关设置"""
        return {
            'strategy': self.get('strategy'),
            'ma_short': self.get('ma_short'),
            'ma_long': self.get('ma_long'),
            'stop_loss_type': self.get('stop_loss_type'),
            'stop_loss_value': self.get('stop_loss_value'),
            'take_profit_type': self.get('take_profit_type'),
            'take_profit_value': self.get('take_profit_value'),
            'max_consecutive_losses': self.get('max_consecutive_losses'),
            'commission_rate': self.get('commission_rate'),
            'stamp_tax_rate': self.get('stamp_tax_rate'),
            'min_commission': self.get('min_commission'),
        }

    def get_data_settings(self) -> Dict[str, Any]:
        """获取数据相关设置"""
        return {
            'tushare_token': self.get('tushare_token'),
            'default_kline_days': self.get('default_kline_days'),
            'retry_count': self.get('retry_count'),
            'consecutive_fail_stop': self.get('consecutive_fail_stop'),
            'auto_update': self.get('auto_update'),
            'update_time': self.get('update_time'),
            'auto_trade': self.get('auto_trade'),
            'trade_delay': self.get('trade_delay'),
        }

    def get_email_settings(self) -> Dict[str, Any]:
        """获取邮件相关设置"""
        return {
            'email_enabled': self.get('email_enabled'),
            'smtp_server': self.get('smtp_server'),
            'smtp_port': self.get('smtp_port'),
            'email_sender': self.get('email_sender'),
            'email_password': self.get('email_password'),
            'email_receiver': self.get('email_receiver'),
            'email_report_time': self.get('email_report_time'),
            'email_ssl': self.get('email_ssl'),
        }

    def get_system_settings(self) -> Dict[str, Any]:
        """获取系统相关设置"""
        return {
            'theme': self.get('theme'),
            'kline_display_days': self.get('kline_display_days'),
            'auto_start': self.get('auto_start'),
            'backup_enabled': self.get('backup_enabled'),
            'backup_frequency': self.get('backup_frequency'),
            'backup_retention_days': self.get('backup_retention_days'),
            'backup_location': self.get('backup_location'),
            'log_retention_days': self.get('log_retention_days'),
            'auto_clean_kline': self.get('auto_clean_kline'),
            'kline_retention_days': self.get('kline_retention_days'),
        }

    def update_last_data_update(self):
        """更新最后数据更新时间"""
        self.set('last_data_update', datetime.now().isoformat())

    def update_last_backup(self):
        """更新最后备份时间"""
        self.set('last_backup', datetime.now().isoformat())

    def update_last_email_report(self):
        """更新最后邮件报告时间"""
        self.set('last_email_report', datetime.now().isoformat())

    def is_trading_day(self) -> bool:
        """判断是否为交易日"""
        # 这里可以调用数据源判断，暂时简单实现
        # TODO: 实现交易日判断逻辑
        from datetime import datetime
        weekday = datetime.now().weekday()
        return weekday < 5  # 周一到周五

    def should_update_data(self) -> bool:
        """判断是否应该更新数据"""
        if not self.get('auto_update'):
            return False

        if not self.is_trading_day():
            return False

        # 检查是否在更新时间内
        update_time = self.get('update_time', '16:00')
        current_time = datetime.now().strftime('%H:%M')

        # 简单判断，实际应该考虑时间范围
        return current_time >= update_time
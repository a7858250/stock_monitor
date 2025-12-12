# -*- coding: utf-8 -*-
"""
数据验证模块
提供各种数据验证函数
"""

import re
from datetime import datetime, date
from typing import Dict, List, Tuple, Optional, Any
import pandas as pd

from .helpers import validate_stock_code, is_valid_email


def validate_config(config: Dict) -> Tuple[bool, List[str]]:
    """
    验证配置数据

    Args:
        config: 配置字典

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    # 必要字段检查
    required_fields = ['tushare_token']
    for field in required_fields:
        if field not in config or not config[field]:
            errors.append(f"缺少必要字段: {field}")

    # 数值字段范围检查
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
        if field in config:
            value = config[field]
            if not isinstance(value, (int, float)):
                errors.append(f"{field} 必须是数字")
            elif not (min_val <= value <= max_val):
                errors.append(f"{field} 必须在 {min_val} 到 {max_val} 之间")

    # 时间格式检查
    time_fields = ['update_time', 'email_report_time']
    for field in time_fields:
        if field in config and config[field]:
            if not _is_valid_time(config[field]):
                errors.append(f"{field} 时间格式无效 (HH:MM)")

    # 邮箱配置检查
    if config.get('email_enabled', False):
        if not config.get('smtp_server'):
            errors.append("启用邮件功能需要设置SMTP服务器")
        if not config.get('email_sender'):
            errors.append("需要设置发件邮箱")
        if not config.get('email_receiver'):
            errors.append("需要设置收件邮箱")

        sender = config.get('email_sender', '')
        receiver = config.get('email_receiver', '')

        if sender and not is_valid_email(sender):
            errors.append("发件邮箱格式无效")
        if receiver and not is_valid_email(receiver):
            errors.append("收件邮箱格式无效")

    return len(errors) == 0, errors


def validate_stock_data(stock_data: Dict) -> Tuple[bool, List[str]]:
    """
    验证股票数据

    Args:
        stock_data: 股票数据

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    # 检查股票代码
    code = stock_data.get('code', '')
    if not code:
        errors.append("股票代码不能为空")
    elif not validate_stock_code(code):
        errors.append(f"股票代码格式无效: {code}")

    # 检查股票名称
    name = stock_data.get('name', '')
    if not name or not isinstance(name, str):
        errors.append("股票名称不能为空")
    elif len(name) > 50:
        errors.append("股票名称过长（最大50字符）")

    # 检查数据源
    data_source = stock_data.get('data_source', '')
    if data_source and data_source not in ['tushare', 'akshare', 'unknown']:
        errors.append(f"未知的数据源: {data_source}")

    return len(errors) == 0, errors


def validate_trade_data(trade_data: Dict) -> Tuple[bool, List[str]]:
    """
    验证交易数据

    Args:
        trade_data: 交易数据

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    # 必要字段检查
    required_fields = ['account_id', 'type', 'price', 'quantity', 'amount']
    for field in required_fields:
        if field not in trade_data or trade_data[field] is None:
            errors.append(f"缺少必要字段: {field}")

    # 类型检查
    trade_type = trade_data.get('type', '')
    if trade_type not in ['buy', 'sell']:
        errors.append(f"无效的交易类型: {trade_type}")

    # 数值检查
    price = trade_data.get('price', 0)
    quantity = trade_data.get('quantity', 0)
    amount = trade_data.get('amount', 0)

    if not isinstance(price, (int, float)) or price <= 0:
        errors.append("价格必须是正数")

    if not isinstance(quantity, int) or quantity <= 0:
        errors.append("数量必须是正整数")

    if not isinstance(amount, (int, float)) or amount <= 0:
        errors.append("金额必须是正数")

    # 账户ID格式检查
    account_id = trade_data.get('account_id', '')
    if account_id and '_' not in account_id:
        errors.append(f"账户ID格式无效: {account_id}")

    return len(errors) == 0, errors


def validate_kline_data(kline_data: List[Dict]) -> Tuple[bool, List[str]]:
    """
    验证K线数据

    Args:
        kline_data: K线数据列表

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    if not kline_data:
        errors.append("K线数据为空")
        return False, errors

    for i, data in enumerate(kline_data):
        # 检查必要字段
        required_fields = ['date', 'open', 'high', 'low', 'close', 'volume']
        for field in required_fields:
            if field not in data:
                errors.append(f"第{i + 1}条数据缺少字段: {field}")

        # 检查价格有效性
        open_price = data.get('open', 0)
        high_price = data.get('high', 0)
        low_price = data.get('low', 0)
        close_price = data.get('close', 0)
        volume = data.get('volume', 0)

        if high_price < low_price:
            errors.append(f"第{i + 1}条数据: 最高价低于最低价")

        if not (low_price <= close_price <= high_price):
            errors.append(f"第{i + 1}条数据: 收盘价不在最高最低价范围内")

        if not (low_price <= open_price <= high_price):
            errors.append(f"第{i + 1}条数据: 开盘价不在最高最低价范围内")

        if volume < 0:
            errors.append(f"第{i + 1}条数据: 成交量为负")

        # 检查日期格式
        date_value = data.get('date')
        if date_value:
            if isinstance(date_value, str):
                try:
                    datetime.strptime(date_value, '%Y-%m-%d')
                except ValueError:
                    errors.append(f"第{i + 1}条数据: 日期格式无效")
            elif not isinstance(date_value, (date, datetime)):
                errors.append(f"第{i + 1}条数据: 日期类型无效")

    return len(errors) == 0, errors


def validate_account_data(account_data: Dict) -> Tuple[bool, List[str]]:
    """
    验证账户数据

    Args:
        account_data: 账户数据

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    # 必要字段检查
    required_fields = ['account_id', 'stock_code']
    for field in required_fields:
        if field not in account_data or not account_data[field]:
            errors.append(f"缺少必要字段: {field}")

    # 账户ID格式检查
    account_id = account_data.get('account_id', '')
    if account_id and '_' not in account_id:
        errors.append(f"账户ID格式无效: {account_id}")

    # 股票代码检查
    stock_code = account_data.get('stock_code', '')
    if stock_code and not validate_stock_code(stock_code):
        errors.append(f"股票代码格式无效: {stock_code}")

    # 余额检查
    balance = account_data.get('balance', 0)
    if not isinstance(balance, (int, float)):
        errors.append("余额必须是数字")
    elif balance < 0:
        errors.append("余额不能为负")

    # 状态检查
    status = account_data.get('status', '')
    if status and status not in ['running', 'paused', 'closed']:
        errors.append(f"无效的账户状态: {status}")

    return len(errors) == 0, errors


def validate_email_settings(settings: Dict) -> Tuple[bool, List[str]]:
    """
    验证邮箱设置

    Args:
        settings: 邮箱设置

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    enabled = settings.get('enabled', False)
    if not enabled:
        return True, errors  # 未启用时不验证

    # SMTP服务器检查
    smtp_server = settings.get('smtp_server', '')
    if not smtp_server:
        errors.append("SMTP服务器不能为空")

    # 端口检查
    smtp_port = settings.get('smtp_port', 25)
    if not isinstance(smtp_port, int) or not (1 <= smtp_port <= 65535):
        errors.append("SMTP端口无效")

    # 邮箱地址检查
    sender = settings.get('sender', '')
    receiver = settings.get('receiver', '')

    if not sender:
        errors.append("发件邮箱不能为空")
    elif not is_valid_email(sender):
        errors.append("发件邮箱格式无效")

    if not receiver:
        errors.append("收件邮箱不能为空")
    elif not is_valid_email(receiver):
        errors.append("收件邮箱格式无效")

    # 时间格式检查
    report_time = settings.get('report_time', '19:00')
    if not _is_valid_time(report_time):
        errors.append("报告时间格式无效 (HH:MM)")

    return len(errors) == 0, errors


def _is_valid_time(time_str: str) -> bool:
    """验证时间格式"""
    pattern = r'^([0-1]?[0-9]|2[0-3]):([0-5][0-9])$'
    return bool(re.match(pattern, time_str))


def validate_position_data(position_data: Dict) -> Tuple[bool, List[str]]:
    """
    验证持仓数据

    Args:
        position_data: 持仓数据

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    # 必要字段检查
    required_fields = ['account_id', 'stock_code', 'quantity', 'cost_price']
    for field in required_fields:
        if field not in position_data or position_data[field] is None:
            errors.append(f"缺少必要字段: {field}")

    # 数量检查
    quantity = position_data.get('quantity', 0)
    if not isinstance(quantity, int):
        errors.append("持仓数量必须是整数")
    elif quantity < 0:
        errors.append("持仓数量不能为负")
    elif quantity > 0 and quantity % 100 != 0:
        errors.append("持仓数量必须是100的整数倍")

    # 价格检查
    cost_price = position_data.get('cost_price', 0)
    current_price = position_data.get('current_price', 0)

    if not isinstance(cost_price, (int, float)) or cost_price < 0:
        errors.append("成本价必须是非负数")

    if current_price and (not isinstance(current_price, (int, float)) or current_price < 0):
        errors.append("当前价必须是非负数")

    return len(errors) == 0, errors


def validate_import_file(file_path: str) -> Tuple[bool, List[str]]:
    """
    验证导入文件

    Args:
        file_path: 文件路径

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    import os
    from pathlib import Path

    path = Path(file_path)

    # 检查文件是否存在
    if not path.exists():
        errors.append("文件不存在")
        return False, errors

    # 检查文件大小
    file_size = path.stat().st_size
    max_size = 10 * 1024 * 1024  # 10MB
    if file_size > max_size:
        errors.append(f"文件过大（最大10MB）")

    # 检查文件类型
    allowed_extensions = ['.txt', '.csv', '.xlsx', '.xls']
    if path.suffix.lower() not in allowed_extensions:
        errors.append(f"不支持的文件类型，支持: {', '.join(allowed_extensions)}")

    return len(errors) == 0, errors


def validate_date_range(start_date: str, end_date: str) -> Tuple[bool, List[str]]:
    """
    验证日期范围

    Args:
        start_date: 开始日期 (YYYY-MM-DD)
        end_date: 结束日期 (YYYY-MM-DD)

    Returns:
        (是否有效, 错误信息列表)
    """
    errors = []

    try:
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        end = datetime.strptime(end_date, '%Y-%m-%d').date()

        if start > end:
            errors.append("开始日期不能晚于结束日期")

        if start < date(1990, 1, 1):
            errors.append("开始日期不能早于1990-01-01")

        if end > date.today():
            errors.append("结束日期不能晚于今天")

    except ValueError as e:
        errors.append(f"日期格式无效: {str(e)}")

    return len(errors) == 0, errors
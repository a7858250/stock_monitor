# -*- coding: utf-8 -*-
"""
辅助函数模块
提供各种通用辅助函数
"""

import time
import random
import re
from datetime import datetime, date, timedelta
from typing import Any, List, Dict, Optional, Callable, TypeVar, Union
from functools import wraps
from pathlib import Path
import pandas as pd
import numpy as np


class Singleton:
    """单例模式装饰器"""
    _instances = {}

    def __new__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super(Singleton, cls).__new__(cls)
        return cls._instances[cls]


T = TypeVar('T')


def retry_with_backoff(max_retries: int = 3, backoff_factor: float = 1.0,
                       exceptions: tuple = (Exception,)):
    """
    带退避的重试装饰器

    Args:
        max_retries: 最大重试次数
        backoff_factor: 退避因子
        exceptions: 需要重试的异常类型
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            retries = 0
            while retries <= max_retries:
                try:
                    return func(*args, **kwargs)
                except exceptions as e:
                    retries += 1
                    if retries > max_retries:
                        raise

                    # 计算退避时间
                    backoff_time = backoff_factor * (2 ** (retries - 1)) + random.uniform(0, 0.1)

                    # 记录日志
                    import logging
                    logger = logging.getLogger(func.__module__)
                    logger.warning(f"重试 {func.__name__} 第 {retries} 次，等待 {backoff_time:.2f} 秒...")

                    time.sleep(backoff_time)
            return func(*args, **kwargs)

        return wrapper

    return decorator


def format_number(value: float, decimals: int = 2, auto_truncate: bool = True) -> str:
    """
    格式化数字

    Args:
        value: 数值
        decimals: 小数位数
        auto_truncate: 是否自动去除多余的0

    Returns:
        格式化后的字符串
    """
    if value is None:
        return ""

    try:
        # 处理NaN和Infinity
        if pd.isna(value):
            return ""

        # 格式化为指定小数位数
        formatted = f"{value:.{decimals}f}"

        # 自动去除多余的0
        if auto_truncate:
            if '.' in formatted:
                formatted = formatted.rstrip('0').rstrip('.')

        return formatted
    except (ValueError, TypeError):
        return str(value)


def format_date(dt: Union[date, datetime, str], format_str: str = "%Y-%m-%d") -> str:
    """
    格式化日期

    Args:
        dt: 日期对象或字符串
        format_str: 格式字符串

    Returns:
        格式化后的日期字符串
    """
    if not dt:
        return ""

    try:
        if isinstance(dt, str):
            # 尝试解析常见格式
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y%m%d", "%d/%m/%Y"]:
                try:
                    dt_obj = datetime.strptime(dt, fmt)
                    return dt_obj.strftime(format_str)
                except ValueError:
                    continue
            return dt

        elif isinstance(dt, (date, datetime)):
            return dt.strftime(format_str)

        else:
            return str(dt)

    except Exception:
        return str(dt)


def format_time(dt: Union[datetime, str], format_str: str = "%H:%M:%S") -> str:
    """
    格式化时间

    Args:
        dt: 时间对象或字符串
        format_str: 格式字符串

    Returns:
        格式化后的时间字符串
    """
    if not dt:
        return ""

    try:
        if isinstance(dt, str):
            # 尝试解析常见格式
            for fmt in ["%H:%M:%S", "%H:%M", "%I:%M %p"]:
                try:
                    dt_obj = datetime.strptime(dt, fmt)
                    return dt_obj.strftime(format_str)
                except ValueError:
                    continue
            return dt

        elif isinstance(dt, datetime):
            return dt.strftime(format_str)

        else:
            return str(dt)

    except Exception:
        return str(dt)


def format_currency(value: float, symbol: str = "¥", decimals: int = 2) -> str:
    """
    格式化货币

    Args:
        value: 金额
        symbol: 货币符号
        decimals: 小数位数

    Returns:
        格式化后的货币字符串
    """
    if value is None:
        return f"{symbol}0.00"

    try:
        formatted = format_number(value, decimals)
        return f"{symbol}{formatted}"
    except (ValueError, TypeError):
        return f"{symbol}0.00"


def calculate_percentage(part: float, whole: float, decimals: int = 2) -> float:
    """
    计算百分比

    Args:
        part: 部分值
        whole: 总值
        decimals: 小数位数

    Returns:
        百分比值
    """
    if whole == 0:
        return 0.0

    percentage = (part / whole) * 100
    return round(percentage, decimals)


def validate_stock_code(code: str) -> bool:
    """
    验证股票代码格式

    Args:
        code: 股票代码

    Returns:
        是否有效
    """
    if not code or not isinstance(code, str):
        return False

    # 沪深A股代码：6位数字
    pattern = r'^[0-9]{6}$'
    if not re.match(pattern, code):
        return False

    # 检查市场前缀
    market_prefix = code[:2]
    valid_prefixes = ['00', '30', '60', '68']  # 00:深主板, 30:创业板, 60:沪主板, 68:科创板

    return market_prefix in valid_prefixes


def parse_stock_list_file(file_path: str) -> List[str]:
    """
    解析股票列表文件

    Args:
        file_path: 文件路径

    Returns:
        股票代码列表
    """
    try:
        path = Path(file_path)
        if not path.exists():
            return []

        stocks = []

        # 根据文件类型解析
        if path.suffix.lower() == '.txt':
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and validate_stock_code(line):
                        stocks.append(line)

        elif path.suffix.lower() == '.csv':
            df = pd.read_csv(path)
            for col in df.columns:
                for value in df[col].dropna():
                    code = str(value).strip()
                    if validate_stock_code(code):
                        stocks.append(code)

        elif path.suffix.lower() in ['.xlsx', '.xls']:
            df = pd.read_excel(path)
            for col in df.columns:
                for value in df[col].dropna():
                    code = str(value).strip()
                    if validate_stock_code(code):
                        stocks.append(code)

        # 去重
        stocks = list(set(stocks))

        return stocks

    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"解析股票列表文件失败 {file_path}: {e}")
        return []


def is_valid_email(email: str) -> bool:
    """
    验证邮箱格式

    Args:
        email: 邮箱地址

    Returns:
        是否有效
    """
    if not email:
        return False

    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, email))


def get_working_days(start_date: date, end_date: date) -> List[date]:
    """
    获取工作日列表（简化版，实际应使用交易日历）

    Args:
        start_date: 开始日期
        end_date: 结束日期

    Returns:
        工作日列表
    """
    days = []
    current = start_date

    while current <= end_date:
        # 周一到周五为工作日
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)

    return days


def calculate_moving_average(prices: List[float], period: int) -> List[Optional[float]]:
    """
    计算移动平均线

    Args:
        prices: 价格列表
        period: 周期

    Returns:
        移动平均线列表
    """
    if len(prices) < period:
        return [None] * len(prices)

    ma = []
    for i in range(len(prices)):
        if i < period - 1:
            ma.append(None)
        else:
            ma.append(sum(prices[i - period + 1:i + 1]) / period)

    return ma


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """
    安全除法，避免除零错误

    Args:
        numerator: 分子
        denominator: 分母
        default: 默认值

    Returns:
        除法结果
    """
    if denominator == 0:
        return default
    return numerator / denominator


def generate_account_id(stock_code: str, suffix: str = "ZH") -> str:
    """
    生成账户ID

    Args:
        stock_code: 股票代码
        suffix: 后缀

    Returns:
        账户ID
    """
    return f"{stock_code}_{suffix}"


def get_file_size_string(size_bytes: int) -> str:
    """
    获取文件大小字符串表示

    Args:
        size_bytes: 文件大小（字节）

    Returns:
        格式化的大小字符串
    """
    if size_bytes < 1024:
        return f"{size_bytes}B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f}KB"
    elif size_bytes < 1024 * 1024 * 1024:
        return f"{size_bytes / (1024 * 1024):.1f}MB"
    else:
        return f"{size_bytes / (1024 * 1024 * 1024):.1f}GB"


def create_directory_if_not_exists(directory_path: str) -> bool:
    """
    如果目录不存在则创建

    Args:
        directory_path: 目录路径

    Returns:
        是否成功
    """
    try:
        path = Path(directory_path)
        path.mkdir(parents=True, exist_ok=True)
        return True
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"创建目录失败 {directory_path}: {e}")
        return False


def clean_filename(filename: str) -> str:
    """
    清理文件名，移除非法字符

    Args:
        filename: 原始文件名

    Returns:
        清理后的文件名
    """
    # 移除Windows文件名中的非法字符
    illegal_chars = r'[<>:"/\\|?*\x00-\x1f]'
    cleaned = re.sub(illegal_chars, '_', filename)

    # 限制长度
    max_length = 255
    if len(cleaned) > max_length:
        name, ext = os.path.splitext(cleaned)
        cleaned = name[:max_length - len(ext)] + ext

    return cleaned


def get_color_for_profit_loss(value: float) -> str:
    """
    根据盈亏值获取颜色

    Args:
        value: 盈亏值

    Returns:
        颜色代码
    """
    if value > 0:
        return "#ff4444"  # 红色表示盈利
    elif value < 0:
        return "#44ff44"  # 绿色表示亏损
    else:
        return "#cccccc"  # 灰色表示无盈亏


def format_duration(seconds: int) -> str:
    """
    格式化持续时间

    Args:
        seconds: 秒数

    Returns:
        格式化的时间字符串
    """
    if seconds < 60:
        return f"{seconds}秒"
    elif seconds < 3600:
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes}分{seconds}秒"
    else:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        return f"{hours}小时{minutes}分"
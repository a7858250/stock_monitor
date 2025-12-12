# -*- coding: utf-8 -*-
"""
数据获取模块
负责从Tushare和Akshare获取股票数据
"""

import time
import traceback
from datetime import datetime, timedelta, date
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd
import numpy as np

from .logger import get_logger
from .config import Config
from ..utils.helpers import retry_with_backoff


class DataFetcher:
    """数据获取管理器"""

    def __init__(self):
        self.logger = get_logger()
        self.config = Config()
        self.tushare_token = self.config.get('tushare_token', '')

        # 初始化数据源
        self._init_data_sources()

        # 请求统计
        self.request_count = 0
        self.last_request_time = datetime.now()
        self.api_limits = {
            'tushare': {
                'daily_limits': 500,  # 每日限制
                'minute_limits': 50,  # 每分钟限制
                'last_reset': datetime.now()
            }
        }

    def _init_data_sources(self):
        """初始化数据源"""
        self.tushare_available = False
        self.akshare_available = False

        # 检查Tushare
        try:
            import tushare as ts
            if self.tushare_token:
                ts.set_token(self.tushare_token)
                self.pro = ts.pro_api()
                self.tushare_available = True
                self.logger.info("Tushare数据源初始化成功")
            else:
                self.logger.warning("未设置Tushare Token，Tushare数据源不可用")
        except Exception as e:
            self.logger.error(f"Tushare初始化失败: {e}")

        # 检查Akshare
        try:
            import akshare as ak
            self.ak = ak
            self.akshare_available = True
            self.logger.info("Akshare数据源初始化成功")
        except Exception as e:
            self.logger.error(f"Akshare初始化失败: {e}")

    def check_api_limit(self, source: str = 'tushare') -> Tuple[bool, int]:
        """
        检查API限制

        Args:
            source: 数据源

        Returns:
            (是否需要等待, 等待秒数)
        """
        if source not in self.api_limits:
            return False, 0

        limits = self.api_limits[source]
        now = datetime.now()

        # 检查每分钟限制
        if (now - limits.get('last_reset', now)).seconds < 60:
            if self.request_count >= limits['minute_limits']:
                wait_time = 60 - (now - limits['last_reset']).seconds
                return True, wait_time
        else:
            # 重置计数器
            limits['last_reset'] = now
            self.request_count = 0

        return False, 0

    def wait_for_api_limit(self, source: str = 'tushare', progress_callback=None):
        """等待API限制解除"""
        need_wait, wait_time = self.check_api_limit(source)

        if need_wait and wait_time > 0:
            self.logger.warning(f"触发{source}接口限制，等待{wait_time}秒...")

            if progress_callback:
                progress_callback(f"接口限制，等待 {wait_time} 秒后重试...", True)

            for i in range(wait_time, 0, -1):
                if progress_callback:
                    progress_callback(f"接口限制，等待 {i} 秒后重试...", True)
                time.sleep(1)

            if progress_callback:
                progress_callback("等待完成，继续获取数据...", False)

            self.logger.info(f"API限制等待完成")

    @retry_with_backoff(max_retries=3, backoff_factor=2)
    def get_stock_basic_info(self, stock_code: str) -> Dict[str, Any]:
        """
        获取股票基本信息

        Args:
            stock_code: 股票代码

        Returns:
            股票基本信息
        """
        try:
            stock_name = None

            # 先尝试从Tushare获取
            if self.tushare_available:
                try:
                    df = self.pro.query('stock_basic',
                                        fields='ts_code,symbol,name,area,industry,market,list_date',
                                        ts_code=f"{stock_code}.SZ" if stock_code.startswith(
                                            '0') else f"{stock_code}.SH")

                    if not df.empty:
                        stock_name = df.iloc[0]['name']
                        self.logger.debug(f"从Tushare获取股票名称: {stock_code} -> {stock_name}")
                except Exception as e:
                    self.logger.warning(f"Tushare获取股票名称失败 {stock_code}: {e}")

            # 如果Tushare失败，尝试Akshare
            if not stock_name and self.akshare_available:
                try:
                    # 通过Akshare获取股票列表
                    df = self.ak.stock_info_a_code_name()
                    if not df.empty:
                        # 查找对应代码的股票
                        match = df[df['code'] == stock_code]
                        if not match.empty:
                            stock_name = match.iloc[0]['name']
                            self.logger.debug(f"从Akshare获取股票名称: {stock_code} -> {stock_name}")
                except Exception as e:
                    self.logger.warning(f"Akshare获取股票名称失败 {stock_code}: {e}")

            return {
                'code': stock_code,
                'name': stock_name or stock_code,
                'data_source': 'tushare' if stock_name else 'akshare' if stock_name else 'unknown'
            }

        except Exception as e:
            self.logger.error(f"获取股票基本信息失败 {stock_code}: {e}")
            raise

    @retry_with_backoff(max_retries=3, backoff_factor=2)
    def get_kline_data(self, stock_code: str, start_date: str = None,
                       end_date: str = None, interval: str = 'day') -> List[Dict]:
        """
        获取K线数据

        Args:
            stock_code: 股票代码
            start_date: 开始日期 (YYYYMMDD)
            end_date: 结束日期 (YYYYMMDD)
            interval: 周期 (day/week/month)

        Returns:
            K线数据列表
        """
        try:
            # 检查API限制
            self.wait_for_api_limit('tushare')

            # 设置默认日期
            if not end_date:
                end_date = datetime.now().strftime('%Y%m%d')
            if not start_date:
                # 默认获取一年数据
                start_date = (datetime.now() - timedelta(days=365)).strftime('%Y%m%d')

            kline_data = []

            # 从Tushare获取数据
            if self.tushare_available:
                try:
                    # 构造Tushare代码格式
                    ts_code = f"{stock_code}.SZ" if stock_code.startswith('0') else f"{stock_code}.SH"

                    # 获取日线数据
                    if interval == 'day':
                        df = self.pro.daily(ts_code=ts_code,
                                            start_date=start_date,
                                            end_date=end_date)

                    # 获取周线数据
                    elif interval == 'week':
                        df = self.pro.weekly(ts_code=ts_code,
                                             start_date=start_date,
                                             end_date=end_date)

                    # 获取月线数据
                    elif interval == 'month':
                        df = self.pro.monthly(ts_code=ts_code,
                                              start_date=start_date,
                                              end_date=end_date)
                    else:
                        raise ValueError(f"不支持的周期: {interval}")

                    if not df.empty:
                        # 转换为统一格式
                        for _, row in df.iterrows():
                            kline_data.append({
                                'date': datetime.strptime(row['trade_date'], '%Y%m%d').date(),
                                'open': float(row['open']),
                                'high': float(row['high']),
                                'low': float(row['low']),
                                'close': float(row['close']),
                                'volume': float(row['vol']),
                                'amount': float(row.get('amount', 0))
                            })

                        # 按日期升序排序
                        kline_data.sort(key=lambda x: x['date'])

                        self.request_count += 1
                        self.logger.info(f"从Tushare获取{interval}线数据: {stock_code}, 数据条数: {len(kline_data)}")

                except Exception as e:
                    self.logger.error(f"Tushare获取K线数据失败 {stock_code}: {e}")
                    raise

            # 如果Tushare失败且需要回退到Akshare
            if not kline_data and self.akshare_available:
                try:
                    # 这里实现Akshare的获取逻辑
                    # 注意：Akshare的接口可能不同，需要根据实际情况调整
                    self.logger.warning(f"Akshare获取K线数据暂未实现: {stock_code}")

                except Exception as e:
                    self.logger.error(f"Akshare获取K线数据失败 {stock_code}: {e}")
                    raise

            return kline_data

        except Exception as e:
            self.logger.error(f"获取K线数据失败 {stock_code}: {e}")
            raise

    @retry_with_backoff(max_retries=3, backoff_factor=2)
    def get_stock_list(self, market: str = None) -> List[Dict]:
        """
        获取股票列表

        Args:
            market: 市场类型 (SH/SZ)

        Returns:
            股票列表
        """
        try:
            stock_list = []

            # 检查API限制
            self.wait_for_api_limit('tushare')

            # 从Tushare获取
            if self.tushare_available:
                try:
                    fields = 'ts_code,symbol,name,area,industry,market,list_date'

                    if market:
                        df = self.pro.query('stock_basic',
                                            fields=fields,
                                            market=market)
                    else:
                        df = self.pro.query('stock_basic',
                                            fields=fields)

                    if not df.empty:
                        for _, row in df.iterrows():
                            # 提取股票代码（去掉市场后缀）
                            code = row['symbol']
                            stock_list.append({
                                'code': code,
                                'name': row['name'],
                                'ts_code': row['ts_code'],
                                'market': row['market'],
                                'industry': row['industry'],
                                'list_date': row['list_date']
                            })

                        self.request_count += 1
                        self.logger.info(f"从Tushare获取股票列表: {len(stock_list)} 只股票")

                except Exception as e:
                    self.logger.error(f"Tushare获取股票列表失败: {e}")
                    raise

            return stock_list

        except Exception as e:
            self.logger.error(f"获取股票列表失败: {e}")
            raise

    def get_incremental_data(self, stock_code: str, last_date: date = None,
                             interval: str = 'day') -> List[Dict]:
        """
        获取增量数据

        Args:
            stock_code: 股票代码
            last_date: 最后已有数据的日期
            interval: 周期

        Returns:
            增量K线数据
        """
        try:
            if last_date:
                # 从最后日期的第二天开始
                start_date = (last_date + timedelta(days=1)).strftime('%Y%m%d')
            else:
                # 如果没有历史数据，获取默认天数的数据
                default_days = self.config.get('default_kline_days', 365)
                start_date = (datetime.now() - timedelta(days=default_days)).strftime('%Y%m%d')

            end_date = datetime.now().strftime('%Y%m%d')

            return self.get_kline_data(stock_code, start_date, end_date, interval)

        except Exception as e:
            self.logger.error(f"获取增量数据失败 {stock_code}: {e}")
            return []

    def calculate_technical_indicators(self, kline_data: List[Dict],
                                       ma_short: int = 5, ma_long: int = 10) -> List[Dict]:
        """
        计算技术指标

        Args:
            kline_data: K线数据
            ma_short: 短期均线周期
            ma_long: 长期均线周期

        Returns:
            添加技术指标后的K线数据
        """
        if not kline_data:
            return []

        # 转换为DataFrame以便计算
        df = pd.DataFrame(kline_data)

        # 计算移动平均线
        df['ma_short'] = df['close'].rolling(window=ma_short).mean()
        df['ma_long'] = df['close'].rolling(window=ma_long).mean()

        # 检测金叉死叉信号
        signals = []
        for i in range(len(df)):
            if i < ma_long:
                signals.append('none')
                continue

            ma_short_val = df.iloc[i]['ma_short']
            ma_long_val = df.iloc[i]['ma_long']
            ma_short_prev = df.iloc[i - 1]['ma_short'] if i > 0 else ma_short_val
            ma_long_prev = df.iloc[i - 1]['ma_long'] if i > 0 else ma_long_val

            if pd.isna(ma_short_val) or pd.isna(ma_long_val):
                signals.append('none')
            elif ma_short_prev <= ma_long_prev and ma_short_val > ma_long_val:
                signals.append('golden_cross')
            elif ma_short_prev >= ma_long_prev and ma_short_val < ma_long_val:
                signals.append('death_cross')
            else:
                signals.append('none')

        df['signal'] = signals

        # 转换回字典列表
        result = []
        for _, row in df.iterrows():
            data = {
                'date': row['date'],
                'open': float(row['open']),
                'high': float(row['high']),
                'low': float(row['low']),
                'close': float(row['close']),
                'volume': float(row['volume']),
                'ma5': float(row['ma_short']) if not pd.isna(row['ma_short']) else None,
                'ma10': float(row['ma_long']) if not pd.isna(row['ma_long']) else None,
                'signal': row['signal']
            }
            result.append(data)

        return result

    def validate_kline_data(self, kline_data: List[Dict]) -> Tuple[bool, List[str]]:
        """
        验证K线数据

        Args:
            kline_data: K线数据

        Returns:
            (是否有效, 错误信息列表)
        """
        errors = []

        if not kline_data:
            errors.append("数据为空")
            return False, errors

        # 检查数据连续性
        dates = [d['date'] for d in kline_data]
        dates.sort()

        for i in range(1, len(dates)):
            days_diff = (dates[i] - dates[i - 1]).days
            if days_diff > 10:  # 允许最多10天的间隔（考虑节假日）
                errors.append(f"数据不连续: {dates[i - 1]} 到 {dates[i]} 间隔 {days_diff} 天")

        # 检查价格有效性
        for i, data in enumerate(kline_data):
            if data['high'] < data['low']:
                errors.append(f"第{i + 1}条数据: 最高价低于最低价")
            if data['close'] < data['low'] or data['close'] > data['high']:
                errors.append(f"第{i + 1}条数据: 收盘价不在最高最低价范围内")
            if data['open'] < data['low'] or data['open'] > data['high']:
                errors.append(f"第{i + 1}条数据: 开盘价不在最高最低价范围内")
            if data['volume'] < 0:
                errors.append(f"第{i + 1}条数据: 成交量为负")

        return len(errors) == 0, errors

    def get_today_data_if_available(self, stock_code: str) -> Optional[Dict]:
        """
        获取今日数据（如果可用）

        Args:
            stock_code: 股票代码

        Returns:
            今日K线数据或None
        """
        try:
            today = datetime.now().strftime('%Y%m%d')
            yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y%m%d')

            # 尝试获取今天的数据
            data = self.get_kline_data(stock_code, start_date=today, end_date=today, interval='day')

            if data:
                return data[0]

            # 如果今天没有数据，可能是非交易日，返回昨天的数据
            data = self.get_kline_data(stock_code, start_date=yesterday, end_date=yesterday, interval='day')

            if data:
                return data[0]

            return None

        except Exception as e:
            self.logger.error(f"获取今日数据失败 {stock_code}: {e}")
            return None

    def check_trading_day(self) -> bool:
        """检查是否为交易日"""
        try:
            today = datetime.now().strftime('%Y%m%d')

            if self.tushare_available:
                try:
                    # 通过获取交易日历来判断
                    df = self.pro.trade_cal(exchange='SSE', start_date=today, end_date=today)
                    if not df.empty:
                        is_open = df.iloc[0]['is_open']
                        return is_open == 1
                except Exception as e:
                    self.logger.warning(f"检查交易日失败: {e}")

            # 默认实现：周一到周五为交易日
            weekday = datetime.now().weekday()
            return weekday < 5  # 0-4为周一到周五

        except Exception as e:
            self.logger.error(f"检查交易日失败: {e}")
            return False

    def get_current_price(self, stock_code: str) -> Optional[float]:
        """
        获取当前价格

        Args:
            stock_code: 股票代码

        Returns:
            当前价格或None
        """
        try:
            today_data = self.get_today_data_if_available(stock_code)
            if today_data:
                return today_data['close']

            # 如果今天没有数据，尝试获取最近的数据
            data = self.get_kline_data(stock_code, interval='day', limit=1)
            if data:
                return data[0]['close']

            return None

        except Exception as e:
            self.logger.error(f"获取当前价格失败 {stock_code}: {e}")
            return None
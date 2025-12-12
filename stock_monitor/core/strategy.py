# -*- coding: utf-8 -*-
"""
交易策略基类模块
定义所有交易策略的通用接口
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple
from datetime import date, datetime

from .logger import get_logger


class TradingStrategy(ABC):
    """交易策略基类"""

    def __init__(self, name: str, description: str = ""):
        """
        初始化策略

        Args:
            name: 策略名称
            description: 策略描述
        """
        self.name = name
        self.description = description
        self.logger = get_logger()
        self.parameters = {}

    @abstractmethod
    def calculate_signals(self, kline_data: List[Dict]) -> Dict[str, any]:
        """
        计算交易信号

        Args:
            kline_data: K线数据列表，按日期升序排列

        Returns:
            信号字典，包含信号类型、价格等信息
        """
        pass

    @abstractmethod
    def should_buy(self, signals: Dict, position: Optional[Dict] = None) -> Tuple[bool, Dict]:
        """
        判断是否应该买入

        Args:
            signals: 信号字典
            position: 当前持仓信息

        Returns:
            (是否买入, 买入详情)
        """
        pass

    @abstractmethod
    def should_sell(self, signals: Dict, position: Dict) -> Tuple[bool, Dict]:
        """
        判断是否应该卖出

        Args:
            signals: 信号字典
            position: 当前持仓信息

        Returns:
            (是否卖出, 卖出详情)
        """
        pass

    @abstractmethod
    def calculate_position_size(self, account_balance: float, price: float) -> int:
        """
        计算持仓数量

        Args:
            account_balance: 账户余额
            price: 当前价格

        Returns:
            应该买入的数量
        """
        pass

    def set_parameters(self, **kwargs):
        """设置策略参数"""
        self.parameters.update(kwargs)
        self.logger.info(f"设置策略参数: {kwargs}")

    def get_parameters(self) -> Dict:
        """获取策略参数"""
        return self.parameters.copy()

    def validate_parameters(self) -> List[str]:
        """验证参数有效性，返回错误信息列表"""
        errors = []
        # 子类应该实现具体的验证逻辑
        return errors

    def on_data_update(self, stock_code: str, kline_data: List[Dict]):
        """数据更新时的回调"""
        pass

    def on_trade_executed(self, trade_result: Dict):
        """交易执行后的回调"""
        pass

    def get_strategy_info(self) -> Dict:
        """获取策略信息"""
        return {
            'name': self.name,
            'description': self.description,
            'parameters': self.parameters,
            'required_data': ['open', 'high', 'low', 'close', 'volume']
        }

    def _calculate_moving_average(self, prices: List[float], period: int) -> List[float]:
        """计算移动平均线"""
        if len(prices) < period:
            return [None] * len(prices)

        ma = []
        for i in range(len(prices)):
            if i < period - 1:
                ma.append(None)
            else:
                ma.append(sum(prices[i - period + 1:i + 1]) / period)

        return ma

    def _detect_cross(self, fast_ma: List[float], slow_ma: List[float]) -> str:
        """
        检测均线交叉

        Args:
            fast_ma: 快速均线列表
            slow_ma: 慢速均线列表

        Returns:
            'golden_cross': 金叉
            'death_cross': 死叉
            'none': 无交叉
        """
        if len(fast_ma) < 2 or len(slow_ma) < 2:
            return 'none'

        # 检查最后两个数据点
        fast_now = fast_ma[-1]
        fast_prev = fast_ma[-2]
        slow_now = slow_ma[-1]
        slow_prev = slow_ma[-2]

        if fast_now is None or fast_prev is None or slow_now is None or slow_prev is None:
            return 'none'

        # 金叉：快速均线上穿慢速均线
        if fast_prev <= slow_prev and fast_now > slow_now:
            return 'golden_cross'

        # 死叉：快速均线下穿慢速均线
        if fast_prev >= slow_prev and fast_now < slow_now:
            return 'death_cross'

        return 'none'

    def _calculate_rsi(self, prices: List[float], period: int = 14) -> List[float]:
        """计算RSI指标"""
        if len(prices) < period + 1:
            return [None] * len(prices)

        deltas = [prices[i] - prices[i - 1] for i in range(1, len(prices))]
        gains = [max(d, 0) for d in deltas]
        losses = [abs(min(d, 0)) for d in deltas]

        avg_gain = sum(gains[:period]) / period
        avg_loss = sum(losses[:period]) / period

        rsi = [None] * (period - 1)

        for i in range(period - 1, len(deltas)):
            if i > period - 1:
                avg_gain = (avg_gain * (period - 1) + gains[i]) / period
                avg_loss = (avg_loss * (period - 1) + losses[i]) / period

            if avg_loss == 0:
                rsi.append(100)
            else:
                rs = avg_gain / avg_loss
                rsi.append(100 - (100 / (1 + rs)))

        # 补齐前面的None值
        while len(rsi) < len(prices):
            rsi.insert(0, None)

        return rsi
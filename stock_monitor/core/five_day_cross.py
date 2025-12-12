# -*- coding: utf-8 -*-
"""
五日金叉死叉策略
实现5日与10日均线交叉的交易策略
"""

from typing import Dict, List, Optional, Tuple
from datetime import date, datetime

from .strategy import TradingStrategy
from .logger import get_logger


class FiveDayCrossStrategy(TradingStrategy):
    """五日金叉死叉策略"""

    def __init__(self):
        """初始化策略"""
        super().__init__(
            name="five_day_cross",
            description="5日与10日均线交叉策略，金叉买入，死叉卖出"
        )

        # 默认参数
        self.parameters = {
            'ma_short': 5,  # 短期均线周期
            'ma_long': 10,  # 长期均线周期
            'stop_loss_type': 'percentage',  # 止损类型: percentage/fixed/none
            'stop_loss_value': 10.0,  # 止损值（百分比或固定金额）
            'take_profit_type': 'percentage',  # 止盈类型: percentage/fixed/none
            'take_profit_value': 20.0,  # 止盈值（百分比或固定金额）
            'max_consecutive_losses': 3,  # 最大连续亏损次数
            'position_size_percent': 100,  # 仓位百分比
            'use_rsi_filter': False,  # 是否使用RSI过滤
            'rsi_period': 14,  # RSI周期
            'rsi_oversold': 30,  # RSI超卖线
            'rsi_overbought': 70,  # RSI超买线
        }

        self.logger = get_logger()

        # 交易状态跟踪
        self.trade_history = []
        self.consecutive_losses = 0

    def calculate_signals(self, kline_data: List[Dict]) -> Dict[str, any]:
        """
        计算交易信号

        Args:
            kline_data: K线数据列表，按日期升序排列

        Returns:
            信号字典
        """
        if not kline_data or len(kline_data) < self.parameters['ma_long']:
            return {
                'signal': 'none',
                'price': 0,
                'date': None,
                'ma_short': 0,
                'ma_long': 0,
                'rsi': None
            }

        # 提取收盘价
        closes = [data['close'] for data in kline_data]

        # 计算均线
        ma_short = self._calculate_moving_average(closes, self.parameters['ma_short'])
        ma_long = self._calculate_moving_average(closes, self.parameters['ma_long'])

        # 计算RSI（如果启用）
        rsi = None
        if self.parameters['use_rsi_filter']:
            rsi_values = self._calculate_rsi(closes, self.parameters['rsi_period'])
            rsi = rsi_values[-1] if rsi_values else None

        # 检测交叉信号
        signal = self._detect_cross(ma_short, ma_long)

        # 使用RSI过滤信号
        if self.parameters['use_rsi_filter'] and rsi is not None:
            if signal == 'golden_cross' and rsi > self.parameters['rsi_overbought']:
                signal = 'none'
                self.logger.debug(f"RSI过滤: 金叉信号被过滤，RSI={rsi:.2f}")
            elif signal == 'death_cross' and rsi < self.parameters['rsi_oversold']:
                signal = 'none'
                self.logger.debug(f"RSI过滤: 死叉信号被过滤，RSI={rsi:.2f}")

        latest_data = kline_data[-1]

        return {
            'signal': signal,
            'price': latest_data['close'],
            'date': latest_data.get('date'),
            'ma_short': ma_short[-1] if ma_short[-1] is not None else 0,
            'ma_long': ma_long[-1] if ma_long[-1] is not None else 0,
            'rsi': rsi,
            'volume': latest_data.get('volume', 0),
            'prev_signal': self._get_previous_signal(kline_data, ma_short, ma_long)
        }

    def should_buy(self, signals: Dict, position: Optional[Dict] = None) -> Tuple[bool, Dict]:
        """
        判断是否应该买入

        Args:
            signals: 信号字典
            position: 当前持仓信息

        Returns:
            (是否买入, 买入详情)
        """
        # 如果有持仓，不重复买入
        if position and position.get('quantity', 0) > 0:
            return False, {'reason': '已有持仓'}

        # 检查是否为金叉信号
        if signals['signal'] != 'golden_cross':
            return False, {'reason': '无金叉信号'}

        # 检查是否达到最大连续亏损限制
        if self.consecutive_losses >= self.parameters['max_consecutive_losses']:
            self.logger.warning(f"达到最大连续亏损限制: {self.consecutive_losses}")
            return False, {'reason': '达到最大连续亏损限制'}

        # 检查价格有效性
        if signals['price'] <= 0:
            return False, {'reason': '无效价格'}

        # 检查信号日期
        if not signals['date'] or signals['date'] < date.today():
            return False, {'reason': '非最新信号'}

        buy_details = {
            'signal': signals['signal'],
            'price': signals['price'],
            'date': signals['date'],
            'ma_short': signals['ma_short'],
            'ma_long': signals['ma_long'],
            'reason': '金叉买入信号'
        }

        return True, buy_details

    def should_sell(self, signals: Dict, position: Dict) -> Tuple[bool, Dict]:
        """
        判断是否应该卖出

        Args:
            signals: 信号字典
            position: 当前持仓信息

        Returns:
            (是否卖出, 卖出详情)
        """
        # 检查是否有持仓
        if not position or position.get('quantity', 0) <= 0:
            return False, {'reason': '无持仓'}

        sell_reason = None
        sell_details = {
            'signal': signals['signal'],
            'price': signals['price'],
            'date': signals['date'],
            'ma_short': signals['ma_short'],
            'ma_long': signals['ma_long'],
            'cost_price': position.get('cost_price', 0),
            'quantity': position.get('quantity', 0)
        }

        # 1. 检查死叉信号
        if signals['signal'] == 'death_cross':
            sell_reason = '死叉卖出信号'

        # 2. 检查止损
        elif self._should_stop_loss(position, signals['price']):
            sell_reason = '触发止损'
            sell_details['stop_loss_type'] = self.parameters['stop_loss_type']
            sell_details['stop_loss_value'] = self.parameters['stop_loss_value']

        # 3. 检查止盈
        elif self._should_take_profit(position, signals['price']):
            sell_reason = '触发止盈'
            sell_details['take_profit_type'] = self.parameters['take_profit_type']
            sell_details['take_profit_value'] = self.parameters['take_profit_value']

        if sell_reason:
            sell_details['reason'] = sell_reason
            return True, sell_details

        return False, {'reason': '无卖出信号'}

    def calculate_position_size(self, account_balance: float, price: float) -> int:
        """
        计算持仓数量

        Args:
            account_balance: 账户余额
            price: 当前价格

        Returns:
            应该买入的数量
        """
        if price <= 0:
            return 0

        # 计算可用资金（按仓位百分比）
        position_percent = self.parameters['position_size_percent'] / 100
        available_amount = account_balance * position_percent

        # 计算可买数量（100股为单位）
        quantity = int(available_amount / (price * 100)) * 100

        # 确保至少可以买1手（100股）
        if quantity < 100:
            return 0

        return quantity

    def _should_stop_loss(self, position: Dict, current_price: float) -> bool:
        """判断是否应该止损"""
        stop_loss_type = self.parameters['stop_loss_type']
        stop_loss_value = self.parameters['stop_loss_value']

        if stop_loss_type == 'none' or current_price <= 0:
            return False

        cost_price = position.get('cost_price', 0)
        if cost_price <= 0:
            return False

        if stop_loss_type == 'percentage':
            # 百分比止损
            loss_percent = (cost_price - current_price) / cost_price * 100
            return loss_percent >= stop_loss_value

        elif stop_loss_type == 'fixed':
            # 固定金额止损
            loss_amount = cost_price - current_price
            return loss_amount >= stop_loss_value

        return False

    def _should_take_profit(self, position: Dict, current_price: float) -> bool:
        """判断是否应该止盈"""
        take_profit_type = self.parameters['take_profit_type']
        take_profit_value = self.parameters['take_profit_value']

        if take_profit_type == 'none' or current_price <= 0:
            return False

        cost_price = position.get('cost_price', 0)
        if cost_price <= 0:
            return False

        if take_profit_type == 'percentage':
            # 百分比止盈
            profit_percent = (current_price - cost_price) / cost_price * 100
            return profit_percent >= take_profit_value

        elif take_profit_type == 'fixed':
            # 固定金额止盈
            profit_amount = current_price - cost_price
            return profit_amount >= take_profit_value

        return False

    def _get_previous_signal(self, kline_data: List[Dict], ma_short: List, ma_long: List) -> str:
        """获取前一个信号"""
        if len(kline_data) < 2:
            return 'none'

        # 检查倒数第二个数据点的信号
        if len(ma_short) >= 2 and len(ma_long) >= 2:
            prev_signal = self._detect_cross(ma_short[:-1], ma_long[:-1])
            return prev_signal

        return 'none'

    def validate_parameters(self) -> List[str]:
        """验证参数有效性"""
        errors = []

        # 检查均线周期
        ma_short = self.parameters.get('ma_short', 5)
        ma_long = self.parameters.get('ma_long', 10)

        if not isinstance(ma_short, int) or ma_short <= 0:
            errors.append("短期均线周期必须是正整数")

        if not isinstance(ma_long, int) or ma_long <= 0:
            errors.append("长期均线周期必须是正整数")

        if ma_short >= ma_long:
            errors.append("短期均线周期必须小于长期均线周期")

        # 检查止损止盈值
        stop_loss_value = self.parameters.get('stop_loss_value', 10.0)
        take_profit_value = self.parameters.get('take_profit_value', 20.0)

        if not isinstance(stop_loss_value, (int, float)) or stop_loss_value < 0:
            errors.append("止损值必须是非负数")

        if not isinstance(take_profit_value, (int, float)) or take_profit_value < 0:
            errors.append("止盈值必须是非负数")

        # 检查连续亏损次数
        max_losses = self.parameters.get('max_consecutive_losses', 3)
        if not isinstance(max_losses, int) or max_losses <= 0:
            errors.append("最大连续亏损次数必须是正整数")

        # 检查仓位百分比
        position_percent = self.parameters.get('position_size_percent', 100)
        if not isinstance(position_percent, (int, float)) or not (0 < position_percent <= 100):
            errors.append("仓位百分比必须在0-100之间")

        # 检查RSI参数
        if self.parameters.get('use_rsi_filter', False):
            rsi_period = self.parameters.get('rsi_period', 14)
            rsi_oversold = self.parameters.get('rsi_oversold', 30)
            rsi_overbought = self.parameters.get('rsi_overbought', 70)

            if not isinstance(rsi_period, int) or rsi_period <= 0:
                errors.append("RSI周期必须是正整数")

            if not isinstance(rsi_oversold, (int, float)) or not (0 <= rsi_oversold <= 100):
                errors.append("RSI超卖值必须在0-100之间")

            if not isinstance(rsi_overbought, (int, float)) or not (0 <= rsi_overbought <= 100):
                errors.append("RSI超买值必须在0-100之间")

            if rsi_oversold >= rsi_overbought:
                errors.append("RSI超卖值必须小于超买值")

        return errors

    def on_trade_executed(self, trade_result: Dict):
        """交易执行后的回调"""
        if trade_result.get('profit_loss', 0) < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

        # 记录交易历史
        self.trade_history.append({
            'timestamp': datetime.now(),
            'type': trade_result.get('type'),
            'profit_loss': trade_result.get('profit_loss', 0),
            'consecutive_losses': self.consecutive_losses
        })

        # 保持最近100条记录
        if len(self.trade_history) > 100:
            self.trade_history = self.trade_history[-100:]

    def reset_consecutive_losses(self):
        """重置连续亏损计数"""
        self.consecutive_losses = 0
        self.logger.info("重置连续亏损计数")

    def get_trade_statistics(self) -> Dict:
        """获取交易统计信息"""
        if not self.trade_history:
            return {
                'total_trades': 0,
                'win_trades': 0,
                'loss_trades': 0,
                'win_rate': 0,
                'total_profit_loss': 0,
                'consecutive_losses': self.consecutive_losses
            }

        win_trades = sum(1 for t in self.trade_history if t.get('profit_loss', 0) > 0)
        loss_trades = sum(1 for t in self.trade_history if t.get('profit_loss', 0) < 0)
        total_profit_loss = sum(t.get('profit_loss', 0) for t in self.trade_history)

        return {
            'total_trades': len(self.trade_history),
            'win_trades': win_trades,
            'loss_trades': loss_trades,
            'win_rate': win_trades / len(self.trade_history) * 100 if self.trade_history else 0,
            'total_profit_loss': total_profit_loss,
            'consecutive_losses': self.consecutive_losses
        }
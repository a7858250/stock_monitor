# -*- coding: utf-8 -*-
"""
交易执行器模块
负责执行买卖交易和资金管理
"""

from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Tuple, Any
import math

from .logger import get_logger
from .config import Config
from .database import Database
from .strategy import TradingStrategy
from .five_day_cross import FiveDayCrossStrategy


class Trader:
    """交易执行器"""

    def __init__(self):
        self.logger = get_logger()
        self.config = Config()
        self.db = Database()

        # 交易策略
        self.strategy = self._create_strategy()

        # 交易参数
        self.commission_rate = self.config.get('commission_rate', 0.0005)
        self.stamp_tax_rate = self.config.get('stamp_tax_rate', 0.0001)
        self.min_commission = self.config.get('min_commission', 5.0)

        # 交易状态
        self.auto_trade_enabled = self.config.get('auto_trade', True)
        self.trade_delay = self.config.get('trade_delay', 1)

    def _create_strategy(self) -> TradingStrategy:
        """创建交易策略"""
        strategy_name = self.config.get('strategy', 'five_day_cross')

        if strategy_name == 'five_day_cross':
            strategy = FiveDayCrossStrategy()

            # 从配置加载策略参数
            strategy_params = {
                'ma_short': self.config.get('ma_short', 5),
                'ma_long': self.config.get('ma_long', 10),
                'stop_loss_type': self.config.get('stop_loss_type', 'percentage'),
                'stop_loss_value': self.config.get('stop_loss_value', 10.0),
                'take_profit_type': self.config.get('take_profit_type', 'percentage'),
                'take_profit_value': self.config.get('take_profit_value', 20.0),
                'max_consecutive_losses': self.config.get('max_consecutive_losses', 3),
                'position_size_percent': 100,  # 满仓交易
            }

            strategy.set_parameters(**strategy_params)
            return strategy

        else:
            self.logger.error(f"未知策略: {strategy_name}")
            raise ValueError(f"不支持的交易策略: {strategy_name}")

    def calculate_trade_fees(self, amount: float, is_buy: bool = True) -> Tuple[float, float]:
        """
        计算交易费用

        Args:
            amount: 交易金额
            is_buy: 是否为买入

        Returns:
            (手续费, 印花税)
        """
        # 手续费
        commission = amount * self.commission_rate
        if commission < self.min_commission:
            commission = self.min_commission

        # 印花税（仅卖出时收取）
        stamp_tax = 0
        if not is_buy:
            stamp_tax = amount * self.stamp_tax_rate

        return commission, stamp_tax

    def check_account_status(self, account_id: str) -> Tuple[bool, str]:
        """
        检查账户状态

        Args:
            account_id: 账户ID

        Returns:
            (是否可交易, 原因)
        """
        account = self.db.get_account_by_id(account_id)
        if not account:
            return False, "账户不存在"

        if account.status != 'running':
            return False, f"账户状态为 {account.status}"

        # 检查余额
        if account.balance <= 0:
            return False, "账户余额不足"

        return True, "账户正常"

    def execute_buy(self, stock_code: str, price: float, reason: str = "系统买入") -> Dict[str, Any]:
        """
        执行买入交易

        Args:
            stock_code: 股票代码
            price: 买入价格
            reason: 买入原因

        Returns:
            交易结果
        """
        try:
            account_id = f"{stock_code}_ZH"

            # 检查账户状态
            can_trade, msg = self.check_account_status(account_id)
            if not can_trade:
                return {
                    'success': False,
                    'message': msg,
                    'type': 'buy'
                }

            account = self.db.get_account_by_id(account_id)

            # 检查是否已有持仓
            position = self.db.get_position(account_id)
            if position and position.quantity > 0:
                return {
                    'success': False,
                    'message': "已有持仓，不能重复买入",
                    'type': 'buy'
                }

            # 计算买入数量
            quantity = self.strategy.calculate_position_size(account.balance, price)
            if quantity <= 0:
                return {
                    'success': False,
                    'message': f"资金不足，无法买入（余额: {account.balance:.2f}, 价格: {price:.2f}）",
                    'type': 'buy'
                }

            # 计算买入金额
            buy_amount = price * quantity

            # 计算交易费用
            commission, _ = self.calculate_trade_fees(buy_amount, is_buy=True)

            # 计算总成本
            total_cost = buy_amount + commission

            # 检查余额是否足够
            if total_cost > account.balance:
                # 尝试调整数量
                adjusted_quantity = math.floor((account.balance - commission) / price / 100) * 100
                if adjusted_quantity < 100:
                    return {
                        'success': False,
                        'message': "余额不足，无法买入最少100股",
                        'type': 'buy'
                    }

                quantity = adjusted_quantity
                buy_amount = price * quantity
                total_cost = buy_amount + commission

            # 执行买入
            new_balance = account.balance - total_cost

            # 更新账户余额
            self.db.update_account_balance(account_id, new_balance)

            # 创建持仓记录
            position_data = {
                'account_id': account_id,
                'stock_code': stock_code,
                'quantity': quantity,
                'cost_price': price,
                'buy_date': date.today(),
                'last_check_date': date.today(),
                'current_price': price,
                'market_value': buy_amount,
                'profit_loss': 0,
                'profit_loss_rate': 0,
                'position_days': 0
            }
            self.db.update_position(position_data)

            # 记录交易
            trade_data = {
                'account_id': account_id,
                'trade_date': datetime.now(),
                'type': 'buy',
                'price': price,
                'quantity': quantity,
                'amount': buy_amount,
                'fee': commission,
                'tax': 0,
                'position_days': 0,
                'profit_loss': 0,
                'profit_loss_rate': 0,
                'buy_price': price,
                'sell_price': 0
            }
            self.db.save_trade(trade_data)

            self.logger.info(f"买入执行成功: {stock_code}, 数量: {quantity}, 价格: {price:.2f}, 金额: {buy_amount:.2f}")

            # 调用策略回调
            self.strategy.on_trade_executed({
                'type': 'buy',
                'price': price,
                'quantity': quantity,
                'amount': buy_amount,
                'profit_loss': 0,
                'reason': reason
            })

            return {
                'success': True,
                'message': f"买入成功: {quantity}股@{price:.2f}",
                'type': 'buy',
                'price': price,
                'quantity': quantity,
                'amount': buy_amount,
                'fee': commission,
                'balance': new_balance
            }

        except Exception as e:
            self.logger.error(f"买入执行失败 {stock_code}: {e}")
            return {
                'success': False,
                'message': f"买入失败: {str(e)}",
                'type': 'buy'
            }

    def execute_sell(self, stock_code: str, price: float, reason: str = "系统卖出") -> Dict[str, Any]:
        """
        执行卖出交易

        Args:
            stock_code: 股票代码
            price: 卖出价格
            reason: 卖出原因

        Returns:
            交易结果
        """
        try:
            account_id = f"{stock_code}_ZH"

            # 检查账户状态
            can_trade, msg = self.check_account_status(account_id)
            if not can_trade:
                return {
                    'success': False,
                    'message': msg,
                    'type': 'sell'
                }

            # 检查持仓
            position = self.db.get_position(account_id)
            if not position or position.quantity <= 0:
                return {
                    'success': False,
                    'message': "没有持仓，无法卖出",
                    'type': 'sell'
                }

            # 计算卖出金额
            sell_amount = price * position.quantity

            # 计算交易费用
            commission, stamp_tax = self.calculate_trade_fees(sell_amount, is_buy=False)

            # 计算净收入
            net_proceeds = sell_amount - commission - stamp_tax

            # 计算盈亏
            cost_amount = position.cost_price * position.quantity
            profit_loss = net_proceeds - cost_amount
            profit_loss_rate = (profit_loss / cost_amount) * 100 if cost_amount > 0 else 0

            # 计算持仓天数
            position_days = (date.today() - position.buy_date).days

            # 获取账户
            account = self.db.get_account_by_id(account_id)

            # 更新账户余额
            new_balance = account.balance + net_proceeds
            self.db.update_account_balance(account_id, new_balance)

            # 清空持仓
            self.db.clear_position(account_id)

            # 记录交易
            trade_data = {
                'account_id': account_id,
                'trade_date': datetime.now(),
                'type': 'sell',
                'price': price,
                'quantity': position.quantity,
                'amount': sell_amount,
                'fee': commission,
                'tax': stamp_tax,
                'position_days': position_days,
                'profit_loss': profit_loss,
                'profit_loss_rate': profit_loss_rate,
                'buy_price': position.cost_price,
                'sell_price': price
            }
            self.db.save_trade(trade_data)

            self.logger.info(
                f"卖出执行成功: {stock_code}, 数量: {position.quantity}, 价格: {price:.2f}, 盈亏: {profit_loss:.2f}")

            # 调用策略回调
            self.strategy.on_trade_executed({
                'type': 'sell',
                'price': price,
                'quantity': position.quantity,
                'amount': sell_amount,
                'profit_loss': profit_loss,
                'reason': reason
            })

            return {
                'success': True,
                'message': f"卖出成功: {position.quantity}股@{price:.2f}, 盈亏: {profit_loss:.2f}",
                'type': 'sell',
                'price': price,
                'quantity': position.quantity,
                'amount': sell_amount,
                'fee': commission,
                'tax': stamp_tax,
                'profit_loss': profit_loss,
                'profit_loss_rate': profit_loss_rate,
                'balance': new_balance
            }

        except Exception as e:
            self.logger.error(f"卖出执行失败 {stock_code}: {e}")
            return {
                'success': False,
                'message': f"卖出失败: {str(e)}",
                'type': 'sell'
            }

    def update_position_values(self, stock_code: str, current_price: float = None):
        """
        更新持仓价值

        Args:
            stock_code: 股票代码
            current_price: 当前价格（如果为None则自动获取）
        """
        try:
            from .data_fetcher import DataFetcher

            account_id = f"{stock_code}_ZH"
            position = self.db.get_position(account_id)

            if not position or position.quantity <= 0:
                return

            # 获取当前价格
            if current_price is None:
                fetcher = DataFetcher()
                current_price = fetcher.get_current_price(stock_code)

                if current_price is None:
                    self.logger.warning(f"无法获取当前价格: {stock_code}")
                    return

            # 计算持仓价值
            market_value = current_price * position.quantity
            cost_value = position.cost_price * position.quantity
            profit_loss = market_value - cost_value
            profit_loss_rate = (profit_loss / cost_value) * 100 if cost_value > 0 else 0

            # 计算持仓天数
            position_days = (date.today() - position.buy_date).days

            # 更新持仓记录
            position_data = {
                'account_id': account_id,
                'stock_code': stock_code,
                'quantity': position.quantity,
                'cost_price': position.cost_price,
                'buy_date': position.buy_date,
                'last_check_date': date.today(),
                'current_price': current_price,
                'market_value': market_value,
                'profit_loss': profit_loss,
                'profit_loss_rate': profit_loss_rate,
                'position_days': position_days
            }
            self.db.update_position(position_data)

        except Exception as e:
            self.logger.error(f"更新持仓价值失败 {stock_code}: {e}")

    def check_and_execute_trades(self, stock_code: str, progress_callback=None) -> List[Dict[str, Any]]:
        """
        检查并执行交易

        Args:
            stock_code: 股票代码
            progress_callback: 进度回调函数

        Returns:
            交易结果列表
        """
        results = []

        try:
            if progress_callback:
                progress_callback(f"检查 {stock_code} 的交易信号...")

            # 获取K线数据
            from .database import Database
            db = Database()

            kline_data = db.get_kline_data(stock_code, interval='day', limit=100)
            if not kline_data:
                if progress_callback:
                    progress_callback(f"{stock_code}: 没有K线数据，跳过交易检查")
                return results

            # 转换为策略需要的格式
            formatted_data = []
            for kline in kline_data:
                formatted_data.append({
                    'date': kline.date,
                    'open': kline.open,
                    'high': kline.high,
                    'low': kline.low,
                    'close': kline.close,
                    'volume': kline.volume
                })

            # 计算信号
            signals = self.strategy.calculate_signals(formatted_data)

            if progress_callback:
                progress_callback(f"{stock_code}: 信号分析完成 - {signals['signal']}")

            # 检查持仓
            account_id = f"{stock_code}_ZH"
            position = db.get_position(account_id)
            position_dict = None
            if position:
                position_dict = {
                    'quantity': position.quantity,
                    'cost_price': position.cost_price,
                    'buy_date': position.buy_date
                }

            # 检查买入信号
            should_buy, buy_details = self.strategy.should_buy(signals, position_dict)
            if should_buy:
                if progress_callback:
                    progress_callback(f"{stock_code}: 触发买入信号，执行买入...")

                result = self.execute_buy(stock_code, signals['price'], buy_details['reason'])
                results.append(result)

                if result['success']:
                    if progress_callback:
                        progress_callback(f"{stock_code}: 买入执行成功")
                else:
                    if progress_callback:
                        progress_callback(f"{stock_code}: 买入执行失败: {result['message']}")

            # 检查卖出信号
            elif position_dict and position_dict['quantity'] > 0:
                should_sell, sell_details = self.strategy.should_sell(signals, position_dict)
                if should_sell:
                    if progress_callback:
                        progress_callback(f"{stock_code}: 触发卖出信号，执行卖出...")

                    result = self.execute_sell(stock_code, signals['price'], sell_details['reason'])
                    results.append(result)

                    if result['success']:
                        if progress_callback:
                            progress_callback(f"{stock_code}: 卖出执行成功，盈亏: {result['profit_loss']:.2f}")
                    else:
                        if progress_callback:
                            progress_callback(f"{stock_code}: 卖出执行失败: {result['message']}")

            else:
                if progress_callback:
                    progress_callback(f"{stock_code}: 无交易信号或条件不满足")

            return results

        except Exception as e:
            self.logger.error(f"交易检查执行失败 {stock_code}: {e}")
            if progress_callback:
                progress_callback(f"{stock_code}: 交易检查失败: {str(e)}")

            return results

    def batch_check_and_execute_trades(self, stock_codes: List[str], progress_callback=None) -> Dict[str, List[Dict]]:
        """
        批量检查并执行交易

        Args:
            stock_codes: 股票代码列表
            progress_callback: 进度回调函数

        Returns:
            各股票的交易结果
        """
        all_results = {}

        if progress_callback:
            progress_callback(f"开始批量交易检查，共 {len(stock_codes)} 只股票")

        for i, stock_code in enumerate(stock_codes):
            if progress_callback:
                progress_callback(f"处理第 {i + 1}/{len(stock_codes)} 只股票: {stock_code}")

            results = self.check_and_execute_trades(stock_code, progress_callback)
            all_results[stock_code] = results

            # 延迟一下，避免请求过快
            import time
            time.sleep(0.1)

        if progress_callback:
            progress_callback("批量交易检查完成")

        return all_results

    def get_trading_summary(self) -> Dict[str, Any]:
        """获取交易摘要"""
        try:
            from .database import Database
            db = Database()

            # 获取所有账户
            accounts = db.get_accounts()

            # 统计信息
            total_accounts = len(accounts)
            running_accounts = sum(1 for acc in accounts if acc.status == 'running')
            paused_accounts = sum(1 for acc in accounts if acc.status == 'paused')
            closed_accounts = sum(1 for acc in accounts if acc.status == 'closed')

            # 获取所有持仓
            positions = []
            for acc in accounts:
                position = db.get_position(acc.account_id)
                if position and position.quantity > 0:
                    positions.append(position)

            total_positions = len(positions)
            profitable_positions = sum(1 for pos in positions if pos.profit_loss > 0)
            losing_positions = sum(1 for pos in positions if pos.profit_loss < 0)

            # 计算总盈亏
            total_profit_loss = sum(pos.profit_loss for pos in positions)

            return {
                'total_accounts': total_accounts,
                'running_accounts': running_accounts,
                'paused_accounts': paused_accounts,
                'closed_accounts': closed_accounts,
                'total_positions': total_positions,
                'profitable_positions': profitable_positions,
                'losing_positions': losing_positions,
                'total_profit_loss': total_profit_loss,
                'auto_trade_enabled': self.auto_trade_enabled,
                'strategy': self.strategy.name,
                'timestamp': datetime.now()
            }

        except Exception as e:
            self.logger.error(f"获取交易摘要失败: {e}")
            return {}
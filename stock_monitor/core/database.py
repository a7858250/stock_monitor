# -*- coding: utf-8 -*-
"""
数据库操作模块
负责所有数据库相关的操作
"""

import sqlite3
import json
from datetime import datetime, date
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, DateTime, Boolean, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
import logging

from ..utils.helpers import Singleton

# SQLAlchemy基础类
Base = declarative_base()


class Stock(Base):
    """股票模型"""
    __tablename__ = 'stocks'

    code = Column(String(10), primary_key=True)  # 股票代码
    name = Column(String(50))  # 股票名称
    added_date = Column(DateTime, default=datetime.now)  # 添加时间
    status = Column(String(20), default='active')  # 状态: active/inactive
    last_update = Column(DateTime)  # 最后更新时间
    data_source = Column(String(20))  # 数据源
    remarks = Column(Text)  # 备注


class KlineData(Base):
    """K线数据模型"""
    __tablename__ = 'kline_data'

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(10), index=True)  # 股票代码
    date = Column(Date, index=True)  # 交易日
    interval = Column(String(10))  # 周期: day/week
    open = Column(Float)  # 开盘价
    high = Column(Float)  # 最高价
    low = Column(Float)  # 最低价
    close = Column(Float)  # 收盘价
    volume = Column(Float)  # 成交量
    ma5 = Column(Float)  # 5日均线
    ma10 = Column(Float)  # 10日均线
    signal = Column(String(20))  # 信号: golden_cross/death_cross/none

    __table_args__ = (sqlite3.UniqueConstraint('code', 'date', 'interval', name='_code_date_interval_uc'),)


class Account(Base):
    """交易账户模型"""
    __tablename__ = 'accounts'

    account_id = Column(String(20), primary_key=True)  # 账户ID: 000002_ZH
    stock_code = Column(String(10), index=True)  # 股票代码
    stock_name = Column(String(50))  # 股票名称
    balance = Column(Float, default=10000.0)  # 余额
    status = Column(String(20), default='running')  # 状态: running/paused/closed
    created_date = Column(DateTime, default=datetime.now)  # 创建时间
    initial_balance = Column(Float, default=10000.0)  # 初始资金
    total_profit_loss = Column(Float, default=0.0)  # 总盈亏
    total_trades = Column(Integer, default=0)  # 总交易次数
    win_trades = Column(Integer, default=0)  # 盈利交易次数
    last_trade_date = Column(DateTime)  # 最后交易日期


class Position(Base):
    """持仓记录模型"""
    __tablename__ = 'positions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(String(20), index=True)  # 账户ID
    stock_code = Column(String(10), index=True)  # 股票代码
    quantity = Column(Integer, default=0)  # 持仓数量
    cost_price = Column(Float, default=0.0)  # 成本价
    buy_date = Column(Date)  # 买入日期
    last_check_date = Column(Date)  # 最后检查日期
    current_price = Column(Float, default=0.0)  # 当前价格
    market_value = Column(Float, default=0.0)  # 持仓市值
    profit_loss = Column(Float, default=0.0)  # 盈亏金额
    profit_loss_rate = Column(Float, default=0.0)  # 盈亏比例
    position_days = Column(Integer, default=0)  # 持仓天数


class Trade(Base):
    """交易记录模型"""
    __tablename__ = 'trades'

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(String(20), index=True)  # 账户ID
    trade_date = Column(DateTime, default=datetime.now)  # 交易时间
    type = Column(String(10))  # buy/sell
    price = Column(Float)  # 交易价格
    quantity = Column(Integer)  # 数量
    amount = Column(Float)  # 金额
    fee = Column(Float, default=0.0)  # 手续费
    tax = Column(Float, default=0.0)  # 印花税
    position_days = Column(Integer, default=0)  # 持仓天数
    profit_loss = Column(Float, default=0.0)  # 盈亏金额
    profit_loss_rate = Column(Float, default=0.0)  # 盈亏比例
    buy_price = Column(Float)  # 买入价格（对于卖出交易）
    sell_price = Column(Float)  # 卖出价格（对于卖出交易）


class SystemLog(Base):
    """系统日志模型"""
    __tablename__ = 'system_logs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.now)  # 时间戳
    level = Column(String(10))  # 日志级别
    module = Column(String(50))  # 模块名
    message = Column(Text)  # 日志消息
    details = Column(Text)  # 详细信息


class ConfigItem(Base):
    """配置项模型"""
    __tablename__ = 'config'

    key = Column(String(50), primary_key=True)  # 配置键
    value = Column(Text)  # 配置值
    description = Column(Text)  # 描述
    last_modified = Column(DateTime, default=datetime.now)  # 最后修改时间


@Singleton
class Database:
    """数据库管理类"""

    def __init__(self, db_path: str = "data/database.db"):
        """
        初始化数据库连接

        Args:
            db_path: 数据库文件路径
        """
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.engine = None
        self.Session = None
        self.logger = logging.getLogger(__name__)

        self._initialize_database()

    def _initialize_database(self):
        """初始化数据库"""
        try:
            # 创建数据库引擎
            db_url = f"sqlite:///{self.db_path}"
            self.engine = create_engine(db_url, echo=False)

            # 创建所有表
            Base.metadata.create_all(self.engine)

            # 创建会话类
            self.Session = sessionmaker(bind=self.engine)

            self.logger.info(f"数据库初始化完成: {self.db_path}")

            # 初始化默认配置
            self._initialize_default_config()

        except Exception as e:
            self.logger.error(f"数据库初始化失败: {e}")
            raise

    def _initialize_default_config(self):
        """初始化默认配置"""
        default_configs = [
            # 数据获取配置
            ("tushare_token", "", "Tushare API Token"),
            ("default_kline_days", "365", "默认K线获取天数"),
            ("data_update_time", "16:00", "每日数据更新时间"),
            ("retry_count", "3", "数据获取重试次数"),
            ("auto_trade", "true", "获取数据后自动交易"),

            # 交易策略配置
            ("strategy_name", "five_day_cross", "交易策略名称"),
            ("ma_short", "5", "短期均线周期"),
            ("ma_long", "10", "长期均线周期"),
            ("stop_loss_type", "percentage", "止损类型: percentage/fixed/none"),
            ("stop_loss_value", "10", "止损值"),
            ("take_profit_type", "percentage", "止盈类型: percentage/fixed/none"),
            ("take_profit_value", "20", "止盈值"),
            ("max_consecutive_losses", "3", "最大连续亏损次数"),

            # 手续费配置
            ("commission_rate", "0.0005", "手续费率"),
            ("stamp_tax_rate", "0.0001", "印花税率"),
            ("min_commission", "5", "最低手续费"),

            # 邮件配置
            ("email_enabled", "false", "启用邮件通知"),
            ("smtp_server", "", "SMTP服务器"),
            ("smtp_port", "25", "SMTP端口"),
            ("email_sender", "", "发件邮箱"),
            ("email_password", "", "邮箱密码"),
            ("email_receiver", "", "收件邮箱"),
            ("email_report_time", "19:00", "邮件报告时间"),

            # 系统配置
            ("auto_start", "false", "开机自启"),
            ("backup_enabled", "true", "启用备份"),
            ("backup_frequency", "weekly", "备份频率: daily/weekly/monthly"),
            ("backup_retention_days", "30", "备份保留天数"),
            ("log_retention_days", "15", "日志保留天数"),

            # 界面配置
            ("theme", "light", "界面主题: light/dark"),
            ("kline_days", "100", "K线显示天数"),

            # 其他配置
            ("last_data_update", "", "最后数据更新时间"),
            ("version", "1.0.0", "系统版本"),
        ]

        session = self.Session()
        try:
            for key, value, description in default_configs:
                existing = session.query(ConfigItem).filter_by(key=key).first()
                if not existing:
                    config_item = ConfigItem(
                        key=key,
                        value=value,
                        description=description
                    )
                    session.add(config_item)

            session.commit()
            self.logger.info("默认配置初始化完成")

        except Exception as e:
            session.rollback()
            self.logger.error(f"初始化默认配置失败: {e}")

        finally:
            session.close()

    def get_session(self) -> Session:
        """获取数据库会话"""
        return self.Session()

    def execute_raw_sql(self, sql: str, params: tuple = None) -> List[tuple]:
        """
        执行原始SQL查询

        Args:
            sql: SQL语句
            params: 参数

        Returns:
            查询结果列表
        """
        conn = self.engine.raw_connection()
        try:
            cursor = conn.cursor()
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)

            result = cursor.fetchall()
            conn.commit()
            return result

        except Exception as e:
            conn.rollback()
            self.logger.error(f"执行SQL失败: {e}")
            raise

        finally:
            conn.close()

    def bulk_insert(self, model_class, data_list: List[Dict]):
        """
        批量插入数据

        Args:
            model_class: 模型类
            data_list: 数据字典列表
        """
        if not data_list:
            return

        session = self.Session()
        try:
            # 使用批量插入
            objects = []
            for data in data_list:
                obj = model_class(**data)
                objects.append(obj)

            session.bulk_save_objects(objects)
            session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"批量插入失败: {e}")
            raise

        finally:
            session.close()

    def get_stocks(self, status: str = None) -> List[Stock]:
        """
        获取股票列表

        Args:
            status: 状态筛选

        Returns:
            股票列表
        """
        session = self.Session()
        try:
            query = session.query(Stock)
            if status:
                query = query.filter(Stock.status == status)
            return query.order_by(Stock.code).all()

        finally:
            session.close()

    def get_stock_by_code(self, code: str) -> Optional[Stock]:
        """
        根据代码获取股票

        Args:
            code: 股票代码

        Returns:
            股票对象
        """
        session = self.Session()
        try:
            return session.query(Stock).filter_by(code=code).first()

        finally:
            session.close()

    def add_stock(self, code: str, name: str = None, data_source: str = None) -> Stock:
        """
        添加股票

        Args:
            code: 股票代码
            name: 股票名称
            data_source: 数据源

        Returns:
            添加的股票对象
        """
        session = self.Session()
        try:
            # 检查是否已存在
            existing = session.query(Stock).filter_by(code=code).first()
            if existing:
                return existing

            stock = Stock(
                code=code,
                name=name or code,
                data_source=data_source,
                added_date=datetime.now(),
                status='active'
            )

            session.add(stock)
            session.commit()

            # 创建对应的交易账户
            self._create_account_for_stock(code, name or code)

            self.logger.info(f"添加股票: {code} - {name}")
            return stock

        except Exception as e:
            session.rollback()
            self.logger.error(f"添加股票失败 {code}: {e}")
            raise

        finally:
            session.close()

    def _create_account_for_stock(self, stock_code: str, stock_name: str):
        """为股票创建交易账户"""
        session = self.Session()
        try:
            account_id = f"{stock_code}_ZH"
            existing = session.query(Account).filter_by(account_id=account_id).first()

            if not existing:
                account = Account(
                    account_id=account_id,
                    stock_code=stock_code,
                    stock_name=stock_name,
                    balance=10000.0,
                    status='running',
                    created_date=datetime.now(),
                    initial_balance=10000.0
                )

                session.add(account)
                session.commit()
                self.logger.info(f"创建交易账户: {account_id}")

        except Exception as e:
            session.rollback()
            self.logger.error(f"创建交易账户失败 {stock_code}: {e}")

        finally:
            session.close()

    def update_stock_name(self, code: str, name: str):
        """
        更新股票名称

        Args:
            code: 股票代码
            name: 股票名称
        """
        session = self.Session()
        try:
            stock = session.query(Stock).filter_by(code=code).first()
            if stock:
                stock.name = name
                stock.last_update = datetime.now()
                session.commit()

                # 同时更新账户中的股票名称
                account = session.query(Account).filter_by(stock_code=code).first()
                if account:
                    account.stock_name = name
                    session.commit()

                self.logger.info(f"更新股票名称: {code} -> {name}")

        except Exception as e:
            session.rollback()
            self.logger.error(f"更新股票名称失败 {code}: {e}")

        finally:
            session.close()

    def delete_stock(self, code: str):
        """
        删除股票及其所有相关数据

        Args:
            code: 股票代码
        """
        session = self.Session()
        try:
            # 删除股票
            stock = session.query(Stock).filter_by(code=code).first()
            if stock:
                session.delete(stock)

            # 删除K线数据
            session.query(KlineData).filter_by(code=code).delete()

            # 删除持仓记录
            session.query(Position).filter_by(stock_code=code).delete()

            # 获取账户ID
            account = session.query(Account).filter_by(stock_code=code).first()
            if account:
                account_id = account.account_id

                # 删除交易记录
                session.query(Trade).filter_by(account_id=account_id).delete()

                # 删除账户
                session.delete(account)

            session.commit()
            self.logger.info(f"删除股票及相关数据: {code}")

        except Exception as e:
            session.rollback()
            self.logger.error(f"删除股票失败 {code}: {e}")
            raise

        finally:
            session.close()

    def get_kline_data(self, code: str, interval: str = 'day', limit: int = None) -> List[KlineData]:
        """
        获取K线数据

        Args:
            code: 股票代码
            interval: 周期 (day/week)
            limit: 限制数量

        Returns:
            K线数据列表
        """
        session = self.Session()
        try:
            query = session.query(KlineData).filter_by(
                code=code,
                interval=interval
            ).order_by(KlineData.date.desc())

            if limit:
                query = query.limit(limit)

            return query.all()

        finally:
            session.close()

    def get_latest_kline_date(self, code: str, interval: str = 'day') -> Optional[date]:
        """
        获取最新的K线日期

        Args:
            code: 股票代码
            interval: 周期

        Returns:
            最新日期
        """
        session = self.Session()
        try:
            latest = session.query(KlineData).filter_by(
                code=code,
                interval=interval
            ).order_by(KlineData.date.desc()).first()

            return latest.date if latest else None

        finally:
            session.close()

    def save_kline_data(self, code: str, data_list: List[Dict], interval: str = 'day'):
        """
        保存K线数据

        Args:
            code: 股票代码
            data_list: K线数据列表
            interval: 周期
        """
        if not data_list:
            return

        session = self.Session()
        try:
            for data in data_list:
                # 检查是否已存在
                existing = session.query(KlineData).filter_by(
                    code=code,
                    date=data['date'],
                    interval=interval
                ).first()

                if existing:
                    # 更新现有数据
                    existing.open = data['open']
                    existing.high = data['high']
                    existing.low = data['low']
                    existing.close = data['close']
                    existing.volume = data['volume']
                    existing.ma5 = data.get('ma5')
                    existing.ma10 = data.get('ma10')
                    existing.signal = data.get('signal', 'none')
                else:
                    # 插入新数据
                    kline = KlineData(
                        code=code,
                        date=data['date'],
                        interval=interval,
                        open=data['open'],
                        high=data['high'],
                        low=data['low'],
                        close=data['close'],
                        volume=data['volume'],
                        ma5=data.get('ma5'),
                        ma10=data.get('ma10'),
                        signal=data.get('signal', 'none')
                    )
                    session.add(kline)

            session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"保存K线数据失败 {code}: {e}")
            raise

        finally:
            session.close()

    def get_accounts(self, status: str = None) -> List[Account]:
        """
        获取交易账户列表

        Args:
            status: 状态筛选

        Returns:
            账户列表
        """
        session = self.Session()
        try:
            query = session.query(Account)
            if status:
                query = query.filter(Account.status == status)
            return query.order_by(Account.account_id).all()

        finally:
            session.close()

    def get_account_by_id(self, account_id: str) -> Optional[Account]:
        """
        根据ID获取账户

        Args:
            account_id: 账户ID

        Returns:
            账户对象
        """
        session = self.Session()
        try:
            return session.query(Account).filter_by(account_id=account_id).first()

        finally:
            session.close()

    def get_position(self, account_id: str) -> Optional[Position]:
        """
        获取账户持仓

        Args:
            account_id: 账户ID

        Returns:
            持仓对象
        """
        session = self.Session()
        try:
            return session.query(Position).filter_by(account_id=account_id).first()

        finally:
            session.close()

    def get_trades(self, account_id: str = None, limit: int = None) -> List[Trade]:
        """
        获取交易记录

        Args:
            account_id: 账户ID筛选
            limit: 限制数量

        Returns:
            交易记录列表
        """
        session = self.Session()
        try:
            query = session.query(Trade)
            if account_id:
                query = query.filter_by(account_id=account_id)

            query = query.order_by(Trade.trade_date.desc())

            if limit:
                query = query.limit(limit)

            return query.all()

        finally:
            session.close()

    def save_trade(self, trade_data: Dict) -> Trade:
        """
        保存交易记录

        Args:
            trade_data: 交易数据

        Returns:
            保存的交易记录
        """
        session = self.Session()
        try:
            trade = Trade(**trade_data)
            session.add(trade)
            session.commit()

            # 更新账户统计信息
            account = session.query(Account).filter_by(account_id=trade.account_id).first()
            if account:
                account.total_trades += 1
                account.last_trade_date = trade.trade_date

                if trade.profit_loss > 0:
                    account.win_trades += 1

                account.total_profit_loss += trade.profit_loss
                session.commit()

            self.logger.info(f"保存交易记录: {trade.account_id} {trade.type} {trade.quantity}股")
            return trade

        except Exception as e:
            session.rollback()
            self.logger.error(f"保存交易记录失败: {e}")
            raise

        finally:
            session.close()

    def update_position(self, position_data: Dict):
        """
        更新持仓记录

        Args:
            position_data: 持仓数据
        """
        session = self.Session()
        try:
            account_id = position_data['account_id']
            position = session.query(Position).filter_by(account_id=account_id).first()

            if position:
                # 更新现有持仓
                for key, value in position_data.items():
                    if key != 'id' and hasattr(position, key):
                        setattr(position, key, value)
            else:
                # 创建新持仓
                position = Position(**position_data)
                session.add(position)

            session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"更新持仓失败: {e}")
            raise

        finally:
            session.close()

    def clear_position(self, account_id: str):
        """
        清空持仓

        Args:
            account_id: 账户ID
        """
        session = self.Session()
        try:
            position = session.query(Position).filter_by(account_id=account_id).first()
            if position:
                session.delete(position)
                session.commit()
                self.logger.info(f"清空持仓: {account_id}")

        except Exception as e:
            session.rollback()
            self.logger.error(f"清空持仓失败 {account_id}: {e}")

        finally:
            session.close()

    def update_account_balance(self, account_id: str, new_balance: float):
        """
        更新账户余额

        Args:
            account_id: 账户ID
            new_balance: 新余额
        """
        session = self.Session()
        try:
            account = session.query(Account).filter_by(account_id=account_id).first()
            if account:
                account.balance = new_balance
                session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"更新账户余额失败 {account_id}: {e}")

        finally:
            session.close()

    def get_config(self, key: str, default: str = None) -> str:
        """
        获取配置值

        Args:
            key: 配置键
            default: 默认值

        Returns:
            配置值
        """
        session = self.Session()
        try:
            item = session.query(ConfigItem).filter_by(key=key).first()
            return item.value if item else default

        finally:
            session.close()

    def set_config(self, key: str, value: str, description: str = None):
        """
        设置配置值

        Args:
            key: 配置键
            value: 配置值
            description: 描述
        """
        session = self.Session()
        try:
            item = session.query(ConfigItem).filter_by(key=key).first()

            if item:
                item.value = value
                item.last_modified = datetime.now()
                if description:
                    item.description = description
            else:
                item = ConfigItem(
                    key=key,
                    value=value,
                    description=description or key,
                    last_modified=datetime.now()
                )
                session.add(item)

            session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"设置配置失败 {key}: {e}")

        finally:
            session.close()

    def get_all_configs(self) -> Dict[str, str]:
        """
        获取所有配置

        Returns:
            配置字典
        """
        session = self.Session()
        try:
            items = session.query(ConfigItem).all()
            return {item.key: item.value for item in items}

        finally:
            session.close()

    def add_system_log(self, level: str, module: str, message: str, details: str = None):
        """
        添加系统日志

        Args:
            level: 日志级别
            module: 模块名
            message: 日志消息
            details: 详细信息
        """
        session = self.Session()
        try:
            log = SystemLog(
                level=level,
                module=module,
                message=message,
                details=details,
                timestamp=datetime.now()
            )
            session.add(log)
            session.commit()

        except Exception as e:
            session.rollback()
            self.logger.error(f"添加系统日志失败: {e}")

        finally:
            session.close()

    def get_system_logs(self, days: int = 15, level: str = None) -> List[SystemLog]:
        """
        获取系统日志

        Args:
            days: 获取最近多少天的日志
            level: 日志级别筛选

        Returns:
            日志列表
        """
        session = self.Session()
        try:
            from datetime import timedelta
            cutoff_date = datetime.now() - timedelta(days=days)

            query = session.query(SystemLog).filter(
                SystemLog.timestamp >= cutoff_date
            ).order_by(SystemLog.timestamp.desc())

            if level:
                query = query.filter(SystemLog.level == level)

            return query.all()

        finally:
            session.close()

    def cleanup_old_logs(self, days: int = 15):
        """
        清理旧日志

        Args:
            days: 保留天数
        """
        session = self.Session()
        try:
            from datetime import timedelta
            cutoff_date = datetime.now() - timedelta(days=days)

            deleted = session.query(SystemLog).filter(
                SystemLog.timestamp < cutoff_date
            ).delete()

            session.commit()
            self.logger.info(f"清理了 {deleted} 条旧日志")

        except Exception as e:
            session.rollback()
            self.logger.error(f"清理旧日志失败: {e}")

        finally:
            session.close()

    def backup_database(self, backup_dir: str = "data/backups"):
        """
        备份数据库

        Args:
            backup_dir: 备份目录
        """
        import shutil
        from datetime import datetime

        backup_path = Path(backup_dir)
        backup_path.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_file = backup_path / f"database_backup_{timestamp}.db"

        try:
            # 确保所有连接已关闭
            if self.engine:
                self.engine.dispose()

            # 复制数据库文件
            shutil.copy2(self.db_path, backup_file)

            self.logger.info(f"数据库备份完成: {backup_file}")

            # 清理旧备份
            self._cleanup_old_backups(backup_dir)

            return str(backup_file)

        except Exception as e:
            self.logger.error(f"数据库备份失败: {e}")
            raise

    def _cleanup_old_backups(self, backup_dir: str, retention_days: int = 30):
        """清理旧备份文件"""
        from datetime import datetime, timedelta

        backup_path = Path(backup_dir)
        if not backup_path.exists():
            return

        cutoff_date = datetime.now() - timedelta(days=retention_days)

        for backup_file in backup_path.glob("database_backup_*.db"):
            try:
                # 从文件名解析日期
                filename = backup_file.stem
                date_str = filename.replace("database_backup_", "")
                file_date = datetime.strptime(date_str[:8], "%Y%m%d")

                if file_date < cutoff_date:
                    backup_file.unlink()
                    self.logger.info(f"删除旧备份: {backup_file}")

            except Exception as e:
                self.logger.warning(f"处理备份文件失败 {backup_file}: {e}")

    def check_data_continuity(self, code: str, interval: str = 'day') -> List[date]:
        """
        检查数据连续性

        Args:
            code: 股票代码
            interval: 周期

        Returns:
            缺失的日期列表
        """
        session = self.Session()
        try:
            # 获取所有日期
            dates = session.query(KlineData.date).filter_by(
                code=code,
                interval=interval
            ).order_by(KlineData.date).all()

            if len(dates) < 2:
                return []

            # 转换为日期列表
            date_list = [d[0] for d in dates]

            # 找出缺失的日期
            missing_dates = []
            for i in range(1, len(date_list)):
                current = date_list[i]
                previous = date_list[i - 1]

                # 计算交易日间隔（简单判断，实际需要考虑节假日）
                from datetime import timedelta
                expected = previous + timedelta(days=1)

                while expected < current:
                    missing_dates.append(expected)
                    expected += timedelta(days=1)

            return missing_dates

        finally:
            session.close()

    def export_to_dataframe(self, query_type: str, **kwargs) -> pd.DataFrame:
        """
        导出数据到DataFrame

        Args:
            query_type: 查询类型 (stocks, kline, accounts, trades, positions)
            **kwargs: 查询参数

        Returns:
            DataFrame
        """
        session = self.Session()
        try:
            if query_type == 'stocks':
                query = session.query(Stock)
                if 'status' in kwargs:
                    query = query.filter(Stock.status == kwargs['status'])

            elif query_type == 'kline':
                query = session.query(KlineData)
                if 'code' in kwargs:
                    query = query.filter(KlineData.code == kwargs['code'])
                if 'interval' in kwargs:
                    query = query.filter(KlineData.interval == kwargs['interval'])
                if 'limit' in kwargs:
                    query = query.limit(kwargs['limit'])

            elif query_type == 'accounts':
                query = session.query(Account)
                if 'status' in kwargs:
                    query = query.filter(Account.status == kwargs['status'])

            elif query_type == 'trades':
                query = session.query(Trade)
                if 'account_id' in kwargs:
                    query = query.filter(Trade.account_id == kwargs['account_id'])
                if 'limit' in kwargs:
                    query = query.limit(kwargs['limit'])

            elif query_type == 'positions':
                query = session.query(Position)
                if 'account_id' in kwargs:
                    query = query.filter(Position.account_id == kwargs['account_id'])

            else:
                raise ValueError(f"不支持的查询类型: {query_type}")

            # 执行查询并转换为DataFrame
            result = query.all()
            if not result:
                return pd.DataFrame()

            # 转换为字典列表
            data = [obj.__dict__ for obj in result]
            for d in data:
                d.pop('_sa_instance_state', None)

            return pd.DataFrame(data)

        finally:
            session.close()

    def close(self):
        """关闭数据库连接"""
        if self.engine:
            self.engine.dispose()
            self.logger.info("数据库连接已关闭")
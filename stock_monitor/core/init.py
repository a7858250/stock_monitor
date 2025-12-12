"""
股票监测系统 - 核心模块包
"""

__version__ = "1.0.0"
__author__ = "Stock Monitor System"

from .database import Database
from .data_fetcher import DataFetcher
from .strategy import TradingStrategy
from .five_day_cross import FiveDayCrossStrategy
from .trader import Trader
from .logger import setup_logger, Logger
from .config import Config
from .email_sender import EmailSender
from .backup import BackupManager

__all__ = [
    'Database',
    'DataFetcher',
    'TradingStrategy',
    'FiveDayCrossStrategy',
    'Trader',
    'setup_logger',
    'Logger',
    'Config',
    'EmailSender',
    'BackupManager'
]
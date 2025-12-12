# -*- coding: utf-8 -*-
"""
邮件发送模块
负责发送HTML格式的统计报告邮件
"""

import smtplib
import ssl
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from pathlib import Path
import jinja2

from .logger import get_logger
from .config import Config
from .database import Database
from .trader import Trader


class EmailSender:
    """邮件发送管理器"""

    def __init__(self):
        self.logger = get_logger()
        self.config = Config()
        self.db = Database()
        self.trader = Trader()

        # 邮件配置
        self.enabled = self.config.get('email_enabled', False)
        self.smtp_server = self.config.get('smtp_server', '')
        self.smtp_port = int(self.config.get('smtp_port', 25))
        self.sender = self.config.get('email_sender', '')
        self.password = self.config.get('email_password', '')
        self.receiver = self.config.get('email_receiver', '')
        self.use_ssl = self.config.get('email_ssl', False)
        self.report_time = self.config.get('email_report_time', '19:00')

        # 初始化Jinja2模板环境
        self._init_template_env()

    def _init_template_env(self):
        """初始化模板环境"""
        try:
            # 创建模板目录
            template_dir = Path("resources/templates")
            template_dir.mkdir(parents=True, exist_ok=True)

            # 创建默认模板
            self._create_default_templates()

            # 设置Jinja2环境
            self.env = jinja2.Environment(
                loader=jinja2.FileSystemLoader(template_dir),
                autoescape=jinja2.select_autoescape(['html', 'xml'])
            )

        except Exception as e:
            self.logger.error(f"初始化模板环境失败: {e}")

    def _create_default_templates(self):
        """创建默认邮件模板"""
        template_dir = Path("resources/templates")

        # 日报模板
        daily_template = template_dir / "daily_report.html"
        if not daily_template.exists():
            daily_template.write_text("""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>股票监测系统 - 日报</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; color: #333; }
        .header { background: #4CAF50; color: white; padding: 20px; text-align: center; }
        .summary { background: #f5f5f5; padding: 20px; margin: 20px 0; border-radius: 5px; }
        .table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        .table th, .table td { border: 1px solid #ddd; padding: 12px; text-align: left; }
        .table th { background-color: #4CAF50; color: white; }
        .profit { color: green; font-weight: bold; }
        .loss { color: red; font-weight: bold; }
        .section { margin: 30px 0; }
        .section-title { border-bottom: 2px solid #4CAF50; padding-bottom: 10px; margin-bottom: 20px; }
        .footer { text-align: center; margin-top: 40px; color: #777; font-size: 12px; }
        .card { background: white; padding: 20px; margin: 10px 0; border-radius: 5px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; }
        .stat-item { text-align: center; padding: 15px; background: #f8f9fa; border-radius: 5px; }
        .stat-value { font-size: 24px; font-weight: bold; margin: 10px 0; }
    </style>
</head>
<body>
    <div class="header">
        <h1>📈 股票监测系统 - 交易日报</h1>
        <p>报告日期：{{ report_date }}</p>
    </div>

    <div class="summary">
        <h2>📊 系统概览</h2>
        <div class="stats-grid">
            <div class="stat-item">
                <div>总账户数</div>
                <div class="stat-value">{{ summary.total_accounts }}</div>
            </div>
            <div class="stat-item">
                <div>持仓账户</div>
                <div class="stat-value">{{ summary.total_positions }}</div>
            </div>
            <div class="stat-item">
                <div>盈利账户</div>
                <div class="stat-value">{{ summary.profitable_positions }}</div>
            </div>
            <div class="stat-item">
                <div>亏损账户</div>
                <div class="stat-value">{{ summary.losing_positions }}</div>
            </div>
            <div class="stat-item">
                <div>总盈亏</div>
                <div class="stat-value {% if summary.total_profit_loss > 0 %}profit{% else %}loss{% endif %}">
                    ¥{{ "%.2f"|format(summary.total_profit_loss) }}
                </div>
            </div>
        </div>
    </div>

    <div class="section">
        <h2 class="section-title">🏆 盈亏排行榜</h2>

        <h3>盈利榜（前10）</h3>
        <table class="table">
            <thead>
                <tr>
                    <th>排名</th>
                    <th>账户ID</th>
                    <th>股票名称</th>
                    <th>持仓盈亏</th>
                    <th>盈亏比例</th>
                    <th>持仓天数</th>
                </tr>
            </thead>
            <tbody>
                {% for account in profit_ranking %}
                <tr>
                    <td>{{ loop.index }}</td>
                    <td>{{ account.account_id }}</td>
                    <td>{{ account.stock_name }}</td>
                    <td class="profit">¥{{ "%.2f"|format(account.profit_loss) }}</td>
                    <td class="profit">{{ "%.2f"|format(account.profit_loss_rate) }}%</td>
                    <td>{{ account.position_days }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>

        <h3>亏损榜（前10）</h3>
        <table class="table">
            <thead>
                <tr>
                    <th>排名</th>
                    <th>账户ID</th>
                    <th>股票名称</th>
                    <th>持仓盈亏</th>
                    <th>盈亏比例</th>
                    <th>持仓天数</th>
                </tr>
            </thead>
            <tbody>
                {% for account in loss_ranking %}
                <tr>
                    <td>{{ loop.index }}</td>
                    <td>{{ account.account_id }}</td>
                    <td>{{ account.stock_name }}</td>
                    <td class="loss">¥{{ "%.2f"|format(account.profit_loss) }}</td>
                    <td class="loss">{{ "%.2f"|format(account.profit_loss_rate) }}%</td>
                    <td>{{ account.position_days }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
    </div>

    <div class="section">
        <h2 class="section-title">📋 当日交易汇总</h2>

        {% if daily_trades %}
        <table class="table">
            <thead>
                <tr>
                    <th>时间</th>
                    <th>账户ID</th>
                    <th>类型</th>
                    <th>股票</th>
                    <th>价格</th>
                    <th>数量</th>
                    <th>金额</th>
                    <th>盈亏</th>
                </tr>
            </thead>
            <tbody>
                {% for trade in daily_trades %}
                <tr>
                    <td>{{ trade.trade_date }}</td>
                    <td>{{ trade.account_id }}</td>
                    <td>{{ trade.type }}</td>
                    <td>{{ trade.stock_name }}</td>
                    <td>¥{{ "%.2f"|format(trade.price) }}</td>
                    <td>{{ trade.quantity }}</td>
                    <td>¥{{ "%.2f"|format(trade.amount) }}</td>
                    <td class="{% if trade.profit_loss > 0 %}profit{% else %}loss{% endif %}">
                        ¥{{ "%.2f"|format(trade.profit_loss) }}
                    </td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
        {% else %}
        <p>今日无交易记录。</p>
        {% endif %}
    </div>

    <div class="section">
        <h2 class="section-title">📈 持仓分析</h2>

        {% if positions %}
        <table class="table">
            <thead>
                <tr>
                    <th>账户ID</th>
                    <th>股票名称</th>
                    <th>持仓数量</th>
                    <th>成本价</th>
                    <th>当前价</th>
                    <th>持仓市值</th>
                    <th>持仓盈亏</th>
                    <th>盈亏比例</th>
                    <th>持仓天数</th>
                </tr>
            </thead>
            <tbody>
                {% for position in positions %}
                <tr>
                    <td>{{ position.account_id }}</td>
                    <td>{{ position.stock_name }}</td>
                    <td>{{ position.quantity }}</td>
                    <td>¥{{ "%.2f"|format(position.cost_price) }}</td>
                    <td>¥{{ "%.2f"|format(position.current_price) }}</td>
                    <td>¥{{ "%.2f"|format(position.market_value) }}</td>
                    <td class="{% if position.profit_loss > 0 %}profit{% else %}loss{% endif %}">
                        ¥{{ "%.2f"|format(position.profit_loss) }}
                    </td>
                    <td class="{% if position.profit_loss_rate > 0 %}profit{% else %}loss{% endif %}">
                        {{ "%.2f"|format(position.profit_loss_rate) }}%
                    </td>
                    <td>{{ position.position_days }}</td>
                </tr>
                {% endfor %}
            </tbody>
        </table>
        {% else %}
        <p>当前无持仓。</p>
        {% endif %}
    </div>

    <div class="footer">
        <p>股票监测与模拟交易系统</p>
        <p>报告生成时间：{{ generate_time }}</p>
        <p>此为自动生成的邮件，请勿直接回复。</p>
    </div>
</body>
</html>""", encoding='utf-8')

    def connect_smtp(self) -> Optional[smtplib.SMTP]:
        """
        连接SMTP服务器

        Returns:
            SMTP连接对象或None
        """
        try:
            if not self.enabled:
                self.logger.warning("邮件功能未启用")
                return None

            if not all([self.smtp_server, self.sender, self.password, self.receiver]):
                self.logger.error("邮件配置不完整")
                return None

            self.logger.info(f"连接SMTP服务器: {self.smtp_server}:{self.smtp_port}")

            if self.use_ssl:
                # 使用SSL连接
                context = ssl.create_default_context()
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, context=context)
            else:
                # 普通连接
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)

            # 登录
            server.login(self.sender, self.password)

            self.logger.info("SMTP服务器连接成功")
            return server

        except Exception as e:
            self.logger.error(f"连接SMTP服务器失败: {e}")
            return None

    def send_email(self, subject: str, html_content: str, to_address: str = None) -> Tuple[bool, str]:
        """
        发送邮件

        Args:
            subject: 邮件主题
            html_content: HTML内容
            to_address: 收件地址（如果为None则使用配置中的地址）

        Returns:
            (是否成功, 消息)
        """
        server = None
        try:
            server = self.connect_smtp()
            if not server:
                return False, "SMTP连接失败"

            # 创建邮件
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.sender
            msg['To'] = to_address or self.receiver

            # 添加HTML内容
            html_part = MIMEText(html_content, 'html', 'utf-8')
            msg.attach(html_part)

            # 发送邮件
            server.send_message(msg)

            self.logger.info(f"邮件发送成功: {subject}")
            return True, "邮件发送成功"

        except Exception as e:
            self.logger.error(f"发送邮件失败: {e}")
            return False, f"发送失败: {str(e)}"

        finally:
            if server:
                try:
                    server.quit()
                except:
                    pass

    def generate_daily_report_data(self) -> Dict:
        """生成日报数据"""
        try:
            # 获取系统摘要
            summary = self.trader.get_trading_summary()

            # 获取所有持仓
            positions = []
            accounts = self.db.get_accounts()
            for account in accounts:
                position = self.db.get_position(account.account_id)
                if position and position.quantity > 0:
                    positions.append({
                        'account_id': account.account_id,
                        'stock_code': position.stock_code,
                        'stock_name': account.stock_name,
                        'quantity': position.quantity,
                        'cost_price': position.cost_price,
                        'current_price': position.current_price,
                        'market_value': position.market_value,
                        'profit_loss': position.profit_loss,
                        'profit_loss_rate': position.profit_loss_rate,
                        'position_days': position.position_days
                    })

            # 计算盈亏排行榜
            profit_positions = [p for p in positions if p['profit_loss'] > 0]
            loss_positions = [p for p in positions if p['profit_loss'] < 0]

            # 按盈亏排序
            profit_ranking = sorted(profit_positions,
                                    key=lambda x: x['profit_loss_rate'],
                                    reverse=True)[:10]

            loss_ranking = sorted(loss_positions,
                                  key=lambda x: x['profit_loss_rate'])[:10]

            # 获取当日交易记录
            today = datetime.now().date()
            today_str = today.strftime('%Y-%m-%d')

            trades = self.db.get_trades()
            daily_trades = []

            for trade in trades:
                if trade.trade_date.date() == today:
                    # 获取股票名称
                    account = self.db.get_account_by_id(trade.account_id)
                    daily_trades.append({
                        'trade_date': trade.trade_date.strftime('%H:%M:%S'),
                        'account_id': trade.account_id,
                        'type': trade.type,
                        'stock_name': account.stock_name if account else trade.account_id,
                        'price': trade.price,
                        'quantity': trade.quantity,
                        'amount': trade.amount,
                        'profit_loss': trade.profit_loss
                    })

            return {
                'summary': summary,
                'positions': positions,
                'profit_ranking': profit_ranking,
                'loss_ranking': loss_ranking,
                'daily_trades': daily_trades,
                'report_date': today_str,
                'generate_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            }

        except Exception as e:
            self.logger.error(f"生成日报数据失败: {e}")
            return {}

    def generate_daily_report_html(self) -> str:
        """生成日报HTML内容"""
        try:
            # 获取数据
            data = self.generate_daily_report_data()
            if not data:
                return "<html><body><h1>数据生成失败</h1></body></html>"

            # 渲染模板
            template = self.env.get_template("daily_report.html")
            html_content = template.render(**data)

            return html_content

        except Exception as e:
            self.logger.error(f"生成日报HTML失败: {e}")

            # 返回简单的错误页面
            return f"""
            <html>
            <body>
                <h1>报告生成失败</h1>
                <p>错误信息: {str(e)}</p>
                <p>时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            </body>
            </html>
            """

    def send_daily_report(self) -> Tuple[bool, str]:
        """发送日报"""
        try:
            if not self.enabled:
                return False, "邮件功能未启用"

            self.logger.info("开始生成并发送日报")

            # 生成HTML内容
            html_content = self.generate_daily_report_html()

            # 邮件主题
            today = datetime.now().strftime('%Y-%m-%d')
            subject = f"股票监测系统日报 - {today}"

            # 发送邮件
            success, message = self.send_email(subject, html_content)

            if success:
                # 更新最后发送时间
                self.config.update_last_email_report()

            return success, message

        except Exception as e:
            self.logger.error(f"发送日报失败: {e}")
            return False, f"发送失败: {str(e)}"

    def send_test_email(self) -> Tuple[bool, str]:
        """发送测试邮件"""
        try:
            if not self.enabled:
                return False, "邮件功能未启用"

            self.logger.info("发送测试邮件")

            # 测试邮件内容
            html_content = """
            <html>
            <body>
                <h1>股票监测系统 - 测试邮件</h1>
                <p>这是一封测试邮件，用于验证邮件配置是否正确。</p>
                <p>发送时间: {}</p>
                <p>如果收到此邮件，说明邮件配置正确。</p>
            </body>
            </html>
            """.format(datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

            subject = "股票监测系统 - 测试邮件"

            return self.send_email(subject, html_content)

        except Exception as e:
            self.logger.error(f"发送测试邮件失败: {e}")
            return False, f"发送失败: {str(e)}"

    def check_and_send_report(self) -> bool:
        """检查并发送报告（用于定时任务）"""
        try:
            # 检查是否应该发送报告
            current_time = datetime.now().strftime('%H:%M')
            if current_time != self.report_time:
                return False

            # 检查是否为交易日
            from .config import Config
            config = Config()
            if not config.is_trading_day():
                self.logger.info("非交易日，不发送报告")
                return False

            # 检查今天是否已经发送过
            last_sent = self.config.get('last_email_report', '')
            if last_sent:
                last_date = datetime.fromisoformat(last_sent).date()
                if last_date == datetime.now().date():
                    self.logger.info("今天已经发送过报告")
                    return False

            # 发送日报
            success, message = self.send_daily_report()

            if success:
                self.logger.info("日报发送成功")
            else:
                self.logger.error(f"日报发送失败: {message}")

            return success

        except Exception as e:
            self.logger.error(f"检查并发送报告失败: {e}")
            return False

    def get_email_settings(self) -> Dict:
        """获取邮件设置"""
        return {
            'enabled': self.enabled,
            'smtp_server': self.smtp_server,
            'smtp_port': self.smtp_port,
            'sender': self.sender,
            'receiver': self.receiver,
            'report_time': self.report_time,
            'use_ssl': self.use_ssl
        }

    def update_email_settings(self, settings: Dict):
        """更新邮件设置"""
        try:
            # 更新配置
            for key, value in settings.items():
                self.config.set(key, value, save=False)

            self.config.save()

            # 更新实例变量
            self.enabled = settings.get('enabled', self.enabled)
            self.smtp_server = settings.get('smtp_server', self.smtp_server)
            self.smtp_port = int(settings.get('smtp_port', self.smtp_port))
            self.sender = settings.get('sender', self.sender)
            self.password = settings.get('password', self.password)
            self.receiver = settings.get('receiver', self.receiver)
            self.use_ssl = settings.get('use_ssl', self.use_ssl)
            self.report_time = settings.get('report_time', self.report_time)

            self.logger.info("邮件设置已更新")

        except Exception as e:
            self.logger.error(f"更新邮件设置失败: {e}")
            raise
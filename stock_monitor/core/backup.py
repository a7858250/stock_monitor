# -*- coding: utf-8 -*-
"""
备份管理模块
负责数据库备份和恢复
"""

import shutil
import zipfile
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional, Dict, Tuple
import sqlite3

from .logger import get_logger
from .config import Config
from .database import Database


class BackupManager:
    """备份管理器"""

    def __init__(self):
        self.logger = get_logger()
        self.config = Config()
        self.db = Database()

        # 备份配置
        self.enabled = self.config.get('backup_enabled', True)
        self.frequency = self.config.get('backup_frequency', 'weekly')
        self.retention_days = self.config.get('backup_retention_days', 30)
        self.backup_dir = Path("data/backups")
        self.backup_dir.mkdir(parents=True, exist_ok=True)

    def create_backup(self, backup_type: str = 'full') -> Optional[str]:
        """
        创建备份

        Args:
            backup_type: 备份类型 (full/partial)

        Returns:
            备份文件路径或None
        """
        try:
            if not self.enabled:
                self.logger.warning("备份功能未启用")
                return None

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_filename = f"backup_{backup_type}_{timestamp}"

            # 创建备份目录
            backup_path = self.backup_dir / backup_filename
            backup_path.mkdir(exist_ok=True)

            # 1. 备份数据库
            db_backup_file = self._backup_database(backup_path)

            # 2. 备份配置文件
            config_backup_file = self._backup_config(backup_path)

            # 3. 备份日志文件（最近3天）
            log_backup_file = self._backup_logs(backup_path, days=3)

            # 4. 创建备份元数据
            metadata = {
                'backup_type': backup_type,
                'timestamp': datetime.now().isoformat(),
                'files': {
                    'database': db_backup_file,
                    'config': config_backup_file,
                    'logs': log_backup_file
                },
                'system_info': self._get_system_info()
            }

            metadata_file = backup_path / "backup_metadata.json"
            with open(metadata_file, 'w', encoding='utf-8') as f:
                json.dump(metadata, f, ensure_ascii=False, indent=2)

            # 5. 创建ZIP压缩包
            zip_filename = f"{backup_filename}.zip"
            zip_path = self.backup_dir / zip_filename

            self._create_zip_archive(backup_path, zip_path)

            # 6. 删除临时目录
            shutil.rmtree(backup_path)

            # 7. 清理旧备份
            self._cleanup_old_backups()

            # 更新最后备份时间
            self.config.update_last_backup()

            self.logger.info(f"备份创建成功: {zip_path}")
            return str(zip_path)

        except Exception as e:
            self.logger.error(f"创建备份失败: {e}")
            return None

    def _backup_database(self, backup_path: Path) -> str:
        """备份数据库"""
        try:
            # 获取数据库文件路径
            db_file = Path(self.db.db_path)
            if not db_file.exists():
                raise FileNotFoundError(f"数据库文件不存在: {db_file}")

            # 复制数据库文件
            backup_file = backup_path / "database.db"
            shutil.copy2(db_file, backup_file)

            return str(backup_file.relative_to(backup_path))

        except Exception as e:
            self.logger.error(f"备份数据库失败: {e}")
            raise

    def _backup_config(self, backup_path: Path) -> str:
        """备份配置文件"""
        try:
            # 备份JSON配置文件
            config_file = Path("data/config.json")
            if config_file.exists():
                backup_file = backup_path / "config.json"
                shutil.copy2(config_file, backup_file)
                return str(backup_file.relative_to(backup_path))

            # 从数据库导出配置
            backup_file = backup_path / "config_export.json"
            configs = self.db.get_all_configs()

            with open(backup_file, 'w', encoding='utf-8') as f:
                json.dump(configs, f, ensure_ascii=False, indent=2)

            return str(backup_file.relative_to(backup_path))

        except Exception as e:
            self.logger.error(f"备份配置失败: {e}")
            raise

    def _backup_logs(self, backup_path: Path, days: int = 3) -> str:
        """备份日志文件"""
        try:
            log_dir = Path("data/logs")
            if not log_dir.exists():
                return ""

            # 创建日志备份目录
            log_backup_dir = backup_path / "logs"
            log_backup_dir.mkdir(exist_ok=True)

            # 复制最近几天的日志文件
            cutoff_date = datetime.now() - timedelta(days=days)

            log_files_copied = 0
            for log_file in log_dir.glob("*.log"):
                try:
                    # 从文件名解析日期
                    if log_file.stem.startswith("stock_monitor_"):
                        date_str = log_file.stem.replace("stock_monitor_", "")
                    elif log_file.stem.startswith("error_"):
                        date_str = log_file.stem.replace("error_", "")
                    else:
                        continue

                    file_date = datetime.strptime(date_str[:8], "%Y%m%d")

                    if file_date >= cutoff_date:
                        shutil.copy2(log_file, log_backup_dir / log_file.name)
                        log_files_copied += 1

                except Exception as e:
                    self.logger.warning(f"备份日志文件失败 {log_file}: {e}")

            return "logs/" if log_files_copied > 0 else ""

        except Exception as e:
            self.logger.error(f"备份日志失败: {e}")
            return ""

    def _get_system_info(self) -> Dict:
        """获取系统信息"""
        import platform
        import sys

        return {
            'platform': platform.platform(),
            'python_version': sys.version,
            'system_time': datetime.now().isoformat(),
            'database_size': self._get_database_size(),
            'config_version': self.config.get('version', '1.0.0')
        }

    def _get_database_size(self) -> int:
        """获取数据库大小"""
        try:
            db_file = Path(self.db.db_path)
            return db_file.stat().st_size if db_file.exists() else 0
        except:
            return 0

    def _create_zip_archive(self, source_dir: Path, zip_path: Path):
        """创建ZIP压缩包"""
        try:
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                for file_path in source_dir.rglob("*"):
                    if file_path.is_file():
                        arcname = file_path.relative_to(source_dir)
                        zipf.write(file_path, arcname)

        except Exception as e:
            self.logger.error(f"创建ZIP压缩包失败: {e}")
            raise

    def _cleanup_old_backups(self):
        """清理旧备份"""
        try:
            cutoff_date = datetime.now() - timedelta(days=self.retention_days)

            deleted_files = 0
            for backup_file in self.backup_dir.glob("backup_*.zip"):
                try:
                    # 从文件名解析日期
                    filename = backup_file.stem
                    date_str = filename.split('_')[2]  # backup_type_timestamp
                    file_date = datetime.strptime(date_str[:8], "%Y%m%d")

                    if file_date < cutoff_date:
                        backup_file.unlink()
                        deleted_files += 1
                        self.logger.info(f"删除旧备份: {backup_file.name}")

                except Exception as e:
                    self.logger.warning(f"处理备份文件失败 {backup_file}: {e}")

            self.logger.info(f"清理了 {deleted_files} 个旧备份文件")

        except Exception as e:
            self.logger.error(f"清理旧备份失败: {e}")

    def restore_backup(self, backup_file: str) -> Tuple[bool, str]:
        """
        恢复备份

        Args:
            backup_file: 备份文件路径

        Returns:
            (是否成功, 消息)
        """
        try:
            backup_path = Path(backup_file)
            if not backup_path.exists():
                return False, f"备份文件不存在: {backup_file}"

            # 创建临时解压目录
            temp_dir = self.backup_dir / "temp_restore"
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
            temp_dir.mkdir()

            try:
                # 解压备份文件
                with zipfile.ZipFile(backup_path, 'r') as zipf:
                    zipf.extractall(temp_dir)

                # 读取元数据
                metadata_file = temp_dir / "backup_metadata.json"
                if not metadata_file.exists():
                    return False, "备份文件损坏：缺少元数据"

                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)

                # 检查备份兼容性
                if not self._check_backup_compatibility(metadata):
                    return False, "备份文件与当前系统不兼容"

                # 恢复数据库
                db_restored = self._restore_database(temp_dir, metadata)
                if not db_restored:
                    return False, "恢复数据库失败"

                # 恢复配置文件
                config_restored = self._restore_config(temp_dir, metadata)
                if not config_restored:
                    self.logger.warning("恢复配置文件失败，使用现有配置")

                self.logger.info(f"备份恢复成功: {backup_file}")
                return True, "备份恢复成功"

            finally:
                # 清理临时目录
                if temp_dir.exists():
                    shutil.rmtree(temp_dir)

        except Exception as e:
            self.logger.error(f"恢复备份失败: {e}")
            return False, f"恢复失败: {str(e)}"

    def _check_backup_compatibility(self, metadata: Dict) -> bool:
        """检查备份兼容性"""
        try:
            # 检查版本兼容性
            backup_version = metadata.get('system_info', {}).get('config_version', '1.0.0')
            current_version = self.config.get('version', '1.0.0')

            # 简单版本检查：主版本号相同即可
            backup_major = backup_version.split('.')[0]
            current_major = current_version.split('.')[0]

            if backup_major != current_major:
                self.logger.warning(f"版本不兼容：备份版本 {backup_version}，当前版本 {current_version}")
                return False

            return True

        except Exception as e:
            self.logger.error(f"检查备份兼容性失败: {e}")
            return False

    def _restore_database(self, temp_dir: Path, metadata: Dict) -> bool:
        """恢复数据库"""
        try:
            # 获取数据库备份文件路径
            db_files = metadata.get('files', {}).get('database', '')
            if not db_files:
                return False

            db_backup_file = temp_dir / db_files
            if not db_backup_file.exists():
                return False

            # 关闭现有数据库连接
            self.db.close()

            # 备份当前数据库
            current_db_backup = self.backup_dir / f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            shutil.copy2(self.db.db_path, current_db_backup)

            # 恢复数据库文件
            shutil.copy2(db_backup_file, self.db.db_path)

            # 重新初始化数据库
            self.db._initialize_database()

            self.logger.info(f"数据库恢复完成，原数据库已备份到: {current_db_backup}")
            return True

        except Exception as e:
            self.logger.error(f"恢复数据库失败: {e}")
            return False

    def _restore_config(self, temp_dir: Path, metadata: Dict) -> bool:
        """恢复配置"""
        try:
            # 获取配置文件路径
            config_files = metadata.get('files', {}).get('config', '')
            if not config_files:
                return False

            config_backup_file = temp_dir / config_files
            if not config_backup_file.exists():
                return False

            # 备份当前配置
            current_config = Path("data/config.json")
            if current_config.exists():
                backup_config = self.backup_dir / f"pre_restore_config_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
                shutil.copy2(current_config, backup_config)

            # 恢复配置文件
            shutil.copy2(config_backup_file, current_config)

            # 重新加载配置
            self.config._load_config()

            self.logger.info("配置文件恢复完成")
            return True

        except Exception as e:
            self.logger.error(f"恢复配置文件失败: {e}")
            return False

    def get_backup_list(self) -> List[Dict]:
        """获取备份列表"""
        try:
            backups = []

            for backup_file in self.backup_dir.glob("backup_*.zip"):
                try:
                    # 从文件名解析信息
                    filename = backup_file.stem
                    parts = filename.split('_')

                    if len(parts) >= 3:
                        backup_type = parts[1]
                        timestamp_str = parts[2]

                        file_date = datetime.strptime(timestamp_str[:8], "%Y%m%d")
                        file_time = timestamp_str[8:] if len(timestamp_str) > 8 else "000000"

                        file_size = backup_file.stat().st_size

                        backups.append({
                            'filename': backup_file.name,
                            'path': str(backup_file),
                            'type': backup_type,
                            'date': file_date.strftime('%Y-%m-%d'),
                            'time': f"{file_time[:2]}:{file_time[2:4]}:{file_time[4:6]}",
                            'size': self._format_file_size(file_size),
                            'size_bytes': file_size
                        })

                except Exception as e:
                    self.logger.warning(f"解析备份文件信息失败 {backup_file}: {e}")

            # 按日期倒序排序
            backups.sort(key=lambda x: x['filename'], reverse=True)

            return backups

        except Exception as e:
            self.logger.error(f"获取备份列表失败: {e}")
            return []

    def _format_file_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f}{unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f}TB"

    def should_create_backup(self) -> bool:
        """判断是否应该创建备份"""
        try:
            if not self.enabled:
                return False

            # 获取最后备份时间
            last_backup_str = self.config.get('last_backup', '')
            if not last_backup_str:
                return True  # 从未备份过

            last_backup = datetime.fromisoformat(last_backup_str)
            now = datetime.now()

            # 根据频率判断
            if self.frequency == 'daily':
                return (now - last_backup).days >= 1
            elif self.frequency == 'weekly':
                return (now - last_backup).days >= 7
            elif self.frequency == 'monthly':
                return (now - last_backup).days >= 30
            else:
                return False

        except Exception as e:
            self.logger.error(f"判断备份时机失败: {e}")
            return False

    def auto_backup_if_needed(self):
        """如果需要，自动创建备份"""
        try:
            if self.should_create_backup():
                self.logger.info("开始自动备份...")
                backup_file = self.create_backup('auto')
                if backup_file:
                    self.logger.info(f"自动备份完成: {backup_file}")
                else:
                    self.logger.error("自动备份失败")

        except Exception as e:
            self.logger.error(f"自动备份失败: {e}")

    def get_backup_stats(self) -> Dict:
        """获取备份统计信息"""
        try:
            backups = self.get_backup_list()

            total_size = sum(b['size_bytes'] for b in backups)
            oldest_backup = min([b['date'] for b in backups]) if backups else None
            newest_backup = max([b['date'] for b in backups]) if backups else None

            return {
                'total_backups': len(backups),
                'total_size': self._format_file_size(total_size),
                'oldest_backup': oldest_backup,
                'newest_backup': newest_backup,
                'enabled': self.enabled,
                'frequency': self.frequency,
                'retention_days': self.retention_days,
                'next_backup_time': self._get_next_backup_time()
            }

        except Exception as e:
            self.logger.error(f"获取备份统计失败: {e}")
            return {}

    def _get_next_backup_time(self) -> str:
        """获取下次备份时间"""
        try:
            last_backup_str = self.config.get('last_backup', '')
            if not last_backup_str:
                return "立即"

            last_backup = datetime.fromisoformat(last_backup_str)

            if self.frequency == 'daily':
                next_backup = last_backup + timedelta(days=1)
            elif self.frequency == 'weekly':
                next_backup = last_backup + timedelta(days=7)
            elif self.frequency == 'monthly':
                next_backup = last_backup + timedelta(days=30)
            else:
                return "未知"

            now = datetime.now()
            if next_backup <= now:
                return "立即"
            else:
                delta = next_backup - now
                hours = delta.seconds // 3600
                minutes = (delta.seconds % 3600) // 60
                return f"{delta.days}天{hours}小时{minutes}分钟后"

        except Exception as e:
            self.logger.error(f"计算下次备份时间失败: {e}")
            return "未知"
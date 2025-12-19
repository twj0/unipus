from __future__ import annotations

from pathlib import Path


def project_root() -> Path:
    """获取项目根目录路径
    
    Returns:
        Path: 项目根目录的绝对路径对象
    """
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """获取数据目录路径，如果目录不存在则创建
    
    Returns:
        Path: 数据目录的路径对象
    """
    d = project_root() / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def storage_state_path() -> Path:
    """获取存储状态文件的路径
    
    Returns:
        Path: 存储状态文件的路径对象
    """
    return data_dir() / "storage_state.json"


def cache_db_path() -> Path:
    """获取缓存数据库文件的路径
    
    Returns:
        Path: 缓存数据库文件的路径对象
    """
    return data_dir() / "cache.sqlite3"


def captures_dir() -> Path:
    """获取捕获文件目录路径，如果目录不存在则创建
    
    Returns:
        Path: 捕获文件目录的路径对象
    """
    d = data_dir() / "captures"
    d.mkdir(parents=True, exist_ok=True)
    return d

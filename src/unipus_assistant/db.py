from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass(frozen=True)
class CapturedResponse:
    """
    表示捕获的HTTP响应数据的不可变数据类
    
    Attributes:
        url: 请求的URL地址
        status: HTTP状态码
        headers: 响应头信息字典
        body_json: 响应体的JSON数据，可能为None
        captured_at: 响应被捕获的时间戳
    """
    url: str
    status: int
    headers: dict[str, str]
    body_json: Optional[Any]
    captured_at: float


class CacheDB:
    """
    用于缓存HTTP响应的SQLite数据库操作类
    """

    def __init__(self, db_path: Path):
        """
        初始化数据库连接并创建表结构
        
        Args:
            db_path: 数据库文件路径
        """
        self._db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        """
        关闭数据库连接
        """
        try:
            self._conn.close()
        except Exception:
            pass

    def _init_schema(self) -> None:
        """
        初始化数据库表结构，创建captured_responses表和相关索引
        """
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS captured_responses (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              url TEXT NOT NULL,
              status INTEGER NOT NULL,
              headers_json TEXT NOT NULL,
              body_json TEXT,
              captured_at REAL NOT NULL
            );
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_captured_responses_url ON captured_responses(url);")
        self._conn.commit()

    def insert_response(self, resp: CapturedResponse) -> None:
        """
        将捕获的响应数据插入到数据库中
        
        Args:
            resp: 要插入的CapturedResponse对象
        """
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO captured_responses(url, status, headers_json, body_json, captured_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                resp.url,
                resp.status,
                json.dumps(resp.headers, ensure_ascii=False),
                json.dumps(resp.body_json, ensure_ascii=False) if resp.body_json is not None else None,
                resp.captured_at,
            ),
        )
        self._conn.commit()

    def count_responses(self) -> int:
        """
        统计数据库中存储的响应数量
        
        Returns:
            数据库中captured_responses表的记录总数
        """
        cur = self._conn.cursor()
        row = cur.execute("SELECT COUNT(1) AS c FROM captured_responses").fetchone()
        return int(row["c"]) if row else 0


def now_ts() -> float:
    """
    获取当前时间戳
    
    Returns:
        当前时间的时间戳（秒级）
    """
    return time.time()

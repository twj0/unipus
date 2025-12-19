"""答案缓存模块

该模块提供了基于SQLite的答案缓存功能，用于存储和检索问题答案。
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .db import now_ts


"""答案数据类

用于表示一个答案的相关信息，包括问题ID、问题文本、问题类型、
正确答案、置信度、来源以及访问统计信息。
"""
@dataclass
class Answer:
    question_id: str
    question_text: str
    question_type: str
    correct_answer: str
    confidence: float
    source: str
    created_at: float
    accessed_at: float
    access_count: int

"""答案缓存管理器

该类负责管理基于SQLite的答案缓存数据库，提供答案的增删改查功能。
"""
class AnswerCache:
    """答案缓存管理器"""

    def __init__(self, db_path: Path):
        """初始化答案缓存管理器
        
        Args:
            db_path: 数据库文件路径
        """
        self._db_path = db_path
        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def close(self) -> None:
        """关闭数据库连接"""
        try:
            self._conn.close()
        except Exception:
            pass

    def _init_schema(self) -> None:
        """初始化数据库表结构"""
        cur = self._conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS answers (
              question_id TEXT PRIMARY KEY,
              question_text TEXT NOT NULL,
              question_type TEXT NOT NULL,
              correct_answer TEXT NOT NULL,
              confidence REAL DEFAULT 1.0,
              source TEXT NOT NULL,
              created_at REAL NOT NULL,
              accessed_at REAL,
              access_count INTEGER DEFAULT 0
            );
            """
        )
        cur.execute("CREATE INDEX IF NOT EXISTS idx_answers_created ON answers(created_at);")
        self._conn.commit()

    def get(self, question_id: str) -> Optional[Answer]:
        """查询答案
        
        Args:
            question_id: 问题ID
            
        Returns:
            Answer对象或None（如果未找到）
        """
        cur = self._conn.cursor()
        row = cur.execute(
            "SELECT * FROM answers WHERE question_id = ?",
            (question_id,)
        ).fetchone()

        if not row:
            return None

        cur.execute(
            """
            UPDATE answers
            SET accessed_at = ?, access_count = access_count + 1
            WHERE question_id = ?
            """,
            (now_ts(), question_id)
        )
        self._conn.commit()

        return Answer(
            question_id=row["question_id"],
            question_text=row["question_text"],
            question_type=row["question_type"],
            correct_answer=row["correct_answer"],
            confidence=row["confidence"],
            source=row["source"],
            created_at=row["created_at"],
            accessed_at=row["accessed_at"],
            access_count=row["access_count"]
        )

    def set(self, answer: Answer) -> None:
        """存储答案
        
        Args:
            answer: Answer对象，包含要存储的答案信息
        """
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT OR REPLACE INTO answers(
              question_id, question_text, question_type, correct_answer,
              confidence, source, created_at, accessed_at, access_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                answer.question_id,
                answer.question_text,
                answer.question_type,
                answer.correct_answer,
                answer.confidence,
                answer.source,
                answer.created_at,
                answer.accessed_at,
                answer.access_count
            )
        )
        self._conn.commit()

    def count_answers(self) -> int:
        """统计答案数量
        
        Returns:
            数据库中答案的总数
        """
        cur = self._conn.cursor()
        row = cur.execute("SELECT COUNT(1) AS c FROM answers").fetchone()
        return int(row["c"]) if row else 0

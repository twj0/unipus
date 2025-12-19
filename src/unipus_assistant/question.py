from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class Question:
    """题目数据模型"""
    question_text: str
    question_type: str
    options: list[str]
    unit: Optional[str] = None
    task: Optional[str] = None

    @property
    def fingerprint(self) -> str:
        """生成题目指纹（MD5哈希）"""
        return generate_question_fingerprint(
            question_text=self.question_text,
            question_type=self.question_type,
            options=self.options
        )


def normalize_text(text: str) -> str:
    """标准化文本（去除空白、HTML标签等）"""
    text = re.sub(r'\s+', ' ', text.strip())
    text = re.sub(r'<[^>]+>', '', text)
    return text


def generate_question_fingerprint(
    question_text: str,
    question_type: str,
    options: list[str]
) -> str:
    """
    生成题目指纹

    Args:
        question_text: 题目文本
        question_type: 题目类型
        options: 选项列表

    Returns:
        32位MD5哈希字符串
    """
    core_fields = {
        'text': normalize_text(question_text),
        'type': question_type,
        'options': [normalize_text(opt) for opt in options]
    }

    fingerprint_str = json.dumps(core_fields, sort_keys=True, ensure_ascii=False)
    return hashlib.md5(fingerprint_str.encode('utf-8')).hexdigest()

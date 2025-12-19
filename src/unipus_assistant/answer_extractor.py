from __future__ import annotations

import json
import re
from typing import Any, Optional

from loguru import logger


class AnswerExtractor:
    """从API响应中提取正确答案"""

    def extract(self, response_data: Any, question_type: str) -> Optional[dict[str, Any]]:
        """
        从响应数据中提取答案

        Args:
            response_data: API响应数据
            question_type: 题目类型

        Returns:
            包含answer和confidence的字典，如果提取失败返回None
        """
        if not response_data:
            return None

        # 策略1: 直接字段提取
        if answer := self._extract_direct_field(response_data):
            return {"answer": answer, "confidence": 1.0, "source": "direct_field"}

        # 策略2: 结果对比提取
        if answer := self._extract_by_result_comparison(response_data):
            return {"answer": answer, "confidence": 0.95, "source": "result_comparison"}

        # 策略3: 选项标记提取
        if answer := self._extract_by_option_marking(response_data):
            return {"answer": answer, "confidence": 0.9, "source": "option_marking"}

        # 策略4: 文本解析提取
        if answer := self._extract_by_text_parsing(response_data):
            return {"answer": answer, "confidence": 0.8, "source": "text_parsing"}

        return None

    def _extract_direct_field(self, data: Any) -> Optional[str]:
        """策略1: 直接字段提取"""
        if not isinstance(data, dict):
            return None

        field_names = [
            'correct_answer', 'correctAnswer', 'answer',
            'right_answer', 'rightAnswer', 'solution',
            'correct', 'rightOption'
        ]

        for field in field_names:
            if field in data and data[field]:
                return str(data[field])

        # 嵌套查找
        if 'data' in data and isinstance(data['data'], dict):
            return self._extract_direct_field(data['data'])
        if 'result' in data and isinstance(data['result'], dict):
            return self._extract_direct_field(data['result'])

        return None

    def _extract_by_result_comparison(self, data: Any) -> Optional[str]:
        """策略2: 结果对比提取"""
        if not isinstance(data, dict):
            return None

        # 如果返回结果为"正确"，则用户提交的答案就是正确答案
        is_correct = (
            data.get('result') == 'correct' or
            data.get('is_correct') is True or
            data.get('isCorrect') is True or
            data.get('correct') is True
        )

        if is_correct:
            return (
                data.get('user_answer') or
                data.get('userAnswer') or
                data.get('submitted_answer') or
                data.get('submittedAnswer')
            )

        # 如果返回结果为"错误"，可能包含正确答案
        is_incorrect = (
            data.get('result') == 'incorrect' or
            data.get('is_correct') is False or
            data.get('isCorrect') is False or
            data.get('correct') is False
        )

        if is_incorrect:
            return (
                data.get('correct_answer') or
                data.get('correctAnswer') or
                data.get('expected_answer') or
                data.get('expectedAnswer')
            )

        return None

    def _extract_by_option_marking(self, data: Any) -> Optional[str]:
        """策略3: 选项标记提取"""
        if not isinstance(data, dict):
            return None

        # 从选项列表中找到标记为正确的选项
        if 'options' in data and isinstance(data['options'], list):
            for opt in data['options']:
                if isinstance(opt, dict) and (opt.get('is_correct') or opt.get('correct') or opt.get('isCorrect')):
                    return opt.get('value') or opt.get('id') or opt.get('text') or opt.get('label')

        # 检查choices字段
        if 'choices' in data and isinstance(data['choices'], list):
            for choice in data['choices']:
                if isinstance(choice, dict) and (choice.get('is_correct') or choice.get('correct')):
                    return choice.get('value') or choice.get('id') or choice.get('text')

        return None

    def _extract_by_text_parsing(self, data: Any) -> Optional[str]:
        """策略4: 文本解析提取"""
        # 将整个响应转为字符串
        text = json.dumps(data, ensure_ascii=False)

        # 正则模式
        patterns = [
            r'正确答案[是为][:：]\s*([A-D])',
            r'correct answer[:\s]+([A-D])',
            r'"answer"\s*:\s*"([^"]+)"',
            r'答案[:：]\s*([^\s,，。]+)',
            r'"correct"\s*:\s*"([^"]+)"',
        ]

        for pattern in patterns:
            if match := re.search(pattern, text, re.IGNORECASE):
                return match.group(1)

        return None

from __future__ import annotations

import asyncio
import random
from typing import Any, Optional

from loguru import logger
from playwright.async_api import Page

from .answer_cache import Answer, AnswerCache
from .answer_extractor import AnswerExtractor
from .db import now_ts
from .question import Question, generate_question_fingerprint


class AnsweringService:
    """智能答题服务"""

    def __init__(self, page: Page, cache: AnswerCache):
        self._page = page
        self._cache = cache
        self._extractor = AnswerExtractor()
        self._captured_responses: list[Any] = []

    async def start_capture(self) -> None:
        """开始捕获API响应"""
        self._captured_responses.clear()

        async def on_response(response):
            try:
                url = response.url.lower()
                if any(kw in url for kw in ['submit', 'check', 'answer', 'result', 'correct']):
                    try:
                        data = await response.json()
                        self._captured_responses.append({
                            'url': response.url,
                            'status': response.status,
                            'data': data,
                            'timestamp': now_ts()
                        })
                        logger.debug(f"Captured response from: {response.url}")
                    except Exception:
                        pass
            except Exception as e:
                logger.debug(f"Response handler error: {e}")

        self._page.on("response", on_response)

    async def answer_question(self, question: Question) -> Optional[str]:
        """
        智能答题主流程

        Args:
            question: 题目对象

        Returns:
            正确答案，如果失败返回None
        """
        question_id = question.fingerprint
        logger.info(f"Processing question: {question_id[:8]}...")

        # 1. 查询缓存
        cached = self._cache.get(question_id)
        if cached:
            logger.info(f"Cache hit! Answer: {cached.correct_answer}")
            return cached.correct_answer

        logger.info("Cache miss, using trial strategy...")

        # 2. 清空之前的响应
        self._captured_responses.clear()

        # 3. 选择试答答案
        trial_answer = self._select_trial_answer(question)
        logger.info(f"Trial answer: {trial_answer}")

        # 4. 提交试答（这里返回试答答案，实际提交由调用者完成）
        # 调用者需要在提交后等待响应被捕获

        return trial_answer

    async def extract_and_cache_answer(self, question: Question) -> Optional[str]:
        """
        从捕获的响应中提取答案并缓存

        Args:
            question: 题目对象

        Returns:
            提取到的正确答案，如果失败返回None
        """
        question_id = question.fingerprint

        # 等待响应被捕获
        await asyncio.sleep(1.0)

        if not self._captured_responses:
            logger.warning("No responses captured")
            return None

        # 从最新的响应开始尝试提取
        for resp_data in reversed(self._captured_responses):
            result = self._extractor.extract(resp_data['data'], question.question_type)
            if result:
                answer = result['answer']
                confidence = result['confidence']
                source = result['source']

                logger.info(f"Extracted answer: {answer} (confidence: {confidence}, source: {source})")

                # 存入缓存
                cached_answer = Answer(
                    question_id=question_id,
                    question_text=question.question_text,
                    question_type=question.question_type,
                    correct_answer=answer,
                    confidence=confidence,
                    source=source,
                    created_at=now_ts(),
                    accessed_at=now_ts(),
                    access_count=1
                )
                self._cache.set(cached_answer)
                logger.info(f"Answer cached: {question_id[:8]}...")

                return answer

        logger.warning("Failed to extract answer from responses")
        return None

    def _select_trial_answer(self, question: Question) -> str:
        """
        选择试答答案

        Args:
            question: 题目对象

        Returns:
            试答答案
        """
        if question.question_type == 'single_choice' and question.options:
            # 单选题：随机选择一个选项，偏向第一个
            weights = [0.4, 0.3, 0.2, 0.1][:len(question.options)]
            return random.choices(question.options, weights=weights)[0]
        elif question.question_type == 'multiple_choice' and question.options:
            # 多选题：随机选择2-3个选项
            num_to_select = min(random.randint(2, 3), len(question.options))
            return ','.join(random.sample(question.options, num_to_select))
        elif question.options:
            # 其他有选项的题型：选择第一个
            return question.options[0]
        else:
            # 无选项题型：返回空字符串
            return ""

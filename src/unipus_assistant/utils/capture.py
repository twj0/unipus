"""响应捕获模块，用于捕获和存储页面请求响应数据."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from playwright.async_api import Page, Response

from ..db import CacheDB, CapturedResponse, now_ts


@dataclass
class CaptureConfig:
    """捕获配置类.
    
    Attributes:
        url_allow_regex: 允许捕获的URL正则表达式，默认为匹配unipus.cn域名
        only_json: 是否只捕获JSON响应，默认为True
        save_non_json_text: 是否保存非JSON响应的文本，默认为True
        max_text_chars: 非JSON响应文本的最大长度，默认为12000
        save_request_post_data: 是否保存请求的POST数据，默认为True
        max_post_data_chars: 请求POST数据的最大长度，默认为20000
    """
    url_allow_regex: str = r"^https://.*\.unipus\.cn/"
    only_json: bool = True
    save_non_json_text: bool = True
    max_text_chars: int = 12000
    save_request_post_data: bool = True
    max_post_data_chars: int = 20000


def _safe_filename(s: str, max_len: int = 120) -> str:
    """将字符串转换为安全的文件名.
    
    将字符串中非字母数字及特殊字符(. _ -)替换为下划线，并限制长度
    
    Args:
        s: 输入字符串
        max_len: 文件名最大长度，默认120
        
    Returns:
        处理后的安全文件名字符串
    """
    s = re.sub(r"[^a-zA-Z0-9._-]+", "_", s)
    return s[:max_len].strip("_") or "item"


def _hash_url(url: str) -> str:
    """对URL进行哈希处理.
    
    使用SHA256算法对URL进行哈希，并截取前16位作为结果
    
    Args:
        url: 需要哈希的URL字符串
        
    Returns:
        URL的SHA256哈希值的前16个字符
    """
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


async def attach_response_capture(
    page: Page,
    cfg: CaptureConfig,
    captures_dir: Path,
    db: Optional[CacheDB] = None,
) -> None:
    """附加响应捕获处理器到页面.
    
    设置页面响应监听器，根据配置捕获符合条件的响应数据并保存到文件和数据库
    
    Args:
        page: Playwright页面对象
        cfg: 捕获配置对象
        captures_dir: 捕获数据保存目录路径
        db: 可选的缓存数据库对象，用于存储响应数据
    """
    allow = re.compile(cfg.url_allow_regex)
    captures_dir.mkdir(parents=True, exist_ok=True)

    async def on_response(resp: Response) -> None:
        """响应处理回调函数.
        
        处理单个响应，过滤并保存符合条件的JSON响应数据
        
        Args:
            resp: Playwright响应对象
        """
        try:
            url = resp.url
            # 检查URL是否符合允许规则
            if not allow.search(url):
                return

            req = resp.request
            method = getattr(req, "method", "")
            resource_type = getattr(req, "resource_type", "")
            post_data: Optional[str] = None
            if cfg.save_request_post_data:
                try:
                    post_data = req.post_data
                    if post_data is not None and len(post_data) > cfg.max_post_data_chars:
                        post_data = post_data[: cfg.max_post_data_chars] + "...<truncated>"
                except Exception:
                    post_data = None

            # 获取响应头信息
            headers = {k.lower(): v for k, v in (resp.headers or {}).items()}
            content_type = headers.get("content-type", "")
            
            is_json = "application/json" in content_type.lower()

            # 如果只捕获JSON，但允许保存非JSON文本，则仅对 xhr/fetch 保存（避免抓取大量静态资源）
            if cfg.only_json and (not is_json):
                if not cfg.save_non_json_text:
                    return
                if resource_type not in {"xhr", "fetch"}:
                    return

            body_json: Optional[Any] = None
            body_text: Optional[str] = None
            try:
                # 尝试解析响应体为JSON
                body_json = await resp.json()
            except Exception:
                if not cfg.save_non_json_text:
                    return
                try:
                    body_text = await resp.text()
                    if body_text is not None and len(body_text) > cfg.max_text_chars:
                        body_text = body_text[: cfg.max_text_chars] + "...<truncated>"
                except Exception:
                    return

            # 构造元数据
            meta = {
                "url": url,
                "status": resp.status,
                "headers": headers,
                "request": {
                    "method": method,
                    "resource_type": resource_type,
                    "post_data": post_data,
                },
                "captured_at": now_ts(),
            }

            # 生成文件名并保存响应数据到文件
            file_stem = f"{_safe_filename(Path(url).name)}_{_hash_url(url)}_{int(meta['captured_at'] * 1000)}"
            out_path = captures_dir / f"{file_stem}.json"
            payload: dict[str, Any] = {"meta": meta, "body": body_json}
            if body_text is not None:
                payload["body_text"] = body_text
            out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

            # 如果提供了数据库连接，则同时保存到数据库
            if db is not None:
                db.insert_response(
                    CapturedResponse(
                        url=url,
                        status=resp.status,
                        headers=headers,
                        body_json=body_json,
                        captured_at=meta["captured_at"],
                    )
                )

            logger.debug("Captured JSON response: {}", url)
        except Exception as e:
            logger.debug("Capture response failed: {}", e)

    page.on("response", lambda r: on_response(r))
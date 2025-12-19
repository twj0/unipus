"""答案解密服务模块"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger


@dataclass
class DecodeResult:
    """解密结果"""
    decoded: Any
    meta: dict[str, Any]
    success: bool
    error: Optional[str] = None


class DecoderService:
    """解密服务抽象类（统一async接口）"""

    async def decode(
        self,
        blob: str,
        schema: str,
        k: str,
        context: Optional[dict[str, Any]] = None
    ) -> DecodeResult:
        """
        解密unipus加密数据

        Args:
            blob: 加密数据（unipus.开头的十六进制字符串）
            schema: 数据格式版本（如v2）
            k: 密钥标识（通常是日期YYYYMMDD）
            context: 可选的上下文信息（courseId, moduleId等）

        Returns:
            DecodeResult对象
        """
        raise NotImplementedError


class BrowserDecoder(DecoderService):
    """基于浏览器环境的解密器（主通道）"""

    def __init__(self, page):
        """
        Args:
            page: Playwright Page对象
        """
        self.page = page
        self._initialized = False

    async def initialize(self):
        """初始化解密函数到页面环境"""
        if self._initialized:
            return

        # 注入解密函数到页面
        await self.page.add_init_script("""
            window.__unipusDecode = function(blob, k, schema) {
                try {
                    // 这里需要调用页面已有的解密函数
                    // 具体实现取决于前端代码结构
                    return {
                        success: false,
                        error: 'Not implemented yet'
                    };
                } catch (e) {
                    return {
                        success: false,
                        error: e.toString()
                    };
                }
            };
        """)
        self._initialized = True

    async def decode(
        self,
        blob: str,
        schema: str,
        k: str,
        context: Optional[dict[str, Any]] = None
    ) -> DecodeResult:
        """使用浏览器环境解密"""
        await self.initialize()

        # 计算blob哈希用于缓存
        blob_hash = hashlib.sha256(blob.encode()).hexdigest()[:16]

        try:
            # 在浏览器环境中执行解密
            result = await self.page.evaluate(
                """
                ({blob, k, schema}) => window.__unipusDecode(blob, k, schema)
                """,
                {"blob": blob, "k": k, "schema": schema}
            )

            meta = {
                "schema": schema,
                "k": k,
                "blob_hash": blob_hash,
                "blob_length": len(blob),
                "decoder": "browser",
                "context": context or {}
            }

            if result.get("success"):
                return DecodeResult(
                    decoded=result.get("data"),
                    meta=meta,
                    success=True
                )
            else:
                return DecodeResult(
                    decoded=None,
                    meta=meta,
                    success=False,
                    error=result.get("error", "Unknown error")
                )

        except Exception as e:
            logger.error(f"Browser decode failed: {e}")
            return DecodeResult(
                decoded=None,
                meta={"schema": schema, "k": k, "blob_hash": blob_hash},
                success=False,
                error=str(e)
            )


class OfflineDecoder(DecoderService):
    """离线解密器（用于分析已捕获的数据）"""

    def __init__(self, cache_path: Optional[Path] = None):
        """
        Args:
            cache_path: 缓存文件路径
        """
        self.cache_path = cache_path
        self.cache: dict[str, Any] = {}
        if cache_path and cache_path.exists():
            try:
                self.cache = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception as e:
                logger.warning(f"Failed to load cache: {e}")

    async def decode(
        self,
        blob: str,
        schema: str,
        k: str,
        context: Optional[dict[str, Any]] = None
    ) -> DecodeResult:
        """离线解密（当前返回原始数据，待实现）"""

        # 移除unipus.前缀
        if blob.startswith("unipus."):
            hex_data = blob[7:]
        else:
            hex_data = blob

        # 计算缓存key
        cache_key = hashlib.sha256(f"{schema}:{k}:{hex_data}".encode()).hexdigest()

        # 检查缓存
        if cache_key in self.cache:
            cached = self.cache[cache_key]
            return DecodeResult(
                decoded=cached["decoded"],
                meta=cached["meta"],
                success=True
            )

        # 当前只返回元数据，实际解密待实现
        meta = {
            "schema": schema,
            "k": k,
            "blob_hash": hashlib.sha256(blob.encode()).hexdigest()[:16],
            "blob_length": len(blob),
            "hex_length": len(hex_data),
            "decoder": "offline",
            "context": context or {},
            "status": "not_implemented"
        }

        return DecodeResult(
            decoded=None,
            meta=meta,
            success=False,
            error="Offline decoder not implemented yet"
        )

    def save_cache(self):
        """保存缓存到文件"""
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(
                json.dumps(self.cache, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )


def extract_encrypted_blobs(captures_dir: Path) -> list[dict[str, Any]]:
    """
    从捕获的数据中提取所有加密blob

    Args:
        captures_dir: 捕获数据目录

    Returns:
        包含blob信息的列表
    """
    blobs = []

    for json_file in captures_dir.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
            body = data.get("body", {})

            # 检查是否包含加密内容
            if isinstance(body, dict) and "content" in body:
                content = body.get("content", "")
                if isinstance(content, str) and content.startswith("unipus."):
                    blobs.append({
                        "file": json_file.name,
                        "url": data.get("meta", {}).get("url", ""),
                        "blob": content,
                        "k": body.get("k", ""),
                        "schema": body.get("schema", ""),
                        "publish_version": body.get("publish_version", 0)
                    })
        except Exception as e:
            logger.debug(f"Failed to parse {json_file.name}: {e}")

    return blobs

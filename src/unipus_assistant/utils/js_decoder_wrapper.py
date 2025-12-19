"""JS解密器的Python包装器"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from .decoder import DecodeResult, DecoderService


class JSDecoder(DecoderService):
    """使用Node.js执行JS解密的解码器"""

    def __init__(self, js_script_path: Optional[Path] = None):
        """
        Args:
            js_script_path: JS解密脚本路径，默认使用同目录下的js_decoder.js
        """
        if js_script_path is None:
            js_script_path = Path(__file__).parent / "js_decoder.js"

        self.js_script_path = js_script_path

        if not self.js_script_path.exists():
            raise FileNotFoundError(f"JS script not found: {self.js_script_path}")

    async def decode(
        self,
        blob: str,
        schema: str,
        k: str,
        context: Optional[dict[str, Any]] = None
    ) -> DecodeResult:
        """使用Node.js执行解密"""

        # 准备输入数据
        input_data = {
            "blob": blob,
            "k": k,
            "schema": schema
        }

        try:
            # 调用Node.js执行解密
            result = subprocess.run(
                ["node", str(self.js_script_path)],
                input=json.dumps(input_data),
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                logger.error(f"JS decoder failed: {result.stderr}")
                return DecodeResult(
                    decoded=None,
                    meta={"schema": schema, "k": k, "decoder": "js"},
                    success=False,
                    error=f"Node.js execution failed: {result.stderr}"
                )

            # 解析输出
            output = json.loads(result.stdout)

            if output.get("success"):
                return DecodeResult(
                    decoded=output.get("data"),
                    meta={
                        "schema": schema,
                        "k": k,
                        "decoder": "js",
                        "context": context or {},
                        **output.get("meta", {})
                    },
                    success=True
                )
            else:
                return DecodeResult(
                    decoded=None,
                    meta={
                        "schema": schema,
                        "k": k,
                        "decoder": "js",
                        **output.get("meta", {})
                    },
                    success=False,
                    error=output.get("error", "Unknown error")
                )

        except subprocess.TimeoutExpired:
            return DecodeResult(
                decoded=None,
                meta={"schema": schema, "k": k, "decoder": "js"},
                success=False,
                error="Node.js execution timeout"
            )
        except Exception as e:
            logger.error(f"JS decoder error: {e}")
            return DecodeResult(
                decoded=None,
                meta={"schema": schema, "k": k, "decoder": "js"},
                success=False,
                error=str(e)
            )

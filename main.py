# UniPUS Assistant应用程序的主入口点
"""
时间:2025/12/18
作者:twj0+claudecode
"""
from __future__ import annotations

import sys
from pathlib import Path


def _ensure_src_on_path() -> None:
    """确保将src目录添加到Python路径中。
    
    此函数将'src'目录添加到sys.path的开头，
    使得Python能够从该目录导入模块。
    """
    project_root = Path(__file__).resolve().parent
    src_path = project_root / "src"
    if src_path.exists():
        sys.path.insert(0, str(src_path))


def main() -> None:
    """主函数，作为应用程序的入口点。
    
    此函数确保src目录在Python路径中，然后导入并运行CLI主函数。
    """
    _ensure_src_on_path()
    from unipus_assistant.cli import main as cli_main

    cli_main()


# 入口点保护，确保只有在直接执行脚本时才调用main函数，而不是在作为模块导入时调用
if __name__ == "__main__":
    main()
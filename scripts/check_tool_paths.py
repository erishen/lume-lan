#!/usr/bin/env python3
"""路径守卫：拦住 Makefile 里“写错但没人跑”的本地工具路径。

背景（2026-12-20）：本仓 AGENT_HTTPD 曾写成 `../lume/agent-httpd/bin/agent-httpd`，
指向 lume 宿主内嵌的 agent-httpd 子模块（gitlink 停在 v0.13.1、无 bin 产物），
`make peer-serve-agent` 一直挂；但仓库没有 CI、也没有任何门禁跑这个 target，
所以坏路径藏了很久。同类错误还有兄弟仓把 `../../work/lume/...` 写成
`../../lume/...`（漏 work/ 段）。

本脚本静态检查 Makefile 里声明的本地工具路径，不依赖二进制是否存在
（CI 单仓检出时兄弟 checkout 本来就不存在），只判“路径写法对不对”：

  1. 相对路径必须以 `../<allowed>/` 开头 —— allowed = lume / lume-core / agent-httpd
     （本仓位于 work/lume/lume-lan，这三个是本仓真正的兄弟仓）
  2. 禁止 `../../lume/` —— 漏 work/ 段的典型错误形态
  3. 禁止 `../lume/agent-httpd/` —— 指向内嵌子模块，那里没有 bin 产物

用法： `python3 scripts/check_tool_paths.py`  或  `make check-paths`
退出码：0 = 全部通过；1 = 至少一条路径违规。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAKEFILE = ROOT / "Makefile"

# 允许的兄弟仓前缀（本仓在 work/lume/ 下，兄弟就是这三棵）
ALLOWED_SIBLINGS = ("lume", "lume-core", "agent-httpd")
# 已知错误形态：(片段, 说明)
FORBIDDEN = (
    ("../../lume/", "漏了 work/ 段；本仓在 work/lume/lume-lan，正确前缀是 ../lume/"),
    ("../lume/agent-httpd/", "指向 lume 内嵌子模块（无 bin 产物）；独立仓是 ../agent-httpd/"),
)


def simple_value(text: str, var: str) -> str | None:
    """提取 `VAR ?= value` 的值（取第一个 token）。"""
    m = re.search(rf"^{re.escape(var)}[ \t]*\?=[ \t]*(\S+)", text, re.M)
    return m.group(1) if m else None


def esbuild_fallback(text: str) -> str | None:
    """提取 ESBUILD 的 `command -v ... || echo <fallback>` 兜底路径。"""
    m = re.search(r"^ESBUILD[ \t]*:=.*?echo[ \t]+(\S+)", text, re.M)
    return m.group(1).rstrip(")") if m else None


def check_one(label: str, value: str | None) -> list[str]:
    if value is None:
        return [f"{label}: 未在 Makefile 中找到声明（守卫失效，请检查变量名）"]
    problems: list[str] = []
    for frag, why in FORBIDDEN:
        if frag in value:
            problems.append(f"{label}: '{value}' 含禁止片段 '{frag}' —— {why}")
    if value.startswith("../"):
        parts = value.split("/", 2)
        if len(parts) < 2 or parts[1] not in ALLOWED_SIBLINGS:
            problems.append(
                f"{label}: '{value}' 的兄弟目录 {parts[1] if len(parts) > 1 else '?'} "
                f"不在白名单 {ALLOWED_SIBLINGS}"
            )
    elif not value.startswith("vendor/"):
        problems.append(
            f"{label}: '{value}' 既不是 ../<兄弟仓>/ 也不是 vendor/ 路径"
        )
    return problems


def main() -> int:
    if not MAKEFILE.is_file():
        print(f"✗ 找不到 Makefile: {MAKEFILE}", file=sys.stderr)
        return 1
    text = MAKEFILE.read_text(encoding="utf-8")

    targets = [
        ("LUME", simple_value(text, "LUME")),
        ("LUME_REPO_BIN", simple_value(text, "LUME_REPO_BIN")),
        ("AGENT_HTTPD", simple_value(text, "AGENT_HTTPD")),
        ("ESBUILD fallback", esbuild_fallback(text)),
    ]

    problems: list[str] = []
    for label, value in targets:
        errs = check_one(label, value)
        if errs:
            problems.extend(errs)
            print(f"✗ {label}: {value}")
        else:
            print(f"✓ {label}: {value}")

    if problems:
        print("\n路径守卫未通过：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print("\n✓ 本地工具路径声明全部合法")
    return 0


if __name__ == "__main__":
    sys.exit(main())

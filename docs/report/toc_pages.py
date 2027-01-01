#!/usr/bin/env python
"""从一轮预构建 PDF 中抽取标题页码，写入 docs/report/pages.json。

用法：
    python docs/report/toc_pages.py                    # 自动选 docs/report 下最新 PDF
    python docs/report/toc_pages.py path/to/report.pdf

流程（改动正文后重新生成目录页码）：
    1. 临时移走 pages.json（或忽略旧值），运行 build_report.py 并转出 PDF；
    2. 运行本脚本，按 headings.json 的顺序在正文页里匹配标题；
    3. 重新 build_report.py 并转 PDF，核对目录页码与页脚。
匹配前会去掉全部空白，因此标题中的全角空格、PDF 抽取的断行都不影响结果；
目录页（前 3 页）不参与匹配，避免把目录自身当成标题。
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEADINGS = HERE / "headings.json"
PAGES = HERE / "pages.json"
FIRST_BODY_PAGE = 4  # 1 封面、2 摘要、3 目录


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s).replace("\u3000", "")


def pick_pdf(argv: list[str]) -> Path:
    if len(argv) > 1:
        return Path(argv[1]).resolve()
    pdfs = sorted(HERE.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not pdfs:
        raise SystemExit("未找到 PDF；请先转换一次 PDF，或把路径作为参数传入。")
    return pdfs[0]


def main() -> None:
    import fitz  # PyMuPDF

    pdf_path = pick_pdf(sys.argv)
    headings = json.loads(HEADINGS.read_text(encoding="utf-8"))
    doc = fitz.open(pdf_path)
    texts = [norm(doc[i].get_text()) for i in range(doc.page_count)]

    pages: dict[str, int] = {}
    missing: list[str] = []
    cursor = FIRST_BODY_PAGE
    for h in headings:
        key = norm(h["text"])
        found = None
        for i in range(cursor - 1, doc.page_count):
            if key in texts[i]:
                found = i + 1
                break
        if found is None:
            # 标题过长时用前缀再试一次（仅影响定位，不改变写入的标题）。
            prefix = key[:14]
            for i in range(cursor - 1, doc.page_count):
                if prefix and prefix in texts[i]:
                    found = i + 1
                    break
        if found is None:
            missing.append(h["text"])
            continue
        pages[h["text"]] = found
        cursor = found

    if missing:
        print(f"warning: {len(missing)} 个标题未匹配：")
        for m in missing:
            print("  -", m)

    PAGES.write_text(json.dumps(pages, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{pdf_path.name}: {doc.page_count} 页，写入 {len(pages)}/{len(headings)} 条标题页码 → {PAGES.name}")
    for h in headings:
        if h["level"] == 1:
            print(f"  {pages.get(h['text'], '—'):>3}  {h['text']}")


if __name__ == "__main__":
    main()

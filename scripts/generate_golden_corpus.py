# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""生成 DOC-07 golden corpus 的**合成**页面。

真实扫描件受版权与隐私限制，仓库内先提供可重复生成的合成语料（表格/手写体/
古籍排版），用于验证 harness、错误率和耗时统计链路。合成语料不能替代真实
扫描件；正式准确率基线必须在获得授权的真实样本上重跑并在报告中注明来源。
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "benchmarks" / "golden_corpus"
FONT_DIR = Path("C:/Windows/Fonts")

TABLE_LINES = [
    ("序号", "项目", "数量", "单价", "金额"),
    ("1", "A4 复印纸", "12", "23.50", "282.00"),
    ("2", "黑色签字笔", "30", "3.20", "96.00"),
    ("3", "文件夹", "8", "12.00", "96.00"),
    ("4", "订书机", "2", "35.00", "70.00"),
    ("5", "合计", "", "", "544.00"),
]
HAND_LINES = [
    "会议记录",
    "时间：二〇二六年十二月五日 上午九时",
    "地点：三楼小会议室",
    "参会人员：项目组全体成员",
    "议题：年底交付节点与质量复核",
    "结论：按计划推进，风险项每日跟踪。",
]
ANCIENT_LINES = [
    "重修族谱序",
    "夫谱者，所以序昭穆、辨亲疏也。",
    "岁月既久，简牍漫漶，恐失其真。",
    "今合族共议，重加校订，以垂后世。",
    "凡我子孙，当知木本水源之义。",
    "大明万历二十三年岁次乙未仲春",
]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONT_DIR / name
    if not path.is_file():
        raise SystemExit(f"缺少字体: {path}")
    return ImageFont.truetype(str(path), size)


def _canvas(bg: str = "#f7f4ec") -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (1000, 1400), bg)
    draw = ImageDraw.Draw(image)
    # 轻微纸纹噪声，避免纯色背景让版面检测过于理想
    rng = random.Random(20261205)
    for _ in range(900):
        x, y = rng.randrange(1000), rng.randrange(1400)
        shade = rng.randrange(225, 250)
        draw.point((x, y), fill=(shade, shade, shade))
    return image, draw


def _table_page(index: int) -> tuple[Image.Image, str]:
    image, draw = _canvas()
    title_font = _font("simhei.ttf", 42)
    cell_font = _font("simsun.ttc", 30)
    draw.text((330, 70), f"办公用品清单（第 {index} 页）", font=title_font, fill="#111111")
    top, left, row_h = 220, 80, 80
    widths = [100, 360, 140, 140, 140]
    lines = [TABLE_LINES[0], TABLE_LINES[index % 5 + 1], TABLE_LINES[5]]
    for r, row in enumerate(lines):
        y = top + r * row_h
        x = left
        for c, width in enumerate(widths):
            draw.rectangle((x, y, x + width, y + row_h), outline="#222222", width=2)
            draw.text((x + 12, y + 20), row[c], font=cell_font, fill="#111111")
            x += width
    note_font = _font("simkai.ttf", 26)
    draw.text((80, 560), f"备注：本页为第 {index} 组合成表格样本。", font=note_font, fill="#333333")
    text = "\n".join("\t".join(row) for row in lines) + f"\n备注：本页为第 {index} 组合成表格样本。"
    return image, text


def _hand_page(index: int) -> tuple[Image.Image, str]:
    image, draw = _canvas("#fbfaf4")
    title_font = _font("simkai.ttf", 48)
    body_font = _font("simkai.ttf", 34)
    draw.text((360, 70), HAND_LINES[0], font=title_font, fill="#1b2a4a")
    y = 190
    for line in HAND_LINES[1:]:
        draw.text((90, y), line, font=body_font, fill="#22304a")
        y += 72
    draw.text((560, 1160), f"记录人：测试员{index:02d}", font=_font("simkai.ttf", 30), fill="#22304a")
    text = "\n".join(HAND_LINES) + f"\n记录人：测试员{index:02d}"
    return image, text


def _ancient_page(index: int) -> tuple[Image.Image, str]:
    image, draw = _canvas("#efe6d2")
    title_font = _font("simkai.ttf", 52)
    body_font = _font("simkai.ttf", 34)
    draw.text((360, 60), ANCIENT_LINES[0], font=title_font, fill="#20180f")
    # 竖排：逐列从右往左，每列 10 字
    columns: list[str] = []
    for line in ANCIENT_LINES[1:]:
        while line:
            columns.append(line[:10])
            line = line[10:]
    for c, column in enumerate(columns):
        x = 860 - c * 90
        for r, char in enumerate(column):
            draw.text((x, 190 + r * 78), char, font=body_font, fill="#20180f")
    draw.ellipse((90, 1190, 190, 1290), outline="#9b2d20", width=5)
    draw.text((112, 1210), f"藏印{index:02d}", font=_font("simkai.ttf", 24), fill="#9b2d20")
    text = "\n".join(ANCIENT_LINES) + f"\n藏印{index:02d}"
    return image, text


def main() -> int:
    classes = {
        "table": _table_page,
        "handwriting": _hand_page,
        "ancient": _ancient_page,
    }
    manifest: dict[str, object] = {
        "schema_version": "golden-corpus/1",
        "synthetic": True,
        "note": "合成语料，仅用于 harness 与趋势；正式准确率需在授权真实扫描件上重跑。",
        "classes": {},
    }
    for name, builder in classes.items():
        directory = OUT / name
        directory.mkdir(parents=True, exist_ok=True)
        pages = []
        for index in range(1, 11):
            image, text = builder(index)
            rel = f"{name}/page_{index:02d}.png"
            image.save(OUT / rel, format="PNG", optimize=True)
            pages.append({"image": rel, "text": text})
        manifest["classes"][name] = pages  # type: ignore[index]
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {OUT} (30 pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

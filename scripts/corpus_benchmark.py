# SPDX-FileCopyrightText: 2026 ReSerendipity
# SPDX-License-Identifier: Apache-2.0
"""DOC-07：golden corpus 准确率 / 耗时基线。

默认只读取本地模型，不下载权重、不伪造结果。适配器未就绪时写
``status=BLOCKED-MODEL`` 的报告并以退出码 3 结束；真实基线需在模型环境
可用后运行同一命令，报告会记录模型 id、语料来源（合成/真实）与逐页耗时。
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from docscan_swift.adapters.base import OCRAdapter, OCRResult  # noqa: E402
from docscan_swift.adapters.lighton import LightOnAdapter  # noqa: E402
from docscan_swift.adapters.paddle import PaddleAdapter  # noqa: E402
from docscan_swift.config import Settings  # noqa: E402

DEFAULT_MANIFEST = ROOT / "benchmarks" / "golden_corpus" / "manifest.json"
REPORT_DIR = ROOT / "reports"


def normalize_text(text: str) -> str:
    """去掉 OCR 常见的排版空白，保留中文/标点/字母数字。"""
    return "".join(ch for ch in text if not ch.isspace())


def levenshtein(left: str, right: str) -> int:
    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)
    previous = list(range(len(right) + 1))
    for i, lch in enumerate(left, 1):
        current = [i]
        for j, rch in enumerate(right, 1):
            current.append(
                min(
                    previous[j] + 1,
                    current[j - 1] + 1,
                    previous[j - 1] + (lch != rch),
                )
            )
        previous = current
    return previous[-1]


def char_error_rate(reference: str, hypothesis: str) -> float:
    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return levenshtein(ref, hyp) / len(ref)


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    index = (len(ordered) - 1) * q
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    weight = index - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _result_text(result: OCRResult) -> str:
    if result.blocks:
        ordered = sorted(result.blocks, key=lambda block: (block.order is None, block.order or 0))
        return "\n".join(block.content for block in ordered if block.content)
    return result.markdown


def summarize(pages: Iterable[dict[str, Any]]) -> dict[str, Any]:
    rows = list(pages)
    by_class: dict[str, dict[str, Any]] = {}
    for row in rows:
        bucket = by_class.setdefault(row["class"], {"cers": [], "seconds": []})
        bucket["cers"].append(float(row["cer"]))
        bucket["seconds"].append(float(row["seconds"]))
    out: dict[str, Any] = {"overall": {}, "by_class": {}}
    all_cers = [float(row["cer"]) for row in rows]
    all_seconds = [float(row["seconds"]) for row in rows]
    out["overall"] = {
        "pages": len(rows),
        "mean_cer": round(statistics.fmean(all_cers), 4) if all_cers else None,
        "p50_cer": round(percentile(all_cers, 0.5), 4) if all_cers else None,
        "p95_cer": round(percentile(all_cers, 0.95), 4) if all_cers else None,
        "p50_seconds": round(percentile(all_seconds, 0.5), 3) if all_seconds else None,
        "p95_seconds": round(percentile(all_seconds, 0.95), 3) if all_seconds else None,
    }
    for name, bucket in by_class.items():
        cers = bucket["cers"]
        seconds = bucket["seconds"]
        out["by_class"][name] = {
            "pages": len(cers),
            "mean_cer": round(statistics.fmean(cers), 4),
            "p95_cer": round(percentile(cers, 0.95), 4),
            "p50_seconds": round(percentile(seconds, 0.5), 3),
            "p95_seconds": round(percentile(seconds, 0.95), 3),
        }
    return out


def build_adapter(name: str, settings: Settings) -> OCRAdapter:
    if name == "paddle":
        return PaddleAdapter(settings)
    if name == "lighton":
        return LightOnAdapter(settings)
    raise SystemExit(f"未知适配器: {name}")


def run(
    manifest_path: Path,
    adapter_name: str,
    limit: int | None,
    report_json: Path,
    report_md: Path,
) -> int:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    settings = Settings.from_env()
    adapter = build_adapter(adapter_name, settings)
    status = adapter.status()
    started_at = datetime.now(timezone.utc).isoformat()
    base = {
        "schema_version": "doc07-benchmark/1",
        "generated_at": started_at,
        "adapter": adapter_name,
        "model_id": getattr(adapter, "model_id", None),
        "manifest": str(manifest_path),
        "synthetic": bool(manifest.get("synthetic", False)),
        "corpus_note": manifest.get("note", ""),
    }

    if status.status != "READY":
        report = {**base, "status": "BLOCKED-MODEL", "reason": status.detail, "pages": []}
        _write(report, report_json, report_md)
        print(f"BLOCKED-MODEL: {status.detail}")
        return 3

    rows: list[dict[str, Any]] = []
    for class_name, pages in manifest["classes"].items():
        for page in pages[: limit or None]:
            image = manifest_path.parent / page["image"]
            before = time.perf_counter()
            result = adapter.recognize(image, {})
            elapsed = time.perf_counter() - before
            text = _result_text(result)
            rows.append(
                {
                    "class": class_name,
                    "image": page["image"],
                    "seconds": round(elapsed, 4),
                    "cer": round(char_error_rate(page["text"], text), 6),
                    "reference_chars": len(normalize_text(page["text"])),
                    "hypothesis_chars": len(normalize_text(text)),
                    "raw": asdict(result) if result.raw is not None else None,
                }
            )
    summary = summarize(rows)
    report = {**base, "status": "BASELINE", "summary": summary, "pages": rows}
    _write(report, report_json, report_md)
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def _write(report: dict[str, Any], report_json: Path, report_md: Path) -> None:
    report_json.parent.mkdir(parents=True, exist_ok=True)
    report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# DOC-07 Golden Corpus 基线",
        "",
        f"- 状态：**{report['status']}**",
        f"- 适配器：`{report['adapter']}` / 模型：`{report.get('model_id')}`",
        f"- 生成时间：{report['generated_at']}",
        f"- 合成语料：{report.get('synthetic')}",
        f"- 说明：{report.get('corpus_note', '')}",
        "",
    ]
    if report["status"] == "BLOCKED-MODEL":
        lines += [f"- 阻塞原因：{report.get('reason', '')}", ""]
    else:
        overall = report["summary"]["overall"]
        lines += [
            "## 总览",
            "",
            "| 指标 | 值 |",
            "|---|---|",
            f"| 页数 | {overall['pages']} |",
            f"| 平均 CER | {overall['mean_cer']} |",
            f"| CER p50 / p95 | {overall['p50_cer']} / {overall['p95_cer']} |",
            f"| 耗时 p50 / p95 (s) | {overall['p50_seconds']} / {overall['p95_seconds']} |",
            "",
            "## 分类",
            "",
            "| 类别 | 页数 | 平均 CER | CER p95 | 耗时 p50 (s) | 耗时 p95 (s) |",
            "|---|---|---|---|---|---|",
        ]
        for name, row in report["summary"]["by_class"].items():
            lines.append(
                f"| {name} | {row['pages']} | {row['mean_cer']} | {row['p95_cer']} | "
                f"{row['p50_seconds']} | {row['p95_seconds']} |"
            )
        lines += ["", "## 逐页", "", "| 类别 | 图片 | CER | 耗时 (s) |", "|---|---|---|---|"]
        for row in report["pages"]:
            lines.append(f"| {row['class']} | {row['image']} | {row['cer']} | {row['seconds']} |")
    report_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="DOC-07 golden corpus benchmark")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--adapter", choices=["paddle", "lighton"], default="paddle")
    parser.add_argument("--limit", type=int, default=None, help="每类最多跑 N 页（调试用）")
    parser.add_argument("--json", default=str(REPORT_DIR / "doc07-baseline.json"))
    parser.add_argument("--md", default=str(REPORT_DIR / "doc07-baseline.md"))
    args = parser.parse_args()
    return run(Path(args.manifest), args.adapter, args.limit, Path(args.json), Path(args.md))


if __name__ == "__main__":
    raise SystemExit(main())

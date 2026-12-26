"""DOC-07：golden corpus harness 的纯函数与语料完整性。"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "corpus_benchmark.py"
spec = importlib.util.spec_from_file_location("corpus_benchmark", SCRIPT)
bench = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(bench)


def test_corpus_has_three_classes_with_ten_pages_each():
    manifest = json.loads((ROOT / "benchmarks" / "golden_corpus" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "golden-corpus/1"
    assert manifest["synthetic"] is True
    assert set(manifest["classes"]) == {"table", "handwriting", "ancient"}
    for name, pages in manifest["classes"].items():
        assert len(pages) == 10, name
        for page in pages:
            assert (ROOT / "benchmarks" / "golden_corpus" / page["image"]).is_file()
            assert page["text"].strip()


def test_char_error_rate_ignores_layout_whitespace():
    assert bench.char_error_rate("合计 544.00", "合计544.00") == 0.0
    assert 0 < bench.char_error_rate("会议记录", "会议纪录") < 1
    assert bench.char_error_rate("abc", "") == 1.0


def test_summarize_reports_p50_p95():
    summary = bench.summarize(
        [
            {"class": "table", "cer": 0.1, "seconds": 1.0},
            {"class": "table", "cer": 0.3, "seconds": 3.0},
            {"class": "ancient", "cer": 0.2, "seconds": 2.0},
        ]
    )
    assert summary["overall"]["pages"] == 3
    assert summary["overall"]["p50_cer"] == 0.2
    assert summary["by_class"]["table"]["pages"] == 2
    assert summary["by_class"]["table"]["p95_cer"] == 0.29

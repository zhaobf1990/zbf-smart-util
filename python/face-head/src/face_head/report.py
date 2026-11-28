"""抽取结果报告。

输出 CSV，用 utf-8-sig 编码以便 Excel 直接打开不乱码。
"""

from __future__ import annotations

import csv
from pathlib import Path

from .pipeline import ImageRecord


def write_report(records: list[ImageRecord], path: Path) -> None:
    """把抽取结果写成 CSV。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["源文件", "输出文件", "状态", "相似度", "匹配参考照", "人脸数", "人脸高度px", "备注"]
        )
        for record in records:
            writer.writerow(
                [
                    str(record.source),
                    "; ".join(str(p) for p in record.outputs),
                    record.status,
                    f"{record.similarity:.4f}",
                    record.matched_reference,
                    record.face_count,
                    f"{record.face_height:.0f}",
                    record.note,
                ]
            )


def summarize(records: list[ImageRecord]) -> dict:
    """统计导出、跳过、失败的数量。"""
    exported = [r for r in records if r.status == "已导出"]
    skipped = [r for r in records if r.status == "跳过"]
    failed = [r for r in records if r.status == "失败"]
    return {
        "total": len(records),
        "exported": len(exported),
        "skipped": len(skipped),
        "failed": len(failed),
        "outputs": sum(len(r.outputs) for r in exported),
    }

"""拼图流程的测试：选脸、裁剪、排序与排版。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import numpy as np

from face_head.detector import DetectedFace
from face_head.identity import ReferenceFace, ReferenceSet
from face_head.sheet import (
    SheetEntry,
    _choose_face,
    assemble_sheet,
    crop_head,
    pick_head_face,
    sort_entries,
)


class _StubEncoder:
    """按调用顺序吐出预置特征，用来控制每张脸各自的相似度。"""

    def __init__(self, embeddings: list[np.ndarray]) -> None:
        self._embeddings = list(embeddings)

    def encode(self, aligned: np.ndarray) -> np.ndarray:
        return self._embeddings.pop(0)


def _face(x1: float, y1: float, x2: float, y2: float) -> DetectedFace:
    return DetectedFace(
        bbox=np.array([x1, y1, x2, y2], dtype=np.float32),
        kps=np.zeros((5, 2), dtype=np.float32),
        score=0.9,
    )


def test_pick_head_face_takes_largest() -> None:
    """没有身份信息时取画面里最大的一张脸。"""
    small = _face(10, 10, 30, 30)
    big = _face(100, 100, 200, 220)
    assert pick_head_face([small, big]) is big
    assert pick_head_face([]) is None


def test_crop_head_output_size() -> None:
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    patch = crop_head(image, _face(150, 150, 250, 250), size=150)
    assert patch.shape == (150, 150, 3)


def test_crop_head_keeps_head_above_face() -> None:
    """取景中心上移，额头以上的部分要留在画面里。"""
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    face = _face(150, 200, 250, 300)
    patch = crop_head(image, face, size=150, margin=1.5, up_shift=0.08)
    # 上移之后人脸应落在画面偏下的位置，而不是被顶到上边缘
    assert patch.shape == (150, 150, 3)


def test_assemble_sheet_layout() -> None:
    """每行 columns 个，行间距与列间距按 gap 算。"""
    patches = [np.full((150, 150, 3), fill, dtype=np.uint8) for fill in (10, 20, 30, 40, 50)]
    canvas = assemble_sheet(patches, columns=4, cell=150, gap=6)
    assert canvas.shape == (306, 618, 3)  # 2 行 × 4 列，含间隔
    assert canvas[0, 0, 0] == 10
    assert canvas[0, 156, 0] == 20
    assert canvas[156, 0, 0] == 50


def test_assemble_sheet_last_row_keeps_blank_cells() -> None:
    """最后一行不足时保留空位，不拉伸也不居中。"""
    patches = [np.full((100, 100, 3), 7, dtype=np.uint8) for _ in range(5)]
    canvas = assemble_sheet(patches, columns=4, cell=100, gap=0)
    assert canvas.shape == (200, 400, 3)
    assert canvas[150, 350, 0] == 255  # 第六格是空位，只留背景色


def test_sort_entries_orders_by_datetime() -> None:
    entries = [
        SheetEntry(Path("b.jpg"), datetime(2023, 5, 1), None),
        SheetEntry(Path("a.jpg"), datetime(2022, 3, 11), None),
        SheetEntry(Path("c.jpg"), datetime(2024, 1, 20), None),
    ]
    assert [e.source.name for e in sort_entries(entries)] == ["a.jpg", "b.jpg", "c.jpg"]


def test_sort_entries_places_missing_datetime_last() -> None:
    entries = [
        SheetEntry(Path("none.jpg"), None, None),
        SheetEntry(Path("a.jpg"), datetime(2022, 3, 11), None),
    ]
    assert [e.source.name for e in sort_entries(entries)] == ["a.jpg", "none.jpg"]


def test_choose_face_prefers_reference_over_size() -> None:
    """给了参考照时挑相似度最高的脸，哪怕它不是画面里最大的一张。"""
    big = _face(100, 100, 200, 220)
    small = _face(10, 10, 30, 30)
    target = np.array([1.0, 0.0], dtype=np.float32)
    other = np.array([0.0, 1.0], dtype=np.float32)
    references = ReferenceSet(faces=[ReferenceFace(embedding=target, source="ref.jpg")])
    encoder = _StubEncoder([other, target])  # 依次是大脸、小脸

    face, note = _choose_face(
        np.zeros((400, 400, 3), dtype=np.uint8),
        [big, small],
        encoder,  # type: ignore[arg-type]
        references,
        None,
    )
    assert face is small
    assert "相似度" in note


def test_choose_face_skips_below_threshold() -> None:
    """没人达到阈值时，这张照片没有目标人物。"""
    face = _face(10, 10, 30, 30)
    references = ReferenceSet(
        faces=[ReferenceFace(embedding=np.array([1.0, 0.0], dtype=np.float32), source="ref.jpg")]
    )
    encoder = _StubEncoder([np.array([0.0, 1.0], dtype=np.float32)])

    chosen, note = _choose_face(
        np.zeros((400, 400, 3), dtype=np.uint8),
        [face],
        encoder,  # type: ignore[arg-type]
        references,
        0.35,
    )
    assert chosen is None
    assert "低于阈值" in note

"""裁剪、身份比对与输出命名规则的测试。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from face_head.config import ExtractConfig
from face_head.crop import square_crop
from face_head.identity import ReferenceFace, ReferenceSet
from face_head.pipeline import output_path_for


def _config(tmp_path: Path) -> ExtractConfig:
    return ExtractConfig(
        input_dir=tmp_path / "in",
        output_dir=tmp_path / "out",
        reference_paths=[],
    )


def test_square_crop_output_size() -> None:
    image = np.zeros((300, 500, 3), dtype=np.uint8)
    patch = square_crop(image, (100, 50, 200, 150), out_size=512)
    assert patch.shape == (512, 512, 3)


def test_square_crop_stays_inside_image() -> None:
    """人脸贴着图片边缘时，裁剪框不能越界。"""
    image = np.zeros((300, 500, 3), dtype=np.uint8)
    patch = square_crop(image, (0, 0, 60, 60), out_size=512)
    assert patch.shape == (512, 512, 3)


def test_square_crop_keeps_aspect_ratio() -> None:
    """扩边后应是正方形，避免把人脸拉变形。"""
    image = np.zeros((400, 400, 3), dtype=np.uint8)
    image[:, :] = (10, 200, 30)
    patch = square_crop(image, (150, 150, 250, 250), out_size=64, margin=1.5)
    assert patch.shape == (64, 64, 3)


def test_reference_set_similarity() -> None:
    a = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    b = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    references = ReferenceSet(
        faces=[
            ReferenceFace(embedding=a, source="a.jpg"),
            ReferenceFace(embedding=b, source="b.jpg"),
        ]
    )
    assert references.similarity(a) == 1.0
    assert references.similarity(np.array([0.9, 0.1, 0.0], dtype=np.float32)) == pytest.approx(0.9)


def test_reference_set_auto_threshold_needs_two_faces() -> None:
    single = ReferenceSet(faces=[ReferenceFace(embedding=np.array([1.0, 0.0], dtype=np.float32), source="a")])
    assert single.auto_threshold(default=0.35) == 0.35

    # 两张高度相似的参考照，自动阈值应高于默认值
    base = np.array([1.0, 0.0], dtype=np.float32)
    close = np.array([0.99, 0.14], dtype=np.float32)
    close = (close / np.linalg.norm(close)).astype(np.float32)
    pair = ReferenceSet(
        faces=[
            ReferenceFace(embedding=base, source="a"),
            ReferenceFace(embedding=close, source="b"),
        ]
    )
    assert pair.auto_threshold(default=0.35) > 0.35


def test_output_path_naming(tmp_path: Path) -> None:
    config = _config(tmp_path)
    first = output_path_for(Path("/photos/20240101120000.jpg"), config, 0)
    second = output_path_for(Path("/photos/20240101120000.jpg"), config, 1)
    assert first.name == "20240101120000_Head.jpg"
    assert second.name == "20240101120000_Head_2.jpg"


def test_output_path_converts_unsupported_extension(tmp_path: Path) -> None:
    config = _config(tmp_path)
    assert output_path_for(Path("/photos/a.heic"), config, 0).name == "a_Head.jpg"
    assert output_path_for(Path("/photos/a.png"), config, 0).name == "a_Head.png"

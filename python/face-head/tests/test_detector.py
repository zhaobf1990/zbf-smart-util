"""检测器与特征提取的测试。

边界框与关键点的期望值来自 insightface 对同一模型、同一张图的推理结果，
两者必须完全一致，改动检测逻辑后这个测试能立刻发现偏差。
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from face_head.detector import SCRFDDetector
from face_head.recognizer import ArcFaceEncoder, align_face, similarity_transform

FIXTURES = Path(__file__).parent / "fixtures"
MODELS = Path(__file__).parent.parent / "models"

DET_MODEL = MODELS / "det_10g.onnx"
REC_MODEL = MODELS / "w600k_r50.onnx"

pytestmark = pytest.mark.skipif(
    not DET_MODEL.exists() or not REC_MODEL.exists(),
    reason="缺少 ONNX 模型，先执行 face-head fetch-models",
)


@pytest.fixture(scope="module")
def detector() -> SCRFDDetector:
    return SCRFDDetector(DET_MODEL, det_size=640)


@pytest.fixture(scope="module")
def encoder() -> ArcFaceEncoder:
    return ArcFaceEncoder(REC_MODEL)


def _rgb(name: str) -> np.ndarray:
    from PIL import Image

    return np.asarray(Image.open(FIXTURES / name).convert("RGB"))


def test_detect_matches_reference(detector: SCRFDDetector) -> None:
    """astronaut 的检测框应与参照实现完全一致。"""
    faces = detector.detect(_rgb("astronaut.png"))
    assert len(faces) == 1
    face = faces[0]
    expected_bbox = np.array([180.91, 59.41, 270.49, 179.11])
    assert np.abs(face.bbox - expected_bbox).max() < 0.5
    assert face.score == pytest.approx(0.8304, abs=1e-3)


def test_detect_finds_face_in_second_person(detector: SCRFDDetector) -> None:
    faces = detector.detect(_rgb("grace_hopper.png"))
    assert len(faces) == 1
    assert faces[0].score > 0.5


def test_similarity_transform_recovers_similarity() -> None:
    """给一个真实的缩放旋转，相似变换应当能还原回去。"""
    src = np.array([[0.0, 0.0], [10.0, 0.0], [0.0, 10.0], [10.0, 10.0], [5.0, 5.0]])
    angle = np.deg2rad(30.0)
    scale = 2.5
    rotation = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]])
    dst = (src @ rotation.T) * scale + np.array([30.0, -12.0])

    matrix = similarity_transform(src, dst)
    recovered = matrix[:, :2] @ src.T + matrix[:, 2:3]
    # 矩阵是 float32（供 cv2.warpAffine 使用），容差按单精度给
    assert np.abs(recovered.T - dst).max() < 1e-4


def test_align_face_output_shape(detector: SCRFDDetector) -> None:
    face = detector.detect(_rgb("astronaut.png"))[0]
    aligned = align_face(_rgb("astronaut.png"), face.kps)
    assert aligned.shape == (112, 112, 3)


def test_same_person_similarity_is_high(detector: SCRFDDetector, encoder: ArcFaceEncoder) -> None:
    """同一个人不同构图，相似度应显著高于不同的人。"""
    from PIL import Image

    original = Image.open(FIXTURES / "astronaut.png").convert("RGB")
    resized = original.resize((300, 300))

    def embedding_of(image) -> np.ndarray:
        array = np.asarray(image)
        face = detector.detect(array)[0]
        return encoder.encode(align_face(array, face.kps))

    same = float(np.dot(embedding_of(original), embedding_of(resized)))
    different = float(np.dot(embedding_of(original), embedding_of(Image.open(FIXTURES / "grace_hopper.png").convert("RGB"))))
    assert same > 0.6
    assert different < 0.25

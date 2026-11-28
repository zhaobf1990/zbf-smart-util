"""ArcFace 人脸特征提取：五点相似性对齐 + ONNX 前向。

对齐把五点关键点映射到 ArcFace 标准模板，模型输入为 (pixel - 127.5) / 127.5 的 RGB。
"""

from __future__ import annotations

import cv2
import numpy as np
import onnxruntime as ort

# ArcFace 112x112 标准模板的五个关键点：左眼、右眼、鼻尖、左嘴角、右嘴角
ARCFACE_TEMPLATE = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)

ARCFACE_SIZE = 112


def similarity_transform(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """求 src -> dst 的相似变换矩阵，形状 (2, 3)。

    相似变换只允许缩放、旋转、平移，不允许镜像或形变，五个点刚好能定死这四个自由度。
    以最小二乘直接解出 (缩放*cos, 缩放*sin, tx, ty) 四个未知量。
    """
    src = np.asarray(src, dtype=np.float64)
    dst = np.asarray(dst, dtype=np.float64)
    count = len(src)

    design = np.zeros((count * 2, 4), dtype=np.float64)
    values = np.zeros(count * 2, dtype=np.float64)
    for i in range(count):
        sx, sy = src[i]
        design[2 * i] = (sx, -sy, 1.0, 0.0)
        values[2 * i] = dst[i, 0]
        design[2 * i + 1] = (sy, sx, 0.0, 1.0)
        values[2 * i + 1] = dst[i, 1]

    solution, *_ = np.linalg.lstsq(design, values, rcond=None)
    u, v, tx, ty = solution
    return np.array([[u, -v, tx], [v, u, ty]], dtype=np.float32)


def align_face(image_rgb: np.ndarray, kps: np.ndarray, size: int = ARCFACE_SIZE) -> np.ndarray:
    """把关键点对齐到标准模板，返回 size x size 的正脸图。"""
    template = ARCFACE_TEMPLATE * (size / ARCFACE_SIZE)
    # M 描述「图像坐标 -> 模板坐标」，cv2.warpAffine 内部会自行求逆
    matrix = similarity_transform(kps, template)
    return cv2.warpAffine(image_rgb, matrix, (size, size), flags=cv2.INTER_LINEAR, borderValue=0)


class ArcFaceEncoder:
    """ArcFace 特征编码器，输出 512 维 L2 归一化向量。"""

    def __init__(self, model_path, providers: list[str] | None = None) -> None:
        self.session = ort.InferenceSession(
            str(model_path),
            providers=providers or ["CPUExecutionProvider"],
        )
        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        self.input_size = tuple(int(v) for v in model_input.shape[2:4][::-1])
        self.output_names = [o.name for o in self.session.get_outputs()]

    def encode(self, aligned_rgb: np.ndarray) -> np.ndarray:
        """对已对齐的正脸图提取特征。"""
        blob = ((aligned_rgb.astype(np.float32) - 127.5) / 127.5).transpose(2, 0, 1)[None]
        output = self.session.run(self.output_names, {self.input_name: blob})[0]
        embedding = output.reshape(-1).astype(np.float32)
        norm = float(np.linalg.norm(embedding))
        return embedding / norm if norm > 0 else embedding

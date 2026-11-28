"""SCRFD 人脸检测器（ONNX Runtime）。

模型为 9 输出张量的 SCRFD（det_10g）：3 个 FPN 尺度各输出分数、边界框距离、5 点关键点偏移。
- 输出顺序：第 idx 个尺度的分数 / 框 / 关键点分别位于 net_out[idx]、net_out[idx+3]、net_out[idx+6]
- anchor 取特征图格子的左上角坐标乘以 stride，框与关键点都是相对该 anchor 的距离
- 关键点为 5 组 (dx, dy) 偏移，全部相对同一个 anchor 中心
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import onnxruntime as ort

# FPN 三个尺度对应的步长
FPN_STRIDES: tuple[int, ...] = (8, 16, 32)
# 每个尺度输出的张量个数（分数、框、关键点）
FMC = 3
# 每个格子上的 anchor 副本数
NUM_ANCHORS = 2
# 关键点个数
NUM_KPS = 5


@dataclass
class DetectedFace:
    """一张检测到的人脸。"""

    bbox: np.ndarray
    """(4,) 边界框 x1, y1, x2, y2，原图像素坐标。"""

    kps: np.ndarray
    """(5, 2) 五点关键点，原图像素坐标，顺序与 ArcFace 模板一致。"""

    score: float
    """检测置信度。"""


def _distance2bbox(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """把「到四条边的距离」解码成边界框。"""
    x1 = points[:, 0] - distance[:, 0]
    y1 = points[:, 1] - distance[:, 1]
    x2 = points[:, 0] + distance[:, 2]
    y2 = points[:, 1] + distance[:, 3]
    return np.stack([x1, y1, x2, y2], axis=-1)


def _distance2kps(points: np.ndarray, distance: np.ndarray) -> np.ndarray:
    """把「相对 anchor 的偏移」解码成 5 个关键点，返回 (N, 5, 2)。"""
    preds = []
    for i in range(0, distance.shape[1], 2):
        preds.append(points[:, 0] + distance[:, i])
        preds.append(points[:, 1] + distance[:, i + 1])
    return np.stack(preds, axis=-1).reshape(-1, NUM_KPS, 2)


def nms(dets: np.ndarray, threshold: float) -> list[int]:
    """标准 NMS，返回保留下来的下标（按分数从高到低处理）。"""
    if dets.size == 0:
        return []
    x1, y1, x2, y2 = dets[:, 0], dets[:, 1], dets[:, 2], dets[:, 3]
    scores = dets[:, 4]
    areas = (x2 - x1 + 1) * (y2 - y1 + 1)
    order = np.argsort(-scores, kind="stable")

    keep: list[int] = []
    while order.size > 0:
        i = order[0]
        keep.append(int(i))
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0.0, xx2 - xx1 + 1) * np.maximum(0.0, yy2 - yy1 + 1)
        overlap = inter / (areas[i] + areas[order[1:]] - inter)
        order = order[np.where(overlap <= threshold)[0] + 1]
    return keep


class SCRFDDetector:
    """SCRFD 人脸检测器。"""

    def __init__(
        self,
        model_path,
        det_size: int = 640,
        score_thresh: float = 0.4,
        nms_thresh: float = 0.4,
        providers: list[str] | None = None,
    ) -> None:
        self.session = ort.InferenceSession(
            str(model_path),
            providers=providers or ["CPUExecutionProvider"],
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_names = [o.name for o in self.session.get_outputs()]
        self.det_size = det_size
        self.score_thresh = score_thresh
        self.nms_thresh = nms_thresh
        self._center_cache: dict[tuple[int, int, int], np.ndarray] = {}

    def _anchor_centers(self, height: int, width: int, stride: int) -> np.ndarray:
        """生成 anchor 中心：特征图格子左上角坐标乘以 stride，每格 NUM_ANCHORS 份。"""
        key = (height, width, stride)
        cached = self._center_cache.get(key)
        if cached is not None:
            return cached
        grid = np.stack(np.mgrid[:height, :width][::-1], axis=-1).astype(np.float32)
        centers = (grid * stride).reshape(-1, 2)
        if NUM_ANCHORS > 1:
            centers = np.stack([centers] * NUM_ANCHORS, axis=1).reshape(-1, 2)
        self._center_cache[key] = centers
        return centers

    def _forward(self, det_img: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """在等比填充后的画布上推理，返回所有尺度的分数、框、关键点。"""
        # 模型输入为 RGB，数值 (pixel - 127.5) / 128
        blob = ((det_img.astype(np.float32) - 127.5) / 128.0).transpose(2, 0, 1)[None]
        outs = self.session.run(self.output_names, {self.input_name: blob})
        input_height, input_width = blob.shape[2], blob.shape[3]

        score_list, bbox_list, kps_list = [], [], []
        for idx, stride in enumerate(FPN_STRIDES):
            scores = outs[idx].reshape(-1)
            bbox_preds = outs[idx + FMC] * stride
            kps_preds = outs[idx + FMC * 2] * stride

            height = input_height // stride
            width = input_width // stride
            centers = self._anchor_centers(height, width, stride)

            positive = np.where(scores >= self.score_thresh)[0]
            score_list.append(scores[positive])
            bbox_list.append(_distance2bbox(centers, bbox_preds)[positive])
            kps_list.append(_distance2kps(centers, kps_preds)[positive])

        if not score_list or sum(s.size for s in score_list) == 0:
            return (
                np.empty((0,), dtype=np.float32),
                np.empty((0, 4), dtype=np.float32),
                np.empty((0, NUM_KPS, 2), dtype=np.float32),
            )
        return (
            np.concatenate(score_list),
            np.concatenate(bbox_list),
            np.concatenate(kps_list),
        )

    def detect(self, image_rgb: np.ndarray, det_size: int | None = None) -> list[DetectedFace]:
        """检测图片中的人脸，坐标已还原到原图尺度。"""
        det_size = det_size or self.det_size
        height, width = image_rgb.shape[:2]
        im_ratio = height / width
        model_ratio = det_size / det_size

        # 等比缩放后贴到左上角，其余区域补零，与模型训练时的输入分布一致
        if im_ratio > model_ratio:
            new_height = det_size
            new_width = int(new_height / im_ratio)
        else:
            new_width = det_size
            new_height = int(new_width * im_ratio)
        det_scale = new_height / height

        resized = cv2.resize(image_rgb, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
        det_img = np.zeros((det_size, det_size, 3), dtype=np.uint8)
        det_img[:new_height, :new_width] = resized

        scores, bboxes, kpss = self._forward(det_img)
        if scores.size == 0:
            return []

        bboxes = bboxes / det_scale
        kpss = kpss / det_scale

        dets = np.hstack((bboxes, scores[:, None])).astype(np.float32, copy=False)
        order = np.argsort(-scores, kind="stable")
        dets = dets[order]
        kpss = kpss[order]

        keep = nms(dets, self.nms_thresh)
        return [
            DetectedFace(bbox=dets[i, :4], kps=kpss[i], score=float(dets[i, 4]))
            for i in keep
        ]

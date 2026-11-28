"""人脸裁剪：把检测框扩成正方形后缩放到目标尺寸。

输出要求 512x512，直接把非正方形框拉伸会让人脸变形，因此先扩边成正方形再等比缩放。
"""

from __future__ import annotations

import cv2
import numpy as np


def square_crop(
    rgb: np.ndarray,
    bbox: tuple[float, float, float, float],
    out_size: int = 512,
    margin: float = 1.5,
    up_shift: float = 0.05,
) -> np.ndarray:
    """裁剪人脸正方形区域并缩放到 out_size。

    bbox 为 (x1, y1, x2, y2) 原图像素坐标。
    margin 控制扩边倍数，1.0 表示紧贴检测框。
    up_shift 把取景中心略微上移，让额头不至于被切掉。
    """
    height, width = rgb.shape[:2]
    x1, y1, x2, y2 = bbox

    face_w = max(x2 - x1, 1.0)
    face_h = max(y2 - y1, 1.0)
    side = max(face_w, face_h) * margin

    center_x = (x1 + x2) / 2.0
    center_y = (y1 + y2) / 2.0 - up_shift * side

    left = int(round(center_x - side / 2.0))
    top = int(round(center_y - side / 2.0))
    right = int(round(center_x + side / 2.0))
    bottom = int(round(center_y + side / 2.0))

    # 裁剪框越界时先平移回图内，平移不下（图片比裁剪框还小）则退化为贴边裁剪
    left = max(0, min(left, width - 1))
    top = max(0, min(top, height - 1))
    right = max(left + 1, min(right, width))
    bottom = max(top + 1, min(bottom, height))

    patch = rgb[top:bottom, left:right]
    return cv2.resize(patch, (out_size, out_size), interpolation=cv2.INTER_LANCZOS4)

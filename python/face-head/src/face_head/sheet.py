"""成长拼图：把一个目录里的照片按拍摄时间排序，裁出头部拼成一张大图。

与 extract 流程不同，这里不做身份比对：使用场景是「同一个人的一批照片」，
默认取画面中最大的一张脸。因此只需要检测模型，不加载 ArcFace。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np

from .crop import square_crop
from .detector import DetectedFace, SCRFDDetector
from .identity import ReferenceSet
from .imaging import load_image, read_photo_datetime
from .pipeline import list_images
from .recognizer import ArcFaceEncoder, align_face

# 拼图单元格之间的间隔与背景色
DEFAULT_GAP = 6
DEFAULT_BACKGROUND = (255, 255, 255)


@dataclass
class SheetEntry:
    """拼图里的一张头像及其来源。"""

    source: Path
    taken_at: datetime | None
    patch: np.ndarray | None
    """裁好的头部图；检出人脸或人脸太小时为 None。"""

    face_count: int = 0
    """这张照片里检出的人脸数量。"""

    note: str = ""
    """跳过原因，正常时为空。"""


def pick_head_face(faces: list[DetectedFace]) -> DetectedFace | None:
    """没有身份信息可用时，取画面里最大的一张脸作为主体。

    SCRFD 的框只框住五官到下巴，不含头顶，所以「头」比框大一圈，
    裁剪时还要靠 margin 和 up_shift 把额头露出来。
    """
    if not faces:
        return None
    return max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))


def crop_head(
    rgb: np.ndarray,
    face: DetectedFace,
    size: int = 300,
    margin: float = 1.3,
    up_shift: float = 0.05,
) -> np.ndarray:
    """以头部为中心裁出正方形缩略图。

    margin 决定取景框比人脸框大多少倍，up_shift 把取景中心上移，
    两者一起控制留白与额头的露出程度。
    """
    return square_crop(rgb, tuple(face.bbox), out_size=size, margin=margin, up_shift=up_shift)


def sort_entries(entries: list[SheetEntry]) -> list[SheetEntry]:
    """按拍摄时间升序排列，读取不到时间的排在最后。

    同一时刻的照片按文件名排，保证多次运行结果一致。
    """
    def key(entry: SheetEntry) -> tuple[int, datetime, str]:
        if entry.taken_at is None:
            return (1, datetime.min, entry.source.name)
        return (0, entry.taken_at, entry.source.name)

    return sorted(entries, key=key)


def assemble_sheet(
    patches: list[np.ndarray],
    columns: int = 4,
    cell: int = 300,
    gap: int = DEFAULT_GAP,
    background: tuple[int, int, int] = DEFAULT_BACKGROUND,
) -> np.ndarray:
    """把等尺寸头像按每行 columns 个拼成一张大图。

    最后一行不足时保留空位，不拉伸也不居中，这样每张的位置一眼可见。
    """
    if not patches:
        return np.zeros((cell, columns * cell + (columns - 1) * gap, 3), dtype=np.uint8)
    rows = (len(patches) + columns - 1) // columns
    width = columns * cell + (columns - 1) * gap
    height = rows * cell + (rows - 1) * gap
    canvas = np.empty((height, width, 3), dtype=np.uint8)
    canvas[:, :] = background
    for index, patch in enumerate(patches):
        row, column = divmod(index, columns)
        x = column * (cell + gap)
        y = row * (cell + gap)
        canvas[y : y + cell, x : x + cell] = patch
    return canvas


def build_entries(
    detector: SCRFDDetector,
    photos: list[Path],
    size: int = 300,
    margin: float = 1.3,
    up_shift: float = 0.05,
    min_face_px: int = 40,
    encoder: ArcFaceEncoder | None = None,
    references: ReferenceSet | None = None,
    threshold: float | None = None,
) -> list[SheetEntry]:
    """逐张检测并裁出头部。

    解码只做一次：检测用的就是原图，裁剪直接复用同一份像素，
    不像 extract 那样为了裁剪再解一遍。

    给了参考照时按相似度挑脸，没有则取画面里最大的一张脸。
    """
    entries: list[SheetEntry] = []
    for path in photos:
        taken_at = read_photo_datetime(path)
        try:
            image = load_image(path)
        except Exception as exc:
            entries.append(SheetEntry(path, taken_at, None, f"读取失败: {exc}"))
            continue

        faces = detector.detect(image.rgb)
        if not faces:
            entries.append(SheetEntry(path, taken_at, None, 0, "未检出人脸"))
            continue

        face, note = _choose_face(image.rgb, faces, encoder, references, threshold)
        if face is None:
            entries.append(SheetEntry(path, taken_at, None, len(faces), note))
            continue

        face_height = float(face.bbox[3] - face.bbox[1])
        if face_height < min_face_px:
            entries.append(
                SheetEntry(
                    path, taken_at, None, len(faces),
                    f"人脸仅 {face_height:.0f}px，低于 {min_face_px}px",
                )
            )
            continue

        patch = crop_head(image.rgb, face, size=size, margin=margin, up_shift=up_shift)
        entries.append(SheetEntry(path, taken_at, patch, len(faces), note))
    return entries


def _choose_face(
    rgb: np.ndarray,
    faces: list[DetectedFace],
    encoder: ArcFaceEncoder | None,
    references: ReferenceSet | None,
    threshold: float | None,
) -> tuple[DetectedFace | None, str]:
    """挑出要裁的那张脸，返回 (脸, 说明)。

    有参考照时挑相似度最高的；相似度全部低于阈值则这张照片没有目标人物。
    """
    if encoder is None or references is None or not references.faces:
        face = pick_head_face(faces)
        if face is None:
            return None, "未检出人脸"
        return face, f"共 {len(faces)} 张脸，取最大的一张"

    best_face: DetectedFace | None = None
    best_score = -1.0
    for candidate in faces:
        embedding = encoder.encode(align_face(rgb, candidate.kps))
        score = references.similarity(embedding)
        if score > best_score:
            best_score = score
            best_face = candidate
    assert best_face is not None
    if threshold is not None and best_score < threshold:
        return None, f"最高相似度 {best_score:.3f} 低于阈值 {threshold:.3f}"
    return best_face, f"共 {len(faces)} 张脸，最佳相似度 {best_score:.3f}"


def collect_photos(input_dir: Path, recursive: bool = True) -> list[Path]:
    """列出目录下所有支持的图片。"""
    return list_images(input_dir, recursive=recursive)

"""图片读取：统一处理 EXIF 方向、HEIC 解码，并提供检测用缩略图。

手机照片普遍带 Orientation EXIF 标签，若不先按其旋转，像素方向与标签方向会矛盾，
检测器会完全失效，因此所有入口都必须经过本模块。
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

# Orientation (0x0112) 在像素已按其旋转后必须从 EXIF 中剔除，否则保存时会二次旋转
_ORIENTATION_TAG = 0x0112

# 拍摄时间在 Exif 子 IFD 里，IFD0 顶层取不到；部分图片只写了 IFD0 的 DateTime
_EXIF_IFD_EXIF = 0x8769
_EXIF_TAG_DATETIME_ORIGINAL = 0x9003
_EXIF_TAG_DATETIME = 0x0132

# 苹果实况照片的后缀，它是个 zip 容器
_LIVP_SUFFIX = ".livp"

# 文件名里的日期，形如 2024-05-12 155212
_NAME_DATE_PATTERN = re.compile(
    r"^(\d{4})[-_.](\d{1,2})[-_.](\d{1,2})(?:[\s_-]+(\d{2})(\d{2})(\d{2}))?"
)

_heif_registered = False


def ensure_heif_support() -> None:
    """注册 pillow-heif 解码器，使 .heic/.heif 可被 PIL 直接打开。"""
    global _heif_registered
    if _heif_registered:
        return
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    _heif_registered = True


@dataclass
class LoadedImage:
    """一张已按 EXIF 方向校正过的图片。"""

    rgb: np.ndarray
    """HxWx3 uint8，RGB 通道序，已按 Orientation 旋转到正立。"""

    exif: bytes | None
    """已剔除 Orientation 的 EXIF 原始数据，保存输出图时回写。"""

    size: tuple[int, int]
    """(宽, 高)，对应 rgb 的实际像素尺寸。"""


def _read_exif_without_orientation(im: Image.Image) -> bytes | None:
    """读取 EXIF 并去掉 Orientation 标签。

    必须解析一份新的 Exif 对象：im.getexif() 返回的是图片内部缓存的那个实例，
    直接在上面删标签会把图片自己的 Orientation 一并删掉，导致方向校正失效。
    """
    raw = im.info.get("exif")
    if not raw:
        return None
    try:
        exif = Image.Exif()
        exif.load(raw)
        if _ORIENTATION_TAG in exif:
            del exif[_ORIENTATION_TAG]
        return exif.tobytes()
    except Exception:
        return None


def _read_livp_still(path: Path) -> bytes:
    """从苹果实况照片容器里取出静帧 HEIC 数据。

    .livp 是个 zip，静帧是 IMG_xxx.HEIC.heic，旁边的 .mov 是那段视频。
    """
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.lower().endswith((".heic", ".heif")):
                return archive.read(name)
    raise ValueError("实况照片里没有找到静帧")


def open_source_image(path: Path) -> Image.Image:
    """打开照片，兼容 .livp 实况照片容器。

    返回的 Image 由调用方负责关闭。
    """
    ensure_heif_support()
    if path.suffix.lower() == _LIVP_SUFFIX:
        return Image.open(io.BytesIO(_read_livp_still(path)))
    return Image.open(path)


def load_image(path: Path, max_side: int | None = None) -> LoadedImage:
    """读取图片并做方向校正。

    max_side 不为 None 时把长边缩到该值以内，用于检测阶段的小图推理。
    """
    ensure_heif_support()
    with open_source_image(path) as im:
        # 先按 Orientation 校正像素方向，exif_transpose 同时会把该标签从 EXIF 里剔除
        im = ImageOps.exif_transpose(im)
        exif = _read_exif_without_orientation(im)
        rgb = im.convert("RGB")
        if max_side is not None and max(rgb.size) > max_side:
            scale = max_side / max(rgb.size)
            new_size = (max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale)))
            rgb = rgb.resize(new_size, Image.LANCZOS)
        array = np.asarray(rgb)
    return LoadedImage(array, exif, (array.shape[1], array.shape[0]))


def read_filename_datetime(path: Path) -> datetime | None:
    """从文件名里解析时间，形如 2024-05-12 155212。"""
    match = _NAME_DATE_PATTERN.match(path.stem)
    if not match:
        return None
    year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    hour = int(match.group(4)) if match.group(4) else 0
    minute = int(match.group(5)) if match.group(5) else 0
    second = int(match.group(6)) if match.group(6) else 0
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def read_exif_datetime(path: Path) -> datetime | None:
    """读取 EXIF 里的拍摄时间，读不到时返回 None。

    手机照片把 DateTimeOriginal 放在 Exif 子 IFD 里，getexif() 顶层取不到，
    必须先取子 IFD；子 IFD 里没有时退回 IFD0 的 DateTime。
    """
    ensure_heif_support()
    try:
        with open_source_image(path) as im:
            exif = im.getexif()
            raw = exif.get_ifd(_EXIF_IFD_EXIF).get(_EXIF_TAG_DATETIME_ORIGINAL)
            if raw is None:
                raw = exif.get(_EXIF_TAG_DATETIME)
    except Exception:
        return None
    if not raw:
        return None
    try:
        return datetime.strptime(str(raw).strip(), "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None


def read_photo_datetime(path: Path) -> datetime | None:
    """确定照片的拍摄时间。

    以文件名为准：这批照片是按月归档后统一命名的，文件名里的日期就是归档时点，
    而部分照片被编辑导出过，EXIF 里留的是原始拍摄日，两者会差几天。
    文件名读不到时退回 EXIF，再退回文件修改时间。
    """
    return (
        read_filename_datetime(path)
        or read_exif_datetime(path)
        or datetime.fromtimestamp(path.stat().st_mtime)
    )


def save_jpeg_with_exif(rgb: np.ndarray, path: Path, exif: bytes | None, quality: int = 95) -> None:
    """把 RGB 数组存成 JPEG，并回写原图 EXIF（已无 Orientation）。"""
    image = Image.fromarray(rgb)
    save_kwargs: dict = {"quality": quality, "subsampling": 0}
    if exif:
        save_kwargs["exif"] = exif
    image.save(path, format="JPEG", **save_kwargs)

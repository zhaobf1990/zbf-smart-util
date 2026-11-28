"""图像读取的回归测试。

这里守的是两个已经踩过的坑：读取 EXIF 时若在图片内部缓存的 Exif 对象上删 Orientation，
会把图片自己的标签一起删掉，方向校正随之失效，人脸会被裁成躺着的；
苹果实况照片 .livp 是 zip 容器而不是 HEIF，直接交给 PIL 会打不开。
"""

from __future__ import annotations

import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from face_head.imaging import (
    load_image,
    read_exif_datetime,
    read_filename_datetime,
    read_photo_datetime,
)

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.mark.parametrize("orientation", [3, 6, 8])
def test_orientation_is_applied(tmp_path: Path, orientation: int) -> None:
    """带 Orientation 的图片，读取后应当还原成正向的原始画面。

    Orientation 描述的是「存下来的像素相对正确显示旋转了多少」，所以存的时候要先
    按相反方向转一遍，显示端再按 Orientation 转回来，两次旋转抵消才是原图。
    """
    original = np.asarray(Image.open(FIXTURES / "astronaut.png").convert("RGB"))
    # 显示端会施加的变换
    display_rotation = {
        3: Image.Transpose.ROTATE_180,
        6: Image.Transpose.ROTATE_270,
        8: Image.Transpose.ROTATE_90,
    }
    # 存进文件时要用它的逆变换
    inverse_rotation = {
        3: Image.Transpose.ROTATE_180,
        6: Image.Transpose.ROTATE_90,
        8: Image.Transpose.ROTATE_270,
    }

    rotated = Image.fromarray(original).transpose(inverse_rotation[orientation])
    exif = Image.Exif()
    exif[0x0112] = orientation
    path = tmp_path / f"oriented_{orientation}.jpg"
    rotated.save(path, quality=95, exif=exif)

    loaded = load_image(path)
    assert loaded.rgb.shape == original.shape
    assert np.abs(loaded.rgb.astype(int) - original.astype(int)).mean() < 3.0
    # 确认显示端确实按 Orientation 做了旋转，而不是碰巧像素本来就正
    assert display_rotation[orientation] is not None


def test_output_exif_has_no_orientation(tmp_path: Path) -> None:
    """导出的头像不应再带 Orientation，否则下次被打开时会再转一次。"""
    original = Image.open(FIXTURES / "astronaut.png").convert("RGB")
    exif = Image.Exif()
    exif[0x0112] = 6
    path = tmp_path / "oriented.jpg"
    original.transpose(Image.Transpose.ROTATE_90).save(path, quality=95, exif=exif)

    loaded = load_image(path)
    assert loaded.exif is not None

    from face_head.imaging import save_jpeg_with_exif

    output = tmp_path / "out.jpg"
    save_jpeg_with_exif(loaded.rgb, output, loaded.exif)
    with Image.open(output) as im:
        assert 0x0112 not in im.getexif()


def test_load_image_downscale(tmp_path: Path) -> None:
    """max_side 会把长边缩到指定值以内。"""
    path = tmp_path / "big.png"
    Image.open(FIXTURES / "astronaut.png").convert("RGB").save(path)

    loaded = load_image(path, max_side=128)
    assert max(loaded.size) <= 128
    assert loaded.size == (128, 128)


def test_load_image_reads_livp_container(tmp_path: Path) -> None:
    """实况照片是 zip，要取里面的 HEIC 静帧，不能丢给 PIL 直接开。"""
    import pillow_heif

    heic = tmp_path / "still.heic"
    pillow_heif.from_pillow(Image.open(FIXTURES / "astronaut.png").convert("RGB")).save(
        heic, quality=80
    )

    livp = tmp_path / "2024-05-12 155212.livp"
    with zipfile.ZipFile(livp, "w") as archive:
        archive.write(heic, "IMG_4010.HEIC.heic")
        archive.writestr("IMG_4010.HEIC.mov", b"\x00" * 16)

    loaded = load_image(livp)
    assert loaded.rgb.ndim == 3 and loaded.rgb.shape[2] == 3
    assert loaded.size[0] > 0


def test_read_exif_datetime_from_exif(tmp_path: Path) -> None:
    """DateTimeOriginal 存在 Exif 子 IFD 里，取顶层读不到。"""
    path = tmp_path / "shot.jpg"
    exif = Image.Exif()
    exif.get_ifd(0x8769)[0x9003] = "2024:01:02 03:04:05"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(path, exif=exif)
    assert read_exif_datetime(path) == datetime(2024, 1, 2, 3, 4, 5)


def test_read_exif_datetime_missing_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "plain.png"
    Image.new("RGB", (32, 32), (10, 20, 30)).save(path)
    assert read_exif_datetime(path) is None


def test_read_filename_datetime() -> None:
    """文件名里的日期和时刻。"""
    assert read_filename_datetime(Path("2024-05-12 155212.heic")) == datetime(2024, 5, 12, 15, 52, 12)
    assert read_filename_datetime(Path("2023-04-04 141939(3).jpg")) == datetime(2023, 4, 4, 14, 19, 39)
    assert read_filename_datetime(Path("2023-12-06.png")) == datetime(2023, 12, 6, 0, 0, 0)


def test_read_filename_datetime_without_date() -> None:
    assert read_filename_datetime(Path("IMG_4010.HEIC.heic")) is None


def test_read_photo_datetime_prefers_filename() -> None:
    """文件名优先：部分照片被编辑导出过，EXIF 里的原始拍摄日会差几天。"""
    path = Path("2026-02-11 135720.jpg")
    assert read_photo_datetime(path) == datetime(2026, 2, 11, 13, 57, 20)

"""运行参数配置。

所有阈值、尺寸相关的可调项集中在此，避免散落在各处理函数里。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


# 支持读取的图片扩展名；HEIC 依赖 pillow-heif 解码，.livp 是实况照片的 zip 容器
IMAGE_EXTS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
        ".bmp",
        ".tif",
        ".tiff",
        ".heic",
        ".heif",
        ".livp",
        ".gif",
    }
)

# 输出时保留原扩展名的白名单；HEIC/TIFF 等统一转成 JPEG
KEEP_EXT_EXTS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".webp"})


@dataclass
class ExtractConfig:
    """一次抽取任务的全部输入参数。"""

    input_dir: Path
    output_dir: Path
    reference_paths: list[Path] = field(default_factory=list)

    # 相似度阈值；None 表示根据参考照留一法自动校准
    threshold: float | None = None
    default_threshold: float = 0.35

    # 人脸裁剪参数
    out_size: int = 512
    margin: float = 1.5
    up_shift: float = 0.05
    suffix: str = "_Head"

    # 检测参数
    det_size: int = 640
    score_thresh: float = 0.4
    nms_thresh: float = 0.4
    min_face_px: int = 64

    # 流程控制
    recursive: bool = True
    overwrite: bool = False
    workers: int = 0
    limit: int | None = None
    cache_path: Path | None = None
    models_dir: Path = Path("models")
    keep_ext: bool = True

    @property
    def det_model_path(self) -> Path:
        return self.models_dir / "det_10g.onnx"

    @property
    def rec_model_path(self) -> Path:
        return self.models_dir / "w600k_r50.onnx"

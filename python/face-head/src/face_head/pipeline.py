"""主流程编排：检测提特征 -> 与参考照比对 -> 裁剪输出 -> 生成报告。

检测阶段的结果落盘缓存，之后调阈值、调裁剪参数都只需重跑后半段，不必重跑模型推理。
"""

from __future__ import annotations

import base64
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import ExtractConfig, IMAGE_EXTS, KEEP_EXT_EXTS
from .crop import square_crop
from .detector import SCRFDDetector
from .identity import ReferenceFace, ReferenceSet
from .imaging import load_image, save_jpeg_with_exif
from .recognizer import ArcFaceEncoder, align_face

# 子进程内的全局句柄，ONNX session 不能跨进程传递，只能在子进程里各自建一份
_worker_detector: SCRFDDetector | None = None
_worker_encoder: ArcFaceEncoder | None = None


@dataclass
class CachedFace:
    """缓存中的一条人脸记录。"""

    bbox: list[float]
    kps: list[list[float]]
    score: float
    embedding: np.ndarray

    def to_json(self) -> dict:
        return {
            "bbox": self.bbox,
            "kps": self.kps,
            "score": self.score,
            "embedding": base64.b64encode(self.embedding.astype(np.float32).tobytes()).decode(),
        }

    @staticmethod
    def from_json(data: dict) -> "CachedFace":
        raw = base64.b64decode(data["embedding"])
        return CachedFace(
            bbox=data["bbox"],
            kps=data["kps"],
            score=data["score"],
            embedding=np.frombuffer(raw, dtype=np.float32).copy(),
        )


@dataclass
class ImageRecord:
    """一张图片的抽取结果。"""

    source: Path
    outputs: list[Path] = field(default_factory=list)
    status: str = ""
    similarity: float = 0.0
    matched_reference: str = ""
    face_count: int = 0
    face_height: float = 0.0
    note: str = ""


def list_images(input_dir: Path, recursive: bool = True) -> list[Path]:
    """列出目录下所有支持的图片，按路径排序保证结果稳定。"""
    pattern = "**/*" if recursive else "*"
    paths = [
        p
        for p in input_dir.glob(pattern)
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS and not p.name.startswith(".")
    ]
    return sorted(paths)


def _init_worker(
    det_path: str,
    rec_path: str,
    det_size: int,
    score_thresh: float,
    nms_thresh: float,
) -> None:
    global _worker_detector, _worker_encoder
    _worker_detector = SCRFDDetector(
        det_path,
        det_size=det_size,
        score_thresh=score_thresh,
        nms_thresh=nms_thresh,
    )
    _worker_encoder = ArcFaceEncoder(rec_path)


def _detect_one(path_str: str) -> dict:
    """检测单张图片的所有人脸并提取特征，供子进程调用。"""
    assert _worker_detector is not None and _worker_encoder is not None
    path = Path(path_str)
    try:
        image = load_image(path)
    except Exception as exc:  # 单张坏图不应该中断整批任务
        return {"path": path_str, "error": f"读取失败: {exc}", "faces": []}

    faces = _worker_detector.detect(image.rgb)
    cached = []
    for face in faces:
        aligned = align_face(image.rgb, face.kps)
        embedding = _worker_encoder.encode(aligned)
        cached.append(
            CachedFace(
                bbox=face.bbox.tolist(),
                kps=face.kps.tolist(),
                score=face.score,
                embedding=embedding,
            )
        )
    return {"path": path_str, "error": "", "faces": [f.to_json() for f in cached]}


def build_cache(
    config: ExtractConfig, images: list[Path], workers: int
) -> tuple[dict[str, list[CachedFace]], dict[str, str]]:
    """跑检测并把特征写入缓存，返回 (路径 -> 人脸列表, 路径 -> 错误信息)。"""
    cache_path = config.cache_path
    cached: dict[str, list[CachedFace]] = {}
    errors: dict[str, str] = {}
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path and cache_path.exists():
        with cache_path.open("r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                cached[data["path"]] = [CachedFace.from_json(f) for f in data.get("faces", [])]
                if data.get("error"):
                    errors[data["path"]] = data["error"]

    todo = [p for p in images if str(p) not in cached]
    if todo:
        workers = workers if workers > 0 else min(8, os.cpu_count() or 2)
        handle = cache_path.open("a", encoding="utf-8") if cache_path else None
        try:
            with ProcessPoolExecutor(
                max_workers=max(1, workers),
                initializer=_init_worker,
                initargs=(
                    str(config.det_model_path),
                    str(config.rec_model_path),
                    config.det_size,
                    config.score_thresh,
                    config.nms_thresh,
                ),
            ) as pool:
                for result in pool.map(_detect_one, [str(p) for p in todo], chunksize=4):
                    cached[result["path"]] = [CachedFace.from_json(f) for f in result["faces"]]
                    if result.get("error"):
                        errors[result["path"]] = result["error"]
                    if handle:
                        handle.write(json.dumps(result, ensure_ascii=False) + "\n")
        finally:
            if handle:
                handle.close()
    return cached, errors


def build_reference_set(config: ExtractConfig) -> ReferenceSet:
    """从参考照中提取人脸特征作为身份基准。"""
    detector = SCRFDDetector(
        config.det_model_path,
        det_size=config.det_size,
        score_thresh=config.score_thresh,
        nms_thresh=config.nms_thresh,
    )
    encoder = ArcFaceEncoder(config.rec_model_path)

    references = ReferenceSet()
    for path in config.reference_paths:
        candidates = [path]
        if path.is_dir():
            candidates = list_images(path, recursive=True)
        for candidate in candidates:
            try:
                image = load_image(candidate)
            except Exception as exc:
                print(f"[参考照] 读取失败 {candidate}: {exc}")
                continue
            faces = detector.detect(image.rgb)
            if not faces:
                print(f"[参考照] 未检出人脸 {candidate}")
                continue
            # 参考照通常只有目标人物，取其中最大的一张脸；若只有一张脸结果相同
            best = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
            embedding = encoder.encode(align_face(image.rgb, best.kps))
            references.faces.append(
                ReferenceFace(embedding=embedding, source=str(candidate))
            )
            print(f"[参考照] 已加入 {candidate}（得分 {best.score:.3f}）")
    return references


def output_path_for(source: Path, config: ExtractConfig, index: int) -> Path:
    """按「原文件名 + 后缀」规则生成输出路径。"""
    ext = source.suffix.lower()
    if not config.keep_ext or ext not in KEEP_EXT_EXTS:
        ext = ".jpg"
    name = f"{source.stem}{config.suffix}" if index == 0 else f"{source.stem}{config.suffix}_{index + 1}"
    return config.output_dir / f"{name}{ext}"


def select_and_crop(
    config: ExtractConfig,
    cache: dict[str, list[CachedFace]],
    errors: dict[str, str],
    references: ReferenceSet,
    threshold: float,
    dry_run: bool = False,
) -> list[ImageRecord]:
    """按相似度挑出人脸并裁剪输出。"""
    records: list[ImageRecord] = []
    config.output_dir.mkdir(parents=True, exist_ok=True)

    for path_str, faces in cache.items():
        source = Path(path_str)
        record = ImageRecord(source=source, face_count=len(faces))

        if path_str in errors:
            record.status = "失败"
            record.note = errors[path_str]
            records.append(record)
            continue

        if not faces:
            record.status = "跳过"
            record.note = "未检出人脸"
            records.append(record)
            continue

        # 取相似度最高的人脸；同一人出现多次时按面积从大到小取
        ranked = sorted(
            faces,
            key=lambda f: references.similarity(f.embedding),
            reverse=True,
        )
        best = ranked[0]
        similarity, matched = references.best_match(best.embedding)
        record.similarity = similarity
        record.matched_reference = matched.source if matched else ""

        if similarity < threshold:
            record.status = "跳过"
            record.note = f"最高相似度 {similarity:.3f} 低于阈值 {threshold:.3f}"
            records.append(record)
            continue

        height_px = best.bbox[3] - best.bbox[1]
        record.face_height = height_px
        if height_px < config.min_face_px:
            record.status = "跳过"
            record.note = f"人脸仅 {height_px:.0f}px，低于最小尺寸 {config.min_face_px}px"
            records.append(record)
            continue

        # 一张图里同一个人可能出现多次，但只保留与最佳参考照一致的那些人脸
        def same_reference(face: CachedFace) -> bool:
            reference = references.best_match(face.embedding)[1]
            return (reference.source if reference else "") == (
                matched.source if matched else ""
            )

        matched_faces = [
            f
            for f in ranked
            if references.similarity(f.embedding) >= threshold and same_reference(f)
        ]
        matched_faces = sorted(
            matched_faces,
            key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]),
            reverse=True,
        )

        if not dry_run:
            image = load_image(source)
            for index, face in enumerate(matched_faces):
                target = output_path_for(source, config, index)
                if target.exists() and not config.overwrite:
                    record.outputs.append(target)
                    continue
                patch = square_crop(
                    image.rgb,
                    tuple(face.bbox),
                    out_size=config.out_size,
                    margin=config.margin,
                    up_shift=config.up_shift,
                )
                save_jpeg_with_exif(patch, target, image.exif)
                record.outputs.append(target)
        else:
            record.outputs = [
                output_path_for(source, config, i) for i in range(len(matched_faces))
            ]

        record.status = "已导出"
        record.note = f"命中 {len(matched_faces)} 张"
        records.append(record)

    records.sort(key=lambda r: str(r.source))
    return records

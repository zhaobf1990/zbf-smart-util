"""命令行入口。

    face-head fetch-models
    face-head extract --input 原始照片目录 --output 头像目录 --reference 参考照...
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

from .config import ExtractConfig
from .detector import SCRFDDetector
from .pipeline import (
    build_cache,
    build_reference_set,
    list_images,
    select_and_crop,
)
from .report import summarize, write_report
from .recognizer import ArcFaceEncoder
from .sheet import assemble_sheet, build_entries, collect_photos, sort_entries

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 模型下载源，按顺序尝试；GitHub 在国内常被墙，所以首选国内镜像
MODEL_SOURCES = {
    "det_10g.onnx": [
        "https://hf-mirror.com/immich-app/buffalo_l/resolve/main/detection/model.onnx",
        "https://huggingface.co/immich-app/buffalo_l/resolve/main/detection/model.onnx",
    ],
    "w600k_r50.onnx": [
        "https://hf-mirror.com/immich-app/buffalo_l/resolve/main/recognition/model.onnx",
        "https://huggingface.co/immich-app/buffalo_l/resolve/main/recognition/model.onnx",
    ],
}


def fetch_models(models_dir: Path) -> int:
    """下载检测与识别模型。"""
    import urllib.request

    models_dir.mkdir(parents=True, exist_ok=True)
    for filename, urls in MODEL_SOURCES.items():
        target = models_dir / filename
        if target.exists() and target.stat().st_size > 0:
            print(f"[模型] 已存在 {target}（{target.stat().st_size / 1024 / 1024:.1f} MB）")
            continue
        for url in urls:
            try:
                print(f"[模型] 下载 {filename} <- {url}")
                with urllib.request.urlopen(url, timeout=60) as response:
                    data = response.read()
                if len(data) < 1024:
                    raise OSError(f"下载内容过小（{len(data)} 字节），可能是错误页")
                target.write_bytes(data)
                print(f"[模型] 完成 {target}（{len(data) / 1024 / 1024:.1f} MB）")
                break
            except Exception as exc:
                print(f"[模型] 失败 {url}: {exc}")
        else:
            print(f"[模型] {filename} 所有下载源均失败", file=sys.stderr)
            return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="face-head",
        description="从照片目录中筛出指定人物，裁剪面部区域输出 512x512 头像",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch-models", help="下载 ONNX 模型到 models 目录")
    fetch.add_argument("--models-dir", type=Path, default=PROJECT_ROOT / "models")

    extract = sub.add_parser("extract", help="抽取头像")
    extract.add_argument("--input", type=Path, required=True, help="原始照片目录")
    extract.add_argument("--output", type=Path, required=True, help="头像输出目录")
    extract.add_argument(
        "--reference",
        type=Path,
        nargs="+",
        action="extend",
        required=True,
        help="参考照文件或目录，可给多张",
    )
    extract.add_argument("--threshold", type=float, default=None, help="相似度阈值，默认自动校准")
    extract.add_argument("--default-threshold", type=float, default=0.35, help="自动校准不可用时的兜底阈值")
    extract.add_argument("--size", type=int, default=512, help="输出边长")
    extract.add_argument("--margin", type=float, default=1.5, help="人脸框扩边倍数")
    extract.add_argument("--up-shift", type=float, default=0.05, help="取景中心上移比例")
    extract.add_argument("--suffix", default="_Head", help="输出文件名后缀")
    extract.add_argument("--min-face", type=int, default=64, help="人脸最小像素高度，低于则跳过")
    extract.add_argument("--det-size", type=int, default=640, help="检测输入边长")
    extract.add_argument("--score-thresh", type=float, default=0.4, help="检测置信度阈值")
    extract.add_argument("--nms-thresh", type=float, default=0.4, help="检测 NMS 阈值")
    extract.add_argument("--workers", type=int, default=0, help="并行进程数，0 表示自动")
    extract.add_argument("--limit", type=int, default=None, help="只处理前 N 张，调试用")
    extract.add_argument("--no-recursive", action="store_true", help="不递归子目录")
    extract.add_argument("--overwrite", action="store_true", help="覆盖已存在的输出")
    extract.add_argument("--dry-run", action="store_true", help="只出报告不写图片")
    extract.add_argument("--report", type=Path, default=None, help="CSV 报告路径")
    extract.add_argument("--cache", type=Path, default=None, help="特征缓存路径")
    extract.add_argument("--models-dir", type=Path, default=PROJECT_ROOT / "models")
    extract.add_argument("--no-keep-ext", action="store_true", help="输出统一使用 .jpg")

    sheet = sub.add_parser("sheet", help="按拍摄时间排序，把头部裁出来拼成一张大图")
    sheet.add_argument("--input", type=Path, required=True, help="照片目录")
    sheet.add_argument("--output", type=Path, required=True, help="输出的拼图文件")
    sheet.add_argument("--size", type=int, default=300, help="单格头像边长")
    sheet.add_argument("--columns", type=int, default=4, help="每行几张")
    sheet.add_argument("--gap", type=int, default=6, help="单格之间的间隔")
    sheet.add_argument("--margin", type=float, default=1.3, help="取景框相对人脸框的倍数")
    sheet.add_argument("--up-shift", type=float, default=0.05, help="取景中心上移比例")
    sheet.add_argument("--min-face", type=int, default=40, help="人脸最小像素高度")
    sheet.add_argument(
        "--reference",
        type=Path,
        nargs="+",
        action="extend",
        default=None,
        help="参考照文件或目录；给了就按相似度挑脸，不给则取画面里最大的脸",
    )
    sheet.add_argument(
        "--threshold",
        type=float,
        default=0.25,
        help="相似度阈值，默认 0.25；参考照跨年龄段时不要用留一法自动校准，会偏严",
    )
    sheet.add_argument("--det-size", type=int, default=640, help="检测输入边长")
    sheet.add_argument("--score-thresh", type=float, default=0.4, help="检测置信度阈值")
    sheet.add_argument("--nms-thresh", type=float, default=0.4, help="检测 NMS 阈值")
    sheet.add_argument("--no-recursive", action="store_true", help="不递归子目录")
    sheet.add_argument("--models-dir", type=Path, default=PROJECT_ROOT / "models")
    return parser


def run_extract(args: argparse.Namespace) -> int:
    """执行抽取流程。"""
    config = ExtractConfig(
        input_dir=args.input,
        output_dir=args.output,
        reference_paths=list(args.reference),
        threshold=args.threshold,
        default_threshold=args.default_threshold,
        out_size=args.size,
        margin=args.margin,
        up_shift=args.up_shift,
        suffix=args.suffix,
        min_face_px=args.min_face,
        det_size=args.det_size,
        score_thresh=args.score_thresh,
        nms_thresh=args.nms_thresh,
        recursive=not args.no_recursive,
        overwrite=args.overwrite,
        workers=args.workers,
        limit=args.limit,
        cache_path=args.cache,
        models_dir=args.models_dir,
        keep_ext=not args.no_keep_ext,
    )

    if not config.input_dir.is_dir():
        print(f"[错误] 输入目录不存在: {config.input_dir}", file=sys.stderr)
        return 2
    for model in (config.det_model_path, config.rec_model_path):
        if not model.exists():
            print(f"[错误] 模型缺失: {model}，请先执行 face-head fetch-models", file=sys.stderr)
            return 2

    images = list_images(config.input_dir, recursive=config.recursive)
    if config.limit:
        images = images[: config.limit]
    if not images:
        print("[错误] 输入目录里没有找到图片", file=sys.stderr)
        return 2
    print(f"[流程] 待处理 {len(images)} 张图片")

    references = build_reference_set(config)
    if not references.faces:
        print("[错误] 参考照里没提取到任何人脸特征", file=sys.stderr)
        return 2

    threshold = config.threshold if config.threshold is not None else references.auto_threshold(
        config.default_threshold
    )
    print(f"[流程] 相似度阈值 {threshold:.3f}（参考照 {len(references)} 张）")

    cache, errors = build_cache(config, images, config.workers)
    records = select_and_crop(config, cache, errors, references, threshold, dry_run=args.dry_run)

    report_path = args.report or (config.output_dir / "extract_report.csv")
    write_report(records, report_path)
    stats = summarize(records)
    print(
        f"[完成] 共 {stats['total']} 张，导出 {stats['exported']} 张（{stats['outputs']} 个头像），"
        f"跳过 {stats['skipped']} 张，报告 {report_path}"
    )
    return 0


def run_sheet(args: argparse.Namespace) -> int:
    """执行拼图流程。"""
    if not args.input.is_dir():
        print(f"[错误] 输入目录不存在: {args.input}", file=sys.stderr)
        return 2
    det_model = args.models_dir / "det_10g.onnx"
    if not det_model.exists():
        print(f"[错误] 模型缺失: {det_model}，请先执行 face-head fetch-models", file=sys.stderr)
        return 2

    photos = collect_photos(args.input, recursive=not args.no_recursive)
    if not photos:
        print("[错误] 输入目录里没有找到图片", file=sys.stderr)
        return 2
    print(f"[流程] 待处理 {len(photos)} 张图片")

    detector = SCRFDDetector(
        det_model,
        det_size=args.det_size,
        score_thresh=args.score_thresh,
        nms_thresh=args.nms_thresh,
    )

    encoder = None
    references = None
    threshold = args.threshold
    if args.reference:
        reference_config = ExtractConfig(
            input_dir=args.input,
            output_dir=args.output.parent,
            reference_paths=list(args.reference),
            det_size=args.det_size,
            score_thresh=args.score_thresh,
            nms_thresh=args.nms_thresh,
            models_dir=args.models_dir,
        )
        references = build_reference_set(reference_config)
        if not references.faces:
            print("[错误] 参考照里没提取到任何人脸特征", file=sys.stderr)
            return 2
        encoder = ArcFaceEncoder(reference_config.rec_model_path)
        print(f"[流程] 相似度阈值 {threshold:.3f}（参考照 {len(references)} 张）")

    entries = sort_entries(
        build_entries(
            detector,
            photos,
            size=args.size,
            margin=args.margin,
            up_shift=args.up_shift,
            min_face_px=args.min_face,
            encoder=encoder,
            references=references,
            threshold=threshold,
        )
    )

    patches = [entry.patch for entry in entries if entry.patch is not None]
    if not patches:
        print("[错误] 没有可用的人脸，无法拼图", file=sys.stderr)
        return 2

    position = 0
    for entry in entries:
        if entry.patch is None:
            print(f"[拼图] × 跳过 {entry.source.name}（{entry.note}）")
            continue
        row, column = divmod(position, args.columns)
        stamp = entry.taken_at.strftime("%Y-%m-%d %H:%M") if entry.taken_at else "无拍摄时间"
        print(f"[拼图] ✓ 第{row + 1}行第{column + 1}列  {stamp}  {entry.source.name}  {entry.note}")
        position += 1

    if references is None:
        multi = [e for e in entries if e.face_count > 1]
        if multi:
            print(
                f"[提示] {len(multi)} 张照片里有多张脸，当前取的是画面里最大的一张。"
                "若目标人物不是最大的那个，请用 --reference 指定参考照。"
            )

    canvas = assemble_sheet(patches, columns=args.columns, cell=args.size, gap=args.gap)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 关掉 4:2:0 色度抽样：拼图是大图，抽样会在头像边缘留下可见的色边
    Image.fromarray(canvas).save(args.output, quality=97, subsampling=0)
    rows = (len(patches) + args.columns - 1) // args.columns
    print(
        f"[完成] 拼入 {len(patches)} 张，{rows} 行 × {args.columns} 列，"
        f"单格 {args.size}×{args.size}，输出 {args.output}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "fetch-models":
        return fetch_models(args.models_dir)
    if args.command == "sheet":
        return run_sheet(args)
    return run_extract(args)


if __name__ == "__main__":
    raise SystemExit(main())

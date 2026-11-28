# face-head

从照片目录中筛出指定人物（默认是自家孩子）的图片，检测其面部区域并裁剪输出 512x512 头像。

## 原理

1. **检测**：SCRFD（ONNX）检测每张图里的所有人脸，输出边界框与 5 点关键点
2. **比对**：把每张脸对齐到 ArcFace 标准模板后编码成 512 维特征，与参考照特征算余弦相似度
3. **裁剪**：把命中的人脸框扩成正方形，缩放到 512x512 输出

## 安装

```bash
cd face-head
uv venv .venv --python 3.13
uv pip install --python .venv/bin/python -e .
.venv/bin/face-head fetch-models
```

模型从 `hf-mirror.com/immich-app/buffalo_l` 下载（约 190MB）：

- `models/det_10g.onnx` — SCRFD 检测
- `models/w600k_r50.onnx` — ArcFace 识别

## 用法

```bash
# 基本用法：参考照可以给多张，也可以给一个目录
.venv/bin/face-head extract \
  --input  ~/Pictures/全家福 \
  --output ~/Pictures/孩子头像 \
  --reference ~/Pictures/参考照/孩子正脸.jpg

# 手动指定阈值、调整裁剪范围
.venv/bin/face-head extract \
  --input ~/Pictures/全家福 \
  --output ~/Pictures/孩子头像 \
  --reference ~/Pictures/参考照/ \
  --threshold 0.4 --margin 1.8 --size 512
```

输出文件名为 `<原文件名>_Head.jpg`，原图有多张同一人脸时依次为 `_Head.jpg`、`_Head_2.jpg`。
每次执行都会在输出目录生成 `extract_report.csv`，逐图记录相似度、状态与跳过原因。

参考照最好用只有目标人物一个人的正脸照。参考照里有多人时，程序会取其中最大的一张脸作为身份基准。

### 常用参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--threshold` | 自动 | 相似度阈值；不给时用参考照留一法自动校准 |
| `--size` | 512 | 输出边长 |
| `--margin` | 1.5 | 人脸框扩边倍数，越大留白越多 |
| `--min-face` | 64 | 人脸最小像素高度，太小的脸不导出 |
| `--suffix` | `_Head` | 输出文件名后缀 |
| `--dry-run` | 关 | 只出报告不写图片 |
| `--overwrite` | 关 | 覆盖已存在的输出 |
| `--cache` | 无 | 特征缓存路径，复用后调阈值无需重跑推理 |
| `--workers` | 自动 | 并行进程数 |

## 成长拼图

把一个目录里的照片按拍摄时间排好序，裁出头部拼成一张大图，每行 4 张，
从左到右、从上到下就是从小到大的过程。

```bash
.venv/bin/face-head sheet \
  --input ~/Pictures/灿灿每月一张 \
  --output ~/Pictures/灿灿成长记.jpg \
  --reference ~/Pictures/参考照/灿灿婴儿期.jpg \
              ~/Pictures/参考照/灿灿幼儿期.jpg \
              ~/Pictures/参考照/灿灿学龄前.jpg
```

也可以直接用仓库里的脚本，它已经把三张跨年龄段的参考照配好了：

```bash
scripts/成长拼图.sh ~/Pictures/灿灿每月一张
```

**排序以文件名为准**：文件名形如 `2024-05-12 155212`，前面的日期就是归档时点。
部分照片被编辑导出过，EXIF 里留的是原始拍摄日，两者会差好几天，以文件名为准。
文件名读不到时才退回 EXIF 的 `DateTimeOriginal`，再退回文件修改时间。

**参考照是必要的**：全家福里灿灿往往不是画面里最大的那张脸，不给参考照时
程序只能取最大的脸，会选中旁边的家人。

**参考照要覆盖各个年龄段**：ArcFace 取的是「与任一参考照的最大相似度」，
所以只给一张婴儿期的参考照，大孩子期的照片就认不出来了。实测婴儿期照片与
学龄前参考照的相似度只有 0.16~0.25，而同一张照片里家人的相似度在 0.02~0.21，
阈值 0.25 正好卡在两者之间。

`--reference` 可以重复给，每个参考照只取其中最大的一张脸。

### 支持的格式

`.jpg` `.jpeg` `.png` `.webp` `.bmp` `.tif` `.tiff` `.heic` `.heif` `.gif`，
以及苹果实况照片 `.livp`（zip 容器，自动取里面的 HEIC 静帧）。

### 常用参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `--size` | 300 | 单格头像边长 |
| `--columns` | 4 | 每行几张 |
| `--gap` | 6 | 单格之间的间隔 |
| `--margin` | 1.3 | 取景框相对人脸框的倍数，调大留白更多 |
| `--up-shift` | 0.05 | 取景中心上移比例，调大额头露得更多 |
| `--min-face` | 40 | 人脸最小像素高度，低于此值不拼入 |
| `--threshold` | 0.25 | 相似度阈值，低于此值视为照片里没有目标人物 |

## 阈值怎么定

相似度阈值默认自动：拿参考照互相比对，取最低相似度再留 0.05 余量，落在 0.25~0.45 之间。
没有自动校准结果时用 `--default-threshold`（0.35）。

不同人的相似度一般在 0.2 以下，同一人通常在 0.45 以上。跑完看 `extract_report.csv` 里
相似度落在 0.3~0.45 区间的图，基本就是需要人工确认的边界样本。

## 开发

```bash
.venv/bin/pytest
```

检测与对齐逻辑对照 insightface 的实现做过逐像素校验，边界框与关键点完全一致。

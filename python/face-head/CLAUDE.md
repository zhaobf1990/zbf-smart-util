# face-head 项目约定

## 项目定位

从照片目录中筛出指定人物（自家孩子）的图片，检测并裁剪其面部区域，输出 512x512 头像。

## 目录结构

```
face-head/
├── CLAUDE.md              # 本文件，项目约定
├── README.md              # 使用说明
├── pyproject.toml         # 依赖与入口声明
├── models/                # ONNX 模型，gitignore，由 face-head fetch-models 下载
├── src/face_head/         # 源码
│   ├── config.py          # 运行参数配置
│   ├── imaging.py         # 读图、EXIF 方向、HEIC/.livp 解码、拍摄时间解析
│   ├── detector.py        # SCRFD 人脸检测
│   ├── recognizer.py      # ArcFace 对齐与特征提取
│   ├── identity.py        # 参考照集合与相似度比对
│   ├── crop.py            # 正方形裁剪
│   ├── sheet.py           # 成长拼图：按日期排序 + 头部裁剪 + 排版
│   ├── pipeline.py        # 流程编排
│   ├── report.py          # CSV 报告
│   └── cli.py             # 命令行入口
├── scripts/               # 辅助脚本
└── tests/                 # pytest 用例与测试素材
```

## 依赖管理

- 统一用 `uv`，虚拟环境固定在 `.venv/`，禁止往全局 Python 装包
- 新增依赖写进 `pyproject.toml` 的 `dependencies`，仅测试用的写进 `dependency-groups.dev`
- 安装：`uv pip install --python .venv/bin/python -e .`

## 模型

- 模型文件不入库，`models/` 已在 `.gitignore`
- 下载入口只有 `face-head fetch-models` 一条，镜像地址集中在 `cli.py` 的 `MODEL_SOURCES`
- 模型结构变更（输出个数、fmc、anchor 数）时必须同步改 `detector.py` 的常量

## 代码约定

- 注释写中文，只写「为什么这么做」，不写「代码在干什么」
- 公开函数写类型标注
- 数值处理统一用 float32，避免隐式类型提升带来的精度差异
- 检测/对齐的实现以 insightface 为参照，两者结果必须一致；改动后跑 `tests/test_detector.py` 复核

## 命名约定

- 输出文件名 = 原文件名 stem + `_Head` + 扩展名，同图多张人脸依次加 `_2`、`_3`
- 报告文件名固定 `extract_report.csv`

## 验证要求

改完代码必须跑：

```bash
.venv/bin/pytest
```

## Git

- 提交信息用中文，格式：`类型: 描述`，例如 `feat: 支持指定裁剪边长`
- 模型、缓存、输出图片都不入库

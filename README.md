# zbf-smart-util

生活中用到的一些小工具。一个 GitHub 仓库统一管理，按语言分目录。

## 工具清单

| 目录 | 语言 | 用途 | 详细说明 |
| --- | --- | --- | --- |
| [java/smart-util](java/smart-util/) | Java | 照片按拍摄日期重命名、查找重复照片 | [README](java/smart-util/README.md) |
| [python/face-head](python/face-head/) | Python | 从照片里挑出指定人物裁成头像，并拼成成长图 | [README](python/face-head/README.md) |

## 快速上手

**Java**（JDK 8，Maven）

```bash
cd java/smart-util
mvn clean compile

# 照片按拍摄日期重命名。目录也可以直接跟在命令后面；加 -n 是试运行，只打印计划不改文件
java -cp "target/classes:target/lib/*" org.example.renamepic.Main /path/to/photos -n
java -cp "target/classes:target/lib/*" org.example.renamepic.Main /path/to/photos

# 查找重复文件
java -cp "target/classes:target/lib/*" org.example.findduplicatefile.Main
```

目录也可以写在各自 `Main` 类的 `PIC_DIRECTORY` 常量里，命令行参数优先级更高。

**Python**

```bash
cd python/face-head
uv venv .venv --python 3.13
uv pip install --python .venv/bin/python -e .
.venv/bin/face-head fetch-models

.venv/bin/face-head extract --input <照片目录> --output <输出目录> --reference <参考照.jpg>
./scripts/成长拼图.sh <照片目录>
```

## 目录约定

```
zbf-smart-util/
├── README.md          # 本文件，仓库索引
├── CLAUDE.md          # 仓库级约定
├── .gitignore         # 通用忽略规则
├── java/
│   └── smart-util/
└── python/
    └── face-head/
```

新增语言就加一个同级的语言目录（如 `rust/`、`go/`），工具放在语言目录下面。
详见 [CLAUDE.md](CLAUDE.md)。

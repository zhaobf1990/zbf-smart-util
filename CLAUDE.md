# zbf-smart-util 仓库约定

## 仓库定位

个人生活里用到的一些小工具，一个 GitHub 仓库统一管理，按语言分目录。

不按工具拆成多个仓库：拆了之后每个仓库都要单独配 remote、单独写 README、
单独处理 CI 和版本，成本远大于收益。这些工具都是自用的小脚本，放一起更省事。

## 目录结构

```
zbf-smart-util/
├── README.md          # 仓库索引：工具清单与快速上手
├── CLAUDE.md          # 本文件，仓库级约定
├── .gitignore         # 通用忽略规则
├── java/
│   └── smart-util/    # Java 工具
│       ├── README.md
│       ├── pom.xml
│       └── src/main/java/...
└── python/
    └── face-head/     # Python 工具
        ├── README.md
        ├── CLAUDE.md
        ├── pyproject.toml
        └── src/...
```

## 目录约定

- 语言目录放一级，用小写：`java/`、`python/`、`rust/`、`go/`……
- 语言目录下每个工具一个目录，目录名用 kebab-case（短横线）
- 一个工具一个目录，自成一体：自己的 README.md、自己的依赖声明、自己的 .gitignore
- 工具之间不互相依赖。要共用代码就抽成库目录放在语言目录下，不要跨目录 import
- 依赖、构建产物、虚拟环境、模型权重都不入库，由各目录自己的 .gitignore 排除

## 新增一个工具

1. 在对应语言目录下建目录，名字用 kebab-case
2. 写该目录的 README.md：用途、依赖、怎么跑、怎么验证
3. 需要项目内部约定就再写一个 CLAUDE.md，只写这个工具自己的规矩
4. 在根 README.md 的工具清单里加一行
5. 提交

## 提交约定

- 提交信息用中文，格式 `类型: 描述`，例如 `feat: 支持指定裁剪边长`
- 一个改动一条提交，不要用 amend 改写已有提交
- 只在仓库根提交，不给子目录单独开分支

## 验证

改完必须跑对应工具自己的验证命令，各工具的命令写在各自 README.md 里。
Java 工具用 `mvn clean compile`，Python 工具用 `.venv/bin/pytest`。

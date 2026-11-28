# smart-util

生活中用到的一些小工具。

## 用途

- `renamepic`：相机拍摄的照片名不带日期，用代码查找照片元数据里的日期，按日期重命名原文件名
- `findduplicatefile`：在照片目录里查找内容重复的文件

## 依赖

JDK 8、Maven。`pom.xml` 里依赖 metadata-extractor（读 EXIF）、slf4j-api、logback-classic。

## 怎么跑

`mvn clean compile` 会把运行期依赖复制到 `target/lib`，所以要用 `-cp` 把 `target/lib/*` 一起带上，
否则会抛 `NoClassDefFoundError`（metadata-extractor / slf4j 不在 `target/classes` 里）。

```bash
mvn clean compile

# 处理代码里 PIC_DIRECTORY 常量指定的目录
java -cp "target/classes:target/lib/*" org.example.renamepic.Main

# 处理指定目录
java -cp "target/classes:target/lib/*" org.example.renamepic.Main /path/to/photos

# 试运行：只打印改名计划，一个文件都不动。正式跑之前建议先来一遍
java -cp "target/classes:target/lib/*" org.example.renamepic.Main /path/to/photos -n

# 查重
java -cp "target/classes:target/lib/*" org.example.findduplicatefile.Main
```

目录也可以写成 `Main` 类的 `PIC_DIRECTORY` 常量，命令行参数优先级更高。

### 命名规则

| 原文件名 | 结果 | 说明 |
| --- | --- | --- |
| `IMG_1234.jpg` | `2025-08-15 143022.jpg` | 纯英文名，直接用拍摄日期替换 |
| `我的照片.jpg` | `2025-08-15 143022-我的照片.jpg` | 含中文说明是人工改过的，保留原名，日期加在前面 |
| 同秒第 2 张 | `2025-08-15 143022-1.jpg` | 同一秒拍的多张，按文件名排序依次加 `-1`、`-2` |

重命名用 `Files.move` 且不带 `REPLACE_EXISTING`，目标文件已存在时**不会覆盖**，
而是自动往后找 `-1`、`-2` 序号。所以同一秒拍的照片不会互相覆盖、丢照片。

以下文件会跳过：`.livp`（Live Photo 容器文件）、隐藏文件、已经是 `yyyy-MM-dd HHmmss` 格式的文件。

## 怎么验证

本项目不引入 JUnit，回归验证跑 `src/test` 下的 main 方法自检。

```bash
mvn clean test-compile
java -cp "target/classes:target/test-classes:target/lib/*" org.example.renamepic.RenamePicSelfCheck
```

自检覆盖 6 个场景：同一秒多张不互相覆盖、目标名被占用不覆盖、中文名保留原名、
子目录递归、试运行不改文件、已重命名的文件跳过。全通过时打印「自检全部通过 ✅」，
有问题时打印失败项并以退出码 1 结束。

# smart-util

生活中用到的一些小工具。

## 用途

- `renamepic`：相机拍摄的照片名不带日期，用代码查找照片元数据里的日期，按日期重命名原文件名
- `findduplicatefile`：在照片目录里查找内容重复的文件

## 依赖

JDK 8、Maven。`pom.xml` 里依赖 metadata-extractor（读 EXIF）、slf4j-api、logback-classic。

## 怎么跑

```bash
mvn compile
java -cp target/classes org.example.renamepic.Main
java -cp target/classes org.example.findduplicatefile.Main
```

要处理的目录写在各自 `Main` 类的 `PIC_DIRECTORY` 常量里，跑之前先改成本机路径。

## 怎么验证

```bash
mvn clean compile
```

没有单元测试，验证方式就是编译通过且能跑出预期结果。

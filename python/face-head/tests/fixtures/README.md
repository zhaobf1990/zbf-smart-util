# 测试素材

| 文件 | 来源 | 说明 |
| --- | --- | --- |
| `astronaut.png` | scikit-image `data.astronaut()` | NASA 公有领域照片，单人正脸，用于检测/对齐校验 |
| `grace_hopper.png` | matplotlib `cbook.get_sample_data("grace_hopper.jpg")` | 美国海军公有领域照片，另一张人脸，用于验证不同人不会被误判 |

两张图分别代表「目标人物」和「其他人」，端到端用例靠它们区分命中与跳过。

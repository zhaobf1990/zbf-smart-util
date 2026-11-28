"""人脸身份比对：用参考照的特征向量判断候选人脸是不是同一个人。

判定用余弦相似度。取「与任一参考照的最大相似度」而不是平均值，是因为孩子的不同参考照
可能跨了年龄段、戴没戴眼镜，平均会把这些差异抹平，最大值更贴近「是不是同一个人」。
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class ReferenceFace:
    """一张参考照中提取到的人脸。"""

    embedding: np.ndarray
    """512 维特征，已 L2 归一化。"""

    source: str
    """来源说明，通常是参考照路径。"""


@dataclass
class ReferenceSet:
    """参考人脸集合。"""

    faces: list[ReferenceFace] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.faces)

    @property
    def embeddings(self) -> np.ndarray:
        if not self.faces:
            return np.empty((0, 0), dtype=np.float32)
        return np.stack([f.embedding for f in self.faces])

    def similarity(self, embedding: np.ndarray) -> float:
        """候选特征与参考集的最大余弦相似度；参考集为空时返回 0。"""
        if not self.faces:
            return 0.0
        scores = [float(np.dot(embedding, f.embedding)) for f in self.faces]
        return max(scores)

    def best_match(self, embedding: np.ndarray) -> tuple[float, ReferenceFace | None]:
        """返回最大相似度及其对应的参考照。"""
        if not self.faces:
            return 0.0, None
        best = max(self.faces, key=lambda f: float(np.dot(embedding, f.embedding)))
        return float(np.dot(embedding, best.embedding)), best

    def auto_threshold(self, default: float = 0.35, margin: float = 0.05) -> float:
        """用留一法估计阈值：参考照之间互相比对，取最小值再留一点余量。

        参考照少于两张时无法留一法，退回默认值。
        """
        if len(self.faces) < 2:
            return default
        similarities = []
        for i, face in enumerate(self.faces):
            others = [f.embedding for j, f in enumerate(self.faces) if j != i]
            similarities.append(max(float(np.dot(face.embedding, o)) for o in others))
        return float(np.clip(min(similarities) - margin, 0.25, 0.45))

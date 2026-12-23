"""证据折扣（卡 9-40）：把「数据完整性」折成因子与评级，供引擎 / 闸门 / 呈现层共用。

口径（与卡 9-39 一致）：

- 关键层三类：**L4 资金面**（funding 或 capital 至少一项）、**L3.6 脆弱性**（fragility 有输入）、
  **L3 燃料是否真实**（``fuel_source == "volume_profile"`` 视为代理）；
- 判定顺序：缺 L4 且 L3 代理 → ``SPECULATIVE``；缺 ≥2 层或 L3 代理 → ``LOW``；缺 1 层 → ``MEDIUM``；齐全 → ``HIGH``；
- 因子（暂定，P2 用回测校准）：HIGH 1.00 / MEDIUM 0.70 / LOW 0.45 / SPECULATIVE 0.30；
- ``factor <= EVIDENCE_ABSTAIN_MAX_FACTOR``（即 LOW / SPECULATIVE）时，引擎把 ``TRADE`` 降为
  ``WAIT_CONFIRMATION`` + ``EVIDENCE_INCOMPLETE``（弃权），闸门再标 ``NEED_CONFIRM``。

分层：本模块属于**判定层**（`services`），引擎与执行层都可依赖它；**不得**反向 import `engine`。
"""

from __future__ import annotations

from dataclasses import dataclass

EVIDENCE_HIGH = "HIGH"
EVIDENCE_MEDIUM = "MEDIUM"
EVIDENCE_LOW = "LOW"
EVIDENCE_SPECULATIVE = "SPECULATIVE"
EVIDENCE_RATINGS: tuple[str, ...] = (
    EVIDENCE_HIGH,
    EVIDENCE_MEDIUM,
    EVIDENCE_LOW,
    EVIDENCE_SPECULATIVE,
)
EVIDENCE_FACTORS: dict[str, float] = {
    EVIDENCE_HIGH: 1.0,
    EVIDENCE_MEDIUM: 0.70,
    EVIDENCE_LOW: 0.45,
    EVIDENCE_SPECULATIVE: 0.30,
}
# 弃权阈值：只有最低档（SPECULATIVE = L4 缺 + L3 代理）才弃权（卡 9-40 D3 / D4）
# 按 D4 红线：LOW 档若也弃权，回放数据（缺 L4/L3.6 但非代理）会**成交归零** → 只在 SPECULATIVE 档弃权。
EVIDENCE_ABSTAIN_MAX_FACTOR = EVIDENCE_FACTORS[EVIDENCE_SPECULATIVE]
EVIDENCE_INCOMPLETE = "EVIDENCE_INCOMPLETE"
PROXY_FUEL_SOURCE = "volume_profile"
CRITICAL_LAYER_TOTAL = 3
LOW_GAP_THRESHOLD = 2
LABEL_L4 = "L4 资金面"
LABEL_L36 = "L3.6 脆弱性"
LABEL_L3_PROXY = "L3 代理"


@dataclass(frozen=True, slots=True)
class EvidenceGrade:
    """一次证据完整性评级（纯数据；不读 I/O、不看品种）。"""

    rating: str
    factor: float
    missing: tuple[str, ...]
    proxy_l3: bool
    coverage: int
    coverage_total: int

    @property
    def label(self) -> str:
        """``reasoning["layer_evidence"]`` 的值：``factor=0.30|SPECULATIVE``。"""
        return f"factor={self.factor:.2f}|{self.rating}"

    @property
    def abstain(self) -> bool:
        """是否达到弃权门槛（LOW / SPECULATIVE）。"""
        return self.factor <= EVIDENCE_ABSTAIN_MAX_FACTOR


def grade(*, l4_present: bool, l36_present: bool, l3_proxy: bool) -> EvidenceGrade:
    """按三类关键层的「有没有」定级（确定性，取最严重者）。"""
    missing: list[str] = []
    if not l4_present:
        missing.append(LABEL_L4)
    if not l36_present:
        missing.append(LABEL_L36)
    if l3_proxy:
        missing.append(LABEL_L3_PROXY)
    lacking = len(missing)
    coverage = CRITICAL_LAYER_TOTAL - lacking
    if not l4_present and l3_proxy:
        rating = EVIDENCE_SPECULATIVE
    elif lacking >= LOW_GAP_THRESHOLD or l3_proxy:
        rating = EVIDENCE_LOW
    elif lacking == 1:
        rating = EVIDENCE_MEDIUM
    else:
        rating = EVIDENCE_HIGH
    return EvidenceGrade(
        rating=rating,
        factor=EVIDENCE_FACTORS[rating],
        missing=tuple(missing),
        proxy_l3=l3_proxy,
        coverage=coverage,
        coverage_total=CRITICAL_LAYER_TOTAL,
    )


__all__ = [
    "CRITICAL_LAYER_TOTAL",
    "EVIDENCE_ABSTAIN_MAX_FACTOR",
    "EVIDENCE_FACTORS",
    "EVIDENCE_HIGH",
    "EVIDENCE_INCOMPLETE",
    "EVIDENCE_LOW",
    "EVIDENCE_MEDIUM",
    "EVIDENCE_RATINGS",
    "EVIDENCE_SPECULATIVE",
    "LABEL_L3_PROXY",
    "LABEL_L4",
    "LABEL_L36",
    "LOW_GAP_THRESHOLD",
    "PROXY_FUEL_SOURCE",
    "EvidenceGrade",
    "grade",
]

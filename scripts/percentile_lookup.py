"""
값 → 백분위 역조회

목업의 "동종업종 대비 상위 N%" 표시가 호출하는 함수.
industry_cost_benchmark.json 의 percentile_grid(p01~p99)에 선형보간한다.

사용:
    from percentile_lookup import Benchmark
    bm = Benchmark()
    bm.percentile_of("CAFE_BAKERY", "fixed_cost_pct", 27.8)
    bm.describe("CAFE_BAKERY", "fixed_cost_pct", 27.8, lower_is_better=True)
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
BENCHMARK = ROOT / "data" / "processed" / "industry_cost_benchmark.json"


class Benchmark:
    def __init__(self, path=BENCHMARK):
        self.doc = json.loads(Path(path).read_text(encoding="utf-8"))
        self.grid_q = np.arange(1, 100)  # p01 ~ p99

    def _metric(self, cohort, metric):
        c = self.doc["cohorts"].get(cohort) or self.doc["by_industry"].get(str(cohort))
        if c is None:
            raise KeyError(f"unknown cohort: {cohort}")
        if c.get("suppressed"):
            raise ValueError(f"{cohort}: 표본 부족으로 분위수 미산출")
        m = c["metrics"].get(metric)
        if m is None:
            raise KeyError(f"unknown metric: {metric}")
        return c, m

    def percentile_of(self, cohort, metric, value):
        """value가 해당 코호트 분포에서 하위 몇 %인지 (0~100)."""
        _, m = self._metric(cohort, metric)
        grid = np.asarray(m["percentile_grid"], dtype=float)
        if value <= grid[0]:
            return 1.0
        if value >= grid[-1]:
            return 99.0
        return float(np.interp(value, grid, self.grid_q))

    def value_at(self, cohort, metric, percentile):
        """백분위 → 값. 목표값 설정에 쓴다."""
        _, m = self._metric(cohort, metric)
        grid = np.asarray(m["percentile_grid"], dtype=float)
        return float(np.interp(percentile, self.grid_q, grid))

    def describe(self, cohort, metric, value, lower_is_better=False):
        """목업에 그대로 넣을 수 있는 형태로 반환."""
        c, m = self._metric(cohort, metric)
        pct = self.percentile_of(cohort, metric, value)
        # rank_from_best: "상위 N%"의 N. CB 점수 표기 관례와 동일하게 1등이 상위 1%.
        #   지표가 클수록 좋으면(매출)  → 상위 = 100 - 백분위
        #   지표가 작을수록 좋으면(비용) → 상위 = 백분위
        rank = pct if lower_is_better else (100 - pct)
        better_than = (100 - pct) if lower_is_better else pct
        return {
            "cohort": cohort,
            "cohort_name": c["cohort_name"],
            "n": c["n"],
            "metric": metric,
            "label": m["label"],
            "value": round(value, 2),
            "percentile": round(pct, 1),
            "better_than_pct": round(better_than, 1),
            "rank_from_best_pct": round(rank, 1),
            "display": f"동종업종 상위 {rank:.0f}%",
            "median": m["p50"],
            "vs_median": round(value - m["p50"], 2),
            "distribution": {k: m[k] for k in ("p10", "p25", "p50", "p75", "p90")},
        }


if __name__ == "__main__":
    bm = Benchmark()
    print("=== 카페·베이커리 고정비 비중 분포 ===")
    _, m = bm._metric("CAFE_BAKERY", "fixed_cost_pct")
    for k in ("p10", "p25", "p50", "p75", "p90"):
        print(f"  {k}: {m[k]:>5.1f}%")
    print()
    for v in (20, 25, 27.8, 30, 35, 40):
        r = bm.describe("CAFE_BAKERY", "fixed_cost_pct", v, lower_is_better=True)
        print(f"  고정비 {v:>5}%  →  백분위 {r['percentile']:>4.1f}  ({r['display']})")

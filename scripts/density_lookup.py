"""
행정동/시군구 동종업종 밀도 조회

market_density.json / market_density_dong.csv 를 읽어 경쟁 밀도를 백분위로 돌려준다.

사용:
    from density_lookup import Density
    d = Density()
    d.sigungu("서울특별시", "강남구")
    d.dong("서울특별시", "강남구", "역삼1동")
"""
import json
from pathlib import Path

import pandas as pd


def _rank_position(series, value):
    """동점은 같은 순위. 1위가 가장 조밀."""
    return int((series > value).sum() + 1)

ROOT = Path(__file__).resolve().parent.parent
DONG_CSV = ROOT / "data" / "interim" / "market_density_dong.csv"
SIGUNGU_CSV = ROOT / "data" / "interim" / "market_density_sigungu.csv"
META = ROOT / "data" / "processed" / "market_density.json"


class Density:
    def __init__(self):
        self.dong_df = pd.read_csv(DONG_CSV)
        self.sigungu_df = pd.read_csv(SIGUNGU_CSV)
        self.meta = json.loads(META.read_text(encoding="utf-8"))

    def sigungu(self, sido, sigungu):
        r = self.sigungu_df[(self.sigungu_df["시도명"] == sido)
                            & (self.sigungu_df["시군구명"] == sigungu)]
        if r.empty:
            raise KeyError(f"{sido} {sigungu} 없음")
        r = r.iloc[0]
        col = self.sigungu_df["cafe_bakery_count"]
        med = float(col.median())
        pos = _rank_position(col, r["cafe_bakery_count"])
        n = int(len(self.sigungu_df))
        return {
            "level": "시군구", "sido": sido, "sigungu": sigungu,
            "count": int(r["cafe_bakery_count"]),
            "rank_position": pos, "n_sigungu": n,
            "rank_from_densest_pct": round(pos / n * 100, 1),
            "nationwide_median": med,
            "vs_median_ratio": round(r["cafe_bakery_count"] / med, 2),
            "display": f"전국 {n}개 시군구 중 {pos}위",
        }

    def dong(self, sido, sigungu, dong):
        r = self.dong_df[(self.dong_df["시도명"] == sido)
                         & (self.dong_df["시군구명"] == sigungu)
                         & (self.dong_df["행정동명"] == dong)]
        if r.empty:
            raise KeyError(f"{sido} {sigungu} {dong} 없음")
        r = r.iloc[0]
        col = self.dong_df["cafe_bakery_count"]
        med = float(col.median())
        pos = _rank_position(col, r["cafe_bakery_count"])
        n = int(len(self.dong_df))
        return {
            "level": "행정동", "sido": sido, "sigungu": sigungu, "dong": dong,
            "count": int(r["cafe_bakery_count"]),
            "coffee_shop": int(r["coffee_shop"]), "bakery": int(r["bakery"]),
            "rank_position": pos, "n_dong": n,
            "rank_from_densest_pct": round(pos / n * 100, 1),
            "rank_in_sigungu_pct": float(r["density_rank_in_sigungu_pct"]),
            "nationwide_median": med,
            "vs_median_ratio": round(r["cafe_bakery_count"] / med, 2),
            "display": f"전국 {n:,}개 행정동 중 {pos}위",
        }


if __name__ == "__main__":
    d = Density()
    print("=== 강남구 ===")
    for k, v in d.sigungu("서울특별시", "강남구").items():
        print(f"  {k}: {v}")
    print("\n=== 강남구 역삼1동 ===")
    for k, v in d.dong("서울특별시", "강남구", "역삼1동").items():
        print(f"  {k}: {v}")

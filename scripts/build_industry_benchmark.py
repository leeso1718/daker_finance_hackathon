"""
업종별 비용구조 벤치마크 산출

KREI 외식업체 경영실태조사 원시자료에서 세부 업종별 비용항목 분위수를 계산한다.
공표 보고서는 외식업 전체 평균만 주므로, 목업의 "동종업종 대비 상위 N%" 표시를
지원하려면 원시자료에서 분포를 직접 산출해야 한다.

기준 정의 (원시자료 검증 완료):
  c1b2         = 영업비용 / 매출액 * 100
  c1b3 ~ c1b9  = 각 비용항목 / 영업비용 * 100   (합계 = 100)
  c1b11        = 영업이익 / 매출액 * 100
  → 매출액 기준 비중 = c1b{k} * c1b2 / 100

검증: 2025년 조사 가중 산출값 식재료비 40.7%(매출액 기준) / 영업이익률 8.7%
      vs 공표치(2024년 조사, 2023년 기준) 40.4% / 8.9% — 재현 확인

사용:  python3 scripts/build_industry_benchmark.py
출력:  data/processed/industry_cost_benchmark.json
       data/interim/industry_cost_quantiles.csv
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"

SURVEY_YEAR = 2025
SRC = RAW / f"krei_외식업체경영실태조사_{SURVEY_YEAR}_원시자료.xlsx"

# A3 업종 코드북 — 2025년 조사표 기준
INDUSTRY = {
    1: "한식 음식점업", 2: "중식 음식점업", 3: "일식 음식점업",
    4: "서양식 음식점업", 5: "기타 외국식 음식점업", 6: "기관 구내식당업",
    7: "출장 및 이동 음식점업", 8: "제과점업",
    9: "피자·햄버거·샌드위치 및 유사 음식점업", 10: "치킨 전문점",
    11: "김밥 및 기타 간이 음식점업", 12: "간이 음식 포장 판매 전문점",
    13: "일반 유흥 주점업", 14: "무도 유흥 주점업", 15: "생맥주 전문점",
    16: "기타 주점업", 17: "커피 전문점", 18: "기타 비알코올 음료점업",
}

# 비용항목: 변수명 → (라벨, 고정비 여부)
# 고정비 정의: 매출과 무관하게 발생하며 사업주가 구조적으로 관리해야 하는 비용.
#   - 식재료비는 매출 연동 변동비이므로 제외
#   - 대표자 인건비는 실질적으로 사업주 몫(이익 성격)이므로 제외
COST_ITEMS = {
    "c1b3": ("식재료비", False),
    "c1b4": ("고용인 인건비", True),
    "c1b5": ("임차료", True),
    "c1b6": ("세금과 공과", True),
    "c1b7": ("가족 종사자 인건비", True),
    "c1b8": ("대표자 인건비", False),
    "c1b9": ("기타비용", False),
}
FIXED_COST_VARS = [v for v, (_, is_fixed) in COST_ITEMS.items() if is_fixed]

# 서비스가 조회하는 코호트
COHORTS = {
    "CAFE_BAKERY": ("카페·베이커리", [17, 8]),
    "COFFEE_SHOP": ("커피 전문점", [17]),
    "BAKERY": ("제과점업", [8]),
    "NON_ALCOHOLIC": ("비알코올 음료점업", [17, 18]),
    "ALL_FOODSERVICE": ("외식업 전체", list(INDUSTRY)),
}

QUANTILES = [0.10, 0.25, 0.50, 0.75, 0.90]
GRID = [round(q, 2) for q in np.arange(0.01, 1.00, 0.01)]


def weighted_quantile(values, weights, qs):
    """가중 분위수. 표본이 층화계통추출이므로 WT를 반드시 적용한다."""
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    ok = np.isfinite(values) & np.isfinite(weights) & (weights > 0)
    values, weights = values[ok], weights[ok]
    if len(values) == 0:
        return [float("nan")] * len(qs)
    order = np.argsort(values)
    values, weights = values[order], weights[order]
    cum = np.cumsum(weights) - 0.5 * weights
    cum /= weights.sum()
    return [float(np.interp(q, cum, values)) for q in qs]


def weighted_mean(values, weights):
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    ok = np.isfinite(values) & np.isfinite(weights)
    if not ok.any():
        return float("nan")
    return float(np.average(values[ok], weights=weights[ok]))


def load():
    df = pd.read_excel(SRC, sheet_name="Data", header=1)
    keep = ["a3", "WT", "c1a1", "c1a2", "c1a10", "c1b2", "c1b11",
            "b7a2et", "b7a1et", "b1a1", "b6a", *COST_ITEMS]
    d = df[keep].apply(pd.to_numeric, errors="coerce")

    # 매출액 기준 비중으로 환산
    for var, (label, _) in COST_ITEMS.items():
        d[f"rev_{var}"] = d[var] * d["c1b2"] / 100.0
    d["rev_fixed"] = sum(d[f"rev_{v}"] for v in FIXED_COST_VARS)
    d["rev_labor_total"] = d["rev_c1b4"] + d["rev_c1b7"] + d["rev_c1b8"]
    d["tenure_years"] = SURVEY_YEAR - d["b1a1"]
    return d


METRICS = [
    ("revenue_10k_krw",     "c1a1",         "연 매출액(만원)"),
    ("operating_margin_pct", "c1b11",       "영업이익률(%, 매출액 대비)"),
    ("food_material_pct",   "rev_c1b3",     "식재료비 비중(%, 매출액 대비)"),
    ("labor_employee_pct",  "rev_c1b4",     "고용인 인건비 비중(%)"),
    ("rent_pct",            "rev_c1b5",     "임차료 비중(%)"),
    ("tax_pct",             "rev_c1b6",     "세금과 공과 비중(%)"),
    ("labor_family_pct",    "rev_c1b7",     "가족 종사자 인건비 비중(%)"),
    ("labor_owner_pct",     "rev_c1b8",     "대표자 인건비 비중(%)"),
    ("other_cost_pct",      "rev_c1b9",     "기타비용 비중(%)"),
    ("labor_total_pct",     "rev_labor_total", "인건비 합계 비중(%)"),
    ("fixed_cost_pct",      "rev_fixed",    "고정비 비중(%) = 고용인+가족 인건비 + 임차료 + 세금"),
    ("monthly_rent_10k_krw", "b7a2et",      "월세(만원)"),
    ("deposit_10k_krw",     "b7a1et",       "임차보증금(만원)"),
    ("tenure_years",        "tenure_years", "업력(년)"),
]


def build_cohort(d, codes):
    sub = d[d["a3"].isin(codes)]
    w = sub["WT"]
    out = {"n": int(len(sub)), "weighted_n": round(float(w.sum()), 1), "metrics": {}}
    for key, var, label in METRICS:
        vals = sub[var]
        qs = weighted_quantile(vals, w, QUANTILES)
        grid = weighted_quantile(vals, w, GRID)
        out["metrics"][key] = {
            "label": label,
            "n_valid": int(np.isfinite(vals).sum()),
            "mean": round(weighted_mean(vals, w), 2),
            "p10": round(qs[0], 2), "p25": round(qs[1], 2), "p50": round(qs[2], 2),
            "p75": round(qs[3], 2), "p90": round(qs[4], 2),
            "percentile_grid": [round(v, 3) for v in grid],
        }
    return out


def main():
    d = load()
    INTERIM.mkdir(parents=True, exist_ok=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)

    cohorts = {}
    for cid, (name, codes) in COHORTS.items():
        c = build_cohort(d, codes)
        c["cohort_name"] = name
        c["industry_codes"] = codes
        c["industry_names"] = [INDUSTRY[k] for k in codes]
        cohorts[cid] = c

    by_industry = {}
    for code, name in INDUSTRY.items():
        c = build_cohort(d, [code])
        if c["n"] >= 30:                      # 표본 30 미만은 분위수 신뢰 어려움
            c["cohort_name"] = name
            by_industry[str(code)] = c
        else:
            by_industry[str(code)] = {"cohort_name": name, "n": c["n"],
                                      "suppressed": True,
                                      "reason": "표본 30 미만 — 분위수 미산출"}

    doc = {
        "dataset_id": "industry_cost_benchmark",
        "version": "1.0.0",
        "status": "ready",
        "generated_from": str(SRC.name),
        "purpose": "사업자의 비용 구조를 동종업종 분포 위에 위치시켜 백분위로 환산한다.",
        "source": {
            "publisher": "한국농촌경제연구원(KREI) / 농림축산식품부",
            "statistic_name": "외식업체 경영실태조사",
            "approval": "국가승인통계",
            "survey_year": SURVEY_YEAR,
            "sample_size": int(len(d)),
            "weighted": True,
            "weight_var": "WT",
            "url": "https://www.krei.re.kr/foodInfo/page/352",
        },
        "definitions": {
            "base": "모든 비중은 매출액 100% 기준. 원자료는 영업비용 기준(c1b3~c1b9 합=100)이므로 c1b2를 곱해 환산했다.",
            "fixed_cost": "고용인 인건비 + 가족 종사자 인건비 + 임차료 + 세금과 공과. "
                          "식재료비는 매출 연동 변동비, 대표자 인건비는 이익 성격이므로 제외.",
            "percentile_grid": "p01~p99 (1%p 간격) 가중 분위수. 값 → 백분위 역조회는 이 배열에 선형보간.",
            "caution": "분위수는 가중 산출이나 표본조사 기반이므로 소표본 코호트는 오차가 크다. n<30은 미산출.",
        },
        "validation": {
            "note": "공표치 재현 검증",
            "food_material_pct_computed": None,   # main() 말미에 채움
            "operating_margin_pct_computed": None,
            "published_reference": {"식재료비": 40.4, "영업이익률": 8.9,
                                    "기준": "2024년 조사(2023년 기준), n=3,196"},
        },
        "cohorts": cohorts,
        "by_industry": by_industry,
        "industry_codebook": INDUSTRY,
    }

    allc = cohorts["ALL_FOODSERVICE"]["metrics"]
    doc["validation"]["food_material_pct_computed"] = allc["food_material_pct"]["mean"]
    doc["validation"]["operating_margin_pct_computed"] = allc["operating_margin_pct"]["mean"]

    out = PROCESSED / "industry_cost_benchmark.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    rows = []
    for cid, c in cohorts.items():
        if c.get("suppressed"):
            continue
        for key, m in c["metrics"].items():
            rows.append({"cohort": cid, "cohort_name": c["cohort_name"], "n": c["n"],
                         "metric": key, "label": m["label"], "mean": m["mean"],
                         "p10": m["p10"], "p25": m["p25"], "p50": m["p50"],
                         "p75": m["p75"], "p90": m["p90"]})
    pd.DataFrame(rows).to_csv(INTERIM / "industry_cost_quantiles.csv",
                              index=False, encoding="utf-8-sig")

    print(f"wrote {out.relative_to(ROOT)}  ({out.stat().st_size/1024:.0f} KB)")
    print(f"wrote data/interim/industry_cost_quantiles.csv  ({len(rows)} rows)")
    for cid, c in cohorts.items():
        m = c["metrics"]
        print(f"  {c['cohort_name']:<14} n={c['n']:>4}  "
              f"고정비비중 p50={m['fixed_cost_pct']['p50']:>5.1f}%  "
              f"영업이익률 p50={m['operating_margin_pct']['p50']:>5.1f}%")


if __name__ == "__main__":
    main()

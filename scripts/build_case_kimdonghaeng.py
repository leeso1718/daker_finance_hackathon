"""
김동행 사장님 케이스 → 벤치마크 매핑

인터뷰 시나리오의 진술·마이데이터를 스키마에 넣고, 업종 분포 위에서 백분위로 환산한다.
목업이 읽는 형태 그대로 출력한다.

출력: data/processed/case_kimdonghaeng.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from percentile_lookup import Benchmark  # noqa: E402
from density_lookup import Density  # noqa: E402

COHORT = "CAFE_BAKERY"
bm = Benchmark()
dens = Density()

# --- 인터뷰/마이데이터에서 확정된 값 (단위: 만원) ---
MONTHLY_REVENUE_AVG = 2300      # 작년 연평균 카드매출
ANNUAL_REVENUE = MONTHLY_REVENUE_AVG * 12
RENT_TOTAL_MONTHLY = 415        # 임대료 350 + 관리비 → 인터뷰로 분해 확인
LABOR_MONTHLY_RANGE = (200, 250)  # 구간 진술, 미확정


def pct_of(metric, value, lower_is_better):
    return bm.describe(COHORT, metric, value, lower_is_better=lower_is_better)


fixed_lo = (RENT_TOTAL_MONTHLY + LABOR_MONTHLY_RANGE[0]) * 12 / ANNUAL_REVENUE * 100
fixed_hi = (RENT_TOTAL_MONTHLY + LABOR_MONTHLY_RANGE[1]) * 12 / ANNUAL_REVENUE * 100

case = {
    "case_id": "kimdonghaeng",
    "schema_version": "1.0.0",
    "profile": {
        "name": "김동행", "age": 40, "type": "개인사업자",
        "location": "서울 강남구", "industry_label": "카페·베이커리",
        "industry_codes": [17, 8],
        "cohort": COHORT,
        "cohort_n": bm.doc["cohorts"][COHORT]["n"],
        "business_tenure_months": 38,
    },
    "cb_snapshot": {
        "score": 680, "score_percentile": 42, "score_change_12m": 48,
        "expected_delinquency_pct": 3.9, "risk_grade": "B+",
        "review_note": "신용거래 기간 짧고, 최근 카드 사용 변동으로 상환여력 불확실",
        "population_context": {
            "source": "sme_finance_stats",
            "note": "업력 3년 이하 집단의 평균 신용등급 3.06 vs 3년 초과 2.76. "
                    "업력 3년 2개월은 이 경계 직후. 심사의견의 '신용거래 기간 짧고'는 이 분포의 반영.",
        },
    },
    "history": [
        {"date": "2024-03", "event": "A은행 운전자금 3,000만원 신청 → 거절",
         "stated_reason": "종합적 판단", "actual_reason": "상환여력 불확실"}
    ],
    "hypotheses": [
        {"id": 1, "observation": "2023.11 카드 사용 900만원 급증",
         "hypothesis": "소비가 아니라 사업 투자", "status": "resolved",
         "evidence": ["인터뷰 진술: 오븐 교체", "증빙 요청: 세금계산서·카드전표·설치사진"],
         "reclassified_as": "설비 투자"},
        {"id": 2, "observation": "최근 3개월 매출 19.6% 하락",
         "hypothesis": "추세가 아니라 계절 패턴", "status": "resolved",
         "evidence": ["카드매출 12개월 대조", "전년 동기 동일 패턴"],
         "reclassified_as": "반복 계절 변동"},
        {"id": 3, "observation": "고정비 정보 없음",
         "hypothesis": "관리 가능한 수준", "status": "unresolved",
         "evidence": ["임차료는 확정", "인건비는 구간 진술", "세금과 공과 미확인"],
         "reclassified_as": None},
    ],
    "financials": {
        "annual_revenue_10k_krw": ANNUAL_REVENUE,
        "revenue_source": "카드매출 마이데이터 12개월",
        "seasonality": {
            "peak_months": [4, 5, 6, 9, 10, 11], "trough_months": [1, 2, 3, 7, 8],
            "max_monthly_10k_krw": 3000, "min_monthly_10k_krw": 1700,
            "volatility_ratio": 1.76,
            "verified": True, "method": "카드매출 12개월 + 전년 동기 대조",
        },
        "rent": {"monthly_10k_krw": RENT_TOTAL_MONTHLY, "base_rent": 350,
                 "management_fee_included": True, "verified": True,
                 "source": "계좌 출금 내역 + 인터뷰 분해질문",
                 "lease_expiry": "2026-03", "remaining_months": 22},
        "labor": {"monthly_range_10k_krw": list(LABOR_MONTHLY_RANGE),
                  "verified": False, "reason": "월별 변동, 급여·재료비 분류 불가"},
        "tax": {"value": None, "verified": False, "reason": "미확인 — 추정값 입력하지 않음"},
    },
    "benchmark": {
        "cohort": COHORT,
        "cohort_name": bm.doc["cohorts"][COHORT]["cohort_name"],
        "n": bm.doc["cohorts"][COHORT]["n"],
        "source": "KREI 외식업체 경영실태조사 2025 원시자료 (가중)",
        "revenue": pct_of("revenue_10k_krw", ANNUAL_REVENUE, False),
        "rent_pct": pct_of("rent_pct", RENT_TOTAL_MONTHLY * 12 / ANNUAL_REVENUE * 100, True),
        "market_density": {
            "sigungu": dens.sigungu("서울특별시", "강남구"),
            "source": "소상공인시장진흥공단 상가(상권)정보 2026-06-30",
            "note": "매출 정보 없음. 경쟁 밀도 해석에만 사용.",
            "interpretation": "강남구는 전국 256개 시군구 중 카페·베이커리 밀도 1위. "
                              "전국 시군구 중위값(450개)의 5.3배. "
                              "임차료 비중이 상위 10%인 것과 같은 구조의 이면 — "
                              "높은 임대료는 곧 높은 경쟁 밀도의 상권에 있다는 뜻이다.",
        },
        "fixed_cost_pct_range": {
            "low": pct_of("fixed_cost_pct", fixed_lo, True),
            "high": pct_of("fixed_cost_pct", fixed_hi, True),
            "note": "세금과 공과 미확인분 제외. 확정 시 비중은 상승한다.",
            "status": "provisional",
        },
    },
    "goals": [
        {"id": 1, "goal": "고정비 구조 확정",
         "target": "세금과 공과 포함 고정비 비중 산출 후 관리",
         "target_value_pct": round(bm.value_at(COHORT, "fixed_cost_pct", 25), 1),
         "target_basis": f"카페·베이커리 p25 = {bm.value_at(COHORT, 'fixed_cost_pct', 25):.1f}% "
                         f"(중위값 {bm.doc['cohorts'][COHORT]['metrics']['fixed_cost_pct']['p50']}%)",
         "maps_to_hypothesis": 3,
         "evidence": ["세금계산서", "급여이체", "카드사용내역"]},
        {"id": 2, "goal": "주문 케이크 매출 안정화", "target": "월 400만원 이상",
         "target_basis": "구두 진술을 데이터로 전환", "maps_to_hypothesis": 1,
         "evidence": ["카드매출", "예약 기록"]},
        {"id": 3, "goal": "비수기 현금 확보", "target": "7~8월 현금성자산 1개월치",
         "target_basis": "계좌 잔액 저점 구간 방어", "maps_to_hypothesis": 2,
         "evidence": ["계좌 입출금"]},
    ],
    "verdict": {
        "requested_10k_krw": 3000, "decision": "추가 관찰 요청",
        "conditional_alternative_10k_krw": 1000,
        "reassessment_months": 6,
        "reassessment_basis": {
            "source": "소상공인 금융실태조사 2020",
            "note": "보증지원 효과 발현기간 '6개월 미만' 46.8%로 최다. 6개월 재평가 주기의 근거.",
        },
    },
}

out = ROOT / "data" / "processed" / "case_kimdonghaeng.json"
out.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)}")

b = case["benchmark"]
print(f"\n연 매출액      {ANNUAL_REVENUE:,}만원   → {b['revenue']['display']}")
print(f"임차료 비중    {b['rent_pct']['value']}%    → {b['rent_pct']['display']}  "
      f"(중위값 {b['rent_pct']['median']}%)")
print(f"고정비 비중    {fixed_lo:.1f}~{fixed_hi:.1f}%  → "
      f"{b['fixed_cost_pct_range']['low']['display']} ~ {b['fixed_cost_pct_range']['high']['display']}")
md = b["market_density"]["sigungu"]
print(f"경쟁 밀도      강남구 {md['count']:,}개  → {md['display']} "
      f"(전국 중위 {md['nationwide_median']:.0f}개의 {md['vs_median_ratio']}배)")

"""
행정동별 동종업종 밀도 산출

소진공 상가(상권)정보에서 카페·베이커리 점포를 전수 추출해 행정동/시군구 단위
경쟁 밀도를 만든다. KREI 벤치마크가 '비용 구조'를 준다면, 이건 '경쟁 환경'을 준다.

업종 매핑 — KREI 조사표 A3 코드 ↔ 표준산업분류(10차):
    A3=17 커피 전문점        ↔ I56221
    A3=8  제과점업           ↔ I56191
    (참고) 기타 비알코올     ↔ I56229

주의: 이 데이터에는 매출액이 없다. 점포 위치·업종만 있다.
      따라서 매출·계절성 검증에는 쓸 수 없고, 경쟁 밀도 해석에만 쓴다.

출처: https://www.data.go.kr/data/15083033/fileData.do (분기 갱신, 로그인 불필요)
사용: python3 scripts/build_market_density.py <상가정보.zip>
출력: data/processed/market_density.json
      data/interim/market_density_dong.csv
"""
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"

KSIC = {
    "I56221": {"name": "커피 전문점", "krei_a3": 17},
    "I56191": {"name": "제과점업", "krei_a3": 8},
    "I56229": {"name": "기타 비알코올 음료점업", "krei_a3": 18},
}
COHORT_CODES = ["I56221", "I56191"]        # 카페·베이커리
USECOLS = ["표준산업분류코드", "표준산업분류명", "시도명", "시군구명", "행정동명"]
CHUNK = 300_000


def decode_name(fn):
    try:
        raw = fn.encode("cp437")
    except UnicodeEncodeError:
        return fn
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return fn


def extract(zip_path):
    """zip 안 시도별 CSV를 스트리밍하며 대상 업종만 모은다."""
    z = zipfile.ZipFile(zip_path)
    parts = []
    total = 0
    for info in z.infolist():
        name = decode_name(info.filename)
        if not name.endswith(".csv"):
            continue
        with z.open(info) as fh:
            for ch in pd.read_csv(fh, usecols=USECOLS, dtype=str, chunksize=CHUNK):
                total += len(ch)
                parts.append(ch[ch["표준산업분류코드"].isin(KSIC)])
        print(f"  {name.split('_')[-2]:<6} 누적 {total:,}행", flush=True)
    return pd.concat(parts, ignore_index=True), total


def pct_rank(s):
    """값이 클수록 밀도 높음 → 상위 N% (1이 가장 조밀)."""
    return (100 - s.rank(pct=True) * 100).round(1)


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: build_market_density.py <상가정보.zip>")
    zip_path = sys.argv[1]

    print("추출 중...")
    df, total_rows = extract(zip_path)
    print(f"전국 {total_rows:,}행 중 대상 업종 {len(df):,}행")

    df = df.dropna(subset=["시군구명", "행정동명"])
    cohort = df[df["표준산업분류코드"].isin(COHORT_CODES)]

    # 행정동 단위 (시도+시군구+행정동으로 유일 식별)
    dong = (cohort.groupby(["시도명", "시군구명", "행정동명"])
                  .size().rename("cafe_bakery_count").reset_index())
    by_code = (cohort.groupby(["시도명", "시군구명", "행정동명", "표준산업분류코드"])
                     .size().unstack(fill_value=0).reset_index())
    dong = dong.merge(by_code, on=["시도명", "시군구명", "행정동명"], how="left")
    dong = dong.rename(columns={"I56221": "coffee_shop", "I56191": "bakery"})
    for c in ("coffee_shop", "bakery"):
        if c not in dong:
            dong[c] = 0
    dong["density_rank_nationwide_pct"] = pct_rank(dong["cafe_bakery_count"])
    dong["density_rank_in_sigungu_pct"] = (
        dong.groupby(["시도명", "시군구명"])["cafe_bakery_count"]
            .transform(lambda s: (100 - s.rank(pct=True) * 100).round(1)))
    dong = dong.sort_values("cafe_bakery_count", ascending=False)

    sigungu = (cohort.groupby(["시도명", "시군구명"])
                     .size().rename("cafe_bakery_count").reset_index())
    sigungu["density_rank_nationwide_pct"] = pct_rank(sigungu["cafe_bakery_count"])
    sigungu = sigungu.sort_values("cafe_bakery_count", ascending=False)

    INTERIM.mkdir(parents=True, exist_ok=True)
    dong.to_csv(INTERIM / "market_density_dong.csv", index=False, encoding="utf-8-sig")
    sigungu.to_csv(INTERIM / "market_density_sigungu.csv", index=False, encoding="utf-8-sig")

    q = dong["cafe_bakery_count"].quantile([.10, .25, .50, .75, .90]).round(1)
    doc = {
        "dataset_id": "market_density",
        "version": "1.0.0",
        "purpose": "행정동별 동종업종 경쟁 밀도. KREI 벤치마크가 비용 구조라면 이건 경쟁 환경.",
        "source": {
            "publisher": "소상공인시장진흥공단",
            "statistic_name": "상가(상권)정보",
            "reference": "2026-06-30 기준",
            "url": "https://www.data.go.kr/data/15083033/fileData.do",
            "license": "이용허락범위 제한 없음",
            "update_cycle": "분기",
            "login_required": False,
            "total_rows_nationwide": int(total_rows),
        },
        "industry_mapping": KSIC,
        "cohort_codes": COHORT_CODES,
        "limitation": "매출액 정보 없음. 점포 위치·업종만 수록. 매출·계절성 검증에는 사용 불가.",
        "totals": {
            "cafe_bakery_nationwide": int(len(cohort)),
            "coffee_shop": int((cohort["표준산업분류코드"] == "I56221").sum()),
            "bakery": int((cohort["표준산업분류코드"] == "I56191").sum()),
            "dong_count": int(len(dong)),
            "sigungu_count": int(len(sigungu)),
        },
        "dong_distribution": {f"p{int(k*100)}": float(v) for k, v in q.items()},
        "top_sigungu": sigungu.head(15).to_dict("records"),
        "top_dong": dong.head(20).to_dict("records"),
    }
    PROCESSED.mkdir(parents=True, exist_ok=True)
    (PROCESSED / "market_density.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n전국 카페·베이커리 {len(cohort):,}개 "
          f"(커피전문점 {doc['totals']['coffee_shop']:,} / 제과점 {doc['totals']['bakery']:,})")
    print(f"행정동 {len(dong):,}개 · 시군구 {len(sigungu):,}개")
    print(f"행정동당 점포수 분위: {dict(doc['dong_distribution'])}")
    print("\n시군구 상위 8:")
    print(sigungu.head(8).to_string(index=False))


if __name__ == "__main__":
    main()

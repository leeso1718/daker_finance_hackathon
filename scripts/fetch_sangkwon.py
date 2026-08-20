"""
소상공인시장진흥공단 상가(상권)정보 다운로드

공공데이터포털에서 로그인 없이 받는다. 분기마다 atchFileId가 바뀌므로
상세 페이지에서 자동으로 추출한다.

출처: https://www.data.go.kr/data/15083033/fileData.do
갱신: 분기 (다음 등록 예정 2026-10-31)
근거: 소상공인 보호 및 지원에 관한 법률 제13조
라이선스: 이용허락범위 제한 없음

사용: python3 scripts/fetch_sangkwon.py [저장경로]
"""
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

DATASET_PK = "15083033"
DETAIL_URL = f"https://www.data.go.kr/data/{DATASET_PK}/fileData.do"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"


def curl(url, out=None, headers=None):
    cmd = ["curl", "-sSL", "--max-time", "900", "-A", UA, "-e", DETAIL_URL]
    for h in headers or []:
        cmd += ["-H", h]
    cmd += ["-o", out or "-", url]
    r = subprocess.run(cmd, capture_output=out is None, text=out is None)
    if r.returncode != 0:
        raise RuntimeError(f"curl failed: {url}")
    return r.stdout if out is None else None


def resolve_download():
    """상세 페이지 → uddi 추출 → 메타 JSON → atchFileId 획득."""
    html = curl(DETAIL_URL)
    m = re.search(r"fn_fileDataDown\(\s*'([^']+)'\s*,\s*'([^']+)'", html)
    if not m:
        raise RuntimeError("fn_fileDataDown 호출을 못 찾음 — 페이지 구조가 바뀌었을 수 있음")
    pk, uddi = m.group(1), m.group(2)

    meta_url = ("https://www.data.go.kr/tcs/dss/selectFileDataDownload.do"
                f"?publicDataPk={pk}&publicDataDetailPk={uddi}&fileDetailSn=1&publicDataSj=")
    meta = json.loads(curl(meta_url, headers=["Accept: application/json"]))
    atch = meta.get("atchFileId")
    if not atch:
        raise RuntimeError("atchFileId 없음 — 로그인 요구로 정책이 바뀌었을 수 있음")
    info = meta.get("dataSetFileDetailInfo", {})
    return {
        "url": f"https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId={atch}&fileDetailSn=1",
        "name": info.get("dataNm", "sangga"),
        "stdr_de": info.get("stdrDe"),
        "next_update": info.get("nextRegistPrarnde"),
        "atch_file_id": atch,
    }


def main():
    d = resolve_download()
    print(f"데이터명   : {d['name']}")
    print(f"기준일     : {d['stdr_de']}")
    print(f"차기 등록  : {d['next_update']}")
    print(f"atchFileId : {d['atch_file_id']}")

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(f"{d['name']}.zip")
    out.parent.mkdir(parents=True, exist_ok=True)
    print(f"→ {out}")
    curl(d["url"], out=str(out))
    print(f"완료: {out.stat().st_size / 1024**2:.0f} MB")


if __name__ == "__main__":
    main()

"""광고 데이터 로딩 · 전처리 · 조인 파이프라인.

data/ 폴더의 모든 `*_channel.csv` / `*_appsflyer.csv` 파일을 자동으로 읽어
하나의 분석용 데이터프레임으로 합칩니다. 매일 전날 파일을 폴더에 추가하기만
하면 대시보드 새로고침 시 자동으로 반영됩니다.

조인 키: 일 · 채널 · 캠페인 · 그룹 · 소재
  - 채널 데이터의 `채널`(구글/네이버/메타)과
    앱스플라이어의 `미디어소스`(googleadwords_int 등)는 CHANNEL_MAP으로 통일.
"""

from __future__ import annotations

import glob
import os

import pandas as pd

# 채널 데이터의 채널명 ↔ 앱스플라이어 미디어소스 매핑 표.
# 새 채널이 생기면 여기 한 줄만 추가하면 됩니다.
CHANNEL_MAP: dict[str, str] = {
    "googleadwords_int": "구글",
    "naver_search": "네이버",
    "Facebook Ads": "메타",
}

JOIN_KEYS = ["일", "채널", "캠페인", "그룹", "소재"]

# 그룹(세부 타겟) → 타겟 대분류 매핑.
# 새 그룹명이 생기면 여기 한 줄만 추가하면 됩니다. 미정의 그룹은 "기타"로 분류.
TARGET_GROUP_MAP: dict[str, str] = {
    "논타겟": "신규획득(프로스펙팅)",
    "유사타겟": "신규획득(프로스펙팅)",
    "리마케팅": "리타겟팅·리텐션",
    "윈백": "리타겟팅·리텐션",
    "VIP": "리타겟팅·리텐션",
}


def classify_target(group: str) -> str:
    """그룹명을 타겟 대분류로 변환."""
    return TARGET_GROUP_MAP.get(group, "기타")


def _read_csv(path: str) -> pd.DataFrame:
    """BOM이 포함된 UTF-8 CSV를 안전하게 읽습니다."""
    return pd.read_csv(path, encoding="utf-8-sig")


def _list_files(data_dir: str, source: str) -> list[str]:
    """소스(channel/appsflyer)별 일별 CSV 목록을 정렬해 반환.

    신규 구조:  data/<source>/YYYY-MM-DD.csv   (권장)
    레거시 구조: data/YYYY-MM-DD_<source>.csv   (하위호환 — 둘 다 읽음)
    """
    nested = glob.glob(os.path.join(data_dir, source, "*.csv"))
    legacy = glob.glob(os.path.join(data_dir, f"*_{source}.csv"))
    return sorted(set(nested) | set(legacy))


def load_channel(data_dir: str) -> pd.DataFrame:
    """모든 채널 CSV를 합칩니다."""
    files = _list_files(data_dir, "channel")
    if not files:
        return pd.DataFrame()
    df = pd.concat([_read_csv(f) for f in files], ignore_index=True)
    df["일"] = pd.to_datetime(df["일"]).dt.normalize()
    # 동일 키 중복 행은 합산(같은 날짜 파일이 두 번 들어와도 안전).
    num_cols = ["노출", "클릭", "비용", "회원가입", "구매", "구매매출"]
    meta_cols = ["채널분류", "캠페인목적"]
    grouped = (
        df.groupby(JOIN_KEYS, as_index=False)
        .agg({**{c: "sum" for c in num_cols}, **{c: "first" for c in meta_cols}})
    )
    return grouped


def load_appsflyer(data_dir: str) -> pd.DataFrame:
    """모든 앱스플라이어 CSV를 합치고 채널명을 통일합니다."""
    files = _list_files(data_dir, "appsflyer")
    if not files:
        return pd.DataFrame()
    df = pd.concat([_read_csv(f) for f in files], ignore_index=True)
    df["일"] = pd.to_datetime(df["일"]).dt.normalize()
    df["채널"] = df["미디어소스"].map(CHANNEL_MAP).fillna(df["미디어소스"])
    num_cols = ["클릭", "회원가입", "구매", "구매매출"]
    grouped = (
        df.groupby(JOIN_KEYS, as_index=False)[num_cols].sum()
    )
    return grouped


def _safe_div(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """0으로 나누면 0을 반환하는 안전 나눗셈."""
    return (numerator / denominator.replace(0, pd.NA)).fillna(0)


def build_dataset(data_dir: str) -> pd.DataFrame:
    """채널 + 앱스플라이어를 조인하고 파생 지표를 계산합니다.

    채널 데이터를 기준(left)으로, 앱스플라이어 측정값은 `_af` 접미사로 붙입니다.
    - 채널 측정: 노출/클릭/비용 + 채널 보고 전환(회원가입/구매/구매매출)
    - 앱스플라이어 측정: 클릭_af/회원가입_af/구매_af/구매매출_af
    """
    ch = load_channel(data_dir)
    af = load_appsflyer(data_dir)

    if ch.empty:
        return pd.DataFrame()

    if af.empty:
        merged = ch.copy()
        for c in ["클릭", "회원가입", "구매", "구매매출"]:
            merged[f"{c}_af"] = 0
    else:
        merged = ch.merge(
            af,
            on=JOIN_KEYS,
            how="left",
            suffixes=("", "_af"),
        )
        for c in ["클릭_af", "회원가입_af", "구매_af", "구매매출_af"]:
            if c in merged.columns:
                merged[c] = merged[c].fillna(0)

    # 파생 지표 (채널 데이터 기준)
    merged["CTR"] = _safe_div(merged["클릭"], merged["노출"])          # 클릭률
    merged["CPC"] = _safe_div(merged["비용"], merged["클릭"])          # 클릭당비용
    merged["CPA_회원가입"] = _safe_div(merged["비용"], merged["회원가입"])
    merged["CPA_구매"] = _safe_div(merged["비용"], merged["구매"])
    merged["구매전환율"] = _safe_div(merged["구매"], merged["클릭"])
    merged["ROAS"] = _safe_div(merged["구매매출"], merged["비용"])     # 매출/비용

    # 타겟 대분류 (그룹 네이밍 컨벤션 기반)
    merged["타겟구분"] = merged["그룹"].map(classify_target)

    return merged.sort_values(["일", "채널", "캠페인", "그룹", "소재"]).reset_index(drop=True)


def _extract_date(path: str) -> str:
    """파일 경로에서 YYYY-MM-DD를 추출 (신규/레거시 파일명 모두 지원)."""
    base = os.path.basename(path).replace(".csv", "")
    # 신규: 2025-01-01 / 레거시: 2025-01-01_channel → 앞쪽 날짜 토큰
    return base.split("_")[0]


def file_inventory(data_dir: str) -> pd.DataFrame:
    """현재 폴더에 적재된 파일 현황(검수용). 날짜·소스별 정리."""
    rows = []
    for source in ("channel", "appsflyer"):
        for f in _list_files(data_dir, source):
            rows.append(
                {
                    "날짜": _extract_date(f),
                    "소스": source,
                    "경로": os.path.relpath(f, data_dir),
                }
            )
    inv = pd.DataFrame(rows)
    if not inv.empty:
        inv = inv.sort_values(["날짜", "소스"]).reset_index(drop=True)
    return inv

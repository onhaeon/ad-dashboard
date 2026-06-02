"""광고 성과 EDA 대시보드 — Daily / Deep Dive 2레이어 구조.

탭 구성:
  매일 쓰는 탭: 🏠 홈  📊 성과 추이  🎯 채널×타겟
  가끔 쓰는 탭: 🔬 소재 분석  📋 캠페인  ⚖️ 데이터 비교  🗂️ 원본

실행: streamlit run streamlit_app.py
"""

from __future__ import annotations

import os

import altair as alt
import pandas as pd

import streamlit as st

import data_pipeline as dp

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
CHART_H = 300

# 목표선 (docs/metrics.md 기준)
TARGET_ROAS = 4.0      # 400%
TARGET_CPA = 10_000    # ₩10,000
ALERT_ROAS_CHG = 0.30  # ±30% 이상 변화 시 이상치
ALERT_COST_CHG = 0.50  # ±50% 이상 변화 시 이상치

st.set_page_config(
    page_title="광고 성과 대시보드",
    page_icon=":material/insights:",
    layout="wide",
)


# ─────────────────────────────────────────────
# 데이터 로딩
# ─────────────────────────────────────────────


@st.cache_data(ttl=600, show_spinner="데이터 로딩 중…")
def load_data(data_dir: str, _sig: float) -> pd.DataFrame:
    return dp.build_dataset(data_dir)


def _sig(data_dir: str) -> float:
    files = dp._list_files(data_dir, "channel") + dp._list_files(data_dir, "appsflyer")
    return sum(os.path.getmtime(f) for f in files) if files else 0.0


def krw(v: float) -> str:
    if abs(v) >= 1e8:
        return f"{v/1e8:,.1f}억"
    if abs(v) >= 1e4:
        return f"{v/1e4:,.0f}만"
    return f"{v:,.0f}"


def pct(v: float) -> str:
    return f"{v*100:+.1f}%"


# ─────────────────────────────────────────────
# 사이드바 필터
# ─────────────────────────────────────────────


def sidebar_filters(df: pd.DataFrame) -> dict:
    with st.sidebar:
        st.markdown("### :material/filter_alt: 필터")
        if st.button(":material/refresh: 데이터 새로고침", width="stretch"):
            st.cache_data.clear()
            st.rerun()

        min_d, max_d = df["일"].min().date(), df["일"].max().date()
        date_range = st.date_input("기간", value=(min_d, max_d), min_value=min_d, max_value=max_d)
        channels = st.multiselect("채널", sorted(df["채널"].unique()), default=sorted(df["채널"].unique()))
        targets = st.multiselect(
            "타겟구분", sorted(df["타겟구분"].unique()), default=sorted(df["타겟구분"].unique())
        )
        groups = st.multiselect("그룹(세부)", sorted(df["그룹"].unique()), default=sorted(df["그룹"].unique()))
        purposes = st.multiselect(
            "캠페인목적",
            sorted(df["캠페인목적"].dropna().unique()),
            default=sorted(df["캠페인목적"].dropna().unique()),
        )
        st.divider()
        st.caption(f":material/folder: `{DATA_DIR}`")
        with st.expander("적재된 파일"):
            st.dataframe(dp.file_inventory(DATA_DIR), hide_index=True)

    return dict(date_range=date_range, channels=channels, targets=targets, groups=groups, purposes=purposes)


def apply_filters(df: pd.DataFrame, f: dict) -> pd.DataFrame:
    out = df.copy()
    dr = f["date_range"]
    if isinstance(dr, (tuple, list)) and len(dr) == 2:
        out = out[(out["일"] >= pd.Timestamp(dr[0])) & (out["일"] <= pd.Timestamp(dr[1]))]
    if f["channels"]:
        out = out[out["채널"].isin(f["channels"])]
    if f["targets"]:
        out = out[out["타겟구분"].isin(f["targets"])]
    if f["groups"]:
        out = out[out["그룹"].isin(f["groups"])]
    if f["purposes"]:
        out = out[out["캠페인목적"].isin(f["purposes"])]
    return out


# ─────────────────────────────────────────────
# 헬퍼: 날짜별 집계
# ─────────────────────────────────────────────


def _daily_agg(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("일", as_index=False)
        .agg(비용=("비용","sum"), 클릭=("클릭","sum"), 구매=("구매","sum"),
             구매매출=("구매매출","sum"), 노출=("노출","sum"))
        .assign(
            ROAS=lambda d: (d["구매매출"] / d["비용"].replace(0, pd.NA)).fillna(0),
            CPA=lambda d: (d["비용"] / d["구매"].replace(0, pd.NA)).fillna(0),
        )
        .sort_values("일")
    )


def _delta_card(col, label: str, val: str, delta: float | None, help: str = ""):
    """전일 대비 델타 포함 metric 카드."""
    delta_str = pct(delta) if delta is not None else None
    color = "normal"
    col.metric(label, val, delta=delta_str, help=help if help else None)


def _roas_color(roas: float) -> str:
    if roas >= TARGET_ROAS:
        return "🟢"
    if roas >= TARGET_ROAS * 0.5:
        return "🟡"
    return "🔴"


# ─────────────────────────────────────────────
# 탭 1: 홈 (전일 대비)
# ─────────────────────────────────────────────


def render_home(df: pd.DataFrame) -> None:
    daily = _daily_agg(df)
    dates = sorted(daily["일"].unique())

    if len(dates) < 2:
        # 데이터가 1일치뿐이면 절댓값만 표시
        st.info(
            ":material/info: 현재 **1일치** 데이터만 있어 전일 비교가 불가합니다. "
            "여러 날짜의 CSV를 `data/channel/` · `data/appsflyer/` 에 추가하면 자동으로 비교됩니다."
        )
        row = daily.iloc[-1]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric(":material/payments: 비용", f"₩{krw(row['비용'])}")
        c2.metric(f":material/savings: ROAS {_roas_color(row['ROAS'])}", f"{row['ROAS']*100:,.0f}%")
        c3.metric(":material/shopping_cart: 구매", f"{row['구매']:,.0f}")
        c4.metric(":material/trending_up: 구매매출", f"₩{krw(row['구매매출'])}")
        return

    today_r = daily[daily["일"] == dates[-1]].iloc[0]
    prev_r  = daily[daily["일"] == dates[-2]].iloc[0]
    today_label = dates[-1].strftime("%m/%d(%a)") if hasattr(dates[-1], "strftime") else str(dates[-1])
    prev_label  = dates[-2].strftime("%m/%d(%a)") if hasattr(dates[-2], "strftime") else str(dates[-2])

    st.markdown(f"##### 어제 **{today_label}** vs 그제 **{prev_label}**")

    def chg(now, prev):
        return (now - prev) / prev if prev else None

    c1, c2, c3, c4 = st.columns(4)
    _delta_card(c1, ":material/payments: 비용",
                f"₩{krw(today_r['비용'])}", chg(today_r['비용'], prev_r['비용']))
    _delta_card(c2, f":material/savings: ROAS {_roas_color(today_r['ROAS'])}",
                f"{today_r['ROAS']*100:,.0f}%", chg(today_r['ROAS'], prev_r['ROAS']))
    _delta_card(c3, ":material/shopping_cart: 구매",
                f"{today_r['구매']:,.0f}", chg(today_r['구매'], prev_r['구매']))
    _delta_card(c4, ":material/trending_up: 구매매출",
                f"₩{krw(today_r['구매매출'])}", chg(today_r['구매매출'], prev_r['구매매출']))

    # ── 이상치 알림 ──────────────────────────────
    st.divider()
    st.markdown("#### :material/warning: 이상치 알림")

    # 캠페인별 전일 대비 변화 감지
    camp_daily = (
        df.groupby(["일","채널","캠페인"], as_index=False)
        .agg(비용=("비용","sum"), 구매매출=("구매매출","sum"), 구매=("구매","sum"))
        .assign(ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0))
    )
    today_c = camp_daily[camp_daily["일"]==dates[-1]].copy()
    prev_c  = camp_daily[camp_daily["일"]==dates[-2]].copy()
    merged  = today_c.merge(prev_c, on=["채널","캠페인"], suffixes=("","_prev"))

    alerts = []
    for _, r in merged.iterrows():
        if r["비용_prev"] > 0:
            cost_chg = (r["비용"] - r["비용_prev"]) / r["비용_prev"]
            if abs(cost_chg) >= ALERT_COST_CHG:
                icon = "📈" if cost_chg > 0 else "📉"
                alerts.append(f"{icon} **{r['채널']} · {r['캠페인']}** 비용 {pct(cost_chg)} "
                               f"({krw(r['비용_prev'])}→{krw(r['비용'])}만원)")
        if r["ROAS_prev"] > 0:
            roas_chg = (r["ROAS"] - r["ROAS_prev"]) / r["ROAS_prev"]
            if abs(roas_chg) >= ALERT_ROAS_CHG:
                icon = "📈" if roas_chg > 0 else "📉"
                alerts.append(f"{icon} **{r['채널']} · {r['캠페인']}** ROAS {pct(roas_chg)} "
                               f"({r['ROAS_prev']*100:.0f}%→{r['ROAS']*100:.0f}%)")

    if alerts:
        for a in alerts:
            st.markdown(f"- {a}")
    else:
        st.success("이상치 없음 — 전일 대비 정상 범위입니다.")


# ─────────────────────────────────────────────
# 탭 2: 성과 추이
# ─────────────────────────────────────────────


def render_trend(df: pd.DataFrame) -> None:
    daily = _daily_agg(df)

    if len(daily) <= 1:
        st.info("날짜가 하루뿐입니다. 여러 날짜 CSV를 추가하면 추이 그래프가 그려집니다.")
        return

    # 컨트롤
    hcol1, hcol2 = st.columns([2, 3])
    with hcol1:
        period = st.segmented_control("기간", ["7일","14일","30일","전체"], default="전체", key="trend_period")
    with hcol2:
        metric = st.segmented_control("지표", ["ROAS","비용","구매","구매매출"], default="ROAS", key="trend_metric")

    # 기간 필터
    if period != "전체":
        n = int(period.replace("일",""))
        cutoff = daily["일"].max() - pd.Timedelta(days=n)
        daily = daily[daily["일"] >= cutoff]

    st.markdown("##### 전체 추이")

    if metric == "ROAS":
        # 목표선 포함 라인 차트
        base = alt.Chart(daily).encode(x=alt.X("일:T", title=None))
        line = base.mark_line(point=True).encode(
            y=alt.Y("ROAS:Q", title="ROAS (배)", scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("일:T", format="%Y-%m-%d"), alt.Tooltip("ROAS:Q", format=".2f")],
        )
        rule = alt.Chart(pd.DataFrame({"y":[TARGET_ROAS]})).mark_rule(
            strokeDash=[6,4], color="red", opacity=0.6
        ).encode(y="y:Q")
        st.altair_chart((line+rule).properties(height=CHART_H))
        st.caption(f":material/target: 목표선 ROAS {TARGET_ROAS*100:.0f}%")
    else:
        col = {"비용":"비용","구매":"구매","구매매출":"구매매출"}[metric]
        bar = alt.Chart(daily).mark_bar().encode(
            x=alt.X("일:T", title=None),
            y=alt.Y(f"{col}:Q", title=col),
            tooltip=[alt.Tooltip("일:T", format="%Y-%m-%d"), alt.Tooltip(f"{col}:Q", format=",.0f")],
        ).properties(height=CHART_H)
        st.altair_chart(bar)

    # 채널별 분리
    st.divider()
    st.markdown("##### 채널별 추이")

    ch_daily = (
        df.groupby(["일","채널"], as_index=False)
        .agg(비용=("비용","sum"), 구매=("구매","sum"),
             구매매출=("구매매출","sum"), 노출=("노출","sum"))
        .assign(ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0))
    )
    if period != "전체":
        cutoff = ch_daily["일"].max() - pd.Timedelta(days=n)
        ch_daily = ch_daily[ch_daily["일"] >= cutoff]

    col_map = {"ROAS":"ROAS","비용":"비용","구매":"구매","구매매출":"구매매출"}
    ycol = col_map[metric]

    chart = (
        alt.Chart(ch_daily)
        .mark_line(point=True)
        .encode(
            x=alt.X("일:T", title=None),
            y=alt.Y(f"{ycol}:Q", title=ycol, scale=alt.Scale(zero=False)),
            color=alt.Color("채널:N", title=None, legend=alt.Legend(orient="bottom")),
            tooltip=["채널", alt.Tooltip("일:T", format="%Y-%m-%d"), alt.Tooltip(f"{ycol}:Q", format=",.2f")],
        )
        .properties(height=CHART_H)
    )
    st.altair_chart(chart)


# ─────────────────────────────────────────────
# 탭 3: 채널 × 타겟
# ─────────────────────────────────────────────


def render_channel_target(df: pd.DataFrame) -> None:
    st.caption("채널 × 타겟구분 효율 비교. 초록 = 목표 초과 / 빨강 = 목표 미달.")

    pivot_metric = st.segmented_control("지표", ["ROAS","CPA(구매)","비용","구매"], default="ROAS", key="ct_metric")

    agg = (
        df.groupby(["채널","타겟구분"], as_index=False)
        .agg(비용=("비용","sum"), 구매=("구매","sum"), 구매매출=("구매매출","sum"))
        .assign(
            ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0),
            CPA=lambda d: (d["비용"]/d["구매"].replace(0,pd.NA)).fillna(0),
        )
        .rename(columns={"CPA":"CPA(구매)"})
    )

    col_map = {"ROAS":"ROAS","CPA(구매)":"CPA(구매)","비용":"비용","구매":"구매"}
    vcol = col_map[pivot_metric]

    # ── 히트맵 ────────────────────────────────
    heat = (
        alt.Chart(agg)
        .mark_rect(stroke="white", strokeWidth=2)
        .encode(
            x=alt.X("채널:N", title=None, axis=alt.Axis(labelFontSize=13)),
            y=alt.Y("타겟구분:N", title=None, axis=alt.Axis(labelFontSize=12)),
            color=alt.Color(
                f"{vcol}:Q",
                scale=alt.Scale(scheme="greens" if vcol != "CPA(구매)" else "reds"),
                title=vcol,
            ),
            tooltip=[
                "채널", "타겟구분",
                alt.Tooltip("ROAS:Q", format=".2f"),
                alt.Tooltip("CPA(구매):Q", format=",.0f"),
                alt.Tooltip("비용:Q", format=",.0f"),
                alt.Tooltip("구매매출:Q", format=",.0f"),
            ],
        )
        .properties(height=260)
    )
    text = (
        alt.Chart(agg)
        .mark_text(fontSize=13, fontWeight="bold")
        .encode(
            x="채널:N",
            y="타겟구분:N",
            text=alt.Text(f"{vcol}:Q", format=".1f" if vcol in ("ROAS","CPA(구매)") else ",.0f"),
            color=alt.value("white"),
        )
    )
    st.altair_chart(heat + text)

    # ── 채널별 타겟구분 비교 막대 ─────────────
    st.markdown("##### 채널별 타겟구분 비교")
    c1, c2 = st.columns(2)

    roas_bar = (
        alt.Chart(agg)
        .mark_bar()
        .encode(
            x=alt.X("채널:N", title=None),
            y=alt.Y("ROAS:Q", title="ROAS (배)"),
            color=alt.Color("타겟구분:N", title=None, legend=alt.Legend(orient="bottom")),
            xOffset="타겟구분:N",
            tooltip=["채널","타겟구분", alt.Tooltip("ROAS:Q", format=".2f")],
        )
        .properties(height=CHART_H)
    )
    target_rule = (
        alt.Chart(pd.DataFrame({"y":[TARGET_ROAS]}))
        .mark_rule(strokeDash=[6,4], color="red", opacity=0.6)
        .encode(y="y:Q")
    )
    with c1:
        st.markdown("**ROAS (목표선: 빨간점선)**")
        st.altair_chart(roas_bar + target_rule)

    cpa_bar = (
        alt.Chart(agg)
        .mark_bar()
        .encode(
            x=alt.X("채널:N", title=None),
            y=alt.Y("CPA(구매):Q", title="CPA ₩"),
            color=alt.Color("타겟구분:N", title=None, legend=alt.Legend(orient="bottom")),
            xOffset="타겟구분:N",
            tooltip=["채널","타겟구분", alt.Tooltip("CPA(구매):Q", format=",.0f")],
        )
        .properties(height=CHART_H)
    )
    with c2:
        st.markdown("**CPA 구매**")
        st.altair_chart(cpa_bar)

    # ── 세부 그룹 드릴다운 ────────────────────
    st.markdown("##### 세부 그룹 × 채널 드릴다운")
    grp = (
        df.groupby(["타겟구분","그룹","채널"], as_index=False)
        .agg(비용=("비용","sum"), 구매매출=("구매매출","sum"), 구매=("구매","sum"))
        .assign(
            ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0),
            CPA=lambda d: (d["비용"]/d["구매"].replace(0,pd.NA)).fillna(0),
        )
        .sort_values(["타겟구분","ROAS"], ascending=[True,False])
    )
    st.dataframe(
        grp, hide_index=True, width="stretch",
        column_config={
            "비용": st.column_config.NumberColumn("비용", format="₩%,d"),
            "구매매출": st.column_config.NumberColumn("구매매출", format="₩%,d"),
            "구매": st.column_config.NumberColumn("구매", format="%,d"),
            "CPA": st.column_config.NumberColumn("CPA", format="₩%,d"),
            "ROAS": st.column_config.ProgressColumn(
                "ROAS", format="%.1f", min_value=0, max_value=float(grp["ROAS"].max() or 1)
            ),
        },
    )


# ─────────────────────────────────────────────
# 탭 4: 소재 분석
# ─────────────────────────────────────────────


def render_creative(df: pd.DataFrame) -> None:
    # 소재명에서 타입·AB 파싱
    df = df.copy()
    df["소재타입"] = df["소재"].str.split("_").str[0]
    df["AB군"] = df["소재"].str.extract(r"_(A|B)_", expand=False).fillna("단일")

    # 소재 타입별 KPI
    st.markdown("##### 소재 타입별 효율")
    by_type = (
        df.groupby("소재타입", as_index=False)
        .agg(비용=("비용","sum"), 구매=("구매","sum"), 구매매출=("구매매출","sum"))
        .assign(ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0))
    )
    c1, c2 = st.columns(2)
    with c1:
        bar = (
            alt.Chart(by_type).mark_bar()
            .encode(
                x=alt.X("소재타입:N", title=None, sort="-y"),
                y=alt.Y("ROAS:Q", title="ROAS"),
                color=alt.Color("소재타입:N", legend=None),
                tooltip=["소재타입", alt.Tooltip("ROAS:Q", format=".2f"),
                         alt.Tooltip("비용:Q", format=",.0f")],
            ).properties(height=CHART_H)
        )
        rule = alt.Chart(pd.DataFrame({"y":[TARGET_ROAS]})).mark_rule(
            strokeDash=[6,4], color="red", opacity=0.6).encode(y="y:Q")
        st.altair_chart(bar + rule)
    with c2:
        donut = (
            alt.Chart(by_type).mark_arc(innerRadius=55)
            .encode(
                theta="비용:Q",
                color=alt.Color("소재타입:N", legend=alt.Legend(orient="bottom")),
                tooltip=["소재타입", alt.Tooltip("비용:Q", format=",.0f")],
            ).properties(height=CHART_H)
        )
        st.altair_chart(donut)

    # A/B 비교
    st.markdown("##### A/B 테스트 효율 비교")
    by_ab = (
        df.groupby(["소재타입","AB군"], as_index=False)
        .agg(비용=("비용","sum"), 구매=("구매","sum"), 구매매출=("구매매출","sum"))
        .assign(ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0))
    )
    ab_chart = (
        alt.Chart(by_ab).mark_bar()
        .encode(
            x=alt.X("소재타입:N", title=None),
            y=alt.Y("ROAS:Q"),
            color=alt.Color("AB군:N", title="A/B", legend=alt.Legend(orient="bottom")),
            xOffset="AB군:N",
            tooltip=["소재타입","AB군", alt.Tooltip("ROAS:Q", format=".2f"),
                     alt.Tooltip("비용:Q", format=",.0f")],
        ).properties(height=CHART_H)
    )
    st.altair_chart(ab_chart)

    # Top 10 소재
    st.markdown("##### 소재 Top 10 (구매매출 기준)")
    top = (
        df.groupby("소재", as_index=False)
        .agg(비용=("비용","sum"), 구매매출=("구매매출","sum"), 구매=("구매","sum"))
        .assign(ROAS=lambda d: (d["구매매출"]/d["비용"].replace(0,pd.NA)).fillna(0))
        .sort_values("구매매출", ascending=False).head(10)
    )
    h_chart = (
        alt.Chart(top).mark_bar()
        .encode(
            y=alt.Y("소재:N", sort="-x", title=None),
            x=alt.X("구매매출:Q", title="구매매출 ₩"),
            color=alt.Color("ROAS:Q", scale=alt.Scale(scheme="greens"), title="ROAS"),
            tooltip=["소재", alt.Tooltip("구매매출:Q", format=",.0f"),
                     alt.Tooltip("비용:Q", format=",.0f"), alt.Tooltip("ROAS:Q", format=".2f")],
        ).properties(height=360)
    )
    st.altair_chart(h_chart)


# ─────────────────────────────────────────────
# 탭 5: 캠페인 테이블
# ─────────────────────────────────────────────


def render_campaign(df: pd.DataFrame) -> None:
    tbl = (
        df.groupby(["채널","캠페인목적","캠페인"], as_index=False)
        .agg(비용=("비용","sum"), 노출=("노출","sum"), 클릭=("클릭","sum"),
             회원가입=("회원가입","sum"), 구매=("구매","sum"), 구매매출=("구매매출","sum"))
    )
    tbl["CTR"] = (tbl["클릭"] / tbl["노출"].replace(0, pd.NA)).fillna(0)
    tbl["CPA"] = (tbl["비용"] / tbl["구매"].replace(0, pd.NA)).fillna(0)
    tbl["ROAS"] = (tbl["구매매출"] / tbl["비용"].replace(0, pd.NA)).fillna(0)
    tbl = tbl.sort_values("구매매출", ascending=False)

    st.dataframe(
        tbl, hide_index=True, width="stretch",
        column_config={
            "비용": st.column_config.NumberColumn("비용", format="₩%,d"),
            "노출": st.column_config.NumberColumn("노출", format="%,d"),
            "클릭": st.column_config.NumberColumn("클릭", format="%,d"),
            "회원가입": st.column_config.NumberColumn("회원가입", format="%,d"),
            "구매": st.column_config.NumberColumn("구매", format="%,d"),
            "구매매출": st.column_config.NumberColumn("구매매출", format="₩%,d"),
            "CTR": st.column_config.NumberColumn("CTR", format="%.2f%%"),
            "CPA": st.column_config.NumberColumn("CPA", format="₩%,d"),
            "ROAS": st.column_config.ProgressColumn(
                "ROAS", format="%.1f", min_value=0, max_value=float(tbl["ROAS"].max() or 1)
            ),
        },
    )


# ─────────────────────────────────────────────
# 탭 6: 데이터 비교 (채널 vs 앱스플라이어)
# ─────────────────────────────────────────────


def render_compare(df: pd.DataFrame) -> None:
    st.caption(
        "채널 플랫폼 보고 전환 vs 앱스플라이어 어트리뷰션 전환 비교. "
        "차이가 크면 어트리뷰션 윈도우·중복집계·트래킹 누락을 점검하세요."
    )
    agg = df.groupby("채널", as_index=False).agg(
        구매_채널=("구매","sum"), 구매_af=("구매_af","sum"),
        구매매출_채널=("구매매출","sum"), 구매매출_af=("구매매출_af","sum"),
    )
    agg["구매_차이"] = agg["구매_채널"] - agg["구매_af"]
    agg["매출_차이"] = agg["구매매출_채널"] - agg["구매매출_af"]

    m = agg.melt(id_vars="채널", value_vars=["구매_채널","구매_af"],
                 var_name="출처", value_name="구매수")
    m["출처"] = m["출처"].map({"구매_채널":"채널 보고","구매_af":"앱스플라이어"})
    chart = (
        alt.Chart(m).mark_bar()
        .encode(
            x=alt.X("채널:N", title=None),
            y=alt.Y("구매수:Q"),
            color=alt.Color("출처:N", title=None, legend=alt.Legend(orient="bottom")),
            xOffset="출처:N",
            tooltip=["채널","출처", alt.Tooltip("구매수:Q", format=",.0f")],
        ).properties(height=CHART_H)
    )
    st.altair_chart(chart)

    st.markdown("##### 채널별 차이 요약")
    st.dataframe(
        agg[["채널","구매_채널","구매_af","구매_차이","구매매출_채널","구매매출_af","매출_차이"]],
        hide_index=True, width="stretch",
        column_config={
            c: st.column_config.NumberColumn(c, format="%,d" if "구매" in c and "매출" not in c else "₩%,d" if "매출" in c else "%,d")
            for c in ["구매_채널","구매_af","구매_차이","구매매출_채널","구매매출_af","매출_차이"]
        },
    )


# ─────────────────────────────────────────────
# 메인
# ─────────────────────────────────────────────


def main() -> None:
    st.title(":material/insights: 광고 성과 대시보드")

    df_all = load_data(DATA_DIR, _sig(DATA_DIR))
    if df_all.empty:
        st.warning(f"`{DATA_DIR}` 에 데이터가 없습니다. CSV를 추가해주세요.")
        st.stop()

    f = sidebar_filters(df_all)
    df = apply_filters(df_all, f)
    if df.empty:
        st.info("선택한 필터에 해당하는 데이터가 없습니다.")
        st.stop()

    dmin = df["일"].min().date()
    dmax = df["일"].max().date()
    st.caption(
        f"기간 **{dmin} ~ {dmax}** · 행 **{len(df):,}** · "
        f"채널 **{', '.join(sorted(df['채널'].unique()))}**"
    )

    # ── 탭 구분선 라벨 ────────────────────────
    st.markdown(
        "<p style='font-size:0.72rem;color:#71717a;margin:8px 0 2px;letter-spacing:.05em'>"
        "▸ 매일 쓰는 탭</p>",
        unsafe_allow_html=True,
    )

    tab_home, tab_trend, tab_ct, tab_creative, tab_campaign, tab_compare, tab_raw = st.tabs([
        ":material/home: 홈",
        ":material/show_chart: 성과 추이",
        ":material/target: 채널×타겟",
        ":material/image: 소재 분석",
        ":material/campaign: 캠페인",
        ":material/compare_arrows: 데이터 비교",
        ":material/table: 원본 데이터",
    ])

    with tab_home:
        render_home(df)
    with tab_trend:
        render_trend(df)
    with tab_ct:
        render_channel_target(df)
    with tab_creative:
        render_creative(df)
    with tab_campaign:
        render_campaign(df)
    with tab_compare:
        render_compare(df)
    with tab_raw:
        st.dataframe(df, hide_index=True, width="stretch", height=460)
        st.download_button(
            ":material/download: 전처리 데이터 CSV 다운로드",
            df.to_csv(index=False).encode("utf-8-sig"),
            file_name="processed_ad_data.csv",
            mime="text/csv",
        )


if __name__ == "__main__":
    main()

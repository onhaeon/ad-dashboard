# 광고 성과 EDA 대시보드

채널 데이터 + 앱스플라이어 데이터를 자동으로 합쳐 EDA·시각화하는 로컬 Streamlit 대시보드.

## 빠른 시작

```bash
cd ad-dashboard
source .venv/bin/activate          # 가상환경 활성화
streamlit run streamlit_app.py     # 대시보드 실행 → 브라우저 자동 오픈
```

브라우저가 안 열리면 터미널에 표시되는 `Local URL` (예: http://localhost:8501) 접속.

## 매일 데이터 업데이트 (자동 반영)

별도 작업 필요 없습니다. **전날 파일을 소스별 폴더에 넣기만** 하면 됩니다.

```
data/
├── channel/          ← 채널 raw 데이터 (일별)
│   ├── 2025-01-01.csv
│   └── 2025-01-02.csv   ← 새로 추가
└── appsflyer/        ← 앱스플라이어 raw 데이터 (일별)
    ├── 2025-01-01.csv
    └── 2025-01-02.csv   ← 새로 추가
```

- 파일명 규칙: 각 폴더 안에 `YYYY-MM-DD.csv` (날짜만)
- 대시보드는 두 폴더 안의 **모든** 파일을 읽어 합칩니다.
- (하위호환) 예전 평면 구조 `data/YYYY-MM-DD_channel.csv`도 계속 읽힙니다.
- 파일을 추가/수정하면 사이드바 **🔄 데이터 새로고침** 버튼으로 즉시 갱신
  (또는 페이지 새로고침 — 캐시는 10분 TTL).

## 데이터 처리 방식

- **조인 키**: `일 · 채널 · 캠페인 · 그룹 · 소재`
- **채널명 통일**: 채널 데이터(`구글`)와 앱스플라이어(`googleadwords_int`)를
  `data_pipeline.py`의 `CHANNEL_MAP`으로 매핑.
  - 새 채널이 생기면 `CHANNEL_MAP`에 한 줄 추가:
    ```python
    CHANNEL_MAP = {
        "googleadwords_int": "구글",
        "naver_search": "네이버",
        "Facebook Ads": "메타",
        "tiktok_int": "틱톡",   # ← 예시
    }
    ```
- **파생 지표**: CTR, CPC, CPA(회원가입/구매), 구매전환율, ROAS
- **데이터 측정 비교**: 채널 플랫폼 보고 전환 vs 앱스플라이어 어트리뷰션 전환

## 구성

| 파일 | 역할 |
|------|------|
| `streamlit_app.py` | 대시보드 UI (KPI·차트·탭) |
| `data_pipeline.py` | 폴더 로딩·조인·전처리·파생지표 |
| `.streamlit/config.toml` | 테마(shadcn) |
| `data/` | 원본 CSV 적재 폴더 |
| `requirements.txt` | 의존성 |

## 새 환경에서 재설치

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

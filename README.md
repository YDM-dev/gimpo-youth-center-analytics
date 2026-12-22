# 김포시 청년지원센터 | 운영 데이터 표준화 및 KPI 분석.

민간위탁에서 직영으로 전환된 청년지원센터의 출결·운영 기록을 정비하고, 이용자 수요 분석과 운영 개선을 지원한 프로젝트입니다. 업무에 활용한 분석 코드를 기능별로 정리하고, 데이터 품질 관리 규칙과 검증 테스트를 추가해 저장소를 구성했습니다.

**참여 기간:** 2025.11–2026.06 · **담당:** 출결 전산화, 데이터 품질 관리, EDA, KPI 분석, 운영 개선 및 평가자료 작성

## 주요 성과

| 지표 | 2025년 | 2026년 | 비교 |
|---|---:|---:|---:|
| **3–6월 방문 기록** | 1,690건 | 2,827건 | **1.67배** |
| **3–6월 수강 집계** | 661건 | 920건 | **1.39배** |
| 3–5월 방문 기록 | 1,250건 | 2,140건 | 1.71배 |
| 3–5월 수강 집계 | 488건 | 800건 | 1.64배 |
| 1–5월 방문 기록 | 1,420건 | 3,315건 | 2.33배 |
| 1–5월 수강 집계 | 594건 | 1,220건 | 2.05배 |

- 2025년 운영 기준선: 방문 기록 5,403건, 수강 집계 1,620건
- 프로그램 보고 이수율: 2025년 연간 57.6% / 2026년 1–5월 92.4%
- SNS 유입 비중: 26.3% → 47.5% (+21.2%p)
- 기관 중간평가 D → B등급 상향에 기여

대표 비교 구간은 초기 기록 미비 기간을 제외한 3–6월입니다. 방문 기록은 방문 건수 기준이며, 이수율은 각 보고 기간을 병기합니다.

## 데이터 품질 관리

일일 출결 기록을 Excel에서 검수하고, 퇴실 미입력 기록은 업무 마감 기준 시각으로 보정했습니다. 비정상 체류시간과 시간 순서 오류는 보고 전에 확인하고 정비했습니다.

저장소에는 이러한 업무 규칙을 반영한 Python 검증 기능을 구성했습니다.

```mermaid
flowchart LR
    A[출결 Excel] --> B[컬럼 및 시간 형식 표준화]
    B --> C[누락 및 체류시간 검증]
    C --> D[마감 기준 보정 및 검수 대상 분류]
    D --> E[품질 집계]
    F[운영 집계 JSON] --> G[기간 및 집계 검증]
    G --> H[EDA 및 KPI 분석]
```

| 처리 항목 | 구현 방식 |
|---|---|
| 퇴실시간 누락 | 지정한 마감 시각 기준 보정, 원본 시각과 보고 시각 구분 |
| 비정상 체류시간 | 최대 허용 체류시간 초과 기록 분류 (기본 720분) |
| 시간 순서·형식 오류 | 별도 상태 분류 및 체류시간 산출 제외 |
| 거점별 입력 양식 | 명시적 컬럼 매핑 및 중복 컬럼 확인 |
| 이용 목적 | 단기 방문·출력·대여 등 목적별 분류 |

### 품질 검증 예제

![Attendance data quality](outputs/demo/data_quality_report.png)

합성 Excel 2개, 8건으로 정상 4건, 마감 기준 보정 1건, 시간 순서 오류 1건, 형식 오류 1건, 최대 체류시간 초과 1건을 검증합니다. 마감 시각 21:00은 실행 예시이며, 운영 조건에 따라 지정합니다.

[품질 검증 결과](outputs/demo/data_quality_report.json) · [전처리 코드](src/preprocess_logs.py)

## 분석 결과

### 2025년 기준선 분석

![2025 operating baseline](outputs/2025_baseline_eda.png)

지역별 방문 분포, 월별 추이, 프로그램 참여 현황을 분석해 거점 운영과 교육과정 개선에 활용했습니다.

### 2026년 동월 KPI 비교

![2026 KPI comparison](outputs/2026_kpi_comparison.png)

[동월 비교 산출 결과](outputs/2026_kpi_comparison.json) · [지표 정의](docs/metric_definitions.md)

## 프로젝트 포트폴리오

![Project overview](slides/1.png)

![Data quality](slides/4.png)

![Performance evaluation](slides/8.png)

![Python modules](slides/9.png)

[01](slides/1.png) · [02](slides/2.png) · [03](slides/3.png) · [04](slides/4.png) · [05](slides/5.png) · [06](slides/6.png) · [07](slides/7.png) · [08](slides/8.png) · [09](slides/9.png) · [10](slides/10.png)

## 코드 구성

```text
.
├── data/aggregates.json       # 운영 집계값
├── src/
│   ├── preprocess_logs.py     # 출결 표준화 및 품질 검증
│   ├── metrics.py             # 비교 기간 검증 및 KPI 계산
│   ├── charting.py            # 시각화 공통 함수
│   ├── eda_2025_baseline.py   # 기준선 분석
│   └── evaluate_2026_kpi.py   # 전년 동월 비교
├── scripts/                  # 실행용 예제
├── tests/                    # 전처리·집계·경계 조건 검증
├── outputs/                  # 분석 및 검증 결과
├── slides/                   # 발표 자료 10장
└── docs/metric_definitions.md
```

## 실행 방법

Python 3.11 이상을 권장합니다.

```bash
python -m pip install -r requirements-dev.txt
python src/eda_2025_baseline.py
python src/evaluate_2026_kpi.py
python scripts/run_demo.py
python -m pytest -q
```

마감 시각 및 체류시간 기준을 지정한 예제:

```bash
python scripts/make_demo_workbook.py
python src/preprocess_logs.py --input-dir data/private --closing-time 21:00 --max-stay-minutes 720
```

마감 시각을 지정하지 않으면 누락 상태를 유지합니다. 입력 시각과 보정 시각을 구분하여 관리하며, 오류 기록은 별도로 분류합니다.

공개 저장소는 운영 집계값과 합성 예제 데이터로 실행할 수 있도록 구성했습니다. 개별 이용자 기록은 포함하지 않습니다.

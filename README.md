# naver-marcap-kospi

KOSPI 수급(연기금등·외국인), 필라델피아 반도체지수(SOX) 상관관계, 삼성전자·SK하이닉스 그룹 시가총액 비중을 매일 자동 수집해 GitHub Pages로 배포하는 정적 대시보드.

![Dashboard Preview](./screen.jpg)

## 디렉터리 구조

```text
naver-marcap-kospi/
├── .github/workflows/deploy.yml  # 평일 17:00 KST 자동 수집 및 GitHub Pages 배포
├── fetch_data.py                 # 데이터 수집 및 public/data.json 생성 스크립트
├── public/
│   ├── index.html                # ECharts 기반 대시보드 UI
│   └── data.json                 # 정적 데이터 번들
└── screen.jpg                    # 대시보드 미리보기 이미지
```

## 데이터 소스

- Naver Stock API: KOSPI 지수, SOX 지수, 투자자별 일별 순매수(연기금등 `6000`, 외국인 `9000`)
- FinanceData marcap: KOSPI 전체 시가총액 및 삼성전자(`005930`, `005935`)·SK하이닉스(`000660`, `402340`) 시가총액 비중

## 로컬 실행

```bash
python -m venv .venv
source .venv/bin/activate
pip install pandas pyarrow

# public/data.json 갱신
python fetch_data.py

# 로컬 정적 서버 실행
python -m http.server 8000 --directory public
```

## 자동 배포 (GitHub Actions)

- 스케줄: 매주 월~금 17:00 KST (`0 8 * * 1-5` UTC)
- 수동/푸시 트리거: `main` 브랜치 푸시 또는 `workflow_dispatch`

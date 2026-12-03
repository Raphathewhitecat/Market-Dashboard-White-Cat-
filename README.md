# 데일리 마켓 리포트

- `index.html` 화면 (디자인은 여기만 고치면 됨)
- `data/latest.json` 오늘 데이터 (화면이 읽음, 일정(events)은 직접 편집)
- `collect.py` 지표·뉴스 수집, `.github/workflows/daily.yml` 평일 07:30 KST 자동 실행

## 올리는 순서
1. GitHub에서 새 저장소(공개)를 만들고 이 폴더 내용을 올린다.
2. Settings → Secrets and variables → Actions 에 3개 등록: `ANTHROPIC_API_KEY`, `FRED_API_KEY`(fred.stlouisfed.org 무료), `ECOS_API_KEY`(ecos.bok.or.kr 무료)
3. Settings → Pages → Branch `main` / root 로 켜면 홈페이지 주소가 생긴다.
4. Actions 탭 → daily-update → Run workflow 로 첫 실행, 로그에서 오류 확인.

## 알아둘 점
- 수집 코드는 실행 검증 전이다. 항목 실패 시 화면에 `—` 와 실패 목록이 표시된다.
- 화면은 noindex 이지만 링크를 아는 사람은 누구나 볼 수 있다.
- 배색은 NH투자증권 느낌의 근사값(`index.html` 의 `--blue`, `--green`)이다. 공식 색상 코드로 교체 가능.

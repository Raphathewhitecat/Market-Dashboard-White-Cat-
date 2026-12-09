"""매일 data/latest.json 을 갱신한다. (GitHub Actions 에서 실행)
필요한 환경변수: ANTHROPIC_API_KEY, FRED_API_KEY, ECOS_API_KEY
주의: 작성 환경에서 외부 접속이 막혀 있어 실행 검증을 못 했다. 첫 실행 로그를 보고 수정할 것."""
import os, re, json, datetime as dt, requests, yfinance as yf
from anthropic import Anthropic

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "latest.json")
D = json.load(open(P, encoding="utf-8"))
KST = dt.timezone(dt.timedelta(hours=9))
today = dt.datetime.now(KST).date()
warn = []

# 이름 변경·삭제 항목을 기존 data/latest.json 에도 반영 (여러 번 실행해도 안전)
REN = {"코스피": "KOSPI", "코스닥": "KOSDAQ", "다우존스": "Dow Jones", "나스닥": "NASDAQ"}
DROP = {"코스피200", "코스닥150", "필라델피아 반도체", "글로벌 Agg", "독일채 10년", "MSCI ACWI", "MSCI ACWI (ETF)"}
CUT = today - dt.timedelta(days=1)  # 전날까지의 확정 종가만 사용 (오늘 장중 값 제외)
for g in D["groups"]:
    g["r"] = [r for r in g["r"] if r[0] not in DROP]
    for r in g["r"]:
        r[0] = REN.get(r[0], r[0])
for c in D["charts"]:
    c["n"] = REN.get(c["n"], c["n"])

def closes(sym, n=22):
    s = yf.Ticker(sym).history(period="2mo")["Close"].dropna()
    s = s[[d <= CUT for d in s.index.date]]
    return s.tail(n)

def ytd(sym):
    """올해 1월 첫 거래일부터 전일까지 종가 (차트용)"""
    s = yf.Ticker(sym).history(period="2y")["Close"].dropna()
    Y0 = dt.date(today.year, 1, 1)
    s = s[[Y0 <= d <= CUT for d in s.index.date]]
    return s

def num(v, dec=2):
    return f"{v:,.{dec}f}"

def put(name, text, d=0, diff=""):
    for g in D["groups"]:
        for r in g["r"]:
            if r[0] == name:
                r[1:] = [text, d, diff] if d else [text]
                return
    warn.append(name + "(행 없음)")

def sign(x):
    return 1 if x > 0 else -1 if x < 0 else 0

# 1) 야후파이낸스: 지수, 환율, 원자재, 코인
IDX = {"KOSPI": "^KS11", "KOSDAQ": "^KQ11", "Dow Jones": "^DJI", "NASDAQ": "^IXIC", "S&P 500": "^GSPC"}
def naver(code, n=22):
    """네이버 증권 일별 종가 (야후가 한국 지수 최신일을 늦게 줄 때 보조로 사용)"""
    r = requests.get(f"https://m.stock.naver.com/api/index/{code}/price", params=dict(pageSize=n, page=1),
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=20).json()
    rows = sorted((x["localTradedAt"][:10], float(str(x["closePrice"]).replace(",", ""))) for x in r)
    return [(d, v) for d, v in rows if d <= CUT.isoformat()]

for name, sym in IDX.items():
    try:
        s = ytd(sym)
        days = [f"{d:%Y-%m-%d}" for d in s.index]; vals = [float(x) for x in s]
        print(name, "yahoo last:", days[-1])
        if name in ("KOSPI", "KOSDAQ"):
            try:
                nv = naver(name)
                print(name, "naver last:", nv[-1][0] if nv else None)
                for d, v in nv:
                    if d > days[-1]:
                        days.append(d); vals.append(v)
            except Exception as e:
                print(name, "naver fail:", str(e)[:80])
        a, b = vals[-1], vals[-2]
        put(name, num(a, 1), sign(a - b), num(abs(a - b), 1))
        for c in D["charts"]:
            if c["n"] == name:
                pc = (a / b - 1) * 100
                c.update(v=num(a, 1),c=f"{'+' if pc >= 0 else '-'}{abs(pc):.2f}%", s=[round(x, 2) for x in vals],
                         d=days,
                         l=f"{days[0][5:].replace('-', '/')}~{days[-1][5:].replace('-', '/')}")
    except Exception as e:
        warn.append(f"{name}: {str(e)[:40]}"); put(name, "—")

def fx(name, f, dec=2, unit=""):
    try:
        a, b = f(-1), f(-2)
        put(name, num(a, dec), sign(a - b), num(abs(a - b), dec) if dec else "")
    except Exception as e:
        warn.append(name); put(name, "—")

krw, jpy, eur, dxy = (closes(s, 5) for s in ("KRW=X", "JPY=X", "EURUSD=X", "DX-Y.NYB"))
fx("원/달러", lambda i: krw.iloc[i], 2)
# 원/달러는 한국은행 ECOS 종가(15:30) 우선, 없거나 야후보다 늦으면 야후 값 유지
try:
    k = os.environ["ECOS_API_KEY"]; st = (today - dt.timedelta(days=14)).strftime("%Y%m%d")
    u = f"https://ecos.bok.or.kr/api/StatisticSearch/{k}/json/kr/1/20/731Y003/D/{st}/{CUT:%Y%m%d}/0000003"
    rows = requests.get(u, timeout=30).json()["StatisticSearch"]["row"]
    last = dt.datetime.strptime(rows[-1]["TIME"], "%Y%m%d").date()
    a, b = (float(str(r["DATA_VALUE"]).replace(",", "")) for r in (rows[-1], rows[-2]))
    print("원/달러 ecos last:", last, a, "yahoo last:", krw.index[-1].date())
    if last >= krw.index[-1].date():
        put("원/달러", num(a, 2), sign(a - b), num(abs(a - b), 2))
except Exception as e:
    print("원/달러 ecos fail:", str(e)[:80])
fx("원/엔", lambda i: krw.iloc[i] / jpy.iloc[i], 2)  # 1엔당 원
fx("원/유로", lambda i: krw.iloc[i] * eur.iloc[i], 2)
fx("엔/달러", lambda i: jpy.iloc[i], 2)
fx("유로/달러", lambda i: 1 / eur.iloc[i], 2)
fx("달러인덱스", lambda i: dxy.iloc[i], 2)
for name, sym, dec in (("WTI ($/배럴)", "CL=F", 1), ("금 ($/oz)", "GC=F", 1), ("비트코인 ($)", "BTC-USD", 1)):
    try:
        s = closes(sym, 5); a, b = s.iloc[-1], s.iloc[-2]
        put(name, num(a, dec), sign(a - b), num(abs(a - b), dec))
    except Exception:
        warn.append(name); put(name, "—")

# 2) FRED: 미국 금리·스프레드 (%)
def fred(series):
    u = "https://api.stlouisfed.org/fred/series/observations"
    r = requests.get(u, params=dict(series_id=series, api_key=os.environ["FRED_API_KEY"], file_type="json",
                                    sort_order="desc", limit=10), timeout=30).json()["observations"]
    v = [(o["date"], float(o["value"])) for o in r if o["value"] != "."]
    return v[0][1], v[1][1], dt.date.fromisoformat(v[0][0])

# 기대 기준일: 전일(CUT) 이전의 마지막 평일 (미국 마감일)
EXP = CUT
while EXP.weekday() >= 5:
    EXP -= dt.timedelta(days=1)

def yld(sym):
    """야후 금리지수(%)에서 마지막 2개 종가와 마지막 날짜"""
    s = yf.Ticker(sym).history(period="1mo")["Close"].dropna()
    s = s[[d <= CUT for d in s.index.date]]
    a, b = float(s.iloc[-1]), float(s.iloc[-2])
    if not (0 < a < 20): raise ValueError("yield range")
    return a, b, s.index[-1].date()

_tcache = {}
def treasury(col):
    """미 재무부 공식 일별 수익률 곡선(CSV). col 예: '10 Yr'"""
    import csv, io
    rows = []
    for y in (CUT.year, CUT.year - 1):
        if y not in _tcache:
            u = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                 f"{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
            _tcache[y] = list(csv.DictReader(io.StringIO(requests.get(u, timeout=30).text)))
        rows += _tcache[y]
        if len(rows) >= 3: break
    pts = []
    for r in rows:
        try:
            d = dt.datetime.strptime(r["Date"], "%m/%d/%Y").date()
            if d <= CUT and r[col].strip(): pts.append((d, float(r[col])))
        except Exception:
            pass
    pts.sort(reverse=True)
    return pts[0][1], pts[1][1], pts[0][0]

def stooq(sym):
    import csv, io
    t = requests.get(f"https://stooq.com/q/d/l/?s={sym}&i=d", timeout=30).text
    pts = []
    for r in csv.DictReader(io.StringIO(t)):
        try:
            d = dt.date.fromisoformat(r["Date"])
            if d <= CUT: pts.append((d, float(r["Close"])))
        except Exception:
            pass
    pts.sort(reverse=True)
    return pts[0][1], pts[1][1], pts[0][0]

def us_yield(name, tcol, sid, ysym, ssym):
    """재무부 → FRED → 야후 → Stooq 순서로 시도. 기대 기준일(EXP) 이상이면 즉시 채택"""
    best = None
    for src, fn in (("재무부", lambda: treasury(tcol)), ("FRED", lambda: fred(sid)),
                    ("야후", lambda: yld(ysym)), ("Stooq", lambda: stooq(ssym))):
        try:
            a, b, d = fn()
            print(name, src, "last:", d, a, "expected:", EXP)
        except Exception as e:
            print(name, src, "fail:", str(e)[:60]); continue
        if best is None or d > best[2]:
            best = (a, b, d, src)
        if d >= EXP:
            break
    if best is None: raise RuntimeError("모든 소스 실패")
    a, b, d, src = best
    if d < EXP: warn.append(f"{name}: 최신 아님({d:%m/%d}, {src})")
    put(name, f"{a:.2f}%", sign(a - b), f"{abs(a-b)*100:.0f}bp")

for name, tcol, sid, ysym, ssym in (("미국채 2년", "2 Yr", "DGS2", "2YY=F", "2usy.b"),
                                    ("미국채 10년", "10 Yr", "DGS10", "^TNX", "10usy.b"),
                                    ("미국채 30년", "30 Yr", "DGS30", "^TYX", "30usy.b")):
    try:
        us_yield(name, tcol, sid, ysym, ssym)
    except Exception as e:
        warn.append(f"{name}: {str(e)[:40]}"); put(name, "—")

for name, sid in (("미 회사채 스프레드", "BAMLC0A0CM"), ("미 하이일드 스프레드", "BAMLH0A0HYM2")):
    try:
        a, b, ld = fred(sid)
        print(name, "FRED last:", ld, a, "expected:", EXP)
        if ld < EXP: warn.append(f"{name}: 최신 아님({ld:%m/%d})")
        put(name, f"{a:.2f}%", sign(a - b), f"{abs(a-b)*100:.0f}bp")
    except Exception as e:
        warn.append(f"{name}: {str(e)[:40]}"); put(name, "—")

# 3) 한국은행 ECOS: 시장금리(일별). 통계코드/항목코드는 ECOS 개발자 페이지에서 확인할 것
def ecos(item):
    k = os.environ["ECOS_API_KEY"]; s = (today - dt.timedelta(days=14)).strftime("%Y%m%d")
    u = f"https://ecos.bok.or.kr/api/StatisticSearch/{k}/json/kr/1/20/817Y002/D/{s}/{CUT:%Y%m%d}/{item}"
    rows = requests.get(u, timeout=30).json()["StatisticSearch"]["row"]
    v = [float(r["DATA_VALUE"]) for r in rows]
    return v[-1], v[-2]
for name, item in (("국고채 3년", "010200000"), ("국고채 10년", "010210000"), ("회사채 AA- 3년", "010310000")):
    try:
        a, b = ecos(item); put(name, f"{a:.2f}%", sign(a - b), f"{abs(a-b)*100:.0f}bp")
    except Exception as e:
        warn.append(f"{name}: {str(e)[:40]}"); put(name, "—")

# 4) 뉴스·시황: Claude + 웹검색
first_of_week = today.weekday() == 0
first_of_month = today.day <= 3 and today.weekday() < 5
scope = "지난달 전체" if first_of_month else "지난주 전체" if first_of_week else "전날"
prompt = f"""오늘은 {today} (KST). 한국·미국 시장 {scope}의 뉴스를 웹 검색으로 조사해 JSON만 출력해.
조건: 국내(kr) 5개 이상, 해외(gl) 5개 이상, 중요한 순서. 해외는 미국 중심이되 프랑스 국채 금리 급등 같은 유럽·글로벌 대형 이슈는 반드시 포함.
각 항목: {{"h":"수치가 들어간 한 줄 헤드라인","l":[["매체명","URL"],["매체명","URL"]]}} (링크는 검색으로 확인한 실제 URL만).
summary: 아래 지표와 뉴스를 종합한 시황 정리 문단 3개(A4 3줄 분량). {scope}가 주/월이면 그 기간 정리.
형식: {{"kr":[...],"gl":[...],"summary":["...","...","..."]}}
참고 지표: {json.dumps(D["groups"], ensure_ascii=False)}"""
try:
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("SKIP")  # 키가 없으면 뉴스는 건너뜀 (data/news.json 을 직접 관리)
    cl = Anthropic()
    msg = cl.messages.create(model=os.getenv("MODEL", "claude-sonnet-5-5"), max_tokens=6000,
                             tools=[{"type": "web_search_20250305", "name": "web_search", "max_uses": 10}],
                             messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in msg.content if b.type == "text")
    j = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    D["news"] = {"kr": j["kr"], "gl": j["gl"]}; D["summary"] = j["summary"]
    D["title"] = f"{today:%m/%d} 기준 {scope} 시황 정리"
except Exception as e:
    if str(e) != "SKIP":
        warn.append("뉴스·시황: " + str(e)[:80])

D["asOf"] = today.isoformat(); D["warnings"] = warn
json.dump(D, open(P, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done; warnings:", warn)

import os, sys, json, datetime, urllib.parse, subprocess
from email.utils import parsedate_to_datetime
import requests, feedparser, yfinance as yf

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pillow"])
    from PIL import Image, ImageDraw, ImageFont

TOKEN = os.environ.get('TELEGRAM_TOKEN', '').strip()
CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '').strip()
GITHUB_REPO = os.environ.get('GITHUB_REPOSITORY', '').strip().lower()
EVENT_NAME = os.environ.get('GITHUB_EVENT_NAME', '').strip()
DART_API_KEY = os.environ.get('DART_API_KEY', '').strip()

QUIET_NIGHT_MODE = True

CACHE_BUST = datetime.datetime.now().strftime("%m%d%H%M")
DASHBOARD_URL = f"https://{GITHUB_REPO.split('/')[0]}.github.io/{GITHUB_REPO.split('/')[1]}/?v={CACHE_BUST}" if '/' in GITHUB_REPO else f"https://nojae36.github.io/stock-briefing/?v={CACHE_BUST}"

# [V10.4b 기본 포트폴리오] 7종목(8계좌) + 현금 319만 원 + 래리 윌리엄스 · CFTC COT 엔진
PORTFOLIO = {
    "RAM": {"name": "RAM (DRAM 2X)", "symbol": "RAM", "avg_usd": 9.6499, "qty": 6518, "fallback_usd": 4.29},
    "VRT": {"name": "버티브홀딩스", "symbol": "VRT", "avg_usd": 212.9760, "qty": 25, "fallback_usd": 181.71},
    "CRDO": {"name": "크레도(CRDO)", "symbol": "CRDO", "avg_usd": 97.9000, "qty": 30, "fallback_usd": 93.31},
    "KODEX_LEV": {"name": "코스닥150레버리지", "tickers": ["233740.KS"], "code6": "233740", "avg_krw": 5681, "qty": 4150, "fallback_krw": 4565},
    "OKINS": {"name": "오킨스전자", "tickers": ["080580.KQ", "080580.KS"], "code6": "080580", "avg_krw": 13424, "qty": 356, "fallback_krw": 13500, "peak_krw": 13500},
    "YG1": {"name": "와이지-원", "tickers": ["019210.KQ", "019210.KS"], "code6": "019210", "avg_krw": 12909, "qty": 656, "fallback_krw": 9730},
    "ORUM1": {"name": "오름테라퓨틱(계좌1)", "tickers": ["475830.KQ", "475830.KS"], "code6": "475830", "avg_krw": 96653, "qty": 256, "fallback_krw": 15730},
    "ORUM2": {"name": "오름테라퓨틱(계좌2)", "tickers": ["475830.KQ", "475830.KS"], "code6": "475830", "avg_krw": 107117, "qty": 1097, "fallback_krw": 15730},
    "CASH": {"name": "가용 현금", "eval_krw": 3194812}
}

DEFAULT_REALIZED_TRADES = [
    {"id": "INIT_20261221_ABCLON", "date": "2026-12-21", "market": "KR", "name": "앱클론", "qty": 256, "buyAvg": 52744, "sellPrice": 27350, "currency": "KRW", "proceedsKrw": 7001600, "pnlKrw": -6500864, "retPct": -48.15, "note": "전량 청산"},
    {"id": "INIT_2026_US_KAKAO", "date": "2026-11-18", "market": "US", "name": "카카오 해외주식(누적)", "qty": 0, "buyAvg": 0, "sellPrice": 0, "currency": "KRW", "proceedsKrw": 0, "pnlKrw": 660510, "retPct": None, "note": "계좌 조회 확정"},
    {"id": "INIT_2026_US_MIRAE", "date": "2026-11-18", "market": "US", "name": "미래에셋 해외주식(누적)", "qty": 0, "buyAvg": 0, "sellPrice": 0, "currency": "KRW", "proceedsKrw": 0, "pnlKrw": -430535, "retPct": None, "note": "CETX 포함 확정"}
]

SEMI_PEERS = [
    {"symbol": "NVDA", "name": "엔비디아", "is_kr": False, "fallback": 160.0},
    {"symbol": "MU", "name": "마이크론", "is_kr": False, "fallback": 730.0},
    {"symbol": "005930.KS", "name": "삼성전자", "is_kr": True, "fallback": 190000},
    {"symbol": "000660.KS", "name": "SK하이닉스", "is_kr": True, "fallback": 1100000}
]

KEY_EVENTS = [
    {"date": "2026-12-28", "cat": "절세", "title": "2026 해외주식 비과세(잔여 227만) 마감 권장일"},
    {"date": "2027-01-08", "cat": "DRAM", "title": "삼성전자 2026 4Q 잠정실적 발표"},
    {"date": "2027-01-11", "cat": "바이오", "title": "2027 JP모건 헬스케어 컨퍼런스 (오름테라퓨틱)"},
    {"date": "2027-01-22", "cat": "DRAM", "title": "SK하이닉스 2026 4Q 실적발표"}
]

SEASONAL_MAP = {
    1: {"badge": "🟢 1월 효과 순풍", "tone": "POS", "short": "순풍", "desc": "신년 기관 자금 유입 · 중소형/성장주 탄력 우호"},
    2: {"badge": "🟡 2월 변동성 주의", "tone": "NEU", "short": "중립", "desc": "1월 급등 후 단기 숨고르기 · 추격 매수 자제"},
    3: {"badge": "🟡 3월 분기말 리밸런싱", "tone": "NEU", "short": "중립", "desc": "분기말 수급 교체 · 웁스(Oops!) 역추세 타점 유효"},
    4: {"badge": "🟢 4월 실적 시즌 순풍", "tone": "POS", "short": "순풍", "desc": "1Q 어닝 시즌 강세 경향 · 돌파 매매 우호"},
    5: {"badge": "🟠 5월 경계 구간", "tone": "WARN", "short": "경계", "desc": "상반기 차익실현 압력 · 수익 종목 스탑 상향"},
    6: {"badge": "🟡 6월 반기말 탐색", "tone": "NEU", "short": "중립", "desc": "반기 리밸런싱 · 과매도 구간 분할 대응"},
    7: {"badge": "🟢 7월 서머랠리 구간", "tone": "POS", "short": "순풍", "desc": "2Q 실적 기대감 · 반도체·AI 주도주 탄력 점검"},
    8: {"badge": "🔴 8월 변동성 경계", "tone": "NEG", "short": "약세", "desc": "거래량 둔화·변동성 확대 · 현금 비중 유지 필수"},
    9: {"badge": "🔴 9월 계절적 약세", "tone": "NEG", "short": "약세", "desc": "연중 최대 약세 월 · 물타기 엄금 및 방어 우선"},
    10: {"badge": "🟡 10월 바닥 다지기", "tone": "NEU", "short": "전환", "desc": "하반기 변곡점 형성 · 4중 검증 진바닥 선별"},
    11: {"badge": "🟢 11월 연말 랠리 시작", "tone": "POS", "short": "순풍", "desc": "연중 최강 계절성 구간 진입 · 추세 보유 유리"},
    12: {"badge": "🟢 12월 산타랠리 순풍", "tone": "POS", "short": "순풍", "desc": "연말 배당·윈도드레싱 순풍 · 28일 전 절세 마감"}
}

def get_default_cot_info():
    return {
        "ok": False,
        "reportDate": "대기",
        "cotIndex26w": 50.0,
        "commNet": 0,
        "commLong": 0,
        "commShort": 0,
        "commWowDelta": 0,
        "nonCommNet": 0,
        "openInterest": 0,
        "weeksCount": 0,
        "zone": "NEU",
        "badge": "⚪ COT 조회 대기",
        "shortBadge": "COT 대기",
        "actionGuide": "CFTC 주간 보고서 수신 대기 중"
    }

def fetch_nasdaq_cot(worker_url=""):
    # 1순위: Cloudflare Worker의 6시간 캐시(?mode=cot) 재사용
    if worker_url:
        try:
            r = requests.get(f"{worker_url}?mode=cot&t={CACHE_BUST}", timeout=7)
            if r.status_code == 200:
                d = r.json()
                if isinstance(d, dict) and d.get("ok"):
                    return d
        except Exception:
            pass

    # 2순위: CFTC 공식 무료 Open API 직접 조회
    urls = [
        "https://publicreporting.cftc.gov/resource/6dca-aqww.json?$where=cftc_contract_market_code='209742'&$order=report_date_as_yyyy_mm_dd%20DESC&$limit=26",
        "https://publicreporting.cftc.gov/resource/6dca-aqww.json?$where=upper(market_and_exchange_names)%20like%20'%25NASDAQ%20MINI%25'&$order=report_date_as_yyyy_mm_dd%20DESC&$limit=26"
    ]
    for api_url in urls:
        try:
            resp = requests.get(api_url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}, timeout=8)
            if resp.status_code != 200:
                continue
            rows = resp.json()
            if not isinstance(rows, list) or len(rows) < 2:
                continue

            parsed = []
            for row in rows:
                c_long = int(float(row.get("comm_positions_long_all") or 0))
                c_short = int(float(row.get("comm_positions_short_all") or 0))
                nc_long = int(float(row.get("noncomm_positions_long_all") or 0))
                nc_short = int(float(row.get("noncomm_positions_short_all") or 0))
                oi = int(float(row.get("open_interest_all") or 0))
                r_date = str(row.get("report_date_as_yyyy_mm_dd") or "")[:10]
                if r_date and (c_long > 0 or c_short > 0):
                    parsed.append({
                        "date": r_date, "commLong": c_long, "commShort": c_short,
                        "commNet": c_long - c_short, "nonCommNet": nc_long - nc_short, "openInterest": oi
                    })
            if len(parsed) < 2:
                continue

            latest, prev = parsed[0], parsed[1]
            nets = [x["commNet"] for x in parsed]
            min_n, max_n = min(nets), max(nets)
            cot_idx = round(((latest["commNet"] - min_n) / (max_n - min_n)) * 100.0, 1) if max_n > min_n else 50.0
            wow = latest["commNet"] - prev["commNet"]

            zone = "NEU"
            badge = f"🟡 중립 ({cot_idx:.0f}%)"
            short_badge = f"COT {cot_idx:.0f}% 중립"
            guide = "실수요·기관 균형 구간 — 개별 종목 돌파·수급 타점 우선"
            if cot_idx >= 80.0:
                zone = "BULL"
                badge = f"🟢 바닥 매집 ({cot_idx:.0f}%)"
                short_badge = f"COT {cot_idx:.0f}% 매집"
                guide = "Commercials 강력 매집 — 반도체·AI 보유 및 분할 진입 우호"
            elif cot_idx <= 20.0:
                zone = "BEAR"
                badge = f"🔴 고점 분산 ({cot_idx:.0f}%)"
                short_badge = f"COT {cot_idx:.0f}% 분산"
                guide = "Commercials 매도 우위 — 현금 버퍼(15%) 확대 및 트레일링 스탑 타이트화"

            return {
                "ok": True,
                "reportDate": latest["date"],
                "cotIndex26w": cot_idx,
                "commNet": latest["commNet"],
                "commLong": latest["commLong"],
                "commShort": latest["commShort"],
                "commWowDelta": wow,
                "nonCommNet": latest["nonCommNet"],
                "openInterest": latest["openInterest"],
                "weeksCount": len(parsed),
                "zone": zone,
                "badge": badge,
                "shortBadge": short_badge,
                "actionGuide": guide
            }
        except Exception:
            continue
    return get_default_cot_info()

def get_larry_cycle_info(now_kst):
    year, month, day = now_kst.year, now_kst.month, now_kst.day
    last_digit = year % 10
    if year == 2026 and month >= 11:
        decennial_tag = "⚠️ 2027 '7의 해' 진입 직전"
        decennial_note = "연말 랠리 활용 후 현금 버퍼(10–15%) 단계적 확충 구간"
    elif last_digit == 7:
        decennial_tag = "🔥 끝자리 '7'의 해 (변동성·변곡)"
        decennial_note = "상반기 강세 흐름 속 하반기 변동성 경계 · 트레일링 스탑 필수"
    else:
        decennial_tag = f"📆 10년 사이클 '{last_digit}'년차"
        decennial_note = "추세 추종 및 현금 비중 균형 유지"

    mod4 = year % 4
    if mod4 == 2:
        pres_tag = "4년 사이클 2년차(중간선거 후 강세 전환)"
    elif mod4 == 3:
        pres_tag = "4년 사이클 3년차(대선 전년도 · 역사적 강세)"
    elif mod4 == 0:
        pres_tag = "4년 사이클 4년차(대선 연도)"
    else:
        pres_tag = "4년 사이클 1년차(대선 직후 조정 경계)"

    s_obj = SEASONAL_MAP.get(month, SEASONAL_MAP[12])
    return {
        "year": year, "month": month, "day": day,
        "decennialTag": decennial_tag, "decennialNote": decennial_note, "presTag": pres_tag,
        "seasonBadge": s_obj["badge"], "seasonTone": s_obj["tone"], "seasonDesc": s_obj["desc"],
        "shortLine": f"{decennial_tag} · {s_obj['badge']}"
    }

def build_seasonal_grid_html(curr_month):
    tone_cls = {"POS": "sn-pos", "NEU": "sn-neu", "WARN": "sn-warn", "NEG": "sn-neg"}
    cells = []
    for m in range(1, 13):
        info = SEASONAL_MAP[m]
        active = " sn-now" if m == curr_month else ""
        cells.append(f'<div class="sn-cell {tone_cls[info["tone"]]}{active}"><b>{m}월</b><br><span>{info["short"]}</span></div>')
    return "".join(cells)

def detect_cloudflare_worker_url():
    if not TOKEN:
        return ""
    try:
        r = requests.get(f"https://api.telegram.org/bot{TOKEN}/getWebhookInfo", timeout=6).json()
        w_url = r.get("result", {}).get("url", "").strip()
        if w_url.startswith("https://"):
            return w_url.split("?")[0]
    except Exception:
        pass
    return ""

def sync_state_from_worker(worker_url):
    default_state = {
        "version": "10.4",
        "cashKrw": 3194812,
        "swingVaultKrw": 0,
        "tax": {"kakaoGainKrw": 660510, "miraeGainKrw": -430535, "additionalGainKrw": 0},
        "sniperTargets": {"okinsTargetKrw": 15000, "okinsTrailPct": -5.0, "ygSellKrw": 10150, "kqTrimKrw": 5100, "ramReboundUsd": 5.50},
        "realizedTrades": DEFAULT_REALIZED_TRADES,
        "history": [
            "12/23: V10.4b CFTC 나스닥100 Commercials COT API 연동",
            "12/23: V10.4a 래리 윌리엄스 엔진(%R·돌파·웁스·A/D·사이징·사이클) 적용"
        ]
    }
    if not worker_url:
        return default_state
    try:
        resp = requests.get(f"{worker_url}?mode=state&t={CACHE_BUST}", timeout=8)
        if resp.status_code == 200:
            st = resp.json()
            if st.get("version") == "10.4" and "core" in st:
                for k, v in st["core"].items():
                    if k in PORTFOLIO:
                        PORTFOLIO[k]["qty"] = int(v.get("qty", PORTFOLIO[k]["qty"]))
                        if "avgUsd" in v:
                            PORTFOLIO[k]["avg_usd"] = float(v["avgUsd"])
                        if "avgKrw" in v:
                            PORTFOLIO[k]["avg_krw"] = float(v["avgKrw"])
                        if "peakKrw" in v:
                            PORTFOLIO[k]["peak_krw"] = float(v["peakKrw"])
                if not isinstance(st.get("realizedTrades"), list):
                    st["realizedTrades"] = DEFAULT_REALIZED_TRADES
                return st
    except Exception:
        pass
    return default_state

def calc_realized_stats(trades):
    kr_pnl, us_pnl, prof, loss, wins, losses = 0, 0, 0, 0, 0, 0
    for tr in (trades or []):
        pnl = int(round(float(tr.get("pnlKrw", 0))))
        if tr.get("market") == "US":
            us_pnl += pnl
        else:
            kr_pnl += pnl
        if pnl > 0:
            prof += pnl
            wins += 1
        elif pnl < 0:
            loss += pnl
            losses += 1
    net_pnl = prof + loss
    tot_cnt = wins + losses
    win_rate = int(round((wins / tot_cnt) * 100)) if tot_cnt > 0 else 0
    avg_win = int(round(prof / wins)) if wins > 0 else 0
    avg_loss = int(round(abs(loss) / losses)) if losses > 0 else 0
    payoff_ratio = round(avg_win / avg_loss, 2) if avg_loss > 0 else (9.99 if wins > 0 else 0.0)
    return {
        "kr_pnl": kr_pnl, "us_pnl": us_pnl, "prof": prof, "loss": loss,
        "net_pnl": net_pnl, "wins": wins, "losses": losses, "win_rate": win_rate,
        "avg_win": avg_win, "avg_loss": avg_loss, "payoff_ratio": payoff_ratio
    }

def render_realized_rows_html(trades):
    if not trades:
        return '<div class="sub">기록된 매도 확정 내역이 없습니다.</div>'
    rows = []
    for tr in trades[:15]:
        pnl = int(round(float(tr.get("pnlKrw", 0))))
        p_cls = "pos" if pnl >= 0 else "neg"
        mkt = "🇺🇸해외" if tr.get("market") == "US" else "🇰🇷국내"
        qty = int(tr.get("qty", 0))
        if qty > 0:
            if tr.get("currency") == "USD":
                detail = f"{qty:,}주 · ${float(tr.get('buyAvg', 0)):.2f} ➔ ${float(tr.get('sellPrice', 0)):.2f}"
            else:
                detail = f"{qty:,}주 · ₩{int(round(float(tr.get('buyAvg', 0)))):,} ➔ ₩{int(round(float(tr.get('sellPrice', 0)))):,}"
        else:
            detail = tr.get("note", "확정 기록")
        ret_val = tr.get("retPct")
        ret_str = f" ({float(ret_val):+.1f}%)" if ret_val is not None else ""
        rows.append(
            f'<div class="row">'
            f'<span><span class="badge" style="margin-left:0;margin-right:4px;">{mkt}</span><b>{tr.get("name", "")}</b> <span class="sub">{str(tr.get("date", ""))[2:]}</span><br><span class="sub">{detail}</span></span>'
            f'<span class="{p_cls}" style="text-align:right;">{pnl:+,}원<br><span class="sub" style="color:inherit;">{pnl//10000:+,}만{ret_str}</span></span>'
            f'</div>'
        )
    return "".join(rows)

def parse_kor_quant(v):
    if isinstance(v, (int, float)):
        return int(v)
    if not v:
        return 0
    try:
        return int(str(v).replace(",", "").replace("+", "").strip())
    except Exception:
        return 0

def fmt_quant_kor(q):
    abs_val = abs(q)
    sign = "+" if q > 0 else ("-" if q < 0 else "")
    return f"{sign}{abs_val / 10000:.1f}만주" if abs_val >= 10000 else f"{sign}{abs_val:,}주"

def fmt_p_val(val, is_us):
    return f"${val:.2f}" if is_us else f"₩{int(round(val)):,}"

def fmt_signed_int(val):
    n = int(round(val or 0))
    return f"{n:+,}"

def fetch_kr_investor_trend(code6):
    default_res = {"frgn": 0, "orgn": 0, "indv": 0, "smart_net": 0, "is_smart_inflow": False, "streak3d": False, "streak_type": "", "summary_text": "수급 집계 대기", "badge_text": "⚪ 수급대기"}
    try:
        resp = requests.get(f"https://m.stock.naver.com/api/stock/{code6}/trend", headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)"}, timeout=6)
        if resp.status_code != 200:
            return default_res
        data = resp.json()
        lst = data if isinstance(data, list) else (data.get("datas") or data.get("result") or [])
        if not lst:
            return default_res

        d0 = lst[0] or {}
        frgn0 = parse_kor_quant(d0.get("foreignerPureBuyQuant"))
        orgn0 = parse_kor_quant(d0.get("organPureBuyQuant"))
        indv0 = parse_kor_quant(d0.get("individualPureBuyQuant"))
        smart_net = frgn0 + orgn0
        is_twin_buy = (frgn0 > 0 and orgn0 > 0)
        is_smart_inflow = (smart_net > 0 or frgn0 > 0 or orgn0 > 0)

        streak3d, streak_type = False, ""
        if len(lst) >= 3:
            f1, f2 = parse_kor_quant(lst[1].get("foreignerPureBuyQuant")), parse_kor_quant(lst[2].get("foreignerPureBuyQuant"))
            o1, o2 = parse_kor_quant(lst[1].get("organPureBuyQuant")), parse_kor_quant(lst[2].get("organPureBuyQuant"))
            if frgn0 > 0 and f1 > 0 and f2 > 0 and orgn0 > 0 and o1 > 0 and o2 > 0:
                streak3d, streak_type = True, "🔥외인·기관 3일 쌍끌이!"
            elif frgn0 > 0 and f1 > 0 and f2 > 0:
                streak3d, streak_type = True, "🔥외국인 3일연속 매집!"
            elif orgn0 > 0 and o1 > 0 and o2 > 0:
                streak3d, streak_type = True, "🔥기관 3일연속 매집!"
            elif smart_net > 0 and (f1 + o1) > 0 and (f2 + o2) > 0:
                streak3d, streak_type = True, "✅메이저 3일연속 순매수"

        badge_text = "⚪ 개인주도(메이저매도)"
        if streak3d:
            badge_text = streak_type
        elif is_twin_buy:
            badge_text = "🟢 외인·기관 양매수"
        elif frgn0 > 0 and smart_net > 0:
            badge_text = "🟢 외국인 순매수 주도"
        elif orgn0 > 0 and smart_net > 0:
            badge_text = "🟢 기관 순매수 주도"
        elif frgn0 > 0 or orgn0 > 0:
            badge_text = "🟡 외인·기관 공방"

        return {
            "frgn": frgn0, "orgn": orgn0, "indv": indv0, "smart_net": smart_net,
            "is_smart_inflow": is_smart_inflow, "streak3d": streak3d, "streak_type": streak_type,
            "summary_text": f"외인 {fmt_quant_kor(frgn0)} · 기관 {fmt_quant_kor(orgn0)} · 개인 {fmt_quant_kor(indv0)}",
            "badge_text": badge_text
        }
    except Exception:
        return default_res

def calc_leverage_decay(lev_ret_10d, base_ret_10d, base_name):
    expected_2x = base_ret_10d * 2.0
    decay_gap = lev_ret_10d - expected_2x
    status = "🟢 정상 추적"
    if decay_gap <= -2.0:
        status = "⚠️ 음의복리 잠식주의"
    elif decay_gap >= 1.0:
        status = "🔥 양의복리 탄력"
    return {"decayGap": decay_gap, "status": status, "summary": f"10일: ETF {lev_ret_10d:+.1f}% vs {base_name}×2 ({expected_2x:+.1f}%) ➔ 괴리 {decay_gap:+.2f}%p [{status}]"}

def classify_bio_catalyst(title):
    pos_words = ["기술이전", "기술수출", "라이선스", "단일판매", "공급계약", "마일스톤", "임상승인", "승인", "완전관해", "초록", "ASH", "JP모건", "특허", "학회", "병용", "FDA", "식약처", "데이터", "유효성", "희귀의약품", "패스트트랙", "계약체결"]
    neg_words = ["유상증자", "전환사채", "신주인수권", "임상중단", "임상보류", "보류", "기재정정", "계약해지", "해지", "반려", "부작용", "독성", "사망", "불성실공시"]
    for w in neg_words:
        if w in title:
            return {"badge_cls": "bio-neg", "badge_txt": "🔴 악재/희석주의", "action": "추매 금지 · 공시 세부조건 확인 필수"}
    for w in pos_words:
        if w in title:
            return {"badge_cls": "bio-pos", "badge_txt": "🟢 호재/모멘텀", "action": "거래량 동반 시 분할 대응 검토"}
    return {"badge_cls": "bio-neu", "badge_txt": "🟡 일반공시/동향", "action": "단순 참고 · 기존 보유 비중 유지"}

def fetch_clinical_trials_gov():
    url = "https://clinicaltrials.gov/api/v2/studies?query.term=ORM-5029+OR+ORM-6151+OR+BMS-986497+OR+%22Orum+Therapeutics%22&pageSize=5&sort=LastUpdatePostDate:desc"
    results = []
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8)
        if resp.status_code == 200:
            for st in resp.json().get("studies", []):
                p = st.get("protocolSection", {})
                id_mod, st_mod, sp_mod = p.get("identificationModule", {}), p.get("statusModule", {}), p.get("sponsorCollaboratorsModule", {})
                nct_id = id_mod.get("nctId", "NCT")
                raw_title = id_mod.get("briefTitle", "Clinical Study")
                title = ((raw_title[:52] + "...") if len(raw_title) > 52 else raw_title).replace("&", "&").replace("<", "<").replace(">", ">")
                status = st_mod.get("overallStatus", "UNKNOWN")
                last_update = st_mod.get("lastUpdatePostDateStruct", {}).get("date", "확인중")
                full_txt = f"{raw_title} {sp_mod.get('leadSponsor', {}).get('name', '')}".upper()
                drug_tag = "오름테라퓨틱 임상"
                if "ORM-6151" in full_txt or "986497" in full_txt:
                    drug_tag = "오름/BMS ORM-6151"
                elif "ORM-5029" in full_txt:
                    drug_tag = "오름 ORM-5029"
                st_cls, st_icon = ("bio-pos", "🟢") if status in ("RECRUITING", "COMPLETED") else (("bio-neg", "🔴") if status in ("SUSPENDED", "TERMINATED", "WITHDRAWN") else ("bio-neu", "🟡"))
                results.append({"nct_id": nct_id, "drug_tag": drug_tag, "title": title, "status": status, "st_cls": st_cls, "st_icon": st_icon, "last_update": last_update, "link": f"https://clinicaltrials.gov/study/{nct_id}"})
    except Exception:
        pass
    return results

def fetch_bio_disclosures():
    items = []
    if DART_API_KEY and len(DART_API_KEY) > 10:
        try:
            r = requests.get(f"https://opendart.fss.or.kr/api/list.json?crtfc_key={DART_API_KEY}&page_count=10", timeout=6)
            if r.status_code == 200:
                for row in r.json().get("list", []):
                    corp = row.get("corp_name", "")
                    if "오름테라퓨틱" in corp:
                        rep_nm = row.get("report_nm", "")
                        items.append({"corp": corp, "title": f"[DART공시] {rep_nm}", "time": row.get("rcept_dt", ""), "link": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={row.get('rcept_no', '')}", **classify_bio_catalyst(rep_nm)})
        except Exception:
            pass

    now_kst = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    q = "오름테라퓨틱 (공시 OR 임상 OR 기술이전 OR 초록 OR ASH OR JP모건 OR ORM OR 유상증자 OR 전환사채)"
    try:
        resp = requests.get(f"https://news.google.com/rss/search?q={urllib.parse.quote(q)}&hl=ko&gl=KR&ceid=KR:ko", headers={"User-Agent": "Mozilla/5.0"}, timeout=6)
        for entry in feedparser.parse(resp.content).entries:
            if not hasattr(entry, 'published'):
                continue
            pub_kst = parsedate_to_datetime(entry.published).astimezone(datetime.timezone(datetime.timedelta(hours=9)))
            if (now_kst - pub_kst).total_seconds() / 3600 > 168:
                continue
            clean_t = (entry.title.rsplit(' - ', 1)[0] if ' - ' in entry.title else entry.title).replace('&', '&').replace('<', '<').replace('>', '>')
            items.append({"corp": "오름테라퓨틱", "title": clean_t, "time": pub_kst.strftime("%m/%d %H:%M"), "link": entry.link, **classify_bio_catalyst(clean_t)})
            if len(items) >= 4:
                break
    except Exception:
        pass
    return items[:4]

def ensure_korean_fonts():
    reg_path, bold_path = "NanumGothic-Regular.ttf", "NanumGothic-Bold.ttf"
    for path, url in [(reg_path, "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/nanumgothic/NanumGothic-Regular.ttf"), (bold_path, "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/nanumgothic/NanumGothic-Bold.ttf")]:
        try:
            if not os.path.exists(path):
                r = requests.get(url, timeout=10)
                if r.status_code == 200:
                    with open(path, "wb") as f:
                        f.write(r.content)
        except Exception:
            pass
    return reg_path, bold_path

def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

def make_score_blocks(score, rsi, will_r=-50.0):
    return "🟥🟥🟥🟥" if (rsi > 72 or will_r >= -10) else ("🟩" * score + "⬜" * (4 - score))

def make_sparkline_svg(prices, color="#38bdf8"):
    if not prices or len(prices) < 2:
        return ""
    mn, mx = min(prices), max(prices)
    rng = (mx - mn) if mx > mn else 1.0
    w, h = 84, 26
    pts = [f"{(i / (len(prices) - 1)) * (w - 8) + 4:.1f},{h - 4 - ((p - mn) / rng) * (h - 8):.1f}" for i, p in enumerate(prices)]
    lx, ly = pts[-1].split(",")
    return f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="overflow:visible;"><polyline fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="{" ".join(pts)}"/><circle cx="{lx}" cy="{ly}" r="3" fill="{color}"/></svg>'

def fetch_peer_with_cmf(sym, name, is_kr, fallback):
    curr, pct, ret10d, cmf20 = float(fallback), 0.0, 0.0, 0.0
    try:
        t = yf.Ticker(sym)
        hist = t.history(period="1mo", timeout=8)
        if not hist.empty:
            df = hist.dropna(subset=['Close']).copy()
            reg_curr = float(df['Close'].iloc[-1])
            prev = float(df['Close'].iloc[-2]) if len(df) >= 2 else reg_curr
            curr = reg_curr
            if not is_kr:
                try:
                    intra = t.history(period="2d", interval="5m", prepost=True, timeout=6)
                    if not intra.empty:
                        ic = intra.dropna(subset=['Close'])
                        if not ic.empty:
                            curr = float(ic['Close'].iloc[-1])
                            if ic.index[-1].date() > df.index[-1].date():
                                prev = reg_curr
                            df.iloc[-1, df.columns.get_loc('Close')] = curr
                except Exception:
                    pass
            pct = ((curr - prev) / prev) * 100.0 if prev > 0 else 0.0
            ret10d = ((curr - float(df['Close'].iloc[-11])) / float(df['Close'].iloc[-11])) * 100.0 if len(df) >= 11 else pct
            mfv_sum, vol_sum = 0.0, 0.0
            for _, row in df.tail(20).iterrows():
                hi, lo, cl, vl = float(row.get('High', row['Close'])), float(row.get('Low', row['Close'])), float(row['Close']), float(row.get('Volume', 0.0))
                hl = hi - lo
                mfv_sum += ((((cl - lo) - (hi - cl)) / hl) if hl > 0 else 0.0) * vl
                vol_sum += vl
            cmf20 = (mfv_sum / vol_sum) if vol_sum > 0 else 0.0
    except Exception:
        pass
    return {"name": name, "symbol": sym.split(".")[0], "price": curr, "price_str": (f"₩{curr:,.0f}" if is_kr else f"${curr:,.2f}"), "pct": pct, "ret10d": ret10d, "cmf20": cmf20}

def get_quad_verified_metrics(tickers, rsi_cut=35.0, disp_cut=-9.0, extra_supply=None):
    if isinstance(tickers, str):
        tickers = [tickers]
    for sym in tickers:
        try:
            t = yf.Ticker(sym)
            hist = t.history(period="6mo", timeout=10)
            if hist.empty:
                continue
            df = hist.dropna(subset=['Close']).copy()
            if len(df) < 5:
                continue

            reg_curr = float(df['Close'].iloc[-1])
            reg_prev = float(df['Close'].iloc[-2]) if len(df) >= 2 else reg_curr
            curr, prev, session_tag = reg_curr, reg_prev, "☀️본장"

            closes_l = [float(x) for x in df['Close'].values]
            opens_l = [float(x) if x == x else closes_l[i] for i, x in enumerate(df['Open'].values)] if 'Open' in df else list(closes_l)
            highs_l = [float(x) if x == x else closes_l[i] for i, x in enumerate(df['High'].values)] if 'High' in df else list(closes_l)
            lows_l = [float(x) if x == x else closes_l[i] for i, x in enumerate(df['Low'].values)] if 'Low' in df else list(closes_l)
            vols_l = [float(x) if x == x else 0.0 for x in df['Volume'].values] if 'Volume' in df else [0.0] * len(closes_l)

            if not sym.endswith(('.KS', '.KQ')) and sym != 'KRW=X':
                try:
                    intra = t.history(period="2d", interval="5m", prepost=True, timeout=8)
                    if not intra.empty:
                        ic = intra.dropna(subset=['Close'])
                        if not ic.empty:
                            curr = float(ic['Close'].iloc[-1])
                            last_ts = ic.index[-1]
                            hm = last_ts.hour * 60 + last_ts.minute
                            session_tag = "🌅프리장" if (240 <= hm < 570) else ("☀️본장" if (570 <= hm < 960) else "🌙애프터")
                            if last_ts.date() > df.index[-1].date():
                                prev = reg_curr
                            closes_l[-1] = curr
                            if curr > highs_l[-1]:
                                highs_l[-1] = curr
                            if curr < lows_l[-1]:
                                lows_l[-1] = curr
                            df.iloc[-1, df.columns.get_loc('Close')] = curr
                except Exception:
                    pass

            n = len(closes_l)
            closes = df['Close']
            spark_prices = closes_l[-20:]
            pct = ((curr - prev) / prev) * 100.0 if prev > 0 else 0.0
            ret10d = ((curr - closes_l[-11]) / closes_l[-11]) * 100.0 if n >= 11 and closes_l[-11] > 0 else pct

            mfv_sum, vol_sum = 0.0, 0.0
            for i in range(max(0, n - 20), n):
                hl = highs_l[i] - lows_l[i]
                mfm = (((closes_l[i] - lows_l[i]) - (highs_l[i] - closes_l[i])) / hl) if hl > 0 else 0.0
                mfv_sum += mfm * vols_l[i]
                vol_sum += vols_l[i]
            self_cmf20 = (mfv_sum / vol_sum) if vol_sum > 0 else 0.0

            if len(closes) >= 15:
                delta = closes.diff()
                gain = delta.clip(lower=0).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
                loss = (-delta.clip(upper=0)).ewm(alpha=1/14, min_periods=14, adjust=False).mean()
                last_loss = float(loss.iloc[-1])
                rsi = 100.0 if last_loss == 0 else 100.0 - (100.0 / (1.0 + (float(gain.iloc[-1]) / last_loss)))
            else:
                rsi = 50.0

            wr_len = min(10, n)
            hh10 = max(highs_l[n - wr_len:n])
            ll10 = min(lows_l[n - wr_len:n])
            will_r = ((hh10 - curr) / (hh10 - ll10)) * -100.0 if hh10 > ll10 else -50.0

            ad_line = [0.0]
            for i in range(1, n):
                trh = max(highs_l[i], closes_l[i - 1])
                trl = min(lows_l[i], closes_l[i - 1])
                d_ad = 0.0
                if closes_l[i] > closes_l[i - 1]:
                    d_ad = closes_l[i] - trl
                elif closes_l[i] < closes_l[i - 1]:
                    d_ad = closes_l[i] - trh
                ad_line.append(ad_line[-1] + d_ad)
            ad_slope5 = (ad_line[-1] - ad_line[-6]) if n >= 6 else 0.0
            price_chg5 = (closes_l[-1] - closes_l[-6]) if n >= 6 else 0.0
            ad_bull_div = (price_chg5 < 0 and ad_slope5 > 0)
            ad_trend_tag = "🔥A/D강세다이버전스" if ad_bull_div else ("🟢A/D매집" if ad_slope5 > 0 else "🔴A/D분산")

            is_lev = (sym in ("RAM", "233740.KS"))
            vb_k = 0.6 if is_lev else 0.5
            today_open = opens_l[-1]
            prev_high = highs_l[-2] if n >= 2 else highs_l[-1]
            prev_low = lows_l[-2] if n >= 2 else lows_l[-1]
            prev_range = max(0.0, prev_high - prev_low)
            vb_target = today_open + (prev_range * vb_k)
            vb_triggered = (prev_range > 0 and curr >= vb_target and curr > today_open)
            oops_line = prev_low
            oops_gap_down = (n >= 2 and today_open < prev_low)
            oops_triggered = (oops_gap_down and curr > prev_low)

            atr_vals = []
            for i in range(max(1, n - 14), n):
                tr_v = max(highs_l[i] - lows_l[i], abs(highs_l[i] - closes_l[i - 1]), abs(lows_l[i] - closes_l[i - 1]))
                atr_vals.append(tr_v)
            atr14 = (sum(atr_vals) / len(atr_vals)) if atr_vals else (curr * 0.04)

            ma20 = float(closes.tail(20).mean())
            ma60 = float(closes.tail(60).mean())
            disp20 = ((curr - ma20) / ma20) * 100.0 if ma20 > 0 else 0.0
            std20 = float(closes.tail(20).std()) if len(closes) >= 20 else 0.0
            pct_b = (curr - (ma20 - 2 * std20)) / (4 * std20) if std20 > 0 else 0.5

            macd_turn = False
            if len(closes) >= 26:
                macd_line = closes.ewm(span=12, adjust=False).mean() - closes.ewm(span=26, adjust=False).mean()
                macd_hist = macd_line - macd_line.ewm(span=9, adjust=False).mean()
                macd_turn = float(macd_hist.iloc[-1]) > float(macd_hist.iloc[-2])

            v_slice = vols_l[-20:]
            avg_vol20 = (sum(v_slice) / len(v_slice)) if v_slice else 0.0
            vol_ratio = (vols_l[-1] / avg_vol20) if avg_vol20 > 0 else 1.0
            c_open, c_high, c_low = opens_l[-1], highs_l[-1], lows_l[-1]
            wick = ((min(c_open, curr) - c_low) / (c_high - c_low)) if (c_high - c_low) > 0 else 0.0
            rebound = (curr >= c_open) or (wick >= 0.35)

            c1 = (rsi < rsi_cut) or (disp20 <= disp_cut) or (will_r <= -80.0)
            c2 = (pct_b <= 0.18) or (curr >= ma60)
            c3 = macd_turn
            c4 = (vol_ratio >= 1.2 and rebound) or (rebound and rsi < (rsi_cut - 6.0))

            flow_summary = f"거래량 {vol_ratio:.1f}배"
            flow_badge = "🟢 거래량유입" if vol_ratio >= 1.2 else "⚪ 수급보통"
            streak3d, decay_info = False, None

            if extra_supply:
                if extra_supply.get("inv_trend"):
                    tr = extra_supply["inv_trend"]
                    flow_summary, flow_badge, streak3d = tr["summary_text"], tr["badge_text"], tr["streak3d"]
                    c4 = streak3d or (tr["is_smart_inflow"] and (rebound or vol_ratio >= 1.0)) or (vol_ratio >= 1.6 and rebound)
                elif extra_supply.get("mu_cmf20") is not None:
                    cmf = float(extra_supply["mu_cmf20"])
                    flow_summary = f"모체 MU 기관자금(CMF): {cmf:+.2f}"
                    flow_badge = "🟢MU기관매집" if cmf >= 0.08 else ("🟢MU자금유입" if cmf >= 0 else "🔴MU자금이탈")
                    c4 = (cmf >= 0 and rebound) or (vol_ratio >= 1.2 and rebound)
                elif extra_supply.get("use_self_cmf"):
                    flow_summary = f"기관자금(20일 CMF): {self_cmf20:+.2f}"
                    flow_badge = "🟢기관매집 강함" if self_cmf20 >= 0.08 else ("🟢자금유입 우위" if self_cmf20 >= 0 else "🔴자금이탈 주의")
                    c4 = (self_cmf20 >= 0 and rebound) or (vol_ratio >= 1.2 and rebound)
                if extra_supply.get("base_ret10d") is not None:
                    decay_info = calc_leverage_decay(ret10d, float(extra_supply["base_ret10d"]), extra_supply.get("base_name", "기초지수"))

            if ad_bull_div and rebound:
                c4 = True

            score = int(c1) + int(c2) + int(c3) + int(c4)
            blocks = make_score_blocks(score, rsi, will_r)
            alert = False
            if oops_triggered:
                sig, short_st, cash, alert = f"↩️ 웁스(Oops!) 반전 ({score}/4)", f"웁스({score}/4)", "갭하락 반전 확인 · 단기 스윙 타점", True
            elif vb_triggered and vol_ratio >= 1.1:
                sig, short_st, cash, alert = f"⚡ 변동성 돌파 ({score}/4)", f"돌파({score}/4)", "돌파 모멘텀 · /사이징 점검", True
            elif c1 and score == 4:
                sig, short_st, cash, alert = f"🔥 4중검증 진바닥 ({score}/4)", "진바닥(4/4)", "잔여 현금 /사이징 분할 검토", True
            elif streak3d and score >= 2:
                sig, short_st, cash, alert = f"🔥 3일연속 매집 ({score}/4)", f"3일매집({score}/4)", "메이저 연속매집 · 홀딩/추적", True
            elif c1 and score == 3 and (c3 or c4):
                sig, short_st, cash = f"✅ 1차 반등타점 ({score}/4)", "타점(3/4)", "반등 확인 · 현금비중 감안 신중"
            elif c1 and score <= 2:
                sig, short_st, cash = f"⚠️ 하락칼날 주의 ({score}/4)", f"칼날({score}/4)", "1973 원칙: 수급 전환 전 물타기 금지"
            elif rsi > 72 or will_r >= -10:
                sig, short_st, cash = f"🚨 단기 과열 (%R {will_r:.0f})", f"과열({score}/4)", "일부 익절 · 현금비중(10%+) 확보 권장"
            else:
                sig, short_st, cash = f"⏸ 중립·관망 ({score}/4)", f"관망({score}/4)", "현금 319만 보존 · 타점 대기"

            return {
                "curr": curr, "pct": pct, "session": session_tag, "rsi": rsi, "will_r": will_r, "disp": disp20, "pct_b": pct_b, "vol_ratio": vol_ratio, "atr14": atr14,
                "ad_slope5": ad_slope5, "ad_bull_div": ad_bull_div, "ad_trend_tag": ad_trend_tag,
                "vb_k": vb_k, "vb_target": vb_target, "vb_triggered": vb_triggered,
                "oops_line": oops_line, "oops_gap_down": oops_gap_down, "oops_triggered": oops_triggered,
                "c1": c1, "c2": c2, "c3": c3, "c4": c4, "rsi_cut": rsi_cut, "disp_cut": disp_cut, "spark": spark_prices,
                "score": score, "blocks": blocks, "sig": sig, "short_st": short_st, "cash": cash, "alert": alert,
                "flow_summary": flow_summary, "flow_badge": flow_badge, "streak3d": streak3d, "decay_info": decay_info
            }
        except Exception:
            continue
    return {
        "curr": 0.0, "pct": 0.0, "session": "대기", "rsi": 50.0, "will_r": -50.0, "disp": 0.0, "pct_b": 0.5, "vol_ratio": 1.0, "atr14": 0.0,
        "ad_slope5": 0.0, "ad_bull_div": False, "ad_trend_tag": "⚪중립",
        "vb_k": 0.5, "vb_target": 0.0, "vb_triggered": False,
        "oops_line": 0.0, "oops_gap_down": False, "oops_triggered": False,
        "c1": False, "c2": False, "c3": False, "c4": False, "rsi_cut": rsi_cut, "disp_cut": disp_cut, "spark": [],
        "score": 0, "blocks": "⬜⬜⬜⬜", "sig": "데이터 대기", "short_st": "대기", "cash": "대기", "alert": False,
        "flow_summary": "수급 대기", "flow_badge": "⚪ 수급대기", "streak3d": False, "decay_info": None
    }

def build_dday_section(now_kst):
    today = now_kst.date()
    html_badges, img_events = [], []
    for ev in KEY_EVENTS:
        diff = (datetime.date.fromisoformat(ev["date"]) - today).days
        if diff < 0:
            continue
        dday_str = "D-DAY" if diff == 0 else f"D-{diff}"
        urgent_cls = "dday-urgent" if diff <= 7 else "dday-normal"
        html_badges.append(f'<div class="dday-row"><span class="dday-tag {urgent_cls}">{dday_str}</span><span class="dday-cat">[{ev["cat"]}]</span><span class="dday-title">{ev["title"]} <span class="sub">({ev["date"][5:]})</span></span></div>')
        if len(img_events) < 2:
            img_events.append({"dday": dday_str, "urgent": diff <= 7, "title": ev["title"], "date": ev["date"][5:]})
    return "".join(html_badges), img_events

def generate_dashboard_png(out_path, now_str, krw_p, kpi, tax_info, r_stats, cycle_info, cot_info, semi_peers, stocks_info, img_events):
    reg_font_path, bold_font_path = ensure_korean_fonts()
    f_title = load_font(bold_font_path, 24)
    f_sub = load_font(reg_font_path, 15)
    f_kpi_lbl = load_font(reg_font_path, 14)
    f_kpi_val = load_font(bold_font_path, 24)
    f_kpi_sub = load_font(reg_font_path, 13)
    f_sec = load_font(bold_font_path, 18)
    f_card_b = load_font(bold_font_path, 17)
    f_card_r = load_font(reg_font_path, 13)
    f_tiny = load_font(reg_font_path, 12)
    f_pill = load_font(bold_font_path, 11)

    W = 900
    row_h, row_gap, header_end_y = 112, 8, 444
    H = header_end_y + len(stocks_info) * (row_h + row_gap) + 76

    img = Image.new("RGB", (W, H), "#070b14")
    draw = ImageDraw.Draw(img)

    draw.text((28, 20), "마스터 비주얼 관제탑 V10.4b (COT·래리윌리엄스·7종목)", font=f_title, fill="#38bdf8")
    draw.text((W - 28, 26), f"동기화: {now_str} | 환율 ₩{krw_p:,.1f}", font=f_sub, fill="#94a3b8", anchor="ra")

    pnl_col = "#4ade80" if kpi["total_pnl"] >= 0 else "#f87171"
    real_col = "#4ade80" if r_stats["net_pnl"] >= 0 else "#f87171"
    kpis = [
        ("총 평가자산 (주식 + 현금)", f"{kpi['total_eval']//10000:,}만 원", f"주식 {kpi['stock_eval']//10000:,}만 + 현금 {kpi['rem_cash']//10000:,}만 ({kpi['cash_ratio']:.1f}%)", "#38bdf8"),
        ("보유주식 미실현 평가손익", f"{kpi['total_pnl']//10000:+,}만 원", f"보유주식 수익률 {kpi['stock_ret']:+.2f}%", pnl_col),
        ("매도 확정 순손익 (승률·손익비)", f"{r_stats['net_pnl']//10000:+,}만 원", f"승률 {r_stats['win_rate']}% | 손익비 {r_stats['payoff_ratio']:.2f}", real_col),
        ("2026 잔여 해외 비과세 한도", f"{tax_info['rem_free']//10000:,}만 원", f"예상 양도세 {tax_info['est_tax']//10000:,}만 (해외순익 {tax_info['net_gain']//10000:+,}만)", "#fbbf24")
    ]
    for idx, (lbl, val, sub, col) in enumerate(kpis):
        r, c = idx // 2, idx % 2
        x0, y0 = 28 + c * 428, 62 + r * 96
        draw.rounded_rectangle([x0, y0, x0 + 414, y0 + 84], radius=12, fill="#111827", outline="#1e293b", width=2)
        draw.text((x0 + 207, y0 + 11), lbl, font=f_kpi_lbl, fill="#94a3b8", anchor="ma")
        draw.text((x0 + 207, y0 + 33), val, font=f_kpi_val, fill=col, anchor="ma")
        draw.text((x0 + 207, y0 + 62), sub, font=f_kpi_sub, fill="#64748b", anchor="ma")

    py0 = 260
    draw.text((28, py0), "글로벌 반도체 · HBM 풍향계", font=f_sec, fill="#fbbf24")
    for idx, sp in enumerate(semi_peers):
        sx0, sy0_box = 28 + idx * 214, py0 + 26
        p_col = "#4ade80" if sp["pct"] >= 0 else "#f87171"
        draw.rounded_rectangle([sx0, sy0_box, sx0 + 202, sy0_box + 58], radius=10, fill="#0f172a", outline="#334155", width=2)
        draw.text((sx0 + 12, sy0_box + 8), sp["name"], font=f_card_r, fill="#cbd5e1")
        draw.text((sx0 + 190, sy0_box + 8), f"{sp['pct']:+.2f}%", font=f_card_r, fill=p_col, anchor="ra")
        draw.text((sx0 + 12, sy0_box + 30), sp["price_str"], font=f_card_b, fill="#f8fafc")

    # 매크로 나침반 + 실시간 CFTC COT 배너
    cy0 = 358
    cot_zone = cot_info.get("zone", "NEU")
    cot_col = "#4ade80" if cot_zone == "BULL" else ("#f87171" if cot_zone == "BEAR" else "#fbbf24")
    draw.rounded_rectangle([28, cy0, W - 28, cy0 + 36], radius=9, fill="#131c31", outline="#38bdf8", width=1)
    draw.text((44, cy0 + 10), f"나침반: {cycle_info['decennialTag']} | {cycle_info['seasonBadge']}", font=f_card_r, fill="#e2e8f0")
    draw.text((W - 44, cy0 + 10), f"나스닥 {cot_info['shortBadge']} ({cot_info['reportDate']})  |  현금 {kpi['cash_ratio']:.1f}%", font=f_card_r, fill=cot_col, anchor="ra")

    draw.text((28, 410), "보유 7종목 %R · A/D · 돌파/웁스 & 4중 검증 스위치", font=f_sec, fill="#38bdf8")

    row_y = header_end_y
    for st in stocks_info:
        ry0, ry1 = row_y, row_y + row_h
        m = st["m"]
        draw.rounded_rectangle([28, ry0, W - 28, ry1], radius=12, fill="#111827", outline="#1f2937", width=2)
        draw.rounded_rectangle([28, ry0, 36, ry1], radius=4, fill=st["color"])

        draw.text((50, ry0 + 9), f"{st['name']}  [{st['price_str']}]", font=f_card_b, fill="#f8fafc")
        r_col = "#4ade80" if st["my_ret"] >= 0 else "#f87171"
        draw.text((50, ry0 + 32), f"수익률 {st['my_ret']:+.1f}% | RSI {m['rsi']:.1f} | %R {m['will_r']:.0f} | 이격 {m['disp']:+.1f}%", font=f_card_r, fill=r_col)
        draw.text((50, ry0 + 50), f"수급: {m['flow_summary']} | {m['ad_trend_tag']}", font=f_tiny, fill="#cbd5e1")
        vb_p = fmt_p_val(m["vb_target"], st["is_us"])
        oo_p = fmt_p_val(m["oops_line"], st["is_us"])
        draw.text((50, ry0 + 67), f"돌파가(k={m['vb_k']}): {vb_p}   |   웁스선(전일저가): {oo_p}", font=f_tiny, fill="#fbbf24")

        px, py = 50, ry0 + 86
        for p_lbl, is_on in [("과매도", m["c1"]), ("지지선", m["c2"]), ("MACD↑", m["c3"]), ("실수급", m["c4"])]:
            bg, bd, fg = ("#14532d", "#4ade80", "#4ade80") if is_on else ("#0f172a", "#334155", "#64748b")
            draw.rounded_rectangle([px, py, px + 94, py + 20], radius=5, fill=bg, outline=bd, width=1)
            draw.text((px + 47, py + 3), ("ON " if is_on else "OFF ") + p_lbl, font=f_pill, fill=fg, anchor="ma")
            px += 102

        spark = m.get("spark", [])
        sx0, sx1, sy_top, sy_bot = W - 255, W - 140, ry0 + 18, ry0 + 58
        draw.rounded_rectangle([sx0 - 6, sy_top - 4, sx1 + 6, sy_bot + 4], radius=6, fill="#0b0f19", outline="#1e293b", width=1)
        if len(spark) >= 2:
            mn, mx = min(spark), max(spark)
            rng = (mx - mn) if mx > mn else 1.0
            pts = [(sx0 + (i / (len(spark) - 1)) * (sx1 - sx0), sy_bot - ((val - mn) / rng) * (sy_bot - sy_top)) for i, val in enumerate(spark)]
            draw.line(pts, fill=st["color"], width=3)
            draw.ellipse([pts[-1][0] - 4, pts[-1][1] - 4, pts[-1][0] + 4, pts[-1][1] + 4], fill=st["color"])

        st_col = "#4ade80" if m["alert"] else ("#f87171" if (m["rsi"] > 72 or m["will_r"] >= -10) else "#38bdf8")
        draw.text((W - 46, ry0 + 20), m["short_st"], font=f_card_b, fill=st_col, anchor="ra")
        draw.text((W - 46, ry0 + 86), m["cash"], font=f_tiny, fill="#fbbf24", anchor="ra")
        row_y += row_h + row_gap

    dy0 = row_y + 4
    draw.rounded_rectangle([28, dy0, W - 28, H - 14], radius=12, fill="#111827", outline="#1f2937", width=2)
    draw.text((48, dy0 + 16), "임박 핵심 일정:", font=f_card_b, fill="#fbbf24")
    ex = 195
    for ev in img_events[:2]:
        ev_t = ev["title"].split(" (")[0]
        if len(ev_t) > 16:
            ev_t = ev_t[:15] + ".."
        draw.rounded_rectangle([ex, dy0 + 14, ex + 58, dy0 + 38], radius=6, fill=("#ef4444" if ev["urgent"] else "#1e293b"))
        draw.text((ex + 29, dy0 + 18), ev["dday"], font=f_pill, fill="#ffffff", anchor="ma")
        draw.text((ex + 66, dy0 + 17), f"{ev_t} ({ev['date']})", font=f_card_r, fill="#e2e8f0")
        ex += 340

    img.save(out_path, "PNG")

def get_latest_strict_news(query, tag, max_items=2, max_hours=48):
    items = []
    try:
        resp = requests.get(f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=ko&gl=KR&ceid=KR:ko", headers={"User-Agent": "Mozilla/5.0"}, timeout=5)
        now_kst = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
        for entry in feedparser.parse(resp.content).entries:
            if not hasattr(entry, 'published'):
                continue
            pub_kst = parsedate_to_datetime(entry.published).astimezone(datetime.timezone(datetime.timedelta(hours=9)))
            if (now_kst - pub_kst).total_seconds() / 3600 > max_hours:
                continue
            title = (entry.title.rsplit(' - ', 1)[0] if ' - ' in entry.title else entry.title).replace('&', '&').replace('<', '<').replace('>', '>')
            items.append({"tag": tag, "title": title, "source": getattr(entry, 'source', {}).get('title', '주요언론'), "time": pub_kst.strftime("%m/%d %H:%M"), "link": entry.link})
            if len(items) >= max_items:
                break
    except Exception:
        pass
    return items

def render_quick_tile(key_id, short_name, m):
    tile_cls = "q-buy" if m["alert"] else ("q-hot" if (m["rsi"] > 72 or m["will_r"] >= -10) else "q-wait")
    return f'<div class="q-tile {tile_cls}" id="q-tile-{key_id}"><div class="q-name">{short_name}</div><div class="q-score" id="q-score-{key_id}">{m["blocks"]}</div><div class="q-st" id="q-st-{key_id}">{m["short_st"]}</div></div>'

def render_sig_card(key_id, title, price_badge, my_ret_str, m, border_color, is_us=False):
    sig_color = "pos" if m["alert"] else ("neg" if (m["rsi"] > 72 or m["will_r"] >= -10) else "")
    bar_w = int((m["score"] / 4.0) * 100)
    bar_color = "#4ade80" if m["alert"] else ("#f87171" if (m["rsi"] > 72 or m["will_r"] >= -10) else "#38bdf8")
    decay_html = f'<div class="flow-row">📉 <span id="sig-decay-{key_id}">{m["decay_info"]["summary"]}</span></div>' if m.get("decay_info") else ""
    vb_cls = "lw-on" if m["vb_triggered"] else ""
    oo_cls = "lw-on" if m["oops_triggered"] else ""
    return f"""
        <div class="sig-box" style="border-left-color:{border_color};">
            <div class="sig-hd">
                <div><b>{title}</b> <span id="sig-price-{key_id}">{price_badge}</span><br><span class="sub">20일 추세 & 내 수익:</span> <span id="sig-ret-{key_id}">{my_ret_str}</span></div>
                <div style="text-align:right;">{make_sparkline_svg(m.get("spark", []), border_color)}</div>
            </div>
            <div class="bar-bg"><div class="bar-fill" id="sig-bar-{key_id}" style="width:{bar_w}%;background:{bar_color};"></div></div>
            <div class="metric-grid">
                <div class="m-cell"><span class="sub">RSI</span><br><b id="sig-rsi-{key_id}">{m['rsi']:.1f}</b></div>
                <div class="m-cell"><span class="sub">%R(10)</span><br><b id="sig-wr-{key_id}" style="color:{'#4ade80' if m['will_r']<=-80 else ('#f87171' if m['will_r']>=-15 else '#f8fafc')};">{m['will_r']:.0f}</b></div>
                <div class="m-cell"><span class="sub">이격20</span><br><b id="sig-disp-{key_id}">{m['disp']:+.1f}%</b></div>
                <div class="m-cell"><span class="sub">%B</span><br><b id="sig-pctb-{key_id}">{m['pct_b']:.2f}</b></div>
                <div class="m-cell"><span class="sub">거래량</span><br><b id="sig-vol-{key_id}">{m['vol_ratio']:.1f}배</b></div>
            </div>
            <div class="flow-row">👥 수급: <b id="sig-flow-{key_id}">{m['flow_summary']}</b> <span class="badge" id="sig-fbadge-{key_id}">{m['flow_badge']}</span> <span class="badge" id="sig-ad-{key_id}" style="color:#fbbf24;">{m['ad_trend_tag']}</span></div>
            <div class="lw-strip">
                <span class="lw-item {vb_cls}" id="sig-vb-{key_id}">⚡ 돌파가(k={m['vb_k']}): <b>{fmt_p_val(m['vb_target'], is_us)}</b></span>
                <span class="lw-item {oo_cls}" id="sig-oops-{key_id}">↩️ 웁스선: <b>{fmt_p_val(m['oops_line'], is_us)}</b></span>
            </div>
            {decay_html}
            <div class="pill-row">
                <span class="pill {'pill-on' if m['c1'] else 'pill-off'}" id="sig-p1-{key_id}">{'🟢' if m['c1'] else '⚫'} 과매도</span>
                <span class="pill {'pill-on' if m['c2'] else 'pill-off'}" id="sig-p2-{key_id}">{'🟢' if m['c2'] else '⚫'} 지지선</span>
                <span class="pill {'pill-on' if m['c3'] else 'pill-off'}" id="sig-p3-{key_id}">{'🟢' if m['c3'] else '⚫'} MACD↑</span>
                <span class="pill {'pill-on' if m['c4'] else 'pill-off'}" id="sig-p4-{key_id}">{'🟢' if m['c4'] else '⚫'} 실수급</span>
            </div>
            <div class="sig-ft"><span class="{sig_color}" id="sig-txt-{key_id}">{m['sig']}</span><span class="warn" id="sig-cash-{key_id}">➔ {m['cash']}</span></div>
        </div>"""

def main():
    now_kst = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9)))
    now_str = now_kst.strftime("%Y-%m-%d %H:%M KST")

    worker_api_url = detect_cloudflare_worker_url()
    synced_state = sync_state_from_worker(worker_api_url)
    cycle_info = get_larry_cycle_info(now_kst)
    cot_info = fetch_nasdaq_cot(worker_api_url)
    seasonal_grid_html = build_seasonal_grid_html(cycle_info["month"])
    dday_html, img_events = build_dday_section(now_kst)

    semi_peers = [fetch_peer_with_cmf(p["symbol"], p["name"], p["is_kr"], p["fallback"]) for p in SEMI_PEERS]
    mu_peer = semi_peers[1]
    kq_base_peer = fetch_peer_with_cmf("229200.KS", "코스닥150", True, 12000)

    kq_trend = fetch_kr_investor_trend("233740")
    ok_trend = fetch_kr_investor_trend("080580")
    yg_trend = fetch_kr_investor_trend("019210")
    or_trend = fetch_kr_investor_trend("475830")

    krw_m = get_quad_verified_metrics("KRW=X")
    krw_p = krw_m["curr"] if krw_m["curr"] > 0 else 1339.6

    ram = get_quad_verified_metrics("RAM", 35.0, -9.0, {"mu_cmf20": mu_peer["cmf20"], "base_ret10d": mu_peer["ret10d"], "base_name": "MU"})
    vrt = get_quad_verified_metrics("VRT", 35.0, -9.0, {"use_self_cmf": True})
    crdo = get_quad_verified_metrics("CRDO", 35.0, -9.0, {"use_self_cmf": True})
    kq = get_quad_verified_metrics(["233740.KS"], 34.0, -9.0, {"inv_trend": kq_trend, "base_ret10d": kq_base_peer["ret10d"], "base_name": "코스닥150"})
    okins = get_quad_verified_metrics(["080580.KQ", "080580.KS"], 36.0, -8.0, {"inv_trend": ok_trend})
    yg = get_quad_verified_metrics(["019210.KQ", "019210.KS"], 38.0, -7.0, {"inv_trend": yg_trend})
    or1 = get_quad_verified_metrics(["475830.KQ", "475830.KS"], 32.0, -11.0, {"inv_trend": or_trend})

    def enrich_us(m, key):
        cfg = PORTFOLIO[key]
        p = m["curr"] if m["curr"] > 0 else cfg["fallback_usd"]
        m["curr"] = p
        if m["vb_target"] <= 0:
            m["vb_target"] = p
        if m["oops_line"] <= 0:
            m["oops_line"] = p
        m["qty"], m["avg"] = cfg["qty"], cfg["avg_usd"]
        m["cost_krw"] = int(cfg["avg_usd"] * cfg["qty"] * krw_p)
        m["eval_usd"] = p * cfg["qty"]
        m["eval_krw"] = int(m["eval_usd"] * krw_p)
        m["pnl_krw"] = m["eval_krw"] - m["cost_krw"]
        m["ret_pct"] = ((p - cfg["avg_usd"]) / cfg["avg_usd"]) * 100.0 if cfg["avg_usd"] > 0 else 0.0
        return m

    def enrich_kr(m, key):
        cfg = PORTFOLIO[key]
        p = m["curr"] if m["curr"] > 0 else cfg["fallback_krw"]
        res = dict(m)
        res["curr"], res["qty"], res["avg"] = p, cfg["qty"], cfg["avg_krw"]
        if res["vb_target"] <= 0:
            res["vb_target"] = p
        if res["oops_line"] <= 0:
            res["oops_line"] = p
        res["cost_krw"] = int(cfg["avg_krw"] * cfg["qty"])
        res["eval_krw"] = int(p * cfg["qty"])
        res["pnl_krw"] = res["eval_krw"] - res["cost_krw"]
        res["ret_pct"] = ((p - cfg["avg_krw"]) / cfg["avg_krw"]) * 100.0 if cfg["avg_krw"] > 0 else 0.0
        return res

    ram = enrich_us(ram, "RAM")
    vrt = enrich_us(vrt, "VRT")
    crdo = enrich_us(crdo, "CRDO")
    kq = enrich_kr(kq, "KODEX_LEV")
    okins = enrich_kr(okins, "OKINS")
    yg = enrich_kr(yg, "YG1")
    or1_h = enrich_kr(or1, "ORUM1")
    or2_h = enrich_kr(or1, "ORUM2")

    rem_cash = int(synced_state.get("cashKrw", 3194812))
    vault = int(synced_state.get("swingVaultKrw", 0))
    tx = synced_state.get("tax", {"kakaoGainKrw": 660510, "miraeGainKrw": -430535, "additionalGainKrw": 0})
    net_gain = int(tx.get("kakaoGainKrw", 660510)) + int(tx.get("miraeGainKrw", -430535)) + int(tx.get("additionalGainKrw", 0))
    taxable = max(0, net_gain - 2500000)
    est_tax = int(round(taxable * 0.22))
    rem_free = max(0, 2500000 - max(0, net_gain))
    tax_info = {"net_gain": net_gain, "est_tax": est_tax, "rem_free": rem_free}

    realized_trades = synced_state.get("realizedTrades", DEFAULT_REALIZED_TRADES)
    r_stats = calc_realized_stats(realized_trades)
    realized_rows_html = render_realized_rows_html(realized_trades)

    stock_cost = ram["cost_krw"] + vrt["cost_krw"] + crdo["cost_krw"] + kq["cost_krw"] + okins["cost_krw"] + yg["cost_krw"] + or1_h["cost_krw"] + or2_h["cost_krw"]
    stock_eval = ram["eval_krw"] + vrt["eval_krw"] + crdo["eval_krw"] + kq["eval_krw"] + okins["eval_krw"] + yg["eval_krw"] + or1_h["eval_krw"] + or2_h["eval_krw"]
    total_pnl = stock_eval - stock_cost
    stock_ret = (total_pnl / stock_cost) * 100.0 if stock_cost > 0 else 0.0
    total_eval = stock_eval + rem_cash
    cash_ratio = (rem_cash / total_eval) * 100.0 if total_eval > 0 else 0.0
    kpi = {"total_eval": total_eval, "stock_eval": stock_eval, "total_pnl": total_pnl, "stock_ret": stock_ret, "rem_cash": rem_cash, "cash_ratio": cash_ratio, "vault": vault}

    buf_fill_pct = int(min(100, round((cash_ratio / 15.0) * 100)))
    need_cash_man = max(0, int(round((total_eval * 0.10 - rem_cash) / 10000)))
    cash_buf_msg = "🟢 권장 버퍼(10–15%) 충족 중" if cash_ratio >= 10.0 else f"⚠️ 10% 기준 +{need_cash_man:,}만 원 추가 확보 권장"

    cot_idx = float(cot_info.get("cotIndex26w", 50.0))
    cot_pos = int(max(3, min(97, round(cot_idx))))
    cot_zone = cot_info.get("zone", "NEU")
    cot_badge_cls = "cot-bull" if cot_zone == "BULL" else ("cot-bear" if cot_zone == "BEAR" else "cot-neu")

    semi_eval = ram["eval_krw"] + vrt["eval_krw"] + crdo["eval_krw"] + okins["eval_krw"]
    bio_eval = or1_h["eval_krw"] + or2_h["eval_krw"]

    ok_peak = max(float(PORTFOLIO["OKINS"].get("peak_krw", okins["avg"])), okins["curr"], okins["avg"])
    ok_stop = int(round(ok_peak * 0.95))
    ok_target = int(synced_state.get("sniperTargets", {}).get("okinsTargetKrw", 15000))
    ok_pos = int(max(3, min(97, ((okins["curr"] - ok_stop) / (ok_target - ok_stop)) * 100))) if ok_target > ok_stop else 50

    bio_trials = fetch_clinical_trials_gov()
    bio_disc = fetch_bio_disclosures()
    trials_html = "".join([f'<div class="bio-item"><div class="bio-hd"><span class="bio-drug">[{t["drug_tag"]}]</span><span class="bio-tag {t["st_cls"]}">{t["st_icon"]} {t["status"]} ({t["last_update"]})</span></div><a href="{t["link"]}" target="_blank"><b>{t["nct_id"]}</b> · {t["title"]}</a></div>' for t in bio_trials]) or '<div class="sub">미국 임상 DB 조회 대기 중</div>'
    disc_html = "".join([f'<div class="bio-item"><div class="bio-hd"><span class="bio-tag {d["badge_cls"]}">{d["badge_txt"]} · {d["corp"]}</span><span class="meta">{d["time"]}</span></div><a href="{d["link"]}" target="_blank">{d["title"]}</a><div class="bio-act">💡 AI 판독: {d["action"]}</div></div>' for d in bio_disc]) or '<div class="sub">최근 7일 내 주요 공시 변동 없음</div>'

    news = (get_latest_strict_news("엔비디아 OR 마이크론 OR 크레도 OR 버티브 OR 오킨스전자", "[반도체·AI]", 2) +
            get_latest_strict_news("코스닥 수급 OR 미국 금리 환율", "[매크로]", 1) +
            get_latest_strict_news("오름테라퓨틱", "[바이오]", 2))
    news_html = "".join([f'<div class="n-item"><div class="n-hd"><span class="tag">{x["tag"]}</span><span class="meta">{x["time"]} | {x["source"]}</span></div><a href="{x["link"]}" target="_blank">{x["title"]}</a></div>' for x in news]) or '<div class="n-item">최근 48시간 내 속보 없음</div>'

    semi_bar_html = "".join([f'<div class="semi-tile"><div class="semi-top"><span>{sp["name"]}</span><span class="{"pos" if sp["pct"]>=0 else "neg"}" id="semi-pct-{idx}">{sp["pct"]:+.2f}%</span></div><div class="semi-val" id="semi-val-{idx}">{sp["price_str"]}</div></div>' for idx, sp in enumerate(semi_peers)])

    quick_grid_html = (
        render_quick_tile("ram", "RAM", ram) +
        render_quick_tile("vrt", "버티브", vrt) +
        render_quick_tile("crdo", "CRDO", crdo) +
        render_quick_tile("kq", "코스닥레버", kq) +
        render_quick_tile("okins", "오킨스", okins) +
        render_quick_tile("yg", "와이지원", yg) +
        render_quick_tile("or1", "오름테라", or1_h) +
        f'<div class="q-tile q-wait"><div class="q-name">현금비중</div><div class="q-score" style="color:{"#4ade80" if cash_ratio>=10 else "#fbbf24"};font-weight:800;" id="q-cash-pct">{cash_ratio:.1f}%</div><div class="q-st" id="q-cash-man">{rem_cash//10000:,}만 원</div></div>'
    )

    cls_fn = lambda r: "pos" if r >= 0 else "neg"
    sig_cards_html = (
        render_sig_card("okins", f"⚡ 오킨스전자 ({okins['qty']:,}주 · 수익보존)", f'<span class="sub">₩{okins["curr"]:,.0f} ({okins["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(okins["ret_pct"])}">{okins["ret_pct"]:+.2f}%</span>', okins, "#2dd4bf", False) +
        render_sig_card("ram", f"🇺🇸 RAM ({ram['qty']:,}주)", f'<span class="badge">{ram["session"]}</span> <span class="sub">${ram["curr"]:.2f} ({ram["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(ram["ret_pct"])}">{ram["ret_pct"]:+.1f}%</span>', ram, "#38bdf8", True) +
        render_sig_card("vrt", f"🇺🇸 버티브홀딩스 VRT ({vrt['qty']}주)", f'<span class="badge">{vrt["session"]}</span> <span class="sub">${vrt["curr"]:.2f} ({vrt["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(vrt["ret_pct"])}">{vrt["ret_pct"]:+.1f}%</span>', vrt, "#60a5fa", True) +
        render_sig_card("crdo", f"🇺🇸 크레도 CRDO ({crdo['qty']}주)", f'<span class="badge">{crdo["session"]}</span> <span class="sub">${crdo["curr"]:.2f} ({crdo["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(crdo["ret_pct"])}">{crdo["ret_pct"]:+.1f}%</span>', crdo, "#f472b6", True) +
        render_sig_card("kq", f"🇰🇷 코스닥150레버 ({kq['qty']:,}주)", f'<span class="sub">₩{kq["curr"]:,.0f} ({kq["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(kq["ret_pct"])}">{kq["ret_pct"]:+.1f}%</span>', kq, "#f87171", False) +
        render_sig_card("yg", f"🔧 와이지-원 ({yg['qty']:,}주)", f'<span class="sub">₩{yg["curr"]:,.0f} ({yg["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(yg["ret_pct"])}">{yg["ret_pct"]:+.1f}%</span>', yg, "#fbbf24", False) +
        render_sig_card("or1", f"🧬 오름테라퓨틱 ({or1_h['qty'] + or2_h['qty']:,}주)", f'<span class="sub">₩{or1_h["curr"]:,.0f} ({or1_h["pct"]:+.2f}%)</span>', f'<span class="{cls_fn(or2_h["ret_pct"])}">{or2_h["ret_pct"]:+.1f}%</span>', or1_h, "#c084fc", False)
    )

    state_json_str = json.dumps(synced_state, ensure_ascii=False)
    pnl_color = cls_fn(total_pnl)
    real_color = cls_fn(r_stats["net_pnl"])

    html = f"""<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width,initial-scale=1.0">
    <title>마스터 관제탑 V10.4b (COT·래리 윌리엄스)</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script id="v104-state-backup" type="application/json">{state_json_str}</script>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: #070b14; color: #f8fafc; margin: 0; padding: 12px; max-width: 600px; margin: auto; }}
        .top-hd {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
        .top-title {{ font-size: 1.00rem; font-weight: 800; color: #38bdf8; }}
        .live-bar {{ display: flex; justify-content: space-between; align-items: center; background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 6px 10px; margin-bottom: 10px; }}
        .top-sync {{ font-size: 0.72rem; color: #94a3b8; }}
        .btn-refresh {{ background: #0284c7; color: #fff; border: none; border-radius: 6px; padding: 5px 10px; font-size: 0.72rem; font-weight: bold; cursor: pointer; }}
        .kpi-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; margin-bottom: 10px; }}
        .kpi-box {{ background: linear-gradient(145deg, #131c31, #0f172a); border: 1px solid #1e293b; border-radius: 10px; padding: 10px; text-align: center; }}
        .kpi-lbl {{ font-size: 0.70rem; color: #94a3b8; margin-bottom: 3px; }}
        .kpi-val {{ font-size: 1.02rem; font-weight: 800; color: #f8fafc; }}
        .kpi-sub {{ font-size: 0.67rem; color: #64748b; margin-top: 2px; }}
        .semi-hd {{ font-size: 0.74rem; font-weight: 700; color: #fbbf24; margin-bottom: 5px; display: flex; justify-content: space-between; }}
        .semi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 8px; }}
        .semi-tile {{ background: #0f172a; border: 1px solid #334155; border-radius: 8px; padding: 6px; }}
        .semi-top {{ display: flex; justify-content: space-between; font-size: 0.66rem; color: #cbd5e1; margin-bottom: 2px; }}
        .semi-val {{ font-size: 0.78rem; font-weight: 800; color: #f8fafc; }}
        .lw-compass {{ background: linear-gradient(90deg, #111c34, #0f172a); border: 1px solid #0284c7; border-radius: 8px; padding: 7px 10px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; gap: 6px; font-size: 0.71rem; flex-wrap: wrap; }}
        .lw-cot-tag {{ font-size: 0.67rem; font-weight: 700; border-radius: 4px; padding: 2px 7px; border: 1px solid #334155; }}
        .cot-bull {{ background: rgba(74, 222, 128, 0.16); color: #4ade80; border-color: rgba(74, 222, 128, 0.5); }}
        .cot-bear {{ background: rgba(248, 113, 113, 0.16); color: #f87171; border-color: rgba(248, 113, 113, 0.5); }}
        .cot-neu {{ background: rgba(251, 191, 36, 0.14); color: #fbbf24; border-color: rgba(251, 191, 36, 0.4); }}
        .q-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 6px; margin-bottom: 12px; }}
        .q-tile {{ border-radius: 8px; padding: 7px 4px; text-align: center; border: 1px solid #1e293b; }}
        .q-buy {{ background: rgba(74, 222, 128, 0.15); border-color: #4ade80; }}
        .q-hot {{ background: rgba(248, 113, 113, 0.15); border-color: #f87171; }}
        .q-wait {{ background: #131c31; border-color: #1e293b; }}
        .q-name {{ font-size: 0.71rem; font-weight: 700; color: #e2e8f0; margin-bottom: 2px; }}
        .q-score {{ font-size: 0.70rem; letter-spacing: -1px; margin: 2px 0; }}
        .q-st {{ font-size: 0.65rem; color: #cbd5e1; }}
        .tab-bar {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; position: sticky; top: 0; background: #070b14; padding: 6px 0 10px 0; z-index: 20; }}
        .tab-btn {{ background: #111827; color: #94a3b8; border: 1px solid #1f2937; border-radius: 8px; padding: 9px 4px; font-size: 0.75rem; font-weight: 700; cursor: pointer; }}
        .tab-btn.active {{ background: #0284c7; color: #fff; border-color: #38bdf8; }}
        .tab-panel {{ display: none; }}
        .tab-panel.active {{ display: block; }}
        .card {{ background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 13px; margin-bottom: 12px; }}
        h2 {{ font-size: 0.90rem; margin: 0 0 10px 0; padding-bottom: 6px; border-bottom: 1px solid #1f2937; color: #38bdf8; display: flex; justify-content: space-between; align-items: center; }}
        .row {{ display: flex; justify-content: space-between; font-size: 0.80rem; padding: 7px 0; border-bottom: 1px dashed #1f2937; align-items: center; }}
        .row:last-child {{ border-bottom: none; }}
        .sub {{ font-size: 0.70rem; color: #94a3b8; }}
        .badge {{ background: #1e293b; color: #38bdf8; padding: 2px 5px; border-radius: 4px; font-size: 0.65rem; margin-left: 3px; border: 1px solid #334155; }}
        .real-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; background: #0b1120; padding: 8px; border-radius: 8px; margin-bottom: 8px; text-align: center; }}
        .real-cell {{ border: 1px solid #1e293b; border-radius: 6px; padding: 7px 4px; }}
        .cot-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; margin: 8px 0; text-align: center; }}
        .cot-cell {{ background: #0b1120; border: 1px solid #1e293b; border-radius: 6px; padding: 6px 4px; font-size: 0.74rem; }}
        .buf-wrap {{ background: #0b1120; border: 1px solid #1e293b; border-radius: 8px; padding: 8px 10px; margin-bottom: 10px; }}
        .buf-hd {{ display: flex; justify-content: space-between; font-size: 0.72rem; margin-bottom: 5px; }}
        .buf-track {{ width: 100%; height: 7px; background: #1e293b; border-radius: 4px; overflow: hidden; }}
        .buf-fill {{ height: 100%; border-radius: 4px; background: linear-gradient(90deg, #f87171, #fbbf24, #4ade80); }}
        .dday-row {{ display: flex; align-items: center; gap: 8px; margin-bottom: 6px; font-size: 0.76rem; }}
        .dday-tag {{ padding: 2px 6px; border-radius: 4px; font-weight: bold; font-size: 0.68rem; min-width: 40px; text-align: center; }}
        .dday-urgent {{ background: #ef4444; color: #fff; }}
        .dday-normal {{ background: #1e293b; color: #38bdf8; border: 1px solid #38bdf8; }}
        .dday-cat {{ color: #fbbf24; font-weight: bold; font-size: 0.71rem; min-width: 52px; }}
        .cyc-box {{ background: #0f172a; border: 1px solid #1e293b; border-radius: 8px; padding: 9px 10px; margin-bottom: 8px; font-size: 0.77rem; line-height: 1.5; }}
        .sn-grid {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 4px; margin-top: 8px; }}
        .sn-cell {{ border-radius: 6px; padding: 5px 2px; text-align: center; font-size: 0.66rem; border: 1px solid #1e293b; }}
        .sn-pos {{ background: rgba(74, 222, 128, 0.14); color: #86efac; }}
        .sn-neu {{ background: #161f33; color: #cbd5e1; }}
        .sn-warn {{ background: rgba(251, 146, 60, 0.16); color: #fdba74; }}
        .sn-neg {{ background: rgba(248, 113, 113, 0.16); color: #fca5a5; }}
        .sn-now {{ border: 2px solid #38bdf8; box-shadow: 0 0 6px rgba(56, 189, 248, 0.45); }}
        .sig-box {{ background: #161f33; border: 1px solid #26334d; border-left: 4px solid #38bdf8; padding: 11px; border-radius: 8px; margin-bottom: 10px; font-size: 0.79rem; }}
        .flow-row {{ background: #0b1120; border: 1px solid #1e293b; border-radius: 6px; padding: 5px 8px; margin-bottom: 5px; font-size: 0.70rem; color: #cbd5e1; line-height: 1.45; }}
        .lw-strip {{ display: flex; justify-content: space-between; gap: 6px; background: #0f172a; border: 1px dashed #334155; border-radius: 6px; padding: 5px 8px; margin-bottom: 6px; font-size: 0.70rem; }}
        .lw-item {{ color: #fbbf24; }}
        .lw-on {{ color: #4ade80 !important; font-weight: 800; }}
        .tr-box {{ background: #142038; border: 1px solid #2dd4bf; border-left: 4px solid #2dd4bf; padding: 11px; border-radius: 8px; font-size: 0.79rem; }}
        .range-wrap {{ background: #0f172a; padding: 9px; border-radius: 8px; margin: 7px 0; }}
        .range-labels {{ display: flex; justify-content: space-between; font-size: 0.72rem; margin-bottom: 6px; }}
        .range-track {{ position: relative; height: 8px; background: #1e293b; border-radius: 4px; }}
        .range-fill {{ height: 100%; background: linear-gradient(90deg, #f87171, #38bdf8, #4ade80); border-radius: 4px; }}
        .cot-track {{ position: relative; height: 9px; background: linear-gradient(90deg, #ef4444 0%, #ef4444 20%, #334155 20%, #334155 80%, #22c55e 80%, #22c55e 100%); border-radius: 4px; }}
        .range-dot {{ position: absolute; top: -4px; width: 15px; height: 15px; background: #fff; border: 3px solid #38bdf8; border-radius: 50%; transform: translateX(-50%); }}
        .sig-hd {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
        .bar-bg {{ width: 100%; height: 5px; background: #0f172a; border-radius: 3px; overflow: hidden; margin-bottom: 7px; }}
        .bar-fill {{ height: 100%; border-radius: 3px; }}
        .metric-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 4px; background: #0f172a; padding: 6px 4px; border-radius: 6px; margin-bottom: 6px; text-align: center; font-size: 0.70rem; }}
        .pill-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; margin-bottom: 7px; text-align: center; }}
        .pill {{ padding: 4px 2px; border-radius: 5px; font-size: 0.68rem; font-weight: 700; }}
        .pill-on {{ background: rgba(74, 222, 128, 0.18); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.5); }}
        .pill-off {{ background: #0f172a; color: #64748b; border: 1px solid #1e293b; }}
        .sig-ft {{ display: flex; justify-content: space-between; align-items: center; padding-top: 6px; border-top: 1px solid #26334d; font-size: 0.74rem; gap: 6px; }}
        .pos {{ color: #4ade80; font-weight: bold; }} .neg {{ color: #f87171; font-weight: bold; }} .warn {{ color: #fbbf24; font-weight: bold; }}
        .bio-sub-hd {{ display: flex; justify-content: space-between; font-size: 0.76rem; font-weight: bold; color: #e2e8f0; margin: 10px 0 6px 0; }}
        .bio-item {{ background: #161f33; border: 1px solid #26334d; padding: 8px 10px; border-radius: 8px; margin-bottom: 7px; font-size: 0.77rem; }}
        .bio-hd {{ display: flex; justify-content: space-between; font-size: 0.69rem; margin-bottom: 4px; }}
        .bio-drug {{ color: #c084fc; font-weight: bold; }}
        .bio-tag {{ padding: 2px 6px; border-radius: 4px; font-size: 0.65rem; font-weight: bold; }}
        .bio-pos {{ background: rgba(74, 222, 128, 0.18); color: #4ade80; border: 1px solid rgba(74, 222, 128, 0.5); }}
        .bio-neg {{ background: rgba(248, 113, 113, 0.18); color: #f87171; border: 1px solid rgba(248, 113, 113, 0.5); }}
        .bio-neu {{ background: rgba(251, 191, 36, 0.15); color: #fbbf24; border: 1px solid rgba(251, 191, 36, 0.4); }}
        .bio-act {{ font-size: 0.69rem; color: #fbbf24; margin-top: 4px; }}
        .n-item {{ background: #161f33; padding: 8px 10px; border-radius: 8px; margin-bottom: 7px; font-size: 0.78rem; }}
        .n-hd {{ display: flex; justify-content: space-between; font-size: 0.69rem; margin-bottom: 4px; }} .tag {{ color: #38bdf8; font-weight: bold; }} .meta {{ color: #94a3b8; }}
        a {{ color: #f1f5f9; text-decoration: none; }}
    </style>
</head>
<body>
    <div class="top-hd">
        <div class="top-title">🛡️ 마스터 관제탑 V10.4b (COT·래리 윌리엄스)</div>
        <a href="dashboard_card.png" target="_blank" style="font-size:0.71rem;color:#2dd4bf;border:1px solid #2dd4bf;padding:3px 8px;border-radius:5px;">🖼️ 요약이미지</a>
    </div>

    <div class="live-bar">
        <div class="top-sync" id="top-sync-text">스냅샷: {now_str} (₩{krw_p:,.1f})</div>
        <button class="btn-refresh" id="btn-live-refresh" onclick="fetchLiveDashboard()">🔄 실시간 새로고침</button>
    </div>

    <div class="kpi-grid">
        <div class="kpi-box">
            <div class="kpi-lbl">총 평가자산 (주식 + 현금)</div>
            <div class="kpi-val" id="kpi-total-eval" style="color:#38bdf8;">{total_eval//10000:,}만 원</div>
            <div class="kpi-sub" id="kpi-total-sub">주식 {stock_eval//10000:,}만 · 현금 {rem_cash//10000:,}만 ({cash_ratio:.1f}%)</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-lbl">보유주식 미실현 손익</div>
            <div class="kpi-val {pnl_color}" id="kpi-total-pnl">{total_pnl//10000:+,}만 원</div>
            <div class="kpi-sub" id="kpi-total-pnl-sub">주식 수익률 {stock_ret:+.2f}%</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-lbl">매도 확정 순손익 (승률·손익비)</div>
            <div class="kpi-val {real_color}" id="kpi-real-net">{r_stats['net_pnl']//10000:+,}만 원</div>
            <div class="kpi-sub" id="kpi-real-sub">승률 {r_stats['win_rate']}% · 손익비 {r_stats['payoff_ratio']:.2f}</div>
        </div>
        <div class="kpi-box">
            <div class="kpi-lbl">2026 잔여 해외 비과세 한도</div>
            <div class="kpi-val" id="kpi-tax-val" style="color:#fbbf24;">{rem_free//10000:,}만 원</div>
            <div class="kpi-sub" id="kpi-tax-sub">예상 양도세 {est_tax//10000:,}만 (해외순익 {net_gain//10000:+,}만)</div>
        </div>
    </div>

    <div class="semi-hd">
        <span>⚡ 글로벌 반도체 · HBM 4대 풍향계</span>
        <span id="live-status-badge" style="color:#4ade80;">● V10.4b LIVE</span>
    </div>
    <div class="semi-grid">{semi_bar_html}</div>

    <div class="lw-compass">
        <span>🧭 <b>나침반:</b> <span id="lw-cycle-short">{cycle_info['shortLine']}</span></span>
        <span class="lw-cot-tag {cot_badge_cls}" id="lw-cot-badge">🏦 {cot_info['shortBadge']}</span>
    </div>

    <div class="q-grid">{quick_grid_html}</div>

    <div class="tab-bar">
        <button class="tab-btn active" onclick="switchTab('tab-signals', this)">🎯 타점 · 수급</button>
        <button class="tab-btn" onclick="switchTab('tab-bio', this)">🧬 오름 · COT·사이클</button>
        <button class="tab-btn" onclick="switchTab('tab-holdings', this)">💼 보유 · 확정손익</button>
    </div>

    <div id="tab-signals" class="tab-panel active">
        <div class="card">
            <h2>🛡️ 수익보존 & 현금확보 포커스 (오킨스전자)</h2>
            <div class="tr-box">
                <div class="sig-hd">
                    <div><b>⚡ 오킨스전자 ({okins['qty']:,}주 · 평단 ₩{okins['avg']:,.0f})</b> <span class="badge">%R {okins['will_r']:.0f}</span></div>
                    <div class="{cls_fn(okins['ret_pct'])}" id="ok-ret">{okins['ret_pct']:+.2f}%</div>
                </div>
                <div class="range-wrap">
                    <div class="range-labels">
                        <span class="neg" id="ok-stop">🛡️스탑 ₩{ok_stop:,}</span>
                        <span style="color:#38bdf8;font-weight:bold;" id="ok-curr">현재 ₩{okins['curr']:,.0f}</span>
                        <span class="pos" id="ok-target">🎯1차익절 ₩{ok_target:,}</span>
                    </div>
                    <div class="range-track">
                        <div class="range-fill" id="ok-fill" style="width:{ok_pos}%;"></div>
                        <div class="range-dot" id="ok-dot" style="left:{ok_pos}%;"></div>
                    </div>
                </div>
                <div class="sub">💡 텔레그램 <code>/사이징 종목명 손절가</code>로 1.5% 리스크 룰 매수 한도 즉시 계산</div>
            </div>
        </div>
        <div class="card">
            <h2>🎯 7종목 %R · A/D · 돌파/웁스 & 4중 검증</h2>
            {sig_cards_html}
        </div>
    </div>

    <div id="tab-bio" class="tab-panel">
        <div class="card">
            <h2>🏦 CFTC 나스닥100 Commercials COT (26주)</h2>
            <div class="sig-hd">
                <div><b id="cot-badge-main">{cot_info['badge']}</b></div>
                <div class="sub" id="cot-date">기준일: {cot_info['reportDate']}</div>
            </div>
            <div class="range-wrap">
                <div class="range-labels">
                    <span class="neg">🔴 분산 (0–20%)</span>
                    <span style="color:#f8fafc;font-weight:bold;" id="cot-idx-txt">{cot_idx:.1f}%</span>
                    <span class="pos">🟢 매집 (80–100%)</span>
                </div>
                <div class="cot-track">
                    <div class="range-dot" id="cot-dot" style="left:{cot_pos}%;"></div>
                </div>
            </div>
            <div class="cot-grid">
                <div class="cot-cell"><span class="sub">상업적 순포지션</span><br><b id="cot-comm-net">{fmt_signed_int(cot_info['commNet'])}</b></div>
                <div class="cot-cell"><span class="sub">전주 대비</span><br><b id="cot-comm-wow" class="{cls_fn(cot_info['commWowDelta'])}">{fmt_signed_int(cot_info['commWowDelta'])}</b></div>
                <div class="cot-cell"><span class="sub">투기세력 순포지션</span><br><b id="cot-noncomm-net">{fmt_signed_int(cot_info['nonCommNet'])}</b></div>
            </div>
            <div class="sub" id="cot-guide">💡 {cot_info['actionGuide']}</div>
        </div>

        <div class="card">
            <h2>📆 10년·4년 사이클 & 월별 계절성 윈도우</h2>
            <div class="cyc-box">
                <div>• <b>10년 사이클:</b> <span id="cyc-dec-tag">{cycle_info['decennialTag']}</span></div>
                <div>• <b>4년 사이클:</b> <span id="cyc-pres-tag">{cycle_info['presTag']}</span></div>
                <div class="sub" style="margin-top:3px;" id="cyc-dec-note">💡 {cycle_info['decennialNote']}</div>
            </div>
            <div class="cyc-box">
                <div>• <b>{cycle_info['month']}월 계절성:</b> <span id="cyc-sn-badge">{cycle_info['seasonBadge']}</span></div>
                <div class="sub" style="margin-top:3px;" id="cyc-sn-desc">{cycle_info['seasonDesc']}</div>
                <div class="sn-grid">{seasonal_grid_html}</div>
            </div>
        </div>

        <div class="card">
            <h2>📅 2026–2027 핵심 일정 D-Day 트래커</h2>
            {dday_html}
        </div>

        <div class="card">
            <h2>🧬 오름테라퓨틱 0초 레이더 (미국 임상 DB & 공시 AI 판독)</h2>
            <div class="bio-sub-hd"><span>🔬 ClinicalTrials.gov 실시간 파이프라인</span><span class="sub" id="bio-ct-sync">LIVE 연동</span></div>
            <div id="bio-trials-list">{trials_html}</div>
            <div class="bio-sub-hd"><span>📡 DART 공시 · 학회 호악재 판독</span><span class="sub">최근 7일</span></div>
            <div>{disc_html}</div>
        </div>
    </div>

    <div id="tab-holdings" class="tab-panel">
        <div class="card">
            <h2>📜 매도 확정 손익 & 자금관리 진단</h2>
            <div class="real-grid">
                <div class="real-cell"><div class="sub">🇰🇷 국내 확정</div><div class="{cls_fn(r_stats['kr_pnl'])}" id="r-kr-pnl">{r_stats['kr_pnl']//10000:+,}만</div></div>
                <div class="real-cell"><div class="sub">🇺🇸 해외 확정</div><div class="{cls_fn(r_stats['us_pnl'])}" id="r-us-pnl">{r_stats['us_pnl']//10000:+,}만</div></div>
                <div class="real-cell"><div class="sub">🎯 승률 ({r_stats['wins']}승 {r_stats['losses']}패)</div><div style="color:#38bdf8;font-weight:bold;" id="r-win-rate">{r_stats['win_rate']}%</div></div>
                <div class="real-cell"><div class="sub">⚖️ 평균 손익비 (Payoff)</div><div style="color:#fbbf24;font-weight:bold;" id="r-payoff">{r_stats['payoff_ratio']:.2f}</div></div>
            </div>
            <div class="buf-wrap">
                <div class="buf-hd">
                    <span>🛡️ <b>현금 버퍼 게이지</b> (<span id="cash-buf-pct">{cash_ratio:.1f}%</span> / 목표 10–15%)</span>
                    <span class="warn" id="cash-buf-txt">{cash_buf_msg}</span>
                </div>
                <div class="buf-track"><div class="buf-fill" id="cash-buf-fill" style="width:{buf_fill_pct}%;"></div></div>
            </div>
            <div id="realized-list">{realized_rows_html}</div>
        </div>

        <div class="card">
            <h2>💼 보유 8계좌 상세 평가 & 자산 비중</h2>
            <div style="width:210px;margin:0 auto 12px auto;"><canvas id="pfChart"></canvas></div>
            <div class="row"><span><b>RAM (DRAM 2X)</b> (<span id="h-ram-q">{ram['qty']:,}</span>주 · $<span id="h-ram-a">{ram['avg']:.4f}</span>)<br><span class="sub" id="h-ram-s">현재 ${ram['curr']:.2f} ({ram['session']})</span></span><span class="{cls_fn(ram['ret_pct'])}" id="h-ram-v" style="text-align:right;">{ram['ret_pct']:+.2f}%<br>{ram['eval_krw']//10000:,}만 ({ram['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>코스닥150레버리지</b> (<span id="h-kq-q">{kq['qty']:,}</span>주 · ₩{kq['avg']:,.0f})<br><span class="sub" id="h-kq-s">현재 ₩{kq['curr']:,.0f} ({kq['pct']:+.2f}%)</span></span><span class="{cls_fn(kq['ret_pct'])}" id="h-kq-v" style="text-align:right;">{kq['ret_pct']:+.2f}%<br>{kq['eval_krw']//10000:,}만 ({kq['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>오름테라퓨틱(계좌2)</b> ({or2_h['qty']:,}주 · ₩{or2_h['avg']:,.0f})<br><span class="sub" id="h-or2-s">현재 ₩{or2_h['curr']:,.0f} ({or2_h['pct']:+.2f}%)</span></span><span class="{cls_fn(or2_h['ret_pct'])}" id="h-or2-v" style="text-align:right;">{or2_h['ret_pct']:+.2f}%<br>{or2_h['eval_krw']//10000:,}만 ({or2_h['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>와이지-원</b> (<span id="h-yg-q">{yg['qty']:,}</span>주 · ₩{yg['avg']:,.0f})<br><span class="sub" id="h-yg-s">현재 ₩{yg['curr']:,.0f} ({yg['pct']:+.2f}%)</span></span><span class="{cls_fn(yg['ret_pct'])}" id="h-yg-v" style="text-align:right;">{yg['ret_pct']:+.2f}%<br>{yg['eval_krw']//10000:,}만 ({yg['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>버티브홀딩스 (VRT)</b> (<span id="h-vrt-q">{vrt['qty']:,}</span>주 · ${vrt['avg']:.2f})<br><span class="sub" id="h-vrt-s">현재 ${vrt['curr']:.2f} ({vrt['session']})</span></span><span class="{cls_fn(vrt['ret_pct'])}" id="h-vrt-v" style="text-align:right;">{vrt['ret_pct']:+.2f}%<br>{vrt['eval_krw']//10000:,}만 ({vrt['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>오킨스전자</b> (<span id="h-okins-q">{okins['qty']:,}</span>주 · ₩{okins['avg']:,.0f})<br><span class="sub" id="h-okins-s">현재 ₩{okins['curr']:,.0f} ({okins['pct']:+.2f}%)</span></span><span class="{cls_fn(okins['ret_pct'])}" id="h-okins-v" style="text-align:right;">{okins['ret_pct']:+.2f}%<br>{okins['eval_krw']//10000:,}만 ({okins['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>오름테라퓨틱(계좌1)</b> ({or1_h['qty']:,}주 · ₩{or1_h['avg']:,.0f})<br><span class="sub" id="h-or1-s">현재 ₩{or1_h['curr']:,.0f} ({or1_h['pct']:+.2f}%)</span></span><span class="{cls_fn(or1_h['ret_pct'])}" id="h-or1-v" style="text-align:right;">{or1_h['ret_pct']:+.2f}%<br>{or1_h['eval_krw']//10000:,}만 ({or1_h['pnl_krw']//10000:+,}만)</span></div>
            <div class="row"><span><b>크레도 (CRDO)</b> (<span id="h-crdo-q">{crdo['qty']:,}</span>주 · ${crdo['avg']:.2f})<br><span class="sub" id="h-crdo-s">현재 ${crdo['curr']:.2f} ({crdo['session']})</span></span><span class="{cls_fn(crdo['ret_pct'])}" id="h-crdo-v" style="text-align:right;">{crdo['ret_pct']:+.2f}%<br>{crdo['eval_krw']//10000:,}만 ({crdo['pnl_krw']//10000:+,}만)</span></div>
        </div>
        <div class="card"><h2>📰 최근 48시간 핵심 속보</h2>{news_html}</div>
    </div>

    <script>
        const WORKER_API_URL = "{worker_api_url}";

        function switchTab(panelId, btn) {{
            document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
            document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
            const panel = document.getElementById(panelId);
            if (panel) panel.classList.add('active');
            if (btn) btn.classList.add('active');
        }}

        const pfChart = new Chart(document.getElementById('pfChart'), {{
            type: 'doughnut',
            data: {{
                labels: ['반도체·AI(RAM·VRT·CRDO·오킨스)', '바이오(오름테라퓨틱)', '코스닥150레버리지', '와이지-원', '가용현금'],
                datasets: [{{
                    data: [{semi_eval//10000}, {bio_eval//10000}, {kq['eval_krw']//10000}, {yg['eval_krw']//10000}, {rem_cash//10000}],
                    backgroundColor: ['#38bdf8', '#c084fc', '#f87171', '#fbbf24', '#4ade80'],
                    borderWidth: 0
                }}]
            }},
            options: {{ plugins: {{ legend: {{ position: 'bottom', labels: {{ color: '#cbd5e1', font: {{ size: 11 }} }} }} }}, cutout: '62%' }}
        }});

        function fmtMan(v) {{
            const m = Math.round((v || 0) / 10000);
            return (m >= 0 ? "+" : "") + m.toLocaleString() + "만";
        }}
        function fmtSigned(v) {{
            const n = Math.round(v || 0);
            return (n >= 0 ? "+" : "") + n.toLocaleString();
        }}
        function fmtP(v, isUs) {{
            const n = Number(v || 0);
            return isUs ? "$" + n.toFixed(2) : "₩" + Math.round(n).toLocaleString();
        }}
        function setTxt(id, t) {{ const e = document.getElementById(id); if (e) e.textContent = t; }}
        function setHtml(id, h) {{ const e = document.getElementById(id); if (e) e.innerHTML = h; }}

        function updateSigCardDOM(keyId, m, priceHtml, retHtml, isUs) {{
            const wr = Number(m.willR != null ? m.willR : -50);
            const isHot = (m.rsi > 72 || wr >= -10);
            setHtml("q-score-" + keyId, m.blocks);
            setTxt("q-st-" + keyId, m.shortSt);
            const qt = document.getElementById("q-tile-" + keyId);
            if (qt) qt.className = "q-tile " + (m.alert ? "q-buy" : (isHot ? "q-hot" : "q-wait"));

            setHtml("sig-price-" + keyId, priceHtml);
            setHtml("sig-ret-" + keyId, retHtml);
            setTxt("sig-rsi-" + keyId, Number(m.rsi || 50).toFixed(1));
            const wrEl = document.getElementById("sig-wr-" + keyId);
            if (wrEl) {{
                wrEl.textContent = wr.toFixed(0);
                wrEl.style.color = wr <= -80 ? "#4ade80" : (wr >= -15 ? "#f87171" : "#f8fafc");
            }}
            setTxt("sig-disp-" + keyId, (m.disp >= 0 ? "+" : "") + Number(m.disp || 0).toFixed(1) + "%");
            setTxt("sig-pctb-" + keyId, Number(m.pctB || 0.5).toFixed(2));
            setTxt("sig-vol-" + keyId, Number(m.volRatio || 1).toFixed(1) + "배");
            if (m.flowSummary) setTxt("sig-flow-" + keyId, m.flowSummary);
            if (m.flowBadge) setTxt("sig-fbadge-" + keyId, m.flowBadge);
            if (m.adTrendTag) setTxt("sig-ad-" + keyId, m.adTrendTag);
            if (m.decayInfo && m.decayInfo.summary) setTxt("sig-decay-" + keyId, m.decayInfo.summary);

            const vbEl = document.getElementById("sig-vb-" + keyId);
            if (vbEl && m.vbTarget != null) {{
                vbEl.className = "lw-item" + (m.vbTriggered ? " lw-on" : "");
                vbEl.innerHTML = `⚡ 돌파가(k=${{m.vbK || 0.5}}): <b>${{fmtP(m.vbTarget, isUs)}}</b>`;
            }}
            const ooEl = document.getElementById("sig-oops-" + keyId);
            if (ooEl && m.oopsLine != null) {{
                ooEl.className = "lw-item" + (m.oopsTriggered ? " lw-on" : "");
                ooEl.innerHTML = `↩️ 웁스선: <b>${{fmtP(m.oopsLine, isUs)}}</b>`;
            }}

            const bar = document.getElementById("sig-bar-" + keyId);
            if (bar) {{
                bar.style.width = Math.round((m.score / 4) * 100) + "%";
                bar.style.background = m.alert ? "#4ade80" : (isHot ? "#f87171" : "#38bdf8");
            }}
            [["1", m.c1, "과매도"], ["2", m.c2, "지지선"], ["3", m.c3, "MACD↑"], ["4", m.c4, "실수급"]].forEach(([idx, on, lbl]) => {{
                const p = document.getElementById("sig-p" + idx + "-" + keyId);
                if (p) {{ p.className = "pill " + (on ? "pill-on" : "pill-off"); p.textContent = (on ? "🟢 " : "⚫ ") + lbl; }}
            }});
            const stxt = document.getElementById("sig-txt-" + keyId);
            if (stxt) {{ stxt.className = m.alert ? "pos" : (isHot ? "neg" : ""); stxt.textContent = m.sig; }}
            setTxt("sig-cash-" + keyId, "➔ " + m.cash);
        }}

        function renderRealizedLive(trades, rs) {{
            if (!rs) return;
            const payoff = Number(rs.payoffRatio || 0).toFixed(2);
            const netEl = document.getElementById("kpi-real-net");
            if (netEl) {{ netEl.textContent = fmtMan(rs.netPnlKrw) + " 원"; netEl.className = "kpi-val " + (rs.netPnlKrw >= 0 ? "pos" : "neg"); }}
            setTxt("kpi-real-sub", `승률 ${{rs.winRate}}% · 손익비 ${{payoff}}`);

            const krEl = document.getElementById("r-kr-pnl");
            if (krEl) {{ krEl.textContent = fmtMan(rs.krPnlKrw); krEl.className = rs.krPnlKrw >= 0 ? "pos" : "neg"; }}
            const usEl = document.getElementById("r-us-pnl");
            if (usEl) {{ usEl.textContent = fmtMan(rs.usPnlKrw); usEl.className = rs.usPnlKrw >= 0 ? "pos" : "neg"; }}
            setTxt("r-win-rate", rs.winRate + "%");
            setTxt("r-payoff", payoff);

            if (Array.isArray(trades) && trades.length) {{
                const rowsHtml = trades.slice(0, 15).map(tr => {{
                    const pnl = Math.round(tr.pnlKrw || 0);
                    const pCls = pnl >= 0 ? "pos" : "neg";
                    const mkt = tr.market === "US" ? "🇺🇸해외" : "🇰🇷국내";
                    let detail = tr.note || "확정 기록";
                    if (tr.qty > 0) {{
                        detail = tr.currency === "USD"
                            ? `${{tr.qty.toLocaleString()}}주 · $${{Number(tr.buyAvg).toFixed(2)}} ➔ $${{Number(tr.sellPrice).toFixed(2)}}`
                            : `${{tr.qty.toLocaleString()}}주 · ₩${{Math.round(tr.buyAvg).toLocaleString()}} ➔ ₩${{Math.round(tr.sellPrice).toLocaleString()}}`;
                    }}
                    const retStr = (typeof tr.retPct === "number") ? ` (${{tr.retPct >= 0 ? "+" : ""}}${{tr.retPct.toFixed(1)}}%)` : "";
                    return `<div class="row"><span><span class="badge" style="margin-left:0;margin-right:4px;">${{mkt}}</span><b>${{tr.name}}</b> <span class="sub">${{(tr.date || "").slice(2)}}</span><br><span class="sub">${{detail}}</span></span><span class="${{pCls}}" style="text-align:right;">${{pnl >= 0 ? "+" : ""}}${{pnl.toLocaleString()}}원<br><span class="sub" style="color:inherit;">${{fmtMan(pnl)}}${{retStr}}</span></span></div>`;
                }}).join("");
                setHtml("realized-list", rowsHtml);
            }}
        }}

        function renderCotLive(cot) {{
            if (!cot || !cot.ok) return;
            const zCls = cot.zone === "BULL" ? "cot-bull" : (cot.zone === "BEAR" ? "cot-bear" : "cot-neu");
            const bEl = document.getElementById("lw-cot-badge");
            if (bEl) {{ bEl.textContent = "🏦 " + cot.shortBadge; bEl.className = "lw-cot-tag " + zCls; }}
            setTxt("cot-badge-main", cot.badge);
            setTxt("cot-date", "기준일: " + cot.reportDate);
            const idxVal = Number(cot.cotIndex26w || 50);
            setTxt("cot-idx-txt", idxVal.toFixed(1) + "%");
            const dotEl = document.getElementById("cot-dot");
            if (dotEl) dotEl.style.left = Math.max(3, Math.min(97, Math.round(idxVal))) + "%";
            setTxt("cot-comm-net", fmtSigned(cot.commNet));
            const wowEl = document.getElementById("cot-comm-wow");
            if (wowEl) {{ wowEl.textContent = fmtSigned(cot.commWowDelta); wowEl.className = cot.commWowDelta >= 0 ? "pos" : "neg"; }}
            setTxt("cot-noncomm-net", fmtSigned(cot.nonCommNet));
            setTxt("cot-guide", "💡 " + cot.actionGuide);
        }}

        async function fetchLiveDashboard() {{
            if (!WORKER_API_URL) return;
            const btn = document.getElementById("btn-live-refresh");
            const badge = document.getElementById("live-status-badge");
            if (btn) btn.textContent = "⏳ 수신 중...";
            if (badge) badge.textContent = "⏳ V10.4b 실시간 동기화 중...";

            try {{
                const res = await fetch(WORKER_API_URL + "?mode=live&t=" + Date.now());
                const d = await res.json();

                setTxt("top-sync-text", "🟢 실시간: " + d.nowStr + " (₩" + d.krwRate.toFixed(1) + ")");
                setTxt("kpi-total-eval", Math.round(d.kpi.totalEvalKrw / 10000).toLocaleString() + "만 원");
                setTxt("kpi-total-sub", `주식 ${{Math.round(d.kpi.stockEvalKrw / 10000).toLocaleString()}}만 · 현금 ${{Math.round(d.kpi.remCashKrw / 10000).toLocaleString()}}만 (${{d.kpi.cashRatioPct.toFixed(1)}}%)`);

                const pnlEl = document.getElementById("kpi-total-pnl");
                if (pnlEl) {{ pnlEl.textContent = fmtMan(d.kpi.totalPnlKrw) + " 원"; pnlEl.className = "kpi-val " + (d.kpi.totalPnlKrw >= 0 ? "pos" : "neg"); }}
                setTxt("kpi-total-pnl-sub", "주식 수익률 " + (d.kpi.stockRetPct >= 0 ? "+" : "") + d.kpi.stockRetPct.toFixed(2) + "%");
                setTxt("kpi-tax-val", Math.round(d.taxInfo.remainingFree / 10000).toLocaleString() + "만 원");
                setTxt("kpi-tax-sub", `예상 양도세 ${{Math.round(d.taxInfo.estTax / 10000)}}만 (해외순익 ${{fmtMan(d.taxInfo.netGain)}})`);

                const cPct = Number(d.kpi.cashRatioPct || 0);
                setTxt("q-cash-pct", cPct.toFixed(1) + "%");
                setTxt("q-cash-man", Math.round(d.kpi.remCashKrw / 10000).toLocaleString() + "만 원");
                setTxt("cash-buf-pct", cPct.toFixed(1) + "%");
                const bfEl = document.getElementById("cash-buf-fill");
                if (bfEl) bfEl.style.width = Math.min(100, Math.round((cPct / 15) * 100)) + "%";
                const needMan = Math.max(0, Math.round((d.kpi.totalEvalKrw * 0.10 - d.kpi.remCashKrw) / 10000));
                setTxt("cash-buf-txt", cPct >= 10 ? "🟢 권장 버퍼(10–15%) 충족 중" : `⚠️ 10% 기준 +${{needMan.toLocaleString()}}만 원 추가 확보 권장`);

                if (d.cycleInfo) {{
                    setTxt("lw-cycle-short", d.cycleInfo.shortLine);
                    setTxt("cyc-dec-tag", d.cycleInfo.decennialTag);
                    setTxt("cyc-pres-tag", d.cycleInfo.presTag);
                    setTxt("cyc-dec-note", "💡 " + d.cycleInfo.decennialNote);
                    setTxt("cyc-sn-badge", d.cycleInfo.seasonBadge);
                    setTxt("cyc-sn-desc", d.cycleInfo.seasonDesc);
                }}

                if (d.cotInfo) renderCotLive(d.cotInfo);

                if (d.state && d.realizedStats) {{
                    renderRealizedLive(d.state.realizedTrades, d.realizedStats);
                }}

                d.semiPeers.forEach((sp, idx) => {{
                    const pEl = document.getElementById("semi-pct-" + idx);
                    if (pEl) {{ pEl.textContent = (sp.pct >= 0 ? "+" : "") + sp.pct.toFixed(2) + "%"; pEl.className = sp.pct >= 0 ? "pos" : "neg"; }}
                    setTxt("semi-val-" + idx, sp.pStr);
                }});

                const s = d.stocks;
                if (d.focusOkins) {{
                    const okRetEl = document.getElementById("ok-ret");
                    if (okRetEl) {{ okRetEl.textContent = (s.okins.retPct >= 0 ? "+" : "") + s.okins.retPct.toFixed(2) + "%"; okRetEl.className = s.okins.retPct >= 0 ? "pos" : "neg"; }}
                    setTxt("ok-stop", "🛡️스탑 ₩" + d.focusOkins.stopKrw.toLocaleString());
                    setTxt("ok-curr", "현재 ₩" + Math.round(s.okins.price).toLocaleString());
                    setTxt("ok-target", "🎯1차익절 ₩" + d.focusOkins.targetKrw.toLocaleString());
                    const fEl = document.getElementById("ok-fill"), dEl = document.getElementById("ok-dot");
                    if (fEl) fEl.style.width = d.focusOkins.posPct + "%";
                    if (dEl) dEl.style.left = d.focusOkins.posPct + "%";
                }}

                updateSigCardDOM("okins", s.okins, `<span class="sub">₩${{Math.round(s.okins.price).toLocaleString()}} (${{(s.okins.pct>=0?'+':'') + s.okins.pct.toFixed(2)}}%)</span>`, `<span class="${{s.okins.retPct>=0?'pos':'neg'}}">${{(s.okins.retPct>=0?'+':'') + s.okins.retPct.toFixed(2)}}%</span>`, false);
                updateSigCardDOM("ram", s.ram, `<span class="badge">${{s.ram.session}}</span> <span class="sub">$${{s.ram.price.toFixed(2)}} (${{(s.ram.pct>=0?'+':'') + s.ram.pct.toFixed(2)}}%)</span>`, `<span class="${{s.ram.retPct>=0?'pos':'neg'}}">${{s.ram.retPct.toFixed(1)}}%</span>`, true);
                updateSigCardDOM("vrt", s.vrt, `<span class="badge">${{s.vrt.session}}</span> <span class="sub">$${{s.vrt.price.toFixed(2)}} (${{(s.vrt.pct>=0?'+':'') + s.vrt.pct.toFixed(2)}}%)</span>`, `<span class="${{s.vrt.retPct>=0?'pos':'neg'}}">${{s.vrt.retPct.toFixed(1)}}%</span>`, true);
                updateSigCardDOM("crdo", s.crdo, `<span class="badge">${{s.crdo.session}}</span> <span class="sub">$${{s.crdo.price.toFixed(2)}} (${{(s.crdo.pct>=0?'+':'') + s.crdo.pct.toFixed(2)}}%)</span>`, `<span class="${{s.crdo.retPct>=0?'pos':'neg'}}">${{s.crdo.retPct.toFixed(1)}}%</span>`, true);
                updateSigCardDOM("kq", s.kq, `<span class="sub">₩${{Math.round(s.kq.price).toLocaleString()}} (${{(s.kq.pct>=0?'+':'') + s.kq.pct.toFixed(2)}}%)</span>`, `<span class="${{s.kq.retPct>=0?'pos':'neg'}}">${{s.kq.retPct.toFixed(1)}}%</span>`, false);
                updateSigCardDOM("yg", s.yg, `<span class="sub">₩${{Math.round(s.yg.price).toLocaleString()}} (${{(s.yg.pct>=0?'+':'') + s.yg.pct.toFixed(2)}}%)</span>`, `<span class="${{s.yg.retPct>=0?'pos':'neg'}}">${{s.yg.retPct.toFixed(1)}}%</span>`, false);
                updateSigCardDOM("or1", s.or1, `<span class="sub">₩${{Math.round(s.or1.price).toLocaleString()}} (${{(s.or1.pct>=0?'+':'') + s.or1.pct.toFixed(2)}}%)</span>`, `<span class="${{s.or2.retPct>=0?'pos':'neg'}}">${{s.or2.retPct.toFixed(1)}}%</span>`, false);

                const updHold = (k, obj, isUsd) => {{
                    setTxt("h-" + k + "-q", obj.qty.toLocaleString());
                    setTxt("h-" + k + "-s", isUsd ? `현재 $${{obj.price.toFixed(2)}} (${{obj.session}})` : `현재 ₩${{Math.round(obj.price).toLocaleString()}} (${{(obj.pct>=0?'+':'') + obj.pct.toFixed(2)}}%)`);
                    const vEl = document.getElementById("h-" + k + "-v");
                    if (vEl) {{
                        vEl.className = obj.retPct >= 0 ? "pos" : "neg";
                        vEl.innerHTML = `${{(obj.retPct>=0?'+':'') + obj.retPct.toFixed(2)}}%<br>${{Math.round(obj.evalKrw/10000).toLocaleString()}}만 (${{fmtMan(obj.pnlKrw)}})`;
                    }}
                }};
                updHold("ram", s.ram, true); updHold("vrt", s.vrt, true); updHold("crdo", s.crdo, true);
                updHold("kq", s.kq, false); updHold("okins", s.okins, false);
                updHold("yg", s.yg, false); updHold("or1", s.or1, false);
                updHold("or2", s.or2, false);

                pfChart.data.datasets[0].data = [
                    Math.round(d.kpi.semiEvalKrw / 10000),
                    Math.round(d.kpi.bioEvalKrw / 10000),
                    Math.round(d.kpi.kqEvalKrw / 10000),
                    Math.round(d.kpi.ygEvalKrw / 10000),
                    Math.round(d.kpi.remCashKrw / 10000)
                ];
                pfChart.update();
                if (badge) badge.textContent = "🟢 V10.4b LIVE 동기화 완료";
            }} catch (e) {{
                if (badge) badge.textContent = "⚪ 스냅샷 표시 중";
            }} finally {{
                if (btn) btn.textContent = "🔄 실시간 새로고침";
            }}
        }}

        window.addEventListener("DOMContentLoaded", () => {{
            fetchLiveDashboard();
            setInterval(fetchLiveDashboard, 60000);
        }});
    </script>
</body>
</html>"""

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)

    stocks_info = [
        {"name": f"KR 오킨스전자 ({okins['qty']:,}주)", "price_str": f"₩{okins['curr']:,.0f} ({okins['pct']:+.2f}%)", "my_ret": okins["ret_pct"], "m": okins, "color": "#2dd4bf", "is_us": False},
        {"name": f"US RAM ({ram['qty']:,}주)", "price_str": f"${ram['curr']:.2f} ({ram['pct']:+.2f}%) {ram['session']}", "my_ret": ram["ret_pct"], "m": ram, "color": "#38bdf8", "is_us": True},
        {"name": f"US 버티브 VRT ({vrt['qty']}주)", "price_str": f"${vrt['curr']:.2f} ({vrt['pct']:+.2f}%) {vrt['session']}", "my_ret": vrt["ret_pct"], "m": vrt, "color": "#60a5fa", "is_us": True},
        {"name": f"US 크레도 CRDO ({crdo['qty']}주)", "price_str": f"${crdo['curr']:.2f} ({crdo['pct']:+.2f}%) {crdo['session']}", "my_ret": crdo["ret_pct"], "m": crdo, "color": "#f472b6", "is_us": True},
        {"name": f"KR 코스닥레버 ({kq['qty']:,}주)", "price_str": f"₩{kq['curr']:,.0f} ({kq['pct']:+.2f}%)", "my_ret": kq["ret_pct"], "m": kq, "color": "#f87171", "is_us": False},
        {"name": f"KR 와이지-원 ({yg['qty']:,}주)", "price_str": f"₩{yg['curr']:,.0f} ({yg['pct']:+.2f}%)", "my_ret": yg["ret_pct"], "m": yg, "color": "#fbbf24", "is_us": False},
        {"name": f"KR 오름테라 ({or1_h['qty'] + or2_h['qty']:,}주)", "price_str": f"₩{or1_h['curr']:,.0f} ({or1_h['pct']:+.2f}%)", "my_ret": or2_h["ret_pct"], "m": or1_h, "color": "#c084fc", "is_us": False}
    ]

    img_path = "dashboard_card.png"
    try:
        generate_dashboard_png(img_path, now_str, krw_p, kpi, tax_info, r_stats, cycle_info, cot_info, semi_peers, stocks_info, img_events)
    except Exception as e:
        print("PNG generation error:", e)

    today_str = now_kst.strftime("%Y-%m-%d")
    curr_hour = now_kst.hour
    slot = "AM" if (7 <= curr_hour <= 11) else ("PM" if (21 <= curr_hour <= 23 or curr_hour == 0) else "")
    slot_key = f"{today_str}_{slot}" if slot else ""

    last_sent = ""
    if os.path.exists("last_sent.txt"):
        with open("last_sent.txt", "r", encoding="utf-8") as lf:
            last_sent = lf.read().strip()

    is_manual_run = (EVENT_NAME == "workflow_dispatch")
    is_scheduled_slot = (not is_manual_run) and (slot != "") and (last_sent != slot_key)
    is_quiet_hour = QUIET_NIGHT_MODE and (1 <= curr_hour <= 6)
    any_buy_alert = any([ram["alert"], vrt["alert"], crdo["alert"], kq["alert"], okins["alert"], yg["alert"], or1_h["alert"]]) and not is_quiet_hour

    if TOKEN and CHAT_ID and (is_scheduled_slot or is_manual_run or any_buy_alert):
        semi_tg_str = " | ".join([f"<b>{sp['name']}</b> {sp['pct']:+.1f}%" for sp in semi_peers])
        header_prefix = "🚨 <b>[긴급 돌파·웁스·수급 포착!]</b>\n" if (any_buy_alert and not is_scheduled_slot and not is_manual_run) else ""
        caption_msg = (
            f"{header_prefix}🛡️ <b>[V10.4b COT·래리 윌리엄스 마스터 브리핑]</b>\n"
            f"⏰ {now_str} | 환율 ₩{krw_p:,.1f}\n"
            f"🧭 {cycle_info['shortLine']}\n"
            f"🏦 나스닥 COT: <b>{cot_info['badge']}</b> ({cot_info['reportDate']})\n"
            f"💰 총자산: <b>{total_eval//10000:,}만</b> (현금 {rem_cash//10000:,}만 · {cash_ratio:.1f}%)\n"
            f"⚡ 반도체: {semi_tg_str}"
        )

        inline_kb = {
            "inline_keyboard": [
                [{"text": "📊 V10.4b 3-Tab 웹 관제탑 (COT 반영)", "url": DASHBOARD_URL}]
            ]
        }

        sent_ok = False
        if os.path.exists(img_path):
            try:
                with open(img_path, "rb") as photo_file:
                    resp = requests.post(
                        f"https://api.telegram.org/bot{TOKEN}/sendPhoto",
                        data={"chat_id": CHAT_ID, "caption": caption_msg, "parse_mode": "HTML", "reply_markup": json.dumps(inline_kb)},
                        files={"photo": photo_file},
                        timeout=15
                    )
                    sent_ok = (resp.status_code == 200)
            except Exception:
                sent_ok = False

        if not sent_ok:
            requests.post(
                f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                json={"chat_id": CHAT_ID, "text": caption_msg, "parse_mode": "HTML", "disable_web_page_preview": True, "reply_markup": inline_kb},
                timeout=10
            )

        if is_scheduled_slot and not is_manual_run:
            with open("last_sent.txt", "w", encoding="utf-8") as lf:
                lf.write(slot_key)

if __name__ == "__main__":
    main()

import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime
from openai import OpenAI
import pdfplumber
import io
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests
import zipfile
import xml.etree.ElementTree as ET
import os

st.set_page_config(page_title="국내 주식 대시보드", page_icon="📈", layout="wide")

STOCKS = {
    "삼성전자": "005930.KS",
    "SK하이닉스": "000660.KS",
    "LG에너지솔루션": "373220.KS",
    "삼성바이오로직스": "207940.KS",
    "현대차": "005380.KS",
    "POSCO홀딩스": "005490.KS",
    "카카오": "035720.KS",
    "네이버": "035420.KS",
    "셀트리온": "068270.KS",
    "기아": "000270.KS",
}

st.title("📈 국내 주식 대시보드")
st.markdown("---")

# 사이드바 설정
with st.sidebar:
    st.header("⚙️ 설정")
    selected_stocks = st.multiselect(
        "종목 선택",
        options=list(STOCKS.keys()),
        default=list(STOCKS.keys()),
    )
    period_options = {"1개월": "1mo", "3개월": "3mo", "6개월": "6mo", "1년": "1y", "2년": "2y"}
    selected_period_label = st.selectbox("기간 선택", options=list(period_options.keys()), index=2)
    selected_period = period_options[selected_period_label]

    st.markdown("---")
    st.subheader("🤖 AI 챗봇 설정")
    api_key_input = st.text_input(
        "OpenAI API Key",
        type="password",
        placeholder="sk-...",
        help="gpt-4o-mini 사용을 위한 OpenAI API 키를 입력하세요.",
    )
    if api_key_input:
        st.success("API 키가 입력되었습니다.")
    else:
        st.info("API 키를 입력하면 AI 챗봇을 사용할 수 있습니다.")

    st.markdown("---")
    st.subheader("📄 PDF 업로드")
    uploaded_pdf = st.file_uploader(
        "PDF 파일을 업로드하면 내용을 기반으로 질문할 수 있습니다.",
        type=["pdf"],
        help="최대 10MB, 텍스트 기반 PDF 권장",
    )
    if uploaded_pdf:
        st.success(f"{uploaded_pdf.name} 업로드 완료")

    st.markdown("---")
    st.subheader("🏛️ OpenDART 설정")
    dart_api_key = st.text_input(
        "OpenDART API Key",
        type="password",
        placeholder="발급받은 API 키 입력",
        help="https://opendart.fss.or.kr 에서 무료 발급",
    )
    if dart_api_key:
        st.success("DART API 키가 입력되었습니다.")

    st.markdown("---")
    st.subheader("📧 이메일 설정")
    smtp_sender = st.text_input(
        "발신자 Gmail 계정",
        placeholder="example@gmail.com",
        help="Gmail 계정을 입력하세요.",
    )
    smtp_app_password = st.text_input(
        "앱 비밀번호",
        type="password",
        placeholder="xxxx xxxx xxxx xxxx",
        help="Google 계정 > 보안 > 2단계 인증 > 앱 비밀번호에서 발급",
    )
    smtp_recipient = st.text_input(
        "수신자 이메일",
        placeholder="recipient@example.com",
    )
    if smtp_sender and smtp_app_password and smtp_recipient:
        st.success("이메일 설정 완료")

    st.markdown("---")
    st.caption("데이터 출처: Yahoo Finance")

if not selected_stocks:
    st.warning("종목을 1개 이상 선택해주세요.")
    st.stop()

# 데이터 로드
@st.cache_data(ttl=300)
def load_data(tickers: dict, period: str):
    data = {}
    info_data = []
    for name, ticker in tickers.items():
        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period=period)
            if not hist.empty:
                data[name] = hist
                current_price = hist["Close"].iloc[-1]
                prev_price = hist["Close"].iloc[-2] if len(hist) > 1 else current_price
                change = current_price - prev_price
                change_pct = (change / prev_price) * 100
                info_data.append({
                    "종목명": name,
                    "티커": ticker,
                    "현재가": f"{current_price:,.0f}",
                    "전일대비": f"{change:+,.0f}",
                    "등락률": f"{change_pct:+.2f}%",
                    "거래량": f"{hist['Volume'].iloc[-1]:,.0f}",
                    "52주 최고": f"{hist['High'].max():,.0f}",
                    "52주 최저": f"{hist['Low'].min():,.0f}",
                    "_change_pct": change_pct,
                    "_current_price": current_price,
                    "_change": change,
                })
        except Exception as e:
            st.warning(f"{name} 데이터 로드 실패: {e}")
    return data, pd.DataFrame(info_data)

with st.spinner("주식 데이터를 불러오는 중..."):
    selected_tickers = {k: STOCKS[k] for k in selected_stocks}
    hist_data, summary_df = load_data(selected_tickers, selected_period)

# 요약 카드
st.subheader("📊 종목 현황")
cols = st.columns(min(5, len(selected_stocks)))
for i, row in summary_df.iterrows():
    col = cols[i % len(cols)]
    pct = row["_change_pct"]
    color = "🔴" if pct < 0 else "🟢" if pct > 0 else "⚪"
    with col:
        st.metric(
            label=f"{color} {row['종목명']}",
            value=f"₩{row['현재가']}",
            delta=row["등락률"],
        )

st.markdown("---")

# 상세 테이블
st.subheader("📋 종목 상세 정보")
display_df = summary_df.drop(columns=["_change_pct", "_current_price", "_change"])
st.dataframe(display_df, use_container_width=True, hide_index=True)

st.markdown("---")

# 주가 차트
st.subheader("📉 주가 추이")
tab1, tab2 = st.tabs(["종목별 차트", "전체 비교 (정규화)"])

with tab1:
    chart_cols = st.columns(2)
    for i, (name, hist) in enumerate(hist_data.items()):
        with chart_cols[i % 2]:
            fig = go.Figure()
            fig.add_trace(go.Candlestick(
                x=hist.index,
                open=hist["Open"],
                high=hist["High"],
                low=hist["Low"],
                close=hist["Close"],
                name=name,
                increasing_line_color="#ef5350",
                decreasing_line_color="#1976d2",
            ))
            fig.update_layout(
                title=name,
                xaxis_rangeslider_visible=False,
                height=300,
                margin=dict(l=10, r=10, t=40, b=10),
            )
            st.plotly_chart(fig, use_container_width=True)

with tab2:
    fig2 = go.Figure()
    for name, hist in hist_data.items():
        normalized = hist["Close"] / hist["Close"].iloc[0] * 100
        fig2.add_trace(go.Scatter(
            x=hist.index,
            y=normalized,
            mode="lines",
            name=name,
        ))
    fig2.update_layout(
        title="기준일 대비 수익률 (%) — 시작일=100",
        yaxis_title="상대 수익률",
        height=500,
        hovermode="x unified",
    )
    st.plotly_chart(fig2, use_container_width=True)

st.markdown("---")

# 거래량 차트
st.subheader("📦 최근 거래량 비교")
vol_data = {name: hist["Volume"].iloc[-1] for name, hist in hist_data.items()}
vol_df = pd.DataFrame(list(vol_data.items()), columns=["종목명", "거래량"])
vol_df = vol_df.sort_values("거래량", ascending=True)

fig3 = px.bar(vol_df, x="거래량", y="종목명", orientation="h", title="최근 거래일 거래량")
fig3.update_layout(height=400)
st.plotly_chart(fig3, use_container_width=True)

st.markdown("---")

# ── 기업 뉴스 ────────────────────────────────────────────────────────────────
st.subheader("📰 기업 관련 뉴스")

@st.cache_data(ttl=600)
def load_news(tickers: dict) -> dict:
    news_map = {}
    for name, ticker in tickers.items():
        try:
            stock = yf.Ticker(ticker)
            items = stock.news or []
            parsed = []
            for item in items[:8]:
                content = item.get("content", {})
                title = content.get("title", item.get("title", "제목 없음"))
                summary = content.get("summary", "")
                pub_date = content.get("pubDate", "")
                provider = content.get("provider", {}).get("displayName", "") if isinstance(content.get("provider"), dict) else ""
                # URL 추출
                click_url = ""
                canonical = content.get("canonicalUrl", {})
                if isinstance(canonical, dict):
                    click_url = canonical.get("url", "")
                if not click_url:
                    click_url = item.get("link", item.get("url", ""))
                if title and title != "제목 없음":
                    parsed.append({
                        "title": title,
                        "summary": summary,
                        "pub_date": pub_date[:10] if pub_date else "",
                        "provider": provider,
                        "url": click_url,
                    })
            news_map[name] = parsed
        except Exception:
            news_map[name] = []
    return news_map

with st.spinner("뉴스를 불러오는 중..."):
    news_data = load_news(selected_tickers)

# 종목 선택 탭
news_stock_options = [n for n in selected_stocks if news_data.get(n)]
if not news_stock_options:
    st.info("현재 뉴스를 가져올 수 없습니다.")
else:
    news_tabs = st.tabs(news_stock_options)
    for tab, name in zip(news_tabs, news_stock_options):
        with tab:
            articles = news_data[name]
            if not articles:
                st.info("뉴스가 없습니다.")
            else:
                for article in articles:
                    with st.container():
                        col_main, col_meta = st.columns([4, 1])
                        with col_main:
                            if article["url"]:
                                st.markdown(f"**[{article['title']}]({article['url']})**")
                            else:
                                st.markdown(f"**{article['title']}**")
                            if article["summary"]:
                                st.caption(article["summary"][:200] + ("..." if len(article["summary"]) > 200 else ""))
                        with col_meta:
                            if article["pub_date"]:
                                st.caption(article["pub_date"])
                            if article["provider"]:
                                st.caption(article["provider"])
                        st.divider()

st.markdown("---")

# ── OpenDART 공시 정보 ────────────────────────────────────────────────────────
st.subheader("🏛️ 기업 공시 정보 (OpenDART)")

# 종목명 → corp_code 매핑 (corpcode.csv 우선, 없으면 DART API로 다운로드)
CORP_CODE_CSV = os.path.join(os.path.dirname(__file__), "corpcode.csv")

# 수동 매핑 (corpcode.csv 없을 때 폴백)
MANUAL_CORP_CODES = {
    "삼성전자":       "00126380",
    "SK하이닉스":     "00164779",
    "LG에너지솔루션": "01426955",
    "삼성바이오로직스":"00860038",
    "현대차":         "00164742",
    "POSCO홀딩스":    "00019539",
    "카카오":         "00918444",
    "네이버":         "00266961",
    "셀트리온":       "00421045",
    "기아":           "00164783",
}

@st.cache_data(ttl=86400, show_spinner=False)
def load_corp_codes_from_dart(api_key: str) -> dict:
    """DART API에서 corpcode.zip 다운로드 후 파싱 → {회사명: corp_code}"""
    url = f"https://opendart.fss.or.kr/api/corpCode.xml?crtfc_key={api_key}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
        xml_data = z.read("CORPCODE.xml")
    root = ET.fromstring(xml_data)
    mapping = {}
    for item in root.findall("list"):
        name = item.findtext("corp_name", "").strip()
        code = item.findtext("corp_code", "").strip()
        if name and code:
            mapping[name] = code
    return mapping

def get_corp_code(stock_name: str, dart_key: str) -> str | None:
    # 1) corpcode.csv 파일
    if os.path.exists(CORP_CODE_CSV):
        try:
            df = pd.read_csv(CORP_CODE_CSV, dtype=str)
            # 컬럼명 유연하게 처리
            name_col = next((c for c in df.columns if "name" in c.lower() or "corp" in c.lower()), df.columns[0])
            code_col = next((c for c in df.columns if "code" in c.lower()), df.columns[1])
            row = df[df[name_col].str.contains(stock_name, na=False)]
            if not row.empty:
                return str(row.iloc[0][code_col]).zfill(8)
        except Exception:
            pass
    # 2) DART API 다운로드
    if dart_key:
        try:
            all_codes = load_corp_codes_from_dart(dart_key)
            if stock_name in all_codes:
                return all_codes[stock_name]
        except Exception:
            pass
    # 3) 수동 매핑 폴백
    return MANUAL_CORP_CODES.get(stock_name)

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_disclosures(corp_code: str, api_key: str, bgn_de: str, end_de: str, pblntf_ty: str = "A") -> list:
    """DART 공시 목록 조회"""
    url = "https://opendart.fss.or.kr/api/list.json"
    params = {
        "crtfc_key": api_key,
        "corp_code": corp_code,
        "bgn_de": bgn_de,
        "end_de": end_de,
        "pblntf_ty": pblntf_ty,
        "page_count": 20,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") == "000":
        return data.get("list", [])
    return []

PBLNTF_OPTIONS = {
    "정기공시 (A)": "A",
    "주요사항보고 (B)": "B",
    "발행공시 (C)": "C",
    "지분공시 (D)": "D",
    "기타공시 (E)": "E",
    "외부감사관련 (F)": "F",
    "펀드공시 (H)": "H",
    "자산유동화 (I)": "I",
    "거래소공시 (J)": "J",
    "공정위공시 (K)": "K",
}

if not dart_api_key:
    st.info("사이드바에서 OpenDART API 키를 입력하면 공시 정보를 조회할 수 있습니다.")
    with st.expander("📋 OpenDART API 키 발급 방법"):
        st.markdown("""
1. [OpenDART](https://opendart.fss.or.kr) 접속 후 회원가입
2. **인증키 신청/관리** 메뉴에서 API 키 발급 (무료)
3. 발급된 키를 사이드바에 입력
""")
else:
    dart_col1, dart_col2, dart_col3 = st.columns([2, 2, 2])
    with dart_col1:
        dart_stock = st.selectbox("조회 종목", options=selected_stocks, key="dart_stock")
    with dart_col2:
        dart_bgn = st.date_input("시작일", value=pd.Timestamp.now() - pd.DateOffset(months=3), key="dart_bgn")
    with dart_col3:
        dart_pblntf = st.selectbox("공시 유형", options=list(PBLNTF_OPTIONS.keys()), key="dart_pblntf")

    dart_end = datetime.now().date()

    if st.button("🔍 공시 조회", use_container_width=True):
        corp_code = get_corp_code(dart_stock, dart_api_key)
        if not corp_code:
            st.error(f"{dart_stock}의 corp_code를 찾을 수 없습니다.")
        else:
            with st.spinner(f"{dart_stock} 공시 정보를 불러오는 중..."):
                try:
                    disclosures = fetch_disclosures(
                        corp_code,
                        dart_api_key,
                        dart_bgn.strftime("%Y%m%d"),
                        dart_end.strftime("%Y%m%d"),
                        PBLNTF_OPTIONS[dart_pblntf],
                    )
                    if not disclosures:
                        st.info("조회된 공시가 없습니다.")
                    else:
                        st.success(f"총 {len(disclosures)}건의 공시를 조회했습니다.")
                        for d in disclosures:
                            rcept_no = d.get("rcept_no", "")
                            dart_url = f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
                            with st.container():
                                c1, c2 = st.columns([5, 1])
                                with c1:
                                    st.markdown(f"**[{d.get('report_nm', '')}]({dart_url})**")
                                    st.caption(
                                        f"제출인: {d.get('flr_nm', '')} | "
                                        f"접수번호: {rcept_no} | "
                                        f"비고: {d.get('rm', '-')}"
                                    )
                                with c2:
                                    st.caption(d.get("rcept_dt", "")[:4] + "-" +
                                               d.get("rcept_dt", "")[4:6] + "-" +
                                               d.get("rcept_dt", "")[6:])
                                st.divider()
                except requests.HTTPError as e:
                    st.error(f"API 오류: {e}")
                except Exception as e:
                    st.error(f"공시 조회 실패: {e}")

st.markdown("---")

# ── 보고서 생성 & 이메일 발송 ───────────────────────────────────────────────
st.subheader("📨 보고서 생성 및 이메일 발송")

def build_html_report(summary: pd.DataFrame, hist_map: dict, news_map: dict, period_label: str) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 종목 현황 행
    rows_html = ""
    for _, row in summary.iterrows():
        pct = row["_change_pct"]
        color = "#c0392b" if pct < 0 else "#27ae60" if pct > 0 else "#555"
        rows_html += f"""
        <tr>
          <td>{row['종목명']}</td>
          <td>{row['티커']}</td>
          <td style="text-align:right">₩{row['현재가']}</td>
          <td style="text-align:right;color:{color}">{row['등락률']}</td>
          <td style="text-align:right">{row['거래량']}</td>
          <td style="text-align:right">₩{row['52주 최고']}</td>
          <td style="text-align:right">₩{row['52주 최저']}</td>
        </tr>"""

    # 수익률 상위 3개
    perf = []
    for name, hist in hist_map.items():
        if len(hist) >= 2:
            ret = (hist["Close"].iloc[-1] / hist["Close"].iloc[0] - 1) * 100
            perf.append((name, ret))
    perf.sort(key=lambda x: x[1], reverse=True)
    top_html = "".join(
        f'<li><b>{n}</b>: <span style="color:{"#c0392b" if r < 0 else "#27ae60"}">{r:+.2f}%</span></li>'
        for n, r in perf
    )

    # 뉴스
    news_html = ""
    for name, articles in news_map.items():
        if articles:
            items_html = ""
            for a in articles[:4]:
                link = f'<a href="{a["url"]}" style="color:#2980b9">{a["title"]}</a>' if a["url"] else a["title"]
                summary_text = f'<br><small style="color:#666">{a["summary"][:200]}</small>' if a["summary"] else ""
                items_html += f'<li style="margin-bottom:8px">{link} <small style="color:#aaa">({a["pub_date"]})</small>{summary_text}</li>'
            news_html += f'<h4 style="color:#2c3e50;margin-top:16px">{name}</h4><ul>{items_html}</ul>'

    return f"""<!DOCTYPE html>
<html lang="ko">
<head><meta charset="UTF-8">
<style>
  body {{ font-family: 'Apple SD Gothic Neo', Arial, sans-serif; color: #333; max-width: 800px; margin: auto; padding: 20px; }}
  h1 {{ color: #1a252f; border-bottom: 2px solid #2980b9; padding-bottom: 8px; }}
  h2 {{ color: #2c3e50; margin-top: 32px; }}
  table {{ border-collapse: collapse; width: 100%; margin-top: 12px; font-size: 14px; }}
  th {{ background: #2c3e50; color: white; padding: 8px 12px; text-align: left; }}
  td {{ padding: 7px 12px; border-bottom: 1px solid #eee; }}
  tr:hover {{ background: #f8f9fa; }}
  .footer {{ margin-top: 40px; font-size: 12px; color: #aaa; border-top: 1px solid #eee; padding-top: 12px; }}
</style>
</head>
<body>
  <h1>📈 국내 주식 분석 보고서</h1>
  <p>생성일시: <b>{now}</b> &nbsp;|&nbsp; 조회기간: <b>{period_label}</b></p>

  <h2>📊 종목 현황</h2>
  <table>
    <tr><th>종목명</th><th>티커</th><th>현재가</th><th>등락률</th><th>거래량</th><th>52주 최고</th><th>52주 최저</th></tr>
    {rows_html}
  </table>

  <h2>🏆 기간 수익률 순위</h2>
  <ol>{top_html}</ol>

  <h2>📰 최근 기업 뉴스</h2>
  {news_html if news_html else "<p>수집된 뉴스가 없습니다.</p>"}

  <div class="footer">본 보고서는 Yahoo Finance 데이터를 기반으로 자동 생성되었습니다. 투자 판단의 참고 자료로만 활용하세요.</div>
</body>
</html>"""

def send_email(sender: str, app_password: str, recipient: str, subject: str, html_body: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = recipient
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, app_password)
        server.sendmail(sender, recipient, msg.as_string())

email_ready = smtp_sender and smtp_app_password and smtp_recipient

if not email_ready:
    st.info("사이드바에서 Gmail 계정, 앱 비밀번호, 수신자 이메일을 모두 입력하면 보고서를 발송할 수 있습니다.")
    with st.expander("📋 Gmail 앱 비밀번호 발급 방법"):
        st.markdown("""
1. [Google 계정](https://myaccount.google.com) 접속
2. **보안** 탭 → **2단계 인증** 활성화 (필수)
3. **앱 비밀번호** 검색 → 앱 선택: `기타(직접 입력)` → 이름 입력 후 생성
4. 생성된 16자리 비밀번호를 사이드바에 입력
""")
else:
    col_prev, col_send = st.columns([1, 1])

    with col_prev:
        if st.button("📄 보고서 미리보기", use_container_width=True):
            html_report = build_html_report(summary_df, hist_data, news_data, selected_period_label)
            st.components.v1.html(html_report, height=600, scrolling=True)

    with col_send:
        if st.button("📨 이메일 발송", type="primary", use_container_width=True):
            with st.spinner("보고서를 생성하고 발송하는 중..."):
                try:
                    html_report = build_html_report(summary_df, hist_data, news_data, selected_period_label)
                    subject = f"[주식 보고서] 국내 주요 종목 분석 — {datetime.now().strftime('%Y-%m-%d')}"
                    send_email(smtp_sender, smtp_app_password, smtp_recipient, subject, html_report)
                    st.success(f"✅ 보고서가 **{smtp_recipient}** 으로 발송되었습니다!")
                except smtplib.SMTPAuthenticationError:
                    st.error("인증 실패: Gmail 계정과 앱 비밀번호를 확인해주세요.")
                except smtplib.SMTPException as e:
                    st.error(f"SMTP 오류: {e}")
                except Exception as e:
                    st.error(f"발송 실패: {e}")

st.markdown("---")

# ── AI 챗봇 ──────────────────────────────────────────────────────────────────
st.subheader("🤖 AI 주식 분석 챗봇")

def extract_pdf_text(file) -> str:
    pages = []
    with pdfplumber.open(io.BytesIO(file.read())) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages.append(text.strip())
    return "\n\n".join(pages)

def build_stock_context(summary: pd.DataFrame, hist_map: dict, period_label: str) -> str:
    lines = [
        f"오늘 날짜: {datetime.now().strftime('%Y-%m-%d')}",
        f"조회 기간: {period_label}",
        "",
        "=== 종목 현황 ===",
    ]
    for _, row in summary.iterrows():
        lines.append(
            f"- {row['종목명']} ({row['티커']}): 현재가 {row['현재가']}원, "
            f"전일대비 {row['전일대비']}원 ({row['등락률']}), "
            f"거래량 {row['거래량']}, "
            f"52주 최고 {row['52주 최고']}원 / 최저 {row['52주 최저']}원"
        )

    lines.append("")
    lines.append("=== 기간 수익률 ===")
    for name, hist in hist_map.items():
        if len(hist) >= 2:
            ret = (hist["Close"].iloc[-1] / hist["Close"].iloc[0] - 1) * 100
            avg_vol = hist["Volume"].mean()
            lines.append(f"- {name}: 기간 수익률 {ret:+.2f}%, 평균 거래량 {avg_vol:,.0f}")

    return "\n".join(lines)

with st.expander("💡 질문 예시 보기"):
    st.markdown("""
**주가 분석**
- 삼성전자 최근 6개월 주가 추세 분석해줘
- 기간 내 수익률 1위 종목은?

**뉴스 기반 질문**
- 삼성전자 최근 뉴스 요약해줘
- 전체 종목 중 부정적인 뉴스가 있는 종목은?
- SK하이닉스 관련 최신 이슈는 뭐야?
- 뉴스와 주가 흐름이 연관 있는 종목 알려줘

**PDF + 주식 연계**
- PDF 내용과 현재 주가 데이터를 연결해서 분석해줘
""")

if not api_key_input:
    st.info("사이드바에서 OpenAI API 키를 입력하면 AI 챗봇을 사용할 수 있습니다.")
else:
    # 세션 상태 초기화
    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = []

    # PDF 텍스트 추출 (파일이 바뀔 때만 재추출)
    pdf_context = ""
    if uploaded_pdf:
        pdf_key = f"pdf_{uploaded_pdf.name}_{uploaded_pdf.size}"
        if st.session_state.get("pdf_key") != pdf_key:
            with st.spinner("PDF 내용을 읽는 중..."):
                try:
                    pdf_text = extract_pdf_text(uploaded_pdf)
                    # 토큰 한도 고려해 최대 6000자로 제한
                    st.session_state["pdf_text"] = pdf_text[:6000]
                    st.session_state["pdf_key"] = pdf_key
                    st.session_state["pdf_name"] = uploaded_pdf.name
                except Exception as e:
                    st.error(f"PDF 읽기 실패: {e}")

        if st.session_state.get("pdf_text"):
            pdf_context = f"""
=== 업로드된 PDF 문서: {st.session_state['pdf_name']} ===
{st.session_state['pdf_text']}
"""
            st.info(f"📄 PDF '{st.session_state['pdf_name']}' 내용이 챗봇에 반영되었습니다.")

    stock_context = build_stock_context(summary_df, hist_data, selected_period_label)

    # 뉴스 컨텍스트 빌드 (제목 + 요약 포함)
    news_lines = ["=== 최근 기업 뉴스 ==="]
    for name, articles in news_data.items():
        if articles:
            news_lines.append(f"\n[{name}]")
            for i, a in enumerate(articles[:5], 1):
                news_lines.append(f"{i}. [{a['pub_date']}] {a['title']}")
                if a["summary"]:
                    news_lines.append(f"   요약: {a['summary'][:300]}")
    news_context = "\n".join(news_lines)

    SYSTEM_PROMPT = f"""당신은 국내 주식 전문 AI 분석가입니다.
아래 실시간 주식 데이터, 최근 수집된 뉴스, 업로드된 PDF 문서를 기반으로 사용자의 질문에 친절하고 명확하게 답변하세요.

답변 원칙:
- 뉴스 관련 질문은 제공된 뉴스 내용을 직접 인용하거나 요약해서 답변하세요.
- 주가 데이터와 뉴스를 연결해 분석이 필요할 경우 함께 언급하세요.
- 투자 권유는 삼가고, 데이터와 뉴스에 근거한 객관적인 분석을 제공하세요.
- PDF 문서가 있는 경우 관련 질문에는 해당 내용을 적극 활용하세요.
- 뉴스 출처가 명확하지 않을 경우 "수집된 뉴스 기준"임을 밝히세요.

{stock_context}

{news_context}
{pdf_context}
"""

    # 대화 기록 출력
    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 사용자 입력
    if user_input := st.chat_input("주식·뉴스·PDF에 대해 물어보세요. 예) 삼성전자 최근 뉴스 요약해줘"):
        st.session_state.chat_messages.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.markdown(user_input)

        with st.chat_message("assistant"):
            with st.spinner("분석 중..."):
                try:
                    client = OpenAI(api_key=api_key_input)
                    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                    # 최근 10턴만 전달 (토큰 절약)
                    messages += st.session_state.chat_messages[-10:]

                    response = client.chat.completions.create(
                        model="gpt-4o-mini",
                        messages=messages,
                        temperature=0.7,
                        max_tokens=1024,
                    )
                    answer = response.choices[0].message.content
                    st.markdown(answer)
                    st.session_state.chat_messages.append({"role": "assistant", "content": answer})
                except Exception as e:
                    err_msg = f"오류가 발생했습니다: {e}"
                    st.error(err_msg)

    # 대화 초기화 버튼
    if st.session_state.get("chat_messages"):
        if st.button("대화 초기화"):
            st.session_state.chat_messages = []
            st.rerun()

st.caption(f"마지막 업데이트: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | 5분마다 자동 갱신")

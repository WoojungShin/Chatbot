"""ForYou 화면 테마 — CSS만 주입한다. 앱 로직과 위젯 구성은 건드리지 않는다.

다이어리 톤: 크림 종이 배경, 세피아 로즈 포인트, 고운바탕 제목.
app.py에서 st.set_page_config() 바로 다음에 inject_theme() 한 번만 부른다.
"""
from __future__ import annotations

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Gowun+Batang:wght@400;700&family=Gowun+Dodum&family=Gothic+A1:wght@300;400;500;600;700&display=swap');

/* 브라우저 150% 확대와 같은 비율. 아래 값이 전부 rem이라 같이 커진다 */
html { font-size: 150%; }

:root {
  --paper:     #FBF7F0;
  --paper-2:   #F6EEE3;
  --card:      #FFFFFF;
  --line:      #EADDCB;
  --line-soft: #F1E7D9;
  --ink:       #3A322A;
  --ink-2:     #6B6055;
  --muted:     #9A8E80;
  --rose:      #B4705C;
  --rose-dk:   #96583F;
  --rose-t:    #F8EAE3;
  --sage:      #7E8F72;
  --sage-t:    #EAF0E6;
  --amber:     #BE893E;
  --amber-t:   #F9EFDC;
  --sans: 'Gothic A1', 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
  --soft: 'Gowun Dodum', 'Gothic A1', 'Apple SD Gothic Neo', sans-serif;
  --serif: 'Gowun Batang', 'Apple SD Gothic Neo', serif;
  --r: 0.875rem;
  --shadow: 0 1px 2px rgba(74,58,42,.05), 0 10px 26px -14px rgba(74,58,42,.22);
}

/* ── 바탕 ─────────────────────────────────────────────── */
.stApp, [data-testid="stAppViewContainer"] {
  background:
    radial-gradient(900px 480px at 12% -8%,  rgba(180,112,92,.07), transparent 60%),
    radial-gradient(760px 420px at 92% 4%,   rgba(126,143,114,.07), transparent 62%),
    var(--paper);
}
html, body, .stApp, [data-testid="stAppViewContainer"] * { font-family: var(--sans); }
body { color: var(--ink); -webkit-font-smoothing: antialiased; }

/* 아이콘 글꼴은 위 규칙에서 되돌린다 — 안 하면 'keyboard_double' 같은 글자가 뜬다 */
[data-testid="stIconMaterial"], .material-symbols-rounded, .material-icons,
span[class*="material-symbols"], span[class*="material-icons"],
[data-testid="stIconMaterial"] * {
  font-family: 'Material Symbols Rounded', 'Material Icons' !important;
}

/* 스트림릿 기본 크롬 정리 */
[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="stDecoration"] { display: none; }
[data-testid="stToolbar"] { right: 10px; top: 6px; }
[data-testid="stToolbar"] button { color: var(--muted); }
footer, #MainMenu { visibility: hidden; }

[data-testid="stMainBlockContainer"], .block-container {
  padding-top: 2.6rem; padding-bottom: 6rem;
  max-width: 66rem; margin-left: auto; margin-right: auto;
}

/* ── 타이포 ───────────────────────────────────────────── */
h1, h2, h3 { color: var(--ink); letter-spacing: -.01em; }
h1, h1 *, [data-testid="stHeading"] h1, [data-testid="stHeading"] h1 * {
  font-family: var(--serif) !important;
  font-weight: 700 !important;
  font-size: 2.35rem !important;
  margin-bottom: .1rem !important;
  padding-bottom: .1rem;
}
h1::after {
  content: ''; display: block; width: 46px; height: 3px; border-radius: 2px;
  margin-top: .55rem; background: linear-gradient(90deg, var(--rose), var(--amber));
}
h2, h2 * { font-family: var(--serif) !important; font-weight: 700 !important; font-size: 1.35rem !important; }
h3 { font-size: 1.02rem !important; font-weight: 600 !important; letter-spacing: .01em; }
[data-testid="stMarkdownContainer"] p { line-height: 1.8; letter-spacing: .004em; }
[data-testid="stMain"] [data-testid="stMarkdownContainer"],
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li {
  font-family: var(--soft);
}
[data-testid="stCaptionContainer"], .stCaption, small {
  color: var(--muted) !important; font-size: .83rem !important; letter-spacing: .005em;
  font-family: var(--soft) !important;
}
[data-testid="stAlert"] p { font-family: var(--soft) !important; }
hr, [data-testid="stDivider"] hr { border-color: var(--line-soft) !important; }

/* ── 사이드바 ─────────────────────────────────────────── */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #FFFDF9 0%, var(--paper-2) 100%);
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] [data-testid="stSidebarUserContent"] { padding-top: 2.2rem; }
[data-testid="stSidebar"] h2 { font-size: 1.1rem !important; }
[data-testid="stSidebar"] h3 {
  font-family: var(--sans) !important; font-size: .76rem !important; font-weight: 700 !important;
  text-transform: uppercase; letter-spacing: .13em; color: var(--muted) !important;
  margin-bottom: .4rem !important;
}
[data-testid="stSidebar"] h1::after, [data-testid="stSidebar"] h2::after { display: none; }
[data-testid="stSidebarCollapseButton"] button { color: var(--muted); }

/* 사이드바를 접어 뒀을 때의 열기 버튼 — 기본은 너무 흐려서 눈에 띄게 만든다 */
[data-testid="stExpandSidebarButton"] {
  background: var(--card) !important;
  border: 1px solid var(--line) !important;
  border-radius: 999px !important;
  width: 2.125rem !important; height: 2.125rem !important;
  color: var(--ink-2) !important;
  box-shadow: var(--shadow) !important;
  margin: .5rem 0 0 .5rem;
  transition: all .14s ease;
}
[data-testid="stExpandSidebarButton"]:hover {
  border-color: var(--rose) !important; color: var(--rose-dk) !important;
  transform: translateY(-1px);
}

/* ── 채팅 말풍선 ──────────────────────────────────────── */
[data-testid="stChatMessage"] {
  background: transparent; padding: .25rem 0; gap: .7rem;
}
[data-testid="stChatMessage"] [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"] > div:last-child {
  border-radius: 16px;
}
[data-testid="stChatMessage"] > div:last-child {
  flex: 0 1 auto !important;
  width: fit-content !important;
  min-width: 0;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]) > div:last-child {
  background: var(--card);
  border: 1px solid var(--line-soft);
  box-shadow: var(--shadow);
  padding: .9rem 1.2rem;
  border-top-left-radius: 5px;
  max-width: calc(100% - 5.15rem);
  /* 스트림릿이 양쪽에 auto 마진을 줘서 말풍선이 가운데로 밀린다. 한쪽을 0으로 고정한다 */
  margin-left: 0 !important;
  margin-right: auto !important;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  flex-direction: row-reverse;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) > div:last-child {
  background: var(--rose-t);
  border: 1px solid #F0DCD2;
  padding: .9rem 1.2rem;
  border-top-right-radius: 5px;
  max-width: calc(100% - 5.15rem);
  margin-left: auto !important;
  margin-right: 0 !important;
}
[data-testid="stChatMessageAvatarUser"],
[data-testid="stChatMessageAvatarAssistant"] {
  border-radius: 999px !important; border: none !important; color: #fff !important;
  width: 1.875rem !important; height: 1.875rem !important; flex: none;
  box-shadow: 0 1px 3px rgba(74,58,42,.18);
}
[data-testid="stChatMessageAvatarUser"] { background: var(--rose) !important; }
[data-testid="stChatMessageAvatarAssistant"] { background: var(--sage) !important; }
[data-testid="stChatMessage"] + [data-testid="stChatMessage"] { margin-top: .45rem; }

/* 제목 옆 앵커 링크 숨김 */
[data-testid="stHeaderActionElements"] { display: none !important; }
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"],
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p {
  font-family: var(--soft) !important;
  font-size: .95rem; line-height: 1.85; letter-spacing: .005em;
  color: var(--ink);
}
[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p:last-child { margin-bottom: 0; }

/* ── 입력창 ───────────────────────────────────────────── */
[data-testid="stBottomBlockContainer"] { padding-bottom: 1.6rem; max-width: 66rem; }
[data-testid="stBottom"] > div { background: transparent; }
[data-testid="stChatInput"] {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 999px;
  box-shadow: 0 2px 4px rgba(74,58,42,.04), 0 16px 34px -20px rgba(74,58,42,.3);
  padding: .1rem .35rem .1rem .55rem;
  transition: border-color .15s, box-shadow .15s;
}
[data-testid="stChatInput"]:focus-within {
  border-color: var(--rose);
  box-shadow: 0 0 0 3px rgba(180,112,92,.14), 0 16px 34px -20px rgba(74,58,42,.3);
}
[data-testid="stChatInputTextArea"] { font-size: .95rem; color: var(--ink); }
[data-testid="stChatInputTextArea"]::placeholder { color: #BFB3A4; }
[data-testid="stChatInputSubmitButton"] {
  background: var(--rose) !important; color: #fff !important;
  border-radius: 999px !important; width: 2.125rem; height: 2.125rem;
}
[data-testid="stChatInputSubmitButton"]:hover { background: var(--rose-dk) !important; }
[data-testid="stChatInputSubmitButton"]:disabled { background: #E2D6C6 !important; }

/* ── 버튼 ─────────────────────────────────────────────── */
.stButton button, .stDownloadButton button, .stFormSubmitButton button {
  border-radius: 11px !important;
  border: 1px solid var(--line) !important;
  background: var(--card) !important;
  color: var(--ink) !important;
  font-weight: 500 !important;
  padding: .52rem 1.05rem !important;
  box-shadow: 0 1px 2px rgba(74,58,42,.05) !important;
  transition: all .14s ease !important;
}
.stButton button:hover, .stDownloadButton button:hover {
  border-color: var(--rose) !important; color: var(--rose-dk) !important;
  transform: translateY(-1px);
  box-shadow: 0 6px 14px -8px rgba(150,88,63,.5) !important;
}
.stButton button:disabled { opacity: .45 !important; transform: none !important; }
.stFormSubmitButton button {
  background: var(--rose) !important; border-color: var(--rose) !important;
  color: #fff !important; font-weight: 600 !important; padding: .6rem 1.4rem !important;
}
.stFormSubmitButton button:hover {
  background: var(--rose-dk) !important; border-color: var(--rose-dk) !important;
  color: #fff !important;
}

/* ── 폼 · 입력 위젯 ───────────────────────────────────── */
[data-testid="stForm"] {
  background: var(--card);
  border: 1px solid var(--line-soft);
  border-radius: var(--r);
  padding: 1.5rem 1.6rem 1.3rem;
  box-shadow: var(--shadow);
}
[data-testid="stWidgetLabel"] p {
  font-size: .82rem !important; font-weight: 600 !important; color: var(--ink-2) !important;
  letter-spacing: .01em;
}
.stTextInput input, .stNumberInput input, .stTextArea textarea,
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-baseweb="select"] > div {
  background: #FDFBF7 !important;
  border-color: var(--line) !important;
  border-radius: 10px !important;
  color: var(--ink) !important;
}
.stTextInput input:focus, .stNumberInput input:focus, .stTextArea textarea:focus {
  border-color: var(--rose) !important;
  box-shadow: 0 0 0 3px rgba(180,112,92,.13) !important;
}
[data-baseweb="select"] > div:hover { border-color: var(--rose) !important; }
[data-baseweb="popover"] li:hover { background: var(--rose-t) !important; }

/* 라디오 → 알약형 세그먼트 */
[data-testid="stRadioGroup"] { gap: .4rem; }
[data-testid="stRadioGroup"] label {
  background: #FDFBF7; border: 1px solid var(--line); border-radius: 999px;
  padding: .3rem .85rem .3rem .62rem; margin: 0 !important;
  transition: all .14s ease;
}
[data-testid="stRadioGroup"] label:hover { border-color: var(--rose); background: var(--rose-t); }
[data-testid="stRadioGroup"] label:has(input:checked) {
  background: var(--rose-t); border-color: var(--rose);
}
[data-testid="stRadioGroup"] label p { font-size: .88rem !important; color: var(--ink) !important; }
[data-testid="stCheckbox"] label p { font-size: .86rem !important; color: var(--ink-2) !important; }

/* ── 알림 상자 ────────────────────────────────────────── */
[data-testid="stAlert"] [data-testid="stAlertContainer"],
[data-testid="stAlert"] [data-baseweb="notification"] {
  border-radius: 12px !important;
  border: 1px solid var(--line-soft) !important;
  border-left: 3px solid var(--muted) !important;
  box-shadow: 0 1px 2px rgba(74,58,42,.04) !important;
  padding: .8rem 1rem !important;
}
[data-testid="stAlert"] p { font-size: .88rem !important; line-height: 1.6 !important; }
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) [data-testid="stAlertContainer"] {
  background: #F2F6FB !important; border-left-color: #7F9BC4 !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) [data-testid="stAlertContainer"] {
  background: var(--sage-t) !important; border-left-color: var(--sage) !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) [data-testid="stAlertContainer"] {
  background: var(--amber-t) !important; border-left-color: var(--amber) !important;
}
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) [data-testid="stAlertContainer"] {
  background: var(--rose-t) !important; border-left-color: var(--rose) !important;
}

/* ── 지표 카드 ────────────────────────────────────────── */
[data-testid="stMetric"] {
  background: var(--card); border: 1px solid var(--line-soft);
  border-radius: 12px; padding: .75rem .95rem; box-shadow: 0 1px 2px rgba(74,58,42,.04);
}
[data-testid="stMetricLabel"] p {
  font-size: .72rem !important; font-weight: 600 !important;
  letter-spacing: .1em; text-transform: uppercase; color: var(--muted) !important;
}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {
  font-family: var(--serif) !important; font-size: 1.35rem !important; color: var(--ink) !important;
}

/* ── 접기 · 코드 · 진행바 ─────────────────────────────── */
[data-testid="stExpander"] details {
  background: var(--card); border: 1px solid var(--line-soft);
  border-radius: 12px; box-shadow: 0 1px 2px rgba(74,58,42,.04);
}
[data-testid="stExpander"] summary { font-size: .86rem; font-weight: 600; color: var(--ink-2); }
[data-testid="stExpander"] summary:hover { color: var(--rose-dk); }
.stCode, pre, code {
  background: #FDFAF4 !important; border-radius: 10px !important;
  font-size: .78rem !important;
}
pre { border: 1px solid var(--line-soft) !important; }
code { color: var(--rose-dk) !important; }
[data-testid="stProgress"] > div > div { background: var(--line-soft) !important; }
[data-testid="stProgress"] > div > div > div > div {
  background: linear-gradient(90deg, var(--sage), var(--amber), var(--rose)) !important;
}
[data-testid="stSpinner"] i { border-top-color: var(--rose) !important; }
[data-testid="stSpinner"] p { color: var(--muted) !important; font-size: .84rem !important; }

/* ── 스크롤바 ─────────────────────────────────────────── */
::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: #E3D6C4; border-radius: 10px; border: 3px solid var(--paper); }
::-webkit-scrollbar-thumb:hover { background: #D3C2AC; }

@media (max-width: 900px) {
  h1 { font-size: 1.8rem !important; }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) > div:last-child {
    max-width: 90%;
  }
}
@media (prefers-reduced-motion: reduce) {
  * { transition: none !important; animation: none !important; }
}
</style>
"""


def inject_theme() -> None:
    """페이지마다 한 번 호출. 위젯을 만들지 않으므로 세션 상태에 영향이 없다."""
    st.markdown(CSS, unsafe_allow_html=True)

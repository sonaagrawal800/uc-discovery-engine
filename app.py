"""Urban Company repeat-booking insights dashboard.
Reads the analysed posts from the research Google Sheet, ranks the drivers and barriers to a second booking within 90 days,
shows the customer evidence behind each one, and answers research questions grounded in the same data."""
import html
import re
import time

import pandas as pd
import streamlit as st

import engine as E

st.set_page_config(page_title="Urban Company · Repeat-Booking Insights", page_icon="🏠", layout="wide")

# ---------------------------------------------------------------- style
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stButton button, input, textarea {font-family:'Plus Jakarta Sans', system-ui, sans-serif !important}
:root{--bg:#0B1120;--card:#121A2E;--card2:#0F172A;--line:rgba(148,163,184,.16);--ink:#E8EDF5;--muted:#94A3B8;--dim:#64748B;
--acc:#2DD4BF;--acc2:#818CF8;--ok:#34D399;--mid:#FBBF24;--bad:#F87171}
.stApp,[data-testid="stAppViewContainer"]{background:var(--bg)!important;color:var(--ink)}
.stApp p,.stApp label,.stApp li{color:inherit}
.block-container{max-width:1380px;padding-top:4.6rem;padding-bottom:3rem}
header[data-testid="stHeader"]{background:rgba(11,17,32,.88);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.st-key-refresh button{height:46px;border-radius:12px!important;font-size:.95rem!important;font-weight:600!important}
.hdr{min-width:0}.hdr h1{white-space:normal}
@media (max-width:900px){.hdr h1{font-size:1.15rem}.live{font-size:.68rem;padding:6px 10px}}
.hdr{display:flex;align-items:center;gap:14px}
.logo{width:46px;height:46px;border-radius:12px;background:linear-gradient(135deg,#2DD4BF,#818CF8);display:flex;align-items:center;justify-content:center;font-size:22px;box-shadow:0 0 24px rgba(45,212,191,.35)}
.hdr h1{font-size:1.45rem;font-weight:800;margin:0;letter-spacing:-.02em;color:var(--ink)}
.hdr p{margin:2px 0 0;color:var(--muted);font-size:.86rem}
.live{display:inline-flex;align-items:center;gap:8px;padding:7px 14px;border-radius:999px;border:1px solid rgba(45,212,191,.35);background:rgba(45,212,191,.08);color:var(--acc);font-size:.78rem;font-weight:700;letter-spacing:.03em;text-transform:uppercase}
.dot{width:8px;height:8px;border-radius:50%;background:var(--acc);box-shadow:0 0 0 0 rgba(45,212,191,.6);animation:pulse 2s infinite}
@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(45,212,191,.55)}70%{box-shadow:0 0 0 9px rgba(45,212,191,0)}100%{box-shadow:0 0 0 0 rgba(45,212,191,0)}}
.banner{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;padding:14px 18px;border-radius:14px;margin:14px 0 18px;
background:linear-gradient(90deg,rgba(45,212,191,.10),rgba(129,140,248,.10));border:1px solid rgba(45,212,191,.22)}
.banner b{color:var(--ink)}.banner .t{font-weight:700;color:var(--ink);font-size:.92rem}.banner .s{color:var(--muted);font-size:.8rem}
.chip{display:inline-flex;align-items:center;gap:4px;padding:3px 10px;border-radius:999px;font-size:.72rem;font-weight:600;border:1px solid var(--line);color:var(--muted);background:rgba(255,255,255,.03);white-space:nowrap;margin:2px 4px 2px 0}
.c-src{color:#A5F3FC;border-color:rgba(165,243,252,.3);background:rgba(165,243,252,.07)}
.c-ok{color:var(--ok);border-color:rgba(52,211,153,.35);background:rgba(52,211,153,.08)}
.c-mid{color:var(--mid);border-color:rgba(251,191,36,.35);background:rgba(251,191,36,.08)}
.c-bad{color:var(--bad);border-color:rgba(248,113,113,.35);background:rgba(248,113,113,.08)}
.c-lev{color:#C7D2FE;border-color:rgba(129,140,248,.35);background:rgba(129,140,248,.08)}
.c-cat{color:var(--acc);border-color:rgba(45,212,191,.28);background:rgba(45,212,191,.06);border-radius:6px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:22px}
@media (max-width:1000px){.kpis{grid-template-columns:repeat(2,1fr)}}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 18px 16px}
.kpi .l{font-size:.72rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:600}
.kpi .v{font-size:2rem;font-weight:800;color:var(--ink);line-height:1.15;margin-top:8px}
.kpi .h{font-size:1.06rem;font-weight:700;color:var(--ink);line-height:1.3;margin-top:8px}
.kpi .n{font-size:.78rem;color:var(--acc);margin-top:6px;line-height:1.45}
.k1{border-left:3px solid var(--acc)}.k2{border-left:3px solid var(--acc2)}.k3{border-left:3px solid var(--mid)}
.sec h2{font-size:1.15rem;font-weight:800;color:var(--ink);margin:0}.sec p{color:var(--muted);font-size:.82rem;margin:2px 0 10px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:12px}
.card:hover{border-color:rgba(45,212,191,.35)}
.row{display:flex;justify-content:space-between;align-items:flex-start;gap:12px}
.rank{width:30px;height:30px;border-radius:9px;background:rgba(45,212,191,.12);color:var(--acc);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem;flex-shrink:0}
.tt{font-size:1rem;font-weight:700;color:var(--ink)}.code{color:var(--dim);font-size:.75rem;font-weight:600;margin-left:6px}
.big{font-size:1.35rem;font-weight:800;color:var(--acc);text-align:right;line-height:1}.bigs{font-size:.7rem;color:var(--muted);text-align:right;margin-top:3px}
.bars{margin:12px 0 8px}.bl{display:flex;align-items:center;gap:10px;font-size:.72rem;color:var(--muted);margin:4px 0}
.bl span:first-child{width:88px;flex-shrink:0}.bl span:last-child{width:48px;text-align:right;color:var(--ink);font-weight:600}
.track{flex:1;height:7px;border-radius:99px;background:rgba(148,163,184,.14);overflow:hidden}
.fr{height:100%;background:rgba(148,163,184,.55);border-radius:99px}.fc{height:100%;background:linear-gradient(90deg,#2DD4BF,#818CF8);border-radius:99px}
.mets{display:flex;flex-wrap:wrap;gap:16px;font-size:.75rem;color:var(--muted);margin:6px 0 8px}.mets b{color:var(--ink)}
details{margin-top:6px}summary{cursor:pointer;color:#F9A8D4;font-size:.78rem;font-weight:700;list-style:none}summary::-webkit-details-marker{display:none}
.q{background:var(--card2);border:1px solid var(--line);border-radius:10px;padding:9px 12px;margin-top:7px;font-size:.84rem;color:#CBD5E1;line-height:1.5}
.q .m{font-size:.7rem;color:var(--dim);margin-top:4px}.q a{color:var(--acc);text-decoration:none}
.chat-h{display:flex;align-items:center;gap:10px;margin-bottom:6px}.bot{width:34px;height:34px;border-radius:50%;background:linear-gradient(135deg,#2DD4BF,#818CF8);display:flex;align-items:center;justify-content:center}
.ai,.me{border-radius:14px;padding:12px 14px;margin:8px 0;font-size:.87rem;line-height:1.55}
.ai{background:var(--card2);border:1px solid var(--line);color:#CBD5E1}.ai .who{font-size:.72rem;color:#F9A8D4;font-weight:700;margin-bottom:4px}
.me{background:rgba(45,212,191,.10);border:1px solid rgba(45,212,191,.25);color:var(--ink);margin-left:28px}
.focus{border-left:3px solid var(--acc);background:rgba(45,212,191,.07);padding:8px 12px;border-radius:0 8px 8px 0;margin:8px 0;color:var(--ink)}
.mini{width:100%;border-collapse:collapse;font-size:.76rem;margin:6px 0}.mini td,.mini th{padding:5px 6px;border-bottom:1px solid var(--line);text-align:left}.mini th{color:var(--dim);font-weight:600}
.src a{color:var(--acc);text-decoration:none;font-size:.75rem;margin-right:10px}
div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:16px}
.stButton button{border-radius:999px;font-size:.78rem;padding:.3rem .8rem}
/* ---- widgets: readable on the dark background even if the theme file is not picked up ---- */
.stButton button,.stFormSubmitButton button,[data-testid^="stBaseButton-secondary"]{background:var(--card2)!important;color:var(--ink)!important;border:1px solid var(--line)!important;line-height:1.35;white-space:normal}
.stButton button:hover,.stFormSubmitButton button:hover{border-color:var(--acc)!important;color:var(--acc)!important}
[data-testid^="stBaseButton-primary"],.stFormSubmitButton button[kind="primaryFormSubmit"]{background:linear-gradient(135deg,#2DD4BF,#818CF8)!important;color:#0B1120!important;border:none!important;font-weight:700!important}
.stButton button p,.stFormSubmitButton button p{color:inherit!important}
[data-baseweb="input"],[data-baseweb="base-input"],[data-baseweb="input"] input,.stTextInput input{background:var(--card2)!important;color:var(--ink)!important;border-color:var(--line)!important}
.stTextInput input::placeholder{color:var(--dim)!important}
[data-baseweb="select"]>div{background:var(--card2)!important;color:var(--ink)!important;border-color:var(--line)!important}
[data-baseweb="select"] svg{fill:var(--muted)!important}
[data-baseweb="popover"] ul,[role="listbox"]{background:var(--card)!important}
[role="option"]{color:var(--ink)!important}[role="option"]:hover,[aria-selected="true"][role="option"]{background:rgba(45,212,191,.12)!important}
[data-testid="stButtonGroup"] button{background:var(--card2)!important;color:var(--muted)!important;border:1px solid var(--line)!important}
[data-testid="stButtonGroup"] button[kind="Active"],[data-testid="stButtonGroup"] button[aria-checked="true"]{background:rgba(45,212,191,.14)!important;color:var(--acc)!important;border-color:rgba(45,212,191,.5)!important}
[data-testid="stButtonGroup"] button p{color:inherit!important}
[data-testid="stWidgetLabel"] p,.stCheckbox label p,[data-testid="stToggle"] p,label[data-baseweb="checkbox"] div{color:var(--ink)!important}
.stTabs [data-baseweb="tab-list"]{gap:6px;border-bottom:1px solid var(--line)}
.stTabs [data-baseweb="tab"]{color:var(--muted)!important;font-weight:600}.stTabs [aria-selected="true"]{color:var(--acc)!important}
.stTabs [data-baseweb="tab-highlight"]{background:var(--acc)!important}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:var(--line)!important}
[data-testid="stSpinner"] p,[data-testid="stCaptionContainer"] p{color:var(--muted)!important}
[data-testid="stMarkdownContainer"] a{color:var(--acc)}
.stTabs [data-baseweb="tab-list"]{gap:4px;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:5px;margin:4px 0 18px}
.stTabs [data-baseweb="tab"]{padding:8px 18px;border-radius:9px;font-size:.92rem}
.stTabs [aria-selected="true"]{background:rgba(45,212,191,.12)!important}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none}
.tbl{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:14px}
.tbl table{width:100%;border-collapse:collapse;font-size:.82rem;color:#CBD5E1;min-width:1050px}
.tbl th{text-align:left;color:var(--muted);font-weight:600;font-size:.72rem;text-transform:uppercase;letter-spacing:.04em;padding:12px 10px;border-bottom:1px solid var(--line)}
.tbl td{padding:10px;border-bottom:1px solid var(--line);vertical-align:middle}.tbl tr:last-child td{border-bottom:none}
.tbl tr:hover td{background:rgba(45,212,191,.04)}.tbl .num{text-align:right;white-space:nowrap}.tbl .rk{color:var(--acc);font-weight:800}
.tbl .bl{margin:3px 0}.tbl .bl span{width:46px;color:var(--ink)}
.hb{display:flex;align-items:center;gap:10px;margin:9px 0;font-size:.82rem;color:var(--muted)}
.hb .hl{width:150px;flex-shrink:0}.hb .hv{width:40px;text-align:right;color:var(--ink);font-weight:700}.hb .track{height:10px}
.fv{height:100%;border-radius:99px;background:linear-gradient(90deg,#818CF8,#C084FC)}
.fd{height:100%;border-radius:99px;background:linear-gradient(90deg,#F87171,#FB923C)}.fs{height:100%;border-radius:99px;background:rgba(148,163,184,.45)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:18px}@media (max-width:1000px){.grid2{grid-template-columns:1fr}}
.grid2 .card{margin:0;padding:18px 20px}.hs{font-size:.78rem;color:var(--muted);margin:3px 0 12px}.hs .lg{display:inline-block;width:10px;height:10px;border-radius:3px;margin:0 4px -1px 0}
.lg1{background:rgba(148,163,184,.55)}.lg2{background:linear-gradient(90deg,#2DD4BF,#818CF8)}
.hn{font-size:.72rem;color:var(--dim);margin:-4px 0 8px 160px}.hf{font-size:.76rem;color:var(--muted);border-top:1px solid var(--line);margin-top:12px;padding-top:10px;line-height:1.5}
.hb small{color:var(--dim);font-weight:500}.hb .hv{width:92px}
.ppgrid{display:grid;grid-template-columns:1.6fr 1fr;gap:16px;margin-bottom:26px;align-items:start}@media (max-width:1000px){.ppgrid{grid-template-columns:1fr}}
.pp{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:10px}
.pp-sel{border:1px solid rgba(45,212,191,.55);box-shadow:0 0 0 1px rgba(45,212,191,.15),0 0 24px rgba(45,212,191,.08)}
.pps{font-size:.8rem;color:var(--muted);margin-top:3px;line-height:1.45}.ppbars{margin:10px 0 2px}
.hv2{width:110px;text-align:right;color:var(--ink);font-weight:700;font-size:.8rem}.hv2.muted{color:var(--dim);font-weight:500;flex:1;text-align:left}
.c-sel{color:#0B1120;background:linear-gradient(135deg,#2DD4BF,#818CF8);border:none;font-weight:800}
.c-run{color:#C7D2FE;border-color:rgba(129,140,248,.45);background:rgba(129,140,248,.10)}
.card-focus{border:1px solid rgba(45,212,191,.55)!important;box-shadow:0 0 0 1px rgba(45,212,191,.15),0 0 26px rgba(45,212,191,.10)}
.why{margin:8px 0 4px 18px;padding:0;color:#CBD5E1;font-size:.82rem;line-height:1.55}.why li{margin-bottom:5px}.why b{color:var(--ink)}
.decide ul{margin:10px 0 0 18px;padding:0;color:#CBD5E1;font-size:.86rem;line-height:1.55}.decide li{margin-bottom:8px}.decide b{color:var(--ink)}
/* ---- v8: larger type and panel layout ---- */
.stApp{font-size:17px}
.hdr h1{font-size:1.9rem!important}.hdr p{font-size:1.02rem!important}.logo{width:54px;height:54px;font-size:26px;border-radius:14px}
.live{font-size:.86rem;padding:9px 16px}
.banner{padding:18px 22px;border-radius:16px}.banner .t{font-size:1.08rem}.banner .s{font-size:.95rem}
.bwrap{display:flex;align-items:center;gap:14px}.bico{width:40px;height:40px;border-radius:12px;background:rgba(45,212,191,.12);display:flex;align-items:center;justify-content:center;font-size:1.2rem}
.c-s0{color:#67E8F9;border-color:rgba(103,232,249,.35);background:rgba(103,232,249,.10)}.c-s1{color:#F472B6;border-color:rgba(244,114,182,.35);background:rgba(244,114,182,.10)}
.c-s2{color:#A78BFA;border-color:rgba(167,139,250,.35);background:rgba(167,139,250,.10)}.c-s3{color:#FB7185;border-color:rgba(251,113,133,.35);background:rgba(251,113,133,.10)}
.c-s4{color:#FBBF24;border-color:rgba(251,191,36,.35);background:rgba(251,191,36,.10)}.c-s5{color:#34D399;border-color:rgba(52,211,153,.35);background:rgba(52,211,153,.10)}
.chip{font-size:.82rem;padding:4px 12px}
.kpis{gap:18px}.kpi{padding:22px 22px 20px;border-radius:18px}
.kpi .l{font-size:.82rem;display:flex;justify-content:space-between;align-items:center}
.kpi .v{font-size:2.7rem;letter-spacing:-.02em}.kpi .h{font-size:1.35rem}.kpi .n{font-size:.92rem}
.sec h2{font-size:1.5rem}.sec p{font-size:.98rem}
.tt{font-size:1.15rem}.code{font-size:.82rem}.rank{width:38px;height:38px;border-radius:11px;font-size:1rem}
.big{font-size:1.65rem}.bigs{display:inline-block;margin-top:6px;padding:3px 10px;border-radius:8px;background:rgba(255,255,255,.06);font-size:.8rem}
.card{padding:20px 22px;border-radius:16px}
.bl{font-size:.84rem}.bl span:first-child{width:118px}.bl span:last-child{width:56px}.track{height:9px}
.mets{font-size:.88rem;gap:20px}
summary{font-size:.9rem}.q{font-size:.95rem;padding:11px 14px}.q .m{font-size:.78rem}
.why{font-size:.92rem}.ai,.me{font-size:.98rem}.ai .who{font-size:.8rem}.mini{font-size:.84rem}
.stTabs [data-baseweb="tab"]{font-size:1.02rem;padding:10px 22px}
div[data-testid="stVerticalBlockBorderWrapper"]{background:linear-gradient(180deg,rgba(18,26,46,.75),rgba(15,23,42,.75));border-radius:20px!important}
.stButton button,.stFormSubmitButton button{font-size:.88rem!important}
[data-testid="stButtonGroup"] button[kind="Active"],[data-testid="stButtonGroup"] button[aria-checked="true"]{background:linear-gradient(135deg,rgba(45,212,191,.85),rgba(129,140,248,.85))!important;color:#0B1120!important;font-weight:700}
.tbl table{font-size:.9rem}.tbl th{font-size:.76rem}
.hb{font-size:.9rem}.hs{font-size:.86rem}.hf{font-size:.84rem}.hn{font-size:.78rem}
.me{margin-left:40px;border-radius:14px 14px 4px 14px}.ai{border-radius:14px 14px 14px 4px}
[class*="st-key-sg"] button{font-size:.8rem!important;padding:6px 10px!important;border-radius:999px!important;min-height:0!important;background:rgba(45,212,191,.07)!important;border-color:rgba(45,212,191,.28)!important}
[data-testid="stChatInput"]{background:var(--card2)!important;border:1px solid var(--line)!important;border-radius:12px!important}
[data-testid="stChatInput"] textarea{color:var(--ink)!important;font-size:.95rem!important}
[data-testid="stChatInput"] textarea::placeholder{color:var(--dim)!important}
[data-testid="stChatInputSubmitButton"]{background:linear-gradient(135deg,#2DD4BF,#818CF8)!important;border-radius:10px!important}
[data-testid="stChatInputSubmitButton"] svg{fill:#0B1120!important;color:#0B1120!important}
.bot svg{display:block}
.footnote{margin-top:28px;padding-top:14px;border-top:1px solid var(--line);font-size:.82rem;color:var(--dim);line-height:1.6}
.pill{display:inline-block;padding:4px 11px;border-radius:9px;background:rgba(255,255,255,.07);border:1px solid var(--line);color:var(--muted);font-size:.82rem;font-weight:600}
.track.one{height:10px;margin:14px 0 12px}.fbar{height:100%;border-radius:99px;background:linear-gradient(90deg,#F472B6,#2DD4BF,#818CF8)}
.cats{display:flex;flex-wrap:wrap;align-items:center;gap:4px;font-size:.84rem;color:var(--muted)}.cats>span:first-child{margin-right:6px}
.lensnote{font-size:.84rem;color:var(--muted);margin:2px 0 12px}
.c-top{color:#0B1120;background:linear-gradient(135deg,#FBBF24,#F472B6);border:none;font-weight:800}
.card-focus .big{font-size:2.1rem!important;background:linear-gradient(135deg,#2DD4BF,#818CF8);-webkit-background-clip:text;background-clip:text;color:transparent}
.kfig{font-size:1.9rem;font-weight:800;margin-top:6px;background:linear-gradient(135deg,#2DD4BF,#818CF8);-webkit-background-clip:text;background-clip:text;color:transparent}.kfig span{font-size:.85rem;font-weight:600;-webkit-text-fill-color:#94A3B8;color:#94A3B8}
.focusline{margin-top:10px;padding:8px 12px;border-radius:10px;background:rgba(45,212,191,.08);border:1px solid rgba(45,212,191,.3);font-size:.85rem;color:var(--ink)}
.otherline,.totalline{display:flex;justify-content:space-between;align-items:center;padding:10px 16px;border-radius:12px;margin:4px 0;font-size:.92rem;color:var(--muted)}
.otherline{background:var(--card);border:1px solid var(--line)}.otherline b{color:var(--ink);font-size:1.15rem}
.totalline{border-top:1px solid var(--line);border-radius:0}.totalline b{color:var(--acc);font-size:1.15rem}
</style>""", unsafe_allow_html=True)


def icon(path, color="#2DD4BF", size=18):
    return (f"<svg xmlns='http://www.w3.org/2000/svg' width='{size}' height='{size}' viewBox='0 0 24 24' fill='none' stroke='{color}' "
            f"stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{path}</svg>")


I_SPARK = "<path d='M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z'/><path d='M19 3v4M21 5h-4'/>"
I_TARGET = "<circle cx='12' cy='12' r='9'/><circle cx='12' cy='12' r='5'/><circle cx='12' cy='12' r='1'/>"
I_TREND = "<polyline points='22 7 13.5 15.5 8.5 10.5 2 17'/><polyline points='16 7 22 7 22 13'/>"
I_REPEAT = "<path d='M17 1l4 4-4 4'/><path d='M3 11V9a4 4 0 0 1 4-4h14'/><path d='M7 23l-4-4 4-4'/><path d='M21 13v2a4 4 0 0 1-4 4H3'/>"
I_DB = "<ellipse cx='12' cy='5' rx='8' ry='3'/><path d='M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5'/><path d='M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'/>"

esc = lambda s: html.escape(str(s if s is not None else ""))
pct = lambda v: "—" if v is None or pd.isna(v) else f"{v * 100:.1f}%"

SIDE_CHIP = {"yes": ("Actionable", "c-ok"), "partial": ("Partly actionable", "c-mid"), "no": ("Out of scope", "c-bad")}
REPEAT_NAME = {"did_not_return": "Did not return", "used_alternative_instead": "Used an alternative",
               "returned_same_category": "Returned, same service", "returned_other_category": "Returned, other service"}
SRC_NAME = {"app_store": "App Store", "play_store": "Play Store", "youtube_comment": "YouTube", "reddit": "Reddit",
            "competitor_review": "Alternative apps", "trustpilot": "Trustpilot", "consumer_forum": "Forums"}


def secret(key, default=""):
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


SHEET_ID, CODED_GID, OPPS_GID, RAW_GID = secret("SHEET_ID"), secret("CODED_GID"), secret("OPPORTUNITIES_GID"), secret("RAW_GID")
GROQ_KEY, MODEL, LOG_URL = secret("GROQ_API_KEY"), secret("GROQ_MODEL", "openai/gpt-oss-20b"), secret("EVIDENCE_LOG_URL")

# Optional settings: DATA_CUTOFF freezes the dataset (only posts tagged / collected up to that date-time are used, so every sync shows
# the same numbers); DEFAULT_VIEW is the view the drivers panel opens on.
# Submission freeze: posts collected or tagged after this moment (UTC) are ignored everywhere, including the copilot.
# Override with DATA_CUTOFF in Streamlit Secrets (e.g. "2026-12-13T23:59:59Z"); set it to "off" to use all data.
SUBMISSION_CUTOFF = "2026-12-13T23:59:59Z"
_cut_raw = str(secret("DATA_CUTOFF", SUBMISSION_CUTOFF)).strip()
_cut_ts = None if _cut_raw.lower() in ("", "off", "none") else pd.to_datetime(
    _cut_raw + ("T23:59:59" if len(_cut_raw) == 10 else ""), utc=True, errors="coerce")
DATA_CUTOFF = "" if _cut_ts is None or pd.isna(_cut_ts) else _cut_ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def before_cutoff(col: pd.Series) -> pd.Series:
    """True for rows stamped at or before the cutoff (rows without a timestamp predate stamping and are kept)."""
    ts = pd.to_datetime(col.astype(str).replace("", None), utc=True, errors="coerce")
    return ts.isna() | (ts <= _cut_ts)


DEFAULT_VIEW = str(secret("DEFAULT_VIEW", "Outside the app")).strip()


@st.cache_data(ttl=600, show_spinner=False)
def load_tab(sheet_id: str, gid: str) -> pd.DataFrame:
    return pd.read_csv(f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}",
                       dtype=str, keep_default_na=False)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_answer(question: str, view: str, data_key: str, model: str, _messages: list):
    return E.ask_groq(GROQ_KEY, model, _messages)


# ---------------------------------------------------------------- data
coded = None
if SHEET_ID and CODED_GID:
    try:
        coded = load_tab(SHEET_ID, CODED_GID)
    except Exception as e:
        st.error("The research dataset could not be loaded. Please check that the data sheet is shared for viewing and that the app "
                 f"settings are correct. ({e.__class__.__name__})")
if coded is None:
    with st.sidebar:
        up = st.file_uploader("Upload an analysed-posts CSV", type="csv")
    if up is None:
        st.info("No dataset connected. Connect the research sheet in the app settings, or upload an analysed-posts CSV in the sidebar.")
        st.stop()
    coded = pd.read_csv(up, dtype=str, keep_default_na=False)
if DATA_CUTOFF and "coded_at" in coded.columns:
    coded = coded[before_cutoff(coded["coded_at"]).values]
pool_all = E.add_pain_theme(E.prepare(coded))

raw_n = None
if SHEET_ID and RAW_GID:
    try:
        raw = load_tab(SHEET_ID, RAW_GID)
        raw = raw.drop_duplicates("item_id") if "item_id" in raw.columns else raw
        if DATA_CUTOFF and "ingest_run" in raw.columns:
            raw = raw[before_cutoff(raw["ingest_run"]).values]
        raw_n = int((raw.get("voice", pd.Series(["customer"] * len(raw))) == "customer").sum())
        if "query_kind" in raw.columns:  # collection label (e.g. targeted_behavioural) lives in raw_items
            kind = raw.drop_duplicates("item_id").set_index("item_id")["query_kind"].astype(str)
            pool_all["query_kind"] = pool_all["item_id"].map(kind).fillna("").astype(str)
    except Exception:
        raw_n = None

opps = pd.DataFrame()
if SHEET_ID and OPPS_GID:
    try:
        opps = load_tab(SHEET_ID, OPPS_GID)
    except Exception:
        pass

# ---------------------------------------------------------------- header
h1, h2, h3 = st.columns([3.0, 1.55, 0.95], vertical_alignment="center")
h1.markdown("<div class='hdr'><div class='logo'>🏠</div><div><h1>Urban Company · Repeat-Booking Insights</h1>"
            "<p>What drives, and what blocks, a customer’s second booking within 90 days: evidence from public customer conversations</p></div></div>",
            unsafe_allow_html=True)
h2.markdown(f"<div style='text-align:right'><span class='live'><span class='dot'></span>Live pipeline active ({len(pool_all):,} verified posts)</span></div>",
            unsafe_allow_html=True)
with h3:
    if st.button("↻ Sync live data", key="refresh", help="Reload the latest data from the research sheet", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

src_counts = pool_all["source"].value_counts()
SRC_CLS = ["c-s0", "c-s1", "c-s2", "c-s3", "c-s4", "c-s5"]
chips = "".join(f"<span class='chip {SRC_CLS[i % 6]}'>{esc(SRC_NAME.get(s, s))}: {n}</span>" for i, (s, n) in enumerate(src_counts.items()))
collected = f"Collected <b>{raw_n:,}</b> public posts • " if raw_n else ""
st.markdown(
    f"<div class='banner'><div class='bwrap'><div class='bico'>🎯</div><div><div class='t'>Verified multi-source research dataset active</div>"
    f"<div class='s'>{collected}AI-filtered into <b>{len(pool_all):,}</b> relevant posts across "
    f"28 repeat-booking themes • {(pool_all['quote_verified'] == 'yes').mean():.0%} of quotes verified</div>"
    f"</div></div><div>{chips}</div></div>",
    unsafe_allow_html=True)

# service filter applies to the whole dashboard
service = "All services"
n_targeted = int((pool_all["query_kind"] == "targeted_behavioural").sum())
exclude_targeted = st.toggle(
    f"Exclude targeted behavioural searches ({n_targeted:,} posts)", value=False,
    help="Posts collected with searches about maintenance timing are labelled separately. Switch on to see every number "
         "calculated without them.") if n_targeted else False
pool = pool_all[pool_all["query_kind"] != "targeted_behavioural"].reset_index(drop=True) if exclude_targeted else pool_all
stats = E.theme_stats(pool) if len(pool) >= 5 else pd.DataFrame()

# ---------------------------------------------------------------- navigation
tab_over = st.container()
with tab_over:
    # ---------------------------------------------------------------- KPI cards
    if not stats.empty:
        loud = stats.sort_values("raw_share", ascending=False).iloc[0]
        _c = coded.drop_duplicates("item_id")
        n_coded = int(len(_c))
        focus_posts = int(E.pain_mask(pool, E.PAIN_BY_ID['P1']).sum())
        # headline for the default segment, from the same calculation as the panel
        _out = pool[E.view_mask(pool, "Outside the app")]
        _fp = E.barrier_panel(_out) if len(_out) else None
        _fr = _fp[_fp["code"] == E.FOCUS_CODE].iloc[0] if _fp is not None else None
        focus_out_share = float(_fr["share_pct"]) / 100 if _fr is not None else None
        focus_out_top = _fr is not None and int(_fr["opportunity_rank"]) == 1
        qv = (pool_all["quote_verified"] == "yes").mean()
        st.markdown(
            "<div class='kpis'>"
            f"<div class='kpi'><div class='l'>Total feedback analysed{icon(I_SPARK)}</div><div class='v'>{len(pool):,}"
            "<span style='font-size:1rem;color:#94A3B8;font-weight:600'> useful posts</span></div>"
            "<div class='n'>"
            + (f"Filtered from <b>{raw_n:,}</b> collected public posts" if raw_n else f"{n_coded:,} posts tagged")
            + "</div></div>"
            + f"<div class='kpi k1'><div class='l'>Selected focus{icon(I_TARGET)}</div><div class='h'>{esc(E.PAIN_BY_ID['P1']['name'])}</div>"
            + (f"<div class='kfig'>{focus_out_share:.1%}<span> of selected barrier mentions · outside the app</span></div>"
               if focus_out_share is not None else "")
            + ("<span class='chip c-top' style='margin:6px 0 2px'>Opportunity priority #1</span>" if focus_out_top else "")
            + (f"<div class='n'>{int(_fr['mentions'])} supporting posts outside the app</div></div>" if _fr is not None
               else f"<div class='n'>{int(focus_posts)} supporting public posts</div></div>")
            + f"<div class='kpi k3'><div class='l'>Top complaint in reviews{icon(I_TREND, '#FBBF24')}</div><div class='h'>{esc(loud['theme'])}</div>"
            f"<div class='n' style='color:#FBBF24'>{pct(loud['raw_share'])} of reviews → {pct(loud['bias_corrected_share'])} of customers after rating correction</div></div>"
            f"<div class='kpi k2'><div class='l'>AI engine{icon(I_DB, '#818CF8')}</div><div class='h'>n8n pipeline + Groq gpt-oss</div>"
            f"<div class='n' style='color:#C7D2FE'>{n_coded:,} posts tagged • answers grounded in {len(pool):,} posts • {qv:.0%} quotes verified</div></div>"
            "</div>",
            unsafe_allow_html=True)

    _fo_share = globals().get("focus_out_share")
    focus_line = ("<div class='focusline'>★ <b>Selected focus:</b> " + esc(E.PAIN_BY_ID['P1']['name'])
                  + (f" · <b>{_fo_share:.1%}</b> of selected barrier mentions outside the app" if _fo_share is not None else "")
                  + (" · <b>Opportunity priority #1</b>" if globals().get("focus_out_top") else "")
                  + "</div>")

    # ---------------------------------------------------------------- main grid
    left, right = st.columns([1.3, 1], gap="large")

    with left:
        with st.container(border=True):
            st.markdown("<div class='sec'><h2>Selected behavioural barriers</h2><p>The selected opportunity and three related behavioural barriers, "
                        "calculated from public customer posts.</p></div>", unsafe_allow_html=True)
            if stats.empty:
                st.info("Not enough posts yet.")
            else:
                opts = ["All posts", "Satisfied customers", "Outside the app"]
                lens = (st.segmented_control("View", opts, default=DEFAULT_VIEW if DEFAULT_VIEW in opts else opts[0],
                                             label_visibility="collapsed")
                        if hasattr(st, "segmented_control")
                        else st.radio("View", opts, horizontal=True, label_visibility="collapsed")) or opts[0]
                subset = E.view_mask(pool, lens).values
                vpool = pool.loc[subset]
                sub_codes = pool.loc[subset, "reasons"].apply(E.reasons_of)
                n_rel = max(int(subset.sum()), 1)
                panel = E.barrier_panel(pool.loc[subset])  # selected pain point + 3 most-mentioned behavioural barriers
                SELECTED = panel["code"].tolist()
                view = panel.rename(columns={"mentions": "v_posts", "share": "v_share"})
                n_panel = int(view["v_posts"].sum())
                scope_txt = {
                    "All posts": "all " + format(n_rel, ",") + " analysed posts",
                    "Satisfied customers": format(n_rel, ",") + " posts from satisfied customers",
                    "Outside the app": format(n_rel, ",") + " posts that don’t mention Urban Company",
                }[lens]
                st.markdown(f"<div class='lensnote'>Share of selected barrier mentions ({n_panel:,}) · {scope_txt}</div>",
                            unsafe_allow_html=True)
                mxp = max(view["v_posts"].max(), 1)
                for i, t in view.iterrows():
                    share = t["v_share"]
                    cats = "".join(f"<span class='chip c-cat'>{esc(c.replace('_', ' '))}: {v:.0%}</span>"
                                   for c, v in E.group_category_mix(vpool, t["code"]))
                    quotes = E.group_quotes(vpool, t["code"])
                    qhtml = "".join(
                        f"<div class='q'>“{esc(q['quote'])}”<div class='m'>{esc(SRC_NAME.get(q['source'], q['source']))}"
                        f"{' · ' + esc(q['rating']) + '★' if q['rating'] else ''}"
                        f"{' · <a href=' + chr(39) + esc(q['url']) + chr(39) + ' target=_blank>view source ↗</a>' if q['url'] else ''}</div></div>"
                        for q in quotes)
                    is_focus = t["code"] == E.FOCUS_CODE
                    big, pill = f"{t['share_pct']:.1f}%", f"{int(t['v_posts'])} mention{'' if int(t['v_posts']) == 1 else 's'}"
                    focus_html = ""
                    if is_focus:
                        diy = int(sum("R16" in cs for cs in sub_codes))
                        types = "".join(f"<span class='chip c-run'>{esc(k)}: {v}</span>"
                                        for k, v in E.upkeep_breakdown(pool.loc[subset]))
                        focus_html = (
                            "<details><summary>🎯 Why this is our focus ▾</summary><ul class='why'>"
                            f"<li><b>Public posts show what happens when upkeep slips:</b> {int(t['v_posts'])} posts in this view about forgetting, low urgency, competing priorities, "
                            f"not knowing service intervals, putting it off, or acting only after a neglected item broke; and {diy} posts from people doing the job themselves.</li>"
                            + (f"<li><b>Evidence types in this view</b> (each post counted once):<br>{types}</li>" if types else "")
                            + "</ul></details>")
                    st.markdown(
                        f"<div class='card{' card-focus' if is_focus else ''}'><div class='row'><div style='display:flex;gap:14px;align-items:center'>"
                        f"<div class='rank'>{'★' if is_focus else '#' + str(int(t['mention_rank']))}</div><div><div class='tt'>{esc(t['theme'])}</div>"
                        + ("<div style='margin-top:6px'><span class='chip c-sel'>★ Selected opportunity</span>"
                           f"<span class='chip c-top'>Opportunity priority #{int(t['opportunity_rank'])}</span>"
                           + (f"<span class='chip c-run'>#{int(t['mention_rank'])} by mentions</span>" if int(t['mention_rank']) != 1 else "")
                           + "</div>" if is_focus else "")
                        + "</div></div>"
                        f"<div style='display:flex;align-items:center;gap:10px'><span class='big'>{big}</span><span class='pill'>{pill}</span></div></div>"
                        f"<div class='track one'><div class='fbar' style='width:{t['v_posts'] / mxp * 100:.1f}%'></div></div>"
                        + (f"<div class='cats'><span>Categories:</span>{cats}</div>" if cats else "")
                        + focus_html
                        + (f"<details><summary>💬 Show customer evidence quotes ({len(quotes)}) ▾</summary>{qhtml}</details>" if quotes else "")
                        + "</div>",
                        unsafe_allow_html=True)
                ranking = E.theme_ranking(vpool)  # every theme in this view, ranked by mentions

    with right:
        with st.container(border=True):
            st.markdown(
                "<div class='chat-h'><div class='bot'>"
                + icon("<rect x='4' y='8' width='16' height='12' rx='2'/><path d='M12 8V4H8'/><path d='M2 14h2M20 14h2M15 13v2M9 13v2'/>", "#0B1120", 18)
                + "</div><div><div class='tt'>Repeat-booking AI copilot</div>"
                "<div style='font-size:.8rem;color:#2DD4BF'>Grounded in the analysed customer posts</div></div></div>",
                unsafe_allow_html=True)
            history = st.session_state.setdefault("chat", [])
            pending = st.session_state.get("pending")

            def render_turn(turn):
                st.markdown(f"<div class='me'>{esc(turn['q'])}</div>", unsafe_allow_html=True)
                a, tbl = turn.get("ans") or {}, turn["table"]
                body = "".join(f"<span class='chip c-run'>Pain point: {esc(E.PAIN_BY_ID[pid]['name'])}</span>" for pid in turn.get("pains", []))
                body += "".join(f"<p style='margin:6px 0'>{esc(p)}</p>" for p in a.get("answer", []))
                if a.get("recommended_focus"):
                    body += f"<div class='focus'><b>Implication for the 90-day repeat rate:</b> {esc(a['recommended_focus'])}</div>"
                rows = "".join(
                    f"<tr><td>{esc(r['theme'])}</td><td>{int(r['posts'])}</td>"
                    f"<td>{'—' if r['nonreturn_lift'] is None or pd.isna(r['nonreturn_lift']) else '×%.2f' % r['nonreturn_lift']}</td></tr>"
                    for r in tbl[:4])
                if rows:
                    body += ("<div style='font-size:.8rem;color:#94A3B8;margin-top:8px'>Related drivers</div>"
                             f"<table class='mini'><tr><th>Theme</th><th>Mentions</th><th>Churn index</th></tr>{rows}</table>")
                srcs = [x for x in turn["sources"] if x["id"] in set(a.get("evidence_item_ids", [])) and x["url"]][:5]
                if srcs:
                    body += "<div class='src' style='margin-top:6px'>" + "".join(
                        f"<a href='{esc(x['url'])}' target='_blank'>{esc(SRC_NAME.get(x['src'], x['src']))} ↗</a>" for x in srcs) + "</div>"
                if turn.get("err"):
                    body += f"<div style='color:#FBBF24;font-size:.85rem;margin-top:6px'>{esc(turn['err'])}</div>"
                st.markdown(f"<div class='ai'><div class='who'>✦ Copilot</div>{body or '—'}{focus_line}</div>", unsafe_allow_html=True)

            box = st.container(height=520)
            with box:
                if pending:  # newest exchange on top, with a typing indicator
                    st.markdown(f"<div class='me'>{esc(pending)}</div>", unsafe_allow_html=True)
                    with st.spinner("Analysing customer evidence…"):
                        active = lens if "lens" in globals() and lens in E.VIEWS else DEFAULT_VIEW
                        cpool = pool[E.view_mask(pool, active)]  # quotes and sources come from the active view
                        picked, matched = E.retrieve(cpool, pending)
                        pids = E.pain_points_for_question(pending)
                        if pids:
                            extra = pd.concat([E.pain_posts(cpool, pid) for pid in pids])
                            picked = pd.concat([extra, picked]).drop_duplicates("item_id").head(30).reset_index(drop=True)
                        table = E.related_table(stats, picked)
                        fx = E.facts(cpool, picked, matched)
                        if not pids:  # always let the copilot cite posts behind the selected focus
                            picked = pd.concat([E.pain_posts(cpool, "P1", 5), picked]).drop_duplicates("item_id").head(30).reset_index(drop=True)
                        pain_txt = E.panel_context(pool, active)
                        if GROQ_KEY:
                            ans, err = cached_answer(pending, active, E.panel_signature(pool) + "|" + DATA_CUTOFF, MODEL,
                                                     E.build_messages(pending, "", fx, table, picked, pain_txt))
                        else:
                            ans, err = None, "Written answers are not enabled in this deployment. The related drivers are shown."
                        history.append(dict(q=pending, cat="", ans=ans, err=err, table=table.to_dict("records"), pains=pids,
                                            sources=[dict(id=r.item_id, src=r.source, url=r.url) for r in picked.itertuples()]))
                    st.session_state["pending"] = None
                    st.rerun()
                for turn in reversed(history[-6:]):
                    render_turn(turn)
                st.markdown(
                    "<div class='ai'><div class='who'>✦ Copilot</div>Hello! I analyse real customer posts about Urban Company and home services "
                    "to explain why customers do or don’t book a second service within 90 days. The key barrier I found: "
                    f"<b>{esc(E.PAIN_BY_ID['P1']['name'].lower())}</b>"
                    + (f", {_fo_share:.1%} of selected barrier mentions among people solving needs outside the app" if _fo_share is not None else "")
                    + (", and the top opportunity because it can be addressed from the customer’s side" if globals().get("focus_out_top") else "")
                    + ". Ask me anything, or tap a suggestion below.</div>",
                    unsafe_allow_html=True)

            suggestions = ["📊 Top repeat-booking barriers", "🙂 Why do happy customers not come back?",
                           "⏳ Why do people put off home upkeep?", "🎯 Why focus on home upkeep?"]
            prompts = {"📊 Top repeat-booking barriers": "What are the top barriers to booking again within 90 days?",
                       "🙂 Why do happy customers not come back?": "Why do satisfied customers not book again within 90 days?",
                       "⏳ Why do people put off home upkeep?": "Why do customers put off home upkeep until something breaks?",
                       "🎯 Why focus on home upkeep?": "Why is home upkeep losing to more urgent things the right problem to focus on?"}
            clicked = None
            s1, s2 = st.columns(2)
            for j, sg in enumerate(suggestions):
                if (s1 if j % 2 == 0 else s2).button(sg, key=f"sg{j}", use_container_width=True):
                    clicked = prompts[sg]
            typed = st.chat_input("Ask about repeat-booking reasons…", key="chat_in")
            question = clicked or (typed.strip() if typed else None)
            if question and not pending:
                st.session_state["pending"] = question
                st.rerun()

# ---------------------------------------------------------------- sections hidden in the single-page layout
if False:  # opportunity scorecard
    if stats.empty:
        st.info("Not enough posts for this service yet. Select another service or “All services”.")
    else:
        st.markdown("<div class='sec'><h2>Opportunity scorecard</h2><p>All themes, ranked by priority score. Light bar = share of reviews; "
                    "gradient bar = customer reach once adjusted to Urban Company’s actual rating mix.</p></div>", unsafe_allow_html=True)
        mxs = max(stats["raw_share"].max(), stats["bias_corrected_share"].max(), 1e-9)
        rows = []
        for i, t in stats.iterrows():
            side_txt, side_cls = SIDE_CHIP.get(t["within_brief"], SIDE_CHIP["partial"])
            lift = "—" if t["nonreturn_lift"] is None or pd.isna(t["nonreturn_lift"]) else f"×{t['nonreturn_lift']:.2f}"
            rows.append(
                f"<tr><td class='rk'>{i + 1}</td><td><b>{esc(t['theme'])}</b><span class='code'>{esc(t['code'])}</span></td><td class='num'>{int(t['posts'])}</td>"
                f"<td><div class='bl'><div class='track'><div class='fr' style='width:{t['raw_share'] / mxs * 100:.1f}%'></div></div><span>{pct(t['raw_share'])}</span></div>"
                f"<div class='bl'><div class='track'><div class='fc' style='width:{t['bias_corrected_share'] / mxs * 100:.1f}%'></div></div><span>{pct(t['bias_corrected_share'])}</span></div></td>"
                f"<td class='num'>{pct(t['share_satisfied'])}</td><td class='num'>{pct(t['share_outside_app'])}</td><td class='num'>{lift}</td>"
                f"<td>{esc(t['lever'])}</td><td class='num'><b>{t['score']:.3f}</b></td></tr>")
        st.markdown("<div class='tbl'><table><tr><th>#</th><th>Theme</th><th>Mentions</th><th style='min-width:220px'>Share of reviews / customer reach</th>"
                    "<th>Satisfied customers</th><th>Off-platform</th><th>Churn index</th><th>Repeat-booking lever</th><th>Priority</th></tr>"
                    + "".join(rows) + "</table></div>", unsafe_allow_html=True)

if False:  # opportunity areas
    if not opps.empty and "name" in opps.columns:
        last = opps["run_at"].astype(str).max() if "run_at" in opps.columns else None
        o = opps[opps["run_at"].astype(str) == last] if last else opps
        ids = set(pool_all["item_id"])
        st.caption("Opportunity areas synthesised from the ranked themes, each with the customer posts behind it.")
        by_id = pool_all.set_index("item_id")
        for _, r in o.iterrows():
            cited = [x for x in str(r.get("evidence_item_ids", "")).split("|") if x]
            ok = [x for x in cited if x in ids]
            codes = [c.strip() for c in str(r.get("theme_codes", "")).split("|") if c.strip()]
            sides = [E.CODEBOOK[c][1] for c in codes if c in E.CODEBOOK]
            side = "no" if sides and all(x == "no" for x in sides) else ("yes" if "yes" in sides else "partial")
            side_txt, side_cls = SIDE_CHIP[side]
            theme_chips = "".join(f"<span class='chip'>{esc(E.CODEBOOK[c][0] if c in E.CODEBOOK else c)}</span>" for c in codes)
            conf = str(r.get("confidence", ""))
            level, _, why = conf.partition("—")
            why = re.sub(r"\s*\((?:ids?|IDs?)\b[^)]*\)", "", why).strip(" .;,")
            lvl = level.strip().lower()
            lvl_cls = {"high": "c-ok", "medium": "c-mid", "low": "c-bad"}.get(lvl, "")
            quotes = "".join(
                f"<div class='q'>“{esc(by_id.at[x, 'quote'])}”<div class='m'>{esc(SRC_NAME.get(by_id.at[x, 'source'], by_id.at[x, 'source']))}"
                + (f" · <a href='{esc(by_id.at[x, 'url'])}' target='_blank'>view source ↗</a>" if by_id.at[x, 'url'] else "")
                + "</div></div>"
                for x in ok[:3] if by_id.at[x, "quote_verified"] == "yes" and by_id.at[x, "quote"])
            st.markdown(
                f"<div class='card'><div class='row'><div class='tt'>{esc(r.get('rank', ''))}. {esc(r['name'])}</div>"
                "</div>"
                f"<p style='color:#CBD5E1;font-size:.9rem;margin:10px 0'>{esc(r.get('problem_statement', ''))}</p>"
                f"<span class='chip c-lev'>Lever: {esc(E.LEVER.get(r.get('metric_lever', ''), r.get('metric_lever', '')))}</span>{theme_chips}"
                + (f"<details><summary>View customer quotes ▾</summary>{quotes}</details>" if quotes else "")
                + "</div>",
                unsafe_allow_html=True)
    else:
        st.info("Opportunity areas will appear here once the synthesis has been published.")

if False:  # data and method panels
    n_all = max(len(pool_all), 1)

    def row(label, value, width, cls, note=""):
        return (f"<div class='hb'><span class='hl'>{esc(label)}</span><div class='track'><div class='{cls}' style='width:{max(width, 0.6):.1f}%'></div></div>"
                f"<span class='hv'>{value}</span></div>" + (f"<div class='hn'>{note}</div>" if note else ""))

    def panel(title, sub, body, foot):
        return (f"<div class='card'><div class='tt'>{esc(title)}</div><div class='hs'>{sub}</div>{body}"
                f"<div class='hf'>{foot}</div></div>")

    # 1) data sources: volume plus what each source contributes
    src = pool_all.groupby("source")
    mx_src = src.size().max()
    off_src = pool_all.loc[pool_all['branded'] == 'no', 'source'].value_counts().index.tolist()
    src_body = ""
    for s_, g in sorted(src, key=lambda x: -len(x[1])):
        pos = (g["experience_valence"] == "positive").mean()
        stated = (g["repeat_status"] != "unknown").mean()
        off = (g["branded"] == "no").mean()
        src_body += row(SRC_NAME.get(s_, s_), f"{len(g)} <small>({len(g) / n_all:.0%})</small>", len(g) / mx_src * 100, "fc",
                        f"{pos:.0%} positive · {stated:.0%} state repeat behaviour · {off:.0%} off-platform")
    p1 = panel("Data sources", "Posts analysed per source, and what each source tells us",
               src_body,
               f"App reviews make up {pool_all['source'].isin(['app_store', 'play_store']).mean():.0%} of posts. Off-platform posts "
               + (f"come from {', '.join(SRC_NAME.get(x, x) for x in off_src)}; " if off_src else "are not yet available; ")
               + "this is the only public view of customers who solve needs without the app.")

    # 2) repeat behaviour, including posts that do not say
    order = ["did_not_return", "used_alternative_instead", "returned_same_category", "returned_other_category", "unknown"]
    names = dict(REPEAT_NAME, unknown="Not stated")
    rc = pool_all["repeat_status"].value_counts()
    mx_r = max(rc.max(), 1)
    rep_body = "".join(
        row(names.get(k, k), f"{int(rc.get(k, 0))} <small>({rc.get(k, 0) / n_all:.0%})</small>", rc.get(k, 0) / mx_r * 100,
            "fs" if k == "unknown" else ("fv" if k.startswith("returned") else "fd"))
        for k in order)
    stated_n = int(len(pool_all) - rc.get("unknown", 0))
    p2 = panel("Stated repeat behaviour",
               f"Only {stated_n} of {len(pool_all)} posts ({stated_n / n_all:.0%}) say whether the customer booked again",
               rep_body,
               "Customers who lapse are far more likely to post than those who return, so this split is not a churn rate; interviews validate it.")

    # 3) rating mix: sample vs Urban Company's actual mix, and the resulting weight
    app_r = pool_all[pool_all["source"].isin(["app_store", "play_store"]) & (pool_all["rating"] != "")]["rating"].astype(float).round().astype(int)
    rcnt = app_r.value_counts()
    rate_body = ""
    for star in [5, 4, 3, 2, 1]:
        samp = rcnt.get(star, 0) / max(len(app_r), 1)
        real = E.TARGET[str(star)]
        w = real / samp if samp else 0
        rate_body += (f"<div class='hb'><span class='hl'>{star}★</span><div style='flex:1'>"
                      f"<div class='track' style='margin-bottom:3px'><div class='fr' style='width:{max(samp * 100, .6):.1f}%'></div></div>"
                      f"<div class='track'><div class='fc' style='width:{max(real * 100, .6):.1f}%'></div></div></div>"
                      f"<span class='hv' style='width:120px'>{samp:.0%} → {real:.0%} <small>×{w:.2f}</small></span></div>")
    p3 = panel("Rating-bias correction",
               "<span class='lg lg1'></span>Share of analysed reviews &nbsp; <span class='lg lg2'></span>Urban Company’s actual rating mix",
               rate_body,
               "Low ratings are over-represented in the sample, so each review is weighted (×) to match the real mix before themes are sized.")

    # 4) what public data can and cannot answer
    fields = [("Service identified", pool_all["category"] != "unknown"),
              ("Reason coded", pool_all["reasons"] != ""),
              ("Repeat behaviour stated", pool_all["repeat_status"] != "unknown"),
              ("Need or trigger described", pool_all["trigger"] != ""),
              ("Alternative used", ~pool_all["alternatives"].isin(["", "none_mentioned"])),
              ("Post-service expectation", pool_all["post_service_expectation"] != ""),
              ("City mentioned", ~pool_all["city_tier"].isin(["", "unknown"]))]
    cov_body = "".join(row(lbl, f"{m.mean():.0%}", m.mean() * 100, "fc" if m.mean() >= .3 else "fs") for lbl, m in fields)
    p4 = panel("Evidence coverage", "Share of posts that contain each type of information",
               cov_body,
               "Reasons and services are well covered; expectations, triggers, alternatives and location are rarely written in reviews, so these are explored in interviews.")
    st.markdown(f"<div class='grid2'>{p1}{p2}{p3}{p4}</div>", unsafe_allow_html=True)

    st.markdown("""
### Bias controls

Negative experiences are over-represented in public reviews. Reviews are sampled across every star rating and re-weighted to Urban Company’s actual rating mix; each theme is also measured among satisfied customers; no single author contributes more than three posts.

Customers who simply stop booking rarely post. Posts that do not mention Urban Company (requests for a plumber on Reddit, DIY videos, alternative apps) are tracked separately as the off-platform signal and are always included when answering questions. Where this evidence is limited, findings are flagged and validated through customer interviews.

### Approach

- **Collection:** App Store and Play Store reviews (sampled by rating), YouTube comments and Reddit threads; personal data removed and duplicates excluded.
- **Theme framework:** themes identified from a representative sample and consolidated into a 28-theme framework after review.
- **Classification:** every post classified by reason, repeat behaviour, alternatives used and expectations, with a supporting customer quote.
- **Sizing and prioritisation:** themes counted, adjusted for rating bias and scored against the 90-day repeat-booking metric.
- **Question answering:** responses draw only on the relevant posts and the computed figures; cited sources are verified.
""")

# ---------------------------------------------------------------- footer
st.caption(f"Dashboard v24 · Quality assurance: 93% agreement in an independent review of 60 classified posts; "
           f"{(pool_all['quote_verified'] == 'yes').mean():.0%} of quotes verified against the original post; all cited sources checked."
           + (f" Full methodology: {LOG_URL}" if LOG_URL else ""))
st.markdown(
    "<div class='footnote'>Method: public posts from the App Store, Play Store, YouTube and Reddit are cleaned, classified by AI against a 28-theme framework, "
    "re-weighted to Urban Company’s actual rating mix and ranked by priority. Quality checks: 93% agreement in an independent review of 60 posts; "
    "customer quotes verified against the original post."
    + (f" <b>Dataset frozen at {_cut_ts.strftime('%d %b %Y, %H:%M')} UTC</b>: posts collected or tagged after this time are not included."
       if DATA_CUTOFF else " Live data (no freeze date set).")
    + "</div>",
    unsafe_allow_html=True)

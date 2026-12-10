"""Slide-deck visual language for the Streamlit UI (presentation only).

Matches the FELLAH AI pitch deck: night-field background with a faint sunset glow, lime/neon-green
glass accents, numbered agent "staircase", mono kickers. Two typefaces:
  * Playfair Display (regular + italic) for display titles
  * JetBrains Mono for everything else
Fonts load from Google Fonts when online; offline they fall back to local serif / monospace fonts.
"""
from __future__ import annotations

import html

import streamlit as st

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Playfair+Display:ital,wght@0,400;0,600;0,700;1,400;1,600&family=JetBrains+Mono:wght@400;500;700;800&display=swap');
:root{
  --bg:#050805;--bg2:rgba(12,20,10,.78);--bg3:#0f190d;--line:rgba(198,241,53,.16);--line2:rgba(198,241,53,.32);
  --lime:#c6f135;--neon:#6dff2e;--green:#3fd11a;--white:#f1f5ea;--dim:#8d9d80;--dim2:rgba(198,241,53,.06);
  --red:#ff5a4f;--amber:#ffc23d;
  --mono:'JetBrains Mono','Cascadia Mono','Fira Code',Consolas,'DejaVu Sans Mono',monospace;
  --serif:'Playfair Display','Playfair',Georgia,'Times New Roman',serif;
  --glow:0 0 22px rgba(109,255,46,.28),0 0 48px rgba(109,255,46,.08);
}
html,body,.stApp,[class*="st-"],button,input,textarea,select,code,pre,p,li,label,span,div{font-family:var(--mono)}
.stApp{color:var(--white);
  background:
    radial-gradient(ellipse 60% 38% at 82% 0%,rgba(255,150,40,.13),transparent 70%),
    radial-gradient(ellipse 70% 45% at 15% 105%,rgba(80,255,30,.10),transparent 70%),
    linear-gradient(180deg,#070b07 0%,#050805 55%,#081108 100%)!important;background-attachment:fixed!important}
::selection{background:rgba(198,241,53,.3);color:#fff}
[data-testid="stHeader"]{background:transparent;height:2.2rem}
[data-testid="stToolbar"],[data-testid="stDecoration"],#MainMenu,footer,[data-testid="stStatusWidget"]{display:none!important}
[data-testid="stMainBlockContainer"],.block-container{max-width:1520px;padding-top:1rem;padding-bottom:1.5rem}
p,li,label,span{font-size:.86rem}
a{color:var(--lime)!important;text-decoration:none}
code{background:var(--bg3)!important;color:var(--lime)!important;border:1px solid var(--line);border-radius:4px;padding:0 .3em}
/* sidebar */
[data-testid="stSidebar"]{background:rgba(6,11,6,.94)!important;border-right:1px solid var(--line)}
[data-testid="stSidebar"] *{font-size:.78rem}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:.3rem .45rem;border-radius:6px;width:100%}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:var(--dim2)}
/* buttons */
.stButton>button{background:rgba(198,241,53,.04)!important;border:1px solid var(--line2)!important;color:var(--white)!important;
  border-radius:8px!important;font-size:.78rem!important;font-weight:500;letter-spacing:.02em;transition:all .15s ease}
.stButton>button:hover{border-color:var(--lime)!important;color:var(--lime)!important;box-shadow:var(--glow);transform:translateY(-1px)}
.stButton>button[kind="primary"],[data-testid="stBaseButton-primary"]{
  background:linear-gradient(180deg,rgba(109,255,46,.22),rgba(63,209,26,.10))!important;border-color:var(--neon)!important;
  color:var(--lime)!important;font-weight:700!important}
/* inputs */
textarea,input,[data-baseweb="select"]>div{background:rgba(8,14,7,.9)!important;color:var(--white)!important;
  border-color:var(--line2)!important;border-radius:8px!important}
textarea:focus,input:focus{border-color:var(--lime)!important;box-shadow:var(--glow)!important}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]){border-color:var(--line)!important;
  background:var(--bg2);border-radius:12px!important;backdrop-filter:blur(4px)}
/* tabs */
[data-baseweb="tab-list"]{gap:.2rem;border-bottom:1px solid var(--line)}
button[data-baseweb="tab"]{padding:.55rem 1rem!important;background:transparent}
button[data-baseweb="tab"] p{font-size:.74rem!important;color:var(--dim);font-weight:500}
button[data-baseweb="tab"][aria-selected="true"] p{color:var(--lime)!important;font-weight:700}
[data-baseweb="tab-highlight"]{background:var(--lime)!important;height:2px}
[data-baseweb="tab-border"]{display:none}
[data-testid="stExpander"] details{background:var(--bg2);border:1px solid var(--line)!important;border-radius:10px}
[data-testid="stExpander"] summary p{font-size:.78rem;color:var(--dim)}
[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:10px}
[data-testid="stCaptionContainer"],small{color:var(--dim)!important}

/* slide header */
.sl-head{display:flex;align-items:flex-start;gap:1rem;margin:.2rem 0 1.3rem}
.sl-head .l{flex:1;min-width:0}
.sl-kicker{color:var(--lime);font-weight:800;font-size:.95rem;letter-spacing:.04em;text-transform:uppercase}
.sl-title{font-family:var(--serif)!important;font-size:3.1rem;line-height:1.08;color:var(--white);margin:.35rem 0 .55rem;font-weight:400;letter-spacing:-.01em}
.sl-title em{font-family:var(--serif)!important;font-style:italic;color:var(--lime);text-shadow:0 0 28px rgba(198,241,53,.28)}
.sl-sub{color:var(--white);font-size:1.02rem;letter-spacing:.01em}
.sl-sub2{color:var(--lime);font-weight:700;font-size:.9rem;margin-top:.35rem}
.sl-pill{border:2px solid var(--lime);color:var(--lime);border-radius:999px;padding:.25rem .9rem;font-weight:700;font-size:1rem;white-space:nowrap}
.sl-badges{display:flex;gap:.5rem;flex-wrap:wrap;margin-top:.8rem}
.sl-badge{border:1px solid var(--line2);border-radius:999px;padding:.12rem .7rem;font-size:.66rem;letter-spacing:.07em;text-transform:uppercase;color:var(--dim)}
.sl-badge.on{color:var(--lime);border-color:var(--lime)}.sl-badge.warn{color:var(--amber);border-color:rgba(255,194,61,.5)}
/* section titles */
.sl-sec{display:flex;align-items:baseline;gap:.6rem;margin:.4rem 0 .7rem}
.sl-sec .t{color:var(--lime);font-weight:800;font-size:.82rem;letter-spacing:.08em;text-transform:uppercase}
.sl-sec .n{color:var(--neon);font-weight:800;font-size:.82rem}
.sl-sec .m{margin-left:auto;color:var(--dim);font-size:.72rem}
/* stat cards = glass steps */
.sl-stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.8rem;margin-bottom:1.4rem}
.sl-stat{position:relative;border:1px solid var(--line2);border-radius:12px;padding:.85rem 1rem .9rem;overflow:hidden;
  background:linear-gradient(180deg,rgba(109,255,46,.10),rgba(20,40,10,.35) 60%,rgba(8,14,7,.6));box-shadow:inset 0 1px 0 rgba(198,241,53,.35)}
.sl-stat:after{content:'';position:absolute;left:0;right:0;bottom:0;height:3px;background:linear-gradient(90deg,var(--green),var(--lime));opacity:.75}
.sl-stat .k{font-size:.64rem;color:var(--dim);text-transform:uppercase;letter-spacing:.1em}
.sl-stat .v{font-size:1.65rem;color:var(--lime);font-weight:800;margin-top:.2rem;text-shadow:0 0 18px rgba(198,241,53,.25)}
.sl-stat .v small{font-size:.72rem;color:var(--dim);font-weight:500}
/* message / terminal blocks */
.sl-msg{background:rgba(8,14,7,.82);border:1px solid var(--line);border-left:3px solid var(--lime);border-radius:10px;padding:1rem 1.15rem;
  font-size:.9rem;line-height:1.7}
.sl-msg .who{color:var(--lime);font-weight:800;font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;margin-bottom:.4rem}
.sl-msg .out{color:var(--white)}
.sl-msg .gloss{color:var(--dim);font-size:.76rem;margin-top:.7rem;border-top:1px dashed var(--line2);padding-top:.55rem}
.sl-msg.ok{border-left-color:var(--neon);box-shadow:inset 3px 0 18px -10px var(--neon)}
.sl-msg.warn{border-left-color:var(--amber)}.sl-msg.warn .who{color:var(--amber)}
.sl-msg.err{border-left-color:var(--red)}.sl-msg.err .who{color:var(--red)}
.sl-meta{font-size:.7rem;color:var(--dim);margin:.55rem 0 .7rem;display:flex;flex-wrap:wrap;gap:1rem}
.sl-meta b{color:var(--lime);font-weight:700}
.sl-row{display:flex;gap:.75rem;align-items:flex-start;padding:.55rem .2rem;border-bottom:1px solid var(--dim2);font-size:.82rem}
.sl-row:last-child{border-bottom:none}
.sl-row .ic{color:var(--neon);flex-shrink:0;font-weight:800}.sl-row.off .ic{color:var(--dim)}
.sl-row .t{color:var(--white)}.sl-row.off .t{color:var(--dim);text-decoration:line-through}
.sl-row .s{display:block;color:var(--dim);font-size:.7rem;margin-top:.12rem}
/* agent staircase */
.sl-stairs{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));align-items:end;gap:0;margin:.4rem 0 0;padding-top:.5rem}
.sl-step{display:flex;flex-direction:column;align-items:center;text-align:center;transition:opacity .2s}
.sl-step.idle{opacity:.32}
.sl-step .num{color:var(--lime);font-weight:800;font-size:1.25rem}
.sl-step .nm{color:var(--lime);font-weight:800;font-size:.88rem;letter-spacing:.03em;margin:.1rem 0 .25rem}
.sl-step .ds{color:var(--white);font-size:.7rem;line-height:1.4;max-width:12rem;min-height:2.9rem;padding:0 .3rem}
.sl-step .st{font-size:.6rem;letter-spacing:.08em;text-transform:uppercase;margin:.45rem 0 .35rem;padding:.08rem .5rem;border-radius:999px;border:1px solid var(--line2);color:var(--dim)}
.sl-step .st.ran{color:#06140a;background:var(--lime);border-color:var(--lime);font-weight:800}
.sl-step .st.reused{color:var(--lime);border-color:var(--lime)}
.sl-step svg{width:46px;height:46px;stroke:var(--neon);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;
  filter:drop-shadow(0 0 8px rgba(109,255,46,.55));margin-bottom:.4rem}
.sl-step .blk{width:100%;border:1px solid rgba(109,255,46,.65);border-bottom:none;border-radius:4px 4px 0 0;
  background:linear-gradient(180deg,rgba(150,255,60,.55),rgba(63,209,26,.28) 18%,rgba(30,90,10,.22) 70%,rgba(20,60,8,.35));
  box-shadow:inset 0 2px 0 rgba(220,255,140,.65),0 0 24px rgba(109,255,46,.18)}
.sl-step.idle .blk{background:linear-gradient(180deg,rgba(109,255,46,.15),rgba(20,60,8,.12));box-shadow:none}
.sl-base{border-top:2px solid rgba(109,255,46,.55);padding-top:.7rem;margin-bottom:1.2rem}
.sl-base div{font-size:.8rem;color:var(--white);margin:.2rem 0}
.sl-base b{color:var(--lime);font-weight:800;letter-spacing:.03em;margin-right:.5rem}
/* tables */
.sl-table{width:100%;border-collapse:separate;border-spacing:0;font-size:.8rem;background:var(--bg2);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.sl-table th{color:var(--lime);font-weight:800;text-transform:uppercase;font-size:.66rem;letter-spacing:.08em;text-align:left;
  padding:.65rem .9rem;border-bottom:1px solid var(--line2);background:rgba(109,255,46,.06)}
.sl-table th small{display:block;color:var(--dim);font-weight:500;letter-spacing:.04em;text-transform:none}
.sl-table td{padding:.6rem .9rem;border-bottom:1px solid var(--dim2);color:var(--white);vertical-align:top}
.sl-table tr:last-child td{border-bottom:none}
.sl-table td.ok{color:var(--lime);font-weight:800}.sl-table td.bad{color:var(--red);font-weight:700}
.sl-table td.bad small{display:block;color:var(--dim);font-size:.66rem;font-weight:400}
.sl-table tr.win td{background:rgba(109,255,46,.07)}.sl-table tr.win td:first-child{color:var(--lime);font-weight:800}
.sl-log{background:rgba(6,10,5,.9);border:1px solid var(--line);border-radius:12px;padding:.6rem .2rem;font-size:.74rem;line-height:1.6;max-height:560px;overflow:auto}
.sl-log .l{display:grid;grid-template-columns:2rem 9.5rem 11.5rem 1fr;gap:.6rem;padding:.14rem .9rem}
.sl-log .l:hover{background:var(--dim2)}
.sl-log .n{color:var(--dim)}.sl-log .st{color:var(--lime);font-weight:700}.sl-log .a{color:var(--neon)}
.sl-log .d{color:var(--white);word-break:break-word}.sl-log .d i{color:var(--dim);font-style:normal}
.sl-alert{background:rgba(40,8,6,.45);border:1px solid rgba(255,90,79,.35);border-left:3px solid var(--red);border-radius:10px;
  padding:.65rem .9rem;font-size:.8rem;margin-bottom:.55rem;color:var(--white)}
.sl-alert .h{color:var(--red);font-weight:800;margin-right:.45rem}.sl-alert small{display:block;color:var(--dim);margin-top:.25rem}
/* footer band */
.sl-foot{margin-top:2.4rem;border-top:1px solid var(--line2);padding-top:1.1rem;text-align:center}
.sl-foot .h{color:var(--lime);font-weight:800;font-size:1.5rem;letter-spacing:.04em}
.sl-foot .p{color:var(--white);font-size:.92rem;margin-top:.4rem}.sl-foot .p b{color:var(--lime)}
.sl-foot .s{color:var(--dim);font-size:.66rem;margin-top:.9rem;letter-spacing:.06em}
.sl-side-h{color:var(--lime);font-weight:800;letter-spacing:.12em;text-transform:uppercase;font-size:.72rem;margin:.3rem 0 .6rem}
.sl-neo{font-size:.72rem;line-height:1.8;color:var(--dim);border-top:1px solid var(--line);padding-top:.8rem;margin-top:.9rem}
.sl-neo b{color:var(--lime);font-weight:700}.sl-neo span{color:var(--white)}
.cursor{display:inline-block;width:.45em;height:.9em;background:var(--lime);vertical-align:-.05em;margin-left:.15em;animation:blink 1.1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
@media (max-width:1000px){.sl-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.sl-stairs{grid-template-columns:repeat(2,1fr);gap:1rem}
  .sl-step .blk{display:none}.sl-title{font-size:2.2rem}.sl-log .l{grid-template-columns:2rem 1fr}}
"""

ICONS = {
    "saqi": '<path d="M12 2.5C9 7 6 10.2 6 14a6 6 0 0 0 12 0c0-3.8-3-7-6-11.5z"/><path d="M9.5 15a2.5 2.5 0 0 0 2.5 2.5"/>',
    "nabat": '<path d="M4 20c0-9 6-15 16-16-1 10-7 16-16 16z"/><path d="M4 20 13 11"/><circle cx="16.5" cy="16.5" r="2.6"/><path d="m18.4 18.4 2.3 2.3"/>',
    "mal": '<ellipse cx="9" cy="6" rx="6" ry="2.5"/><path d="M3 6v4c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5V6"/>'
           '<ellipse cx="15" cy="13.5" rx="6" ry="2.5"/><path d="M9 13.5v4c0 1.4 2.7 2.5 6 2.5s6-1.1 6-2.5v-4"/>',
    "souk": '<path d="M3 9l2-5h14l2 5"/><path d="M3 9h18v1.5a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0z"/><path d="M5 13.5V20h14v-6.5"/>'
            '<path d="M9 20v-4h6v4"/>',
    "l-khatar": '<path d="M12 3 2 20h20z"/><path d="M9 13.5a2.2 2.2 0 0 1 4.2-.8 1.8 1.8 0 1 1 .8 3.3H9.5a1.5 1.5 0 0 1-.5-2.5z"/>',
    "assas-investigator": '<path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z"/><circle cx="11" cy="11" r="3"/><path d="m13.2 13.2 2.6 2.6"/>',
    "l-m3allem": '<path d="M12 6l6 3.4v6.6L12 19.5 6 16V9.4z"/><path d="M6 9.4 12 13l6-3.6M12 13v6.5"/>'
                 '<circle cx="12" cy="2.6" r="1.1"/><circle cx="21" cy="7" r="1.1"/><circle cx="3" cy="7" r="1.1"/>'
                 '<circle cx="21" cy="17.5" r="1.1"/><circle cx="3" cy="17.5" r="1.1"/><circle cx="12" cy="22" r="1.1"/>',
}
AGENTS = [
    ("saqi", "SAQI", "Decides when and how much to irrigate."),
    ("nabat", "NABAT", "Investigates crop symptoms and harvest timing."),
    ("mal", "MAL", "Checks costs against confirmed cash."),
    ("souk", "SOUK", "Finds when and where to sell the harvest."),
    ("l-khatar", "L-KHATAR", "Stress-tests plans against shocks."),
    ("assas-investigator", "ASSAS INVESTIGATOR", "Checks sources and flags fraudulent offers."),
    ("l-m3allem", "L-M3ALLEM", "Combines advice into one practical farm plan."),
]


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def inject() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def header(kicker: str, title: str, italic: str, sub: str, sub2: str, page: str, badges: list[tuple[str, str]]) -> None:
    b = "".join(f'<span class="sl-badge {esc(c)}">{esc(t)}</span>' for t, c in badges)
    st.markdown(f"""<div class="sl-head"><div class="l">
<div class="sl-kicker">FELLAH AI / {esc(kicker)}</div>
<div class="sl-title">{esc(title)} <em>{esc(italic)}</em><span class="cursor"></span></div>
<div class="sl-sub">{esc(sub)}</div><div class="sl-sub2">{esc(sub2)}</div>
<div class="sl-badges">{b}</div></div><div class="sl-pill">{esc(page)}</div></div>""", unsafe_allow_html=True)


def title(text: str, meta: str = "", num: str = "") -> None:
    n = f'<span class="n">{esc(num)}</span>' if num else ""
    st.markdown(f'<div class="sl-sec">{n}<span class="t">{esc(text)}</span><span class="m">{esc(meta)}</span></div>',
                unsafe_allow_html=True)


def stats(items: list[tuple[str, str, str]]) -> None:
    cells = "".join(f'<div class="sl-stat"><div class="k">{esc(k)}</div><div class="v">{esc(v)} <small>{esc(u)}</small></div></div>'
                    for k, v, u in items)
    st.markdown(f'<div class="sl-stats">{cells}</div>', unsafe_allow_html=True)


def term(who: str, body: str, gloss: str = "", tone: str = "info") -> None:
    g = f'<div class="gloss">EN · {esc(gloss)}</div>' if gloss else ""
    st.markdown(f'<div class="sl-msg {tone}"><div class="who">{esc(who)}</div><div class="out">{esc(body)}</div>{g}</div>',
                unsafe_allow_html=True)


def meta(pairs: list[tuple[str, str]]) -> None:
    st.markdown('<div class="sl-meta">' + "".join(f"<span>{esc(k)} <b>{esc(v)}</b></span>" for k, v in pairs) + "</div>",
                unsafe_allow_html=True)


def rows(items: list[tuple[str, str, str, bool]]) -> None:
    st.markdown("".join(f'<div class="sl-row {"" if on else "off"}"><span class="ic">{esc(ic)}</span>'
                        f'<span><span class="t">{esc(t)}</span><span class="s">{esc(s)}</span></span></div>'
                        for ic, t, s, on in items), unsafe_allow_html=True)


def alert(head: str, body: str, small: str = "") -> None:
    st.markdown(f'<div class="sl-alert"><span class="h">{esc(head)}</span>{esc(body)}'
                f'{"<small>" + esc(small) + "</small>" if small else ""}</div>', unsafe_allow_html=True)


def staircase(status: dict[str, str], council: str, guardian: str) -> None:
    """status: agent -> 'ran' | 'reused' | 'idle' (from the selected run's real specialist results)."""
    steps = []
    for i, (key, name, desc) in enumerate(AGENTS):
        s = status.get(key, "idle")
        label = {"ran": "ran this run", "reused": "reused finding", "idle": "not needed"}[s]
        steps.append(f'<div class="sl-step {"idle" if s == "idle" else ""}"><div class="num">{i + 1:02d}</div>'
                     f'<div class="nm">{esc(name)}</div><div class="ds">{esc(desc)}</div>'
                     f'<div class="st {s}">{label}</div><svg viewBox="0 0 24 24">{ICONS[key]}</svg>'
                     f'<div class="blk" style="height:{26 + i * 20}px"></div></div>')
    st.markdown(f'<div class="sl-stairs">{"".join(steps)}</div><div class="sl-base">'
                f'<div><b>DECISION COUNCIL</b>{esc(council)}</div><div><b>ASSAS GUARDIAN</b>{esc(guardian)}</div></div>',
                unsafe_allow_html=True)


def footer(status: str) -> None:
    st.markdown(f"""<div class="sl-foot"><div class="h">PROACTIVE AUTONOMY</div>
<div class="p">FELLAH AI spots risks <b>before farmers ask</b> and updates the plan. <b>Farmers approve critical decisions.</b></div>
<div class="s">{esc(status)}</div></div>""", unsafe_allow_html=True)

"""Terminal / IDE visual language for the Streamlit UI (presentation only).

Palette and type follow a dark developer-tool aesthetic: near-black panels, hairline teal borders,
neon-green accents, cyan uppercase section titles, JetBrains Mono. If the web font cannot load
(offline demo), the stack falls back to locally installed monospace fonts.
"""
from __future__ import annotations

import html

import streamlit as st

C = {
    "bg": "#0a0e0f", "bg2": "#0f1517", "bg3": "#121a1e", "border": "#1e2d2f",
    "green": "#00ff88", "cyan": "#00d4ff", "yellow": "#ffd700", "orange": "#ff8c00",
    "red": "#ff4444", "purple": "#b388ff", "white": "#e8f4f8", "dim": "#4a7080", "dim2": "#1a2a30",
}

CSS = """
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;700&display=swap');
:root{
  --bg:#0a0e0f;--bg2:#0f1517;--bg3:#121a1e;--border:#1e2d2f;
  --green:#00ff88;--cyan:#00d4ff;--yellow:#ffd700;--orange:#ff8c00;--red:#ff4444;--purple:#b388ff;
  --white:#e8f4f8;--dim:#4a7080;--dim2:#1a2a30;
  --font:'JetBrains Mono','Cascadia Mono','Fira Code',Consolas,'DejaVu Sans Mono',monospace;
  --glow:0 0 18px rgba(0,255,136,.22),0 0 36px rgba(0,255,136,.07);
}
html,body,[class*="st-"],.stApp,button,input,textarea,select,code,pre{font-family:var(--font)!important}
.stApp{background:var(--bg);color:var(--white)}
.stApp::after{content:'';position:fixed;inset:0;pointer-events:none;z-index:9999;
  background:repeating-linear-gradient(0deg,rgba(0,0,0,0) 0,rgba(0,0,0,0) 2px,rgba(0,255,136,.018) 3px);}
::selection{background:rgba(0,255,136,.25);color:var(--white)}
/* streamlit chrome */
[data-testid="stHeader"]{background:transparent;height:2.2rem}
[data-testid="stToolbar"],[data-testid="stDecoration"],#MainMenu,footer,[data-testid="stStatusWidget"]{display:none!important}
[data-testid="stMainBlockContainer"],.block-container{max-width:1500px;padding-top:.6rem;padding-bottom:1.5rem}
/* typography */
h1,h2,h3,h4{color:var(--white)!important;font-weight:700!important;letter-spacing:-.01em}
p,li,label,span{font-size:.86rem}
a{color:var(--cyan)!important;text-decoration:none}
a:hover{color:var(--green)!important}
code{background:var(--bg3)!important;color:var(--green)!important;border:1px solid var(--border);border-radius:3px;padding:0 .3em}
hr{border-color:var(--border)!important}
/* sidebar = explorer */
[data-testid="stSidebar"]{background:rgba(15,21,23,.96)!important;border-right:1px solid var(--border)}
[data-testid="stSidebar"] *{font-size:.78rem}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:.25rem .4rem;border-radius:4px;width:100%}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:var(--dim2)}
/* buttons */
.stButton>button,.stFormSubmitButton>button{background:var(--bg3)!important;border:1px solid var(--border)!important;
  color:var(--white)!important;border-radius:4px!important;font-size:.76rem!important;letter-spacing:.02em;
  transition:all .15s ease;text-align:left;justify-content:flex-start}
.stButton>button:hover{border-color:var(--green)!important;color:var(--green)!important;box-shadow:var(--glow)}
.stButton>button[kind="primary"],[data-testid="stBaseButton-primary"]{background:rgba(0,255,136,.08)!important;
  border-color:var(--green)!important;color:var(--green)!important}
.stButton>button[kind="primary"]:hover{background:rgba(0,255,136,.16)!important}
/* inputs */
textarea,input,[data-baseweb="select"]>div{background:var(--bg2)!important;color:var(--white)!important;
  border-color:var(--border)!important;border-radius:4px!important}
textarea:focus,input:focus{border-color:var(--green)!important;box-shadow:var(--glow)!important}
/* bordered containers = panels */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]){border-color:var(--border)!important;
  background:rgba(15,21,23,.85);border-radius:6px!important}
/* tabs = editor tabs */
[data-baseweb="tab-list"]{gap:0;border-bottom:1px solid var(--border);background:var(--bg2);border-radius:6px 6px 0 0}
button[data-baseweb="tab"]{padding:.5rem 1rem!important;border-right:1px solid var(--border)!important;background:transparent}
button[data-baseweb="tab"] p{font-size:.72rem!important;color:var(--dim)}
button[data-baseweb="tab"][aria-selected="true"]{background:var(--bg)!important}
button[data-baseweb="tab"][aria-selected="true"] p{color:var(--green)!important}
[data-baseweb="tab-highlight"]{background:var(--green)!important}
[data-baseweb="tab-border"]{display:none}
/* expanders, alerts, dataframes */
[data-testid="stExpander"] details{background:var(--bg2);border:1px solid var(--border)!important;border-radius:6px}
[data-testid="stExpander"] summary p{font-size:.78rem;color:var(--dim)}
[data-testid="stAlertContainer"]{background:var(--bg2)!important;border:1px solid var(--border);border-left:3px solid var(--red);border-radius:4px}
[data-testid="stDataFrame"]{border:1px solid var(--border);border-radius:6px}
[data-testid="stCaptionContainer"],small{color:var(--dim)!important}
/* custom components */
.fx-topbar{display:flex;align-items:center;gap:1rem;background:var(--bg2);border:1px solid var(--border);border-radius:6px;
  padding:.45rem 1rem;font-size:.72rem;color:var(--dim);margin-bottom:1rem}
.fx-topbar .dots{display:flex;gap:6px}.fx-topbar .dot{width:10px;height:10px;border-radius:50%}
.fx-topbar .path{color:var(--dim)}.fx-topbar .path b{color:var(--cyan);font-weight:500}
.fx-topbar .right{margin-left:auto;display:flex;gap:.6rem}
.fx-badge{border:1px solid var(--border);border-radius:3px;padding:.05rem .45rem;font-size:.64rem;letter-spacing:.06em;text-transform:uppercase}
.fx-badge.g{color:var(--green);border-color:rgba(0,255,136,.35)}.fx-badge.y{color:var(--yellow);border-color:rgba(255,215,0,.35)}
.fx-badge.c{color:var(--cyan);border-color:rgba(0,212,255,.35)}.fx-badge.r{color:var(--red);border-color:rgba(255,68,68,.4)}
.fx-badge.d{color:var(--dim)}
.fx-hero{margin:.4rem 0 1.2rem}
.fx-hero .prompt{color:var(--dim);font-size:.78rem}.fx-hero .prompt b{color:var(--green);font-weight:500}
.fx-hero .h1,.fx-hero .h1 *{font-size:2.2rem!important;line-height:1.25!important}
.fx-hero .h1{font-weight:700;color:var(--white);margin:.3rem 0 .2rem;letter-spacing:-.02em}
.fx-hero .h1 em{font-style:normal;color:var(--green);text-shadow:0 0 22px rgba(0,255,136,.35)}
.fx-hero .sub{color:var(--dim);font-size:.82rem}
.cursor{display:inline-block;width:.55em;height:1.05em;background:var(--green);vertical-align:-.15em;margin-left:.2em;animation:blink 1.1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.fx-title{font-size:.72rem;font-weight:700;color:var(--cyan);text-transform:uppercase;letter-spacing:.1em;margin:.2rem 0 .6rem;display:flex;align-items:center;gap:.5rem}
.fx-title:before{content:'//';color:var(--dim);font-weight:400}
.fx-title .meta{margin-left:auto;color:var(--dim);font-weight:400;letter-spacing:.02em;text-transform:none}
.fx-stats{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.7rem;margin-bottom:1.1rem}
.fx-stat{background:var(--bg2);border:1px solid var(--border);border-radius:6px;padding:.7rem .9rem;transition:border-color .15s}
.fx-stat:hover{border-color:rgba(0,255,136,.4)}
.fx-stat .k{font-size:.62rem;color:var(--dim);text-transform:uppercase;letter-spacing:.09em}
.fx-stat .v{font-size:1.35rem;color:var(--green);font-weight:700;margin-top:.15rem}
.fx-stat .v small{font-size:.7rem;color:var(--dim);font-weight:400}
.fx-term{background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:.8rem 1rem;font-size:.84rem;line-height:1.65}
.fx-term .cmd{color:var(--dim);font-size:.74rem;margin-bottom:.35rem}.fx-term .cmd b{color:var(--green);font-weight:500}
.fx-term .out{color:var(--white)}
.fx-term .gloss{color:var(--dim);font-size:.76rem;margin-top:.6rem;border-top:1px dashed var(--border);padding-top:.5rem}
.fx-term.ok{border-left:3px solid var(--green)}.fx-term.warn{border-left:3px solid var(--yellow)}
.fx-term.err{border-left:3px solid var(--red)}.fx-term.info{border-left:3px solid var(--cyan)}
.fx-meta{font-size:.68rem;color:var(--dim);margin:.45rem 0 .6rem;display:flex;flex-wrap:wrap;gap:.9rem}
.fx-meta b{color:var(--cyan);font-weight:500}
.fx-row{display:flex;gap:.7rem;align-items:flex-start;padding:.5rem .2rem;border-bottom:1px solid var(--dim2);font-size:.8rem}
.fx-row:last-child{border-bottom:none}
.fx-row .ic{color:var(--green);flex-shrink:0}.fx-row.off .ic{color:var(--dim)}
.fx-row .t{color:var(--white)}.fx-row.off .t{color:var(--dim);text-decoration:line-through}
.fx-row .s{display:block;color:var(--dim);font-size:.7rem;margin-top:.1rem}
.fx-log{background:var(--bg);border:1px solid var(--border);border-radius:6px;padding:.6rem .2rem;font-size:.74rem;
  line-height:1.55;max-height:560px;overflow:auto}
.fx-log .l{display:grid;grid-template-columns:2rem 9.5rem 11.5rem 1fr;gap:.6rem;padding:.12rem .8rem}
.fx-log .l:hover{background:var(--dim2)}
.fx-log .n{color:var(--dim)}.fx-log .st{color:var(--purple)}.fx-log .a{color:var(--cyan)}.fx-log .d{color:var(--white);word-break:break-word}
.fx-log .d i{color:var(--dim);font-style:normal}
.fx-table{width:100%;border-collapse:collapse;font-size:.78rem;background:var(--bg2);border:1px solid var(--border);border-radius:6px;overflow:hidden}
.fx-table th{color:var(--dim);font-weight:500;text-transform:uppercase;font-size:.64rem;letter-spacing:.08em;text-align:left;
  padding:.55rem .8rem;border-bottom:1px solid var(--border);background:var(--bg3)}
.fx-table td{padding:.55rem .8rem;border-bottom:1px solid var(--dim2);color:var(--white);vertical-align:top}
.fx-table tr:last-child td{border-bottom:none}
.fx-table td.ok{color:var(--green);font-weight:700}.fx-table td.bad{color:var(--red)}
.fx-table td.bad small{display:block;color:var(--dim);font-size:.66rem;font-weight:400}
.fx-table tr.win td:first-child{color:var(--green);font-weight:700}
.fx-statusbar{margin-top:2.2rem;background:var(--bg2);border:1px solid var(--border);border-radius:6px;
  display:flex;gap:1.2rem;padding:.3rem 1rem;font-size:.66rem;color:var(--dim)}
.fx-statusbar .g{color:var(--green)}.fx-statusbar .c{color:var(--cyan)}.fx-statusbar .r{margin-left:auto}
.fx-explorer{font-size:.72rem;color:var(--dim);letter-spacing:.12em;text-transform:uppercase;margin:.2rem 0 .5rem}
.fx-neo{font-size:.72rem;line-height:1.7;color:var(--dim);border-top:1px solid var(--border);padding-top:.7rem;margin-top:.8rem}
.fx-neo b{color:var(--green);font-weight:500}.fx-neo span{color:var(--white)}
.fx-alert{background:var(--bg2);border:1px solid var(--border);border-left:3px solid var(--red);border-radius:4px;padding:.55rem .8rem;
  font-size:.78rem;margin-bottom:.5rem;color:var(--white)}
.fx-alert .h{color:var(--red);font-weight:700;margin-right:.4rem}
.fx-alert small{display:block;color:var(--dim);margin-top:.2rem}
@media (max-width:900px){.fx-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.fx-log .l{grid-template-columns:2rem 1fr}}
"""


def esc(x) -> str:
    return html.escape("" if x is None else str(x))


def inject() -> None:
    st.markdown(f"<style>{CSS}</style>", unsafe_allow_html=True)


def topbar(path: str, mode_label: str, mode_ok: bool) -> None:
    st.markdown(f"""
<div class="fx-topbar">
  <div class="dots"><span class="dot" style="background:#ff5f57"></span><span class="dot" style="background:#febc2e"></span>
  <span class="dot" style="background:#28c840"></span></div>
  <span class="path">fellah@tetouan:<b>{esc(path)}</b>$</span>
  <div class="right"><span class="fx-badge y">synthetic data</span>
  <span class="fx-badge {'g' if mode_ok else 'c'}">{esc(mode_label)}</span>
  <span class="fx-badge d">no payments · no pumps · no dosages</span></div>
</div>""", unsafe_allow_html=True)


def hero(prompt: str, title_html: str, sub: str) -> None:
    st.markdown(f"""<div class="fx-hero"><div class="prompt">$ <b>{esc(prompt)}</b></div>
<div class="h1">{title_html}<span class="cursor"></span></div><div class="sub">{esc(sub)}</div></div>""", unsafe_allow_html=True)


def title(text: str, meta: str = "") -> None:
    st.markdown(f'<div class="fx-title">{esc(text)}<span class="meta">{esc(meta)}</span></div>', unsafe_allow_html=True)


def stats(items: list[tuple[str, str, str]]) -> None:
    cells = "".join(f'<div class="fx-stat"><div class="k">{esc(k)}</div><div class="v">{esc(v)} <small>{esc(u)}</small></div></div>'
                    for k, v, u in items)
    st.markdown(f'<div class="fx-stats">{cells}</div>', unsafe_allow_html=True)


def term(cmd: str, body: str, gloss: str = "", tone: str = "info") -> None:
    g = f'<div class="gloss">EN · {esc(gloss)}</div>' if gloss else ""
    st.markdown(f'<div class="fx-term {tone}"><div class="cmd">$ <b>{esc(cmd)}</b></div><div class="out">{esc(body)}</div>{g}</div>',
                unsafe_allow_html=True)


def meta(pairs: list[tuple[str, str]]) -> None:
    st.markdown('<div class="fx-meta">' + "".join(f"<span>{esc(k)} <b>{esc(v)}</b></span>" for k, v in pairs) + "</div>",
                unsafe_allow_html=True)


def rows(items: list[tuple[str, str, str, bool]]) -> None:
    """items: (icon, text, subtext, active)"""
    st.markdown("".join(f'<div class="fx-row {"" if on else "off"}"><span class="ic">{esc(ic)}</span>'
                        f'<span><span class="t">{esc(t)}</span><span class="s">{esc(s)}</span></span></div>'
                        for ic, t, s, on in items), unsafe_allow_html=True)


def alert(head: str, body: str, small: str = "") -> None:
    st.markdown(f'<div class="fx-alert"><span class="h">{esc(head)}</span>{esc(body)}'
                f'{"<small>" + esc(small) + "</small>" if small else ""}</div>', unsafe_allow_html=True)


def statusbar(left: list[tuple[str, str]], right: str) -> None:
    parts = "".join(f'<span class="{cls}">{esc(t)}</span>' for t, cls in left)
    st.markdown(f'<div class="fx-statusbar">{parts}<span class="r">{esc(right)}</span></div>', unsafe_allow_html=True)

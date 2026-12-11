"""Single source of truth for OMNILOGY's visual identity and global CSS."""
from __future__ import annotations

from typing import Final

COLORS: Final[dict[str, str]] = {
    "bg": "#0B0B0D",
    "surface": "#141416",
    "surface_2": "#1C1C20",
    "surface_3": "#242429",
    "accent": "#F47721",
    "accent_hover": "#FF913D",
    "white": "#FFFFFF",
    "text": "#EDEDF0",
    "muted": "#A7A7AD",
    "border": "#303035",
    "success": "#57C785",
    "warning": "#E6B450",
    "danger": "#E05D5D",
    "info": "#7AA5D8",
}

FONTS: Final[dict[str, str]] = {
    "display": "'Georgia', 'Times New Roman', serif",
    "body": "'Inter', 'Segoe UI', system-ui, sans-serif",
    "mono": "'Cascadia Code', 'Consolas', monospace",
}

# Simple original geometric mark: an orbit over a horizon line.
LOGO_MARK_SVG: Final[str] = """
<svg viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="OMNILOGY mark">
  <rect width="64" height="64" rx="14" fill="#141416"/>
  <circle cx="32" cy="32" r="17" fill="none" stroke="#F47721" stroke-width="2.5"/>
  <path d="M12 39h40" stroke="#FFFFFF" stroke-width="2.5" stroke-linecap="round"/>
  <ellipse cx="32" cy="32" rx="28" ry="9" fill="none" stroke="#A7A7AD"
           stroke-width="1.4" transform="rotate(-24 32 32)" opacity=".8"/>
  <circle cx="49" cy="23" r="3.2" fill="#F47721"/>
</svg>
""".strip()

GLOBAL_CSS: Final[str] = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {{
  --omni-bg: {COLORS['bg']};
  --omni-surface: {COLORS['surface']};
  --omni-surface-2: {COLORS['surface_2']};
  --omni-surface-3: {COLORS['surface_3']};
  --omni-accent: {COLORS['accent']};
  --omni-accent-hover: {COLORS['accent_hover']};
  --omni-text: {COLORS['text']};
  --omni-muted: {COLORS['muted']};
  --omni-border: {COLORS['border']};
  --omni-success: {COLORS['success']};
  --omni-warning: {COLORS['warning']};
  --omni-danger: {COLORS['danger']};
  --omni-display: {FONTS['display']};
  --omni-body: {FONTS['body']};
}}

html, body, [class*="css"], .stApp, [data-testid="stAppViewContainer"] {{
  font-family: var(--omni-body);
  background: var(--omni-bg);
  color: var(--omni-text);
}}
.stApp {{
  background:
    radial-gradient(1100px 480px at 82% -18%, rgba(244,119,33,.075), transparent 65%),
    radial-gradient(800px 420px at 0% 30%, rgba(255,255,255,.025), transparent 60%),
    var(--omni-bg);
}}
#MainMenu, footer {{ visibility: hidden; }}
[data-testid="stHeader"] {{
  background: rgba(11,11,13,.82);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid rgba(48,48,53,.55);
}}
[data-testid="stToolbar"] {{ right: 1rem; }}
[data-testid="stDecoration"] {{ display:none; }}
.block-container {{ max-width: 1440px; padding-top: 4.4rem; padding-bottom: 4rem; }}
[data-testid="stSidebar"] {{
  background: linear-gradient(180deg, #111113 0%, #0D0D0F 100%);
  border-right: 1px solid var(--omni-border);
  /* Streamlit collapses the sidebar with max-width: 0; a fixed min-width
     would keep the off-canvas sidebar's width reserved in the layout. */
  min-width: 0;
}}
[data-testid="stSidebar"] > div:first-child {{ padding-top: .8rem; }}
[data-testid="collapsedControl"] {{ color: var(--omni-text); }}

h1, h2, h3, h4 {{
  font-family: var(--omni-body);
  color: var(--omni-text);
  letter-spacing: -0.035em;
  line-height: 1.1;
}}
h1 {{ font-weight: 800; font-size: clamp(2rem, 4vw, 3.15rem); }}
h2 {{ font-weight: 750; font-size: clamp(1.45rem, 2.3vw, 2rem); margin-top: 1.4rem; }}
h3 {{ font-weight: 700; font-size: 1.14rem; }}
p, li, label, .stMarkdown {{ color: var(--omni-text); }}
a {{ color: var(--omni-accent); text-decoration: none; }}
a:hover {{ color: var(--omni-accent-hover); }}
hr {{ border-color: var(--omni-border); }}

.omni-brand {{ display:flex; align-items:center; gap:12px; padding: 6px 4px 18px; }}
.omni-brand svg {{ width: 44px; height: 44px; flex: 0 0 44px; }}
.omni-brand-name {{ font-weight:800; letter-spacing:.16em; font-size:1.17rem; color:#fff; line-height:1; }}
.omni-brand-tag {{ color: var(--omni-muted); font-size:.68rem; letter-spacing:.04em; margin-top:5px; }}
.omni-side-label {{ font-size:.67rem; letter-spacing:.14em; text-transform:uppercase; color:#6F6F77; margin: 18px 8px 7px; font-weight:700; }}
.omni-nav-note {{ border:1px solid var(--omni-border); background:var(--omni-surface); border-radius:10px; padding:12px; color:var(--omni-muted); font-size:.76rem; line-height:1.55; margin-top:18px; }}
.omni-user-chip {{ display:flex; gap:10px; align-items:center; border-top:1px solid var(--omni-border); padding-top:14px; margin-top:12px; }}
.omni-avatar {{ width:34px; height:34px; border-radius:50%; background:linear-gradient(145deg,#F47721,#8F3B0C); display:flex; align-items:center; justify-content:center; color:#fff; font-weight:800; font-size:.82rem; }}

div[data-testid="stButton"] > button, div[data-testid="stFormSubmitButton"] > button, div[data-testid="stDownloadButton"] > button {{
  border-radius: 8px;
  border: 1px solid var(--omni-border);
  background: var(--omni-surface-2);
  color: var(--omni-text);
  font-weight: 600;
  font-size: .88rem;
  padding: .46rem .9rem;
  transition: all .16s ease;
  box-shadow: none;
}}
div[data-testid="stButton"] > button:hover, div[data-testid="stFormSubmitButton"] > button:hover, div[data-testid="stDownloadButton"] > button:hover {{
  border-color: var(--omni-accent);
  color: var(--omni-accent-hover);
  background: #232327;
}}
div[data-testid="stButton"] > button[kind="primary"], div[data-testid="stFormSubmitButton"] > button[kind="primary"] {{
  background: var(--omni-accent);
  border-color: var(--omni-accent);
  color: #100B07;
  font-weight: 750;
}}
div[data-testid="stButton"] > button[kind="primary"]:hover, div[data-testid="stFormSubmitButton"] > button[kind="primary"]:hover {{
  background: var(--omni-accent-hover);
  border-color: var(--omni-accent-hover);
  color: #100B07;
}}
[data-testid="stSidebar"] div[data-testid="stButton"] > button {{
  text-align:left; justify-content:flex-start; border:1px solid transparent; background:transparent;
  color: #C9C9CF; padding:.5rem .7rem; font-size:.88rem; width:100%;
}}
[data-testid="stSidebar"] div[data-testid="stButton"] > button:hover {{ background:#1C1C20; color:#fff; border-color:#29292E; }}
[data-testid="stSidebar"] div[data-testid="stButton"] > button[kind="primary"] {{ background:#242017; color:var(--omni-accent); border:1px solid #4E311B; }}

input, textarea, [data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div, .stTextInput input, .stNumberInput input {{
  background-color: var(--omni-surface-2) !important;
  color: var(--omni-text) !important;
  border-color: var(--omni-border) !important;
  border-radius: 8px !important;
}}
input:focus, textarea:focus {{ border-color: var(--omni-accent) !important; box-shadow: 0 0 0 1px rgba(244,119,33,.25) !important; }}
[data-testid="stFileUploaderDropzone"] {{
  background: var(--omni-surface) !important;
  border: 1px dashed #45454C !important;
  border-radius: 10px;
}}
[data-testid="stFileUploaderDropzone"]:hover {{ border-color: var(--omni-accent) !important; }}
[data-baseweb="tab-list"] {{ gap: 2px; border-bottom:1px solid var(--omni-border); }}
[data-baseweb="tab"] {{ color: var(--omni-muted); font-weight:600; font-size:.88rem; padding: 10px 18px; }}
[data-baseweb="tab"][aria-selected="true"] {{ color: var(--omni-accent); border-bottom-color:var(--omni-accent); }}
[data-baseweb="tab-highlight"] {{ background: var(--omni-accent); }}
[data-testid="stExpander"] {{ border:1px solid var(--omni-border); border-radius:10px; background:var(--omni-surface); }}
[data-testid="stDataFrame"] {{ border:1px solid var(--omni-border); border-radius:10px; overflow:hidden; }}
[data-testid="stAlert"] {{ border-radius:9px; border:1px solid var(--omni-border); background:var(--omni-surface); }}
[data-testid="stMetric"] {{ background:var(--omni-surface); border:1px solid var(--omni-border); border-radius:10px; padding:16px 18px; }}
[data-testid="stMetricLabel"] {{ color:var(--omni-muted); }}
[data-testid="stMetricValue"] {{ color:var(--omni-text); font-weight:750; }}
[data-testid="stToast"] {{ background: var(--omni-surface-2); color:var(--omni-text); border:1px solid var(--omni-border); }}
[data-testid="stCaptionContainer"], .stCaption, small {{ color: var(--omni-muted) !important; }}
code {{ color:#F5B78C; background:#1D1D21; }}

/* Reusable editorial components */
.omni-kicker {{ color:var(--omni-accent); font-size:.7rem; font-weight:800; letter-spacing:.16em; text-transform:uppercase; margin-bottom:.45rem; }}
.omni-page-head {{ border-bottom:1px solid var(--omni-border); padding-bottom:1.15rem; margin-bottom:1.3rem; }}
.omni-page-head h1 {{ margin:.1rem 0 .45rem; }}
.omni-page-head p {{ color:var(--omni-muted); max-width:780px; margin:0; font-size:.97rem; }}
.omni-hero {{ position:relative; overflow:hidden; border:1px solid var(--omni-border); border-radius:14px; padding:clamp(22px,4vw,44px); background:linear-gradient(135deg, rgba(244,119,33,.09), rgba(20,20,22,.7) 42%, rgba(20,20,22,.65)); margin-bottom:1.15rem; }}
.omni-hero:after {{ content:''; position:absolute; width:260px; height:260px; right:-90px; top:-110px; border:1px solid rgba(244,119,33,.27); border-radius:50%; box-shadow:0 0 0 34px rgba(244,119,33,.045), 0 0 0 72px rgba(244,119,33,.028); }}
.omni-hero h1 {{ font-size:clamp(2.1rem,4.4vw,3.55rem); max-width:880px; margin:.2rem 0 .9rem; }}
.omni-hero p {{ color:#C6C6CC; max-width:690px; font-size:1rem; line-height:1.65; }}
.omni-card {{ background:var(--omni-surface); border:1px solid var(--omni-border); border-radius:11px; padding:18px 19px; height:100%; transition:border-color .16s ease, transform .16s ease; }}
.omni-card:hover {{ border-color:#4B4B52; }}
.omni-card-title {{ font-weight:700; color:#fff; font-size:1.02rem; line-height:1.35; margin:.25rem 0 .4rem; }}
.omni-card-text {{ color:var(--omni-muted); font-size:.84rem; line-height:1.55; }}
.omni-meta {{ display:flex; flex-wrap:wrap; gap:7px 14px; color:var(--omni-muted); font-size:.74rem; margin-top:10px; }}
.omni-badge {{ display:inline-flex; align-items:center; gap:5px; font-size:.68rem; font-weight:700; letter-spacing:.035em; border-radius:999px; padding:3px 8px; border:1px solid var(--omni-border); color:var(--omni-muted); background:var(--omni-surface-2); }}
.omni-badge.accent {{ color:var(--omni-accent); border-color:#55351F; background:#241A13; }}
.omni-badge.success {{ color:var(--omni-success); border-color:#274836; background:#142219; }}
.omni-badge.warning {{ color:var(--omni-warning); border-color:#4B3E22; background:#221D12; }}
.omni-badge.danger {{ color:var(--omni-danger); border-color:#4A2929; background:#221515; }}
.omni-badge.demo {{ color:#E9C277; border-color:#514226; background:#241F13; }}
.omni-stat {{ background:var(--omni-surface); border:1px solid var(--omni-border); border-radius:11px; padding:17px 18px; min-height:112px; }}
.omni-stat-label {{ color:var(--omni-muted); font-size:.72rem; text-transform:uppercase; letter-spacing:.085em; font-weight:700; }}
.omni-stat-value {{ color:#fff; font-size:2.15rem; font-weight:780; letter-spacing:-.05em; line-height:1.15; margin-top:6px; }}
.omni-stat-note {{ color:#77777F; font-size:.7rem; margin-top:3px; }}
.omni-divider {{ height:1px; background:var(--omni-border); margin:20px 0; }}
.omni-section-title {{ display:flex; align-items:baseline; justify-content:space-between; gap:12px; margin:1.35rem 0 .75rem; }}
.omni-section-title h2, .omni-section-title h3 {{ margin:0; }}
.omni-section-title span {{ color:var(--omni-muted); font-size:.78rem; }}
.omni-empty {{ border:1px dashed #414147; border-radius:12px; padding:36px 24px; text-align:center; background:rgba(20,20,22,.5); }}
.omni-empty-icon {{ color:var(--omni-accent); font-size:1.6rem; margin-bottom:8px; }}
.omni-empty h3 {{ margin:0 0 6px; }}
.omni-empty p {{ color:var(--omni-muted); max-width:520px; margin:0 auto; font-size:.86rem; }}
.omni-demo-note {{ border:1px solid #4D3E23; border-radius:9px; background:#201B12; color:#D8BE87; padding:10px 13px; font-size:.78rem; line-height:1.5; }}
.omni-source {{ border-left:2px solid var(--omni-accent); padding:10px 14px; background:#171719; border-radius:0 7px 7px 0; color:#C9C9CF; font-size:.84rem; line-height:1.6; }}
.omni-score {{ font-variant-numeric: tabular-nums; color:var(--omni-accent); font-weight:700; }}
.omni-footer {{ border-top:1px solid var(--omni-border); margin-top:48px; padding-top:16px; color:#707078; font-size:.72rem; display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; }}
.omni-topbar-title {{ font-size:.77rem; color:var(--omni-muted); letter-spacing:.05em; }}
.omni-topbar-title b {{ color:var(--omni-text); }}
.omni-org-icon {{ width:42px;height:42px;border-radius:9px;display:flex;align-items:center;justify-content:center;font-weight:800;font-size:.85rem;color:var(--omni-accent);background:#231A14;border:1px solid #4A301F;margin-bottom:10px; }}
.omni-profile-head {{ display:flex; gap:20px; align-items:flex-start; flex-wrap:wrap; border-bottom:1px solid var(--omni-border); padding-bottom:20px; margin-bottom:20px; }}
.omni-avatar-xl {{ width:84px;height:84px;border-radius:16px;background:linear-gradient(145deg,#2B2B30,#151517);border:1px solid #494950;display:flex;align-items:center;justify-content:center;color:var(--omni-accent);font-size:1.7rem;font-weight:800; }}
.omni-doc-row {{ display:flex; align-items:center; justify-content:space-between; gap:14px; border-bottom:1px solid #29292D; padding:11px 2px; font-size:.84rem; }}
.omni-doc-row:last-child {{ border-bottom:none; }}
.streamlit-expanderHeader {{ color:var(--omni-text) !important; }}

@media (max-width: 760px) {{
  .block-container {{ padding: 4.2rem .8rem 3rem; }}
  .omni-hero {{ padding:22px 18px; }}
  .omni-hero h1 {{ font-size:2rem; }}
  .omni-stat-value {{ font-size:1.7rem; }}
}}
</style>
"""

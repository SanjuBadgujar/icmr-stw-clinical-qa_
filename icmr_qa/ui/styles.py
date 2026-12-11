import streamlit as st


def apply_styles():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
    :root { --ink:#162b3b; --muted:#647889; --teal:#087e83; --line:#dce7e8; --paper:#f3f7f8; }
    .stApp { background: var(--paper); color:var(--ink); font-family:'DM Sans',sans-serif; }
    [data-testid="stHeader"] { background:transparent; }
    [data-testid="stSidebar"] { background:#102b3a; }
    [data-testid="stSidebar"] * { color:#edf7f7; }
    [data-testid="stSidebar"] [data-testid="stSlider"] p { color:#d3e4e7; }
    .block-container { max-width:1320px; padding:1.7rem 2rem 3rem; }
    .hero { background:linear-gradient(115deg,#102f42 0%,#0b7379 100%); border-radius:24px; padding:34px 40px; color:white; margin:0 0 22px; box-shadow:0 16px 38px rgba(18,61,72,.15); }
    .eyebrow { color:#a8e5dc; font-size:.73rem; font-weight:700; letter-spacing:.14em; text-transform:uppercase; margin-bottom:10px; }
    .hero h1 { font-family:'Manrope',sans-serif; color:white; font-size:clamp(1.65rem,3vw,2.35rem); line-height:1.15; margin:0 0 11px; }
    .hero p { color:#d4e9e9; font-size:1rem; margin:0; max-width:760px; }
    .section-label { color:#607582; font-size:.76rem; font-weight:700; letter-spacing:.1em; text-transform:uppercase; margin:18px 0 10px; }
    .answer-card { background:white; border:1px solid var(--line); border-radius:18px; padding:24px 28px; box-shadow:0 8px 24px rgba(23,55,68,.05); }
    .answer-card h3 { color:#15384a; font-family:'Manrope',sans-serif; margin-top:0; }
    [data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border-color:var(--line); border-radius:18px; box-shadow:0 8px 26px rgba(23,55,68,.045); }
    .notice { background:#fff8e8; border:1px solid #f1dfb2; border-radius:12px; padding:12px 16px; color:#725d2b; font-size:.88rem; }
    .pagination-status { text-align:center; color:#647889; font-size:.84rem; padding:.55rem 0; }
    div[data-testid="stMetric"] { background:white; border:1px solid var(--line); padding:13px 16px; border-radius:14px; }
    div[data-testid="stMetricLabel"] { color:#607582; }
    div[data-testid="stMetricValue"] { color:#14394a; font-family:'Manrope',sans-serif; }
    div.stButton > button { border-radius:10px; border:1px solid #cbdcde; color:#165563; background:white; font-weight:600; min-height:42px; }
    div.stButton > button:hover { border-color:#087e83; color:#087e83; }
    [data-testid="stFileUploaderDropzone"] { background:#f7fbfc; border:1px dashed #9db9bf; border-radius:14px; }
    [data-testid="stFileUploaderDropzone"]:hover { border-color:#087e83; background:#f1f9f8; }
    div.stForm button[kind="primary"] { background:#087e83; border-color:#087e83; }
    div.stForm button[kind="primary"]:hover { background:#06686d; border-color:#06686d; }
    [data-testid="stExpander"] { background:white; border:1px solid var(--line); border-radius:12px; }
    @media (max-width: 900px) {
      .block-container { padding:1rem .85rem 2rem; }
      .hero { padding:25px 22px; border-radius:18px; }
      [data-testid="stHorizontalBlock"] { flex-direction:column; gap:.65rem; }
      [data-testid="column"] { width:100% !important; flex:1 1 100% !important; }
      .answer-card { padding:18px; }
    }
    </style>
    """, unsafe_allow_html=True)

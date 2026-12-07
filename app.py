"""UC repeat-booking discovery engine — Streamlit front end.
Reads the coded data from the engine's Google Sheet and lets anyone ask questions, compare opportunity areas and inspect the evidence."""
import time
 
import pandas as pd
import streamlit as st
 
import engine as E
 
st.set_page_config(page_title="UC repeat-booking discovery engine", page_icon="🏠", layout="wide")
st.markdown("""<style>
.block-container{max-width:1150px;padding-top:2rem}
h1{font-size:1.9rem!important;letter-spacing:-.01em}
.focus{border-left:4px solid #1F6F5C;padding:.6rem 1rem;background:rgba(31,111,92,.07);border-radius:0 8px 8px 0;margin:.4rem 0 1rem}
.small{font-size:.86rem;opacity:.8}
</style>""", unsafe_allow_html=True)
 
SECRETS = st.secrets if hasattr(st, "secrets") else {}
def secret(key, default=""):
    try:
        return SECRETS.get(key, default)
    except Exception:
        return default
 
SHEET_ID, CODED_GID, OPPS_GID = secret("SHEET_ID"), secret("CODED_GID"), secret("OPPORTUNITIES_GID")
GROQ_KEY, MODEL, LOG_URL = secret("GROQ_API_KEY"), secret("GROQ_MODEL", "openai/gpt-oss-20b"), secret("EVIDENCE_LOG_URL")
 
 
@st.cache_data(ttl=600, show_spinner=False)
def load_tab(sheet_id: str, gid: str) -> pd.DataFrame:
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
    return pd.read_csv(url, dtype=str, keep_default_na=False)
 
 
@st.cache_data(ttl=3600, show_spinner=False)
def cached_answer(question: str, category: str, data_key: int, model: str, _messages: list):
    return E.ask_groq(GROQ_KEY, model, _messages)
 
 
# ---------- data ----------
coded = None
if SHEET_ID and CODED_GID:
    try:
        coded = load_tab(SHEET_ID, CODED_GID)
    except Exception as e:
        st.error("Could not read the Google Sheet. Check that it is shared as “Anyone with the link · Viewer” and that SHEET_ID and "
                 f"CODED_GID in the app secrets are correct. ({e.__class__.__name__})")
if coded is None:
    with st.sidebar:
        st.caption("No Google Sheet connected. Upload a CSV export of the coded_items tab to try the app.")
        up = st.file_uploader("coded_items.csv", type="csv")
    if up is None:
        st.title("UC repeat-booking discovery engine")
        st.info("Connect the Google Sheet in the app secrets (see README), or upload a coded_items CSV in the sidebar.")
        st.stop()
    coded = pd.read_csv(up, dtype=str, keep_default_na=False)
 
pool_all = E.prepare(coded)
data_key = len(pool_all)
opps = pd.DataFrame()
if SHEET_ID and OPPS_GID:
    try:
        opps = load_tab(SHEET_ID, OPPS_GID)
    except Exception:
        pass
 
PCT = lambda label, help_=None: st.column_config.ProgressColumn(label, format="%.1f%%", min_value=0.0, max_value=100.0, help=help_)
COLS = {
    "theme": st.column_config.TextColumn("Theme", width="medium"),
    "posts_in_question": st.column_config.NumberColumn("Posts in this question"),
    "posts": st.column_config.NumberColumn("Posts overall"),
    "raw_share": PCT("Raw share", "Share of app reviews mentioning it, before correction"),
    "bias_corrected_share": PCT("Bias-corrected share", "Share of app reviews after re-weighting to UC’s real star ratings"),
    "share_satisfied": PCT("Among satisfied", "Share among customers whose experience was positive, neutral or mixed"),
    "share_outside_app": PCT("Outside the app", "Share among posts that never mention UC: the only public view of silent non-returners"),
    "nonreturn_lift": st.column_config.NumberColumn("Link to non-return", format="×%.2f", help=">1 means more common among people who did not come back"),
    "lever": st.column_config.TextColumn("Metric lever it moves", width="medium"),
    "within": st.column_config.TextColumn("Within the brief?"),
    "score": st.column_config.NumberColumn("Score", format="%.3f", help="Higher = bigger opportunity for the 90-day repeat metric"),
}
 
 
def theme_frame(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    out = df.copy()
    out["within"] = out["within_brief"].map(E.SIDE_LABEL)
    out["theme"] = out["code"] + " · " + out["theme"]
    for c in ("raw_share", "bias_corrected_share", "share_satisfied", "share_outside_app"):
        if c in out:
            out[c] = (out[c] * 100).round(1)
    return out[cols]
 
 
# ---------- header ----------
st.title("Why do Urban Company customers book again, or not?")
st.markdown(f"<p class='small'>A discovery engine for the 90-day repeat-booking metric. {len(pool_all):,} coded public posts "
            "(app reviews, YouTube comments, Reddit), bias-corrected and compared."
            + (f" Method and validation: <a href='{LOG_URL}' target='_blank'>AI Evidence Log</a>." if LOG_URL else "") + "</p>",
            unsafe_allow_html=True)
tab_ask, tab_score, tab_evidence = st.tabs(["Ask a question", "Opportunity scorecard", "Evidence and method"])
 
# ---------- tab 1: ask ----------
with tab_ask:
    examples = ["Why do people with a good first experience not book again?", "Who do people turn to for small plumbing or electrical jobs?",
                "What do customers expect after an AC service is done?", "Which opportunity areas matter most for salon customers?",
                "What happens when a new need comes up in the household?"]
    picked_example = st.pills("Try an example", examples, selection_mode="single") if hasattr(st, "pills") else None
    with st.form("ask"):
        c1, c2 = st.columns([3, 1])
        q = c1.text_input("Your question", value=picked_example or "", placeholder="e.g. What do people do when a small repair comes up?")
        cat = c2.selectbox("Service", ["All services"] + E.CATEGORIES)
        go = st.form_submit_button("Ask the engine", type="primary")
    if go and q.strip():
        now = time.time()
        fresh = (q.strip(), "" if cat == "All services" else cat)
        if fresh != st.session_state.get("qa") and now - st.session_state.get("last_call", 0) < 20:
            st.warning("Please wait about 20 seconds between questions (free AI allowance).")
        else:
            st.session_state["qa"], st.session_state["last_call"] = fresh, now
    qa = st.session_state.get("qa")
    pool = None
    if qa:
        q, category = qa
        pool = pool_all[pool_all["category"] == category] if category else pool_all
        if len(pool) < 5:
            st.warning(f"Only {len(pool)} coded posts for {category}. Try “All services” or another category.")
            pool = None
    if pool is not None:
        stats = E.theme_stats(pool)
        picked, matched = E.retrieve(pool, q)
        table = E.related_table(stats, picked)
        fx = E.facts(pool, picked, matched)
 
        st.subheader("Identify and quantify: opportunity areas linked to this question")
        st.caption("Computed directly from the coded data, not written by the AI. Ranked by score, which combines bias-corrected reach, "
                   "link to non-return, presence among satisfied customers, the outside-app signal, fixability within the brief and confidence.")
        st.dataframe(theme_frame(table, ["theme", "posts_in_question", "posts", "bias_corrected_share", "share_satisfied",
                                         "share_outside_app", "nonreturn_lift", "lever", "within", "score"]),
                     column_config=COLS, hide_index=True, use_container_width=True)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Posts matching", f"{fx['posts_matched']} of {fx['posts_in_scope']}")
        m2.metric("Did not return / returned", f"{fx['did_not_return']} / {fx['returned']}")
        m3.metric("Positive experiences", fx["satisfied"])
        m4.metric("Outside-app posts", fx["outside_app_posts"], help="Posts that never mention UC")
 
        if not GROQ_KEY:
            st.info("Add GROQ_API_KEY to the app secrets to get a written answer. The computed comparison above works without it.")
        else:
            with st.spinner("Reading the evidence…"):
                ans, err = cached_answer(q.strip(), category, data_key, MODEL, E.build_messages(q, category, fx, table, picked))
            if err:
                st.warning(err)
            if ans:
                st.subheader("Answer")
                for p in ans.get("answer", []):
                    st.write(p)
                if ans.get("opportunity_comparison"):
                    st.subheader("Compare: how these opportunities stack up")
                    for line in ans["opportunity_comparison"]:
                        st.markdown(f"- {line}")
                if ans.get("recommended_focus"):
                    st.markdown(f"<div class='focus'><b>Impact on the business metric:</b> {ans['recommended_focus']}</div>", unsafe_allow_html=True)
                c1, c2 = st.columns(2)
                with c1:
                    if ans.get("caveats"):
                        st.markdown("*Caveats*")
                        for x in ans["caveats"]:
                            st.markdown(f"- {x}")
                with c2:
                    if ans.get("follow_up_questions"):
                        st.markdown("*Worth asking in interviews*")
                        for x in ans["follow_up_questions"]:
                            st.markdown(f"- {x}")
                ids = [i for i in ans.get("evidence_item_ids", []) if i in set(picked["item_id"])]
                dropped = len(ans.get("evidence_item_ids", [])) - len(ids)
                st.subheader(f"Sources ({len(ids)})")
                for _, r in picked[picked["item_id"].isin(ids)].iterrows():
                    with st.container(border=True):
                        st.markdown(f"*{r['source']}* · {r['category']} · {r['repeat_status']}" + (f" · {r['rating']}★" if r["rating"] else ""))
                        st.write(r["summary_en"])
                        if r["quote_verified"] == "yes" and r["quote"]:
                            st.caption(f"“{r['quote']}”")
                        if r["url"]:
                            st.markdown(f"[Open source]({r['url']})")
                if dropped:
                    st.caption(f"{dropped} cited id(s) were not in the evidence set and were removed.")
 
# ---------- tab 2: scorecard ----------
with tab_score:
    sc_cat = st.selectbox("Compare opportunity areas for", ["All services"] + E.CATEGORIES, key="sc_cat")
    pool = pool_all if sc_cat == "All services" else pool_all[pool_all["category"] == sc_cat]
    stats = E.theme_stats(pool)
    if stats.empty:
        st.info("Not enough coded posts for this service yet.")
    else:
        st.subheader("Theme league table: raw vs bias-corrected")
        st.caption("A big drop from raw to bias-corrected share means a loud-minority complaint; a rise means satisfied customers mention it "
                   "more than reviews suggest. Themes outside the brief stay visible but are heavily down-weighted.")
        st.dataframe(theme_frame(stats, ["theme", "posts", "raw_share", "bias_corrected_share", "share_satisfied", "share_outside_app",
                                         "nonreturn_lift", "lever", "within", "score"]),
                     column_config=COLS, hide_index=True, use_container_width=True, height=min(38 * (len(stats) + 1), 760))
    if not opps.empty and "name" in opps.columns:
        last = opps["run_at"].astype(str).max() if "run_at" in opps.columns else None
        o = opps[opps["run_at"].astype(str) == last] if last else opps
        st.subheader("Opportunity areas written by the engine (latest run)")
        st.caption("AI-written from the ranked themes; every cited post is checked against the coded data. Human review rejected ideas "
                   "that break the brief (pricing, managing professionals).")
        ids = set(pool_all["item_id"])
        for _, r in o.iterrows():
            cited = [x for x in str(r.get("evidence_item_ids", "")).split("|") if x]
            ok = sum(x in ids for x in cited)
            with st.expander(f"{r.get('rank', '')}. {r['name']}"):
                st.write(r.get("problem_statement", ""))
                st.markdown(f"*Metric lever:* {E.LEVER.get(r.get('metric_lever', ''), r.get('metric_lever', ''))}  \n"
                            f"*Themes:* {r.get('theme_codes', '')}  \n*Confidence:* {r.get('confidence', '')}  \n"
                            f"*Sources verified:* {ok} of {len(cited)}")
 
# ---------- tab 3: evidence ----------
with tab_evidence:
    rep = pool_all["repeat_status"].value_counts()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Relevant coded posts", f"{len(pool_all):,}")
    c2.metric("Repeat behaviour stated", int((pool_all["repeat_status"] != "unknown").sum()))
    c3.metric("Outside-app posts", int((pool_all["branded"] == "no").sum()))
    c4.metric("Quotes verified verbatim", f"{(pool_all['quote_verified'] == 'yes').mean():.0%}")
    l, r = st.columns(2)
    with l:
        st.markdown("*Posts by source*")
        st.bar_chart(pool_all["source"].value_counts())
    with r:
        st.markdown("*Repeat behaviour, where stated*")
        st.bar_chart(rep.drop("unknown", errors="ignore"))
    st.subheader("How the two biases are handled")
    st.markdown("""
- *Bad experiences are over-represented in public posts.* Play Store reviews are collected separately for each star rating and then re-weighted to UC’s real rating mix; every theme is also shown among satisfied customers; each author is capped at three posts.
- *Customers who never came back leave no trace.* Posts that never mention UC (Reddit requests for a plumber, DIY videos, alternative apps) are tracked separately as the only public evidence of behaviour outside the app, and get reserved slots when answering questions. Where that evidence is thin, the engine says so; primary research fills the gap.
""")
    st.subheader("How it works")
    st.markdown("""
1. *Collect and clean:* App Store, Play Store (per star rating), YouTube comments and hand-collected Reddit threads; personal data removed, duplicates dropped.
2. *Discover themes:* an AI proposes themes from a stratified sample; a human reviews them into a 28-theme codebook.
3. *Code every post:* an AI codes each post (reasons, repeat behaviour, alternatives, expectations, a verbatim quote); labels and quotes are checked automatically.
4. *Quantify and compare:* themes are counted, bias-corrected and scored against the 90-day repeat metric (computed in code, as on this page).
5. *Ask:* answers use only retrieved posts and the computed comparison; cited sources are verified.
""")
    st.caption("Validation: ≈93% agreement in a second-model audit of 60 posts; ≈90% of quotes verified verbatim; all cited sources checked. "
               "Data is read live from the engine’s Google Sheet and refreshes every 10 minutes.")
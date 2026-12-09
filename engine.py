"""Analysis logic for the UC repeat-booking discovery engine (no Streamlit imports, so it can be tested on its own)."""
import json
import math
import random
import re
import pandas as pd
import requests

# Real star-rating mix of UC's Play Store listing, used to undo the deliberate over-sampling of low ratings.
TARGET = {"1": 0.04, "2": 0.01, "3": 0.02, "4": 0.06, "5": 0.87}
ADDR = {"yes": 1.0, "partial": 0.6, "no": 0.15}
LEVER = {
    "need_arises": "A new need arises",
    "need_recognised_and_acted_on": "Need is noticed and acted on",
    "uc_recalled_at_need": "UC comes to mind at the moment of need",
    "uc_chosen_over_alternatives": "UC is chosen over alternatives",
    "booking_completes_cleanly": "Booking completes cleanly",
}
SIDE_LABEL = {"yes": "In scope", "partial": "Partly in scope", "no": "Outside brief"}

# code: (label, within brief, metric lever, definition)
CODEBOOK = {
    "R01": ("Needed rarely", "partial", "need_arises", "Service genuinely needed rarely, so no reason to rebook soon"),
    "R02": ("Unsure when next service is due", "yes", "need_recognised_and_acted_on", "Does not know or track when the next service is due"),
    "R03": ("Does not think of UC for other needs", "yes", "uc_recalled_at_need", "Did not think of UC for a different need"),
    "R04": ("Uses a known local person", "partial", "uc_chosen_over_alternatives", "Goes to a known local person: building plumber, regular maid, local parlour"),
    "R05": ("Asks neighbours, society or a shop", "partial", "uc_chosen_over_alternatives", "Asks neighbours, society WhatsApp group, family or a nearby shop"),
    "R06": ("Needed someone fast, no slot", "partial", "uc_chosen_over_alternatives", "Needed someone fast; no slot available"),
    "R07": ("Job too small for an app", "yes", "uc_chosen_over_alternatives", "Job felt too small to book through an app"),
    "R08": ("Wants the same professional", "partial", "uc_chosen_over_alternatives", "Wants the same professional, or trusts a person more than the platform"),
    "R09": ("Price or value perception", "no", "uc_chosen_over_alternatives", "Expensive vs local, prices rose, hidden charges"),
    "R10": ("Quality or skill failure", "no", "booking_completes_cleanly", "Poor or incomplete work, untrained professional"),
    "R11": ("Cancellation or no-show", "no", "booking_completes_cleanly", "Cancelled at short notice or nobody arrived"),
    "R12": ("On-site scope dispute or upsell", "partial", "booking_completes_cleanly", "Out of scope on arrival, extra money or parts demanded"),
    "R13": ("Trust, safety, identity", "partial", "uc_chosen_over_alternatives", "Safety worries, or a different person arrived than shown"),
    "R14": ("Booking or app friction", "yes", "booking_completes_cleanly", "OTP, location, payment, slow or confusing flow"),
    "R15": ("Stuck with chatbot support", "partial", "booking_completes_cleanly", "No human to resolve a cancellation, refund or complaint"),
    "R16": ("Did it themselves or staff did", "partial", "uc_chosen_over_alternatives", "Did it themselves or household staff or family handled it"),
    "R17": ("Landlord or society handles it", "no", "need_arises", "Landlord, builder or society maintenance takes care of it"),
    "R18": ("Life change", "partial", "need_arises", "Moved, travel, guests left, festival over"),
    "R19": ("Rebooked out of habit", "yes", "uc_recalled_at_need", "Rebooked because it became routine"),
    "R20": ("Came back for another service", "yes", "uc_recalled_at_need", "Came back for a different service"),
    "R21": ("Expected follow-up after the job", "yes", "need_recognised_and_acted_on", "Expected advice, next-due date or follow-up that did not come"),
    "R22": ("Finds planning tiring, defers", "yes", "need_recognised_and_acted_on", "Finds planning home tasks tiring; defers"),
    "R23": ("Service caused damage", "no", "booking_completes_cleanly", "Service caused damage"),
    "R24": ("Late or rushed job", "no", "booking_completes_cleanly", "Very late or rushed through the job"),
    "R25": ("Warranty or follow-up friction", "partial", "booking_completes_cleanly", "Problem returned; warranty hard to claim"),
    "R26": ("Not available in area or not listed", "partial", "uc_chosen_over_alternatives", "Not available in area, or service not listed"),
    "R27": ("Needs regular help, one-off bookings do not fit", "partial", "uc_chosen_over_alternatives", "Needs regular help; one-off bookings do not fit"),
}
CATEGORIES = ["home_cleaning", "bathroom_kitchen_cleaning", "sofa_carpet_cleaning", "pest_control", "ac_appliance_repair",
              "ro_water_purifier", "plumbing", "electrical", "carpentry", "painting_waterproofing", "salon_women", "salon_men",
              "spa_massage", "instahelp", "smart_home_install", "multiple"]
CODED_COLS = ["item_id", "source", "branded", "rating", "url", "relevant", "category", "city_tier", "need_mode", "experience_valence",
              "repeat_status", "reasons", "emergent_reason", "alternatives", "post_service_expectation", "trigger", "summary_en",
              "quote", "quote_verified"]
STOP = set(("the a an and or of to in for on with what why how do does did is are was were who when which customers customer "
            "users user people they their them urban company uc service services book booking again get got not dont didnt never "
            "like would could should good bad first time").split())


def prepare(coded: pd.DataFrame) -> pd.DataFrame:
    """Keep relevant, India-based, de-duplicated posts with every expected column present."""
    df = coded.copy()
    for c in CODED_COLS:
        if c not in df.columns:
            df[c] = ""
    df = df.fillna("").astype(str)
    df = df[(df["item_id"] != "") & (df["relevant"] == "yes") & (df["city_tier"] != "international")]
    return df.drop_duplicates("item_id").reset_index(drop=True)


def reasons_of(s: str) -> list:
    return [x.strip() for x in str(s).split("|") if x.strip()]


def _is_app(src: str) -> bool:
    return src in ("app_store", "play_store")


def _is_non(rep: str) -> bool:
    return rep in ("did_not_return", "used_alternative_instead")


def theme_stats(pool: pd.DataFrame, target: dict = TARGET) -> pd.DataFrame:
    """Count, bias-correct and score every theme in the pool (same method as the n8n Stage 4)."""
    rows = pool.to_dict("records")
    if not rows:
        return pd.DataFrame()
    for r in rows:
        r["_reasons"] = reasons_of(r["reasons"])
    app = [r for r in rows if _is_app(r["source"]) and r["rating"] not in ("", "nan")]
    cnt = {}
    for r in app:
        k = str(int(round(float(r["rating"]))))
        cnt[k] = cnt.get(k, 0) + 1
    w = {k: (target.get(k, 0) / (cnt.get(k, 0) / max(len(app), 1)) if cnt.get(k) else 0) for k in "12345"}
    for r in app:
        r["_w"] = w[str(int(round(float(r["rating"]))))]

    def share(arr, code, weighted=False):
        num = den = 0.0
        for r in arr:
            ww = r["_w"] if weighted else 1.0
            den += ww
            if code in r["_reasons"]:
                num += ww
        return num / den if den else 0.0

    nonneg = [r for r in rows if r["experience_valence"] in ("positive", "neutral", "mixed")]
    unbr = [r for r in rows if r["branded"] == "no"]
    known = [r for r in rows if r["repeat_status"] not in ("", "unknown")]
    base_non = sum(_is_non(r["repeat_status"]) for r in known) / max(len(known), 1)
    codes = sorted({c for r in rows for c in r["_reasons"] if c != "R99"})
    out = []
    for code in codes:
        with_t = [r for r in rows if code in r["_reasons"]]
        kn = [r for r in with_t if r["repeat_status"] not in ("", "unknown")]
        lift = (sum(_is_non(r["repeat_status"]) for r in kn) / len(kn)) / base_non if len(kn) >= 5 and base_non > 0 else None
        ver = sum(r["quote_verified"] == "yes" for r in with_t) / max(len(with_t), 1)
        label, side, lever, definition = CODEBOOK.get(code, (code, "partial", "", ""))
        out.append(dict(code=code, theme=label, within_brief=side, lever=LEVER.get(lever, ""), definition=definition,
                        posts=len(with_t), raw_share=share(app, code), bias_corrected_share=share(app, code, True),
                        share_satisfied=share(nonneg, code), share_outside_app=share(unbr, code), nonreturn_lift=lift,
                        verified=ver))
    df = pd.DataFrame(out)
    mx = lambda c: max(df[c].max(), 1e-9)
    link = df["nonreturn_lift"].apply(lambda l: 0.5 if l is None or (isinstance(l, float) and math.isnan(l)) else min(l / 2, 1))
    conf = df["posts"].clip(upper=30) / 30 * (0.5 + 0.5 * df["verified"])
    df["score"] = (0.30 * df["bias_corrected_share"] / mx("bias_corrected_share")
                   + 0.25 * link
                   + 0.25 * df["share_satisfied"] / mx("share_satisfied")
                   + 0.20 * df["share_outside_app"] / mx("share_outside_app")) \
        * df["within_brief"].map(ADDR).fillna(0.6) * conf
    return df.sort_values("score", ascending=False).reset_index(drop=True)


def retrieve(pool: pd.DataFrame, question: str, k: int = 25, reserve_outside: int = 8):
    """Find posts relevant to the question; reserve slots for posts that never mention UC."""
    terms = [t for t in re.split(r"[^a-z0-9]+", question.lower()) if len(t) > 2 and t not in STOP]
    stems = [t[:5] if len(t) > 6 else t for t in terms]
    hay = (pool["summary_en"] + " " + pool["quote"] + " " + pool["reasons"] + " " + pool["emergent_reason"] + " " + pool["alternatives"]
           + " " + pool["post_service_expectation"] + " " + pool["trigger"] + " " + pool["category"] + " " + pool["need_mode"]
           + " " + pool["repeat_status"]).str.lower()
    score = sum(hay.str.contains(s, regex=False).astype(int) for s in stems) if stems else pd.Series(0, index=pool.index)
    score = score + ((score > 0) & (pool["quote_verified"] == "yes")) * 0.5
    scored = pool.assign(_s=score)[score > 0].sort_values("_s", ascending=False)
    outside = scored[scored["branded"] == "no"].head(reserve_outside)
    rest = scored[scored["branded"] != "no"].head(k - len(outside))
    picked = pd.concat([outside, rest])
    if len(picked) < 15:
        extra = pool[~pool["item_id"].isin(picked["item_id"])].sample(n=min(15 - len(picked), len(pool) - len(picked)), random_state=1)
        picked = pd.concat([picked, extra])
    return picked.drop(columns=["_s"], errors="ignore").reset_index(drop=True), len(scored)


def related_table(stats: pd.DataFrame, picked: pd.DataFrame, n: int = 6) -> pd.DataFrame:
    counts = {}
    for s in picked["reasons"]:
        for c in reasons_of(s):
            counts[c] = counts.get(c, 0) + 1
    if stats.empty:
        return stats
    t = stats[stats["code"].isin(counts)].copy()
    t["posts_in_question"] = t["code"].map(counts)
    top = t.head(n)
    # always show themes from posts that never mention UC: scarce, but the only public view of behaviour outside the app
    outside_codes = {c for s in picked.loc[picked["branded"] == "no", "reasons"] for c in reasons_of(s)}
    extra = t[t["code"].isin(outside_codes) & ~t["code"].isin(top["code"])].head(2)
    return pd.concat([top, extra]).reset_index(drop=True)


def facts(pool: pd.DataFrame, picked: pd.DataFrame, matched: int) -> dict:
    rep = picked["repeat_status"]
    return dict(posts_in_scope=len(pool), posts_matched=matched, shown=len(picked),
                did_not_return=int((rep == "did_not_return").sum()), returned=int(rep.str.startswith("returned").sum()),
                used_alternative=int((rep == "used_alternative_instead").sum()),
                satisfied=int((picked["experience_valence"] == "positive").sum()), outside_app_posts=int((picked["branded"] == "no").sum()))


SYSTEM = ("You are a product researcher answering questions about why Urban Company customers do or do not book again within 90 days. "
          "Use ONLY the evidence and the computed theme table. Go beyond sentiment: name the opportunity areas, quantify them with the "
          "numbers given (never invent numbers), compare them, and say which metric lever each would move. Respect the constraint: "
          "solutions must work from the customer side, with no discounts, coupons, memberships, pricing changes, or changes to how "
          "professionals are paid or managed; themes marked Outside brief are context, not recommendations. Most posts are UC app reviews, "
          "so never conclude what people usually do from how often UC appears; posts that do not mention UC are the only evidence of "
          "behaviour outside the app. Say plainly when evidence is thin. Output only JSON.")


def build_messages(question: str, category: str, fx: dict, table: pd.DataFrame, picked: pd.DataFrame) -> list:
    tbl = [dict(code=r.code, theme=r.theme, posts_in_question=int(r.posts_in_question), posts_total=int(r.posts),
                bias_corrected_share=round(r.bias_corrected_share, 3), share_among_satisfied=round(r.share_satisfied, 3),
                outside_app_share=round(r.share_outside_app, 3),
                nonreturn_lift=None if r.nonreturn_lift is None or pd.isna(r.nonreturn_lift) else round(r.nonreturn_lift, 2),
                within_brief=SIDE_LABEL.get(r.within_brief, r.within_brief), metric_lever=r.lever, score=round(r.score, 3))
           for r in table.itertuples()]
    ev = [dict(id=r.item_id, src=r.source, cat=r.category, valence=r.experience_valence, repeat=r.repeat_status, reasons=r.reasons,
               summary=r.summary_en[:140], quote=r.quote[:140] if r.quote_verified == "yes" else "") for r in picked.itertuples()]
    user = (f"QUESTION: {question}" + (f"\nCATEGORY FILTER: {category}" if category else "")
            + f"\nFACTS (computed, exact): {json.dumps(fx)}"
            + f"\nTHEME TABLE (computed): {json.dumps(tbl)}"
            + f"\nEVIDENCE: {json.dumps(ev, ensure_ascii=False)}\n"
            + 'Return JSON: {"answer":["2-3 short paragraphs"],"opportunity_comparison":["one line per opportunity area: what it is, its numbers, '
              'the metric lever, within brief or not"],"recommended_focus":"2 sentences","evidence_item_ids":["max 8 ids"],"caveats":["..."],'
              '"follow_up_questions":["2 interview questions"]}')
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse_json(text: str):
    t = str(text)
    if "</think>" in t:
        t = t.split("</think>")[-1]
    t = t.replace("`" * 3 + "json", "").replace("`" * 3, "").strip()
    s, e = min([i for i in (t.find("{"), t.find("[")) if i >= 0] or [0]), max(t.rfind("}"), t.rfind("]"))
    return json.loads(t[s:e + 1])


def ask_groq(api_key: str, model: str, messages: list, timeout: int = 60):
    """Returns (answer_dict, error_message). Never raises."""
    body = {"model": model, "messages": messages, "temperature": 0.2, "max_tokens": 2500, "response_format": {"type": "json_object"}}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
    try:
        r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {api_key}"},
                          json=body, timeout=timeout)
    except requests.RequestException as e:
        return None, f"Could not reach the AI service ({e.__class__.__name__}). The computed comparison above is still valid."
    if r.status_code == 429:
        return None, "The free AI allowance is busy. Wait about a minute and ask again; the computed comparison above is still valid."
    if r.status_code != 200:
        return None, f"The AI service returned an error ({r.status_code}). The computed comparison above is still valid."
    text = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
    try:
        return parse_json(text), None
    except Exception:
        clean = re.sub(r"\s+", " ", re.sub(r'[{}\[\]"]', " ", text)).strip()
        return ({"answer": [clean[:2500]], "caveats": ["Answer shown as plain text because the AI returned imperfect formatting."]}
                if clean else None), (None if clean else "The AI returned an empty answer. Try again in a minute.")


# ---------- helpers for the dashboard ----------
def posts_with(pool: pd.DataFrame, code: str) -> pd.DataFrame:
    return pool[pool["reasons"].apply(lambda s: code in reasons_of(s))]


def category_mix(pool: pd.DataFrame, code: str, k: int = 3) -> list:
    """Real service mix of the posts tagged with a theme (unknown categories excluded)."""
    cats = posts_with(pool, code)["category"]
    cats = cats[~cats.isin(["", "unknown"])]
    if cats.empty:
        return []
    vc = cats.value_counts(normalize=True).head(k)
    return [(c, float(v)) for c, v in vc.items()]


def theme_quotes(pool: pd.DataFrame, code: str, k: int = 3) -> list:
    """Verified verbatim quotes for a theme, longest first, spread across sources."""
    sub = posts_with(pool, code)
    sub = sub[(sub["quote_verified"] == "yes") & (sub["quote"].str.len() >= 25)].copy()
    if sub.empty:
        return []
    sub["_len"] = sub["quote"].str.len()
    sub = sub.sort_values("_len", ascending=False)
    out, seen_src = [], {}
    for _, r in sub.iterrows():  # round-robin over sources so one source does not dominate
        if seen_src.get(r["source"], 0) > len(out) // 2 and len(sub["source"].unique()) > 1:
            continue
        out.append(dict(quote=r["quote"], source=r["source"], url=r["url"], rating=r["rating"], repeat=r["repeat_status"]))
        seen_src[r["source"]] = seen_src.get(r["source"], 0) + 1
        if len(out) >= k:
            break
    return out

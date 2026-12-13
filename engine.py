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
CODED_COLS = ["prompt_version", "coded_at", "upkeep_evidence", "query_kind", "item_id", "source", "branded", "rating", "url", "relevant",
              "category", "city_tier", "need_mode", "experience_valence", "repeat_status", "reasons", "emergent_reason", "alternatives",
              "post_service_expectation", "trigger", "summary_en", "quote", "quote_verified"]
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
    df = df.sort_values("coded_at", kind="stable").drop_duplicates("item_id", keep="last")  # latest coding of each post
    df = df[(df["item_id"] != "") & (df["relevant"] == "yes") & (df["city_tier"] != "international")]
    return df.reset_index(drop=True)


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
    df["score"] = (0.30 * df["bias_corrected_share"] / mx("bias_corrected_share") + 0.25 * link
                   + 0.25 * df["share_satisfied"] / mx("share_satisfied") + 0.20 * df["share_outside_app"] / mx("share_outside_app")) \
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
                satisfied=int((picked["experience_valence"] == "positive").sum()),
                outside_app_posts=int((picked["branded"] == "no").sum()))


SYSTEM = ("You are a product researcher answering questions about why Urban Company customers do or do not book again within 90 days. "
          "Use ONLY the evidence and the computed theme table. Go beyond sentiment: name the opportunity areas, quantify them with the "
          "numbers given (never invent numbers), compare them, and say which metric lever each would move. Respect the constraint: "
          "solutions must work from the customer side, with no discounts, coupons, memberships, pricing changes, or changes to how "
          "professionals are paid or managed; themes marked Outside brief are context, not recommendations. Most posts are UC app reviews, "
          "so never conclude what people usually do from how often UC appears; posts that do not mention UC are the only evidence of "
          "behaviour outside the app. Say plainly when evidence is thin. "
          "The selected focus is 'Home upkeep keeps losing to more urgent things': the need exists but keeps being postponed until something breaks. "
          "The SELECTED BEHAVIOURAL BARRIERS block holds the exact figures shown on the dashboard. When asked about the leading barriers, give the same "
          "four selected barriers with the same mention counts and percentages for the active view, call the percentages 'share of selected barrier "
          "mentions', and never describe them as a percentage of customers or of all posts. If asked about the most-mentioned theme overall, report "
          "the broader finding given in the block with its count and rank. When asked why home upkeep is the focus, give its actual mention rank and "
          "opportunity priority in the active view, explain that opportunity priority reflects what can be addressed from the customer side, and quote "
          "supporting posts from the evidence. Use only the numbers given and keep answers concise. Output only JSON.")


def build_messages(question: str, category: str, fx: dict, table: pd.DataFrame, picked: pd.DataFrame, pain: str = "") -> list:
    tbl = [dict(code=r.code, theme=r.theme, posts_in_question=int(r.posts_in_question), posts_total=int(r.posts),
                bias_corrected_share=round(r.bias_corrected_share, 3), share_among_satisfied=round(r.share_satisfied, 3),
                outside_app_share=round(r.share_outside_app, 3),
                nonreturn_lift=None if r.nonreturn_lift is None or pd.isna(r.nonreturn_lift) else round(r.nonreturn_lift, 2),
                within_brief=SIDE_LABEL.get(r.within_brief, r.within_brief), metric_lever=r.lever, score=round(r.score, 3))
           for r in table.itertuples()]
    ev = [dict(id=r.item_id, src=r.source, cat=r.category, valence=r.experience_valence, repeat=r.repeat_status, reasons=r.reasons,
               summary=r.summary_en[:140], quote=r.quote[:140] if r.quote_verified == "yes" else "")
          for r in picked.itertuples()]
    user = (f"QUESTION: {question}"
            + (f"\nCATEGORY FILTER: {category}" if category else "")
            + f"\nFACTS (computed, exact): {json.dumps(fx)}\nTHEME TABLE (computed): {json.dumps(tbl)}"
            + (f"\nCUSTOMER PAIN POINTS (public posts matched to each pain point):\n{pain}" if pain else "")
            + f"\nEVIDENCE: {json.dumps(ev, ensure_ascii=False)}\n"
            'Return JSON: {"answer":["2-3 short paragraphs"],"opportunity_comparison":["one line per opportunity area: what it is, its numbers, '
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
        if r.status_code == 429:  # per-minute limit: wait as Groq asks (up to 15 s) and try once more
            import time as _t
            try:
                wait = float(r.headers.get("retry-after", "8"))
            except ValueError:
                wait = 8.0
            _t.sleep(min(max(wait, 2.0), 15.0))
            r = requests.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {api_key}"},
                              json=body, timeout=timeout)
    except requests.RequestException as e:
        return None, f"The answer service is temporarily unavailable ({e.__class__.__name__}). The related opportunity areas are still shown."
    if r.status_code == 429:
        return None, "High demand right now. Please try again in about a minute; the related opportunity areas are still shown."
    if r.status_code != 200:
        return None, f"The answer could not be generated (error {r.status_code}). The related opportunity areas are still shown."
    text = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")
    try:
        return parse_json(text), None
    except Exception:
        clean = re.sub(r"\s+", " ", re.sub(r'[{}\[\]"]', " ", text)).strip()
        return ({"answer": [clean[:2500]], "caveats": ["Answer shown in simplified format."]}
                if clean else None), (None if clean else "No answer was generated. Please try again in a minute.")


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


# ---------- customer pain points (from the product requirements document) ----------
# Evidence for each pain point is matched from the coded public posts only (the engine uses no survey data).
PAIN_POINTS = [
    dict(id="P1", name="Home upkeep keeps losing to more urgent things",
         short="People know a service is due, but work, travel and plans feel more pressing, so it slides until something breaks.",
         codes=["R02", "R22", "R21"], need_modes=["avoided_deferred", "reactive_breakdown"],
         pattern=r"postpon|put off|later|next week|forgot|remind|was due|overdue|broke|stopped working|not working|break ?down|urgent|busy",
         fixable="yes", focus=True,
         why="A timely reminder on WhatsApp, before the need turns urgent, with one tap to the right booking page."),
    dict(id="P2", name="Being at home for the slot is hard",
         short="Someone has to be home when the professional arrives; with changing office days, a fixed slot feels risky.",
         codes=[], need_modes=[],
         pattern=r"slot|be at home|stay home|whole day|half a day|office|leave work|reschedul|arriv\w* (?:late|early)|wait\w* for|timing|weekend",
         fixable="no",
         why="Needs flexible or shorter visit windows, which a reminder cannot change."),
    dict(id="P3", name="Unsure the next visit will be as good",
         short="A good first visit can feel like luck, so people hold back before rebooking or trying a new category.",
         codes=["R08"], need_modes=[],
         pattern=r"same (?:professional|person|guy|lady|partner)|consisten|luck|hit or miss|different (?:person|professional) every",
         fixable="partial", why="Partly a trust issue tied to professional quality, outside the brief."),
    dict(id="P4", name="For small jobs, the local person feels good enough",
         short="The building’s plumber is already in their phone; the app feels like extra steps for a quick fix.",
         codes=["R04", "R05", "R07"], need_modes=[],
         pattern=r"local (?:plumber|electrician|guy|person)|watchman|society|neighbou?r|hardware (?:store|shop)|small job",
         fixable="partial", why="A reminder helps little once the need is a quick, urgent fix."),
    dict(id="P5", name="Picking the right service takes effort",
         short="Each category has its own packages and add-ons; after a long day, choosing is one more decision.",
         codes=["R03"], need_modes=[],
         pattern=r"which (?:package|service|option)|too many (?:options|packages)|confus|add-?on|package",
         fixable="partial", why="Partly helped: the most relevant option is shown first."),
]
PAIN_BY_ID = {p["id"]: p for p in PAIN_POINTS}


def _hay(pool: pd.DataFrame) -> pd.Series:
    return (pool["summary_en"] + " " + pool["quote"] + " " + pool["trigger"] + " " + pool["post_service_expectation"] + " "
            + pool["emergent_reason"]).str.lower()


# Complaints about Urban Company's own service: a post about a cancellation or a bad repair is not evidence of deferring upkeep.
SERVICE_FAILURE = {"R06", "R09", "R10", "R11", "R12", "R13", "R14", "R15", "R23", "R24", "R25", "R26"}
P1_TIMING = (r"postpon|put off|putting off|delay(?:ed|ing)? (?:it|the|servic)|forgot|forget|remind|overdue|was due|is due|"
             r"kab (?:karana|karwana|karaye|kare|krna)|kitne (?:din|mahine)|saal (?:me|mein)|every (?:year|month|\d)|once a year|twice a year|"
             r"before (?:summer|diwali|monsoon|winter)|garmi (?:se pehle|start)|regular(?:ly)? servic|annual servic|haven'?t serviced|"
             r"not serviced|never (?:been )?serviced|last serviced|years? (?:since|without)")
P1_BREAK = r"not cooling|cooling nahi|cooling nhi|stopped working|band ho|leak|broke|kharab|not working|smell|noise|tripp"

UPKEEP_TYPES = {"forgetting": "Forgetting", "low_urgency": "Low urgency", "competing_priorities": "Competing priorities",
                "interval_uncertainty": "Unsure of service interval", "procrastination": "Procrastination",
                "reactive_maintenance": "Reactive maintenance"}
V3 = "coding-v3"


def is_v3(pool: pd.DataFrame) -> pd.Series:
    return pool["prompt_version"].eq(V3)


def upkeep_breakdown(pool: pd.DataFrame) -> list:
    """Evidence types behind the selected focus: one label per post (v3-coded), plus posts matched by the older rule."""
    m = pain_mask(pool, PAIN_BY_ID["P1"])
    sub = pool[m]
    out = [(UPKEEP_TYPES[k], int(v)) for k, v in sub.loc[is_v3(sub), "upkeep_evidence"].value_counts().items() if k in UPKEEP_TYPES]
    legacy = int((~is_v3(sub)).sum())
    if legacy:
        out.append(("Matched by rule (earlier tagging)", legacy))
    return out


def pain_mask(pool: pd.DataFrame, p: dict) -> pd.Series:
    hay = _hay(pool)
    codes = pool["reasons"].apply(lambda s: set(reasons_of(s)))
    if p["id"] == "P1":
        # Posts tagged with prompt v3 carry an AI evidence label for the umbrella theme (with exclusion rules for advice,
        # adverts and unrelated complaints). Older posts use the strict rule checked by manual review: deferral or timing
        # codes; deferral, "when is it due" or "never serviced" language; or a breakdown handled outside the app.
        v3 = is_v3(pool)
        failure = codes.apply(lambda c: bool(c & SERVICE_FAILURE))
        rule = (codes.apply(lambda c: bool(c & {"R02", "R22", "R21"})) | pool["need_mode"].eq("avoided_deferred")
                | (hay.str.contains(P1_TIMING, regex=True) & ~failure)
                | (pool["need_mode"].eq("reactive_breakdown") & ~failure & pool["branded"].eq("no")
                   & hay.str.contains(P1_BREAK, regex=True)))
        ai = pool["upkeep_evidence"].isin(UPKEEP_TYPES)
        return (v3 & ai) | (~v3 & rule)
    m = pool["need_mode"].isin(p["need_modes"]) | hay.str.contains(p["pattern"], regex=True)
    if p["codes"]:
        m = m | codes.apply(lambda c: any(x in c for x in p["codes"]))
    return m


def pain_point_stats(pool: pd.DataFrame) -> pd.DataFrame:
    """Evidence for each pain point from public posts: mentions, satisfied and lapsed counts, breakdowns handled late."""
    rows, n = [], max(len(pool), 1)
    for p in PAIN_POINTS:
        sub = pool[pain_mask(pool, p)]
        rows.append(dict(id=p["id"], name=p["name"], short=p["short"], focus=p.get("focus", False), fixable=p["fixable"], why=p["why"],
                         public_posts=len(sub), public_share=len(sub) / n,
                         satisfied=int(sub["experience_valence"].isin(["positive", "neutral", "mixed"]).sum()),
                         lapsed=int(sub["repeat_status"].isin(["did_not_return", "used_alternative_instead"]).sum()),
                         reactive=int((sub["need_mode"] == "reactive_breakdown").sum()),
                         ))
    df = pd.DataFrame(rows)
    return df.sort_values(["public_posts"], ascending=False).reset_index(drop=True)


PAIN_TRIGGERS = {"P1": r"forget|forgot|remind|later|postpon|delay|push|urgent|busy|due|upkeep|maintenance|break|broke|reactive|time to|right time|deep clean|ac servic",
                 "P2": r"slot|at home|be home|office|schedul|timing|weekend|availability|wait",
                 "P3": r"same professional|consisten|trust|as good|quality next|luck",
                 "P4": r"local|small job|plumber|electrician|neighbou?r|society|watchman|quick fix",
                 "P5": r"package|choose|choosing|which service|add-?on|confus|options"}


def pain_points_for_question(question: str) -> list:
    q = question.lower()
    return [pid for pid, pat in PAIN_TRIGGERS.items() if re.search(pat, q)]


def pain_posts(pool: pd.DataFrame, pid: str, k: int = 8) -> pd.DataFrame:
    sub = pool[pain_mask(pool, PAIN_BY_ID[pid])].copy()
    sub["_v"] = (sub["quote_verified"] == "yes").astype(int) + (sub["branded"] == "no").astype(int)
    return sub.sort_values("_v", ascending=False).drop(columns="_v").head(k)


def pain_context(stats_df: pd.DataFrame, pids: list) -> str:
    """Compact text block about the pain points for the answer prompt."""
    lines = []
    for r in stats_df.itertuples():
        if pids and r.id not in pids and not r.focus:
            continue
        lines.append(f"{r.id} {r.name}{' [SELECTED FOCUS]' if r.focus else ''}: public posts {r.public_posts} "
                     f"({r.public_share:.0%}; {r.reactive} describe acting only after something broke; {r.lapsed} lapsed); "
                     f"addressable by the reminder bot: {r.fixable}.")
    return "\n".join(lines)


# ---------- the selected pain point, scored as a theme alongside the others ----------
FOCUS_CODE = "P1"
CODEBOOK[FOCUS_CODE] = ("Home upkeep keeps losing to more urgent things", "yes", "need_recognised_and_acted_on",
                        "Customers know a service is due but defer it until something breaks, then turn to whoever is nearest")


def add_pain_theme(pool: pd.DataFrame) -> pd.DataFrame:
    """Tag posts that match the selected pain point with the code P1, so it is counted, bias-corrected and scored
    exactly like every other theme. Uses only existing coded fields; nothing is re-fetched or re-coded."""
    out = pool.copy()
    m = pain_mask(out, PAIN_BY_ID["P1"])
    out.loc[m, "reasons"] = out.loc[m, "reasons"].apply(lambda s: "|".join([x for x in reasons_of(s) if x != FOCUS_CODE] + [FOCUS_CODE]))
    return out


def lens_context(pool: pd.DataFrame, k: int = 3) -> str:
    """P1's share and rank among all posts, satisfied customers and posts outside the app (public posts only)."""
    codes = pool["reasons"].apply(reasons_of)
    views = {"posts outside the app (no mention of Urban Company; the dashboard's default view)": pool["branded"].eq("no").values,
             "posts from satisfied customers (positive, neutral or mixed)": pool["experience_valence"].isin(["positive", "neutral", "mixed"]).values,
             "all analysed posts": pool.index == pool.index}
    all_codes = sorted({c for cs in codes for c in cs if c != "R99"})
    lines = []
    for name, m in views.items():
        n = int(m.sum())
        if not n:
            continue
        cnt = {c: sum(c in cs for cs in codes[m]) for c in all_codes}
        tot = max(sum(cnt.values()), 1)  # all barrier mentions in this view (shares add up to 100%)
        sh = sorted(((c, cnt[c] / tot) for c in all_codes), key=lambda x: -x[1])
        order = [c for c, _ in sh]
        rank = order.index(FOCUS_CODE) + 1 if FOCUS_CODE in order else None
        p1 = dict(sh).get(FOCUS_CODE, 0.0)
        top = ", ".join(f"{CODEBOOK.get(c, (c,))[0]} {v:.1%}" for c, v in sh[:k])
        act = [c for c in order if CODEBOOK.get(c, ("", "partial"))[1] == "yes"]
        act_rank = act.index(FOCUS_CODE) + 1 if FOCUS_CODE in act else None
        nxt = next((c for c in act if c != FOCUS_CODE), None)
        lines.append(f"Among {name} (n={n} posts, {tot} barrier mentions): P1 {p1:.1%} of barrier mentions ({cnt.get(FOCUS_CODE, 0)} posts)"
                     + (f", rank #{rank} of {len(order)} overall" if rank else "")
                     + (f", #{act_rank} among barriers fixable from the customer side" if act_rank else "")
                     + (f" (next: {CODEBOOK[nxt][0]} {dict(sh)[nxt]:.1%})" if nxt and act_rank == 1 else "")
                     + f"; top themes: {top}.")
    return "VIEWS (public posts):\n" + "\n".join(lines)


# ---------- four barrier groups: ONE calculation used by the dashboard and the copilot ----------
METHOD_VERSION = "selected-v2"
# Signals that belong to the selected pain point are merged into it (each post counted once).
FOCUS_SUBTHEMES = {"R02", "R21", "R22"}
SIDE_ORDER = {"yes": 0, "partial": 1, "no": 2}
# key: (label, theme codes in the group, addressable from the customer side). The focus group uses the pain-point rule.
BARRIER_GROUPS = {  # the four selected behavioural barriers shown on the dashboard
    FOCUS_CODE: ("Home upkeep keeps losing to more urgent things", None, "yes"),
    "R01": ("Needed rarely", {"R01"}, "partial"),
    "R04": ("Uses a known local person", {"R04"}, "partial"),
    "R07": ("Job too small for an app", {"R07"}, "yes"),
}
GROUPED_CODES = FOCUS_SUBTHEMES | {c for _, cs, _ in BARRIER_GROUPS.values() if cs for c in cs}
VIEWS = ["Outside the app", "Satisfied customers", "All posts"]


def view_mask(pool: pd.DataFrame, view: str) -> pd.Series:
    if view == "Outside the app":
        return pool["branded"].eq("no")
    if view == "Satisfied customers":
        return pool["experience_valence"].isin(["positive", "neutral", "mixed"])
    return pd.Series(True, index=pool.index)


def group_mask(pool: pd.DataFrame, key: str) -> pd.Series:
    """Posts in a barrier group; a post with several codes from the same group is counted once."""
    _, codes, _ = BARRIER_GROUPS[key]
    if codes is None:
        return pain_mask(pool, PAIN_BY_ID["P1"])
    return pool["reasons"].apply(lambda s: bool(set(reasons_of(s)) & codes))


def barrier_panel(pool: pd.DataFrame) -> pd.DataFrame:
    """Four barrier groups for the posts given. share = group mentions / all selected barrier mentions (adds up to 100%).
    opportunity_rank: groups fully addressable from the customer side first, then by mentions."""
    rows = []
    for key, (label, _, side) in BARRIER_GROUPS.items():
        rows.append(dict(code=key, theme=label, side=side, mentions=int(group_mask(pool, key).sum())))
    df = pd.DataFrame(rows)
    total = int(df["mentions"].sum())
    df["share"] = df["mentions"] / max(total, 1)
    raw = df["share"] * 1000  # one-decimal percentages that add to exactly 100.0
    base = raw.apply(int)
    for i in (raw - base).sort_values(ascending=False).index[: int(round(1000 - base.sum())) if total else 0]:
        base[i] += 1
    df["share_pct"] = base / 10
    df["mention_rank"] = df["mentions"].rank(ascending=False, method="min").astype(int)
    order = df.assign(_s=df["side"].map(SIDE_ORDER)).sort_values(["_s", "mentions"], ascending=[True, False]).index
    df["opportunity_rank"] = pd.Series(range(1, len(df) + 1), index=order).reindex(df.index)
    df["total_mentions"] = total
    return df


def group_category_mix(pool: pd.DataFrame, key: str, k: int = 3) -> list:
    cats = pool.loc[group_mask(pool, key), "category"]
    cats = cats[~cats.isin(["", "unknown"])]
    return [] if cats.empty else [(c, float(v)) for c, v in cats.value_counts(normalize=True).head(k).items()]


def group_quotes(pool: pd.DataFrame, key: str, k: int = 3) -> list:
    sub = pool[group_mask(pool, key) & (pool["quote_verified"] == "yes") & (pool["quote"].str.len() >= 25)].copy()
    if sub.empty:
        return []
    sub["_v"] = sub["upkeep_evidence"].isin(UPKEEP_TYPES).astype(int) if key == FOCUS_CODE else 0
    sub = sub.assign(_len=sub["quote"].str.len()).sort_values(["_v", "_len"], ascending=False)
    return [dict(quote=r.quote, source=r.source, url=r.url, rating=r.rating) for r in sub.head(k).itertuples()]


def theme_ranking(pool: pd.DataFrame) -> list:
    """Every theme (the selected pain point counted as one theme, its sub-themes merged into it) ranked by mentions."""
    codes = pool["reasons"].apply(reasons_of)
    cnt = {c: int(sum(c in cs for cs in codes)) for c in CODEBOOK if c not in FOCUS_SUBTHEMES | {"R99", FOCUS_CODE}}
    cnt[FOCUS_CODE] = int(pain_mask(pool, PAIN_BY_ID["P1"]).sum())
    ordered = sorted(((c, v) for c, v in cnt.items() if v), key=lambda x: -x[1])
    return [(c, v, i + 1) for i, (c, v) in enumerate(ordered)]


def broader_finding(pool: pd.DataFrame):
    """The most-mentioned theme that is not one of the selected barriers: (code, mentions, overall rank) or None."""
    for c, v, r in theme_ranking(pool):
        if c not in BARRIER_GROUPS:
            return c, v, r
    return None


def other_themes(pool: pd.DataFrame) -> list:
    codes = pool["reasons"].apply(reasons_of)
    cnt = {c: int(sum(c in cs for cs in codes)) for c in CODEBOOK if c not in GROUPED_CODES | {"R99", FOCUS_CODE}}
    return sorted(((c, v) for c, v in cnt.items() if v), key=lambda x: -x[1])


def panel_signature(pool: pd.DataFrame) -> str:
    """Changes whenever the data, the groups or the method change (used to invalidate cached copilot answers)."""
    parts = [METHOD_VERSION, str(len(pool))]
    for v in VIEWS:
        p = barrier_panel(pool[view_mask(pool, v)])
        parts += [f"{r.code}:{r.mentions}" for r in p.itertuples()]
    return "|".join(parts)


def panel_context(pool: pd.DataFrame, active_view: str) -> str:
    """Exact dashboard figures for the copilot: the active view first, then the other two views."""
    lines = []
    for v in [active_view] + [x for x in VIEWS if x != active_view]:
        sub = pool[view_mask(pool, v)]
        if not len(sub):
            continue
        p = barrier_panel(sub)
        parts = "; ".join(f"{r.theme}: {r.mentions} mentions, {r.share_pct:.1f}% of selected barrier mentions, mention rank #{r.mention_rank}, "
                          f"opportunity priority #{r.opportunity_rank}" for r in p.itertuples())
        tag = " [ACTIVE VIEW ON THE DASHBOARD]" if v == active_view else ""
        bf = broader_finding(sub)
        extra = (f" Broader finding outside the selected four: {CODEBOOK[bf[0]][0]}, {bf[1]} mentions, #{bf[2]} of all themes in this view."
                 if bf else "")
        lines.append(f"{v}{tag} ({len(sub)} posts, {int(p['total_mentions'].iloc[0])} selected barrier mentions): {parts}.{extra}")
    return ("SELECTED BEHAVIOURAL BARRIERS (computed; shares are of the combined mentions of the four selected barriers, not of customers or "
            "of all posts; opportunity priority puts barriers fully addressable from the customer side first, then orders by mentions):\n"
            + "\n".join(lines))

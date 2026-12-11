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

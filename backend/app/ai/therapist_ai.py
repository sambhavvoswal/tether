"""Therapist-facing AI: pre-session summaries and note organisation.

Inputs are restricted to what the therapist is authorised to see: items the
client has shared (``is_shared``), and the therapist's own approved notes.
Client names and identifiers are never sent to the model (data minimisation).
Outputs are stored as AIInsight rows, labelled as AI-generated, and never
become clinical records unless a therapist copies them into an approved note.
"""

import json
import re
from collections import Counter
from datetime import datetime

from app.ai.providers import AIUnavailable, get_llm
from app.services.text_analysis import keywords

AI_LABEL = "AI-generated observation — review before relying on it. Not part of the clinical record."

SUMMARY_KEYS = ("overview", "recurring_themes", "changes_over_time", "important_updates", "discussion_areas")
NOTE_KEYS = ("summary", "key_points", "follow_ups", "goals")

_LOW_MOODS = {"low", "struggling", "anxious", "numb", "angry"}


def _fmt_date(dt: datetime) -> str:
    return dt.strftime("%d %b %Y")


def heuristic_summary(journals: list[dict], moods: list[dict], last_followups: list[str]) -> dict:
    overview = (
        f"During this period the client shared {len(journals)} "
        f"{'entry' if len(journals) == 1 else 'entries'} and {len(moods)} mood "
        f"{'check-in' if len(moods) == 1 else 'check-ins'}."
    )
    themes = [w for w, _ in keywords([j["text"] for j in journals], top=6)]
    emotion_counts = Counter(e for m in moods for e in m.get("emotions", []))
    themes += [f"emotion: {e}" for e, c in emotion_counts.most_common(3) if c >= 2]

    changes = "Not enough shared check-ins to describe a change over time."
    if len(moods) >= 4:
        half = len(moods) // 2
        first, second = moods[:half], moods[half:]
        low1 = sum(m["mood"] in _LOW_MOODS for m in first) / len(first)
        low2 = sum(m["mood"] in _LOW_MOODS for m in second) / len(second)
        common1 = Counter(m["mood"] for m in first).most_common(1)[0][0]
        common2 = Counter(m["mood"] for m in second).most_common(1)[0][0]
        if abs(low2 - low1) < 0.2:
            changes = f"Shared moods were broadly similar across the period (most often '{common2}')."
        elif low2 > low1:
            changes = (
                f"Shared check-ins later in the period were more often difficult moods "
                f"(most often '{common1}' earlier, '{common2}' later)."
            )
        else:
            changes = (
                f"Shared check-ins later in the period were less often difficult moods "
                f"(most often '{common1}' earlier, '{common2}' later)."
            )

    updates = []
    for j in journals[-3:][::-1]:
        title = j.get("title") or (j["text"][:80] + ("…" if len(j["text"]) > 80 else ""))
        updates.append(f"{j['date']}: {title}")

    discussion = [f"Follow-up from last session: {f}" for f in last_followups[:3]]
    if themes:
        discussion.append(f"Recurring words in shared entries: {', '.join(themes[:3])}.")
    if changes.startswith("Shared check-ins later in the period were more often"):
        discussion.append("How the most recent weeks have felt, given the shift in shared check-ins.")
    if not discussion:
        discussion.append("No specific areas stood out from the shared information.")

    return {
        "overview": overview,
        "recurring_themes": themes,
        "changes_over_time": changes,
        "important_updates": updates,
        "discussion_areas": discussion,
    }


_SUMMARY_PROMPT = """You help a verified therapist prepare for a session. You receive ONLY items the \
client chose to share, plus the therapist's own follow-ups from the last session.

Return a JSON object with exactly these keys:
  "overview": string (2-3 sentences),
  "recurring_themes": array of short strings,
  "changes_over_time": string,
  "important_updates": array of short strings, each starting with the date,
  "discussion_areas": array of short strings phrased as possible areas to explore.

Rules: describe observations only, citing what was shared. Do NOT diagnose, score, label conditions, \
assess risk or recommend treatment. Do not speculate beyond the data. If data is sparse, say so."""


def _coerce(data: dict, keys: tuple[str, ...], list_keys: set[str]) -> dict | None:
    if not isinstance(data, dict) or not all(k in data for k in keys):
        return None
    out: dict = {}
    for k in keys:
        v = data[k]
        if k in list_keys:
            if isinstance(v, str):
                v = [v]
            if not isinstance(v, list):
                return None
            out[k] = [str(x)[:500] for x in v][:10]
        else:
            out[k] = str(v)[:2000]
    return out


def _parse_json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def pre_session_summary(journals: list[dict], moods: list[dict], last_followups: list[str]) -> tuple[dict, str]:
    """Return (summary dict, model name)."""
    fallback = heuristic_summary(journals, moods, last_followups)
    provider = get_llm()
    payload = {
        "shared_entries": [
            {"date": j["date"], "title": j.get("title"), "text": j["text"][:2000]} for j in journals[-30:]
        ],
        "shared_mood_checkins": [
            {"date": m["date"], "mood": m["mood"], "emotions": m.get("emotions", []), "intensity": m.get("intensity")}
            for m in moods[-60:]
        ],
        "last_session_follow_ups": last_followups[:10],
    }
    try:
        raw = provider.chat(
            _SUMMARY_PROMPT,
            [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            task="summary",
            hints={"fallback": json.dumps(fallback)},
            temperature=0.2,
            max_tokens=900,
            json_mode=True,
        )
    except AIUnavailable:
        return fallback, "local-rules"
    parsed = _coerce(
        _parse_json(raw) or {}, SUMMARY_KEYS, {"recurring_themes", "important_updates", "discussion_areas"}
    )
    if parsed is None:
        return fallback, "local-rules"
    return parsed, provider.name


_FOLLOW_UP = re.compile(
    r"(follow[- ]?up|next (time|session)|homework|to ?do|check in|revisit|फ़ॉलो|फॉलो|अगले सत्र|अगली बार)"
)


def heuristic_note_organisation(raw: str) -> dict:
    # Split on new lines, semicolons and sentence ends (including the Hindi danda).
    parts = re.split(r"[\n;]+|(?<=[.!?\u0964])\s+", raw)
    lines = [re.sub(r"^[\s\-\*•\d.)]+", "", ln).strip() for ln in parts]
    lines = [ln for ln in lines if ln]
    follow, goals, points = [], [], []
    for ln in lines:
        low = ln.lower()
        if _FOLLOW_UP.match(low):
            follow.append(ln)
        elif "goal" in low or low.startswith("aim") or "लक्ष्य" in low:
            goals.append(ln)
        else:
            points.append(ln)
    summary = points[0] if points else (lines[0] if lines else "")
    return {"summary": summary[:300], "key_points": points[:12], "follow_ups": follow[:10], "goals": goals[:10]}


_NOTE_PROMPT = """Organise a therapist's own session notes. Return a JSON object with keys \
"summary" (string, 1-2 sentences), "key_points" (array), "follow_ups" (array), "goals" (array). \
Use ONLY what is in the notes; rephrase minimally; do not add interpretations, diagnoses or \
recommendations. If a section has nothing, return an empty array."""


def organise_notes(raw: str) -> tuple[dict, str]:
    fallback = heuristic_note_organisation(raw)
    provider = get_llm()
    try:
        out = provider.chat(
            _NOTE_PROMPT,
            [{"role": "user", "content": raw[:8000]}],
            task="note_organisation",
            hints={"fallback": json.dumps(fallback)},
            temperature=0.1,
            max_tokens=900,
            json_mode=True,
        )
    except AIUnavailable:
        return fallback, "local-rules"
    parsed = _coerce(_parse_json(out) or {}, NOTE_KEYS, {"key_points", "follow_ups", "goals"})
    if parsed is None:
        return fallback, "local-rules"
    return parsed, provider.name


def to_shared_journal(entry) -> dict:
    return {"date": _fmt_date(entry.created_at), "title": entry.title, "text": entry.body}


def to_shared_mood(m) -> dict:
    return {"date": _fmt_date(m.created_at), "mood": m.mood, "emotions": m.emotions or [], "intensity": m.intensity}

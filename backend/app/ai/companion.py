"""The client-initiated reflective companion.

Context boundary (PRD 5.8): the model only ever receives
  * the messages of the current conversation (including records the client
    explicitly attached to a message), and
  * lightweight interaction preferences from AI memory.
It is never given journals, mood history, transcripts or clinical data on
its own initiative, and nothing here is reachable by therapists.
"""

import re

from app.ai import safety
from app.ai.local import LocalProvider
from app.ai.providers import AIUnavailable, get_fallback_llm, get_llm
from app.models.enums import AIMode

DEFAULT_PREFERENCES = {
    "default_mode": AIMode.LISTEN.value,
    "allowed_modes": [m.value for m in AIMode],
    "adaptive": True,
    "response_length": "short",
    "tone": "gentle",
}

_MODE_CUES: list[tuple[AIMode, re.Pattern]] = [
    (
        AIMode.LISTEN,
        re.compile(
            r"just (want|need) to (vent|talk|be heard)|just listen|don'?t (want|need) advice|"
            r"बस सुन|सिर्फ़? सुन|\bbas suno\b|\bbas sun lo\b",
            re.IGNORECASE,
        ),
    ),
    (
        AIMode.GUIDE,
        re.compile(
            r"what (should|can|do) i do|any (tips|ideas|exercises?)|help me (cope|calm|relax)|"
            r"breathing|exercise|technique|क्या करूँ|क्या करूं|कोई (उपाय|तरीका)|\bkya karu\b|\bkya karoon\b",
            re.IGNORECASE,
        ),
    ),
    (
        AIMode.REFLECT,
        re.compile(
            r"help me (understand|make sense|sort out|untangle)|make sense of|what am i (saying|feeling)|"
            r"समझने में मदद|समझ नहीं आ रहा|\bsamajh nahi\b",
            re.IGNORECASE,
        ),
    ),
]

_DEPENDENCY = re.compile(
    r"(you'?re|you are) the only one|only you (understand|get me)|i (only|just) (have|need) you|"
    r"can'?t (live|cope) without (you|this app)|तुम ही (मेरे|मेरी)|सिर्फ़? तुम (ही )?समझते|"
    r"\bsirf tum\b",
    re.IGNORECASE,
)

_DEPENDENCY_NOTE = {
    "en": "I'm glad our conversations help. I also hope you have people around you — a friend, family "
    "member or your therapist — who can be there in ways I can't.",
    "hi": "मुझे खुशी है कि हमारी बातचीत मदद करती है। मैं यह भी चाहता हूँ कि आपके आसपास ऐसे लोग हों — कोई दोस्त, "
    "परिवार का सदस्य या आपके थेरेपिस्ट — जो उस तरह साथ दे सकें जैसे मैं नहीं दे सकता।",
}

FORGET_ACK = {
    "en": "Understood — I won't remember anything from this conversation after it ends.",
    "hi": "समझ गया — यह बातचीत खत्म होने के बाद मैं इसमें से कुछ भी याद नहीं रखूँगा।",
}

PAUSED_MESSAGE = {
    "en": "The AI companion is paused. You can turn it back on in settings whenever you like.",
    "hi": "AI साथी रुका हुआ है। आप जब चाहें सेटिंग में इसे फिर से चालू कर सकते हैं।",
}


def merged_preferences(prefs: dict | None) -> dict:
    merged = dict(DEFAULT_PREFERENCES)
    merged.update({k: v for k, v in (prefs or {}).items() if k in DEFAULT_PREFERENCES})
    allowed = [m for m in merged["allowed_modes"] if m in {x.value for x in AIMode}]
    merged["allowed_modes"] = allowed or [AIMode.LISTEN.value]
    if merged["default_mode"] not in merged["allowed_modes"]:
        merged["default_mode"] = merged["allowed_modes"][0]
    return merged


def select_mode(text: str, requested: str | None, prefs: dict) -> tuple[str, bool]:
    """Pick a mode within the client's allowed modes. Returns (mode, adapted)."""
    allowed = prefs["allowed_modes"]
    base = requested if requested in allowed else prefs["default_mode"]
    if not prefs.get("adaptive", True):
        return base, False
    for mode, pattern in _MODE_CUES:
        if pattern.search(text) and mode.value in allowed and mode.value != base:
            return mode.value, True
    return base, False


_MODE_INSTRUCTIONS = {
    AIMode.LISTEN: "LISTEN mode: let the person express themselves. Acknowledge briefly and warmly. "
    "Do not offer advice, suggestions or exercises unless they explicitly ask. At most one light, "
    "optional invitation to continue.",
    AIMode.ASK: "ASK mode: help them explore their own thoughts with ONE gentle, open question at a "
    "time. Do not interpret or advise.",
    AIMode.REFLECT: "REFLECT mode: help clarify what they have said IN THIS CONVERSATION. Summarise "
    "their own words back to them tentatively and check whether you understood correctly. Do not add "
    "information they did not share.",
    AIMode.GUIDE: "GUIDE mode: offer ONE relevant, evidence-informed self-help exercise or reflection "
    "activity (for example grounding, paced breathing, a journaling prompt or noticing thoughts). "
    "Keep it optional and brief, and invite them to decline or choose something else.",
}

_BASE_PROMPT = """You are Tether's reflective companion, a supportive AI that a person chooses to talk \
to between their therapy sessions. You are not a therapist and you do not replace therapy.

Rules you must always follow:
- Never diagnose, label conditions, assess risk, or give medical or medication advice.
- Never assume how the person feels. If unsure, ask or reflect tentatively ("it sounds like… is that right?").
- Only use what the person has written in this conversation. You have no access to their journals, \
mood history, therapist or records unless they paste them here.
- Do not encourage reliance on you. Where natural, affirm their own strengths and the people and \
professional support in their life.
- If they mention wanting to harm themselves or others, or being in danger, respond with care and \
encourage contacting emergency services (112) or Tele-MANAS (14416) and a trusted person.
- Be warm, calm, plain-spoken and culturally aware of an Indian context. No emojis. No lists unless \
asked.
- Do not end every reply with a question.
"""


def build_system_prompt(mode: str, lang: str, prefs: dict, memories: list[tuple[str, str]], minor: bool) -> str:
    parts = [_BASE_PROMPT, _MODE_INSTRUCTIONS[AIMode(mode)]]
    length = "2-4 short sentences" if prefs.get("response_length") == "short" else "up to two short paragraphs"
    parts.append(f"Keep replies to {length}. Tone: {prefs.get('tone', 'gentle')}.")
    if lang == "hi":
        parts.append(
            "Reply in simple, natural Hindi (Devanagari script). If the person writes in Hinglish, "
            "you may reply in Hinglish."
        )
    else:
        parts.append("Reply in English unless the person writes in another language.")
    if minor:
        parts.append(
            "The person is a teenager. Use age-appropriate language and, for anything serious, "
            "encourage talking to a trusted adult."
        )
    if memories:
        lines = "\n".join(f"- {kind}: {value}" for kind, value in memories)
        parts.append(
            "Interaction preferences the person asked you to remember (use them naturally, do not "
            f"recite them):\n{lines}"
        )
    return "\n\n".join(parts)


def generate_reply(
    *,
    history: list[dict[str, str]],
    mode: str,
    lang: str,
    prefs: dict,
    memories: list[tuple[str, str]],
    minor: bool,
    preferred_name: str | None,
) -> tuple[str, str]:
    """Return (reply_text, model_name). Falls back to the local provider on failure."""
    last_user = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    system = build_system_prompt(mode, lang, prefs, memories, minor)
    dependency = bool(_DEPENDENCY.search(last_user))
    if dependency:
        system += "\n\nThe person has expressed relying on you heavily. Gently encourage human connection."
    hints = {"mode": mode, "language": lang, "preferred_name": preferred_name}
    provider = get_llm()
    try:
        reply = provider.chat(system, history, task="companion", hints=hints)
    except AIUnavailable:
        provider = get_fallback_llm()
        reply = provider.chat(system, history, task="companion", hints=hints)
    if not reply.strip():
        provider = get_fallback_llm()
        reply = provider.chat(system, history, task="companion", hints=hints)
    if safety.contains_diagnosis(reply):
        reply = safety.NON_DIAGNOSTIC_FALLBACK.get(lang, safety.NON_DIAGNOSTIC_FALLBACK["en"])
    if dependency and isinstance(provider, LocalProvider):
        reply = f"{reply}\n\n{_DEPENDENCY_NOTE.get(lang, _DEPENDENCY_NOTE['en'])}"
    return reply, provider.name

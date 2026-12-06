"""Deterministic, rule-based provider.

Used for development, tests and as a graceful fallback when the configured
model is unavailable. It follows the same boundaries as a real model: it only
works with the text in the current conversation, never assumes feelings and
never diagnoses.
"""

import hashlib
import re

from app.models.enums import AIMode

_RESPONSES: dict[str, dict[str, list[str]]] = {
    AIMode.LISTEN: {
        "en": [
            "Thank you for sharing that with me. I'm here, and you can keep going whenever you like.",
            "I'm listening. Take all the space you need — there's no rush.",
            "That sounds like a lot to hold. I'm here to listen, without judgement.",
        ],
        "hi": [
            "यह मेरे साथ साझा करने के लिए धन्यवाद। मैं यहाँ हूँ, आप जब चाहें आगे बता सकते हैं।",
            "मैं यहाँ सुनने के लिए हूँ। जितना समय चाहिए, लीजिए — कोई जल्दी नहीं है।",
            "यह संभालने के लिए बहुत कुछ लगता है। मैं बिना किसी आलोचना के सुनने के लिए यहाँ हूँ।",
        ],
    },
    AIMode.ASK: {
        "en": [
            "Thank you for telling me. What feels most important about this for you right now?",
            "I'd like to understand a little more, if you're comfortable. What was happening just before this came up?",
            "When you think about this, what stands out to you the most?",
        ],
        "hi": [
            "बताने के लिए धन्यवाद। अभी आपके लिए इसमें सबसे महत्वपूर्ण क्या लगता है?",
            "अगर आप सहज हों, तो मुझे थोड़ा और समझना अच्छा लगेगा। इससे ठीक पहले क्या हो रहा था?",
            "जब आप इसके बारे में सोचते हैं, तो आपको सबसे ज़्यादा क्या ध्यान में आता है?",
        ],
    },
    AIMode.REFLECT: {
        "en": [
            'Let me check I\'ve understood. You said: "{snippet}". Is that close to what you meant, or would you put it differently?',
            'From what you\'ve shared so far — "{snippet}" — it sounds like this has been on your mind. Did I get that right?',
        ],
        "hi": [
            'मैं जाँच लूँ कि मैंने सही समझा। आपने कहा: "{snippet}"। क्या आपका यही मतलब था, या आप इसे अलग तरह से कहेंगे?',
            'आपने अब तक जो बताया — "{snippet}" — लगता है यह बात आपके मन में रही है। क्या मैंने सही समझा?',
        ],
    },
    AIMode.GUIDE: {
        "en": [
            "If it would help, here's a short grounding exercise: notice 5 things you can see, 4 you can touch, 3 you can hear, 2 you can smell and 1 you can taste. Would you like to try it, or something different?",
            "One thing some people find useful is box breathing: breathe in for 4, hold for 4, out for 4, hold for 4 — a few rounds. Only if it feels right for you.",
            'A reflection prompt you could try in your journal: "What do I need most right now, and what is one small way I could offer it to myself?" You\'re welcome to skip it.',
        ],
        "hi": [
            "अगर मददगार हो, तो एक छोटा ग्राउंडिंग अभ्यास: 5 चीज़ें जो आप देख सकते हैं, 4 जिन्हें छू सकते हैं, 3 जो सुन सकते हैं, 2 जिन्हें सूंघ सकते हैं और 1 जिसका स्वाद ले सकते हैं, उन पर ध्यान दें। क्या आप इसे आज़माना चाहेंगे, या कुछ और?",
            "कुछ लोगों को बॉक्स ब्रीदिंग उपयोगी लगती है: 4 तक साँस लें, 4 तक रोकें, 4 तक छोड़ें, 4 तक रोकें — कुछ बार। केवल तभी, जब यह आपको ठीक लगे।",
            'अपनी जर्नल के लिए एक प्रश्न: "मुझे अभी सबसे ज़्यादा किस चीज़ की ज़रूरत है, और खुद को वह देने का एक छोटा तरीका क्या हो सकता है?" आप चाहें तो इसे छोड़ सकते हैं।',
        ],
    },
}


def _snippet(text: str, limit: int = 140) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    first = re.split(r"(?<=[.!?।])\s", text, maxsplit=1)[0]
    return first if len(first) <= limit else first[: limit - 1].rstrip() + "…"


class LocalProvider:
    name = "local-rules"

    def chat(self, system, messages, *, task, hints=None, temperature=0.6, max_tokens=700, json_mode=False):
        hints = hints or {}
        if task != "companion":
            # Structured tasks pass a precomputed, rule-based answer.
            return hints.get("fallback", "{}")
        mode = hints.get("mode", AIMode.LISTEN)
        lang = hints.get("language", "en")
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        options = _RESPONSES.get(mode, _RESPONSES[AIMode.LISTEN])
        options = options.get(lang) or options["en"]
        idx = int(hashlib.sha256(last_user.encode()).hexdigest(), 16) % len(options)
        reply = options[idx].format(snippet=_snippet(last_user))
        name = hints.get("preferred_name")
        if name and len(messages) <= 1:
            reply = (f"नमस्ते {name}। " if lang == "hi" else f"Hi {name}. ") + reply
        return reply

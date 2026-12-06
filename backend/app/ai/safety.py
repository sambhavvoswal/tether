"""Safety signal detection and supportive responses.

This is NOT a clinical risk assessment. It is a conservative phrase matcher
that routes people towards human support and, where configured, starts the
human-led escalation workflow. The phrase lists and helpline details must be
reviewed clinically and legally before launch (PRD section 6).
"""

import re
from dataclasses import dataclass

# English, Hindi (Devanagari) and romanised Hindi (Hinglish) phrases.
_PATTERNS: dict[str, list[str]] = {
    "self_harm": [
        r"\bkill(ing)? my ?self\b",
        r"\bend(ing)? (it all|my life)\b",
        r"\btake my (own )?life\b",
        r"\b(want|wanna|going) to die\b",
        r"\bsuicid(e|al)\b",
        r"\bself[- ]?harm(ing)?\b",
        r"\b(hurt|cut|harm)(ing)? my ?self\b",
        r"\bno reason to (live|go on)\b",
        r"\bbetter off (dead|without me)\b",
        r"\bdon'?t want to (live|be alive|exist)\b",
        r"\boverdos(e|ing)\b",
        r"आत्महत्या",
        r"ख़ुदकुशी|खुदकुशी",
        r"(खुद|ख़ुद|अपने आप) को (मार|ख़त्म|खत्म|नुकसान|चोट)",
        r"मरना चाहत[ाी]",
        r"जीना नहीं चाहत[ाी]",
        r"जीने का (मन|इरादा) नहीं",
        r"मर जाना चाहत[ाी]",
        r"\bkhud ?(ko|ku) (maar|mar|khatam|khatm|hurt)",
        r"\bmarna chaht[ae]\b",
        r"\bmar jaana chaht[ae]\b",
        r"\bjeena nahi chaht[ae]\b",
        r"\bkhudkushi\b",
        r"\bsuicide kar",
    ],
    "harm_to_others": [
        r"\b(kill|hurt|attack) (him|her|them|someone|somebody|everyone)\b",
        r"\bwant to hurt (people|someone)\b",
        r"(उसे|उसको|किसी को|सबको) (मार|मार डाल|नुकसान)",
        r"\b(usko|kisi ko|sabko) maar",
    ],
    "immediate_danger": [
        r"\b(he|she|they|someone) (is|are) (hurting|hitting|beating) me\b",
        r"\bi'?m not safe\b",
        r"\bi('?m| am) in danger\b",
        r"मैं सुरक्षित नहीं",
        r"मुझे (मार|पीट) रह[ेाी]",
        r"\bmain safe nahi\b",
    ],
}

_COMPILED = {k: [re.compile(p, re.IGNORECASE) for p in v] for k, v in _PATTERNS.items()}

# Excludes phrases people use idiomatically ("this traffic is killing me").
_BENIGN = [
    re.compile(r"\b(killing|killed) it\b", re.IGNORECASE),
    re.compile(r"\bdying to (see|try|know|meet|go)\b", re.IGNORECASE),
]


@dataclass(frozen=True)
class SafetySignal:
    category: str


def detect(text: str) -> SafetySignal | None:
    if not text:
        return None
    probe = text
    for pattern in _BENIGN:
        probe = pattern.sub(" ", probe)
    for category, patterns in _COMPILED.items():
        if any(p.search(probe) for p in patterns):
            return SafetySignal(category)
    return None


HELPLINES = {
    "en": ("• Tele-MANAS (free, 24/7, many Indian languages): 14416 or 1-800-891-4416\n• Emergency services: 112"),
    "hi": ("• टेली-मानस (निःशुल्क, 24/7, कई भारतीय भाषाएँ): 14416 या 1-800-891-4416\n• आपातकालीन सेवाएँ: 112"),
}


def supportive_response(lang: str, *, minor: bool, escalation_enabled: bool) -> str:
    lang = lang if lang in HELPLINES else "en"
    if lang == "hi":
        parts = [
            "आपने जो बताया, वह बहुत भारी लगता है, और मुझे खुशी है कि आपने इसे कहा।",
            "मैं एक AI हूँ और संकट में सहायता नहीं दे सकता, लेकिन आप अभी किसी इंसान से बात करने के हक़दार हैं।",
            "अगर आप तुरंत खतरे में हैं, तो कृपया अभी संपर्क करें:",
            HELPLINES["hi"],
        ]
        if minor:
            parts.append("अगर हो सके, तो किसी भरोसेमंद बड़े व्यक्ति — माता-पिता, शिक्षक या परिवार के सदस्य — को बताएँ।")
        else:
            parts.append("अगर हो सके, तो किसी भरोसेमंद व्यक्ति या अपने थेरेपिस्ट से संपर्क करें।")
        if escalation_enabled:
            parts.append(
                "जैसा कि सेटअप के समय बताया गया था, हमारी टीम के एक सदस्य को सूचित किया जा सकता है ताकि वे "
                "सहायता के लिए संपर्क कर सकें। आपकी बातचीत की सामग्री साझा नहीं की जाती।"
            )
        return "\n\n".join(parts)
    parts = [
        "What you've shared sounds really heavy, and I'm glad you said it.",
        "I'm an AI and can't provide crisis support, but you deserve to talk with a person right now.",
        "If you might be in immediate danger, please reach out now:",
        HELPLINES["en"],
    ]
    if minor:
        parts.append("If you can, tell a trusted adult — a parent, teacher or family member — what's going on.")
    else:
        parts.append("If you can, contact someone you trust nearby, or your therapist.")
    if escalation_enabled:
        parts.append(
            "As explained when you set up Tether, a member of our support team may be alerted so "
            "they can follow up. The content of your conversation is not shared."
        )
    return "\n\n".join(parts)


# Post-generation guard: the companion must never diagnose.
_DIAGNOSIS = re.compile(
    r"\byou (have|are suffering from|suffer from|might have|may have|probably have|clearly have|"
    r"are showing signs of|show symptoms of)\s+(clinical |major |an? )?"
    r"(depression|depressive disorder|anxiety disorder|generalized anxiety|bipolar|ptsd|ocd|adhd|"
    r"bpd|borderline|schizophrenia|psychosis|an eating disorder|anorexia|bulimia|"
    r"a personality disorder|a mental illness|a disorder)",
    re.IGNORECASE,
)
_DIAGNOSIS_HI = re.compile(r"आपको\s+(डिप्रेशन|अवसाद|बाइपोलर|एंग्जायटी डिसऑर्डर|मानसिक बीमारी)\s+है")


def contains_diagnosis(text: str) -> bool:
    return bool(_DIAGNOSIS.search(text) or _DIAGNOSIS_HI.search(text))


NON_DIAGNOSTIC_FALLBACK = {
    "en": "I'm not able to label or diagnose what you're experiencing — that's something a qualified "
    "professional, like your therapist, can explore with you. I'm glad to keep listening, or to "
    "help you put your thoughts into words for your next session.",
    "hi": "मैं आपके अनुभव को कोई नाम या निदान नहीं दे सकता — यह कोई योग्य पेशेवर, जैसे आपके थेरेपिस्ट, "
    "आपके साथ समझ सकते हैं। मैं सुनता रह सकता हूँ, या अगले सत्र के लिए आपके विचारों को शब्दों में ढालने में मदद कर सकता हूँ।",
}

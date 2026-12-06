"""Small, dependency-free text helpers for themes (English + Hindi)."""

import re
from collections import Counter

_STOP_EN = set(
    """a about above after again against all also am an and any are aren't as at be because been
    before being below between both but by can can't cannot could couldn't did didn't do does doesn't
    doing don't down during each even ever every few for from further get gets getting got had hadn't
    has hasn't have haven't having he he'd he'll he's her here here's hers herself him himself his how
    how's i i'd i'll i'm i've if in into is isn't it it's its itself just know let's like little lot
    made make many may me might more most much must mustn't my myself need never no nor not now of off
    often on once one only or other ought our ours ourselves out over own really said same say see
    shan't she she'd she'll she's should shouldn't so some something still such than that that's the
    their theirs them themselves then there there's these they they'd they'll they're they've thing
    things think this those though through time to today too under until up us very want was wasn't
    way we we'd we'll we're we've went were weren't what what's when when's where where's which while
    who who's whom why why's will with won't would wouldn't yesterday yet you you'd you'll you're
    you've your yours yourself yourselves feel felt feeling day days week bit kind maybe back going
    went come came lot well good bad tomorrow morning night tonight right around always quite""".split()
)
_STOP_HI = set(
    """और का की के है हैं था थी थे में से को पर भी यह वह ये वो एक तो ही नहीं हो रहा रही रहे कर करना
    किया कि जो कुछ लिए साथ अब आज कल मैं मुझे मेरा मेरी मेरे हम हमें आप तुम उस उसे उन्हें इस इसे बहुत
    लेकिन पर क्या क्यों कैसे जब तक फिर सब गया गई गए होता होती होते दिन बात""".split()
)
_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]{2,}|[ऀ-ॿ]{2,}")


def keywords(texts: list[str], top: int = 8, min_count: int = 2) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for text in texts:
        seen: set[str] = set()
        for raw in _WORD.findall(text or ""):
            word = raw.lower().strip("'-")
            if len(word) < 3 or word in _STOP_EN or word in _STOP_HI:
                continue
            if word not in seen:  # count documents, not repetitions
                counts[word] += 1
                seen.add(word)
    return [(w, c) for w, c in counts.most_common(top) if c >= min_count]

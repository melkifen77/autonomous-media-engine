"""Product candidate extraction from noisy raw text.

Lightweight, deterministic heuristics to separate plausible product names
from article headlines, questions, discussion snippets, and other noise.

Public API
----------
has_noise_patterns(text)       -> bool     # True = reject (used by external callers)
is_product_candidate(text)     -> bool     # True = valid canonical product name
extract_product_entity(text)   -> str|None # Main entry-point for the normalizer
"""

from __future__ import annotations

import re

# ------------------------------------------------------------------ #
# Noise-pattern regexes                                               #
# ------------------------------------------------------------------ #

# Question/discussion prefixes that appear at the START of the text.
# Used to skip the "direct canonicalization" path inside extract_product_entity.
_QUESTION_PREFIX_RE = re.compile(
    r"^("
    r"what (is|are|was|the|s the|s a|are the)"
    r"|where (to|can|do|is|are)"
    r"|how (do|does|can|to|much|many|is|are)"
    r"|should (i|we|you)"
    r"|does anyone"
    r"|any reco"
    r"|looking for"
    r"|can (anyone|you|i|we)"
    r"|is there"
    r"|best way"
    r"|which (is|are|one)"
    r"|people[, ]"
    r"|thoughts on"
    r"|anyone (know|have|use|tried)"
    r"|help (me|us|finding)"
    r"|need (a|an|some|help|advice)"
    r"|do you (know|have|recommend)"
    r")",
    re.IGNORECASE,
)

# Sentence-internal patterns that identify non-product prose.
_SENTENCE_PATTERNS = re.compile(
    r"( wants to | how to | is a | are a | in \d+ minutes"
    r"| in \d+ seconds| discontinues | announces | launches "
    r"| according to | reported | says | said "
    r"| years ago| could be | will be | has been "
    r"| stays flat| made in | not made in )",
    re.IGNORECASE,
)

_TIME_DIGIT_PATTERN = re.compile(
    r"\d+\s*(minutes|seconds|hours|days|weeks|months|years)",
    re.IGNORECASE,
)

# ------------------------------------------------------------------ #
# Token sets                                                          #
# ------------------------------------------------------------------ #

STOPWORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been",
    "this", "that", "these", "those", "it", "its",
    "of", "for", "on", "at", "by", "with", "from",
    "or", "and", "but", "so", "to", "in", "into", "up", "out",
    "do", "does", "did", "has", "have", "had",
    "will", "would", "can", "could", "should",
    "if", "when", "where", "who", "why", "how", "what",
    "i", "me", "my", "we", "our", "you", "your",
})

# Hard-reject tokens: true discussion/meta signals.
# Kept focused so common words like "people" don't block product extraction
# from sentences that happen to start with them.
_HARD_REJECT_TOKENS = frozenset({
    "bifl", "buyitforlife", "buy-it-for-life",
    "reccos", "recommendations", "recommendation",
    "discussion", "thoughts", "favourite", "favorites",
    "megathread", "roundup", "compilation",
    "anyone", "someone",  # recommendation-request markers
})

# Full set kept for backward compatibility with external callers
# (e.g. tiktok_video_collector uses has_noise_patterns).
DISCUSSION_TOKENS = frozenset({
    "bifl", "buyitforlife", "buy-it-for-life",
    "reccos", "recommendations", "recommendation",
    "discussion", "thoughts", "favourite", "favorites",
    "people", "everyone", "community", "subreddit",
    "megathread", "weekly", "monthly",
    "list", "roundup", "compilation",
    "anyone", "someone", "everybody",
    "canada", "usa", "america",
})

# Product keyword anchors used for noun-phrase extraction
PRODUCT_SIGNAL_WORDS = frozenset({
    # Original set
    "blender", "lamp", "charger", "organizer", "roller", "kit", "tool",
    "mat", "pad", "bag", "holder", "sprayer", "brush", "device", "gadget",
    "mount", "stand", "case", "bottle", "box", "strip", "cleaner",
    "diffuser", "tripod", "light", "earbuds", "speaker", "massager",
    "launcher", "cutter", "peeler", "sharpener", "steamer", "warmer",
    "cooler", "humidifier", "dehumidifier", "purifier", "dispenser",
    "sealer", "grinder", "mixer", "fryer", "maker", "opener", "shaker",
    "tumbler", "mug", "tray", "rack", "hook", "plug", "adapter",
    "projector", "scanner", "printer", "camera", "drone", "watch",
    "tracker", "scale", "thermometer", "timer",
    # Added product nouns
    "mattress", "headphones", "heater", "knife", "knives",
    "vacuum", "wiper", "wipers", "pillow", "backpack",
    "wallet", "helmet", "sunglasses", "shorts",
    "mirror", "towel-rack", "tongs", "strainer",
    "kettle", "iron", "fan", "poster",
})

# Commodity tokens — reject canonical names that are boring catalog consumables
COMMODITY_TOKENS = frozenset({
    "filter", "filters",
    "gloves", "glove",
    "bedsheet", "bedsheets", "sheets", "sheet",
    "replacement", "refill", "refills",
    "pack", "merv", "hvac",
    "towels", "towel",
    "wipes", "tissues", "tissue",
    "batteries", "battery",
    "bulbs", "bulb",
    "cables", "cable",
    "cords", "cord",
    "trash", "garbage",
    "liners", "liner",
    "detergent", "soap",
})

# TikTok hashtags that leak through as product names
_KNOWN_HASHTAGS = frozenset({
    "tiktokmademebuyit", "amazonfind", "amazonfinds",
    "beautyhack", "kitchenhack", "homehack", "lifehack",
    "cleaningtiktok", "gadgettiktok", "techtiktok",
    "viralgadget", "viralproduct", "mustbuy", "musthave",
    "productreview", "gadgetreview", "unboxing",
    "shopnow", "shoptiktok", "tiktokshop",
})

# Suffixes that identify concatenated-hashtag single words
_HASHTAG_SUFFIXES = ("hack", "tiktok", "find", "finds", "review", "hacks")

# Brand-locked product tokens — can't dropship/affiliate these effectively
_BRAND_PRODUCT_TOKENS = frozenset({
    "earpods", "airpods", "ipad", "iphone", "macbook", "imac",
    "kindle", "alexa", "firestick", "fire-stick",
    "echo", "blink", "ring",
    "galaxy", "pixel",
    "playstation", "xbox", "nintendo", "switch",
    "roku", "chromecast",
    # Camera/resolution specs that indicate brand product fragments
    "12mp", "48mp", "108mp", "4k", "8k",
})

# Subscription / service terms — not physical products
_SERVICE_TOKENS = frozenset({
    "plan", "monthly", "renewal", "auto-renewal",
    "subscription", "membership", "warranty", "insurance",
    "download", "software", "app", "streaming",
})

MAX_WORD_COUNT = 8
MIN_WORD_COUNT = 2  # single words are too vague to be actionable
STOPWORD_DENSITY_THRESHOLD = 0.50


# ------------------------------------------------------------------ #
# Internal noise helpers                                              #
# ------------------------------------------------------------------ #

def _is_hard_noise(text: str) -> bool:
    """Return True only for text that is definitely non-extractable.

    Stricter subset of has_noise_patterns() — used internally by
    extract_product_entity() so that question-prefixed sentences like
    "Where to buy X" are NOT hard-rejected (the anchor scan can still
    extract X from them).
    """
    stripped = text.strip()

    if stripped.endswith("?"):
        return True

    if _SENTENCE_PATTERNS.search(stripped):
        return True

    if _TIME_DIGIT_PATTERN.search(stripped):
        return True

    lower_tokens = [t.lower().strip(".,!;:'\"?") for t in stripped.split()]
    if any(t in _HARD_REJECT_TOKENS for t in lower_tokens):
        return True

    return False


# ------------------------------------------------------------------ #
# Public detection functions                                          #
# ------------------------------------------------------------------ #

def has_noise_patterns(text: str) -> bool:
    """Return True if *text* looks like a sentence, question, or discussion post.

    Designed to run on RAW (un-canonicalized) text.  External callers
    (e.g. tiktok_video_collector) use this as a broad pre-filter.
    extract_product_entity() uses the narrower _is_hard_noise() instead.
    """
    if not text:
        return True

    stripped = text.strip()

    if stripped.endswith("?"):
        return True

    if _QUESTION_PREFIX_RE.match(stripped):
        return True

    if _SENTENCE_PATTERNS.search(stripped):
        return True

    if _TIME_DIGIT_PATTERN.search(stripped):
        return True

    tokens = stripped.split()
    n_tokens = len(tokens)
    lower_tokens = [t.lower().strip(".,!;:'\"") for t in tokens]

    if any(t in DISCUSSION_TOKENS for t in lower_tokens):
        return True

    stopword_count = sum(1 for t in lower_tokens if t in STOPWORDS)
    if n_tokens > 1 and stopword_count / n_tokens > STOPWORD_DENSITY_THRESHOLD:
        return True

    return False


def is_product_candidate(text: str) -> bool:
    """Return True if *text* (already canonical) is a plausible product name.

    Call this on the CANONICAL form (after canonicalize()) so word-count
    and commodity checks operate on cleaned tokens.
    """
    if not text:
        return False

    stripped = text.strip()
    if not stripped:
        return False

    tokens = stripped.split()
    n_tokens = len(tokens)

    if n_tokens < MIN_WORD_COUNT or n_tokens > MAX_WORD_COUNT:
        return False

    lower_tokens = [t.lower().strip(".,!;:'\"") for t in tokens]
    joined = "".join(lower_tokens)

    if any(t in COMMODITY_TOKENS for t in lower_tokens):
        return False

    # Reject TikTok hashtags that leaked through as product names
    if n_tokens == 1 and (
        joined in _KNOWN_HASHTAGS
        or any(joined.endswith(s) for s in _HASHTAG_SUFFIXES)
    ):
        return False

    # Reject brand-locked products (can't dropship/affiliate)
    if any(t in _BRAND_PRODUCT_TOKENS for t in lower_tokens):
        return False

    # Reject subscriptions, services, and non-physical products
    if any(t in _SERVICE_TOKENS for t in lower_tokens):
        return False

    # Reject names starting with a dash (mangled extraction artifacts)
    if stripped.startswith("-"):
        return False

    # Reject vague 2-word names where neither word is a product signal
    if n_tokens == 2:
        product_anchor = any(t in PRODUCT_SIGNAL_WORDS for t in lower_tokens)
        if not product_anchor:
            return False

    return True


def extract_product_entity(text: str) -> str | None:
    """Extract a short canonical product-entity phrase from raw text.

    Returns a 1-4 token canonical product phrase, or None if no valid
    product entity can be extracted.

    Algorithm:
    1. Hard-reject text that is definitively non-extractable (ends with "?",
       sentence-internal prose patterns, time-digit patterns, hard discussion
       tokens like "bifl"/"favourite"/"recommendations").
    2. Short text without a question prefix → try direct canonicalization.
    3. Anchor-based extraction: scan for a PRODUCT_SIGNAL_WORDS token and
       build a window of [i-2 : i+2] (up to 4 tokens, capturing 2 modifiers
       before the anchor).
    4. Validate every candidate with is_product_candidate().

    Note: question-prefixed sentences ("Where to buy X", "What is the best X")
    are NOT hard-rejected — the anchor scan extracts the product noun from them.
    """
    from app.entity_resolution.canonicalizer import canonicalize  # noqa: PLC0415

    if not text or _is_hard_noise(text):
        return None

    stripped = text.strip()
    tokens = stripped.split()

    # Short, non-question-prefixed text → direct canonicalization
    if len(tokens) <= 6 and not _QUESTION_PREFIX_RE.match(stripped):
        canon = canonicalize(stripped)
        if canon and is_product_candidate(canon):
            return canon

    # Anchor-based extraction: always runs for long / noisy / question-prefixed text.
    # Strip "?" from tokens so "blender?" still matches the keyword set.
    lower = [t.lower().strip(".,!;:'\"?") for t in tokens]
    for i, tok in enumerate(lower):
        if tok in PRODUCT_SIGNAL_WORDS:
            start = max(0, i - 2)           # capture up to 2 modifiers before anchor
            end = min(len(tokens), i + 2)   # capture 1 modifier after anchor
            phrase = " ".join(tokens[start:end])
            canon = canonicalize(phrase)
            if canon and is_product_candidate(canon):
                return canon

    return None


# ------------------------------------------------------------------ #
# Inline self-tests (not part of the production pipeline)            #
# ------------------------------------------------------------------ #

_TESTS: list[tuple[str, bool]] = [
    # valid product entities — direct path (>= 2 tokens)
    ("ice roller",                                              True),
    ("sunset lamp",                                            True),
    ("heated lunch box",                                       True),
    ("magnetic phone tripod",                                  True),
    ("scalp massager viral",                                   True),
    ("dog ball launcher automatic",                            True),
    ("portable blender",                                       True),
    # question-prefixed — multi-word anchor extractions succeed
    ("Where to buy good silicone windshield wipers",           True),   # noqa: E501
    # single-word anchor extraction now rejected (MIN_WORD_COUNT = 2)
    ("What is the best mattress for heavy people",             False),
    ("People what is the best mattress for heavy people",      False),
    # hard-reject: discussion / meta tokens
    ("Buyitforlife from Canada favourite things",              False),
    ("A list of BIFL not made in the USA",                     False),
    ("any recommendations for a good blender?",                False),
    ("Does anyone know a good vacuum for pet hair",            False),
    ("Thoughts on the best kitchen gadgets",                   False),
    # hard-reject: commodity / spam
    ("BNX TruFilter 20x20x1 Air Filter MERV 11 6-Pack",       False),
    ("disposable gloves 100 count",                            False),
    # hard-reject: time-pattern noise
    ("create a web3 app in 4 minutes",                         False),
    # hard-reject: hashtag leak-through
    ("tiktokmademebuyit",                                      False),
    ("amazonfind",                                             False),
    ("beautyhack",                                             False),
    # hard-reject: brand-locked
    ("earpods headphones",                                     False),
    # hard-reject: subscription/service
    ("blink plus plan monthly auto-renewal",                   False),
]


def run_self_tests() -> None:
    """Run the inline test suite and print a summary."""
    passed = 0
    failed = 0
    for text, expected_truthy in _TESTS:
        result = extract_product_entity(text)
        ok = bool(result) == expected_truthy
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
        print(f"  [{status}] {text!r}")
        if not ok:
            print(f"         got {result!r}, expected {'truthy' if expected_truthy else 'None'}")
    print(f"\n{passed}/{passed + failed} tests passed")
    if failed:
        raise AssertionError(f"{failed} self-test(s) failed")


if __name__ == "__main__":
    run_self_tests()

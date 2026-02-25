"""
classifier.py  — Multi-tier Cyber Incident Classifier
=======================================================
Tier 1: HuggingFace zero-shot classification
         (facebook/bart-large-mnli or cross-encoder/nli-MiniLM2-L6-H4)
Tier 2: TF-IDF weighted keyword scoring (hand-coded lexicon)
Tier 3: Fallback → 'General Security'

Zero-shot is the most accurate but slow on first run (model download ~300 MB).
Once cached it is fast. Tier 2 is instant and used as fallback when the model
is unavailable or confidence is < 0.4.
"""

from __future__ import annotations

# ── Try importing transformers (optional dependency) ──────────────────────────
_ZERO_SHOT_AVAILABLE = False
_zero_shot_pipe = None

try:
    from transformers import pipeline as hf_pipeline
    _ZERO_SHOT_AVAILABLE = True
except ImportError:
    pass

# ── Cyber Threat Category Taxonomy ───────────────────────────────────────────
CATEGORIES: list[str] = [
    "Ransomware",
    "Phishing",
    "Data Breach",
    "Malware",
    "DDoS Attack",
    "Cyber Espionage",
    "Financial Fraud",
    "Identity Theft",
    "Vulnerability Exploit",
    "Social Engineering",
    "Insider Threat",
    "Supply Chain Attack",
    "Critical Infrastructure Attack",
    "General Cybersecurity",
]

# ── Keyword Lexicon for Tier-2 fallback ──────────────────────────────────────
KEYWORD_LEXICON: dict[str, list[str]] = {
    "Ransomware": [
        "ransomware", "ransom", "encrypt", "lockbit", "blackcat", "conti",
        "revil", "darkside", "wannacry", "ryuk", "payment demand", "decryption key",
    ],
    "Phishing": [
        "phishing", "spear phishing", "vishing", "smishing", "credential harvest",
        "fake email", "email scam", "deceptive link", "spoofing", "bait email",
    ],
    "Data Breach": [
        "data breach", "data leak", "exposed data", "leaked records", "database dump",
        "sensitive data", "user data stolen", "customer data", "pii leak",
        "personal information exposed",
    ],
    "Malware": [
        "malware", "trojan", "spyware", "adware", "worm", "rootkit", "botnet",
        "keylogger", "rat ", "remote access trojan", "backdoor", "dropper",
        "loader", "infostealer",
    ],
    "DDoS Attack": [
        "ddos", "distributed denial", "denial of service", "dos attack",
        "flood attack", "traffic overload", "bandwidth exhaustion",
    ],
    "Cyber Espionage": [
        "espionage", "nation state", "apt", "advanced persistent threat",
        "govt hacking", "intelligence steal", "state-sponsored", "spy",
        "surveillance", "covert operation",
    ],
    "Financial Fraud": [
        "financial fraud", "banking fraud", "upi fraud", "credit card fraud",
        "online banking", "cyber fraud", "investment scam", "cryptocurrency theft",
        "atm skimming", "digital payment fraud",
    ],
    "Identity Theft": [
        "identity theft", "aadhaar", "pan card fraud", "impersonation",
        "account takeover", "stolen identity", "fake account", "id fraud",
    ],
    "Vulnerability Exploit": [
        "vulnerability", "cve-", "zero-day", "patch", "exploit", "security flaw",
        "buffer overflow", "injection", "rce", "remote code execution",
        "privilege escalation", "unpatched",
    ],
    "Social Engineering": [
        "social engineering", "pretexting", "baiting", "quid pro quo",
        "tailgating", "manipulation", "vishing", "impersonation call",
    ],
    "Insider Threat": [
        "insider threat", "employee data theft", "disgruntled employee",
        "internal breach", "privileged user", "data exfiltration by employee",
    ],
    "Supply Chain Attack": [
        "supply chain", "third party vendor", "software supply", "dependency attack",
        "build pipeline", "solarwinds", "npm package", "pypi package",
    ],
    "Critical Infrastructure Attack": [
        "power grid", "water supply", "critical infrastructure", "scada",
        "ics attack", "hospital hack", "railway hack", "oil pipeline",
        "nuclear", "election system",
    ],
}


class NewsClassifier:
    """
    Multi-tier classifier.
    Usage:
        clf = NewsClassifier()
        category = clf.predict("Hackers stole data of 10 million users")
    """

    def __init__(self):
        self._pipe = self._load_zero_shot()

    def _load_zero_shot(self):
        if not _ZERO_SHOT_AVAILABLE:
            print("⚠️  transformers not installed — using keyword fallback only.")
            return None
        try:
            print("🔄 Loading zero-shot classifier (first run may take a moment)...")
            # Use a lightweight model: cross-encoder for speed vs accuracy tradeoff
            pipe = hf_pipeline(
                "zero-shot-classification",
                model="cross-encoder/nli-MiniLM2-L6-H4",
                device=-1,       # CPU
            )
            print("✅ Zero-shot classifier loaded.")
            return pipe
        except Exception as e:
            print(f"⚠️  Zero-shot model load failed ({e}) — using keyword fallback.")
            return None

    def _keyword_score(self, text: str) -> str:
        """Score text against lexicon and return best-matching category."""
        t = text.lower()
        scores: dict[str, int] = {cat: 0 for cat in KEYWORD_LEXICON}
        for cat, keywords in KEYWORD_LEXICON.items():
            for kw in keywords:
                if kw in t:
                    scores[cat] += 1
        best_cat = max(scores, key=lambda c: scores[c])
        if scores[best_cat] > 0:
            return best_cat
        return "General Cybersecurity"

    def predict(self, text: str) -> str:
        """Classify text. Tries zero-shot first, falls back to keyword."""
        if not text or not text.strip():
            return "General Cybersecurity"

        # Tier 1: Zero-shot classification
        if self._pipe is not None:
            try:
                # Truncate to 512 tokens for speed
                result = self._pipe(
                    text[:600],
                    candidate_labels=CATEGORIES,
                    multi_label=False,
                )
                top_label: str = result["labels"][0]
                top_score: float = result["scores"][0]
                # If zero-shot is confident (>40%), use it; else fall back
                if top_score >= 0.40:
                    return top_label
            except Exception as e:
                print(f"Zero-shot predict error: {e}")

        # Tier 2: Keyword lexicon
        return self._keyword_score(text)

    def predict_batch(self, texts: list[str]) -> list[str]:
        """Classify multiple texts. Keyword-only for speed during bulk ops."""
        return [self._keyword_score(t) for t in texts]

    def get_category_confidence(self, text: str) -> dict:
        """Return all category scores (for debugging)."""
        t = text.lower()
        scores: dict[str, int] = {}
        for cat, keywords in KEYWORD_LEXICON.items():
            scores[cat] = sum(1 for kw in keywords if kw in t)
        return dict(sorted(scores.items(), key=lambda x: x[1], reverse=True))

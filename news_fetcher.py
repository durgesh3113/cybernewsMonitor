"""
news_fetcher.py
================
Fetches cyber-security news from NewsAPI.org using targeted queries,
applies a strict cyber-relevance filter BEFORE storing to MongoDB,
then classifies and upserts.
"""
import requests
import os
from dotenv import load_dotenv
from database import Database
from classifier import NewsClassifier
from datetime import datetime

load_dotenv()

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
db = Database()
classifier = NewsClassifier()

# ── Strict cyber filter ──────────────────────────────────────────────────────
MUST_HAVE_TERMS = [
    "ransomware", "phishing", "malware", "data breach", "cyberattack",
    "cyber attack", "hacking", "hacked", "cybercrime", "cyber crime",
    "ddos", "exploit", "vulnerability", "cve-", "zero-day", "botnet",
    "spyware", "trojan", "identity theft", "data leak", "security breach",
    "online fraud", "banking fraud", "cyber fraud", "cyber espionage",
    "infosec", "cybersecurity incident", "network intrusion", "credential",
    "penetration test", "social engineering", "aadhaar leak", "upi fraud",
    "atm fraud", "sim swap", "account takeover", "dark web", "threat actor",
    "nation state attack", "apt group", "malicious", "cyber threat",
    "scam call", "vishing", "smishing",
]

def _is_strictly_cyber(headline: str, description: str) -> bool:
    text = (headline + " " + (description or "")).lower()
    return any(term in text for term in MUST_HAVE_TERMS)


def fetch_cyber_news():
    print("\n📡 Fetching cybersecurity news from NewsAPI...")
    if not NEWS_API_KEY:
        print("Error: NEWS_API_KEY not found in .env")
        return

    # Highly targeted cybersecurity-only queries
    queries = [
        "ransomware attack",
        "phishing campaign",
        "data breach 2025",
        "malware threat",
        "cyber attack India",
        "cybercrime India",
        "zero day vulnerability",
        "hacker group breach",
        "identity theft online fraud",
        "ddos attack",
        "upi fraud india",
        "online banking fraud",
        "cyber espionage",
        "dark web data",
        "network security breach",
    ]

    all_articles = []
    seen_urls: set = set()

    for query in queries:
        url = (
            f"https://newsapi.org/v2/everything"
            f"?q={requests.utils.quote(query)}"
            f"&language=en&sortBy=publishedAt&pageSize=20"
            f"&apiKey={NEWS_API_KEY}"
        )
        try:
            response = requests.get(url, timeout=10)
            data = response.json()
            if data.get("status") == "ok":
                for art in data.get("articles", []):
                    headline    = (art.get("title") or "").strip()
                    description = (art.get("description") or "").strip()
                    link        = art.get("url", "")

                    # Skip removed/deleted articles
                    if not headline or "[Removed]" in headline or not link:
                        continue
                    # Skip duplicates
                    if link in seen_urls:
                        continue
                    seen_urls.add(link)
                    # ── STRICT CYBER FILTER ──
                    if not _is_strictly_cyber(headline, description):
                        continue

                    category = classifier.predict(headline + " " + description)
                    all_articles.append({
                        "Headline":    headline,
                        "Description": description[:500],
                        "Link":        link,
                        "Date":        art.get("publishedAt", ""),
                        "Source":      art.get("source", {}).get("name", "Unknown"),
                        "Category":    category,
                    })
            else:
                print(f"  API error [{query}]: {data.get('message', '')}")
        except Exception as e:
            print(f"  Exception [{query}]: {e}")

    if all_articles:
        db.insert_incidents(all_articles)
        print(f"✅ Fetched, filtered & classified {len(all_articles)} cyber articles → MongoDB.")
    else:
        print("⚠️  No cyber articles found in this cycle.")

if __name__ == "__main__":
    fetch_cyber_news()

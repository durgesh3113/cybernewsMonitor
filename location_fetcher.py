"""
location_fetcher.py
====================
Fetches cyber-security news for a given location from multiple sources.
When a state name is given (e.g., "Goa", "Haryana"), the search is
EXPANDED to cover all districts, cities, and known sub-regions of that
state so nothing is missed.

Sources used per location:
  1. Google News RSS (one query per location term)
  2. NewsAPI (one query per location term)
  3. Indian national & regional news RSS feeds (filtered by location terms)
  4. Global cybersecurity RSS feeds (filtered by location terms)
"""

import os
import requests
import feedparser
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")

# ──────────────────────────────────────────────────────────────────────────────
# Indian State → all districts / major cities mapping
# ──────────────────────────────────────────────────────────────────────────────
INDIA_STATE_REGIONS: dict[str, list[str]] = {
    "andhra pradesh": [
        "visakhapatnam", "vijayawada", "guntur", "nellore", "kurnool",
        "tirupati", "rajahmundry", "kakinada", "anantapur", "kadapa",
        "eluru", "srikakulam", "vizianagaram", "ongole", "chittoor",
        "east godavari", "west godavari", "krishna", "prakasam"
    ],
    "arunachal pradesh": [
        "itanagar", "naharlagun", "pasighat", "tawang", "ziro",
        "bomdila", "tezu", "namsai", "changlang", "tirap"
    ],
    "assam": [
        "guwahati", "silchar", "dibrugarh", "jorhat", "nagaon",
        "tinsukia", "tezpur", "bongaigaon", "dhubri", "hailakandi",
        "kamrup", "cachar", "sonitpur", "lakhimpur"
    ],
    "bihar": [
        "patna", "gaya", "bhagalpur", "muzaffarpur", "purnia",
        "darbhanga", "araria", "sitamarhi", "samastipur", "begusarai",
        "nalanda", "aurangabad", "saran", "rohtas", "vaishali"
    ],
    "chhattisgarh": [
        "raipur", "bhilai", "bilaspur", "korba", "durg",
        "rajnandgaon", "jagdalpur", "ambikhapur", "raigarh", "mahasamund"
    ],
    "goa": [
        "panaji", "margao", "vasco da gama", "mapusa", "ponda",
        "north goa", "south goa", "calangute", "candolim", "anjuna",
        "verna", "sanquelim", "canacona", "quepem", "sanguem"
    ],
    "gujarat": [
        "ahmedabad", "surat", "vadodara", "rajkot", "bhavnagar",
        "jamnagar", "gandhinagar", "anand", "nadiad", "mehsana",
        "bharuch", "amreli", "junagadh", "morbi", "surendranagar",
        "kutch", "patan", "valsad", "navsari"
    ],
    "haryana": [
        "gurugram", "faridabad", "rohtak", "hisar", "ambala",
        "panipat", "karnal", "sonipat", "yamunanagar", "bhiwani",
        "mahendragarh", "rewari", "jhajjar", "palwal", "mewat",
        "kurukshetra", "kaithal", "sirsa", "fatehabad", "jind"
    ],
    "himachal pradesh": [
        "shimla", "manali", "dharamsala", "solan", "mandi",
        "kullu", "hamirpur", "bilaspur", "kangra", "chamba",
        "una", "sirmaur", "kinnaur"
    ],
    "jharkhand": [
        "ranchi", "jamshedpur", "dhanbad", "bokaro", "hazaribagh",
        "deoghar", "giridih", "phusro", "chaibasa", "dumka"
    ],
    "karnataka": [
        "bengaluru", "bangalore", "mysuru", "hubli", "dharwad",
        "mangaluru", "belagavi", "kalaburagi", "davangere", "bellary",
        "shimoga", "tumkur", "raichur", "bidar", "vijayapura",
        "udupi", "chikmagalur", "chitradurga", "hassan"
    ],
    "kerala": [
        "thiruvananthapuram", "kochi", "kozhikode", "thrissur", "kollam",
        "palakkad", "alappuzha", "kannur", "kasaragod", "kottayam",
        "malappuram", "pathanamthitta", "idukki", "wayanad"
    ],
    "madhya pradesh": [
        "bhopal", "indore", "gwalior", "jabalpur", "ujjain",
        "sagar", "dewas", "satna", "ratlam", "rewa",
        "burhanpur", "khargone", "singrauli", "morena", "chhindwara"
    ],
    "maharashtra": [
        "mumbai", "pune", "nagpur", "nashik", "aurangabad",
        "solapur", "amravati", "kolhapur", "thane", "navi mumbai",
        "pimpri", "akola", "latur", "nanded", "jalgaon",
        "dhule", "ahmednagar", "chandrapur", "ratnagiri", "sangli"
    ],
    "manipur": [
        "imphal", "bishnupur", "thoubal", "churachandpur", "senapati",
        "ukhrul", "tamenglong", "jiribam"
    ],
    "meghalaya": [
        "shillong", "tura", "jowai", "nongstoin", "baghmara",
        "east khasi hills", "west khasi hills"
    ],
    "mizoram": ["aizawl", "lunglei", "champhai", "serchhip", "kolasib"],
    "nagaland": ["kohima", "dimapur", "mokokchung", "wokha", "tuensang"],
    "odisha": [
        "bhubaneswar", "cuttack", "rourkela", "berhampur", "sambalpur",
        "puri", "balasore", "bhadrak", "kendrapara", "koraput",
        "dhenkanal", "sundargarh", "ganjam", "khordha"
    ],
    "punjab": [
        "chandigarh", "ludhiana", "amritsar", "jalandhar", "patiala",
        "bathinda", "mohali", "hoshiarpur", "gurdaspur", "moga",
        "pathankot", "fatehgarh sahib", "mansa", "sangrur", "firozpur"
    ],
    "rajasthan": [
        "jaipur", "jodhpur", "udaipur", "kota", "ajmer",
        "bikaner", "alwar", "bharatpur", "sikar", "bhilwara",
        "sri ganganagar", "chittorgarh", "pali", "barmer", "nagaur"
    ],
    "sikkim": ["gangtok", "namchi", "gyalshing", "mangan"],
    "tamil nadu": [
        "chennai", "coimbatore", "madurai", "tiruchirappalli", "salem",
        "tirunelveli", "vellore", "erode", "thoothukkudi", "dindigul",
        "cuddalore", "thanjavur", "ranipet", "krishnagiri", "namakkal"
    ],
    "telangana": [
        "hyderabad", "warangal", "nizamabad", "karimnagar", "khammam",
        "mahbubnagar", "ramagundam", "nalgonda", "adilabad", "medak",
        "rangareddy", "sangareddy", "suryapet"
    ],
    "tripura": ["agartala", "udaipur", "dharmanagar", "kailasahar"],
    "uttar pradesh": [
        "lucknow", "kanpur", "agra", "varanasi", "meerut",
        "allahabad", "prayagraj", "bareilly", "ghaziabad", "noida",
        "aligarh", "moradabad", "saharanpur", "gorakhpur", "mathura",
        "mathura", "jhansi", "firozabad", "rampur", "shahjahanpur",
        "muzaffarnagar", "bulandshahr", "faizabad"
    ],
    "uttarakhand": [
        "dehradun", "haridwar", "rishikesh", "roorkee", "nainital",
        "haldwani", "kashipur", "rudrapur", "mussoorie", "tehri"
    ],
    "west bengal": [
        "kolkata", "howrah", "durgapur", "asansol", "siliguri",
        "bardhaman", "malda", "baharampur", "habra", "kharagpur",
        "jalpaiguri", "cooch behar", "bankura", "hooghly", "nadia"
    ],
    # Union Territories
    "delhi": [
        "new delhi", "south delhi", "north delhi", "east delhi",
        "west delhi", "central delhi", "dwarka", "rohini", "noida",
        "gurugram", "faridabad", "ghaziabad", "shahdara"
    ],
    "jammu and kashmir": [
        "srinagar", "jammu", "anantnag", "baramulla", "kupwara",
        "pulwama", "shopian", "kulgam", "bandipore", "ganderbal",
        "budgam", "udhampur", "rajouri", "poonch", "doda"
    ],
    "ladakh": ["leh", "kargil"],
    "puducherry": ["puducherry", "pondicherry", "karaikal", "mahe", "yanam"],
    "andaman and nicobar": ["port blair", "car nicobar"],
    "chandigarh": ["chandigarh"],
    "dadra and nagar haveli": ["silvassa"],
    "daman and diu": ["daman", "diu"],
    "lakshadweep": ["kavaratti"],
}

# Build a reverse lookup: lowercase name → canonical key for fuzzy match
_ALIAS_MAP: dict[str, str] = {}
for _state, _districts in INDIA_STATE_REGIONS.items():
    _ALIAS_MAP[_state] = _state
    for _d in _districts:
        if _d not in _ALIAS_MAP:
            _ALIAS_MAP[_d] = _state

# Common aliases / short forms
_EXTRA_ALIASES = {
    "ap": "andhra pradesh", "tn": "tamil nadu", "up": "uttar pradesh",
    "mp": "madhya pradesh", "hp": "himachal pradesh",
    "uk": "uttarakhand", "wb": "west bengal", "jk": "jammu and kashmir",
    "bangaluru": "karnataka", "bangalore": "karnataka",
}
_ALIAS_MAP.update(_EXTRA_ALIASES)


def get_search_terms(location: str) -> list[str]:
    """
    Return a list of location terms to search for.
    If `location` matches a known Indian state, expand it to include
    all its districts/cities plus the state name itself.
    Otherwise, just return [location].
    """
    loc_lower = location.strip().lower()

    # Direct state match
    matched_state = _ALIAS_MAP.get(loc_lower)
    if matched_state and matched_state in INDIA_STATE_REGIONS:
        terms = [matched_state] + INDIA_STATE_REGIONS[matched_state]
        return list(dict.fromkeys(terms))  # dedupe, preserve order

    # Fuzzy: check if location is a substring of any known state
    for state_name in INDIA_STATE_REGIONS:
        if loc_lower in state_name or state_name in loc_lower:
            terms = [state_name] + INDIA_STATE_REGIONS[state_name]
            return list(dict.fromkeys(terms))

    # Not a known Indian state — return as-is
    return [location.strip()]


# ──────────────────────────────────────────────────────────────────────────────
# Strict cyber filter — must match at least 1 term to be included
# ──────────────────────────────────────────────────────────────────────────────
MUST_HAVE_TERMS = [
    "ransomware", "phishing", "malware", "data breach", "cyberattack",
    "cyber attack", "hacking", "hacked", "cybercrime", "cyber crime",
    "ddos", "exploit", "vulnerability", "zero-day", "botnet",
    "spyware", "trojan", "identity theft", "data leak", "security breach",
    "online fraud", "banking fraud", "cyber fraud", "cyber espionage",
    "cybersecurity incident", "network intrusion", "credential",
    "social engineering", "upi fraud", "atm fraud", "sim swap",
    "account takeover", "dark web", "threat actor", "cyber threat",
    "vishing", "smishing", "apt ", "cyber security",
]

def _is_cyber_related(text: str) -> bool:
    t = text.lower()
    return any(term in t for term in MUST_HAVE_TERMS)


# ──────────────────────────────────────────────────────────────────────────────
# State-specific local media RSS feeds
# ──────────────────────────────────────────────────────────────────────────────
STATE_LOCAL_MEDIA: dict[str, list[dict]] = {
    "goa": [
        {"name": "O Heraldo Goa",    "url": "https://www.heraldgoa.in/rss/"},
        {"name": "Goa Chronicle",    "url": "https://www.goachronicleindia.com/feed/"},
        {"name": "Navhind Times Goa","url": "https://www.navhindtimes.in/feed/"},
        {"name": "NT News Goa",      "url": "https://www.ntnews.com.au/feed/"},
    ],
    "haryana": [
        {"name": "Tribune Haryana",  "url": "https://www.tribuneindia.com/rss/feed.xml"},
        {"name": "Dainik Bhaskar",   "url": "https://www.bhaskar.com/rss-v1--category-1061.xml"},
        {"name": "Hindustan Haryana","url": "https://www.livehindustan.com/rss/haryana.xml"},
    ],
    "punjab": [
        {"name": "Tribune Punjab",   "url": "https://www.tribuneindia.com/rss/feed.xml"},
        {"name": "Punjab Kesari",    "url": "https://www.punjabkesari.in/rss/home.xml"},
        {"name": "Jagbani Punjab",   "url": "https://www.jagbani.punjabkesari.in/rss-feed.xml"},
    ],
    "delhi": [
        {"name": "Delhi Times",      "url": "https://timesofindia.indiatimes.com/rssfeeds/2647163.cms"},
        {"name": "Delhi NBT",        "url": "https://navbharattimes.indiatimes.com/rss.cms"},
        {"name": "Hindustan Delhi",  "url": "https://www.livehindustan.com/rss/delhi.xml"},
    ],
    "uttar pradesh": [
        {"name": "UP NBT",           "url": "https://navbharattimes.indiatimes.com/state/uttar-pradesh/articleshow/rssfeeds/80820782.cms"},
        {"name": "Amar Ujala UP",    "url": "https://www.amarujala.com/rss/uttar-pradesh-news.xml"},
        {"name": "Jagran UP",        "url": "https://www.jagran.com/rss/news/national.xml"},
        {"name": "Hindustan UP",     "url": "https://www.livehindustan.com/rss/uttar-pradesh.xml"},
    ],
    "maharashtra": [
        {"name": "Maharashtra Times","url": "https://maharashtratimes.com/rssfeedsdefault.cms"},
        {"name": "Lokmat",           "url": "https://www.lokmat.com/feed/"},
        {"name": "Sakal Media",      "url": "https://www.sakaaltimes.com/rss/latest-news.xml"},
        {"name": "MidDay Mumbai",    "url": "https://www.mid-day.com/rss/news.xml"},
    ],
    "gujarat": [
        {"name": "Divya Bhaskar",    "url": "https://www.divyabhaskar.co.in/rss-feed/1.xml"},
        {"name": "Gujarat Samachar", "url": "https://www.gujaratsamachar.com/rss/rss-latest-news.xml"},
        {"name": "Sandesh Gujarat",  "url": "https://www.sandesh.com/rss/home"},
    ],
    "karnataka": [
        {"name": "Vijay Karnataka",  "url": "https://vijaykarnatakaepaper.com/feed/"},
        {"name": "Deccan Herald",    "url": "https://www.deccanherald.com/rss-feed/all.rss"},
        {"name": "Prajavani",        "url": "https://www.prajavani.net/feed"},
        {"name": "Star of Mysore",   "url": "https://www.starofmysore.com/feed/"},
    ],
    "telangana": [
        {"name": "Telangana Today",  "url": "https://telanganatoday.com/feed"},
        {"name": "The Hans India",   "url": "https://www.thehansindia.com/rss/feeds.xml"},
        {"name": "Sakshi Telugu",    "url": "https://www.sakshi.com/rss/tech"},
    ],
    "andhra pradesh": [
        {"name": "Andhra Jyothy",    "url": "https://www.andhrajyothy.com/feed"},
        {"name": "Eenadu AP",        "url": "https://www.eenadu.net/news/rss.aspx"},
        {"name": "The Hans India AP","url": "https://www.thehansindia.com/rss/feeds.xml"},
    ],
    "tamil nadu": [
        {"name": "The Hindu TN",     "url": "https://www.thehindu.com/news/national/tamil-nadu/?service=rss"},
        {"name": "Dinamalar",        "url": "https://www.dinamalar.com/rss.asp"},
        {"name": "Times of Chennai", "url": "https://timesofindia.indiatimes.com/city/chennai/articlelist/2801820.cms?feedtype=rss"},
    ],
    "kerala": [
        {"name": "Mathrubhumi",      "url": "https://english.mathrubhumi.com/rss"},
        {"name": "Manorama Online",  "url": "https://www.onmanorama.com/news/kerala.html/rss/feeds.rss"},
        {"name": "Kerala Kaumudi",   "url": "https://keralakaumudi.com/en/rss/rss.php"},
    ],
    "west bengal": [
        {"name": "Anandabazar",      "url": "https://www.anandabazar.com/rssfeed"},
        {"name": "Telegraph Kolkata","url": "https://www.telegraphindia.com/rss_feed/state.xml"},
        {"name": "Sanmarg Bengal",   "url": "https://www.sanmarg.in/feed/"},
    ],
    "rajasthan": [
        {"name": "Rajasthan Patrika","url": "https://www.patrika.com/rss/rajasthan-news.xml"},
        {"name": "Dainik Bhaskar RJ","url": "https://www.bhaskar.com/rss-v1--category-1060.xml"},
        {"name": "Rajasthan Today",  "url": "https://rajasthantoday.in/feed/"},
    ],
    "madhya pradesh": [
        {"name": "MP Bhaskar",       "url": "https://www.bhaskar.com/rss-v1--category-1062.xml"},
        {"name": "Nai Dunia MP",     "url": "https://www.naidunia.com/feed"},
        {"name": "MP Tak",           "url": "https://mptak.in/feed/"},
    ],
    "bihar": [
        {"name": "Bihar Hindustan",  "url": "https://www.livehindustan.com/rss/bihar.xml"},
        {"name": "Prabhat Khabar",   "url": "https://www.prabhatkhabar.com/rss/home.xml"},
        {"name": "Bihar Times",      "url": "https://www.bihartimes.in/feed/"},
    ],
    "odisha": [
        {"name": "Sambad Odia",      "url": "https://sambadenglish.com/feed/"},
        {"name": "Dharitri Odisha",  "url": "https://www.dharitri.com/feed"},
        {"name": "Orissa Post",      "url": "https://www.orissapost.com/feed/"},
    ],
    "jharkhand": [
        {"name": "Prabhat Khabar JH","url": "https://www.prabhatkhabar.com/rss/home.xml"},
        {"name": "Jharkhand Times",  "url": "https://www.jharakhandtimes.com/feed/"},
    ],
    "assam": [
        {"name": "Assam Tribune",    "url": "https://www.assamtribune.com/rss/"},
        {"name": "Guwahati Plus",    "url": "https://guwahatiplus.com/feed/"},
    ],
    "himachal pradesh": [
        {"name": "HP Tribune",       "url": "https://www.tribuneindia.com/rss/feed.xml"},
        {"name": "Divya Himachal",   "url": "https://www.divyahimachal.com/feed/"},
    ],
}


# ──────────────────────────────────────────────────────────────────────────────
# National + Global Source lists
# ──────────────────────────────────────────────────────────────────────────────
GLOBAL_CYBER_RSS = [
    {"name": "The Hacker News",    "url": "https://feeds.feedburner.com/TheHackersNews"},
    {"name": "BleepingComputer",   "url": "https://www.bleepingcomputer.com/feed/"},
    {"name": "Krebs on Security",  "url": "https://krebsonsecurity.com/feed/"},
    {"name": "SecurityWeek",       "url": "https://feeds.feedburner.com/securityweek"},
    {"name": "Dark Reading",       "url": "https://www.darkreading.com/rss.xml"},
]

INDIA_NEWS_RSS = [
    {"name": "NDTV Top Stories",     "url": "https://feeds.feedburner.com/ndtvnews-top-stories"},
    {"name": "NDTV Tech",            "url": "https://feeds.feedburner.com/NdtvNewstech"},
    {"name": "Times of India Tech",  "url": "https://timesofindia.indiatimes.com/rssfeeds/66949542.cms"},
    {"name": "Hindustan Times Tech", "url": "https://www.hindustantimes.com/feeds/rss/technology/rssfeed.xml"},
    {"name": "The Hindu Tech",       "url": "https://www.thehindu.com/sci-tech/technology/feeder/default.rss"},
    {"name": "India Today",          "url": "https://www.indiatoday.in/rss/home"},
    {"name": "Economic Times Tech",  "url": "https://economictimes.indiatimes.com/tech/rssfeeds/13357270.cms"},
    {"name": "Zee News India",       "url": "https://zeenews.india.com/rss/india-national-news.xml"},
    {"name": "Business Standard",    "url": "https://www.business-standard.com/rss/technology-108.rss"},
    {"name": "The Print",            "url": "https://theprint.in/feed/"},
    {"name": "The Wire",             "url": "https://thewire.in/rss"},
    {"name": "NewsLaundry",          "url": "https://www.newslaundry.com/feed"},
]


# ──────────────────────────────────────────────────────────────────────────────
# Individual fetchers
# ──────────────────────────────────────────────────────────────────────────────
def _parse_rss_entry(entry, source_name: str) -> dict | None:
    headline    = entry.get("title", "").strip()
    link        = entry.get("link", "").strip()
    description = entry.get("summary", entry.get("description", "")).strip()
    if not headline or not link:
        return None
    published = entry.get("published_parsed") or entry.get("updated_parsed")
    date_str  = datetime(*published[:6]).strftime("%Y-%m-%dT%H:%M:%SZ") if published else \
                datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "Headline": headline,
        "Description": description[:300] if description else "",
        "Link": link,
        "Date": date_str,
        "Source": source_name,
        "Category": None,
    }


def fetch_from_rss(feed_url: str, source_name: str, terms: list[str]) -> list[dict]:
    """Return RSS entries that mention ANY of the location terms AND are cyber-related."""
    try:
        feed = feedparser.parse(feed_url)
        results = []
        for entry in feed.entries[:60]:
            item = _parse_rss_entry(entry, source_name)
            if item is None:
                continue
            combined = (item["Headline"] + " " + item["Description"]).lower()
            if _is_cyber_related(combined) and any(t.lower() in combined for t in terms):
                results.append(item)
        return results
    except Exception as e:
        print(f"  RSS error [{source_name}]: {e}")
        return []


def fetch_google_news_rss(terms: list[str], state_name: str) -> list[dict]:
    """Query Google News RSS for the state + each major term."""
    results = []
    # Build targeted queries: state + cyber terms
    cyber_queries = ["cybercrime", "cyber attack", "data breach", "online fraud", "hacking"]
    # Only query the top 3 terms to avoid too many requests
    top_terms = terms[:3]
    for loc_term in top_terms:
        for cyber_q in cyber_queries:
            q = (loc_term + " " + cyber_q).replace(" ", "+")
            url = "https://news.google.com/rss/search?q=" + q + "&hl=en-IN&gl=IN&ceid=IN:en"
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries[:10]:
                    item = _parse_rss_entry(entry, "Google News")
                    if item:
                        results.append(item)
            except Exception as e:
                print(f"  Google News RSS error [{loc_term} {cyber_q}]: {e}")
    return results


def fetch_newsapi_terms(terms: list[str]) -> list[dict]:
    """Query NewsAPI for location + cyber queries covering state + key districts."""
    if not NEWS_API_KEY:
        return []
    results = []
    cyber_suffixes = ["cybercrime", "cyber attack", "data breach", "online fraud"]
    # Use top 5 location terms to keep API calls reasonable
    top_terms = terms[:5]
    for loc_term in top_terms:
        for suffix in cyber_suffixes:
            q = loc_term + " " + suffix
            url = ("https://newsapi.org/v2/everything"
                   "?q=" + requests.utils.quote(q) +
                   "&language=en&sortBy=publishedAt&pageSize=10&apiKey=" + NEWS_API_KEY)
            try:
                resp = requests.get(url, timeout=8)
                data = resp.json()
                if data.get("status") == "ok":
                    for art in data.get("articles", []):
                        title = art.get("title", "")
                        if title and "[Removed]" not in title:
                            results.append({
                                "Headline": title,
                                "Description": (art.get("description") or "")[:300],
                                "Link": art.get("url", "#"),
                                "Date": art.get("publishedAt", ""),
                                "Source": art.get("source", {}).get("name", "NewsAPI"),
                                "Category": None,
                            })
            except Exception as e:
                print(f"  NewsAPI error [{q}]: {e}")
    return results


# ──────────────────────────────────────────────────────────────────────────────
# Master fetch
# ──────────────────────────────────────────────────────────────────────────────
def fetch_location_news(location: str, classifier=None) -> list[dict]:
    """
    Fetch all cyber news for a location from all sources.
    If the location is an Indian state, automatically expands to all
    districts and cities, AND pulls from that state's local media RSS feeds.
    """
    search_terms = get_search_terms(location)
    is_state_search = len(search_terms) > 1
    state_key = search_terms[0].lower()

    if is_state_search:
        print(f"\n🗺️  State: '{state_key}' — expanding to {len(search_terms)} regions")
    else:
        print(f"\n📍 Location: '{location}'")

    all_articles: list[dict] = []

    # 1. Google News RSS (state + key districts × cyber queries)
    print("  → Google News RSS...")
    all_articles.extend(fetch_google_news_rss(search_terms, state_key))

    # 2. NewsAPI (state + key districts × cyber queries)
    print("  → NewsAPI...")
    all_articles.extend(fetch_newsapi_terms(search_terms))

    # 3. State-specific local media (no location filter needed — already regional)
    local_sources = STATE_LOCAL_MEDIA.get(state_key, [])
    if local_sources:
        print(f"  → {len(local_sources)} local state media RSS feeds...")
        for src in local_sources:
            try:
                feed = feedparser.parse(src["url"])
                for entry in feed.entries[:40]:
                    item = _parse_rss_entry(entry, src["name"])
                    if item and _is_cyber_related(item["Headline"] + " " + item["Description"]):
                        all_articles.append(item)
            except Exception as e:
                print(f"  Local RSS error [{src['name']}]: {e}")

    # 4. National Indian news RSS filtered by ANY of the search terms
    print("  → National Indian news RSS...")
    for src in INDIA_NEWS_RSS:
        all_articles.extend(fetch_from_rss(src["url"], src["name"], search_terms))

    # 5. Global cyber RSS filtered by ANY of the search terms
    print("  → Global cybersecurity RSS...")
    for src in GLOBAL_CYBER_RSS:
        all_articles.extend(fetch_from_rss(src["url"], src["name"], search_terms))

    # De-duplicate by headline (first 80 chars)
    seen: set[str] = set()
    unique: list[dict] = []
    for art in all_articles:
        key = art["Headline"].strip().lower()[:80]
        if key not in seen:
            seen.add(key)
            unique.append(art)

    # Classify — use batch keyword predict for speed, high-accuracy zero-shot for top 15
    if classifier:
        # Fast keyword pass for everything
        texts = [a["Headline"] + " " + a.get("Description", "") for a in unique]
        if hasattr(classifier, "predict_batch"):
            cats = classifier.predict_batch(texts)
            for art, cat in zip(unique, cats):
                art["Category"] = cat
        
        # High-accuracy Zero-Shot for top 15 most recent (or all if < 15)
        top_to_classify = unique[:15]
        for art in top_to_classify:
            try:
                # This will use the Tier 1 Zero-Shot transformer if available
                art["Category"] = classifier.predict(art["Headline"] + " " + art.get("Description", ""))
            except Exception:
                pass # Already has keyword category

    unique.sort(key=lambda x: x.get("Date", ""), reverse=True)
    total_sources = len(local_sources) + len(INDIA_NEWS_RSS) + len(GLOBAL_CYBER_RSS)
    print(f"  ✅ {len(unique)} articles from {total_sources} source feeds for '{state_key}'")
    return unique


def get_state_info(location: str) -> dict:
    """Return metadata about the expanded search for a location."""
    terms = get_search_terms(location)
    state = terms[0] if terms else location
    return {
        "queried_location": location,
        "canonical_state": state.title(),
        "sub_regions_count": len(terms),
        "sub_regions": [t.title() for t in terms],
        "is_state_search": len(terms) > 1,
    }

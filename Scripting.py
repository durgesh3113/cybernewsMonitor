import threading
import time
import os
import copy
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from database import Database
from news_fetcher import fetch_cyber_news
from classifier import NewsClassifier
import location_fetcher
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

load_dotenv()

app = Flask(__name__)
db = Database()
classifier = NewsClassifier()

# ── Shared cyber relevance filter ─────────────────────────────────────────
MUST_HAVE_TERMS = [
    "ransomware", "phishing", "malware", "data breach", "cyberattack",
    "cyber attack", "hacking", "hacked", "cybercrime", "cyber crime",
    "ddos", "exploit", "vulnerability", "zero-day", "botnet",
    "spyware", "trojan", "identity theft", "data leak", "security breach",
    "online fraud", "banking fraud", "cyber fraud", "cyber espionage",
    "cybersecurity incident", "network intrusion", "credential theft",
    "social engineering", "upi fraud", "atm fraud", "sim swap",
    "account takeover", "dark web", "threat actor", "cyber threat",
    "vishing", "smishing", "nation-state attack", "apt ",
]

def _is_cyber(text: str) -> bool:
    t = text.lower()
    return any(term in t for term in MUST_HAVE_TERMS)

def clean_record(record):
    """Return a plain JSON-safe dict from a MongoDB record."""
    r = {k: v for k, v in record.items() if k != '_id'}
    r.setdefault('Headline', '')
    r.setdefault('Description', '')
    r.setdefault('Link', '#')
    r.setdefault('Date', '')
    r.setdefault('Source', 'Unknown')
    r.setdefault('Category', 'General Cybersecurity')
    return r

def tfidf_search(keyword, all_incidents, top_n=5):
    """Return top_n most relevant incidents using TF-IDF cosine similarity."""
    corpus = [
        (r.get('Headline', '') + ' ' + r.get('Description', '') + ' ' + r.get('Category', ''))
        for r in all_incidents
    ]
    vectorizer = TfidfVectorizer(stop_words='english', ngram_range=(1, 2))
    vectors = vectorizer.fit_transform(corpus)
    query_vector = vectorizer.transform([keyword])
    scores = cosine_similarity(query_vector, vectors).flatten()
    top_indices = scores.argsort()[-top_n:][::-1]
    return [all_incidents[i] for i in top_indices if scores[i] > 0] or [all_incidents[scores.argmax()]]

@app.route('/')
def home():
    try:
        all_records = [clean_record(r) for r in db.get_all_incidents()]
        # Only show confirmed cyber-related articles in the feed
        incidents = [
            r for r in all_records
            if _is_cyber(r.get('Headline', '') + ' ' + r.get('Description', ''))
        ]
        incidents.sort(key=lambda x: x.get('Date', ''), reverse=True)
        return render_template('index.html', records=incidents,
                               google_maps_api_key=os.getenv('GOOGLE_MAPS_API_KEY'))
    except Exception as e:
        return f'Error loading data: {e}', 500

@app.route('/predict', methods=['POST'])
def predict():
    try:
        data = request.json
        keyword = (data.get('keyword') or '').strip()
        location = (data.get('location') or '').strip()

        if not keyword:
            return jsonify({'error': 'Keyword is required'}), 400

        # Stage 1: MongoDB regex (exact keyword)
        raw_results = db.search_incidents(keyword)
        results = [clean_record(r) for r in raw_results]

        # Stage 2: TF-IDF fallback if regex finds nothing
        if not results:
            all_raw = db.get_all_incidents()
            if not all_raw:
                return jsonify({'error': 'No incidents in database yet. Run: python news_fetcher.py'}), 404
            all_clean = [clean_record(r) for r in all_raw]
            results = [clean_record(r) for r in tfidf_search(keyword, all_clean)]

        results.sort(key=lambda x: x.get('Date', ''), reverse=True)

        # Build clean response — avoid putting best_match inside itself
        best = copy.deepcopy(results[0])
        related = [copy.deepcopy(r) for r in results[1:5]]  # exclude results[0]

        # Location alert
        if location:
            loc = location.lower()
            haystack = (best.get('Headline', '') + ' ' + best.get('Description', '')).lower()
            if loc in haystack:
                best['Alert'] = f"⚠️ Cyber incident detected near <b>{location}</b>!"
                best['AlertType'] = 'warn'
            else:
                best['Alert'] = f"✅ No direct incident at <b>{location}</b>. Showing closest global match."
                best['AlertType'] = 'safe'
        else:
            best['Alert'] = '📍 Enter a location to check for regional threats.'
            best['AlertType'] = 'info'

        best['RelatedResults'] = related
        return jsonify(best)
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/region_feed', methods=['POST'])
def region_feed():
    try:
        data = request.json
        region = (data.get('region') or '').strip()
        if not region:
            return jsonify({'error': 'Region name is required'}), 400

        print(f"\n🔍 Fetching multi-source location news for: {region}")

        # Get state expansion metadata
        state_info = location_fetcher.get_state_info(region)

        # Live multi-source fetch (auto-expands to all districts if state given)
        live_articles = location_fetcher.fetch_location_news(region, classifier)

        # Merge with MongoDB stored results — cyber-filtered only
        mongo_raw = db.search_incidents(region)
        mongo_articles = [
            clean_record(r) for r in mongo_raw
            if _is_cyber(r.get('Headline', '') + ' ' + r.get('Description', ''))
        ]
        live_links = {a['Link'] for a in live_articles}
        for ma in mongo_articles:
            if ma['Link'] not in live_links:
                live_articles.append(ma)

        # Final strict cyber filter pass on all merged results
        live_articles = [
            a for a in live_articles
            if _is_cyber(a.get('Headline', '') + ' ' + a.get('Description', ''))
        ]

        live_articles.sort(key=lambda x: x.get('Date', ''), reverse=True)
        final = live_articles[:30]

        # Source breakdown
        source_counts: dict = {}
        for art in final:
            src = art.get('Source', 'Unknown')
            source_counts[src] = source_counts.get(src, 0) + 1

        return jsonify({
            'region': state_info['canonical_state'],
            'count': len(final),
            'sources_used': len(source_counts),
            'source_breakdown': source_counts,
            'state_info': state_info,
            'incidents': final
        })
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/admin/purge_and_refetch', methods=['POST'])
def purge_and_refetch():
    """Remove all non-cyber articles from MongoDB and start a fresh fetch."""
    try:
        all_docs = db.get_all_incidents()
        removed_count = 0
        for doc in all_docs:
            text = (doc.get('Headline', '') + ' ' + doc.get('Description', '')).lower()
            if not _is_cyber(text):
                db.collection.delete_one({'Link': doc.get('Link')})
                removed_count += 1
        
        # Trigger fresh fetch in background
        threading.Thread(target=fetch_cyber_news, daemon=True).start()
        
        return jsonify({
            'status': 'success', 
            'removed_count': removed_count, 
            'message': 'Purged non-cyber data and started fresh fetch.'
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def run_news_fetch_cycle():
    while True:
        try:
            fetch_cyber_news()
        except Exception as e:
            print(f'Background fetch error: {e}')
        time.sleep(1800)

if __name__ == '__main__':
    fetch_thread = threading.Thread(target=run_news_fetch_cycle, daemon=True)
    fetch_thread.start()
    print('🚀 Starting AI Cyber Monitoring App...')
    app.run(debug=True, use_reloader=False)

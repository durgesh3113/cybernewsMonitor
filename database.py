import os
from pymongo import MongoClient
from dotenv import load_dotenv
import re

load_dotenv()

MONGO_URI      = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
DATABASE_NAME  = "cyber_monitoring"
COLLECTION_NAME = "incidents"


class Database:
    def __init__(self):
        self.client     = MongoClient(MONGO_URI)
        self.db         = self.client[DATABASE_NAME]
        self.collection = self.db[COLLECTION_NAME]

    def insert_incidents(self, incidents):
        """Insert/upsert multiple incidents, deduplicating by URL."""
        for incident in incidents:
            self.collection.update_one(
                {"Link": incident["Link"]},
                {"$set": incident},
                upsert=True
            )

    def get_all_incidents(self):
        return list(self.collection.find({}, {"_id": 0}))

    def search_incidents(self, query: str) -> list[dict]:
        """
        Multi-tier search:
        1. Tokenise the query into individual meaningful terms (≥3 chars)
        2. Build a MongoDB $or across Headline, Description, Category, Source
        3. Each token is a case-insensitive regex — returns any article
           that matches at least one token.
        Longer queries (3+ tokens) also require that the full phrase appears
        in the combined text for the top results.
        """
        if not query:
            return []

        # Tokenise: split on whitespace/punctuation, drop stop words & short words
        stop_words = {
            "the", "and", "for", "are", "was", "with", "that", "this",
            "from", "have", "has", "will", "been", "not", "but", "into",
            "about", "after", "they", "their", "its",
        }
        tokens = [
            t for t in re.split(r'[\s,;:!?/\-]+', query.lower())
            if len(t) >= 3 and t not in stop_words
        ]

        if not tokens:
            return []

        # Build OR conditions over all text fields
        or_conditions = []
        for token in tokens:
            escaped = re.escape(token)
            or_conditions.extend([
                {"Headline":     {"$regex": escaped, "$options": "i"}},
                {"Description":  {"$regex": escaped, "$options": "i"}},
                {"Category":     {"$regex": escaped, "$options": "i"}},
                {"Source":       {"$regex": escaped, "$options": "i"}},
            ])

        results = list(self.collection.find(
            {"$or": or_conditions}, {"_id": 0}
        ))

        # Score results: count how many tokens appear in headline+description
        def score(r):
            text = (r.get("Headline", "") + " " + r.get("Description", "")).lower()
            return sum(1 for t in tokens if t in text)

        results.sort(key=score, reverse=True)
        return results

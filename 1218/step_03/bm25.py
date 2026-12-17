"""Small BM25 implementation, using the same formula as the Precision example."""

from collections import Counter
import math
import re
import unicodedata
from text_quality import DIAMETER


def tokenize(text):
    # shortcut: Korean uses whitespace tokens; add morphology if suffix matching is needed.
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens = re.findall(r"[^\W_]+(?:[-.][^\W_]+)*", normalized)
    tokens = ["diameter" if token == "diameters" else token for token in tokens]
    for label in DIAMETER.findall(normalized):
        tokens.extend(["diameter", "직경", "지름"])
        tokens.append(re.sub(r"^[ø⌀]\s*", "", label))
    return tokens


def keyword_search(query, records, documents, limit=8):
    terms = sorted(set(tokenize(query)))
    if not terms or not records:
        return []
    counts = [Counter(tokenize(record["text"])) for record in records]
    lengths = [sum(count.values()) for count in counts]
    average = sum(lengths) / len(lengths)
    if not average:
        return []
    frequency = {term: sum(term in count for count in counts) for term in terms}
    results = []
    for record, count, length in zip(records, counts, lengths):
        score = 0.0
        for term in terms:
            tf = count[term]
            if not tf:
                continue
            idf = math.log(1 + (len(records) - frequency[term] + 0.5) / (frequency[term] + 0.5))
            score += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * length / average))
        if score > 0:
            source = {k: v for k, v in record.items() if k != "embedding"}
            results.append({**source, "name": documents[record["document_id"]]["name"],
                            "score": score, "bm25_score": score})
    return sorted(results, key=lambda result: result["score"], reverse=True)[:limit]

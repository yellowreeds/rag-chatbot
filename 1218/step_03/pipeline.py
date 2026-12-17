"""Step 03: expand dimension queries and retrieve a broader evidence pool."""

from time import perf_counter

from bm25 import keyword_search
from indexing import load_index
from fusion import reciprocal_rank_fusion
from reranking import rerank
from context_selection import select_context
from query_rewrite import rewrite_query
from search import semantic_search
from material_capture import capture
from text_quality import search_question
from document_scope import scope_index, title_sources

# Keep the existing follow-up memory path in chat_view enabled.
STAGE = 5
CANDIDATE_LIMIT = 24


def retrieve(query, messages=None):
    if not query.strip():
        raise ValueError("Enter a question to search.")
    started = perf_counter()
    search_query, warning = rewrite_query(query, messages or [])
    search_query = search_question(search_query)
    index, documents = load_index()
    index, documents, ranking_query, scope = scope_index(query,search_query,index,documents)
    if scope['mode']=='unresolved_file' or not index['records']:
        trace = {'stage':STAGE,'original_query':query,'search_query':search_query,
                    'document_scope':scope,'selected':[], 'warnings':['No indexed content for the named file.'],
                    'elapsed_seconds':round(perf_counter()-started,3)}
        capture('retrieval',{'question':query,'trace':trace})
        return [],trace
    semantic = (semantic_search(ranking_query,index,documents,CANDIDATE_LIMIT,minimum_score=-1.0)
                if scope['mode']=='named_files' else semantic_search(ranking_query,index,documents,CANDIDATE_LIMIT))
    keyword = keyword_search(ranking_query, index["records"], documents, CANDIDATE_LIMIT)
    hybrid = reciprocal_rank_fusion(semantic, keyword)[:CANDIDATE_LIMIT]
    reranked = rerank(ranking_query, hybrid)
    if scope['mode']=='named_files':
        anchors=title_sources(query,index,documents)
        keys={(item['document_id'],item['chunk']) for item in anchors}
        reranked=anchors+[item for item in reranked if (item['document_id'],item['chunk']) not in keys]
    request = messages or [{"role": "system", "content": "Be helpful."}, {"role": "user", "content": query}]
    selected, removed = select_context(reranked, request)
    trace = {
        "stage": STAGE, "original_query": query, "search_query": search_query,
        "ranking_query":ranking_query,"document_scope":scope,
        "semantic": semantic, "bm25": keyword, "hybrid": hybrid, "reranked": reranked, "removed": removed, "selected": selected,
        "elapsed_seconds": round(perf_counter() - started, 3), "warnings": [warning] if warning else [],
    }
    capture('retrieval',{'question':query,'trace':trace})
    return selected,trace

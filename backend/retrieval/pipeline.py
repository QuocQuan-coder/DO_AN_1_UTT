"""Unified RAG pipeline: query rewrite -> hybrid retrieval -> reranking -> context -> LLM."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text

from backend.core.load_setting import load_settings
from backend.core.schema import RetrievalDocument
from backend.embedding.sparse_embedder import SparseEmbedder
from backend.llm.generator import generate_answer, rewrite_query_with_history
from backend.reranking.models.cross_encoder import CrossEncoder_Model
from backend.reranking.reranker import CrossEncoder_Reranker
from backend.retrieval.context_builder import Contextbuilder
from backend.retrieval.hybrid_retrieval import retrieve as hybrid_retrieve
from backend.retrieval.retrieval import retrieve as dense_retrieve
from backend.scoring.BM25 import BM25
from backend.vectorstore.postgre_client import get_postgresql

logger = logging.getLogger("retrieval.pipeline")

_bm25: BM25 | None = None
_bm25_initialized = False
_reranker: CrossEncoder_Reranker | None = None
_reranker_initialized = False


def _get_bm25() -> BM25 | None:
    global _bm25, _bm25_initialized
    if _bm25_initialized:
        return _bm25
    _bm25_initialized = True
    try:
        engine = get_postgresql()
        with engine.connect() as conn:
            rows = conn.execute(text("SELECT content FROM chunks WHERE content IS NOT NULL")).fetchall()
        texts = [row[0] for row in rows if row[0] and row[0].strip()]
        if not texts:
            logger.warning("No chunks found in DB to fit BM25; falling back to dense retrieval")
            return None
        sparse = SparseEmbedder()
        sparse.fit(texts)
        bm25 = BM25(sparse)
        bm25.compute_avg_documents_length(texts)
        _bm25 = bm25
        logger.info("Initialized BM25 index from %d chunks", len(texts))
    except Exception as exc:
        logger.warning("Failed to initialize BM25, falling back to dense retrieval: %s", exc)
        _bm25 = None
    return _bm25


def _get_reranker() -> CrossEncoder_Reranker | None:
    global _reranker, _reranker_initialized
    if _reranker_initialized:
        return _reranker
    _reranker_initialized = True
    settings = load_settings()
    rerank_cfg = settings.get("reranking", {})
    model_name = rerank_cfg.get("model")
    if not model_name:
        return None
    device = rerank_cfg.get("device", "cpu")
    try:
        model = CrossEncoder_Model(model_name=model_name, device=device)
        _reranker = CrossEncoder_Reranker(model)
        logger.info("Initialized CrossEncoder_Reranker with model %s", model_name)
    except Exception as exc:
        logger.warning("Failed to load reranker '%s', skipping reranking: %s", model_name, exc)
        _reranker = None
    return _reranker


def run_rag_pipeline(
    question: str,
    history: list[dict[str, str]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    settings = load_settings()
    retrieval_cfg = settings.get("retrieval", {})
    rerank_cfg = settings.get("reranking", {})

    final_top_k = int(rerank_cfg.get("top_k") or retrieval_cfg.get("top_k", 5))
    candidate_top_k = max(final_top_k * 3, int(retrieval_cfg.get("top_k", 5)))

    search_query = rewrite_query_with_history(question, history) if history else question

    bm25 = _get_bm25()
    if bm25 is not None:
        documents: list[RetrievalDocument] = hybrid_retrieve(
            search_query, bm25=bm25, top_k=candidate_top_k
        )
    else:
        documents = dense_retrieve(search_query)

    if not documents:
        return (
            "Tôi không tìm thấy thông tin phù hợp trong dữ liệu hiện có. Bạn có thể diễn đạt cụ thể hơn về vấn đề pháp luật doanh nghiệp cần tra cứu.",
            [],
        )

    reranker = _get_reranker()
    if reranker is not None:
        documents = reranker.rerank(search_query, documents, top_k=final_top_k)
    else:
        documents = documents[:final_top_k]

    context_builder = Contextbuilder(max_documents=final_top_k, max_context_length=3000)
    context = context_builder.Context_Builder(documents)
    if not context:
        return (
            "Tôi không tìm thấy thông tin phù hợp trong dữ liệu hiện có. Bạn có thể diễn đạt cụ thể hơn về vấn đề pháp luật doanh nghiệp cần tra cứu.",
            [],
        )

    answer = generate_answer(context, question, history=history)

    sources: list[dict[str, Any]] = []
    for idx, doc in enumerate(documents, start=1):
        meta = doc.metadata if isinstance(doc.metadata, dict) else {}
        sources.append(
            {
                "chunk_id": doc.chunk_id,
                "rank": idx,
                "score": round(float(doc.score), 4),
                "document_title": meta.get("title") or meta.get("source") or f"Tài liệu #{idx}",
                "document_number": meta.get("document_number") or meta.get("source"),
                "document_type": meta.get("type"),
                "content": doc.text,
                "metadata": meta,
            }
        )
    return answer, sources

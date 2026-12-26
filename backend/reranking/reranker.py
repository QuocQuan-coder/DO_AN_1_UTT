import logging
from backend.core.schema import RetrievalDocument
from backend.reranking.base import BaseReranker
from backend.reranking.models.cross_encoder import CrossEncoder_Model

logger = logging.getLogger("reranking")


class CrossEncoder_Reranker(BaseReranker):
    def __init__(self, model: CrossEncoder_Model):
        self.model = model

    def rerank(
        self,
        query: str,
        documents: list[RetrievalDocument],
        top_k: int | None = None,
    ) -> list[RetrievalDocument]:
        if not documents:
            logger.info("No documents in rerank")
            return []
        pairs = [(query, document.text) for document in documents]
        scores = self.model.rerank(pairs)
        for document, score in zip(documents, scores):
            document.metadata["rerank_score"] = float(score)
            document.score = float(score)
        documents.sort(key=lambda d: d.score, reverse=True)
        if top_k is not None:
            documents = documents[:top_k]
        logger.info("Reranked %d documents", len(documents))
        return documents

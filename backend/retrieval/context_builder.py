import logging
from backend.core.schema import RetrievalDocument

logger = logging.getLogger("retrieval")


class Contextbuilder:
    def __init__(
        self,
        max_documents: int = 5,
        max_context_length: int = 3000,
        separator: str = "\n\n--\n\n",
    ):
        self.max_documents = max_documents
        self.max_context_length = max_context_length
        self.separator = separator

    def Context_Builder(self, documents: list[RetrievalDocument]) -> str:
        if not documents:
            logger.warning("No document provided to build context")
            return ""
        context_parts: list[str] = []
        current_length = 0
        for idx, document in enumerate(documents[:self.max_documents], start=1):
            text = document.text.strip()
            if not text:
                continue
            meta = document.metadata if isinstance(document.metadata, dict) else {}
            doc_id = meta.get("document_id") or meta.get("document_number") or meta.get("source") or f"Tài liệu #{idx}"
            article = meta.get("article_number") or ""
            header = f"[Nguồn {idx}] ({doc_id} {article})".strip()
            block = f"{header}\n{text}"

            if current_length + len(block) > self.max_context_length:
                remaining = self.max_context_length - current_length
                if remaining <= 0:
                    break
                block = block[:remaining]

            context_parts.append(block)
            current_length += len(block)

        context = self.separator.join(context_parts)
        logger.info(
            "Built context of length %d using %d documents",
            len(context),
            len(context_parts),
        )
        return context

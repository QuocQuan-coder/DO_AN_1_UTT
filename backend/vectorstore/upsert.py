import logging
import json
import hashlib
from backend.core.load_setting import load_settings
from sqlalchemy import text
from vectorstore.postgre_client import get_postgresql

settings=load_settings()
logger=logging.getLogger("vector_database")
def upsert_documents_and_get_map(chunks: list[dict]) -> dict[str, int]:
    engine = get_postgresql()
    docs_by_num = {}
    for c in chunks:
        meta = c.get("metadata") or {}
        doc_num = meta.get("document_id")
        if doc_num and doc_num not in docs_by_num:
            doc_title = meta.get("document_title") or doc_num
            docs_by_num[doc_num] = {
                "document_number": doc_num,
                "document_code": doc_num,
                "document_type": meta.get("document_type", ""),
                "title": doc_title,
                "source_file": meta.get("source", ""),
                "content_hash": hashlib.sha256(f"{doc_num}:{doc_title}".encode("utf-8")).hexdigest(),
            }

    document_id_map = {}
    query = text("""
        INSERT INTO documents (
            document_number, document_code, document_type,
            title, source_file, content_hash
        )
        VALUES (
            :document_number, :document_code, :document_type,
            :title, :source_file, :content_hash
        )
        ON CONFLICT (document_number)
        DO UPDATE SET
            title = EXCLUDED.title,
            document_type = EXCLUDED.document_type,
            source_file = EXCLUDED.source_file,
            content_hash = EXCLUDED.content_hash,
            updated_at = now()
        RETURNING id, document_number
    """)
    with engine.begin() as conn:
        for doc_data in docs_by_num.values():
            row = conn.execute(query, doc_data).mappings().one()
            document_id_map[row["document_number"]] = row["id"]
    return document_id_map
def upsert_chunk(chunk: dict):
    if not chunk:
        logger.warning(f"No chunk provided to build postgresql")
        return
    engine=get_postgresql()
    insert_query = text("""
        INSERT INTO chunks (
            document_id,
            chunk_index,
            content,
            embedding,
            metadata
        )
        VALUES (
            :document_id,
            :chunk_index,
            :content,
            CAST(:embedding AS vector),
            CAST(:metadata AS JSONB)
        )
        ON CONFLICT (document_id, chunk_index)
        DO UPDATE SET
            content = EXCLUDED.content,
            embedding = EXCLUDED.embedding,
            metadata = EXCLUDED.metadata
    """)
    try:

        rows = []

        for point in chunk:

            rows.append({
                **point,
                "metadata": json.dumps(
                    point["metadata"],
                    ensure_ascii=False,
                    default=str
                )
            })

        with engine.begin() as conn:

            conn.execute(insert_query, rows)

        logger.info(
            f"Successfully saved {len(rows)} records"
        )
        return len(rows)
    except Exception as e :

        logger.exception(
            "Failed to save PostgreSQL records"
        )
        raise
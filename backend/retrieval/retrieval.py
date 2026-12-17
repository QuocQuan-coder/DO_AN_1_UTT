import logging
from backend.core.load_setting import load_settings
from backend.embedding.ebd_texts import embed_texts
from backend.core.schema import RetrievalDocument
from backend.vectorstore.postgre_client import get_postgresql
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

settings=load_settings()
logger=logging.getLogger("retrieval")

RETRIEVAL_CONFIG=settings["retrieval"]
COLLECTION_NAME=settings["vector_database"]["dbname"]
RETREVAL_TOPK=RETRIEVAL_CONFIG.get("top_k",5)
RETREVAL_SCORE_THRESHOLD=RETRIEVAL_CONFIG.get("score_threshold",0.4)

def retrieve(query:str)->list[RetrievalDocument]:
    if not query or not query.strip():
        logger.warning(f"Empty query received for retrieval")
        return []
    try:
        vectors=embed_texts([query])
        if not vectors:
            logger.error(f"Failed to generate embedding for the query")
            return []
        query_vector=vectors[0]
        query_vector_str=("["+",".join(str(float(x)) for x in query_vector)+"]")
        engine=get_postgresql()
        query_sql=text("""
           WITH scored_chunks AS (

                SELECT
                    id AS chunk_id,
                    CONCAT(
                        document_id::text,
                        ':',
                        chunk_index::text
                    ) AS id,

                    content AS text,

                    COALESCE(metadata, '{}'::jsonb) AS metadata,

                    1 - (
                        embedding <=> CAST(:query_vector AS vector)
                    ) AS score,

                    embedding <=> CAST(:query_vector AS vector) AS distance

                FROM chunks

                WHERE embedding IS NOT NULL
            )

            SELECT
                chunk_id,
                id,
                text,
                metadata,
                score

            FROM scored_chunks

            WHERE score >= :score_threshold

            ORDER BY distance ASC

            LIMIT :top_k
        """) 
        with engine.connect() as connection:
            rows=connection.execute(query_sql,
                                    {
                                        "query_vector":query_vector_str,
                                        "score_threshold":RETREVAL_SCORE_THRESHOLD,
                                        "top_k":RETREVAL_TOPK
                                    }).mappings().all()
        documents:list[RetrievalDocument]=[]
        for row in rows:
            metadata=row["metadata"] or {}
            if not isinstance(metadata, dict):
                metadata={}
            documents.append(
                RetrievalDocument(
                    id=str(row["id"]),
                    score=float(row["score"]),
                    text=row["text"] or "",
                    metadata=metadata,
                    chunk_id=int(row["chunk_id"]) if row.get("chunk_id") is not None else None,
                )
            )
        logger.info(
            f"Retrieved {len(documents)} documents"
        )
        return documents
    except SQLAlchemyError as e:
        logger.error(f"Error during retrieval from postgres: {e}")
        raise ConnectionError("Cannot connect to vector database")
    except Exception as e:
        logger.error(f"Unexpected error during retrieval: {e}")
        return []
import logging
import math
from backend.core.load_setting import load_settings
from backend.embedding.ebd_texts import embed_texts
from backend.core.schema import RetrievalDocument
from backend.vectorstore.postgre_client import get_postgresql
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from backend.scoring.BM25 import BM25

settings=load_settings()
logger=logging.getLogger("retrieval")

RETRIEVAL_CONFIG=settings["retrieval"]
COLLECTION_NAME=settings["vector_database"]["dbname"]
RETREVAL_TOPK=RETRIEVAL_CONFIG.get("top_k",5)
RETREVAL_SCORE_THRESHOLD=RETRIEVAL_CONFIG.get("score_threshold",0.4)
RETREVAL_DENSE_WEIGHT=RETRIEVAL_CONFIG.get("dense_weight",0.6)
RETREVAL_BM25_WEIGHT=RETRIEVAL_CONFIG.get("bm25_weight",0.4)
def retrieve(query:str,bm25:BM25,top_k:int|None=None)->list[RetrievalDocument]:
    if not query or not query.strip():
        logger.warning(f"Empty query received for retrieval")
        return []
    try:
        dense_vectors=embed_texts([query])
        if not dense_vectors:
            logger.error(f"Failed to generate embedding for the query")
            return []
        query_vector=dense_vectors[0]
        if hasattr(query_vector,"tolist"):
            query_vector=query_vector.tolist()
        query_vector=[float(value) for value in query_vector]
        if not query_vector or not all(math.isfinite(value) for value in query_vector):
            logger.error("Invalid query embedding")
            return[]
        query_vector_str=("["+",".join(str(float(x)) for x in query_vector)+"]")
        engine=get_postgresql()
        candidate_limit=RETREVAL_TOPK*3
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
                    ) AS dense_score,

                    embedding <=> CAST(:query_vector AS vector) AS distance

                FROM chunks

                WHERE embedding IS NOT NULL
            )

            SELECT
                chunk_id,
                id,
                text,
                metadata,
                dense_score

            FROM scored_chunks

            WHERE dense_score >= :score_threshold

            ORDER BY distance ASC

            LIMIT :candidate_limit
        """) 
        with engine.connect() as connection:
            rows=connection.execute(query_sql,
                                    {
                                        "query_vector":query_vector_str,
                                        "score_threshold":RETREVAL_SCORE_THRESHOLD,
                                        "candidate_limit":candidate_limit
                                    }).mappings().all()
        documents:list[RetrievalDocument]=[]
        for row in rows:
            metadata=row["metadata"] or {}
            if not isinstance(metadata, dict):
                metadata={}
            dense_score=float(row["dense_score"])
            bm25_score=bm25.score(query,row["text"] or "")
            hybrid_score=(RETREVAL_DENSE_WEIGHT*dense_score+RETREVAL_BM25_WEIGHT*bm25_score)
            documents.append(
                RetrievalDocument(
                    id=str(row["id"]),
                    score=float(hybrid_score),
                    text=row["text"] or "",
                    metadata={**metadata,
                              "dense_score":dense_score,
                              "bm25_score":bm25_score
                    },
                    chunk_id=int(row["chunk_id"]) if row.get("chunk_id") is not None else None,
                )
            )
        documents.sort(key=lambda document:document.score,reverse=True)
        final_top_k=top_k if top_k is not None else RETREVAL_TOPK
        documents=documents[:final_top_k]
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
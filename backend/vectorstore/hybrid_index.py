import logging
import uuid
import math
from embedding.ebd_texts import embed_texts
from embedding.sparse_embedder import SparseEmbedder

logger=logging.getLogger("vector_database")
_sparse_embedder:SparseEmbedder|None=None
def init_sparse_embedder(embedder:SparseEmbedder):
    global _sparse_embedder
    _sparse_embedder=embedder
    logger.info(f"Sparse embedder initialized for hybrid index")
def build_hybrid_postgre_point(chunks:list[dict],document_id_map:dict)->list[dict]:
    if not chunks:
        logger.warning("No chunk provided to bulid postgre point")
        return[]
    if _sparse_embedder is None:
        raise RuntimeError("Sparse embeddr is not initialized.Call init_sparse_embedder first")
    texts=[chunk["text"] for chunk in chunks]
    if not texts:
        logger.warning(f"No text found in the provided chunks")
        return[]
    embeddings=embed_texts(texts)
    sparse_embeddings=_sparse_embedder.encode_batch(texts)
    point=[]
    for index,(chunk,dense_vector,sparse_vector) in enumerate(zip(chunks,embeddings,sparse_embeddings),start=1):
        metadata = chunk.get("metadata") or {}
        if not isinstance(metadata, dict):
            logger.warning(f"Invalid metadata at chunk {index}")
            continue
        document_number = (
            metadata.get("document_id")
            or metadata.get("document_number")
    )

        if not document_number:
            logger.warning(
            f"Missing document number at chunk {index}"
        )
            continue

    # 3. Lấy BIGINT id từ bảng documents
        db_document_id = document_id_map.get(document_number)

        if db_document_id is None:
            logger.warning(
            f"Document not found in database: {document_number}"
        )
            continue

    # 4. Kiểm tra Dense Vector
        try:
            dense_vector = [float(value) for value in dense_vector]
        except (TypeError, ValueError):
            logger.warning(
            f"Invalid dense embedding at chunk {index}"
        )
            continue

        if not dense_vector or not all(math.isfinite(value) for value in dense_vector):
            logger.warning(f"Invalid dense embedding at chunk {index}")
            continue

    # 5. Lấy Sparse Vector
        try:
            sparse_indices = sparse_vector["indices"]
            sparse_values = sparse_vector["values"]

            sparse_indices = (sparse_indices.tolist()
            if hasattr(sparse_indices, "tolist")
            else list(sparse_indices)
        )

            sparse_values = (sparse_values.tolist()
            if hasattr(sparse_values, "tolist")
            else list(sparse_values)
        )

            sparse_indices = [int(value) for value in sparse_indices]
            sparse_values = [float(value) for value in sparse_values]
        except (KeyError, TypeError, ValueError):
            logger.warning(f"Invalid sparse embedding at chunk {index}")
            continue

        if (
            len(sparse_indices) != len(sparse_values)
        or not all(math.isfinite(value) for value in sparse_values)
    ):
            logger.warning(f"Invalid sparse vector at chunk {index}")
            continue
    point.append({
                "document_id": int(db_document_id),
    
                "chunk_index": index,
    
                "content": texts[index - 1],
    
                "embedding": (
                    "[" + ",".join(map(str, dense_vector)) + "]"
                ),
                "sparse_vector":{
                    "indices":sparse_indices,
                    "values":sparse_values
                },
    
                "metadata": metadata
            })
    
    logger.info(
            f"Built {len(point)} PostgreSQL records"
        )
    
    return point

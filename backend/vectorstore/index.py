import logging
import math

from backend.core.load_setting import load_settings
from embedding.ebd_texts import embed_texts

setting=load_settings()
logger=logging.getLogger("vector_database")
def build_postgresql_point(chunks: list[dict],document_id_map:dict)->list[dict]:
    if not chunks:
        logger.warning(f"No chunks provide to build postgresql point")
        return[]
    texts = [
        chunk.get("text", "").strip()
        for chunk in chunks
    ]
    if any(not text for text in texts):
        logger.warning("Some chunks have empty content")

        valid_pairs = [
            (chunk, text)
            for chunk, text in zip(chunks, texts)
            if text
        ]

        chunks = [pair[0] for pair in valid_pairs]
        texts = [pair[1] for pair in valid_pairs]
    if not texts:
        logger.warning(f"No texts found in the provided in chunks")
        return[]
    embeddings=embed_texts(texts)
    if not embeddings:
        logger.warning(f"No embedding generated for the provided texts")
        return[]
    point=[]
    for index, (chunk, vector) in enumerate(
        zip(chunks, embeddings),
        start=1
    ):

        metadata = chunk.get("metadata") or {}

        if not isinstance(metadata, dict):
            logger.warning(
                f"Invalid metadata at chunk {index}"
            )
            continue

        # Số hiệu văn bản pháp luật
        document_number = (
            metadata.get("document_id")
            or metadata.get("document_number")
        )

        if not document_number:
            logger.warning(
                f"Missing document number at chunk {index}"
            )
            continue

        # Lấy BIGINT id từ bảng documents
        db_document_id = document_id_map.get(
            document_number
        )

        if db_document_id is None:
            logger.warning(
                f"Document not found in database: "
                f"{document_number}"
            )
            continue

        # Kiểm tra vector
        vector = [float(value) for value in vector]

        if not vector or not all(
            math.isfinite(value) for value in vector
        ):
            logger.warning(
                f"Invalid embedding at chunk {index}"
            )
            continue

        # PostgreSQL sử dụng các trường dạng column
        point.append({
            "document_id": int(db_document_id),

            "chunk_index": index,

            "content": texts[index - 1],

            "embedding": (
                "[" + ",".join(map(str, vector)) + "]"
            ),

            "metadata": metadata
        })

    logger.info(
        f"Built {len(point)} PostgreSQL records"
    )

    return point

    
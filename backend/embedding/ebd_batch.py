import logging
from backend.core.load_setting import load_settings
from embedding.ebd_texts import embed_texts

settings=load_settings()
logger=logging.getLogger("embedding")

EMBEDDING_BATCH=settings["embedding"].get("batch_size",32)
def Ebd_batch_texts(texts:list[str])->list[list[float]]:
    if not texts:
        logger.warning(f"No texts provided in embedding")
        return[]
    All_embedding=[]
    for star in range(0,len(texts),EMBEDDING_BATCH):
        batch=texts[star:star+EMBEDDING_BATCH]
        batch_embeddings=embed_texts(batch)
        All_embedding.extend(batch_embeddings)
        logger.info(f"Embedding batch {star//EMBEDDING_BATCH+1} with {len(batch)} texts")
    return All_embedding
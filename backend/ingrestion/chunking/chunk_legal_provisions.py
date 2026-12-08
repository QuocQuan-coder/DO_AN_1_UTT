import json
import logging
from pathlib import Path
from backend.core.load_setting import load_settings
from core.setup_logging import setup_logging
from vectorstore.index import build_postgresql_point
from vectorstore.upsert import upsert_chunk
from vectorstore.upsert import upsert_documents_and_get_map
settings = load_settings()
setup_logging()
logger = logging.getLogger("ingestion")


def format_clauses(clauses):
    lines = []
    for c in clauses:
        lines.append(f"{c.get("clause_number","")}.{c.get("content","")}")
        for p in c.get("points") or []:
            lines.append(f"{p.get("point_id","")}.{p.get("content","")}")
    return "\n".join(lines)

def chunk_one_file(file_path:Path):
    if not file_path.exists():
        logger.error(f"File not found: {file_path}")
        return []
    try:
        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)
            logger.info(f"Successfully loader {len(data)} records from{file_path.name}")
    except json.JSONDecodeError as e:
        logger.error(f"Invalid JSON format {e}")
        return[]
    except Exception as e:
        logger.error(f"Error reading file {file_path}: {e}")
        return []

    doc_meta = data.get("metadata", {})
    articles = data.get("articles", [])
    if not isinstance(articles, list) or not articles:
        logger.warning(f"{file_path.name}:skip invalid at articles at index {idx}")
        return[]

    chunks = []
    for idx, art in enumerate(articles):
        if not isinstance(art, dict):
            logger.warning(f"Skipping invalid legal provision at index {idx}")
            continue

        article_id = art.get("article_id")
        number = art.get("article_number") or ""
        title = art.get("title") or ""
        chapter = art.get("chapter") or ""
        intro = art.get("intro") or ""
        clauses = art.get("clauses") or []

        if not article_id or not (intro or clauses):
            logger.warning(f"{file_path}:Skip article at index {idx}")
            continue

        header="\n".join(p for p in[ 
            f"{doc_meta.get('title', '')} ({doc_meta.get('document_id', '')})",
            chapter,
            f"{number}. {title}",
        ] if p)
        base_meta = {
            "type": "legal_provision",
            "source": file_path.name,
            "document_id": doc_meta.get("document_id", ""),
            "document_title": doc_meta.get("title", ""),
            "document_type": doc_meta.get("document_type", ""),
            "article_id": article_id,
            "article_number": number,
            "title": title,
            "chapter": chapter,
        }
        if  not clauses:
            chunks.append({
                "text":f"{header}\n{intro}",
                "metadata":{**base_meta,"clause_number":""}
            })
            continue
        for c in clauses:
            parts = [header]
            if intro:
                parts.append(intro)
            parts.append(format_clauses([c]))
            chunks.append({
                "text": "\n".join(parts),
                "metadata": {**base_meta, "clause_number": str(c.get("clause_number", ""))},
            })

    logger.info(f"{file_path.name}: created {len(chunks)} chunks")
    return chunks


def chunk_legal_provision():
    raw_dir = Path(settings["data"]["raw_dir"])
    if not raw_dir.is_dir():
        logger.error(f"Directory not found: {raw_dir}")
        return []

    json_files = sorted(raw_dir.glob("*.json"))
    if not json_files:
        logger.warning(f"No .json files in {raw_dir}")
        return []

    all_chunks = []
    for file_path in json_files:
        all_chunks.extend(chunk_one_file(file_path))

    logger.info(f"Total: {len(all_chunks)} chunks from {len(json_files)} files")
    return all_chunks
def main():
    # 1. Chunk dữ liệu từ JSON
    all_chunks = chunk_legal_provision()
    if not all_chunks:
        logger.warning("No chunks to process")
        return[]
    # 2. Lấy map {số_hiệu_văn_bản: id_trong_db}
    document_id_map = upsert_documents_and_get_map(all_chunks)
    # 3. Tạo embedding và format đúng chuẩn cột của bảng chunks
    points = build_postgresql_point(all_chunks, document_id_map)
    # 4. Lưu vào PostgreSQL
    if points:
        upsert_chunk(points)
        logger.info("All chunks have been uploaded to vector store")
if __name__ == "__main__":
    main()
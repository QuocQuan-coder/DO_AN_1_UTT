import logging
import sys
import json
from pathlib import Path

# Lấy đường dẫn thư mục backend
BACKEND_DIR = Path(__file__).resolve().parents[2]

# Thêm backend vào Python import path
sys.path.insert(0, str(BACKEND_DIR))

from core.load_setting import load_settings
from core.setup_logging import setup_logging
setup_logging()
settings=load_settings()
logger=logging.getLogger("ingestion")
raw_dir = Path(settings["data"]["raw_dir"])

INPUT_PATH = (
    raw_dir
    if raw_dir.is_absolute()
    else BACKEND_DIR / raw_dir
).resolve()

def load_data():
    documents=[]
    file_path=INPUT_PATH
    if not file_path.exists():
        logger.error(f"file not found:{file_path}")
        return[]
    json_file=sorted([
        file_path
        for file_path in INPUT_PATH.rglob("*")
        if file_path.is_file() and file_path.suffix.lower()==".json"
    ])
    logger.info(f"Found {len(json_file)} json file")
    if not json_file:
        logger.warning("No json file found")
        return []
    for file_path in json_file:
        try:
            with open(file_path,"r",encoding="utf-8") as file:
                data=json.load(file)
                document={
                "source_file":file_path.name,
                "source_path":str(file_path),
                "content":data
            }
            documents.append(document)
            logger.info(f"loaded records from {file_path}")
        except Exception as e:
            logger.error(f"error reading file {file_path}:{e}")
        continue
    logger.info(
        f"Successfully loaded "
        f"{len(documents)}/{len(json_file)} JSON files"
    )
    return documents
if __name__ == "__main__":
    load_data()
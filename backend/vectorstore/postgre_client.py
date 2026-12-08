import logging
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import create_engine,text
from sqlalchemy.engine import URL,Engine
from backend.core.load_setting import load_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")

settings=load_settings()
logger=logging.getLogger("vector_database")
_engine=None

VECTOR_DB_SETTINGS=settings["vector_database"]
VECTOR_DB_TYPE=VECTOR_DB_SETTINGS.get("type","postgresql")
VECTOR_DB_HOST=VECTOR_DB_SETTINGS.get("host","localhost")
VECTOR_DB_PORT=int(VECTOR_DB_SETTINGS.get("port",5433))
VECTOR_DB_NAME=VECTOR_DB_SETTINGS.get("dbname","RAG_chatbot")
VECTOR_DB_USER=VECTOR_DB_SETTINGS.get("user","database_quan")
VECTOR_DB_PASSWORD=VECTOR_DB_SETTINGS.get("password","POSTGRES_PASSWORD")
VECTOR_DB_POOL_SIZE = int(
    VECTOR_DB_SETTINGS.get("pool_size", 5)
)
VECTOR_DB_MAX_OVERFLOW = int(
    VECTOR_DB_SETTINGS.get("max_overflow", 10)
)
def get_postgresql()->Engine:
    global _engine
    if _engine is not None:
        return _engine
    try:
        password=os.getenv(VECTOR_DB_PASSWORD)
        if password is None:
            raise ValueError(f"Missing enviroment variable:{VECTOR_DB_PASSWORD}")
        database_url = URL.create(
            drivername="postgresql+psycopg2",
            username=VECTOR_DB_USER,
            password=password,
            host=VECTOR_DB_HOST,
            port=VECTOR_DB_PORT,
            database=VECTOR_DB_NAME
        )

        logger.info(
            f"Connecting to PostgreSQL: "
            f"{VECTOR_DB_HOST}:{VECTOR_DB_PORT}/{VECTOR_DB_NAME}")
        engine=create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=VECTOR_DB_POOL_SIZE,
            max_overflow=VECTOR_DB_MAX_OVERFLOW
        )
        with engine.connect() as conn:

            result = conn.execute(
                text("""
                    SELECT
                        current_database() AS database_name,
                        current_user AS username,
                        inet_server_port() AS server_port,
                        EXISTS (
                            SELECT 1
                            FROM pg_extension
                            WHERE extname = 'vector'
                        ) AS vector_enabled
                """)
            ).mappings().one()

            logger.info(
                f"Connected to PostgreSQL successfully: "
                f"database={result['database_name']}, "
                f"user={result['username']}, "
                f"port={result['server_port']}"
            )

            if not result["vector_enabled"]:
                logger.warning("pgvector extension is not enabled")
            else:
                logger.info("pgvector extension is enabled")

        _engine = engine
        return _engine
    except Exception as e:
        logger.error(f"Failed to connect to postgresql {e}")
        raise ConnectionError(f"Cannot connect to postgresql database {e}")

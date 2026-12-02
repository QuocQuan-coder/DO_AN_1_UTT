import logging.config
import yaml
from pathlib import Path

def setup_logging():
        CONFIG_PATH = Path(__file__).resolve().parents[1] / "config" / "logging.yaml"
        with open(CONFIG_PATH, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file)
            logging.config.dictConfig(config) 


from dataclasses import dataclass

@dataclass
class RetrievalDocument:
    id:str
    score:float
    text:str
    metadata:dict[str,any]
    chunk_id:int | None = None
from backend.core.schema import RetrievalDocument
class BaseReranker:
    def rerank(self,query:str,documents:list[RetrievalDocument],top_k:int |None=None)->list[RetrievalDocument]:
        raise NotImplemented
from langchain_classic.retrievers.contextual_compression import ContextualCompressionRetriever
from langchain_classic.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain_core.documents import Document
from .VectorDB import sim_scores

class Reranker:

    def __init__(self, model = "BAAI/bge-reranker-v2-m3", top_n = 5):

        self.model = HuggingFaceCrossEncoder(model_name = model)

        self.top_n = top_n

        #self.reranker = CrossEncoderReranker(model = self.model, top_n = top_n )


    def rerank(self, chunks: list[sim_scores], query: str):
        if not chunks:
            return []

        scores = self.model.score(
            [
                (query, chunk.text) for chunk in chunks
            ]
        )

        rescored_chunks = zip(chunks, scores)

        sorted_restored_chunks = sorted(
            rescored_chunks,
            key = lambda x: x[1],
            reverse  = True
        )[: self.top_n]

        return sorted_restored_chunks

    def fused_rerank(self, chunks: list[sim_scores], query:str):

        pass

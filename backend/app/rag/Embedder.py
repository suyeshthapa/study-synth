from typing import Any

from pathlib import Path

import ollama
from langchain_classic.embeddings import CacheBackedEmbeddings
from langchain_classic.storage import LocalFileStore
from .Chunk import Chunk
from .Document import generate_hash
import chromadb


class Embedder:
    def __init__(self, model: str) -> None:
        
        self.model = model
        self.download_if_needed()

    def download_if_needed(self):
        local_models = set()
        for installed in ollama.list().models:
            # Ollama client versions expose the installed name as `model`;
            # accept `name` as well for compatibility with older responses.
            name = getattr(installed, "model", None) or getattr(installed, "name", None)
            if name:
                local_models.add(name)

        requested_names = {self.model}
        # Ollama treats an untagged model name as its `latest` tag.
        last_component = self.model.rsplit("/", 1)[-1]
        if ":" not in last_component:
            requested_names.add(f"{self.model}:latest")

        if not requested_names.intersection(local_models):
            ollama.pull(self.model)

    def embed_documents(self, texts: list[str]) -> Any:
        
        return [
            self.embed_query(txt)
            for txt in texts
        ]

    def embed_query(self, text: str) -> Any:
        
        return ollama.embed(model=self.model, input=text).embeddings[0]



class CachedEmbedder:

    def __init__(self, embedder: Embedder, cache_mode: str = "default"):


        self.cache_mode = cache_mode
        cache_root = Path(__file__).resolve().parent / "vector_db_cache" / "embedding_cache"
        cache_root.mkdir(parents=True, exist_ok=True)

        if (self.cache_mode == "LangChain"):
            self.cache_embedder: CacheBackedEmbeddings = CacheBackedEmbeddings.from_bytes_store(
              underlying_embeddings = embedder,
              doument_embedding_cache = LocalFileStore(cache_root / "langchain"),
              namespace = "nomic-embed-text",
              key_encoder = "sha256"
            )  

        else:

            self.embedder = embedder

            self.cache = chromadb.PersistentClient(path=str(cache_root / "chroma"))

    def embed_documents(self, texts: list[str], chunks: list[Chunk] ):

        embeddings = None

        if (self.mode == "LangChain"):

            embeddings = self.cache_embedder.embed_documents(texts)

            
        else:
            chunk_cache = self.cache.get_or_create_collection(
                name = "chromadb_chunk_cache"
            )

            embeddings = []


            for txt in texts:

                embedding_hash = generate_hash(txt)

                state = chunk_cache.get(
                    where =  {"chunk_hash":embedding_hash },
                    include = ["embeddings", "metadatas"]
                )


                if state["ids"]:

                    
                    embeddings.append(state["embeddings"][0])
                    
                    
                    continue

                    
                

                else:

                    embedding = self.embedder.embed_query(txt)

                    embeddings.append(embedding)

                    chunk_cache.upsert(
                        ids = [f"{self.embedder.model}:{embedding_hash}"],
                        embeddings = [embedding],
                        documents = [txt],
                        metadatas = {
                            "chunk_hash":embedding_hash
                        }

                    )


        return [
                        {
                            "id": f"{c.document_metadata.get('doc_id')}:{c.chunk_hash}",
                            "embedding": embedding
                        }

                        for embedding, c in zip(embeddings, chunks)
                    ]


    def embed_query(self, txt: str, chunk: Chunk):

        embedding = None

        if self.mode == "LangChain":

            embedding = self.cache_embedder.embed_query(txt)

        else:

            chunk_cache = self.cache.get_or_create_collection(
                            name = "chromadb_chunk_cache"
                        )

            embedding_hash = generate_hash(txt)
            
            state = chunk_cache.get(
                                where =  {"chunk_hash":embedding_hash },
                                include = ["embeddings"]
                            )
            
            if state["ids"]:
                                
                embedding = state["embeddings"][0]


            else:

                embedding = self.embedder.embed_query(txt)

                chunk_cache.upsert(
                                ids = [f"{self.embedder.model}:{embedding_hash}"],
                                embeddings = [embedding],
                                documents = [txt],
                                metadatas = {
                                    "chunk_hash":embedding_hash
                                }
            
                            )
            return {
                "id": f"{chunk.document_metadata.get('doc_id')}:{chunk.chunk_hash}",
                "embedding": embedding
            }


                










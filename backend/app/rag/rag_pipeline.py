from pathlib import Path
import os

from pydantic import BaseModel

from ..model.model import Model
from ..model.schema_router import TASK_ROUTER, TaskRouter
from ..schema import (
    FlashcardDeck,
    GeneratedNotes,
    GenericResponse,
    Assessment,
    MultiStepResponse,
    SchemaRouter,
    requires_context,
)
from .Chunk import Chunk, chunk_text
from .Embedder import CachedEmbedder, Embedder
from .Loader import load
from .VectorDB import VectorDB, sim_scores
from ..model.file_agent import loop_through_dir




class RAGPipeline:

    def __init__(
        self,
        chunk_size: int,
        chunk_overlap: int,
        top_k: int,
        embedding_model: str | None = None,
        chunking_mode: str = "basic",
        model_mode: str = "google-groq",
    ):

        self.top_k = top_k

        self.chunk_size = chunk_size

        self.chunk_overlap = chunk_overlap

        self.chunking_mode = chunking_mode

        self.model_mode = model_mode

        self.embedding_model = embedding_model or os.getenv(
            "RAG_EMBEDDING_MODEL",
            "hf.co/CompendiumLabs/bge-base-en-v1.5-gguf:Q4_K_M",
        )
        self.database: VectorDB | None = None
        self.embedder: Embedder | None = None
        self.cached_embedder: CachedEmbedder | None = None
        self.use_cached_embedder = os.getenv("RAG_USE_CACHED_EMBEDDER", "true").lower() in {
            "1", "true", "yes", "on"
        }


    def _ensure_retrieval(self) -> None:
        """Initialize vector search only when a document source is requested."""
        if self.database is None:
            self.database = VectorDB()
        if self.embedder is None:
            self.embedder = Embedder(self.embedding_model)
        if self.use_cached_embedder and self.cached_embedder is None:
            self.cached_embedder = CachedEmbedder(self.embedder)
            # CachedEmbedder currently reads `mode` after accepting `cache_mode`.
            self.cached_embedder.mode = self.cached_embedder.cache_mode





    def context(self, file_path: str, user_id: int) -> str:



        self._ensure_retrieval()
        assert self.database is not None
        assert self.embedder is not None

        doc = load(file_path)

        collection = self.database.get_or_create_db_for_user(user_id)

        existing = collection.get(
            where = {"doc_text_id": doc.doc_text_id},
            include = [],            
            limit = 1
        )

        if (existing["ids"]):

            return doc.doc_id

        chunks = chunk_text(
            doc, self.chunk_size, self.chunk_overlap, mode=self.chunking_mode
        )

        texts = [chunk.text for chunk in chunks]
        if self.use_cached_embedder:
            assert self.cached_embedder is not None
            cached_embeddings = self.cached_embedder.embed_documents(texts, chunks)
            new_ids = [item["id"] for item in cached_embeddings]
            embeddings = [item["embedding"] for item in cached_embeddings]
        else:
            embeddings = self.embedder.embed_documents(texts)
            new_ids = [
                f"{chunk.document_metadata.get('doc_id')}:{chunk.chunk_hash}"
                for chunk in chunks
            ]

        self.database.add(user_id, doc.doc_id, new_ids, chunks, embeddings)

        return doc.doc_id


    def provide_context(self, question: str, user_id: int, document_id: str):

        self._ensure_retrieval()
        assert self.database is not None
        assert self.embedder is not None

        quest_embedding = self.embedder.embed_query(question)

        top_k_embeddings = self.database.sim_search(quest_embedding, self.top_k, document_id, user_id )

        return top_k_embeddings

    def _response_impl(
        self,
        context: str | None,
        model: str | Model,
        prompt: str,
        schema_type: type[BaseModel],
    ):

        model_instance = (
                    Model(mode=self.model_mode, model=model)
                    if isinstance(model, str)
                    else model
                )
        
        return model_instance.chat(prompt, context, schema_type)


    def generate_response_for_user(
        self,
        prompt: str,
        model: str | Model,
        user_id: int,
        document_id: str | None = None,
        source_context: str | None = None,
        schema_type: str | type[BaseModel] | None = None,
    ) -> GeneratedNotes | FlashcardDeck | GenericResponse | Assessment | MultiStepResponse:
        """Route a user's prompt and generate its schema-validated response.

        Topic-only requests can be generated without initializing ChromaDB or
        the Ollama embedding client. When a document is supplied, retrieval stays scoped to the
        authenticated user's collection and the requested document.
        """
        schema, response_content = self._resolve_schema(prompt, model, schema_type)

        context = source_context

      

        if context is None and document_id and requires_context(schema):
            retrieved_chunks = self.provide_context(prompt, user_id, document_id)
            context = "\n\n".join(chunk.text for chunk in retrieved_chunks)

        return self._response_impl(
            context, model, response_content.rewritten_prompt, schema
        )

    def _resolve_schema(
        self,
        prompt: str,
        model: str | Model,
        requested_schema: str | type[BaseModel] | None,
    ) -> tuple[type[BaseModel], SchemaRouter]:
        if requested_schema is None:
            return TaskRouter(
                provider=self.model_mode,
                model=model if isinstance(model, str) else getattr(model, "model_name", None),
            ).classify_and_rewrite_query(prompt)

        if isinstance(requested_schema, str):
            schema = next(
                (
                    candidate
                    for candidate in TASK_ROUTER.values()
                    if candidate.__name__ == requested_schema
                ),
                None,
            )
        elif isinstance(requested_schema, type) and issubclass(requested_schema, BaseModel):
            schema = (
                requested_schema
                if requested_schema in TASK_ROUTER.values()
                else None
            )
        else:
            schema = None
        if schema is None:
            raise ValueError(f"Unsupported response schema: {requested_schema}")

        router_name = next(
            name for name, candidate in TASK_ROUTER.items() if candidate is schema
        )
        return schema, SchemaRouter(
            schema_type=router_name,
            rewritten_prompt=prompt.strip(),
        )


    def generate_response_impl_at_doc_id(
        self,
        prompt: str,
        model: str | Model,
        user_id: int,
        document_id: str,
    ) -> GeneratedNotes | FlashcardDeck | GenericResponse | Assessment | MultiStepResponse:

        return self.generate_response_for_user(
            prompt=prompt,
            model=model,
            user_id=user_id,
            document_id=document_id,
        )

        

    def generate_response(
        self,
        model: str | Model,
        dir: str | Path,
        user_id: int,
        prompt: str,
        schema_type: str | type[BaseModel] | None = None,
    ):

        chunks: list[sim_scores] = []

        context = None

        schema, response_content = self._resolve_schema(prompt, model, schema_type)


        if requires_context(schema) or schema is GenericResponse:
            source_files = list(loop_through_dir(dir))
            
            if not source_files:
                raise ValueError("No supported source documents were found in your document library.")

            for file in source_files:
                doc_id = self.context(file, user_id)

                embeddings = self.provide_context(prompt, user_id, doc_id)

                chunks.extend(embeddings)

            top_k_chunk: list[sim_scores] = sorted(chunks, key = lambda x: x.score )[:self.top_k]

            # An empty but non-None context keeps the model's source-only policy
            # active when the files contain no relevant passages for this prompt.
            context = "\n\n".join(chunk.text for chunk in top_k_chunk)


        return self._response_impl(
            context, model, response_content.rewritten_prompt, schema
        )

        


def main():
    documents = Path(__file__).resolve().parent / "documents"
    pipeline = RAGPipeline(
        chunk_size=900,
        chunk_overlap=120,
        top_k=8,
        model_mode="google-groq",
    )
    #mode = ('google-groq'), model = 'openai/gpt-oss-120b'
    #, temperature = 0.2, max_output_tokens = 10000, thinking_level = "low"
    model = Model(mode="google-groq", model="openai/gpt-oss-120b" )
    document = documents / "colosseum.txt"
    user_id = 1
    prompts = [
        "Create three flashcards about the Colosseum's construction and history.",
        "Create three flashcards about the Colosseum's architecture and seating.",
        "Create three flashcards about events held at the Colosseum.",
        "How is the weather today",
        "Who is the Us president",
        "Was mike tyson a bigger star than michael jordan and why."
    ]
    document_id = pipeline.context(str(document), user_id=user_id)
    for prompt in prompts:
        print(f"\nPrompt: {prompt}")
        result = pipeline.generate_response_impl_at_doc_id(
            prompt=prompt,
            model=model,
            user_id=user_id,
            document_id=document_id
        )
        print(result.model_dump_json(indent=2), "\n\n")

        print("OTHER FILE OUTPUT \n\n")

        result_other = pipeline.generate_response(
            model = model,
            dir = documents,
            user_id = user_id,
            prompt = prompt
        )

        print(result_other.model_dump_json(indent = 4), "\n\n")


if __name__ == "__main__":
    main()

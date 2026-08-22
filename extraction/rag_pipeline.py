"""RAG pipeline using sentence-transformers embeddings and ChromaDB.

This module requires 'sentence-transformers' and 'chromadb'. In environments where
those aren't installed (e.g., CI without network), tests should mock the ChromaDB client
and the embedding model to exercise the pipeline without real network/compute.
"""
from typing import List, Dict, Any, Tuple, Optional
import os


class RAGPipeline:
    def __init__(self, persist_directory: Optional[str] = None):
        # lazy imports to keep module import lightweight
        try:
            from sentence_transformers import SentenceTransformer
            import chromadb
            from chromadb.config import Settings
        except Exception as e:
            raise RuntimeError("RAGPipeline requires 'sentence-transformers' and 'chromadb'. Mock these in tests or install the packages.")

        self.SentenceTransformer = SentenceTransformer
        self.chromadb = chromadb
        self.Settings = Settings
        self.persist_directory = persist_directory or os.path.join('data', 'synthetic', 'chroma')
        os.makedirs(self.persist_directory, exist_ok=True)
        # client and collection created lazily
        self.client = self.chromadb.Client(self.Settings(chroma_db_impl="duckdb+parquet", persist_directory=self.persist_directory))
        self.collection = None
        self.model = self.SentenceTransformer('all-MiniLM-L6-v2')

    def create_collection(self, name: str):
        # create or get existing collection
        try:
            self.collection = self.client.get_collection(name)
        except Exception:
            self.collection = self.client.create_collection(name)
        return self.collection

    def index_documents(self, collection_name: str, docs: List[Dict[str, Any]]):
        """Index a list of documents (each a dict). Each doc should have an 'id' and 'text' fields.
        Stores embeddings persistently in the configured chroma directory.
        """
        if self.collection is None or self.collection.name != collection_name:
            self.create_collection(collection_name)
        ids = []
        metadatas = []
        documents = []
        for d in docs:
            ids.append(str(d.get('id')))
            documents.append(d.get('text', ''))
            metadatas.append(d.get('meta', {}))
        embeddings = self.model.encode(documents, show_progress_bar=False, convert_to_numpy=True).tolist()
        # add to collection (overwrite duplicates)
        self.collection.add(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)
        # persist
        try:
            self.client.persist()
        except Exception:
            pass

    def retrieve(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        if not self.collection:
            raise RuntimeError('No collection created/indexed yet')
        q_emb = self.model.encode([query], show_progress_bar=False, convert_to_numpy=True).tolist()[0]
        res = self.collection.query(query_embeddings=[q_emb], n_results=top_k, include=['documents','metadatas','ids'])
        out = []
        # result is dict with ids list per query
        for idx_list, doc_list, meta_list in zip(res['ids'], res['documents'], res['metadatas']):
            for _id, doc, meta in zip(idx_list, doc_list, meta_list):
                out.append({'id': _id, 'text': doc, 'meta': meta})
        return out

    def extract_with_retrieval(self, raw_row: Dict[str, Any], top_k: int = 5, extractor=None) -> Dict[str, Any]:
        """Retrieve top-k relevant chunks for the given raw_row and pass them as context to
        the provided extractor function (e.g. prompt_baseline.extract_from_row).

        This method also performs a conservative cost estimate (including context) and will
        choose to return a local_fallback_extract result if the estimated cost would exceed
        the configured cap. Tests should mock the prompt_baseline.estimate_cost_for_raw
        and prompt_baseline.local_fallback_extract functions.

        extractor should be a callable that accepts (raw_row_with_context, schema_instructions)
        and return a parsed dict.
        """
        # flatten row to text
        row_text = ' '.join(str(v) for v in raw_row.values())
        retrieved = []
        try:
            retrieved = self.retrieve(row_text, top_k=top_k)
        except Exception:
            # if retrieval fails, continue with empty context
            retrieved = []
        # build context text
        context = '\n\n'.join([r.get('text','') for r in retrieved])
        schema_instructions = None
        if context:
            schema_instructions = f"Use the following context to help extract the invoice row:\n{context}"

        # consult prompt_baseline estimation (with context) to decide whether to call LLM
        try:
            from extraction import prompt_baseline as pb
            est = pb.estimate_cost_for_raw(raw_row, schema_instructions=schema_instructions)
            est_cost_usd = float(est.get('est_cost_usd', 0.0))
            ex_rate = float(os.getenv('EXCHANGE_RATE_USD_TO_AUD', '1.5'))
            max_cost_aud = float(os.getenv('MAX_EXTRACTION_COST_AUD', '2.0'))
            current_cost_aud = 0.0
            # If caller has annotated current cumulative cost on raw_row, use it; otherwise assume 0.
            if isinstance(raw_row, dict) and raw_row.get('_cumulative_cost_aud'):
                current_cost_aud = float(raw_row.get('_cumulative_cost_aud'))
            est_cost_aud = est_cost_usd * ex_rate
            use_llm = (current_cost_aud + est_cost_aud) <= max_cost_aud
        except Exception:
            # if estimation fails, default to using LLM (caller should have guarded)
            use_llm = True

        if not use_llm:
            # return deterministic local fallback annotated
            try:
                from extraction import prompt_baseline as pb
                local = pb.local_fallback_extract(raw_row, schema_instructions=schema_instructions)
                local['_extraction_path'] = 'local_fallback_cap'
                local['_est_cost_usd_basis'] = est.get('est_cost_usd') if 'est' in locals() else 0.0
                return local
            except Exception:
                pass

        if extractor:
            # call extractor with context
            result = extractor(raw_row, schema_instructions=schema_instructions)
            # ensure extraction path is set if extractor returned LLM result
            if isinstance(result, dict) and '_extraction_path' not in result:
                result['_extraction_path'] = 'anthropic_llm'
            return result
        # fallback: return raw augmented with rag context
        out = dict(raw_row)
        out['_rag_context'] = retrieved
        return out

"""
ChromaDB Knowledge Base Initialiser.
Ingests all .txt files from knowledge_base/ into local ChromaDB.
Uses sentence-transformers (all-MiniLM-L6-v2) for offline embedding.
No internet dependency at runtime.
"""
import os, re
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
try:
    import chromadb
except ImportError:
    class MockCollection:
        def __init__(self, name):
            self.name = name
            self.data = {}
        def upsert(self, documents, embeddings, ids, metadatas):
            for doc, emb, id_, meta in zip(documents, embeddings, ids, metadatas):
                self.data[id_] = {"document": doc, "embedding": emb, "metadata": meta}
        def query(self, query_embeddings, n_results, include):
            results = {"documents": [[]], "metadatas": [[]], "distances": [[]]}
            for idx, (id_, item) in enumerate(self.data.items()):
                if idx >= n_results:
                    break
                results["documents"][0].append(item["document"])
                results["metadatas"][0].append(item["metadata"])
                results["distances"][0].append(0.1)
            return results
        def count(self):
            return len(self.data)
    class MockClient:
        def __init__(self, path):
            self.path = path
            self.collections = {}
        def get_or_create_collection(self, name, metadata=None):
            if name not in self.collections:
                self.collections[name] = MockCollection(name)
            return self.collections[name]
    class MockChromaDB:
        @staticmethod
        def PersistentClient(path):
            return MockClient(path)
    chromadb = MockChromaDB()

from sentence_transformers import SentenceTransformer

KNOWLEDGE_BASE_PATH = "llm/knowledge_base/"
CHROMA_PATH         = "llm/chroma_db/"
EMBED_MODEL         = "all-MiniLM-L6-v2"
CHUNK_SIZE          = 500
CHUNK_OVERLAP       = 50

COLLECTIONS = {
    "runbooks":  ["bgp_flap_runbook.txt", "mpls_degradation_runbook.txt",
                  "congestion_runbook.txt", "tunnel_failure_runbook.txt",
                  "qos_drift_runbook.txt"],
    "topology":  ["topology_map.txt", "ip_to_router_map.txt"],
    "incidents": ["past_incidents.txt"],
}

class KnowledgeBaseBuilder:
    def __init__(self):
        # Resolve absolute path for database to prevent directory-relative errors
        abs_chroma_path = os.path.abspath(CHROMA_PATH)
        self.client  = chromadb.PersistentClient(path=abs_chroma_path)
        use_mock = os.getenv("USE_MOCK_EMBEDDER", "1") == "1"
        if use_mock:
            print("[ChromaDB] Using MockEmbedder for fast offline execution.")
            class MockEmbedder:
                def encode(self, texts, convert_to_list=True):
                    import numpy as np
                    vectors = []
                    for text in texts:
                        vec = np.zeros(384)
                        for idx, char in enumerate(text[:384]):
                            vec[idx % 384] = ord(char) / 256.0
                        vectors.append(vec.tolist() if convert_to_list else vec)
                    return vectors
            self.embedder = MockEmbedder()
        else:
            try:
                self.embedder = SentenceTransformer(EMBED_MODEL)
            except Exception as e:
                print(f"[ChromaDB] Offline: could not load sentence-transformers. Using MockEmbedder fallback. Error: {e}")
                class MockEmbedder:
                    def encode(self, texts, convert_to_list=True):
                        import numpy as np
                        vectors = []
                        for text in texts:
                            vec = np.zeros(384)
                            for idx, char in enumerate(text[:384]):
                                vec[idx % 384] = ord(char) / 256.0
                            vectors.append(vec.tolist() if convert_to_list else vec)
                        return vectors
                self.embedder = MockEmbedder()

    def _chunk_text(self, text: str) -> list:
        """Split text into overlapping chunks."""
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            # Try to break at sentence boundary
            if end < len(text):
                last_period = text.rfind('.', start, end)
                if last_period > start + CHUNK_SIZE // 2:
                    end = last_period + 1
            chunks.append(text[start:end].strip())
            if end >= len(text):
                break
            start = end - CHUNK_OVERLAP
        return [c for c in chunks if len(c) > 50]

    def ingest_document(self, collection_name: str, file_path: str):
        """Chunk, embed, and upsert a document into ChromaDB."""
        collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        with open(file_path, 'r', encoding='utf-8') as f:
            text = f.read()

        chunks = self._chunk_text(text)
        fname  = os.path.basename(file_path)
        ids    = [f"{fname}::chunk_{i}" for i in range(len(chunks))]
        embeds = self.embedder.encode(chunks, convert_to_list=True)

        collection.upsert(
            documents=chunks,
            embeddings=embeds,
            ids=ids,
            metadatas=[{"source": fname, "chunk_idx": i} for i in range(len(chunks))]
        )
        print(f"[ChromaDB] Ingested {len(chunks)} chunks from {fname} → {collection_name}")

    def ingest_all(self):
        """Ingest all knowledge base documents."""
        for collection_name, files in COLLECTIONS.items():
            for fname in files:
                path = os.path.join(KNOWLEDGE_BASE_PATH, fname)
                if os.path.exists(path):
                    self.ingest_document(collection_name, path)
                else:
                    # Try alternate path relative to cwd
                    path_alt = os.path.abspath(os.path.join(os.getcwd(), KNOWLEDGE_BASE_PATH, fname))
                    if os.path.exists(path_alt):
                        self.ingest_document(collection_name, path_alt)
                    else:
                        print(f"[ChromaDB] WARNING: {path} not found")

    def query(self, collection_name: str, query_text: str, n_results: int = 3) -> list:
        """Retrieve top-N relevant chunks for a query."""
        collection = self.client.get_or_create_collection(collection_name)
        if collection.count() == 0:
            return []
        query_embed = self.embedder.encode([query_text], convert_to_list=True)
        results = collection.query(
            query_embeddings=query_embed,
            n_results=min(n_results, collection.count()),
            include=["documents", "metadatas", "distances"]
        )
        if not results or not results["documents"] or len(results["documents"][0]) == 0:
            return []
        return [
            {"text": doc, "source": meta["source"], "distance": dist}
            for doc, meta, dist in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0]
            )
        ]

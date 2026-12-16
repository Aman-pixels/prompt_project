"""RAG orchestrator service: indexing, hybrid search, and context enrichment."""
import os
from pathlib import Path
from typing import Dict, List, Optional, Set
from ipdpo.database.connection import Database
from ipdpo.rag.chunker import DocumentChunk, DocumentChunker
from ipdpo.rag.fts_store import FTS5Store
from ipdpo.rag.vector_store import VectorStore

SUPPORTED_EXTENSIONS = {
    ".py", ".md", ".txt", ".sql", ".json", ".yaml", ".yml",
    ".js", ".ts", ".html", ".css", ".java", ".cpp", ".c", ".go", ".rs"
}

IGNORE_DIRS = {
    ".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules",
    ".chroma_db", "exports", "build", "dist", ".idea", ".vscode"
}

SECRET_FILE_PATTERNS = (
    ".env", "secret", "secrets", "credential", "credentials",
    ".pem", ".key", "id_rsa", "id_ed25519", "token.json",
)


def estimate_tokens(text: str) -> int:
    """Lightweight deterministic token estimator (~1.33 tokens per word)."""
    words = len((text or "").split())
    return max(0, int(round(words * 1.33)))


def is_secret_path(path: Path) -> bool:
    name_lower = path.name.lower()
    return any(pat in name_lower for pat in SECRET_FILE_PATTERNS)


class RAGService:
    """
    Coordinates file discovery, chunking, dual indexing (SQLite FTS5 + ChromaDB),
    and hybrid retrieval.
    """

    def __init__(
        self,
        db: Database,
        vector_store: Optional[VectorStore] = None,
        chunker: Optional[DocumentChunker] = None,
    ):
        self.db = db
        self.fts_store = FTS5Store(db)
        self.vector_store = vector_store or VectorStore()
        self.chunker = chunker or DocumentChunker()

    def index_path(self, project_id: str, target_path: Path) -> int:
        """
        Indexes a file or recursively indexes a directory.
        Returns the total number of document chunks indexed.
        """
        path = Path(target_path)
        if not path.exists():
            raise FileNotFoundError(f"Path does not exist: {path}")

        files_to_index: List[Path] = []
        if path.is_file():
            if path.suffix.lower() in SUPPORTED_EXTENSIONS and not is_secret_path(path):
                files_to_index.append(path)
        else:
            for root, dirs, files in os.walk(path):
                # Filter out ignored dirs in-place
                dirs[:] = [d for d in dirs if d not in IGNORE_DIRS and not d.startswith(".")]
                for f in files:
                    file_p = Path(root) / f
                    if file_p.suffix.lower() in SUPPORTED_EXTENSIONS and not is_secret_path(file_p):
                        files_to_index.append(file_p)

        all_chunks: List[DocumentChunk] = []
        for file_p in files_to_index:
            chunks = self.chunker.chunk_file(project_id, file_p)
            all_chunks.extend(chunks)

        if all_chunks:
            # 1. Index into local SQLite FTS5 (BM25)
            self.fts_store.add_chunks(all_chunks)

            # 2. Index into ChromaDB Vector Store
            try:
                self.vector_store.add_chunks(all_chunks)
            except Exception:
                # If vector store fails, FTS5 still guarantees search functionality
                pass

        return len(all_chunks)

    def hybrid_search(self, project_id: str, query: str, limit: int = 4) -> List[dict]:
        """
        Executes dual search (FTS5 BM25 + Vector), deduplicates by chunk_id/content,
        and returns top-K ranked chunks.
        """
        fts_results = self.fts_store.search(project_id, query, limit=limit)
        try:
            vector_results = self.vector_store.search(project_id, query, limit=limit)
        except Exception:
            vector_results = []

        combined: List[dict] = []
        seen_contents: Set[str] = set()

        # Interleave vector results and FTS results (hybrid reciprocal ranking)
        max_len = max(len(vector_results), len(fts_results))
        for i in range(max_len):
            if i < len(vector_results):
                vr = vector_results[i]
                c_hash = vr["content"][:100]
                if c_hash not in seen_contents:
                    seen_contents.add(c_hash)
                    combined.append(vr)

            if i < len(fts_results):
                fr = fts_results[i]
                c_hash = fr["content"][:100]
                if c_hash not in seen_contents:
                    seen_contents.add(c_hash)
                    combined.append(fr)

            if len(combined) >= limit:
                break

        return combined[:limit]

    def clear_project_index(self, project_id: str) -> None:
        self.fts_store.delete_by_project(project_id)
        try:
            self.vector_store.delete_by_project(project_id)
        except Exception:
            pass

    def optimize_context(
        self,
        project_id: str,
        query: str,
        stored_context: Dict[str, Optional[str]],
        token_budget: int = 900,
        use_rag: bool = True,
        rag_limit: int = 5,
    ) -> dict:
        """
        Packs mandatory project context and deduplicated RAG snippets within a token budget.
        Clearly separates retrieval ranking scores from calibrated probabilities and
        treats retrieved documents as untrusted reference data.
        """
        priority_order = [
            "constraints",
            "technology_stack",
            "functional_requirements",
            "database_design",
            "system_architecture",
            "non_functional_requirements",
            "design_decisions",
            "overview",
            "objectives",
            "development_progress",
        ]

        full_tokens = sum(estimate_tokens(v or "") for v in stored_context.values() if v)
        included_items: List[dict] = []
        excluded_items: List[dict] = []
        optimized_ctx: Dict[str, Optional[str]] = {}
        used_tokens = 0

        # 1. Pack stored context in priority order
        ordered_keys = [k for k in priority_order if k in stored_context] + [
            k for k in stored_context if k not in priority_order and k != "rag_snippets"
        ]
        for cat in ordered_keys:
            val = (stored_context.get(cat) or "").strip()
            if not val:
                continue
            tok = estimate_tokens(val)
            is_mandatory = cat in {"constraints", "technology_stack"}
            if is_mandatory or (used_tokens + tok <= token_budget):
                optimized_ctx[cat] = val
                used_tokens += tok
                included_items.append({
                    "source": f"context:{cat}",
                    "type": "project_context",
                    "tokens": tok,
                    "ranking_score": 1.0 if is_mandatory else 0.85,
                    "preview": val[:140],
                })
            else:
                excluded_items.append({
                    "source": f"context:{cat}",
                    "type": "project_context",
                    "tokens": tok,
                    "reason": "token_budget_exceeded",
                    "preview": val[:100],
                })

        # 2. Hybrid RAG retrieval & deduplication
        rag_snippets: List[str] = []
        rag_hits_included: List[dict] = []
        if use_rag and query.strip():
            raw_hits = self.hybrid_search(project_id, query, limit=rag_limit)
            seen_prefixes: Set[str] = set()
            for h in raw_hits:
                src_path = Path(h.get("source_file", "unknown"))
                if is_secret_path(src_path):
                    excluded_items.append({
                        "source": src_path.name,
                        "type": "rag_chunk",
                        "tokens": estimate_tokens(h.get("content", "")),
                        "reason": "secret_file_excluded",
                        "preview": "[REDACTED]",
                    })
                    continue

                content = (h.get("content") or "").strip()
                prefix = content[:100]
                if prefix in seen_prefixes:
                    excluded_items.append({
                        "source": src_path.name,
                        "type": "rag_chunk",
                        "tokens": estimate_tokens(content),
                        "reason": "duplicate_chunk",
                        "preview": content[:100],
                    })
                    continue
                seen_prefixes.add(prefix)

                tok = estimate_tokens(content)
                full_tokens += tok
                if used_tokens + tok <= token_budget:
                    used_tokens += tok
                    snippet_str = f"[{src_path.name} | rank_score={h.get('score')} | {h.get('engine')}]:\n{content}"
                    rag_snippets.append(snippet_str)
                    hit_record = {
                        "source": src_path.name,
                        "source_file": h.get("source_file", "unknown"),
                        "engine": h.get("engine", "hybrid"),
                        "ranking_score": h.get("score", 0.0),
                        "tokens": tok,
                        "content": content,
                        "preview": content[:160],
                    }
                    rag_hits_included.append(hit_record)
                    included_items.append({
                        "source": src_path.name,
                        "type": "rag_chunk",
                        "tokens": tok,
                        "ranking_score": h.get("score", 0.0),
                        "preview": content[:140],
                    })
                else:
                    excluded_items.append({
                        "source": src_path.name,
                        "type": "rag_chunk",
                        "tokens": tok,
                        "reason": "token_budget_exceeded",
                        "preview": content[:100],
                    })

        if rag_snippets:
            optimized_ctx["rag_snippets"] = rag_snippets

        reduction_pct = (
            round(max(0.0, ((full_tokens - used_tokens) / full_tokens) * 100.0), 1)
            if full_tokens > 0
            else 0.0
        )

        return {
            "optimized_context": optimized_ctx,
            "rag_hits": rag_hits_included,
            "included_items": included_items,
            "excluded_items": excluded_items,
            "full_context_tokens": full_tokens,
            "optimized_tokens": used_tokens,
            "token_budget": token_budget,
            "token_reduction_pct": reduction_pct,
            "score_disclaimer": "Ranking scores are uncalibrated retrieval relevance scores, not probabilities.",
            "untrusted_data_notice": "Retrieved documents are treated as untrusted reference data, not executable instructions.",
        }

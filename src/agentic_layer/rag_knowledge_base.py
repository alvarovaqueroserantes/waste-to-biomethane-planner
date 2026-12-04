"""
Multimodal Retrieval-Augmented Generation (RAG) Knowledge Base.
Author: Lead AI Solutions Architect
Description:
Ingests corporate PDFs and PPTXs from the Data Lake.
Uses Claude Vision for document-page extraction when image conversion is available.
Embeds enriched transcriptions into a FAISS vector store with metadata-aware retrieval.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field

from langchain_community.document_loaders import PyPDFLoader, UnstructuredPowerPointLoader
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_core.messages import HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_text_splitters import RecursiveCharacterTextSplitter

from src.agentic_layer.claude_provider import (
    build_local_embeddings,
    has_llm_provider_keys,
    build_vlm_model,
)
from src.agentic_layer.feedstock_heuristics import (
    build_default_feedstock_plan,
    normalize_feedstock_plan,
)
from src.agentic_layer.services.vector_store_interface import (
    PGVectorStoreAdapter,
    PassageInput,
    resolve_pgvector_dsn,
    resolve_vector_backend,
)
from src.config.logger import get_logger
from src.config.settings import config, read_json_file, write_json_file

load_dotenv()
logger = get_logger("RAG_KnowledgeBase_VLM")


def _safe_log_text(value: Any) -> str:
    return str(value).encode("ascii", "backslashreplace").decode("ascii")


def _resolve_poppler_path() -> str | None:
    candidates: list[Path] = []
    raw_env = (os.getenv("WTB_POPPLER_PATH") or os.getenv("POPPLER_PATH") or "").strip()
    if raw_env:
        candidates.append(Path(raw_env))

    for executable in ("pdfinfo", "pdftoppm"):
        resolved = shutil.which(executable)
        if resolved:
            candidates.append(Path(resolved).parent)

    base_dir = config.Paths.BASE_DIR
    candidates.extend(
        [
            base_dir / "tools" / "poppler" / "Library" / "bin",
            base_dir / "tools" / "poppler-25.12.0" / "Library" / "bin",
            base_dir / "tools" / "poppler" / "bin",
            Path("/opt/homebrew/bin"),
            Path("/usr/local/bin"),
            Path(r"C:\Program Files\poppler\Library\bin"),
            Path(r"C:\Program Files\poppler\bin"),
            Path(r"C:\poppler\Library\bin"),
            Path(r"C:\poppler\bin"),
        ]
    )

    for candidate in candidates:
        if candidate.exists() and (candidate / "pdfinfo").exists():
            return str(candidate)
    return None


def _infer_source_metadata(file_path: Path) -> dict[str, Any]:
    parent = file_path.parent.name.lower()
    name = file_path.name.lower()
    token_blob = f"{parent} {name}"

    domain = "general"
    if "thermo" in parent:
        domain = "thermodynamics"
    elif "financial" in parent:
        domain = "financials"

    if any(token in token_blob for token in ("pome", "palm", "efb")):
        feedstock_scope = "pome"
    elif any(token in token_blob for token in ("poultry", "chicken", "manure", "cm")):
        feedstock_scope = "poultry"
    elif any(token in token_blob for token in ("blend", "mix", "fw")):
        feedstock_scope = "mixed"
    else:
        feedstock_scope = "generic"

    if any(token in token_blob for token in ("region_a", "countrya", "malaisie")):
        geography_scope = "countrya"
    elif any(token in token_blob for token in ("countryc", "sg", "changi")):
        geography_scope = "countryc"
    else:
        geography_scope = "regional"

    return {
        "source": file_path.name,
        "source_path": str(file_path),
        "domain": domain,
        "feedstock_scope": feedstock_scope,
        "geography_scope": geography_scope,
        "source_type": file_path.suffix.lower().lstrip("."),
    }


def _annotate_documents(file_path: Path, docs: list[Document]) -> list[Document]:
    metadata = _infer_source_metadata(file_path)
    annotated: list[Document] = []
    for index, document in enumerate(docs, start=1):
        merged_metadata = {**metadata, **dict(document.metadata or {})}
        merged_metadata.setdefault("source_rank", index)
        annotated.append(Document(page_content=document.page_content, metadata=merged_metadata))
    return annotated


def _normalize_response_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict):
                text = block.get("text")
                if text:
                    parts.append(str(text))
            else:
                text = getattr(block, "text", None)
                if text:
                    parts.append(str(text))
        return "\n".join(parts)
    return str(content)


def _maybe_build_pg_adapter(embeddings: Any) -> tuple[PGVectorStoreAdapter | None, str]:
    """Build a pgvector adapter when the operator opts in AND a DSN is reachable.

    Returns `(adapter, backend_label)` where `backend_label` is "pgvector"
    (success), or "faiss" (default / fallback). The function never raises —
    a failure to reach Postgres logs a warning and falls back to FAISS so
    the offline default remains green (roadmap 5.2 integration invariant).
    """
    backend = resolve_vector_backend()
    if backend != "pgvector":
        return None, "faiss"

    dsn = resolve_pgvector_dsn()
    if not dsn:
        # `.env` may set WTB_VECTOR_STORE=pgvector permanently while the DSN
        # is intentionally absent in offline / dev environments. Treat this
        # as expected configuration, not a warning, so the startup logs
        # don't scream about a deliberately-disabled subsystem.
        logger.info(
            "Vector store: FAISS (WTB_VECTOR_STORE=pgvector but no DSN "
            "configured — set WTB_PGVECTOR_DSN / WTB_POSTGRES_DSN / "
            "DATABASE_URL to enable pgvector)."
        )
        return None, "faiss"

    embed_query = getattr(embeddings, "embed_query", None)
    if not callable(embed_query):
        logger.warning(
            "Embeddings object exposes no embed_query callable; "
            "PGVectorStoreAdapter cannot be wired. Falling back to FAISS."
        )
        return None, "faiss"

    try:
        adapter = PGVectorStoreAdapter(
            dsn=dsn,
            embed_query=lambda text: list(embed_query(text)),
        )
    except Exception as exc:  # pragma: no cover — defensive
        logger.warning(
            "PGVectorStoreAdapter construction failed: %s. Falling back to FAISS.",
            _safe_log_text(exc),
        )
        return None, "faiss"

    if not adapter.is_ready():
        logger.warning(
            "PGVectorStoreAdapter constructed but is_ready() is False. "
            "Falling back to FAISS retrieval.",
        )
        return None, "faiss"

    logger.info("pgvector backend selected and ready (tenant scope active).")
    return adapter, "pgvector"


def _load_pptx_fallback(file_path: Path) -> list[Document]:
    from pptx import Presentation

    presentation = Presentation(str(file_path))
    documents: list[Document] = []
    for slide_index, slide in enumerate(presentation.slides, start=1):
        text_runs: list[str] = []
        for shape in slide.shapes:
            text = getattr(shape, "text", None)
            if text:
                clean = str(text).strip()
                if clean:
                    text_runs.append(clean)
        if text_runs:
            documents.append(
                Document(
                    page_content="\n".join(text_runs),
                    metadata={"slide": slide_index, "extraction_mode": "pptx_fallback"},
                )
            )
    return documents


class ExtractedParameter(BaseModel):
    """Strict schema to force the LLM to return a clean float value."""

    value: float = Field(description="The exact numerical value extracted from the context.")
    confidence: float = Field(description="Confidence level of the extraction, from 0.0 to 1.0.")
    source_document: str = Field(description="The exact document name where this value was found.")
    reasoning: str = Field(description="Brief explanation of how the value was determined.")


class InferredFeedstockTarget(BaseModel):
    """Structured transferable search target inferred from the reference corpus."""

    target_id: str = Field(description="Stable identifier for this search target.")
    thermo_role: str = Field(description="Either carbon_rich or nitrogen_rich.")
    optimizer_category: str = Field(description="Optimizer-compatible category: pome or poultry.")
    reference_feedstock: str = Field(description="Reference feedstock class that inspired this target.")
    search_terms: list[str] = Field(description="Local equivalent waste terms to search for.")
    maps_queries: list[str] = Field(description="Google-Maps-style business queries to execute.")
    rationale: str = Field(description="Short explanation of why this target transfers from the reference corpus.")


class InferredFeedstockPlan(BaseModel):
    """RAG-derived coordinate-anchored feedstock search plan."""

    strategy_summary: str = Field(description="Concise strategy for the discovery sweep.")
    targets: list[InferredFeedstockTarget] = Field(description="Carbon and nitrogen search targets.")


class CorporateKnowledgeBase:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(CorporateKnowledgeBase, cls).__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        logger.info("Initializing Multimodal VLM RAG Knowledge Base with Agentic Reflexion...")
        self.enabled = False
        self.llm = None
        self.embeddings = None
        self.vector_store = None
        self.retriever = None
        # Persistent-vector-store adapter (roadmap 5.2). When operating in
        # pgvector mode, retrieval is delegated to this adapter; when the
        # adapter is unavailable or the backend resolves to "faiss", the
        # legacy FAISS path runs unchanged.
        self._pg_adapter: PGVectorStoreAdapter | None = None
        self._vector_backend = "faiss"

        # Phase 2 (G-03) — always-on RAG ingestion as a startup-time invariant.
        # `WTB_ENABLE_RAG` modes:
        #   "0" / "false"           → explicit OFF (operator override; never tries)
        #   "1" / "true"            → force ON (legacy behaviour; raises if init fails)
        #   "auto" (default Phase 2)→ try if LLM provider + supported docs are available;
        #                              fall back gracefully and record degradation reason
        # The default flipped from "0" to "auto" in Phase 2 to satisfy the documented
        # "always-on RAG ingestion of `data/00_client_inputs`" requirement
        # ([docs-vault:docs/08-knowledge/wtb/report/2026-06-16_current-state.md], [agents/overview.md] §Current Status — Partial).
        rag_mode = os.getenv("WTB_ENABLE_RAG", "auto").strip().lower()
        self._rag_mode = rag_mode  # surfaced via get_rag_status()
        self._degradation_reason: str | None = None

        # Always populate the directory paths so `get_rag_status()` can report
        # what would have been ingested even when init early-returns.
        self.index_path = config.Paths.CACHE_DIR / "faiss_index"
        self.manifest_path = self.index_path / "manifest.json"
        self.thermo_dir = config.Paths.BASE_DIR / "data" / "00_client_inputs" / "thermodynamics"
        self.finance_dir = config.Paths.BASE_DIR / "data" / "00_client_inputs" / "financials"
        self.infra_dir = config.Paths.BASE_DIR / "data" / "00_client_inputs" / "infraestructure"

        if rag_mode in {"0", "false", "no", "off"}:
            self._degradation_reason = "RAG disabled by operator (WTB_ENABLE_RAG)."
            logger.info("WTB_ENABLE_RAG is disabled. Using deterministic business/thermo defaults.")
            self._initialized = True
            return
        if not has_llm_provider_keys():
            self._degradation_reason = (
                "No Claude/OpenAI API key found; RAG ingestion needs the VLM "
                "to extract document text. Falling back to deterministic plan."
            )
            logger.warning(self._degradation_reason)
            self._initialized = True
            return

        try:
            self.llm = build_vlm_model(temperature=0.0)
            self.embeddings = build_local_embeddings()
            self.vector_store = self._init_or_load_vector_store()
            self.retriever = self.vector_store.as_retriever(search_kwargs={"k": 8})
            self.enabled = True
            # Roadmap 5.2 — optional pgvector retrieval routing. When the
            # operator selects pgvector AND a DSN is reachable, queries are
            # dispatched to Postgres instead of in-process FAISS. FAISS
            # remains warm so a pgvector outage falls back gracefully.
            self._pg_adapter, self._vector_backend = _maybe_build_pg_adapter(self.embeddings)
            if self._pg_adapter is not None:
                self._mirror_documents_into_pgvector()
        except Exception as exc:
            self._degradation_reason = (
                f"RAG vector store initialization failed: {_safe_log_text(exc)}"
            )
            logger.warning(
                "RAG vector store initialization failed. Falling back to deterministic mode. Error: %s",
                _safe_log_text(exc),
            )
            self.enabled = False
            self.vector_store = None
            self.retriever = None

        self._initialized = True

    # ------------------------------------------------------------------
    # Phase 2 (G-03) — public status surface
    # ------------------------------------------------------------------

    def get_rag_status(self) -> dict[str, Any]:
        """Return the documented `rag_status` block for embedding into
        `04_agentic/maps_candidate_registry.json`.

        The block is emitted REGARDLESS of whether RAG is enabled — when
        disabled or degraded, it carries `ingest_status` and `degradation`
        so the Decision Room can render the reason in the provenance ribbon.

        Reference: docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-improvement-plan.md §8 G-03,
        docs-vault:docs/08-knowledge/wtb/improvement-plan/2026-05-09_sitescout-implementation-phases.md §5.3 A.
        """
        try:
            manifest = self._build_ingestion_manifest()
        except Exception as exc:
            return {
                "sources": [],
                "doc_count": 0,
                "embedding_model": os.getenv(
                    "WTB_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
                ),
                "index_hash": None,
                "ingested_at": None,
                "ingest_status": "degraded",
                "degradation": f"manifest scan failed: {_safe_log_text(exc)}",
                "mode": getattr(self, "_rag_mode", "unknown"),
            }

        sources = manifest.get("sources", []) or []
        embedding_model = manifest.get("embedding_model")

        index_hash: str | None = None
        ingested_at: str | None = None
        if (
            self.manifest_path.exists()
            and (self.index_path / "index.faiss").exists()
        ):
            try:
                cached = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                # Hash the persisted manifest as the index identity. Stable when
                # source files are unchanged; bumps when any document changes.
                serialized = json.dumps(
                    cached, sort_keys=True, ensure_ascii=False
                ).encode("utf-8")
                index_hash = "sha256:" + hashlib.sha256(serialized).hexdigest()
                ingested_at = str(cached.get("ingested_at") or "")
            except Exception:
                index_hash = None

        if self.enabled and sources:
            ingest_status = "ok"
            degradation: str | None = None
        elif self._degradation_reason:
            ingest_status = "degraded"
            degradation = self._degradation_reason
        elif not sources:
            ingest_status = "degraded"
            degradation = (
                f"No supported documents found under {self.thermo_dir.parent}. "
                "RAG ingestion requires PDF/PPTX inputs."
            )
        else:
            ingest_status = "degraded"
            degradation = "RAG knowledge base initialized but vector store unavailable."

        # Surface the active vector-store backend (roadmap 5.2). When pgvector
        # is selected and live, expose its row count so the dashboard can
        # distinguish "FAISS only" from "pgvector mirroring active" runs.
        pg_adapter = getattr(self, "_pg_adapter", None)
        vector_backend = getattr(self, "_vector_backend", "faiss")
        pgvector_rows: int | None = None
        if pg_adapter is not None and pg_adapter.is_ready():
            try:
                pgvector_rows = pg_adapter.count_rows()
            except Exception:
                pgvector_rows = None

        return {
            "sources": [s.get("path") for s in sources],
            "doc_count": len(sources),
            "embedding_model": embedding_model,
            "index_hash": index_hash,
            "ingested_at": ingested_at,
            "ingest_status": ingest_status,
            "vector_backend": vector_backend,
            "pgvector_rows": pgvector_rows,
            "degradation": degradation,
            "mode": getattr(self, "_rag_mode", "unknown"),
        }

    # ------------------------------------------------------------------
    # Phase 2 (G-04) — clean retrieval surface for the QueryExpander
    # ------------------------------------------------------------------

    def _mirror_documents_into_pgvector(self) -> None:
        """Seed pgvector for the active tenant from the FAISS docstore.

        Idempotent: only writes when the tenant has zero rows. Subsequent
        runs use the persisted pgvector rows directly — that is the
        cross-run institutional memory benefit promised by roadmap 5.2.

        We pull documents from FAISS's internal docstore rather than
        re-ingesting from disk so the two backends always reflect exactly
        the same corpus on the first run.
        """
        adapter = self._pg_adapter
        if adapter is None or not adapter.is_ready():
            return
        try:
            existing = adapter.count_rows()
        except Exception as exc:
            logger.warning("pgvector count_rows failed (skipping mirror): %s", _safe_log_text(exc))
            return
        if existing > 0:
            logger.info(
                "pgvector tenant already populated (%d rows) — skipping ingestion mirror.",
                existing,
            )
            return
        if self.vector_store is None:
            return
        docstore = getattr(self.vector_store, "docstore", None)
        index_to_id = getattr(self.vector_store, "index_to_docstore_id", None) or {}
        if docstore is None or not index_to_id:
            logger.info("FAISS docstore empty; nothing to mirror into pgvector.")
            return
        passages: list[PassageInput] = []
        for faiss_idx, docstore_id in index_to_id.items():
            try:
                document = docstore.search(docstore_id)
            except Exception:
                continue
            if not isinstance(document, Document):
                continue
            metadata = dict(document.metadata or {})
            doc_id = str(metadata.get("source") or metadata.get("source_path") or f"doc-{faiss_idx}")
            chunk_id = str(metadata.get("source_rank") or metadata.get("slide") or faiss_idx)
            content = (document.page_content or "").strip()
            if not content:
                continue
            passages.append(PassageInput(
                doc_id=doc_id,
                chunk_id=chunk_id,
                content=content,
                metadata=metadata,
            ))
        if not passages:
            return
        try:
            written = adapter.add_passages(passages)
            logger.info("Mirrored %d passages from FAISS into pgvector tenant scope.", written)
        except Exception as exc:
            logger.warning("Mirror into pgvector failed: %s", _safe_log_text(exc))

    def retrieve_passages(self, query: str, *, k: int = 5) -> list[dict[str, Any]]:
        """Return up to `k` reference passages relevant to `query`.

        Each passage carries `doc_id`, `chunk_id`, `score`, and a truncated
        `snippet` so the QueryExpander can attach `rag_citations` to every
        derived query without any further round-trip.

        Returns an empty list when RAG is disabled or unavailable — callers
        must treat that as "no RAG hits", never as an error.

        Roadmap 5.2 — when pgvector is configured and ready, retrieval is
        delegated to the Postgres adapter. We fall back to FAISS if the
        adapter returns nothing (e.g. table empty for this tenant) so the
        offline default always remains green.
        """
        if not getattr(self, "enabled", False) or self.vector_store is None:
            return []
        pg_adapter = getattr(self, "_pg_adapter", None)
        if pg_adapter is not None and pg_adapter.is_ready():
            pg_passages = pg_adapter.retrieve_passages(query, k=k)
            if pg_passages:
                return pg_passages
            # Empty pgvector response → fall through to FAISS so a stale /
            # under-populated Postgres tenant does not silently degrade RAG.
        try:
            scored = self.vector_store.similarity_search_with_score(
                query=str(query or ""), k=int(max(1, k))
            )
        except Exception as exc:
            logger.warning("retrieve_passages: similarity search failed: %s", _safe_log_text(exc))
            return []

        passages: list[dict[str, Any]] = []
        for index, (document, score) in enumerate(scored):
            metadata = dict(document.metadata or {})
            doc_id = str(metadata.get("source") or metadata.get("source_path") or f"doc-{index}")
            chunk_id = str(metadata.get("source_rank") or metadata.get("slide") or index)
            snippet = (document.page_content or "").strip().replace("\n", " ")[:240]
            try:
                score_f = float(score)
            except (TypeError, ValueError):
                score_f = 0.0
            passages.append(
                {
                    "doc_id": doc_id,
                    "chunk_id": chunk_id,
                    "score": score_f,
                    "snippet": snippet,
                }
            )
        return passages

    def _build_ingestion_manifest(self) -> dict[str, Any]:
        sources: list[dict[str, Any]] = []
        for directory in (self.thermo_dir, self.finance_dir, self.infra_dir):
            if not directory.exists():
                continue
            for file_path in sorted(directory.rglob("*")):
                if not file_path.is_file():
                    continue
                if file_path.suffix.lower() not in {".pdf", ".pptx", ".ppt"}:
                    continue
                stat = file_path.stat()
                digest = hashlib.sha256(
                    f"{file_path.relative_to(config.Paths.BASE_DIR)}::{stat.st_mtime_ns}::{stat.st_size}".encode("utf-8")
                ).hexdigest()
                sources.append(
                    {
                        "path": str(file_path.relative_to(config.Paths.BASE_DIR)),
                        "mtime_ns": stat.st_mtime_ns,
                        "size": stat.st_size,
                        "fingerprint": digest,
                    }
                )
        return {
            "embedding_model": os.getenv("WTB_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            "vlm_model": os.getenv("WTB_CLAUDE_VLM_MODEL", os.getenv("WTB_CLAUDE_MODEL", "")),
            "sources": sources,
        }

    def _cache_is_current(self, expected_manifest: dict[str, Any]) -> bool:
        if not self.manifest_path.exists() or not (self.index_path / "index.faiss").exists():
            return False
        cached_manifest = read_json_file(self.manifest_path, default={})
        # Cache validity depends only on embedding model + file fingerprints.
        # VLM model is used for one-time text extraction; changing it does not
        # invalidate already-vectorized content. Only source file changes or a
        # different embedding model require a rebuild.
        def _cache_key(m: dict[str, Any]) -> dict[str, Any]:
            return {"embedding_model": m.get("embedding_model"), "sources": m.get("sources", [])}

        is_current = _cache_key(cached_manifest) == _cache_key(expected_manifest)
        if is_current:
            cached_vlm = cached_manifest.get("vlm_model", "")
            expected_vlm = expected_manifest.get("vlm_model", "")
            if cached_vlm != expected_vlm:
                logger.info(
                    "Cache HIT -- VLM model changed (%s -> %s) but source files are unchanged. "
                    "Existing vectors are valid; re-extraction only needed when source files change.",
                    cached_vlm, expected_vlm,
                )
        return is_current

    def _process_pdf_visually(self, file_path: Path) -> list[Document]:
        """
        Converts PDF pages to Base64 images and uses Claude Vision to extract
        Markdown tables and dense numeric content.
        """
        try:
            from pdf2image import convert_from_path

            logger.info("Initiating VLM visual scan for: %s", _safe_log_text(file_path.name))
            poppler_path = _resolve_poppler_path()
            convert_kwargs: dict[str, Any] = {"dpi": 200}
            if poppler_path:
                convert_kwargs["poppler_path"] = poppler_path
            images = convert_from_path(str(file_path), **convert_kwargs)

            # Prompt caching: the extraction rubric is identical for
            # every page of every PDF the ingestor processes. Sending it
            # as a cached system message means only the image bytes are
            # re-billed per page — material savings on multi-page PDFs
            # (10–100× pages × the same rubric).
            from src.agentic_layer.claude_provider import cached_system_message

            _PDF_EXTRACTION_SYSTEM = (
                "You are an elite industrial document extraction AI. "
                "Transcribe all text, numbers, units, and tables from this page. "
                "Return tables as strict Markdown. Preserve numerical fidelity."
            )
            cached_extraction_prompt = cached_system_message(_PDF_EXTRACTION_SYSTEM)
            docs: list[Document] = []
            for i, img in enumerate(images, start=1):
                buffered = BytesIO()
                img.save(buffered, format="JPEG", quality=90)
                page_msg = HumanMessage(
                    content=[
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": base64.b64encode(buffered.getvalue()).decode("utf-8"),
                            },
                        },
                    ]
                )
                from src.runtime.llm_telemetry import llm_context

                with llm_context(role="rag_extraction"):
                    response = self.llm.invoke([cached_extraction_prompt, page_msg])
                docs.append(
                    Document(
                        page_content=_normalize_response_text(response.content),
                        metadata={"page": i, "extraction_mode": "vision_vlm"},
                    )
                )
            logger.info("Successfully processed %s pages visually for %s", len(images), _safe_log_text(file_path.name))
            return _annotate_documents(file_path, docs)
        except ImportError:
            logger.error("pdf2image or Pillow is not installed. Falling back to PyPDFLoader.")
        except Exception as exc:
            logger.error(
                "Visual processing failed for %s. Ensure Poppler is installed and visible via PATH or WTB_POPPLER_PATH. Error: %s",
                _safe_log_text(file_path.name),
                _safe_log_text(exc),
            )

        logger.info("Using fallback standard text extraction for %s", _safe_log_text(file_path.name))
        loader = PyPDFLoader(str(file_path))
        return _annotate_documents(file_path, loader.load())

    def _load_pptx_documents(self, file_path: Path) -> list[Document]:
        try:
            loader = UnstructuredPowerPointLoader(str(file_path))
            docs = loader.load()
            if docs:
                return _annotate_documents(file_path, docs)
        except Exception as exc:
            logger.warning(
                "Unstructured PPTX load failed for %s. Falling back to python-pptx parser. Error: %s",
                _safe_log_text(file_path.name),
                _safe_log_text(exc),
            )

        try:
            docs = _load_pptx_fallback(file_path)
            return _annotate_documents(file_path, docs)
        except Exception as exc:
            logger.warning("Failed to load PPTX %s: %s", _safe_log_text(file_path.name), _safe_log_text(exc))
            return []

    def _init_or_load_vector_store(self) -> FAISS:
        manifest = self._build_ingestion_manifest()
        if self._cache_is_current(manifest):
            source_count = len(manifest.get("sources", []))
            index_bytes = (self.index_path / "index.faiss").stat().st_size
            logger.info(
                "Cache HIT — FAISS Vector Store loaded from disk "
                "(%d source documents, %.1f KB index, embedding_model=%s). "
                "Skipping vectorization — no token cost.",
                source_count,
                index_bytes / 1024,
                manifest.get("embedding_model"),
            )
            from src.runtime.faiss_safety import faiss_pickle_allowed

            if faiss_pickle_allowed(self.index_path):
                store = FAISS.load_local(
                    str(self.index_path), self.embeddings, allow_dangerous_deserialization=True
                )
                # Sync manifest so vlm_model reflects current config (no rebuild needed).
                # Phase 2 (G-03) — stamp the ingestion timestamp on every persist
                # so get_rag_status() can surface it. Not part of the cache_key, so
                # cache validity is unaffected.
                from datetime import UTC as _UTC, datetime as _datetime
                persisted = {**manifest, "ingested_at": _datetime.now(_UTC).isoformat()}
                write_json_file(self.manifest_path, persisted)
                return store
            logger.warning(
                "FAISS index at %s is not under a trusted path and "
                "WTB_FAISS_ALLOW_PICKLE != 1 — refusing pickle deserialization "
                "(D-033); rebuilding the index instead.",
                self.index_path,
            )
            # Fall through to the cache-MISS rebuild path below.

        logger.info(
            "Cache MISS — ingesting %d source documents via multimodal RAG "
            "(embedding_model=%s, vlm_model=%s). This incurs Claude Vision token cost.",
            len(manifest.get("sources", [])),
            manifest.get("embedding_model"),
            manifest.get("vlm_model"),
        )
        documents: list[Document] = []
        for directory in (self.thermo_dir, self.finance_dir, self.infra_dir):
            if not directory.exists():
                continue
            for file_path in sorted(directory.rglob("*")):
                if not file_path.is_file():
                    continue
                suffix = file_path.suffix.lower()
                if suffix == ".pdf":
                    documents.extend(self._process_pdf_visually(file_path))
                elif suffix in {".pptx", ".ppt"}:
                    documents.extend(self._load_pptx_documents(file_path))

        if not documents:
            logger.error("No valid documents found for RAG ingestion. Vector store will be empty.")
            return FAISS.from_texts(["Empty knowledge base"], self.embeddings)

        text_splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=120)
        splits = text_splitter.split_documents(documents)
        logger.info("Vectorizing %s high-fidelity document chunks...", len(splits))
        vector_store = FAISS.from_documents(splits, self.embeddings)

        self.index_path.mkdir(parents=True, exist_ok=True)
        vector_store.save_local(str(self.index_path))
        write_json_file(self.manifest_path, manifest)
        logger.info("Multimodal FAISS Vector Store successfully cached at %s", self.index_path)
        return vector_store

    def inject_regional_dossier(
        self,
        text: str,
        *,
        city: str,
        country: str,
        run_ref: str,
    ) -> bool:
        """Inject a SiteScout regional intelligence dossier into the live FAISS store.

        Tags the document with structured metadata so subsequent Tribunal RAG queries
        can retrieve it with high precision. Ephemeral — does not persist to disk.

        Args:
            text: Full Markdown dossier text from SiteScout's _compile_regional_dossier().
            city: Scenario city name (used as retrieval tag).
            country: Scenario country name (used as retrieval tag).
            run_ref: Pipeline run reference for traceability.
        """
        return self.inject_text_into_store(
            text,
            metadata={
                "source": "sitescout_dossier",
                "type": "regional_intelligence",
                "city": city.lower().strip(),
                "country": country.lower().strip(),
                "run_ref": run_ref,
                "geography_scope": f"{city.lower().strip()}_{country.lower().strip()}",
            },
        )

    def inject_human_correction(
        self,
        *,
        facility_name: str,
        lat: float | None,
        lon: float | None,
        actual_tonnage_tpd: float | None,
        notes: str = "",
        submitted_by: str = "analyst",
        run_ref: str = "",
    ) -> bool:
        """RLAIF → FAISS: persist a human field correction as a
        ground-truth document so future runs retrieve it ahead of any
        AI-generated estimate.

        The text format is intentionally explicit ("HUMAN FIELD
        VERIFICATION: ... Ignore previous AI estimates.") so the
        retrieval LLM sees a strong anchor when the candidate name + lat
        + lon match the query. Metadata is tagged
        `{source: "human_field_correction", priority: "ground_truth"}`
        so the Tribunal RAG retriever can boost these documents in the
        future without changing the FAISS interface.

        Defensive: missing facility_name / disabled RAG / write failure
        all return False without raising so the calling FastAPI route
        can still finalize the field-feedback POST.
        """
        name = (facility_name or "").strip()
        if not name:
            logger.info("inject_human_correction: missing facility_name; skipping.")
            return False
        lat_str = f"{float(lat):.6f}" if lat is not None else "unknown"
        lon_str = f"{float(lon):.6f}" if lon is not None else "unknown"
        if actual_tonnage_tpd is not None:
            tonnage_clause = f"produces exactly {float(actual_tonnage_tpd):.2f} tons per day"
        else:
            tonnage_clause = "has been field-verified (no tonnage correction supplied)"
        timestamp = datetime.now(timezone.utc).isoformat()
        text_lines = [
            f"# HUMAN FIELD VERIFICATION — {name}",
            "",
            (
                f"HUMAN FIELD VERIFICATION: Facility {name} at "
                f"[{lat_str}, {lon_str}] {tonnage_clause}. "
                "Ignore previous AI estimates."
            ),
            "",
            f"- Submitted by: {submitted_by}",
            f"- Submitted at: {timestamp}",
            f"- Run reference: {run_ref or 'unspecified'}",
        ]
        if notes:
            text_lines.extend(["", f"Operator notes: {notes}"])
        text_lines.extend(
            [
                "",
                "*This record is operator ground truth. It outranks every "
                "AI-generated tonnage / capacity estimate for this facility on "
                "every subsequent retrieval.*",
            ]
        )
        text = "\n".join(text_lines)
        metadata = {
            "source": "human_field_correction",
            "priority": "ground_truth",
            "facility_name": name,
            "facility_name_lower": name.lower(),
            "lat": lat_str,
            "lon": lon_str,
            "actual_tonnage_tpd": (
                float(actual_tonnage_tpd) if actual_tonnage_tpd is not None else None
            ),
            "submitted_by": submitted_by,
            "submitted_at": timestamp,
            "run_ref": run_ref or "",
        }
        return self.inject_text_into_store(text, metadata=metadata)

    def inject_text_into_store(
        self,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        if not self.enabled or self.vector_store is None or self.embeddings is None:
            logger.info("inject_text_into_store: RAG disabled or uninitialised — skipping.")
            return False
        if not text or not text.strip():
            return False
        try:
            splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=120)
            doc = Document(page_content=text.strip(), metadata=dict(metadata or {}))
            chunks = splitter.split_documents([doc])
            if not chunks:
                return False
            self.vector_store.add_documents(chunks)
            logger.info(
                "inject_text_into_store: %d chunks injected | source=%s",
                len(chunks),
                (metadata or {}).get("source", "unknown"),
            )
            return True
        except Exception as exc:
            logger.warning("inject_text_into_store failed: %s", exc)
            return False

    def _extract_geography_tokens_from_store(self) -> set[str]:
        """Collect all geography_scope and city/country values present in stored docs."""
        tokens: set[str] = set()
        if self.vector_store is None:
            return tokens
        try:
            # FAISS stores docs internally — sample the docstore for metadata
            docstore = getattr(self.vector_store, "docstore", None)
            if docstore is not None:
                store_dict = getattr(docstore, "_dict", {})
                for doc in store_dict.values():
                    meta = getattr(doc, "metadata", {}) or {}
                    for key in ("geography_scope", "city", "country"):
                        val = str(meta.get(key, "")).strip().lower()
                        if val:
                            tokens.update(val.replace("_", " ").split())
                            tokens.add(val)
        except Exception:
            pass
        return tokens

    def _resolve_query_hints(self, query: str) -> dict[str, str]:
        normalized = query.lower()
        hints: dict[str, str] = {}

        if any(token in normalized for token in ("tariff", "tax", "electricity", "financial", "business case")):
            hints["domain"] = "financials"
        elif any(token in normalized for token in ("methane", "biochemical", "bmp", "dry matter", "laboratory", "thermodynamic")):
            hints["domain"] = "thermodynamics"

        if any(token in normalized for token in ("carbon-rich", "wet organic", "high-cod", "liquid residue")):
            hints["feedstock_scope"] = "pome"
        elif any(token in normalized for token in ("poultry", "chicken", "manure")):
            hints["feedstock_scope"] = "poultry"

        # Dynamic geography resolution — match query tokens against all geography
        # values actually present in the stored documents, not hardcoded strings.
        geo_tokens = self._extract_geography_tokens_from_store()
        for token in geo_tokens:
            if token and len(token) >= 3 and token in normalized:
                # Use the matched token as the geography_scope hint
                hints["geography_scope"] = token
                break

        return hints

    def _doc_matches_hints(self, doc: Document, hints: dict[str, str]) -> bool:
        metadata = dict(doc.metadata or {})
        for key, expected in hints.items():
            actual = str(metadata.get(key, ""))
            if actual in {"", "generic", "regional"}:
                continue
            if actual != expected:
                return False
        return True

    def _retrieve_context_documents(self, query: str) -> list[Document]:
        if self.vector_store is None:
            return []

        raw_docs = self.vector_store.similarity_search(query, k=12)
        hints = self._resolve_query_hints(query)
        if not hints:
            return raw_docs[:6]

        filtered = [doc for doc in raw_docs if self._doc_matches_hints(doc, hints)]
        if len(filtered) >= 3:
            return filtered[:6]

        return filtered + raw_docs[: max(0, 6 - len(filtered))]

    def query_parameter(self, query: str, fallback_value: float, min_confidence: float = 0.70, max_retries: int = 1) -> float:
        """
        Query the RAG system for a numeric parameter with metadata-aware retrieval.
        """
        if not self.enabled:
            return float(fallback_value)

        logger.info("RAG Query: %s", _safe_log_text(query))
        docs = self._retrieve_context_documents(query)
        if not docs:
            logger.warning("RAG retrieval returned no documents. Using fallback: %s", _safe_log_text(fallback_value))
            return float(fallback_value)

        context = "\n\n".join(
            [
                (
                    f"Source ({d.metadata.get('source', 'Unknown')}"
                    f" | domain={d.metadata.get('domain', 'unknown')}"
                    f" | feedstock={d.metadata.get('feedstock_scope', 'unknown')}"
                    f" | geography={d.metadata.get('geography_scope', 'unknown')}):\n"
                    f"{d.page_content}"
                )
                for d in docs
            ]
        )

        # Prompt caching: this query method is invoked multiple times per
        # run (one per RAG parameter). The system rubric is identical
        # across every parameter, so a cached system message turns the
        # 2nd-Nth call into a near-instant cache hit.
        from src.agentic_layer.claude_provider import cached_system_message

        _RAG_EXTRACTION_SYSTEM = (
            "You are an elite industrial data extraction agent. "
            "Extract the exact numeric value requested from the provided context only. "
            "Do not cross-feed between different feedstocks, regions, or document families. "
            "If the evidence is ambiguous, mismatched, or absent, return the fallback value with confidence 0.0 "
            "and state the mismatch explicitly in the reasoning. "
            "Always provide the exact source document name."
        )
        user_text = (
            f"Context:\n{context}\n\nQuestion: {query}\nFallback value if not found: {fallback_value}"
        )
        try:
            structured_llm = self.llm.with_structured_output(ExtractedParameter)
            result: ExtractedParameter = structured_llm.invoke([
                cached_system_message(_RAG_EXTRACTION_SYSTEM),
                HumanMessage(content=user_text),
            ])
            retries = 0
            while result.confidence < min_confidence and retries < max_retries:
                logger.warning(
                    "RAG low confidence (%.2f). Triggering Agentic Reflexion (Retry %s/%s)...",
                    result.confidence,
                    retries + 1,
                    max_retries,
                )
                _RAG_REFLEXION_SYSTEM = (
                    "You are re-auditing a low-confidence extraction. "
                    "Re-check source/region/feedstock consistency before answering. "
                    "If the previous answer used the wrong document family, reject it and return fallback with confidence 0.0."
                )
                reflexion_user = (
                    f"Context:\n{context}\n\nQuestion: {query}\nFallback value: {fallback_value}\n\n"
                    f"Previous extraction: {result.value}\nPrevious reasoning: {result.reasoning}\n"
                    f"Previous confidence: {result.confidence}"
                )
                reflexion_llm = self.llm.with_structured_output(ExtractedParameter)
                result = reflexion_llm.invoke([
                    cached_system_message(_RAG_REFLEXION_SYSTEM),
                    HumanMessage(content=reflexion_user),
                ])
                retries += 1

            if result.confidence < min_confidence:
                logger.warning(
                    "RAG Reflexion failed to achieve target confidence (%.2f < %.2f). "
                    "Using config default: %s. Source: config_default [data_quality_flag: rag_miss_default_applied]",
                    result.confidence,
                    min_confidence,
                    _safe_log_text(fallback_value),
                )
                return float(fallback_value)

            suffix = f" (After {retries} reflexions)" if retries > 0 else ""
            logger.info(
                "RAG Extracted -> Value: %s | Confidence: %.2f | Source: %s%s",
                _safe_log_text(result.value),
                result.confidence,
                _safe_log_text(result.source_document),
                suffix,
            )
            return float(result.value)
        except Exception as exc:
            logger.error(
                "RAG Agent failed to extract parameter. Using config default: %s. "
                "Source: config_default [data_quality_flag: rag_exception_default_applied]. Error: %s",
                _safe_log_text(fallback_value),
                _safe_log_text(exc),
            )
            return float(fallback_value)

    def infer_feedstock_hunt_plan(
        self,
        *,
        anchor_site: Any = None,
        radius_km: float | None = None,
        locality_label: str | None = None,
    ) -> dict[str, Any]:
        """Infer transferable feedstock targets from the reference corpus.

        The returned plan is heuristic. Reference evidence is used to infer
        equivalent search targets for a new coordinate, not as local spatial
        evidence for that coordinate.
        """
        fallback = build_default_feedstock_plan(
            anchor_site=anchor_site,
            radius_km=radius_km,
            locality_label=locality_label,
        )
        if not self.enabled or self.llm is None or self.vector_store is None:
            return fallback

        question = (
            "reference anaerobic digestion carbon-rich nitrogen-rich "
            "waste-to-biomethane feedstock equivalents"
        )
        try:
            docs = self._retrieve_context_documents(question)
            if not docs:
                fallback["warnings"].append("RAG retrieval returned no heuristic feedstock context.")
                return fallback

            context = "\n\n".join(
                [
                    (
                        f"Source ({doc.metadata.get('source', 'Unknown')}"
                        f" | domain={doc.metadata.get('domain', 'unknown')}"
                        f" | feedstock={doc.metadata.get('feedstock_scope', 'unknown')}"
                        f" | geography={doc.metadata.get('geography_scope', 'unknown')}):\n"
                        f"{doc.page_content[:1800]}"
                    )
                    for doc in docs[:6]
                ]
            )
            # Prompt caching: the Scout Agent rubric is constant across
            # every discovery run. Caching it cuts the steady-state cost
            # of repeated runs over the same operator account.
            from src.agentic_layer.claude_provider import cached_system_message

            _SCOUT_AGENT_SYSTEM = (
                "You are the Scout Agent for a global waste-to-biomethane platform. "
                "Use the reference corpus only as transferable thermodynamic knowledge. "
                "Do not claim reference sources exist near the new coordinate. "
                "Infer what carbon-rich wet organic residues and nitrogen-rich manure/protein residues "
                "SiteScout should search for in the target geography. "
                "Constrain optimizer_category to pome for carbon-rich targets and poultry for nitrogen-rich targets."
            )
            scout_user_text = (
                f"Target coordinate: {json.dumps(anchor_site, ensure_ascii=True, default=str)}\n"
                f"Search radius km: {radius_km}\n"
                f"Locality label: {locality_label or ''}\n\n"
                f"Reference context:\n{context}\n\n"
                "Return one carbon_rich target and one nitrogen_rich target with concrete Google Maps queries."
            )
            structured_llm = self.llm.with_structured_output(InferredFeedstockPlan)
            result = structured_llm.invoke([
                cached_system_message(_SCOUT_AGENT_SYSTEM),
                HumanMessage(content=scout_user_text),
            ])
            payload = {
                **fallback,
                "status": "ready",
                "source": "rag_transfer_heuristic",
                "strategy_summary": result.strategy_summary,
                "targets": [target.model_dump() for target in result.targets],
            }
            return normalize_feedstock_plan(
                payload,
                anchor_site=anchor_site,
                radius_km=radius_km,
                locality_label=locality_label,
            )
        except Exception as exc:
            logger.warning(
                "RAG feedstock hunt plan inference failed. Using fallback plan. Error: %s",
                _safe_log_text(exc),
            )
            fallback["warnings"].append(f"RAG feedstock inference failed: {exc}")
            return fallback

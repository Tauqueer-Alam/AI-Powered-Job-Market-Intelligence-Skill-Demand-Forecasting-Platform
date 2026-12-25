from pathlib import Path

from app.assistant.rag import RAGDocument, RAGService


def ingest_career_documents(
    rag: RAGService,
    *,
    directory: str | Path,
    replace: bool = False,
) -> int:
    root = Path(directory)
    if not root.exists():
        return 0
    documents: list[RAGDocument] = []
    allowed_suffixes = {".txt", ".md", ".json"}
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in allowed_suffixes:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not text.strip():
            continue
        documents.append(
            RAGDocument(
                source_id=f"career-document:{path.relative_to(root).as_posix()}",
                source_type="career_document",
                title=path.name,
                text=text,
            )
        )
    return rag.ingest(documents, replace=replace)


def ingest_full_job_descriptions(
    rag: RAGService,
    jobs: list[object],
    *,
    replace: bool = False,
) -> int:
    documents: list[RAGDocument] = []
    for job in jobs:
        description = getattr(job, "description", None)
        if not description or getattr(job, "description_is_snippet", False) or getattr(job, "source", None) == "demo":
            continue
        source_job_id = getattr(job, "source_job_id", None)
        title = getattr(job, "title", None)
        source = getattr(job, "source", "unknown")
        if not source_job_id or not title:
            continue
        documents.append(
            RAGDocument(
                source_id=f"job:{source}:{source_job_id}",
                source_type="permitted_job_description",
                title=str(title),
                text=str(description),
            )
        )
    return rag.ingest(documents, replace=replace)

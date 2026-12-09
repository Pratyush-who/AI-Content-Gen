"""Source ingestion service for URLs, RSS feeds, GitHub, announcements, and pasted text."""

from __future__ import annotations

import hashlib
import html
import re
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import EchoError
from app.models.knowledge import Document, DocumentChunk

_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_WS_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class IngestedSourceResult:
    documents_created: int
    skipped_duplicates: int
    document_ids: list[uuid.UUID]


def _chunk_text(text: str, max_chars: int = 1000) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    return [cleaned[i : i + max_chars] for i in range(0, len(cleaned), max_chars)]


def _strip_html(raw_html: str) -> tuple[str | None, str]:
    title_match = _TITLE_RE.search(raw_html)
    title = html.unescape(_WS_RE.sub(" ", title_match.group(1)).strip()) if title_match else None
    no_scripts = _SCRIPT_STYLE_RE.sub(" ", raw_html)
    text_only = html.unescape(_TAG_RE.sub(" ", no_scripts))
    normalized = _WS_RE.sub(" ", text_only).strip()
    return title, normalized


class SourceIngestionService:
    """Normalizes and persists external permitted sources with full provenance."""

    def __init__(
        self,
        db: Session,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.db = db
        self._transport = transport

    def _http_get(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise EchoError(
                code="INVALID_SOURCE_URL",
                message="Source URL must be a valid http(s) URL.",
                status_code=400,
            )
        with httpx.Client(
            timeout=15.0,
            follow_redirects=True,
            transport=self._transport,
            headers={"User-Agent": "ProjectEcho/0.1 (+local-first-research)"},
        ) as client:
            resp = client.get(url)
        if resp.status_code >= 400:
            raise EchoError(
                code="SOURCE_FETCH_FAILED",
                message=f"Failed to fetch source URL ({resp.status_code}).",
                status_code=502,
            )
        return resp.text

    def _exists_by_url_or_hash(
        self, *, user_id: uuid.UUID, source_url: str | None, content_hash: str
    ) -> bool:
        if source_url:
            existing = self.db.scalar(
                select(Document.id).where(
                    Document.user_id == user_id,
                    Document.source_url == source_url,
                )
            )
            if existing is not None:
                return True
        existing_hash = self.db.scalar(
            select(Document.id).where(
                Document.user_id == user_id,
                Document.source_id == content_hash,
            )
        )
        return existing_hash is not None

    def _persist_document(
        self,
        *,
        user_id: uuid.UUID,
        source_type: str,
        source_url: str | None,
        title: str,
        author_or_publisher: str | None,
        normalized_content: str,
        permissions_notes: str,
        published_at: str | None = None,
    ) -> uuid.UUID | None:
        content_hash = hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()[:32]
        if self._exists_by_url_or_hash(
            user_id=user_id, source_url=source_url, content_hash=content_hash
        ):
            return None

        now = datetime.now(UTC)
        doc = Document(
            user_id=user_id,
            source_type=source_type,
            source_url=source_url,
            source_id=content_hash,
            title=title[:512],
            author_or_publisher=author_or_publisher,
            normalized_content=normalized_content,
            permissions_notes=permissions_notes,
            metadata_json={
                "retrieved_at": now.isoformat(),
                "published_at": published_at,
            },
        )
        self.db.add(doc)
        self.db.flush()

        for idx, chunk_text in enumerate(_chunk_text(normalized_content)):
            self.db.add(
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=idx,
                    content=chunk_text,
                    token_count=len(chunk_text.split()),
                )
            )
        return doc.id

    def ingest_url(
        self,
        *,
        user_id: uuid.UUID,
        url: str,
        source_type: str = "web_page",
        permissions_notes: str = "User-submitted permitted URL",
    ) -> IngestedSourceResult:
        raw_html = self._http_get(url)
        extracted_title, normalized = _strip_html(raw_html)
        domain = urlparse(url).netloc

        if not normalized:
            raise EchoError(
                code="EMPTY_SOURCE_CONTENT",
                message="No readable text content extracted from URL.",
                status_code=422,
            )

        doc_id = self._persist_document(
            user_id=user_id,
            source_type=source_type,
            source_url=url,
            title=extracted_title or url,
            author_or_publisher=domain,
            normalized_content=normalized,
            permissions_notes=permissions_notes,
        )
        self.db.commit()
        return IngestedSourceResult(
            documents_created=1 if doc_id else 0,
            skipped_duplicates=0 if doc_id else 1,
            document_ids=[doc_id] if doc_id else [],
        )

    def ingest_rss_feed(
        self,
        *,
        user_id: uuid.UUID,
        feed_url: str,
        max_items: int = 10,
        permissions_notes: str = "Permitted RSS/Atom feed",
    ) -> IngestedSourceResult:
        xml_text = self._http_get(feed_url)
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise EchoError(
                code="INVALID_RSS_XML",
                message="Could not parse RSS/Atom XML feed.",
                status_code=422,
            ) from exc

        feed_domain = urlparse(feed_url).netloc
        created_ids: list[uuid.UUID] = []
        skipped = 0

        # Support RSS 2.0 (<item>) and Atom (<entry>)
        entries = root.findall(".//item")
        if not entries:
            entries = root.findall(".//{http://www.w3.org/2005/Atom}entry")

        for entry in entries[:max_items]:
            title = (
                entry.findtext("title")
                or entry.findtext("{http://www.w3.org/2005/Atom}title")
                or "Untitled feed item"
            ).strip()
            link = entry.findtext("link")
            if not link:
                atom_link = entry.find("{http://www.w3.org/2005/Atom}link")
                link = atom_link.attrib.get("href") if atom_link is not None else None
            description = (
                entry.findtext("description")
                or entry.findtext("{http://www.w3.org/2005/Atom}summary")
                or entry.findtext("{http://www.w3.org/2005/Atom}content")
                or title
            )
            pub_date = (
                entry.findtext("pubDate")
                or entry.findtext("{http://www.w3.org/2005/Atom}updated")
            )
            _, normalized = _strip_html(description)

            doc_id = self._persist_document(
                user_id=user_id,
                source_type="rss_feed",
                source_url=link.strip() if link else None,
                title=title,
                author_or_publisher=feed_domain,
                normalized_content=normalized or title,
                permissions_notes=permissions_notes,
                published_at=pub_date,
            )
            if doc_id:
                created_ids.append(doc_id)
            else:
                skipped += 1

        self.db.commit()
        return IngestedSourceResult(
            documents_created=len(created_ids),
            skipped_duplicates=skipped,
            document_ids=created_ids,
        )

    def ingest_pasted_text(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        content: str,
        source_url: str | None = None,
        author_or_publisher: str | None = "user_pasted",
        source_type: str = "user_text",
        permissions_notes: str = "User-provided text",
    ) -> IngestedSourceResult:
        normalized = _WS_RE.sub(" ", content).strip()
        if not normalized:
            raise EchoError(
                code="EMPTY_SOURCE_CONTENT",
                message="Source content cannot be empty.",
                status_code=422,
            )
        doc_id = self._persist_document(
            user_id=user_id,
            source_type=source_type,
            source_url=source_url,
            title=title,
            author_or_publisher=author_or_publisher,
            normalized_content=normalized,
            permissions_notes=permissions_notes,
        )
        self.db.commit()
        return IngestedSourceResult(
            documents_created=1 if doc_id else 0,
            skipped_duplicates=0 if doc_id else 1,
            document_ids=[doc_id] if doc_id else [],
        )

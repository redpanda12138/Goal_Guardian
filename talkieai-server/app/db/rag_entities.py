"""Versioned administrator knowledge records; publication is a later step."""

import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from app.db import Base


class RagDocumentEntity(Base):
    __tablename__ = "rag_document"

    id = Column(String(80), primary_key=True)
    title = Column(String(250), nullable=False)
    language = Column(String(16), nullable=False)
    publisher = Column(String(250), nullable=False)
    source_url = Column(String(1000), nullable=True)
    archived_at = Column(DateTime, nullable=True)
    current_version_id = Column(String(80), nullable=True)
    created_by = Column(String(80), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)


class RagDocumentVersionEntity(Base):
    __tablename__ = "rag_document_version"
    __table_args__ = (UniqueConstraint("document_id", "version_number", name="uq_rag_document_version"),)

    id = Column(String(80), primary_key=True)
    document_id = Column(String(80), ForeignKey("rag_document.id"), nullable=False, index=True)
    version_number = Column(Integer, nullable=False)
    markdown_content = Column(Text, nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    status = Column(String(20), default="DRAFT", nullable=False)
    created_by = Column(String(80), nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    reviewed_by = Column(String(80), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    review_note = Column(Text, nullable=True)


class RagChunkEntity(Base):
    __tablename__ = "rag_chunk"
    __table_args__ = (UniqueConstraint("version_id", "position", name="uq_rag_chunk_position"),)

    id = Column(String(80), primary_key=True)
    version_id = Column(String(80), ForeignKey("rag_document_version.id"), nullable=False, index=True)
    position = Column(Integer, nullable=False)
    heading_path = Column(String(1000), nullable=False, default="")
    content = Column(Text, nullable=False)
    content_sha256 = Column(String(64), nullable=False)
    excluded = Column(Boolean, nullable=False, default=False)


class RagIngestionJobEntity(Base):
    __tablename__ = "rag_ingestion_job"

    id = Column(String(80), primary_key=True)
    version_id = Column(String(80), ForeignKey("rag_document_version.id"), nullable=False, index=True)
    requested_by = Column(String(80), nullable=False)
    status = Column(String(20), nullable=False, default="QUEUED")
    attempts = Column(Integer, nullable=False, default=0)
    error_code = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    started_at = Column(DateTime, nullable=True)
    finished_at = Column(DateTime, nullable=True)


class RagRebuildEntity(Base):
    __tablename__ = "rag_rebuild"

    id = Column(String(80), primary_key=True)
    requested_by = Column(String(80), nullable=False)
    status = Column(String(20), nullable=False, default="QUEUED")
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    finished_at = Column(DateTime)
    chunk_count = Column(Integer, default=0, nullable=False)
    error_code = Column(String(80))


class RagRuntimeConfigEntity(Base):
    __tablename__ = "rag_runtime_config"

    id = Column(Integer, primary_key=True)
    lexical_candidates = Column(Integer, nullable=False, default=20)
    vector_candidates = Column(Integer, nullable=False, default=20)
    lexical_weight = Column(Float, nullable=False, default=0.5)
    vector_weight = Column(Float, nullable=False, default=0.5)
    minimum_similarity = Column(Float, nullable=False, default=0.3)
    rrf_constant = Column(Integer, nullable=False, default=60)
    updated_at = Column(DateTime, default=datetime.datetime.now, nullable=False)


class RagRetrievalMetricEntity(Base):
    __tablename__ = "rag_retrieval_metric"

    id = Column(String(80), primary_key=True)
    created_at = Column(DateTime, default=datetime.datetime.now, nullable=False)
    duration_ms = Column(Integer, nullable=False)
    result_count = Column(Integer, nullable=False)
    mode = Column(String(30), nullable=False)
    error_code = Column(String(80), nullable=True)

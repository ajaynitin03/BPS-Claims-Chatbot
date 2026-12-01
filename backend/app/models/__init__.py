"""ORM models. Portable SQLAlchemy types only (SQLite default, PostgreSQL-compatible)."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    display_name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(32))  # trainee | processor | underwriter | supervisor | admin
    authority_level: Mapped[int] = mapped_column(Integer, default=0)  # 0 none, 1-3 underwriting authority
    password_hash: Mapped[str] = mapped_column(String(256), default="")
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # the token itself is never stored
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    user: Mapped[User] = relationship()


class ApprovalRequest(Base):
    """Two-person (maker-checker) approval for overrides and declines."""
    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_status", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    run_id: Mapped[int] = mapped_column(ForeignKey("workflow_runs.id", ondelete="CASCADE"))
    application_version: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(32))  # approve_simulated | decline_simulated
    reason_code: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str] = mapped_column(Text)
    proposed_by: Mapped[str] = mapped_column(String(64))
    proposed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending|approved|rejected|expired
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    application: Mapped[Application] = relationship()


class EvidenceRequest(Base):
    __tablename__ = "evidence_requests"
    __table_args__ = (Index("ix_evidence_status", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    items: Mapped[list] = mapped_column(JSON, default=list)
    requested_by: Mapped[str] = mapped_column(String(64))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    reminder_due: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="open")  # open|received|closed
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    application: Mapped[Application] = relationship()


class Applicant(Base):
    __tablename__ = "applicants"
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_ref: Mapped[str] = mapped_column(String(32), unique=True)
    first_name: Mapped[str] = mapped_column(String(64))
    last_name: Mapped[str] = mapped_column(String(64))
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    email: Mapped[str | None] = mapped_column(String(128), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    address_line: Mapped[str | None] = mapped_column(String(256), nullable=True)
    city: Mapped[str | None] = mapped_column(String(64), nullable=True)
    state: Mapped[str | None] = mapped_column(String(8), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    applications: Mapped[list[Application]] = relationship(back_populates="applicant")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        Index("ix_app_status", "status"),
        Index("ix_app_product", "product_line"),
        CheckConstraint("product_line in ('auto','homeowners','renters','landlord','life')", name="ck_app_product"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    application_number: Mapped[str] = mapped_column(String(32), unique=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id"))
    product_line: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(32), default="NEW")
    priority: Mapped[str] = mapped_column(String(8), default="normal")  # low|normal|high
    channel: Mapped[str] = mapped_column(String(32), default="agent_portal")
    data: Mapped[dict] = mapped_column(JSON, default=dict)  # product-specific payload validated by product schema
    version: Mapped[int] = mapped_column(Integer, default=1)  # incremented on every data change
    archetype: Mapped[str | None] = mapped_column(String(48), nullable=True)  # synthetic generator label
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    applicant: Mapped[Applicant] = relationship(back_populates="applications")
    documents: Mapped[list[Document]] = relationship(back_populates="application")


class Claim(Base):
    __tablename__ = "claims"
    __table_args__ = (Index("ix_claim_status", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_number: Mapped[str] = mapped_column(String(32), unique=True)
    policy_number: Mapped[str] = mapped_column(String(32))
    product_line: Mapped[str] = mapped_column(String(16))
    claim_type: Mapped[str] = mapped_column(String(48))
    claimant_name: Mapped[str] = mapped_column(String(128))
    loss_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(32), default="NEW")  # triage states only, never adjudication
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    documents: Mapped[list[Document]] = relationship(back_populates="claim")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("(application_id IS NOT NULL) <> (claim_id IS NOT NULL)", name="ck_doc_single_owner"),
        Index("ix_doc_app", "application_id"),
        Index("ix_doc_claim", "claim_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    document_ref: Mapped[str] = mapped_column(String(48), unique=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True)
    claim_id: Mapped[int | None] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=True)
    doc_type: Mapped[str] = mapped_column(String(48))
    filename: Mapped[str] = mapped_column(String(256))
    content_type: Mapped[str] = mapped_column(String(64))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(512))
    text_content: Mapped[str] = mapped_column(Text, default="")
    readability_score: Mapped[float] = mapped_column(Float, default=1.0)
    extraction_method: Mapped[str] = mapped_column(String(24), default="deterministic_parser")  # or "ocr"
    scan_status: Mapped[str] = mapped_column(String(24), default="not_scanned")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    uploaded_by: Mapped[str] = mapped_column(String(64), default="system")
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    application: Mapped[Application | None] = relationship(back_populates="documents")
    claim: Mapped[Claim | None] = relationship(back_populates="documents")
    extractions: Mapped[list[DocumentExtraction]] = relationship(back_populates="document", cascade="all, delete-orphan")


class DocumentExtraction(Base):
    """One extracted field. Review state lets humans accept/reject/correct AI or parser output."""
    __tablename__ = "document_extractions"
    __table_args__ = (Index("ix_extr_doc", "document_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    field_name: Mapped[str] = mapped_column(String(64))
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(24))  # deterministic_parser | ai_extraction | human_correction
    ai_run_id: Mapped[int | None] = mapped_column(ForeignKey("ai_runs.id"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(16), default="unreviewed")  # unreviewed|accepted|rejected|corrected
    reviewed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    document: Mapped[Document] = relationship(back_populates="extractions")


class RuleConfigVersion(Base):
    """Immutable snapshot of a validated workflow configuration (YAML is the source of truth)."""
    __tablename__ = "rule_config_versions"
    __table_args__ = (UniqueConstraint("workflow_id", "content_hash"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(32))
    effective_date: Mapped[date] = mapped_column(Date)
    content_hash: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSON)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    __table_args__ = (Index("ix_run_app", "application_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    application_version: Mapped[int] = mapped_column(Integer)
    rule_config_version_id: Mapped[int] = mapped_column(ForeignKey("rule_config_versions.id"))
    facts_snapshot: Mapped[dict] = mapped_column(JSON)  # exact inputs -> reproducibility
    status: Mapped[str] = mapped_column(String(16), default="completed")
    final_status: Mapped[str] = mapped_column(String(48))
    terminated_early: Mapped[bool] = mapped_column(Boolean, default=False)
    termination_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    triggered_by: Mapped[str] = mapped_column(String(64))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    executions: Mapped[list[ScenarioExecution]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="ScenarioExecution.sequence")
    transitions: Mapped[list[WorkflowTransition]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="WorkflowTransition.id")
    rule_config: Mapped[RuleConfigVersion] = relationship()


class ScenarioExecution(Base):
    __tablename__ = "scenario_executions"
    __table_args__ = (UniqueConstraint("run_id", "scenario_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("workflow_runs.id", ondelete="CASCADE"))
    sequence: Mapped[int] = mapped_column(Integer)  # catalogue order 1..16
    scenario_id: Mapped[str] = mapped_column(String(8))
    scenario_name: Mapped[str] = mapped_column(String(128))
    outcome: Mapped[str] = mapped_column(String(32))
    rule_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rule_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    inputs_evaluated: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str] = mapped_column(Text, default="")
    missing_information: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    next_destination: Mapped[str | None] = mapped_column(String(48), nullable=True)
    human_review_required: Mapped[bool] = mapped_column(Boolean, default=False)
    counts_in_run: Mapped[bool] = mapped_column(Boolean, default=True)  # False for non-adverse gates
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    run: Mapped[WorkflowRun] = relationship(back_populates="executions")


class WorkflowTransition(Base):
    __tablename__ = "workflow_transitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("workflow_runs.id", ondelete="CASCADE"))
    from_node: Mapped[str] = mapped_column(String(48))
    to_node: Mapped[str] = mapped_column(String(48))
    outcome: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text, default="")
    run: Mapped[WorkflowRun] = relationship(back_populates="transitions")


class UnderwritingDecision(Base):
    """System recommendations and human decisions. Never mutates scenario executions."""
    __tablename__ = "underwriting_decisions"
    __table_args__ = (Index("ix_dec_app", "application_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    run_id: Mapped[int | None] = mapped_column(ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True)
    decision_source: Mapped[str] = mapped_column(String(16))  # system | human
    decision: Mapped[str] = mapped_column(String(48))
    rationale: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[str] = mapped_column(String(64))
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class HumanReview(Base):
    __tablename__ = "human_reviews"
    __table_args__ = (Index("ix_review_app", "application_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), nullable=True)
    claim_id: Mapped[int | None] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), nullable=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("workflow_runs.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(32))
    reason_code: Mapped[str] = mapped_column(String(16))
    comment: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    reviewer: Mapped[str] = mapped_column(String(64))
    reviewer_role: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (UniqueConstraint("doc_id", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    doc_id: Mapped[str] = mapped_column(String(48))
    version: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(256))
    product_line: Mapped[str] = mapped_column(String(16))
    doc_type: Mapped[str] = mapped_column(String(32))
    source_type: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    effective_date: Mapped[date] = mapped_column(Date)
    supersedes: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    path: Mapped[str] = mapped_column(String(512))
    sha256: Mapped[str] = mapped_column(String(64))
    chunks: Mapped[list[KnowledgeChunk]] = relationship(back_populates="document", cascade="all, delete-orphan")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    chunk_id: Mapped[str] = mapped_column(String(96), unique=True)
    knowledge_document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"))
    ordinal: Mapped[int] = mapped_column(Integer)
    heading_path: Mapped[str] = mapped_column(String(512))
    text: Mapped[str] = mapped_column(Text)
    injection_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class AIRun(Base):
    __tablename__ = "ai_runs"
    __table_args__ = (Index("ix_ai_case", "case_ref"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    task: Mapped[str] = mapped_column(String(48))
    provider: Mapped[str] = mapped_column(String(24))  # gemini | local
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    input_hash: Mapped[str] = mapped_column(String(64))
    case_ref: Mapped[str | None] = mapped_column(String(48), nullable=True)
    case_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieved_refs: Mapped[list] = mapped_column(JSON, default=list)
    output: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    raw_output_redacted: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_status: Mapped[str] = mapped_column(String(24))  # valid|repaired|invalid|error|fallback
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    requested_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AICache(Base):
    __tablename__ = "ai_cache"
    __table_args__ = (UniqueConstraint("cache_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(64))
    task: Mapped[str] = mapped_column(String(48))
    output: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class APIUsageLog(Base):
    __tablename__ = "api_usage_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    key_alias: Mapped[str] = mapped_column(String(16))  # never the key itself
    project_group: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(32))  # success|rate_limited|invalid_key|server_error|timeout|error
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_ref"), Index("ix_audit_time", "created_at"))
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(32))
    action: Mapped[str] = mapped_column(String(64))
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_ref: Mapped[str] = mapped_column(String(48))
    previous_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_state: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    rule_config_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ai_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    entry_hash: Mapped[str] = mapped_column(String(64), default="")  # tamper-evident chain


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_type: Mapped[str] = mapped_column(String(48))
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|succeeded|failed
    progress: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    requested_role: Mapped[str] = mapped_column(String(32), default="system")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Conversation(Base):
    """One assistant chat, private to the person who started it."""
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversation_owner", "owner", "updated_at"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(120), default="New chat")
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    case_ref: Mapped[str | None] = mapped_column(String(48), nullable=True)  # set by "Ask about this case"
    worksheet_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # the checklist open beside the chat
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    messages: Mapped[list[ChatMessage]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.id")
    attachments: Mapped[list[ChatAttachment]] = relationship(cascade="all, delete-orphan")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_message_conversation", "conversation_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="complete")  # streaming|complete|stopped|error
    sources: Mapped[list] = mapped_column(JSON, default=list)
    attachments: Mapped[list] = mapped_column(JSON, default=list)  # [{id, name, kind, size}]
    suggestions: Mapped[list] = mapped_column(JSON, default=list)
    action: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # proposal the person may confirm
    provider: Mapped[str | None] = mapped_column(String(16), nullable=True)
    model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notice: Mapped[str | None] = mapped_column(Text, nullable=True)
    feedback: Mapped[str | None] = mapped_column(String(8), nullable=True)  # up | down
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class ChatAttachment(Base):
    __tablename__ = "chat_attachments"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(128))
    content_type: Mapped[str] = mapped_column(String(128))
    kind: Mapped[str] = mapped_column(String(8))  # text | image
    size_bytes: Mapped[int] = mapped_column(Integer)
    text_content: Mapped[str] = mapped_column(Text, default="")  # extracted text (OCR for images)
    storage_path: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Worksheet(Base):
    """A person's checklist for one case, which may exist only in the team's own underwriting system."""
    __tablename__ = "worksheets"
    __table_args__ = (UniqueConstraint("owner", "case_ref", name="uq_worksheet_owner_case"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(String(64))
    case_ref: Mapped[str] = mapped_column(String(48))
    product_line: Mapped[str] = mapped_column(String(16))
    steps: Mapped[dict] = mapped_column(JSON, default=dict)  # {"7": {"state": "risk", "note": "..."}}
    status: Mapped[str] = mapped_column(String(8), default="open")  # open | sent
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RiskFlag(Base):
    """Something the processing team sends the underwriter: a flagged risk or a finished checklist."""
    __tablename__ = "risk_flags"
    __table_args__ = (Index("ix_risk_flag_status", "status"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    worksheet_id: Mapped[int | None] = mapped_column(ForeignKey("worksheets.id", ondelete="SET NULL"), nullable=True)
    case_ref: Mapped[str] = mapped_column(String(48))
    product_line: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(10))  # risk | handover
    step: Mapped[int | None] = mapped_column(Integer, nullable=True)
    note: Mapped[str] = mapped_column(Text)
    raised_by: Mapped[str] = mapped_column(String(64))
    raised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[str] = mapped_column(String(8), default="open")  # open | seen
    seen_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SimSession(Base):
    """One attempt at a simulator scenario. The scored result is stored once, when the attempt ends."""
    __tablename__ = "sim_sessions"
    __table_args__ = (Index("ix_sim_user", "username"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ref: Mapped[str] = mapped_column(String(32), unique=True)
    username: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(128))
    scenario_id: Mapped[str] = mapped_column(String(48))
    kc_id: Mapped[str] = mapped_column(String(48))
    mode: Mapped[str] = mapped_column(String(12))  # guided | practice | test
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | finished
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    events: Mapped[list[SimEvent]] = relationship(back_populates="session", cascade="all, delete-orphan",
                                                  order_by="SimEvent.seq")


class SimEvent(Base):
    """Everything the trainee did, in order. Replaying these rebuilds the session exactly."""
    __tablename__ = "sim_events"
    __table_args__ = (UniqueConstraint("session_id", "seq"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sim_sessions.id", ondelete="CASCADE"))
    seq: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(64))
    value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    kind: Mapped[str] = mapped_column(String(12))  # info | graded | retry | unexpected
    item_id: Mapped[str | None] = mapped_column(String(48), nullable=True)
    credit: Mapped[float | None] = mapped_column(Float, nullable=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    session: Mapped[SimSession] = relationship(back_populates="events")

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base

def now(): return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(24), default="member")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    preferences: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    sessions: Mapped[list["UserSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")

class UserSession(Base):
    __tablename__ = "user_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    user: Mapped[User] = relationship(back_populates="sessions")

class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    idea: Mapped[str] = mapped_column(Text)
    industry: Mapped[str] = mapped_column(String(120), default="")
    location: Mapped[str] = mapped_column(String(160), default="")
    target_customers: Mapped[str] = mapped_column(Text, default="")
    startup_budget: Mapped[float | None] = mapped_column(nullable=True)
    objectives: Mapped[str] = mapped_column(Text, default="")
    timeline: Mapped[str] = mapped_column(String(120), default="")
    context: Mapped[str] = mapped_column(Text, default="")
    assumptions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    market_sizing: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    stage: Mapped[str] = mapped_column(String(40), default="idea", nullable=False)
    business_model: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    analyses: Mapped[list["Analysis"]] = relationship(back_populates="business", cascade="all, delete-orphan")

class Analysis(Base):
    __tablename__ = "analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    status: Mapped[str] = mapped_column(String(24), default="queued")
    mode: Mapped[str] = mapped_column(String(16), default="demo")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    business: Mapped[Business] = relationship(back_populates="analyses")
    executions: Mapped[list["AgentExecution"]] = relationship(back_populates="analysis", cascade="all, delete-orphan")
    reports: Mapped[list["Report"]] = relationship(cascade="all, delete-orphan")
    scenarios: Mapped[list["Scenario"]] = relationship(cascade="all, delete-orphan")
    followups: Mapped[list["FollowupTurn"]] = relationship(cascade="all, delete-orphan")
    intelligence_snapshots: Mapped[list["IntelligenceSnapshot"]] = relationship(cascade="all, delete-orphan")
    execution_tasks: Mapped[list["ExecutionTask"]] = relationship(cascade="all, delete-orphan")

class AgentExecution(Base):
    __tablename__ = "agent_executions"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"))
    agent_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(24))
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    analysis: Mapped[Analysis] = relationship(back_populates="executions")

class Report(Base):
    __tablename__ = "reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"))
    format: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class Scenario(Base):
    __tablename__ = "analysis_scenarios"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"))
    business_profile: Mapped[dict] = mapped_column(JSON)
    changed_fields: Mapped[list] = mapped_column(JSON, default=list)
    affected_agents: Mapped[list] = mapped_column(JSON, default=list)
    mode: Mapped[str] = mapped_column(String(16), default="demo")
    status: Mapped[str] = mapped_column(String(24), default="queued")
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(24), default="what_if", nullable=False)
    label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class FollowupTurn(Base):
    __tablename__ = "analysis_followups"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"))
    scenario_id: Mapped[int | None] = mapped_column(ForeignKey("analysis_scenarios.id"), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(160), default="New conversation")
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    sample_slug: Mapped[str | None] = mapped_column(String(80), nullable=True)
    response_mode: Mapped[str] = mapped_column(String(16), default="gemini")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    messages: Mapped[list["ChatMessage"]] = relationship(back_populates="conversation", cascade="all, delete-orphan", order_by="ChatMessage.id")

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (UniqueConstraint("conversation_id", "request_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("chat_conversations.id"))
    request_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    error: Mapped[str] = mapped_column(Text, default="")
    context_label: Mapped[str] = mapped_column(String(200), default="General discussion")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    conversation: Mapped[ChatConversation] = relationship(back_populates="messages")

class LegacyClaimBatch(Base):
    __tablename__ = "legacy_claim_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    claimed_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_ids: Mapped[list] = mapped_column(JSON, default=list)
    analysis_ids: Mapped[list] = mapped_column(JSON, default=list)
    conversation_ids: Mapped[list] = mapped_column(JSON, default=list)
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class IntelligenceSnapshot(Base):
    __tablename__ = "intelligence_snapshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("analyses.id"), index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    scope: Mapped[str] = mapped_column(String(24), default="both")
    status: Mapped[str] = mapped_column(String(24), default="completed")
    market_sources: Mapped[list] = mapped_column(JSON, default=list)
    competitor_sources: Mapped[list] = mapped_column(JSON, default=list)
    diff_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    impact_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

class ExecutionTask(Base):
    __tablename__ = "execution_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True, index=True)
    business_id: Mapped[int | None] = mapped_column(ForeignKey("businesses.id"), nullable=True, index=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(32), default="roadmap", nullable=False)
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    phase: Mapped[str] = mapped_column(String(24), default="immediate")
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    milestone_detail: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(16), default="medium")
    due_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="not_started")
    notes: Mapped[str] = mapped_column(Text, default="")
    completion_evidence: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class DataImportBatch(Base):
    __tablename__ = "data_import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int | None] = mapped_column(ForeignKey("businesses.id"), nullable=True, index=True)
    filename: Mapped[str] = mapped_column(String(240))
    stored_name: Mapped[str] = mapped_column(String(120), unique=True)
    file_type: Mapped[str] = mapped_column(String(12))
    target_category: Mapped[str] = mapped_column(String(40))
    sheet_name: Mapped[str] = mapped_column(String(120), default="")
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    valid_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    column_mapping: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    validation_issues: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    imported_ids: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="committed", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MarketEntity(Base):
    __tablename__ = "market_entities"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    entity_type: Mapped[str] = mapped_column(String(32), default="direct", nullable=False)
    brand_key: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    industry: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    location: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    website_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    origin: Mapped[str] = mapped_column(String(32), default="user_supplied", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="user_supplied", nullable=False)
    observed_at: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class MarketProduct(Base):
    __tablename__ = "market_products"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("market_entities.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    sku_code: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    origin: Mapped[str] = mapped_column(String(32), default="user_supplied", nullable=False)
    source_ref: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="user_supplied", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PriceObservation(Base):
    __tablename__ = "price_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    entity_id: Mapped[int | None] = mapped_column(ForeignKey("market_entities.id"), nullable=True, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("market_products.id"), nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    product_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    channel: Mapped[str] = mapped_column(String(32), default="in_store", nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    price_value: Mapped[float] = mapped_column(Float, nullable=False)
    price_type: Mapped[str] = mapped_column(String(24), default="listed", nullable=False)
    geography: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    observed_date: Mapped[str] = mapped_column(String(10), index=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    source_type: Mapped[str] = mapped_column(String(32), default="user_supplied", nullable=False)
    source_title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="user_supplied", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MarketSignal(Base):
    __tablename__ = "market_signals"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    signal_type: Mapped[str] = mapped_column(String(32), default="news", nullable=False)
    title: Mapped[str] = mapped_column(String(300))
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    geography: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    observed_date: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    published_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    source_title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    source_domain: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    freshness_status: Mapped[str] = mapped_column(String(40), default="publication_date_unavailable", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="observed", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SearchInterestObservation(Base):
    __tablename__ = "search_interest_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    entity_name: Mapped[str] = mapped_column(String(180))
    provider: Mapped[str] = mapped_column(String(80), default="user_import", nullable=False)
    query: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    geography: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    period_date: Mapped[str] = mapped_column(String(10), index=True)
    interest_index: Mapped[float] = mapped_column(Float, nullable=False)
    scale_note: Mapped[str] = mapped_column(String(240), default="Relative index 0-100 (not search volume or market share)", nullable=False)
    source_ref: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="user_supplied", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MarketOpportunity(Base):
    __tablename__ = "market_opportunities"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    segment: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_urls: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    uncertainty: Mapped[str] = mapped_column(Text, default="", nullable=False)
    score_rubric: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="estimated", nullable=False)
    linked_task_id: Mapped[int | None] = mapped_column(ForeignKey("execution_tasks.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class NetworkRelationship(Base):
    __tablename__ = "network_relationships"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    entity_name: Mapped[str] = mapped_column(String(200))
    relationship_type: Mapped[str] = mapped_column(String(32), default="partner", nullable=False)
    location: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    business_relevance: Mapped[str] = mapped_column(Text, default="", nullable=False)
    contact_person: Mapped[str] = mapped_column(String(160), default="", nullable=False)
    contact_email: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    website: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    relationship_owner: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    follow_up_date: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    origin: Mapped[str] = mapped_column(String(32), default="user_supplied", nullable=False)
    source_title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="unverified", nullable=False)
    verification_notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    verification_source: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observed_date: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    market_entity_id: Mapped[int | None] = mapped_column(ForeignKey("market_entities.id"), nullable=True)
    linked_analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True)
    linked_recommendation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    linked_market_signal_id: Mapped[int | None] = mapped_column(ForeignKey("market_signals.id"), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class BusinessInsight(Base):
    __tablename__ = "business_insights"
    __table_args__ = (UniqueConstraint("owner_id", "business_id", "dedup_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    dedup_key: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(40), default="strategy", nullable=False)
    title: Mapped[str] = mapped_column(String(260))
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    why_it_matters: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    data_class: Mapped[str] = mapped_column(String(32), default="calculated", nullable=False)
    limitations: Mapped[str] = mapped_column(Text, default="", nullable=False)
    suggested_action: Mapped[str] = mapped_column(Text, default="", nullable=False)
    freshness_date: Mapped[str] = mapped_column(String(10), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    linked_task_id: Mapped[int | None] = mapped_column(ForeignKey("execution_tasks.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class PerformanceKPI(Base):
    __tablename__ = "performance_kpis"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    unit: Mapped[str] = mapped_column(String(40), default="count", nullable=False)
    period_type: Mapped[str] = mapped_column(String(24), default="monthly", nullable=False)
    target_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    direction: Mapped[str] = mapped_column(String(20), default="higher_better", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class PerformanceEntry(Base):
    __tablename__ = "performance_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    kpi_id: Mapped[int] = mapped_column(ForeignKey("performance_kpis.id"), index=True)
    period_date: Mapped[str] = mapped_column(String(10), index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="actual", nullable=False)
    source_note: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RevenueStream(Base):
    __tablename__ = "revenue_streams"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    pricing_model: Mapped[str] = mapped_column(String(64), default="unit_sale", nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    unit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    variable_cost_per_unit: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class RevenueActual(Base):
    __tablename__ = "revenue_actuals"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    stream_id: Mapped[int | None] = mapped_column(ForeignKey("revenue_streams.id"), nullable=True, index=True)
    period_date: Mapped[str] = mapped_column(String(10), index=True)
    units: Mapped[float | None] = mapped_column(Float, nullable=True)
    gross_revenue: Mapped[float] = mapped_column(Float, nullable=False)
    variable_costs: Mapped[float | None] = mapped_column(Float, nullable=True)
    fixed_costs: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    data_class: Mapped[str] = mapped_column(String(24), default="actual", nullable=False)
    source_note: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("data_import_batches.id"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PipelineItem(Base):
    __tablename__ = "pipeline_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int | None] = mapped_column(ForeignKey("businesses.id"), nullable=True, index=True)
    opportunity_type: Mapped[str] = mapped_column(String(32), default="partnership", nullable=False)
    name: Mapped[str] = mapped_column(String(200))
    stage: Mapped[str] = mapped_column(String(32), default="identified", nullable=False)
    estimated_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    assignee_label: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    expected_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    source_note: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    next_action: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    linked_task_id: Mapped[int | None] = mapped_column(ForeignKey("execution_tasks.id"), nullable=True)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class PipelineStageHistory(Base):
    __tablename__ = "pipeline_stage_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("pipeline_items.id"), index=True)
    from_stage: Mapped[str] = mapped_column(String(32))
    to_stage: Mapped[str] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BusinessAsset(Base):
    __tablename__ = "business_assets"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int | None] = mapped_column(ForeignKey("businesses.id"), nullable=True, index=True)
    analysis_id: Mapped[int | None] = mapped_column(ForeignKey("analyses.id"), nullable=True, index=True)
    asset_type: Mapped[str] = mapped_column(String(32), default="note", nullable=False)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    filename: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    stored_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    content_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    report_id: Mapped[int | None] = mapped_column(ForeignKey("reports.id"), nullable=True)
    snapshot_id: Mapped[int | None] = mapped_column(ForeignKey("intelligence_snapshots.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    actor_email: Mapped[str] = mapped_column(String(254), default="", nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(48), default="", nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    summary: Mapped[str] = mapped_column(String(400), default="", nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(32))
    source_ref: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    metric_label: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    unit: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    engine_version: Mapped[str] = mapped_column(String(40), default="1.0.0-stats", nullable=False)
    horizon: Mapped[int] = mapped_column(Integer, default=3)
    selected_model: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    rmse: Mapped[float | None] = mapped_column(Float, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    result_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)

from pydantic import BaseModel, Field, ConfigDict, model_validator
from uuid import UUID

class FinancialAssumptions(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    price_per_unit: float | None = Field(default=None, ge=0)
    expected_units_per_month: float | None = Field(default=None, ge=0)
    downside_units_per_month: float | None = Field(default=None, ge=0)
    upside_units_per_month: float | None = Field(default=None, ge=0)
    fixed_monthly_costs: float | None = Field(default=None, ge=0)
    variable_cost_per_unit: float | None = Field(default=None, ge=0)
    marketing_budget_monthly: float | None = Field(default=None, ge=0)
    setup_capex: float | None = Field(default=None, ge=0)
    equipment_inventory: float | None = Field(default=None, ge=0)
    deposits_prelaunch: float | None = Field(default=None, ge=0)
    working_capital_reserve: float | None = Field(default=None, ge=0)
    contingency_buffer: float | None = Field(default=None, ge=0)
    available_starting_cash: float | None = Field(default=None, ge=0)
    sales_channel: str = Field(default="", max_length=120)
    operating_model: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def ordered_demand_cases(self):
        low, expected, high = self.downside_units_per_month, self.expected_units_per_month, self.upside_units_per_month
        if low is not None and expected is not None and low > expected:
            raise ValueError("Downside demand must not exceed expected demand")
        if high is not None and expected is not None and high < expected:
            raise ValueError("Upside demand must not be below expected demand")
        return self

class MarketReference(BaseModel):
    field: str = Field(pattern="^(population|serviceable_percent|obtainable_percent|annual_spend_inr)$")
    title: str = Field(min_length=2, max_length=300)
    url: str = Field(default="", max_length=1000)
    observed_on: str = Field(default="", max_length=10)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def valid_reference(self):
        from datetime import date
        from urllib.parse import urlsplit
        if self.url and (urlsplit(self.url).scheme not in {"http", "https"} or not urlsplit(self.url).hostname):
            raise ValueError("Reference URL must be an HTTP or HTTPS URL")
        if self.observed_on:
            try: date.fromisoformat(self.observed_on)
            except ValueError: raise ValueError("Reference date must use YYYY-MM-DD")
        return self

class MarketSizingInputs(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    segment: str = Field(default="", max_length=300)
    geography: str = Field(default="", max_length=160)
    population: float | None = Field(default=None, ge=0, le=1000000000000)
    serviceable_percent: float | None = Field(default=None, ge=0, le=100)
    obtainable_percent: float | None = Field(default=None, ge=0, le=100)
    annual_spend_inr: float | None = Field(default=None, ge=0, le=1000000000)
    methodology: str = Field(default="", max_length=3000)
    demand_evidence: str = Field(default="", max_length=2000)
    entry_constraints: str = Field(default="", max_length=2000)
    references: list[MarketReference] = Field(default_factory=list, max_length=20)

class BusinessIn(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    name: str = Field(min_length=2, max_length=160)
    idea: str = Field(min_length=12, max_length=10000)
    industry: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=160)
    target_customers: str = Field(default="", max_length=1000)
    startup_budget: float | None = Field(default=None, ge=0)
    objectives: str = Field(default="", max_length=2000)
    timeline: str = Field(default="", max_length=120)
    context: str = Field(default="", max_length=4000)
    assumptions: FinancialAssumptions = Field(default_factory=FinancialAssumptions)
    market_sizing: MarketSizingInputs | None = None

class BusinessOut(BusinessIn):
    id: int
    model_config = ConfigDict(from_attributes=True)

class AnalysisIn(BaseModel):
    request_id: UUID | None = None
    business_id: int | None = None
    business: BusinessIn | None = None
    mode: str | None = Field(default=None, pattern="^(demo|gemini)$")

class ScenarioIn(BaseModel):
    business: BusinessIn

class StrategyComparisonIn(BaseModel):
    label: str = Field(min_length=2, max_length=120)
    business: BusinessIn

class FollowupIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    scenario_id: int | None = None

class SampleScenarioIn(ScenarioIn):
    kind: str = Field(default="what_if", pattern="^(what_if|strategy)$")
    label: str = Field(default="", max_length=120)

class SampleFollowupIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    business: BusinessIn | None = None

class SampleReportIn(BaseModel):
    scenarios: list[SampleScenarioIn] = Field(default_factory=list, max_length=20)


class ChatContext(BaseModel):
    analysis_id: int | None = Field(default=None, gt=0)
    report_id: int | None = Field(default=None, gt=0)
    sample_slug: str | None = Field(default=None, max_length=80)

class ChatCreate(ChatContext):
    title: str = Field(default="New conversation", min_length=1, max_length=160)
    response_mode: str | None = Field(default=None, pattern="^(local|gemini)$")

class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    context: ChatContext | None = None
    response_mode: str | None = Field(default=None, pattern="^(local|gemini)$")

class ChatSend(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    request_id: UUID
    attached_asset_ids: list[int] = Field(default_factory=list, max_length=3)

class RegisterIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

class LoginIn(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    role: str
    created_at: str

class ProfileUpdateIn(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)

class AccountSettingsIn(BaseModel):
    default_analysis_mode: str = Field(pattern="^(demo|gemini)$")

class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    confirm_password: str = Field(min_length=8, max_length=128)

class RefreshIntelligenceIn(BaseModel):
    scope: str = Field(default="both", pattern="^(market|competitor|both)$")

class ExecutionTaskCreateIn(BaseModel):
    phase: str = Field(default="immediate", pattern="^(immediate|short_term|medium_term)$")
    title: str = Field(min_length=2, max_length=300)
    milestone_detail: str = Field(default="", max_length=2000)
    priority: str = Field(default="medium", pattern="^(high|medium|low)$")
    due_date: str | None = Field(default=None, max_length=10)

class ExecutionTaskUpdateIn(BaseModel):
    status: str | None = Field(default=None, pattern="^(not_started|in_progress|blocked|completed)$")
    priority: str | None = Field(default=None, pattern="^(high|medium|low)$")
    due_date: str | None = Field(default=None, max_length=10)
    notes: str | None = Field(default=None, max_length=2000)
    completion_evidence: str | None = Field(default=None, max_length=2000)

class ReassessIn(BaseModel):
    reason: str = Field(min_length=3, max_length=200)
    notes: str = Field(default="", max_length=2000)
    snapshot_id: int | None = None
    business: BusinessIn | None = None




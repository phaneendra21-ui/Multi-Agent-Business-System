from app.agents import run_analysis, AGENTS, run_agent_independently
from app.main import app
from app.reports import pdf_report, docx_report
from app.config import settings
from app.database import SessionLocal
from app.models import Business
from fastapi.testclient import TestClient
from tests.conftest import login_or_register
import time

client = TestClient(app)


def _auth():
    login_or_register(client)
    return client

def test_seven_agent_demo_and_decision():
    b={"name":"Campus Pantry","idea":"Online grocery delivery for university students","industry":"Retail","location":"Pune","target_customers":"Students","startup_budget":250000,"objectives":"Pilot and validate","timeline":"6 months","context":""}
    result=run_analysis(b,"demo")
    assert set(result["agents"])=={"intake","market","competitor","technology","finance","risk","strategy"}
    assert result["decision"]["decision"] in {"PROCEED","PROCEED WITH CAUTION","RECONSIDER"}
    assert result["agents"]["finance"]["startup_costs"] == 250000
    assert result["agents"]["finance"]["break_even_units_per_month"] is None

def test_demo_has_sample_evidence_labels():
    b={"name":"Idea","idea":"A small subscription service for local makers","industry":"Retail","location":"","target_customers":"Local shoppers","startup_budget":None,"objectives":"Test demand","timeline":"","context":""}
    result=run_analysis(b,"demo")
    assert "no break-even estimate" in result["agents"]["finance"]["assumptions"][0]
    assert "no live market research" in result["agents"]["market"]["evidence"]

def test_each_agent_runs_independently_in_demo():
    b={"name":"Sample","idea":"A subscription service for neighborhood businesses","industry":"Services","location":"Pune","target_customers":"Local businesses","startup_budget":10000,"objectives":"Validate demand","timeline":"","context":""}
    for name in AGENTS:
        output=run_agent_independently(name,b,"demo",{})
        assert isinstance(output,dict) and output

def test_demo_decision_accounts_for_missing_financial_inputs():
    b={"name":"Sample","idea":"A subscription service for neighborhood businesses","industry":"Services","location":"Pune","target_customers":"Local businesses","startup_budget":10000,"objectives":"Validate demand","timeline":"","context":""}
    result=run_analysis(b,"demo")
    assert result["decision"]["decision"] == "PROCEED WITH CAUTION"
    assert any("Break-even" in line for line in result["decision"]["rationale"])

def test_failed_specialist_forces_reconsideration():
    from app.agents import _synthesize
    result=_synthesize({"_failed_agents":["finance"],"risk":{"risks":[{"title":"Supply chain bottleneck","severity":12}]}})
    assert result["decision"] == "RECONSIDER"
    assert result["unavailable_agents"] == ["finance"]
    assert result["swot"]["threats"] == ["Supply chain bottleneck"]

def test_failed_specialist_does_not_request_live_synthesis(monkeypatch):
    import app.agents as agents
    original=agents.run_agent_independently
    def run(name,business,mode,prior=None):
        if name=='risk': raise RuntimeError('Unavailable')
        if name=='strategy': raise AssertionError('Synthesis should be restricted')
        return original(name,business,'demo',prior)
    monkeypatch.setattr(agents,'run_agent_independently',run)
    result=agents.run_analysis({'name':'Example','idea':'A local subscription service'},'gemini')
    assert result['agent_status']['risk']=='failed'
    assert result['decision']['decision']=='RECONSIDER'
    assert result['decision']['unavailable_agents']==['risk']

def test_tavily_provider_preserves_returned_sources(monkeypatch):
    from app.services import research_provider
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return {"results":[{"title":"Local survey","url":"https://example.test/report","content":"Survey description","score":0.91}]}
    calls=[]
    monkeypatch.setattr(research_provider.settings,"tavily_api_key","server-secret")
    monkeypatch.setattr(research_provider.httpx,"post",lambda *args,**kwargs:(calls.append((args,kwargs)) or FakeResponse()))
    data=research_provider.TavilyResearchProvider().market_context({"industry":"Food","location":"Pune"})
    assert data["sources"][0]["url"]=="https://example.test/report"
    assert data["sources"][0]["retrieved_at"]
    assert data["sources"][0]["url_verification"].startswith("HTTPS URL returned")
    assert data["evidence_assessment"]["quality"]=="Limited"
    assert calls[0][1]["json"]["api_key"]=="server-secret"

def test_gemini_market_receives_only_provider_sources(monkeypatch):
    import app.agents as agents
    sources=[{"title":"Trade association overview","url":"https://example.test/overview","description":"Provider-returned evidence","score":0.8}]
    monkeypatch.setattr(agents.settings,"tavily_api_key","test-key")
    monkeypatch.setattr(agents.TavilyResearchProvider,"market_context",lambda self,b:{"sources":sources,"evidence_classification":"Live web search results; verify source quality and recency"})
    monkeypatch.setattr(agents,"generate_json",lambda instruction,payload:{"attractiveness":"Needs review","score":None,"opportunities":[],"challenges":[],"trends":[],"evidence":"Source claims require review."})
    result=agents.run_agent_independently("market",{"name":"Example","idea":"A long enough example business idea"},"gemini")
    assert result["sources"]==sources
    assert result["evidence_classification"].startswith("Live web search")

def test_gemini_competitor_agent_uses_retrieved_sources(monkeypatch):
    import app.agents as agents
    sources=[{"title":"Local directory","url":"https://example.test/competitors","description":"Provider-returned listings","score":0.7}]
    monkeypatch.setattr(agents.settings,"tavily_api_key","test-key")
    monkeypatch.setattr(agents.TavilyResearchProvider,"competitor_context",lambda self,b:{"sources":sources,"evidence_classification":"Live competitor search results"})
    monkeypatch.setattr(agents,"generate_json",lambda instruction,payload:{"competitors":[],"differentiation":[],"positioning":"Needs validation"})
    result=agents.run_agent_independently("competitor",{"name":"Example","idea":"A neighborhood shop and online delivery service"},"gemini")
    assert result["sources"]==sources
    assert result["evidence_classification"]=="Live competitor search results"

def test_gemini_retries_non_object_response(monkeypatch):
    from types import SimpleNamespace
    from app.services import gemini_client
    monkeypatch.setattr(gemini_client.settings,"gemini_api_key","configured-test-key")
    calls=[]
    responses=iter([SimpleNamespace(text='["invalid"]'),SimpleNamespace(text='{"ok": true}')])
    class Models:
        def generate_content(self,**kwargs):
            calls.append(kwargs)
            return next(responses)
    monkeypatch.setattr(gemini_client,"_client",lambda key:SimpleNamespace(models=Models()))
    assert gemini_client.generate_json("Return JSON",{"x":1})=={"ok":True}
    assert len(calls)==2
    assert calls[1]["config"]["system_instruction"].endswith("Return one complete JSON object only, with no markdown or surrounding text.")

def test_gemini_retries_transient_service_errors(monkeypatch):
    from types import SimpleNamespace
    from app.services import gemini_client
    calls=[]
    class Unavailable(Exception):
        code=503
    class Models:
        def generate_content(self,**kwargs):
            calls.append(kwargs)
            if len(calls)<3: raise Unavailable()
            return SimpleNamespace(text='{"ready": true}')
    monkeypatch.setattr(gemini_client.settings,"gemini_api_key","test-key")
    monkeypatch.setattr(gemini_client.settings,"gemini_max_attempts",4)
    monkeypatch.setattr(gemini_client,"sleep",lambda seconds:None)
    monkeypatch.setattr(gemini_client,"_client",lambda key:SimpleNamespace(models=Models()))
    assert gemini_client.generate_json("Return JSON",{})=={"ready":True}
    assert len(calls)==3

def test_gemini_repairs_only_missing_agent_fields(monkeypatch):
    import app.agents as agents
    responses=iter([
        {"requirements":["Pilot web service"],"complexity":"Moderate"},
        {"requirements":["Pilot web service"],"complexity":"Moderate"},
        {"risks":["Delivery reliability needs validation"]},
    ])
    prompts=[]
    def fake_generate(instruction,payload):
        prompts.append(instruction)
        return next(responses)
    monkeypatch.setattr(agents,"generate_json",fake_generate)
    result=agents.run_agent_independently("technology",{"name":"Example","idea":"A local delivery coordination service"},"gemini")
    assert result["risks"]==["Delivery reliability needs validation"]
    assert "missing fields" in prompts[-1]

def test_health_and_business_crud():
    _auth()
    assert client.get("/api/health").status_code == 200
    data={"name":"Test Venture","idea":"A useful validated business concept","industry":"Services","location":"Pune","target_customers":"Local firms","startup_budget":10000,"objectives":"Pilot","timeline":"3 months","context":""}
    created=client.post("/api/businesses",json=data)
    assert created.status_code == 201
    business_id=created.json()["id"]
    assert client.get(f"/api/businesses/{business_id}").json()["name"] == data["name"]
    with SessionLocal() as fresh_session:
        assert fresh_session.get(Business,business_id).name == data["name"]
    assert client.put(f"/api/businesses/{business_id}",json={**data,"name":"Renamed Venture"}).json()["name"] == "Renamed Venture"
    assert client.delete(f"/api/businesses/{business_id}").status_code == 204

def test_report_bytes_are_generated():
    b={"name":"Test Venture","idea":"An original local business idea"}
    result={"agents":{"market":{"evidence":"Hypothesis"}},"decision":{"decision":"PROCEED WITH CAUTION","disclaimer":"Decision support only"}}
    assert pdf_report(b,result).startswith(b"%PDF")
    assert docx_report(b,result).startswith(b"PK")

def test_deterministic_financial_model_covers_cases_and_cashflow():
    from app.services.financial_analysis import calculate_financials
    business={"startup_budget":10000,"assumptions":{"price_per_unit":100,"expected_units_per_month":200,"downside_units_per_month":100,"upside_units_per_month":300,"fixed_monthly_costs":5000,"variable_cost_per_unit":40,"marketing_budget_monthly":500}}
    result=calculate_financials(business)
    assert result["status"]=="complete"
    expected=result["expected_case"]
    assert expected["monthly_revenue"]==20000
    assert expected["monthly_gross_profit"]==12000
    assert expected["monthly_net_profit"]==6500
    assert expected["break_even_units_per_month"]==92
    assert expected["annual_roi_percent"]==780
    assert expected["cash_flow_12_months"][0]["cumulative_cash_flow"]==-3500
    assert [case["case"] for case in result["cases"]]==["Downside","Expected","Upside"]

def test_incomplete_financial_inputs_do_not_create_estimates():
    from app.services.financial_analysis import calculate_financials
    result=calculate_financials({"startup_budget":10000,"assumptions":{}})
    assert result["status"]=="incomplete"
    assert result["cases"]==[]
    assert "Price" in " ".join(result["missing_inputs"])

def test_financial_edge_cases_and_validation():
    import pytest
    from app.schemas import BusinessIn, FinancialAssumptions
    from app.services.financial_analysis import calculate_financials
    assumptions={"price_per_unit":10,"variable_cost_per_unit":10,"expected_units_per_month":2,"downside_units_per_month":1,"upside_units_per_month":3,"fixed_monthly_costs":5,"marketing_budget_monthly":0}
    result=calculate_financials({"startup_budget":0,"assumptions":assumptions})
    assert result["expected_case"]["break_even_units_per_month"] is None
    assert result["expected_case"]["annual_roi_percent"] is None
    for invalid in (float("inf"), float("nan"), -1):
        with pytest.raises(ValueError):
            calculate_financials({"startup_budget":invalid,"assumptions":assumptions})
        with pytest.raises(ValueError):
            FinancialAssumptions(price_per_unit=invalid)
        with pytest.raises(ValueError):
            BusinessIn(name="Example",idea="A business for testing",startup_budget=invalid)
    with pytest.raises(ValueError):
        calculate_financials({"startup_budget":10,"assumptions":{**assumptions,"downside_units_per_month":4}})

def test_demo_specialists_and_priorities_vary_by_sector():
    profiles=[
        {"name":"FreshCart","industry":"Grocery retail","idea":"Grocery delivery for local households"},
        {"name":"LearnLoop","industry":"Education technology","idea":"Adaptive learning for school students"},
        {"name":"TerraPack","industry":"Sustainable manufacturing","idea":"Compostable food packaging for restaurants"},
    ]
    results=[run_analysis(profile,"demo") for profile in profiles]
    assert len({tuple(r["decision"]["priorities"]) for r in results})==3
    assert len({tuple(r["agents"]["technology"]["requirements"]) for r in results})==3
    assert len({r["agents"]["risk"]["risks"][0]["risk"] for r in results})==3
    assert all("Demo" in r["agents"]["market"]["evidence_classification"] for r in results)

def test_tavily_deduplicates_and_labels_old_sources(monkeypatch):
    from app.services import research_provider
    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return {"results":[
            {"url":"https://example.test/a?utm_source=test","title":"","score":0.8,"published_date":"2010-01-01"},
            {"url":"https://example.test/a#section","score":0.9},
            {"url":"https://example.test/b","score":0.7,"published_date":"2011-01-01"},
            {"url":"file:///invalid"}, None, {"url":"not a url"}]}
    monkeypatch.setattr(research_provider.httpx,"post",lambda *a,**kw:FakeResponse())
    result=research_provider.TavilyResearchProvider()._search("example")
    assert len(result["sources"])==2
    assert result["sources"][0]["title"]=="Untitled source"
    assessment=result["evidence_assessment"]
    assert assessment["duplicate_count"]==1 and assessment["skipped_result_count"]==3
    assert assessment["quality"]=="Limited; retrieved sources are dated"

def test_gemini_finance_uses_only_deterministic_calculation(monkeypatch):
    import app.agents as agents
    def unexpected(*args,**kwargs): raise AssertionError("Finance must not request model arithmetic")
    monkeypatch.setattr(agents,"generate_json",unexpected)
    result=agents.run_agent_independently("finance",{"startup_budget":100,"assumptions":{}},"gemini")
    assert result["calculation"]["status"]=="incomplete"

def test_analysis_workflow_persists_and_downloads_reports():
    _auth()
    data={"mode":"demo","business":{"name":"Workflow Venture","idea":"Subscription produce boxes delivered to city homes","industry":"Food","location":"Pune","target_customers":"Urban households","startup_budget":40000,"objectives":"Test repeat demand","timeline":"Quarter","context":"","assumptions":{"price_per_unit":120,"expected_units_per_month":500,"downside_units_per_month":250,"upside_units_per_month":750,"fixed_monthly_costs":20000,"variable_cost_per_unit":60,"marketing_budget_monthly":5000}}}
    response=client.post("/api/analyses",json=data)
    assert response.status_code==202
    analysis_id=response.json()["id"]
    result=None
    for _ in range(80):
        result=client.get(f"/api/analyses/{analysis_id}").json()
        if result["status"] in {"completed","failed"}: break
        time.sleep(.1)
    assert result["status"]=="completed", result.get("error")
    assert len(result["result"]["agents"])==7
    assert result["result"]["business_snapshot"]["assumptions"]["price_per_unit"]==120
    assert result["result"]["agents"]["finance"]["calculation"]["status"]=="complete"
    assert result["result"]["decision"]["roadmap"]["immediate"]
    executions=client.get(f"/api/analyses/{analysis_id}/executions")
    assert executions.status_code==200 and len(executions.json())==7
    assert client.get(f"/api/analyses/{analysis_id}/report/pdf").content.startswith(b"%PDF")
    assert client.get(f"/api/analyses/{analysis_id}/report/docx").content.startswith(b"PK")
    history=client.get("/api/reports")
    assert {row["format"] for row in history.json() if row["analysis_id"]==analysis_id}=={"pdf","docx"}
    question=client.post(f"/api/analyses/{analysis_id}/followups",json={"question":"Which risk has the greatest impact?"})
    assert question.status_code==201 and "saved risk assessment" in question.json()["answer"]
    changed={**data["business"],"startup_budget":60000}
    created=client.post(f"/api/analyses/{analysis_id}/scenarios",json={"business":changed})
    assert created.status_code==202
    scenario_id=created.json()["id"]
    scenario=None
    for _ in range(80):
        scenario=client.get(f"/api/scenarios/{scenario_id}").json()
        if scenario["status"] in {"completed","failed"}: break
        time.sleep(.1)
    assert scenario["status"]=="completed", scenario.get("error")
    assert scenario["business_profile"]["startup_budget"]==60000
    assert scenario["result"]["agents"]["finance"]["startup_costs"]==60000
    assert scenario["result"]["agent_status"]["market"]=="reused"
    assert scenario["result"]["agent_status"]["finance"]=="completed"
    assert scenario["result"]["comparison"]["original_decision"]=="PROCEED WITH CAUTION"
    assert client.get(f"/api/analyses/{analysis_id}").json()["business"]["startup_budget"]==40000
    history=client.get(f"/api/analyses/{analysis_id}/history").json()
    assert history["original_profile"]["startup_budget"]==40000
    assert len(history["scenarios"])==1
    business_id=result["business_id"]
    updated=client.put(f"/api/businesses/{business_id}",json={**data["business"],"name":"Edited business record"})
    assert updated.status_code==200
    assert client.get(f"/api/analyses/{analysis_id}").json()["business"]["name"]=="Workflow Venture"

def test_strategy_comparison_is_saved_separately_and_preserves_original():
    _auth()
    data={"mode":"demo","business":{"name":"Channel Comparison","idea":"A subscription food service for office workers","industry":"Food","location":"Pune","target_customers":"Office workers","startup_budget":50000,"objectives":"Validate repeat demand","timeline":"Pilot","context":"","assumptions":{}}}
    created=client.post("/api/analyses",json=data).json(); aid=created["id"]
    for _ in range(80):
        analysis=client.get(f"/api/analyses/{aid}").json()
        if analysis["status"] in {"completed","failed"}: break
        time.sleep(.1)
    assert analysis["status"]=="completed"
    alternative={**data["business"],"assumptions":{"sales_channel":"Online subscription","operating_model":"Scheduled direct delivery"}}
    queued=client.post(f"/api/analyses/{aid}/strategies",json={"label":"Online subscription launch","business":alternative})
    assert queued.status_code==202
    sid=queued.json()["id"]
    for _ in range(80):
        revised=client.get(f"/api/scenarios/{sid}").json()
        if revised["status"] in {"completed","failed"}: break
        time.sleep(.1)
    assert revised["status"]=="completed", revised.get("error")
    assert revised["kind"]=="strategy" and revised["label"]=="Online subscription launch"
    assert revised["business_profile"]["assumptions"]["sales_channel"]=="Online subscription"
    assert client.get(f"/api/analyses/{aid}/strategies").json()[0]["id"]==sid
    assert client.get(f"/api/analyses/{aid}").json()["business"]["assumptions"]["sales_channel"]==""

def test_gemini_requires_a_server_credential():
    if settings.gemini_api_key: return
    _auth()
    data={"mode":"gemini","business":{"name":"Gemini Gate","idea":"A useful subscription business for families","industry":"Services","location":"Pune","target_customers":"Families","startup_budget":10000,"objectives":"Pilot","timeline":"","context":""}}
    response=client.post("/api/analyses",json=data)
    assert response.status_code==400
    assert "not configured" in response.json()["detail"].lower()

def test_health_exposes_configuration_flags_not_secret_values():
    response=client.get("/api/health")
    assert response.status_code==200
    payload=response.json()
    assert isinstance(payload["gemini_configured"],bool)
    assert isinstance(payload["tavily_configured"],bool)
    assert "GEMINI_API_KEY" not in payload and "TAVILY_API_KEY" not in payload

def test_error_redaction_removes_configured_credentials(monkeypatch):
    from app.main import _safe_error
    monkeypatch.setattr(settings,"gemini_api_key","test-gemini-secret")
    monkeypatch.setattr(settings,"tavily_api_key","test-tavily-secret")
    message=_safe_error(RuntimeError("request failed with test-gemini-secret and test-tavily-secret"))
    assert "test-gemini-secret" not in message and "test-tavily-secret" not in message
    assert "[REDACTED]" in message

def test_cors_allows_the_local_vite_origin():
    for origin in ["http://localhost:5173","http://127.0.0.1:5173"]:
        response=client.options("/api/businesses",headers={"Origin":origin,"Access-Control-Request-Method":"POST"})
        assert response.status_code==200
        assert response.headers["access-control-allow-origin"]==origin


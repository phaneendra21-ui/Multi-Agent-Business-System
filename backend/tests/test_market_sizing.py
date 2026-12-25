from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from docx import Document
from fastapi.testclient import TestClient
from app.main import app, pool
from tests.conftest import login_or_register
from app.schemas import BusinessIn
from app.services.market_sizing import calculate_market_size
from app.services import gemini_client

client=TestClient(app)

def profile(**changes):
    sizing={"segment":"Local subscribers","geography":"Pune","population":10000,
            "serviceable_percent":25,"obtainable_percent":10,"annual_spend_inr":1200,
            "methodology":"Pilot catchment and subscription assumptions.",
            "references":[{"field":"population","title":"Owner survey","url":"","observed_on":"2026-10-01"}]}
    sizing.update(changes)
    return {"name":"Market sizing test","idea":"A local subscription service for households.",
            "industry":"Services","location":"Pune","target_customers":"Households","market_sizing":sizing}

@pytest.mark.parametrize("population,share,capture,spend,expected",[
    (10000,25,10,1200,(12000000,3000000,300000)),
    (1800,30,12,90000,(162000000,48600000,5832000)),
    (0,100,100,100,(0,0,0)),
])
def test_market_calculation(population,share,capture,spend,expected):
    b=BusinessIn(**profile(population=population,serviceable_percent=share,
                        obtainable_percent=capture,annual_spend_inr=spend)).model_dump()
    result=calculate_market_size(b)
    assert result["status"]=="complete"
    assert tuple(result["values"].values())==expected
    assert result["references"][0]["title"]=="Owner survey"

def test_missing_and_invalid_inputs():
    login_or_register(client)
    result=calculate_market_size(profile(population=None))
    assert result["status"]=="incomplete" and result["values"] is None
    assert "population" in result["missing_inputs"]
    assert client.post("/api/businesses",json=profile(serviceable_percent=101)).status_code==422
    assert client.post("/api/businesses",json=profile(obtainable_percent=-1)).status_code==422
    assert client.post("/api/businesses",json=profile(references=[{"field":"population","title":"Survey","observed_on":"bad"}])).status_code==422

def test_sample_sizing_and_reports():
    login_or_register(client)
    for item in client.get("/api/samples").json():
        path="/api/samples/"+item["slug"]
        sample=client.get(path).json()
        sizing=sample["result"]["agents"]["market"]["market_sizing"]
        assert sizing["status"]=="complete"
        assert sizing["values"]["tam_inr"]>=sizing["values"]["sam_inr"]>=sizing["values"]["som_inr"]
        response=client.post(path+"/report/docx",json={})
        text=" ".join(p.text for p in Document(BytesIO(response.content)).paragraphs)
        assert "Market sizing" in text and "tam_inr" in text
        edited=sample["business"]
        edited["market_sizing"]["obtainable_percent"]=5
        response=client.post(path+"/scenarios",json={"business":edited})
        assert response.status_code==200
        revised=response.json()
        assert "market" in revised["affected_agents"]
        assert revised["result"]["agents"]["market"]["market_sizing"]["values"]["som_inr"] < sizing["values"]["som_inr"]

def test_repeated_analysis_request_is_idempotent(monkeypatch,isolated_database):
    login_or_register(client)
    submitted=[]
    monkeypatch.setattr(pool,"submit",lambda *args:submitted.append(args))
    request={"request_id":str(uuid4()),"mode":"demo","business":profile()}
    first=client.post("/api/analyses",json=request)
    second=client.post("/api/analyses",json=request)
    assert first.status_code==second.status_code==202
    assert first.json()["id"]==second.json()["id"] and len(submitted)==1
    request["business"]["name"]="Different inputs"
    assert client.post("/api/analyses",json=request).status_code==409

def test_retry_after_respected_without_live_calls(monkeypatch):
    class Temporary(Exception):
        code=503
        response=SimpleNamespace(headers={"retry-after":"3"})
    calls=[]; delays=[]
    def generate(**kw):
        calls.append(kw)
        if len(calls)==1: raise Temporary()
        return "ok"
    monkeypatch.setattr(gemini_client.settings,"gemini_max_attempts",3)
    monkeypatch.setattr(gemini_client,"sleep",delays.append)
    assert gemini_client._generate(SimpleNamespace(models=SimpleNamespace(generate_content=generate)))=="ok"
    assert delays==[3] and len(calls)==2

def test_long_retry_after_and_nontransient_stop(monkeypatch):
    class Limited(Exception):
        code=429
        response=SimpleNamespace(headers={"retry-after":"120"})
    calls=[]
    def generate(**kw):
        calls.append(kw);raise Limited()
    monkeypatch.setattr(gemini_client,"sleep",lambda n:pytest.fail("Must not wait beyond limit"))
    with pytest.raises(gemini_client.ProviderFailure,match="quota or rate limit"):
        gemini_client._generate(SimpleNamespace(models=SimpleNamespace(generate_content=generate)))
    assert len(calls)==1


def test_retrieved_reference_match_is_not_claim_verification():
    business=profile(references=[{"field":"population","title":"Survey",
                                  "url":"https://example.org/survey","observed_on":"2026-10-01"}])
    result=calculate_market_size(business,[{"title":"Survey","url":"https://example.org/survey",
                                          "retrieved_at":"2026-10-02T00:00:00Z"}])
    assert result["reference_matches"][0]["field"]=="population"
    assert "requires review" in result["reference_matches"][0]["status"]
    assert "annual_spend_inr" in result["inputs_without_references"]

@pytest.fixture
def isolated_database(tmp_path,monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    import app.main as main
    from app.database import Base, get_db
    engine=create_engine("sqlite:///"+(tmp_path/"test.db").as_posix(),connect_args={"check_same_thread":False})
    Base.metadata.create_all(engine)
    factory=sessionmaker(bind=engine,expire_on_commit=False)
    def dependency():
        with factory() as db: yield db
    app.dependency_overrides[get_db]=dependency
    monkeypatch.setattr(main,"SessionLocal",factory)
    monkeypatch.setattr(main.pool,"submit",lambda fn,*args:fn(*args))
    yield factory
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    app.dependency_overrides.pop(get_db,None)
    engine.dispose()

def test_persisted_market_workflow_and_scenario(isolated_database):
    login_or_register(client)
    response=client.post("/api/analyses",json={"mode":"demo","business":profile()})
    assert response.status_code==202
    analysis=client.get("/api/analyses/"+str(response.json()["id"])).json()
    assert analysis["status"]=="completed"
    assert analysis["result"]["agents"]["market"]["market_sizing"]["values"]["som_inr"]==300000
    revised=profile(obtainable_percent=20)
    scenario=client.post(f"/api/analyses/{analysis['id']}/scenarios",json={"business":revised})
    assert scenario.status_code==202
    saved=client.get("/api/scenarios/"+str(scenario.json()["id"])).json()
    assert saved["status"]=="completed"
    assert saved["result"]["comparison"]["metrics"]["som_inr"]=={"original":300000,"revised":600000}
    assert client.get("/api/analyses/"+str(analysis["id"])).json()["result"]["agents"]["market"]["market_sizing"]["values"]["som_inr"]==300000
    for fmt in ("pdf","docx"):
        assert client.get(f"/api/analyses/{analysis['id']}/report/{fmt}").status_code==200

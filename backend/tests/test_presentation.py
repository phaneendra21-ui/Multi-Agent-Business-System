from io import BytesIO
from docx import Document
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Analysis, Business, Scenario
from tests.conftest import login_or_register

client=TestClient(app)

def counts():
    with SessionLocal() as db:
        return tuple(db.query(model).count() for model in (Business,Analysis,Scenario))

def test_samples_are_complete_without_external_services(monkeypatch):
    import app.agents as agents
    from app.services.research_provider import TavilyResearchProvider
    def unavailable(*args,**kwargs): raise AssertionError("External services must not be called")
    monkeypatch.setattr(agents,"generate_json",unavailable)
    monkeypatch.setattr(TavilyResearchProvider,"_search",unavailable)
    before=counts()
    login_or_register(client)
    catalog=client.get('/api/samples').json()
    assert len(catalog)==3
    priorities=set()
    for item in catalog:
        sample=client.get('/api/samples/'+item['slug']).json()
        result=sample['result']
        assert sample['status']=='completed' and result['data_classification']=='DEMO DATA'
        assert len(result['agents'])==7 and set(result['agent_status'].values())=={'completed'}
        assert result['agents']['finance']['calculation']['status']=='complete'
        assert not result['agents']['market']['sources']
        assert result['decision']['roadmap']['immediate']
        assert {s['kind'] for s in sample['scenarios']}=={'what_if','strategy'}
        assert sample['followups'][0]['answer']
        priorities.add(tuple(result['decision']['priorities']))
    assert len(priorities)==3
    assert counts()==before


def test_upgraded_samples_have_distinct_decisions_arithmetic_consistency_and_honest_labels():
    decisions = {}
    for slug in ("campus-cart", "learnloop-ai", "terraform-pack"):
        sample = client.get(f"/api/samples/{slug}").json()
        res = sample["result"]
        agents = res["agents"]
        dec = res["decision"]
        decisions[slug] = dec["decision"]

        # Distinct SWOT, roadmap, market score, and evidence assessment
        assert all(dec["swot"].get(k) for k in ("strengths", "weaknesses", "opportunities", "threats"))
        assert agents["market"]["score"] is not None
        assert "DEMO DATA" in agents["market"]["evidence_assessment"]["basis"]
        assert "DEMO DATA" in agents["competitor"]["evidence_assessment"]["basis"]
        assert not agents["market"]["sources"] and not agents["competitor"].get("sources")
        assert len(sample["followups"]) == 3

        # TAM/SAM/SOM arithmetic check
        sizing = agents["market"]["market_sizing"]
        inp = sizing["inputs"]
        vals = sizing["values"]
        expected_tam = inp["population"] * inp["annual_spend_inr"]
        expected_sam = expected_tam * (inp["serviceable_percent"] / 100.0)
        expected_som = expected_sam * (inp["obtainable_percent"] / 100.0)
        assert abs(vals["tam_inr"] - expected_tam) < 0.01
        assert abs(vals["sam_inr"] - expected_sam) < 0.01
        assert abs(vals["som_inr"] - expected_som) < 0.01
        for ref in sizing.get("references", []):
            assert ref.get("url", "") == ""  # Never fabricate URLs

        # Financial cases arithmetic check
        assump = sample["business"]["assumptions"]
        calc = agents["finance"]["calculation"]
        for case in calc["cases"]:
            units_key = {"Downside": "downside_units_per_month", "Expected": "expected_units_per_month", "Upside": "upside_units_per_month"}[case["case"]]
            units = assump[units_key]
            rev = units * assump["price_per_unit"]
            gp = units * (assump["price_per_unit"] - assump["variable_cost_per_unit"])
            np_val = gp - assump["fixed_monthly_costs"] - assump["marketing_budget_monthly"]
            assert abs(case["monthly_revenue"] - rev) < 0.01
            assert abs(case["monthly_gross_profit"] - gp) < 0.01
            assert abs(case["monthly_net_profit"] - np_val) < 0.01

    assert decisions == {
        "campus-cart": "PROCEED",
        "learnloop-ai": "PROCEED WITH CAUTION",
        "terraform-pack": "RECONSIDER",
    }

def test_sample_scenarios_followups_and_reports_do_not_change_saved_data():
    login_or_register(client)
    before=counts()
    for item in client.get('/api/samples').json():
        path='/api/samples/'+item['slug']
        original=client.get(path).json()
        business={**original['business'],'startup_budget':original['business']['startup_budget']+10000}
        response=client.post(path+'/scenarios',json={'business':business,'kind':'what_if'})
        assert response.status_code==200
        scenario=response.json()
        assert scenario['changed_fields']==['startup_budget']
        assert scenario['result']['comparison']['metrics']['expected_monthly_net_profit_inr']['revised'] is not None
        follow=client.post(path+'/followups',json={'question':'Explain the financial assumptions','business':business})
        assert follow.status_code==200 and 'deterministic' in follow.json()['answer'].lower()
        for fmt,signature in [('pdf',b'%PDF'),('docx',b'PK')]:
            report=client.post(path+'/report/'+fmt,json={'scenarios':[{'business':business,'kind':'what_if'}]})
            assert report.status_code==200 and report.content.startswith(signature)
            if fmt=='docx':
                text=' '.join(p.text for p in Document(BytesIO(report.content)).paragraphs)
                assert 'DEMO DATA' in text and 'Saved scenario comparisons' in text
        assert client.get(path).json()==original
    assert counts()==before

def test_missing_sample_and_unchanged_scenario_are_rejected():
    login_or_register(client)
    assert client.get('/api/samples/unknown').status_code==404
    sample=client.get('/api/samples/campus-cart').json()
    assert client.post('/api/samples/campus-cart/scenarios',json={'business':sample['business']}).status_code==422

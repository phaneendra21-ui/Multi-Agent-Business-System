import json
from io import BytesIO
from html import escape
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from docx import Document

def _json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, default=str)

def _lines(result: dict, scenarios: list[dict] | None = None):
    if result.get("data_classification") == "DEMO DATA" or result.get("mode") == "demo":
        yield ("Data classification", "DEMO DATA. Business assumptions and findings are illustrative. No live market evidence is represented.")
    elif result.get("mode") == "gemini":
        sources = any(result.get("agents", {}).get(name, {}).get("sources") for name in ("market", "competitor"))
        yield ("Data classification", "Gemini analysis. " + ("Tavily retrieved sources require verification." if sources else "No retrieved web sources were saved."))
    decision = result.get("decision") or {}
    agents = result.get("agents") or {}
    yield ("Final decision", decision.get("decision", "Pending"))
    yield ("Decision rationale", "\n".join(decision.get("rationale", [])) or "No rationale recorded.")
    sizing = agents.get("market", {}).get("market_sizing")
    if sizing:
        yield ("Market sizing - annual INR", _json(sizing))
    finance = agents.get("finance", {}).get("calculation", {})
    if finance:
        yield ("Financial scenario analysis", _json(finance))
    for agent_name in ("market", "competitor"):
        evidence = agents.get(agent_name, {})
        if evidence:
            yield (f"{agent_name.title()} evidence assessment", _json({"classification": evidence.get("evidence_classification"), "assessment": evidence.get("evidence_assessment"), "sources": evidence.get("sources", [])}))
    roadmap = decision.get("roadmap")
    if roadmap:
        yield ("Implementation roadmap", _json(roadmap))
    yield ("Specialist agent findings", _json(agents))
    completed_scenarios = [s for s in (scenarios or []) if s.get("status") == "completed"]
    if completed_scenarios:
        summaries = [{"label":s.get("label"),"kind":s.get("kind"),"changed_fields":s.get("changed_fields"),"affected_agents":s.get("affected_agents"),"comparison":(s.get("result") or {}).get("comparison"),"recommendation":((s.get("result") or {}).get("decision") or {}).get("decision")} for s in completed_scenarios]
        yield ("Saved scenario comparisons", _json(summaries))
    yield ("Disclaimer", decision.get("disclaimer", "Decision support only. Validate assumptions before investment."))

def pdf_report(business: dict, result: dict, scenarios: list[dict] | None = None) -> bytes:
    buf=BytesIO()
    doc=SimpleDocTemplate(buf,pagesize=letter,title="Intelligent Business Strategy Report")
    styles=getSampleStyleSheet()
    flow=[Paragraph("Intelligent Business Strategy and Decision Support Platform",styles["Title"]),Paragraph(escape(business.get("name","Business analysis")),styles["Heading1"]),Paragraph(escape(business.get("idea","") or ""),styles["BodyText"]),Spacer(1,12)]
    for title, body in _lines(result, scenarios):
        flow += [Paragraph(escape(title),styles["Heading2"]),Paragraph(escape(str(body)).replace("\n", "<br/>"),styles["BodyText"]),Spacer(1,8)]
    def footer(canvas, document):
        canvas.saveState(); canvas.setFont("Helvetica", 8); canvas.setFillColor(colors.grey)
        canvas.drawString(42, 28, "Decision support only · validate assumptions before investment")
        canvas.drawRightString(570, 28, f"Page {document.page}"); canvas.restoreState()
    doc.build(flow,onFirstPage=footer,onLaterPages=footer)
    return buf.getvalue()

def docx_report(business: dict, result: dict, scenarios: list[dict] | None = None) -> bytes:
    doc=Document(); doc.add_heading("Intelligent Business Strategy and Decision Support Platform",0); doc.add_heading(business.get("name","Business analysis"),1); doc.add_paragraph(business.get("idea","") or "")
    for title, body in _lines(result, scenarios):
        doc.add_heading(title,2); doc.add_paragraph(str(body))
    buf=BytesIO(); doc.save(buf); return buf.getvalue()

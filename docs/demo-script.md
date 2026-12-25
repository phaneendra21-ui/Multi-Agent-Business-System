# Stratwise Product Walkthrough (5–7 Minutes, Offline-Safe)

This walkthrough uses local Demo mode and bundled sample snapshots so it completes reliably without external Gemini/Tavily network calls.

## 0:00 – 1:00 | Sign-In, Profile & Session Isolation
1. Open `http://localhost:5173`. Sign in with your registered Stratwise account (or complete first-run setup).
2. Click the profile icon in the top header -> inspect **My Profile**, **Account Settings**, and **Change Password**. Note the default analysis mode (`Demo` vs `Gemini` when configured) and explicit session handling (`HttpOnly` cookie + CSRF token).

## 1:00 – 2:30 | Curated Sample Business Walkthrough (`CampusCart`)
1. On **Overview**, open **Presentation demo library** and select **CampusCart** (`Online grocery delivery`).
2. Highlight the explicit **DEMO DATA** classification banner and the top **Decision** card:
   - Point out the **TRACEABLE DRIVERS** breakdown (`Financial`, `Sensitivity`, `Risk`, `Evidence`), distinguishing calculated metrics from illustrative assumptions.
3. Use the sticky **Section jump bar** (`#sec-sizing`, `#sec-finance`, `#sec-evidence`, `#sec-agents`) to move directly across sections:
   - Show TAM / SAM / SOM assumptions (`Annual INR opportunity`).
   - Show **Financial Scenarios & Cash Runway** (Capital Requirements breakdown, 12-month cash runway summary, and `±10%` top profit sensitivity lever).

## 2:30 – 4:00 | Live/Local Intake, Scenarios & Strategy Comparison
1. Open **New analysis** (or Quick Intake), enter a short business idea, advance to structured inputs, and run a **Demo** analysis (or **Live Gemini + Tavily** if keys & network are active).
2. Open the completed analysis and scroll to **Test a scenario** / **Compare a strategy**:
   - Adjust price or demand, run a scenario, and show that **only affected specialist agents + strategy rerun** while unafffected agents are reused cleanly (`reused` badge) and the **original analysis remains immutable**.

## 4:00 – 5:15 | Dedicated AI Chat Workspace & Grounded Q&A
1. Click **Chat about this report** from either the analysis header or **Reports**.
2. Notice the `#chat` route and linked context badge (`CampusCart` or the new analysis).
3. Ask: `"Why did Stratwise recommend PROCEED WITH CAUTION, and what happens if I increase price by 10%?"`
4. Highlight that answers reference saved financials/risks cleanly, reload the browser tab to confirm `#chat` thread persistence, and confirm the original analysis was not mutated.

## 5:15 – 6:30 | Reports Management, Execution Tracking & Exports
1. Open **Reports**: type a search query (200ms debounced), toggle **Group by business** / Demo-vs-Live filter / Archive & Restore safeguards.
2. Return to an owned analysis and scroll to `#sec-tracking` (**Intelligence Refresh & Execution Tracking**):
   - Toggle a roadmap milestone status (observe the **Unsaved changes** indicator), save it, and point out where user-triggered Tavily refreshes record dated evidence snapshots (`domain`, `recency_status`, `claim_provenance`) without altering the original decision until explicit reassessment.
3. Click **Export PDF** and **Export DOCX** -> verify downloadable reports complete with explicit demo/live labels.

# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Finance and treasury teams at companies that have recently expanded into other countries** — the people who must know, without waiting for month-end, how much currency moves could cost, whether supplier payments are going to the right place once, and whether every bank account has enough cash.
- **Examiners and classmates** — Jules Intel is a business-analytics final project by Ali Abbas, so the landing page must explain the idea clearly and show that it works.
- The landing page speaks to both equally: pitched like a product, honest that it is a student-built prototype.

## Product Purpose

Jules Intel is a financial intelligence workspace with three modules on one screen:

- **Currency risk** — exposure per currency, the loss on a bad day from real historical rate moves, a hedge planner and a rate outlook.
- **Payment checks** — a 0–100 risk score per supplier payment with written reasons, duplicate-invoice detection and a supplier list.
- **Cash outlook** — cash by account, a 13-week forecast and what-if tests.

Success: a non-specialist can load data, understand what each number means, and act on the alerts.

## Positioning

Every number is either real or labelled as synthetic. Exchange rates are real: ECB reference rates, plus a labelled community source for the Pakistani rupee. Forecasts are back-tested every time they run, and the app says plainly when a model does no better than "no change". Every alert links to the evidence behind it; alerts are written by fixed rules, not a language model.

## Operating Context

- **Live site:** an open web app on Vercel (no password; one shared workspace), with a hosted Postgres database. It also runs locally via `run.bat`.
- **Data:** four CSV files (bank accounts, cash flows, supplier payments, foreign-currency items), uploaded on the "Your data" page.
- **Demo company:** *Indus Loom Textiles (demo)*, a fictional home-textile exporter in Faisalabad, Pakistan, reporting in PKR, with six planted issues for the app to find.
- **Flow:** landing page (introduction) → side panel with an "Open the Command Center" button → the Command Center. Old `/login` links redirect to the app.

## Capabilities and Constraints

- **Stack:** FastAPI (Python) backend; plain HTML, CSS and JavaScript modules, with no build step; Chart.js from a CDN.
- **Access:** open to anyone with the link, with no password and no user accounts. All visitors share one workspace.
- **Fonts:** must be free to use; commercial fonts cannot be shipped.
- **Name:** the product was renamed from NEXORA to Jules Intel. Internal environment-variable names keep the NEXORA_ prefix so the live deployment keeps working.

## Brand Commitments

- **Name:** Jules Intel, live at `julesintel.vercel.app` (the older nexoraintel.vercel.app address still works).
- **Author credit:** "A business analytics final project by Ali Abbas".
- **Binding visual references from the user** (recorded here, expanded in DESIGN.md):
  - acronym.lol: signal orange, near-black, light grey, grid lines, condensed uppercase display type, monospaced uppercase labels, Switzer body text.
  - An "agent hero" landing-page video: warm off-white page, hairline technical annotations, outlined headline boxes, a glowing orange-to-pink object, and a scroll zoom into that object.
- **Presentation:** a story deck (`presentation/jules-intel-deck.html`) tells the "Sanjana family business" story and introduces Jules Intel as "the groom".

## Evidence on Hand

- Real ECB exchange-rate history, about 3 years, and PKR rates from March 2024.
- The demo company's planted findings, each detected by the app, for example "Karachi Port Forwarders: bank details changed 12 days ago, then a payment about 3x the usual size".
- Back-test results computed live.
- **No** customers, testimonials, logos, usage numbers or press exist. Never fabricate them. The proof slot uses a real finding from the demo, labelled as demo data.

## Product Principles

1. Honest numbers: real or clearly labelled, never invented.
2. Plain language first; technical detail is available but tucked away.
3. Every alert leads to its evidence.
4. Small, clear data inputs beat clever automation the user can't follow.

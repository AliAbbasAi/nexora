---
version: 1
slug: "frontend-landing-html"
primary_target: "frontend/landing.html"
related_targets: ["frontend/index.html"]
---

# Surface: Jules Intel landing page

Scope: `frontend/landing.html` (public, served at `/`), plus the restyle of the app shell `frontend/index.html` (`/app`) and the sign-in page (`/login`) in the same world. Mode: landing = Persuade; app = Operate (the world's palette and type, restrained; patterns the visitor knows).

Audience: finance and treasury people at companies that grew across borders, and the examiners and classmates judging a business-analytics final project, equally. Action: Log in, through a slide-over panel opened from the nav and the close, leading to `/login`, then `/app`. Proof: one real finding from the demo company (Indus Loom Textiles, labelled demo data) and the live USD/PKR rate. No testimonials, logos or usage numbers.

## Direction contract

THESIS: Jules is the family's honest analyst, presented like a product shot. An original character (a boxy desk terminal with a glowing orange-to-pink screen face) stands on a black plinth, measured by hairline callouts carrying real numbers. Refuses the SaaS hero: no screenshot beside copy, no row of three feature cards.

OWN-WORLD: #EEEEEE ground with a 1px #0C0C0C/8% grid at 64px; ink #0C0C0C; signal orange #FB6600 drenches one full band; the orange-to-pink #FB6600→#FF4F9A glow belongs only to Jules's screen. Anton uppercase display; Roboto Mono uppercase labels with filled square bullets; Switzer body. Square corners, 1px rules, orange outlined boxes around headline lines.

STORY: within seconds: Jules Intel watches currency risk, supplier payments and cash for a company that went abroad. Scrolling, the camera dives into Jules's screen, which shows a real fraud pattern it caught, then the three jobs and how data flows. The visitor opens the panel and logs in.

FIRST VIEWPORT: mono nav bar (wordmark left, three section links, LOG IN button right). Jules and the plinth stand centre-right at about 70vh, with three hairline callouts out to live labels (USD/PKR today, a risk score of 0–100, the 13-week cash outlook). Bottom-left: a two-line Anton headline, THE CLEANEST GUY / IN THE FAMILY, each line in an orange outlined box. Under it, one Switzer line and an "Open Jules" button that opens the login panel.

FORM: pinned by the user, not rolled. Signature interaction: scroll-driven zoom into Jules's screen, whose face becomes the proof quote. Motion grammar: one scroll-linked dive, eyes that follow the cursor, and a panel that slides in; reduced motion gets a static layout. seed: none (pinned) — "I have a reference photo for the landing page and a typography website … take the reference from it and just make it like that"; "I have posted the video of the landing page and the reference of the colors as well."

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved

- Custom domain `julesintel.vercel.app` is assigned after the build.

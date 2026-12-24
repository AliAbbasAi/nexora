# Jules Intel

**Currency risk, payment checks and cash forecasting for companies that trade across borders.**

**[Open the live demo](https://julesintel.vercel.app)**. It opens on a fictional textile exporter with problems planted for the app to find.

![Payment checks: 114 payments checked and 6 waiting for review, each with a score and written reasons](docs/screenshots/payment-checks.png)

| Question | How Jules Intel answers it |
|---|---|
| **How much could exchange rates cost us?** | Replays the last 500 real trading days against today's positions, and simulates 5,000 futures to compare hedges |
| **Are supplier payments going to the right place, once?** | Scores each payment from 0 to 100 using control rules and an anomaly model, with a written reason for every flag |
| **Will every account have enough cash?** | Forecasts 13 weeks ahead and compares its last 4 weeks with what actually happened |

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/currency-risk.png" alt="Currency risk: 2.04 billion rupees exposed across 4 foreign currencies"></td>
    <td width="50%"><img src="docs/screenshots/cash-outlook.png" alt="Cash outlook: cash by account and a 13-week forecast"></td>
  </tr>
</table>

## Why you can trust the numbers

- **Real and made-up data are never mixed up.** Exchange rates are real. Demo records are synthetic and labelled on every page.
- **Forecasts have to earn their place.** A rate model replaces "the rate won't change" only if it beat it by more than 2% in back-tests.
- **Every flag has a reason.** The explanations are written by fixed rules, not a language model.

Python, pandas, NumPy, scikit-learn and FastAPI, with a plain JavaScript front end. Business Analytics final project by Ali Abbas, built with Claude Code.

The rest of this page is the user guide.

---

## 1. Starting Jules Intel

**Double-click `run.bat`.** A black window opens and your browser goes to **http://localhost:8000**.
Keep the window open while you use Jules Intel. Close it to stop the app.

The first time, Jules Intel downloads about three years of European Central Bank exchange rates (internet needed, about 2 seconds).
After that it works offline with the cached rates and checks for new ones each time it starts.

> If you move the folder to another PC, it needs Python 3.12 installed (python.org, tick *Add to PATH*).
> `run.bat` then installs everything else automatically the first time.

## 2. First steps

1. On the Command Center, click **Try the demo company** to explore with Indus Loom Textiles (demo), a fictional Faisalabad textile exporter, **or**
2. Go to **Your data**, download the CSV templates, fill them from your ERP or bank exports, and upload them.
3. Set your reporting currency and approval threshold in **Settings**.

## 3. Where the data comes from (and what is never invented)

* **Exchange rates are real.** They are the ECB euro reference rates, fetched free from the Frankfurter API, with no account or key. The Pakistani rupee, which the ECB does not publish, comes from the open-source exchange-api project (from March 2024) and is labelled as such. The date of the latest rate is always shown.
* **Demo data is synthetic and always labelled.** Every demo record carries a "Demo" tag, a banner appears on every page while any demo data exists, and **Your data → Remove demo company** deletes all of it. Known problems are planted on purpose (duplicate invoices, a bank-detail change, split payments…) so you can confirm detection works. They are listed on the Command Center.
* **When you run it yourself, your data stays on your computer**, in `data/nexora.db`. The live demo is different: everyone shares one workspace, so don't upload real company data there. The only internet connection Jules Intel makes is to download the public exchange rates.
* **Forecasts are back-tested every time they run**, and the results are shown next to them, including when the model does *no better* than a naive "nothing changes" guess.

## 4. How the models work (plain English)

**FX Value-at-Risk.** Jules Intel takes your net position in each currency and replays the last ~500 real trading days of ECB moves against it. "VaR 95% = 55k" means: on 1 day in 20, the loss would be at least 55k. A second, formula-based method is shown as a cross-check.

**FX forecast.** Four simple models are tested on 60 past dates: no-change, trend, momentum and mean-reversion. Jules Intel uses a model only if it beat "no change" by more than 2% in that test. The shaded ranges show where the rate is 80% / 95% likely to be, based on recent volatility, and the page also reports how often reality actually landed inside the 80% range.

**Hedging simulator.** 5,000 possible futures are built by re-sampling real historical days, so currencies keep their real tendency to move together. You see the loss distribution with and without your proposed hedges, plus a chart of risk against hedge ratio. Hedge cost uses the forward points you enter, because Jules Intel does not download interest rates.

**Payment risk score.** Points are added for specific, explainable warning signs, such as money sent to an account not on the supplier record, bank details changed recently, possible duplicates, splitting payments to avoid approval, amounts far outside the supplier's normal range, weekends and round numbers. An *Isolation Forest* machine-learning model, trained on your own payments, adds points to the most unusual ones. Every flag lists its reasons. High = 60+, Medium = 35–59.

**13-week cash forecast.** Items you schedule (payroll, tax, loan repayments, large known receipts) are used exactly as entered. Everything else is projected from the average flow for each weekday over the last 13 weeks. The forecast is re-run as if it were four weeks ago and compared with what actually happened, so you can see its accuracy.

**Automated insights** are written by explicit rules from the numbers above, not by a chatbot, so every sentence can be traced back to a figure.

## 5. Importing your own data

Jules Intel needs four spreadsheet files saved as CSV. The **Your data** page shows each one with example rows, an explanation of every column, an empty template and, while the demo company is loaded, the demo company's own file to open in Excel.

| Step | File | Required columns | Switches on |
|---|---|---|---|
| 1 | Bank accounts | name, currency, opening_balance, opening_date | Cash outlook |
| 2 | Cash flows | account, date, amount (+ is_scheduled = yes for known future payments) | Cash outlook |
| 3 | Supplier payments | supplier, payment_date, amount, currency (+ invoice_number, paid_to_account, supplier_bank_account) | Payment checks |
| 4 | Foreign-currency items | currency, amount, type (receivable, payable, expected_receipt, expected_payment, hedge_sell, hedge_buy) | Currency risk |

Amounts in the foreign-currency file are always positive; the type gives the direction. Imports are checked row by row. If any row is wrong, **nothing is saved** and you get a list of the exact problems, with row numbers.

The demo company, *Indus Loom Textiles*, is a fictional home-textile exporter in Faisalabad, Pakistan, that reports in Pakistani rupees and sells to buyers in the US, UK and Europe. Six issues are planted in it for the app to find; they are listed on the Command Center. Loading it sets the home currency to PKR.

**Rupee rates.** The ECB does not publish PKR. For the rupee only, Jules Intel uses the free, open-source [exchange-api](https://github.com/fawazahmed0/exchange-api) project (community-maintained daily rates from March 2024), and labels those rates with their source.

## 6. Technical summary (for a future developer)

* **Backend:** Python 3.12, FastAPI, SQLAlchemy and SQLite (`backend/app`). Models use pandas, NumPy, scikit-learn and RapidFuzz.
  * `services/market_data.py`: ECB rate download, cache and currency conversion
  * `services/fx_engine.py`, `payment_engine.py`, `liquidity_engine.py`: the three model engines
  * `services/demo_data.py`: the synthetic demo company. `services/data_io.py`: CSV templates and import
  * `routers/*.py`: REST API, documented automatically at **http://localhost:8000/docs**
* **Frontend:** plain HTML, CSS and JavaScript modules (`frontend/`), plus Chart.js loaded from a CDN. There is no build step.
* **Database:** one file, `data/nexora.db`. To move to PostgreSQL, set the environment variable `NEXORA_DATABASE_URL`.
* **Tests:** install `requirements-dev.txt`, then `.venv\Scripts\python -m pytest` runs 27 tests on an isolated temporary database.
* **Start manually:** `.venv\Scripts\python -m uvicorn backend.app.main:app --port 8000`

### Deploying online
Jules Intel is ready to deploy on Vercel with a hosted Postgres database. The site is open: there is no password, and everyone shares one workspace. Step-by-step instructions are in [DEPLOY.md](DEPLOY.md). Running locally with `run.bat` is unchanged (SQLite file).

### Known limitations
* The payment score has been tested only on synthetic data with planted problems, so there is no real-world accuracy figure.
* The model always gives points to the most unusual 5% of payments, even when nothing is wrong.
* The rate back-tests overlap: test dates are 3 days apart and look 20 days ahead. Treat a small win over "no change" as weak evidence.
* The Value-at-Risk figure itself has not been back-tested yet.
* ECB reference rates are published once per working day and are not dealing rates. Intraday moves are not captured.
* Forward points and interest rates are not downloaded, so hedge cost must be entered manually.
* The liquidity forecast assumes exchange rates stay at today's level, except in the FX-shock scenario.
* The payment model learns from your history: with fewer than about 50 payments, the machine-learning part is switched off and only the rules apply.

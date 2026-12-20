# SmartKhata

[![CI](https://github.com/n4veenkumar2110-sys/smartkhata/actions/workflows/ci.yml/badge.svg)](https://github.com/n4veenkumar2110-sys/smartkhata/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[Live Demo URL](https://smartkhata-w2p5.onrender.com/login?next=%2F) | [Demo Video](link)

A lightweight, privacy-first digital credit (*udhaar*) ledger for small retail shops, combining FIFO repayment accounting, explainable late-payment risk scoring, and Tamil/English WhatsApp reminders.

---

## Why SmartKhata?

Commercial ledger apps such as Khatabook and OkCredit are closed-source products designed for broad financial ecosystems. **SmartKhata** is an open-source, student-built alternative engineered specifically to study privacy-preserving full-stack and applied-ML design:

- **Zero data monetization:** Shop and customer ledgers stay inside the shop owner's own database—never sold or shared.
- **Explainable advisory ML:** Rather than an opaque score, SmartKhata shows plain-language reasons (and refuses to guess when a customer has fewer than 3 credits).
- **Privacy-safe AI reminders:** Generative AI never receives customer names, phone numbers, or rupee amounts.

---

## Features

- **Digital FIFO Ledger:** Exact `Decimal` credit/payment tracking, chronological running balances, 50-row ledger pagination, overpayment `Advance` calculation, and FIFO repayment allocation (`collections.deque`) for overdue detection.
- **Dashboard & Chart.js Analytics:** Summary KPI cards (**Total Outstanding**, **Customers with Dues**, **Overdue Customers**), **Top 5 Debtors**, and a **Monthly Credit vs Recovered** Chart.js (`4.4.3`) bar chart.
- **Reports & Exports:** Shop-scoped CSV download (`/export/entries.csv`) with spreadsheet formula-injection protection and a **Printable Statement** (`/customers/<id>/statement`) with `@media print` styling.
- **Tamil/English WhatsApp + Gemini AI Reminders:** Consented `wa.me` deep links with a 3-day cooldown, static UTF-8 Tamil & English fallback templates, and placeholder-only Gemini prompt generation (`{NAME}`, `{AMOUNT}`, `{SHOP}`) filled locally.
- **Explainable ML Risk Badge:** Advisory `low` / `medium` / `high` / `unknown` risk classification with up to 3 human-readable reasons and automatic `RiskScore` history logging on new entries.
- **Bilingual Tamil / English UI:** Sidebar **தமிழ் / EN** session toggle (`POST /ui-language`) backed by `app/i18n/en.json`, `app/i18n/ta.json`, self-hosted variable `.woff2` fonts (**Bricolage Grotesque**, **Manrope**, **JetBrains Mono**, **Fraunces**, and **Noto Sans Tamil**), Light/Dark mode with 4 palettes, mobile drawer, command palette (`Ctrl+K`), confirm modal, and clean empty states.

---

## Architecture & Database

### System Architecture

```mermaid
flowchart LR
    Browser["Browser (ATELIER CSS/JS + Self-Hosted .woff2 + Chart.js)"] --> FlaskApp["Flask App (auth.bp, main.bp)"]
    FlaskApp --> LedgerSvc["services/ledger.py (FIFO Queue)"]
    FlaskApp --> ReminderSvc["services/reminders.py (Cache + Fallback)"]
    FlaskApp --> RiskSvc["services/risk.py (Random Forest .joblib)"]
    FlaskApp --> I18nSvc["services/i18n.py (en.json / ta.json)"]
    ReminderSvc -->|Placeholders Only| Gemini["Gemini API (Optional)"]
    FlaskApp --> DB["SQLAlchemy + PostgreSQL (Supabase) / SQLite"]
```

### Entity-Relationship Diagram

```mermaid
erDiagram
    shops ||--o{ customers : owns
    shops ||--o{ entries : records
    shops ||--o{ reminders : sends
    shops ||--o{ audit_log : logs
    customers ||--o{ entries : has
    customers ||--o{ reminders : receives
    customers ||--o{ risk_scores : evaluated_by

    shops {
        int id PK
        string name
        string owner_name
        string phone UK
        string password_hash
        string language
        string tone
        int late_days
        datetime created_at
    }
    customers {
        int id PK
        int shop_id FK
        string name
        string phone
        text notes
        bool consent_messaging
        bool is_active
        datetime created_at
    }
    entries {
        int id PK
        int shop_id FK
        int customer_id FK
        string entry_type
        numeric amount
        date entry_date
        string mode
        string note
        datetime created_at
    }
    reminders {
        int id PK
        int shop_id FK
        int customer_id FK
        string channel
        string language
        string tone
        numeric amount_at_send
        bool used_ai
        datetime sent_at
    }
    risk_scores {
        int id PK
        int customer_id FK
        float probability_late
        string level
        text reasons
        string model_name
        datetime scored_at
    }
    audit_log {
        int id PK
        int shop_id FK
        string action
        string target
        string ip_address
        datetime created_at
    }
```

---

## ML Evaluation Summary

Trained on **`6,612`** synthetic rows (`300` simulated customers over `18` months) using a strict chronological 80/20 split (`5,304` train rows, `1,308` test rows) and right-censoring of recent unpaid credits. Measured test-set results from [`app/ml/model_report.json`](app/ml/model_report.json):

| Model | Accuracy | Precision (Late) | Recall (Late) | ROC-AUC | Confusion Matrix `[[TN, FP], [FN, TP]]` |
| --- | ---: | ---: | ---: | ---: | --- |
| `baseline_majority` | 0.7959 | 0.7959 | 1.0000 | 0.5000 | `[[0, 267], [0, 1041]]` |
| `logistic_regression` | 0.8754 | 0.9803 | 0.8607 | 0.9521 | `[[249, 18], [145, 896]]` |
| **`random_forest` (selected)** | **0.9029** | **0.9780** | **0.8982** | **0.9627** | **`[[246, 21], [106, 935]]`** |
| `gradient_boosting` | 0.9060 | 0.9627 | 0.9174 | 0.9606 | `[[230, 37], [86, 955]]` |

- **ROC-AUC Improvement over Baseline:** `+0.463` (`0.9627` vs `0.5000`).
- **Important Note:** Because the model is trained on synthetic udhaar simulations, scores are strictly advisory. See [`docs/model_card.md`](docs/model_card.md) for limitations, ethics, and real-data calibration instructions.

---

## Security & Privacy

- **Password Security:** Salted password hashing via `werkzeug.security.generate_password_hash` and `check_password_hash`; generic login error prevents account enumeration.
- **CSRF, Cookies & Headers:** `CSRFProtect` hidden tokens on every POST form; `HttpOnly`, `SameSite=Lax`, and production `Secure` cookies; `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: same-origin`.
- **Rate Limiting:** `Flask-Limiter` guards `POST /login` (`5/min`), `POST /register` (`10/hr`), and `POST /customers/<id>/remind` (`30/hr`).
- **Multi-Tenant Isolation & RLS:** Every customer/ledger/reminder query filters by `shop_id = current_user.id`; unauthorized access returns `404` (`own_customer_or_404`) rather than `403`, backed by Supabase Row Level Security in [`sql/extras.sql`](sql/extras.sql).
- **Injection & XSS Defenses:** Jinja2 auto-escaping everywhere (zero `|safe`); CSV formula-injection neutralization (`'=` / `'+'` / `'-'` / `'@'`) on exports.
- **Zero-PII Audit & AI Design:** `AuditLog` stores only `shop_id`, `action`, `target` (`shop:<id>` / `customer:<id>`), and `ip_address`; Gemini prompts contain only language, tone, and `{NAME}`, `{AMOUNT}`, `{SHOP}` placeholders.

---

## Run Locally & Run Tests

### 1. Local Setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env
# Populate SECRET_KEY (and optional DATABASE_URL / GEMINI_API_KEY) in .env
.\.venv\Scripts\flask.exe --app wsgi init-db
.\.venv\Scripts\flask.exe --app wsgi run
```

### 2. Automated Verification (`101` Automated Tests, `95%` Coverage)

```powershell
# Lint check (max line length 100)
.\.venv\Scripts\python.exe -m ruff check --line-length 100 .

# Unit + integration suite (98 tests, 95% overall app coverage)
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/e2e --cov=app --cov-report=term-missing

# Headless Playwright browser E2E suite (3 journeys)
.\.venv\Scripts\python.exe -m pytest tests/e2e -q

# Dependency vulnerability audit
.\.venv\Scripts\pip-audit.exe -r requirements.txt
```

---

## Credits

- **Credit Risk Problem Inspiration:** UCI *Default of Credit Card Clients* dataset (Yeh, I.-C., 2009), licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **License:** Released under the [MIT License](LICENSE).

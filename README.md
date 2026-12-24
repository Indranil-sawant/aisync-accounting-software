# AIsync Invoices

A production-ready personal invoicing, quotation, payment tracking, and project profitability platform built with **Django**, **PostgreSQL (Supabase)**, **Supabase Storage**, **Tailwind CSS**, and **WeasyPrint**.

Designed specifically for freelance software developers and digital agencies offering website development, redesign, e-commerce, SEO, web applications, APIs, business automation, graphic design, and maintenance.

---

## Key Features

- **Smart Invoice Builder**:
  - 4-step studio layout with a sticky live INR (`₹1,23,456.00`) summary sidebar.
  - Supports **fixed-price**, **hourly**, and **mixed** line items on the same invoice.
  - Reusable service catalogue with one-click default service seeding.
  - Dynamic client → project filtering and 1-click due-date chips (`Today`, `+7d`, `+15d`, `+30d`).
  - Record **Unpaid**, **Partially Paid**, or **Paid in Full** directly when creating or editing an invoice.
- **Backend Financial & GST Engine**:
  - Pure `Decimal` (`ROUND_HALF_UP`) calculations on the server as the single source of truth.
  - Supports **No-Tax**, **GST Exclusive**, and **GST Inclusive** pricing.
  - Automatic **Intra-State (CGST + SGST)** and **Inter-State (IGST)** tax splitting without penny drift.
  - Transaction-safe sequential numbering (`INV-YYYY-YY-0001`, `QTN-YYYY-YY-0001`) by Indian financial year.
- **Quotation Management**:
  - Track scope, deliverables, payment milestones, and validity dates.
  - One-click conversion of quotations into draft invoices while preserving the original quotation.
- **Professional A4 PDF Generation (WeasyPrint)**:
  - Dedicated A4 print CSS with business logo, brand accent color, repeated table headers, page numbering, tax breakdown, and bank/UPI payment details.
  - Historical business and client snapshots preserve issued document details.
- **Payments & Private Screenshot Storage (Supabase Storage)**:
  - Full, partial, and installment payments with duplicate-submission protection (`idempotency_key`).
  - Payment proof screenshots uploaded from the Django backend to a **private Supabase Storage bucket** (`payment-screenshots`) with UUID object paths.
  - Authorized users view screenshots via short-lived **signed URLs** (never persisted in the database).
- **Expenses, Profitability & Dashboard**:
  - Track internal project expenses (hosting, domains, APIs, subscriptions, software) marked as billable or non-billable.
  - Live dashboard analytics for total invoiced, collected, outstanding receivables, overdue invoices, and monthly revenue.

---

## Architecture (Modular Monolith)

| App | Responsibility |
| --- | --- |
| `core` | `BusinessProfile`, `ActivityLog`, Supabase Storage service (`core/storage.py`), validators, Indian currency template tags, media migration command |
| `accounts` | Login, logout, password change, route protection |
| `clients` | Customer records, search, archive/restore, GSTIN/PAN, outstanding balance |
| `projects` | Client projects, status, billing type, quoted/hourly pricing, net profitability |
| `services` | Reusable service catalogue and default freelance service seeding |
| `invoicing` | Decimal GST/totals engine, sequential numbering, Smart Invoice Builder, history, A4 PDF rendering |
| `quotations` | Proposals, scope/milestones, PDF generation, quotation-to-invoice conversion |
| `payments` | Full/partial payments, idempotency, private Supabase Storage screenshot upload/replace/delete |
| `expenses` | Internal project & business expenses (`ResourceExpense`) |
| `dashboard` | Database-driven KPIs, monthly revenue, recent activity, quick actions |

---

## Tech Stack

- **Backend**: Python 3.12, Django 6.1, Django ORM, `psycopg` 3, `dj-database-url`
- **Database**: Supabase PostgreSQL (Session/Transaction Pooler with SSL; SQLite fallback when `DATABASE_URL` is unset)
- **Storage**: Private Supabase Storage bucket via `supabase` Python SDK
- **PDF**: WeasyPrint
- **Frontend**: Django Templates, Tailwind CSS, vanilla JavaScript
- **Production**: Gunicorn + WhiteNoise

---

## Local Setup

1. **Create and activate a virtual environment**, then install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables** by copying `.env.example` to `.env`:
   ```env
   SECRET_KEY=your-long-random-secret-key
   DEBUG=True
   ALLOWED_HOSTS=127.0.0.1,localhost

   # Supabase PostgreSQL (leave empty for local SQLite)
   DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:5432/postgres
   DB_USE_TRANSACTION_POOLER=False

   # Supabase Storage (private bucket, backend-only)
   SUPABASE_URL=https://<project-ref>.supabase.co
   SUPABASE_SECRET_KEY=<your-supabase-secret-key>
   SUPABASE_STORAGE_BUCKET=payment-screenshots
   SUPABASE_SIGNED_URL_EXPIRY=300
   MAX_UPLOAD_SIZE_MB=5
   ```

3. **Run migrations and create an admin user**:
   ```bash
   python manage.py migrate
   python manage.py createsuperuser
   ```

4. **Start the development server**:
   ```bash
   python manage.py runserver
   ```

---

## Testing & Checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

---

## Production Deployment

The repository includes a `Procfile` for platforms such as Render, Railway, or Fly.io:

```text
web: gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
```

Before deploying:
- Set `DEBUG=False`, a strong `SECRET_KEY`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS`.
- Run `python manage.py collectstatic --noinput` and `python manage.py migrate`.
- Verify with `python manage.py check --deploy`.

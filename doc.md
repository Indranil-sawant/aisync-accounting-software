# AIsync Invoices — Complete Project Documentation, Code Analysis & Developer Handbook

**Tech Stack (Verified):** Python 3.12.3 · Django 6.1.4 · PostgreSQL (`psycopg` 3.3.11 / Supabase) · SQLite (local fallback) · Supabase Storage (`supabase` 2.34.3) · WeasyPrint 70.0 · Pillow 13.0.0 · Tailwind CSS (CDN) · Gunicorn 27.0.1 · WhiteNoise 6.12.0 · Playwright 1.66.1

---

## Table of Contents

- [Chapter 1: Project Introduction](#chapter-1-project-introduction)
- [Chapter 2: Repository and Folder Structure](#chapter-2-repository-and-folder-structure)
- [Chapter 3: Python and Django Fundamentals Used in This Project](#chapter-3-python-and-django-fundamentals-used-in-this-project)
- [Chapter 4: Django Request and Response Lifecycle](#chapter-4-django-request-and-response-lifecycle)
- [Chapter 5: Database Design and Django ORM](#chapter-5-database-design-and-django-orm)
- [Chapter 6: Workspace and Multi-Tenant Architecture](#chapter-6-workspace-and-multi-tenant-architecture)
- [Chapter 7: Authentication and Authorization](#chapter-7-authentication-and-authorization)
- [Chapter 8: Client, Project and Service Management](#chapter-8-client-project-and-service-management)
- [Chapter 9: Invoice Architecture](#chapter-9-invoice-architecture)
- [Chapter 10: Financial Calculations](#chapter-10-financial-calculations)
- [Chapter 11: GST and Tax Management](#chapter-11-gst-and-tax-management)
- [Chapter 12: Invoice Number Generation](#chapter-12-invoice-number-generation)
- [Chapter 13: Quotations and Estimates](#chapter-13-quotations-and-estimates)
- [Chapter 14: Payment Management](#chapter-14-payment-management)
- [Chapter 15: Expense Management](#chapter-15-expense-management)
- [Chapter 16: Business Logic and Service Layer](#chapter-16-business-logic-and-service-layer)
- [Chapter 17: Django Forms and Validation](#chapter-17-django-forms-and-validation)
- [Chapter 18: Frontend Architecture](#chapter-18-frontend-architecture)
- [Chapter 19: PDF Generation](#chapter-19-pdf-generation)
- [Chapter 20: API Architecture](#chapter-20-api-architecture)
- [Chapter 21: Database Transactions and Data Integrity](#chapter-21-database-transactions-and-data-integrity)
- [Chapter 22: Historical Data and Financial Snapshots](#chapter-22-historical-data-and-financial-snapshots)
- [Chapter 23: Security Audit](#chapter-23-security-audit)
- [Chapter 24: Performance and Optimization](#chapter-24-performance-and-optimization)
- [Chapter 25: Testing and Quality Assurance](#chapter-25-testing-and-quality-assurance)
- [Chapter 26: Configuration and Environment Variables](#chapter-26-configuration-and-environment-variables)
- [Chapter 27: Installation and Local Development](#chapter-27-installation-and-local-development)
- [Chapter 28: Deployment Architecture](#chapter-28-deployment-architecture)
- [Chapter 29: Debugging Handbook](#chapter-29-debugging-handbook)
- [Chapter 30: Feature Implementation Tutorials](#chapter-30-feature-implementation-tutorials)
- [Chapter 31: Architecture Review and Technical Debt](#chapter-31-architecture-review-and-technical-debt)
- [Chapter 32: Recommended Production Roadmap](#chapter-32-recommended-production-roadmap)
- [Chapter 33: Glossary](#chapter-33-glossary)
- [Mandatory Codebase Audit Report](#mandatory-codebase-audit-report)

---

## Chapter 1: Project Introduction

### What AIsync Invoices Is
**AIsync Invoices** is a production-ready, multi-tenant invoicing, quotation, payment tracking, and project profitability web application built with **Django 6.1.4**. It is designed specifically for freelance software developers, web agencies, and digital studios offering services such as website development, redesign, e-commerce, SEO, web applications, API development, business automation, graphic design, and maintenance.

### What Problem It Solves
Freelancers and small studios often juggle spreadsheets for GST calculations, Word/Canva templates for PDFs, and chat apps for payment screenshots. AIsync Invoices unifies:
- **Fast invoice and quotation creation** with reusable service templates.
- **Exact backend `Decimal` GST & discount math** (No-Tax, GST Exclusive, GST Inclusive, CGST+SGST, IGST).
- **A4 WeasyPrint PDF generation** with business branding and historical snapshots.
- **Partial and full payment tracking** with private payment-proof screenshots stored in **Supabase Storage**.
- **Multi-tenant workspace isolation** and role-based access control (RBAC) so multiple organizations can operate safely in one deployment.

### System Architecture
The application is a **modular monolithic Django application**: one deployable codebase organized into 11 focused Django apps, backed by **PostgreSQL (Supabase)** in production (with SQLite fallback for local/test runs) and **Supabase Storage** for private image attachments.

```mermaid
flowchart TD
    A[Browser / Mobile Client] --> B[Gunicorn + WhiteNoise]
    B --> C[Django Middleware: Security, Session, CSRF, Auth, WorkspaceMiddleware]
    C --> D[URL Router config/urls.py]
    D --> E[Permission-Protected Views]
    E --> F[Calculation Engine & Forms]
    E --> G[SupabaseStorageService core/storage.py]
    F --> H[Django ORM]
    H --> I[(Supabase PostgreSQL / SQLite)]
    G --> J[(Private Supabase Storage Bucket)]
    E --> K[WeasyPrint PDF Renderer invoicing/pdf.py]
    E --> L[Django HTML Templates + Tailwind + JS]
    L --> A
    K --> A
```

### Why Django Was Chosen
Django provides a battle-tested ORM, atomic database transactions (`transaction.atomic()`), built-in CSRF/XSS/clickjacking protections, password hashing (PBKDF2), session management, and a migration engine—allowing the platform to stay a clean, maintainable monolith without microservice overhead.

---

## Chapter 2: Repository and Folder Structure

### Actual Directory Tree
```text
aisync_invoices/
├── manage.py
├── requirements.txt
├── pytest.ini
├── Procfile
├── README.md
├── .env.example
├── .gitignore
├── config/
│   ├── __init__.py
│   ├── asgi.py
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── core/
│   ├── management/commands/migrate_media_to_supabase.py
│   ├── migrations/
│   ├── templatetags/currency_tags.py
│   ├── admin.py, apps.py, context_processors.py, forms.py, models.py, storage.py, tests.py, tests_e2e.py, urls.py, validators.py, views.py
├── accounts/
│   ├── management/commands/provision_super_master.py
│   ├── migrations/
│   ├── backends.py, forms.py, models.py, security.py, tests.py, totp.py, urls.py, views.py
├── workspaces/
│   ├── management/commands/assign_initial_workspace.py
│   ├── migrations/
│   ├── admin.py, apps.py, middleware.py, models.py, permissions.py, platform_urls.py, testing.py, tests.py, urls.py, views.py, workspace_scoped_urls.py
├── clients/          (models, forms, views, urls, admin, tests, migrations)
├── projects/         (models, forms, views, urls, admin, tests, migrations)
├── services/         (models, forms, views, urls, admin, tests, migrations)
├── invoicing/        (models, calculations.py, pdf.py, forms, views, urls, admin, tests, migrations)
├── quotations/       (models, forms, views, urls, admin, tests, migrations)
├── payments/         (models, forms, views, urls, admin, tests, migrations)
├── expenses/         (models, forms, views, urls, admin, tests, migrations)
├── dashboard/        (views, urls, tests)
├── static/
│   ├── css/app.css
│   └── js/app.js
└── templates/
    ├── base.html
    ├── includes/ (sidebar.html, topbar.html, messages.html)
    ├── errors/   (403.html, 404.html, 500.html)
    ├── accounts/, clients/, core/, dashboard/, expenses/, invoicing/, payments/, platform/, projects/, quotations/, services/, workspaces/
```

### App Responsibilities & Dependencies

| App / Folder | Responsibility | Depends On | Modify When... |
|---|---|---|---|
| `config/` | Global settings, DB/Storage config, root URLs, WSGI/ASGI | All apps | Changing middleware, DB, email, or root routes |
| `core/` | `BusinessProfile`, `ActivityLog`, `SupabaseStorageService`, validators, `|inr` filter | `workspaces` | Changing branding, audit logs, currency formatting, or storage |
| `accounts/` | Email auth backend, registration, email verification, 2FA, throttling, sessions | `workspaces`, `core` | Changing login, password reset, 2FA, or session security |
| `workspaces/` | `Workspace`, `WorkspaceMembership`, `WorkspaceInvitation`, `SupportAccessRequest`, RBAC, `WorkspaceMiddleware`, Platform dashboard | `accounts`, `core` | Changing roles, permissions, tenant routing, or platform admin |
| `clients/` | Customer records, search, archive, GSTIN/PAN, balances | `workspaces`, `core` | Adding client fields or client-level reports |
| `projects/` | Client projects, status, billing types, profitability | `workspaces`, `clients` | Changing project tracking or profitability formulas |
| `services/` | Reusable service catalogue & default service seeding | `workspaces`, `core` | Updating service templates or SAC/HSN defaults |
| `invoicing/` | `Invoice`, `InvoiceItem`, `InvoiceSequence`, `calculations.py`, `pdf.py` | `workspaces`, `clients`, `projects`, `services`, `quotations` | Changing GST rules, invoice numbering, or PDF layout |
| `quotations/` | `Quotation`, `QuotationItem`, conversion to `Invoice` | `workspaces`, `clients`, `projects`, `invoicing` | Changing proposal fields or conversion rules |
| `payments/` | `Payment` (partial/full), idempotency, private screenshot endpoints | `workspaces`, `invoicing`, `core.storage` | Changing payment methods or proof upload rules |
| `expenses/` | Internal `ResourceExpense` tracking | `workspaces`, `projects`, `core` | Adding expense categories or tax on expenses |
| `dashboard/` | Tenant KPIs, monthly revenue, recent activity | `clients`, `projects`, `invoicing`, `payments`, `expenses` | Adding or tuning dashboard analytics |

Splitting into focused apps keeps models, URLs, and tests modular so changes in `payments` do not clutter `quotations` or `clients`.

---

## Chapter 3: Python and Django Fundamentals Used in This Project

1. **Classes & Inheritance**: All business models inherit from `TimeStampedModel` (`core/models.py:9-15`) so `created_at` and `updated_at` are never duplicated.
   ```python
   # Source: core/models.py:9-15
   class TimeStampedModel(models.Model):
       created_at = models.DateTimeField(auto_now_add=True)
       updated_at = models.DateTimeField(auto_now=True)

       class Meta:
           abstract = True
   ```
   *Pitfall*: Forgetting `abstract = True` would create an unwanted `core_timestampedmodel` database table.

2. **Decorators (`@login_required`, `@workspace_permission_required`, `@require_POST`)**: Functions that wrap view functions to enforce preconditions before the view body runs (`workspaces/permissions.py:96-107`).
   *Pitfall*: Applying `@workspace_permission_required` without `@login_required` or `WorkspaceMiddleware` would redirect unauthenticated users to workspace selection instead of login.

3. **Properties (`@property`)**: Computed read-only attributes such as `Invoice.is_locked` (`invoicing/models.py:265-268`) and `Project.net_profit` (`projects/models.py:72-74`).
   *Pitfall*: Calling `@property` methods that run aggregate queries inside a large loop causes N+1 queries.

4. **Context Managers (`with transaction.atomic():`)**: Guarantees all DB writes inside the block either commit together or roll back together (`invoicing/models.py:55-64`, `payments/models.py:73-78`).

5. **Decimal Arithmetic (`Decimal`, `ROUND_HALF_UP`)**: Used exclusively in `invoicing/calculations.py` to avoid binary float rounding errors.

6. **Dataclasses (`@dataclass`)**: `LineCalculation` and `DocumentTotals` (`invoicing/calculations.py:21-46`) return structured, typed calculation results cleanly.

7. **Middleware**: `WorkspaceMiddleware` (`workspaces/middleware.py:19-105`) intercepts every HTTP request to resolve `request.workspace`, `request.membership`, and `request.workspace_perms`.

8. **Template Inheritance**: Every authenticated page extends `templates/base.html` (`{% extends "base.html" %}`) and overrides `{% block title %}`, `{% block page_title %}`, and `{% block content %}`.

---

## Chapter 4: Django Request and Response Lifecycle

Let's trace what happens when a user opens `/invoices/1/` (`invoicing:detail`):

```mermaid
sequenceDiagram
    participant B as Browser
    participant G as Gunicorn / WSGI
    participant M as Django Middleware + WorkspaceMiddleware
    participant U as URL Router (config/urls.py -> invoicing/urls.py)
    participant V as View (invoicing/views.py:invoice_detail)
    participant DB as PostgreSQL (Supabase)
    participant T as Template (invoice_detail.html)

    B->>G: GET /invoices/1/ (Session + CSRF Cookies)
    G->>M: WSGI environ
    M->>M: SecurityMiddleware -> WhiteNoise -> Session -> Auth -> WorkspaceMiddleware
    M->>U: request.workspace & request.workspace_perms attached
    U->>V: Match <int:pk>/ -> invoice_detail(request, pk=1)
    V->>V: @login_required + @workspace_permission_required('invoices.view')
    V->>DB: SELECT invoice WHERE id=1 AND workspace_id=... (prefetch items, payments)
    DB-->>V: Invoice + related rows (or 404 if wrong workspace)
    V->>T: render(request, 'invoicing/invoice_detail.html', {'invoice': invoice})
    T-->>B: 200 OK HTML Response
```

**Source:** `invoicing/views.py:293-301`
```python
@login_required
@workspace_permission_required('invoices.view')
def invoice_detail(request, pk):
    invoice = get_object_or_404(
        Invoice.objects.select_related('client', 'project', 'source_quotation').prefetch_related('items', 'payments'),
        pk=pk,
        workspace=request.workspace,
    )
    return render(request, 'invoicing/invoice_detail.html', {'invoice': invoice})
```
Notice how `select_related` joins single-valued foreign keys (`client`, `project`, `source_quotation`) in one SQL query, while `prefetch_related` loads multi-valued reverse relations (`items`, `payments`) efficiently, and `workspace=request.workspace` enforces tenant isolation.

---

## Chapter 5: Database Design and Django ORM

### Entity Relationship Diagram

```mermaid
erDiagram
    AUTH_USER ||--|| USER_PROFILE : has
    AUTH_USER ||--o{ WORKSPACE_MEMBERSHIP : belongs_to
    WORKSPACE ||--o{ WORKSPACE_MEMBERSHIP : has
    WORKSPACE ||--o{ WORKSPACE_INVITATION : issues
    WORKSPACE ||--o{ SUPPORT_ACCESS_REQUEST : audits
    WORKSPACE ||--|| BUSINESS_PROFILE : configures
    WORKSPACE ||--o{ CLIENT : owns
    WORKSPACE ||--o{ PROJECT : owns
    WORKSPACE ||--o{ SERVICE_ITEM : owns
    WORKSPACE ||--o{ INVOICE_SEQUENCE : numbers
    WORKSPACE ||--o{ INVOICE : owns
    WORKSPACE ||--o{ QUOTATION : owns
    WORKSPACE ||--o{ PAYMENT : owns
    WORKSPACE ||--o{ RESOURCE_EXPENSE : owns

    CLIENT ||--o{ PROJECT : has
    CLIENT ||--o{ QUOTATION : receives
    CLIENT ||--o{ INVOICE : billed_to
    PROJECT ||--o{ QUOTATION : scopes
    PROJECT ||--o{ INVOICE : bills
    PROJECT ||--o{ RESOURCE_EXPENSE : incurs
    QUOTATION ||--o{ QUOTATION_ITEM : contains
    QUOTATION ||--o{ INVOICE : converts_to
    INVOICE ||--o{ INVOICE_ITEM : contains
    INVOICE ||--o{ PAYMENT : settled_by
    SERVICE_ITEM ||--o{ INVOICE_ITEM : template_for
    SERVICE_ITEM ||--o{ QUOTATION_ITEM : template_for
```

### Core Models Summary

| Model | App | Primary Key | Key Relationships | Key Constraints & Indexes |
|---|---|---|---|---|
| `UserProfile` | `accounts` | `BigAutoField` | `OneToOneField(User)`, `FK(Workspace)` | Unique `user_id` |
| `EmailVerificationToken` | `accounts` | `BigAutoField` | `FK(User)`, `FK(Workspace)` | Unique `token_hash` |
| `LoginThrottle` | `accounts` | `BigAutoField` | — | Unique `identifier` (`ip\|email`) |
| `UserSession` | `accounts` | `BigAutoField` | `FK(User)` | Unique `session_key` |
| `Workspace` | `workspaces` | `UUIDField` | `FK(User, created_by)` | Unique `slug`, index `(status, slug)` |
| `WorkspaceMembership` | `workspaces` | `BigAutoField` | `FK(User)`, `FK(Workspace)` | `UniqueConstraint(user, workspace)` |
| `WorkspaceInvitation` | `workspaces` | `UUIDField` | `FK(Workspace)`, `FK(User, invited_by)` | Unique `token_hash` |
| `SupportAccessRequest` | `workspaces` | `UUIDField` | `FK(User)`, `FK(Workspace)` | Index `status` |
| `BusinessProfile` | `core` | `BigAutoField` | `OneToOneField(Workspace)` | Regex validators on GSTIN & PAN |
| `ActivityLog` | `core` | `BigAutoField` | `FK(Workspace)`, `FK(User)` | Indexes `(workspace, -created_at)`, `(entity_type, entity_id)` |
| `Client` | `clients` | `BigAutoField` | `FK(Workspace)` | Index `(is_archived, name)` |
| `Project` | `projects` | `BigAutoField` | `FK(Workspace)`, `FK(Client, PROTECT)` | Index `(client, status)` |
| `ServiceItem` | `services` | `BigAutoField` | `FK(Workspace)` | `is_active` index |
| `InvoiceSequence` | `invoicing` | `BigAutoField` | `FK(Workspace)` | `unique_together(workspace, doc_type, prefix, financial_year)` |
| `Invoice` | `invoicing` | `BigAutoField` | `FK(Workspace)`, `FK(Client, PROTECT)`, `FK(Project, SET_NULL)`, `FK(Quotation, SET_NULL)` | `UniqueConstraint(workspace, invoice_number)` |
| `InvoiceItem` | `invoicing` | `BigAutoField` | `FK(Invoice, CASCADE)`, `FK(ServiceItem, SET_NULL)` | Ordered by `sort_order, id` |
| `Quotation` | `quotations` | `BigAutoField` | `FK(Workspace)`, `FK(Client, PROTECT)`, `FK(Project, SET_NULL)` | `UniqueConstraint(workspace, quotation_number)` |
| `QuotationItem` | `quotations` | `BigAutoField` | `FK(Quotation, CASCADE)`, `FK(ServiceItem, SET_NULL)` | Ordered by `sort_order, id` |
| `Payment` | `payments` | `BigAutoField` | `FK(Workspace)`, `FK(Invoice, PROTECT)`, `FK(User, uploaded_by)` | Unique `idempotency_key`, index `(invoice, -payment_date)` |
| `ResourceExpense` | `expenses` | `BigAutoField` | `FK(Workspace)`, `FK(Project, SET_NULL)` | Index `(project, -expense_date)` |

### Why `DecimalField` Instead of `FloatField`
Binary floating-point numbers (`FloatField`) cannot represent base-10 fractions like `0.1` or `0.01` exactly, causing penny drift. `DecimalField(max_digits=12, decimal_places=2)` stores exact fixed-point decimals in PostgreSQL (`NUMERIC(12, 2)`).

### Django Shell Examples (Read & Inspect Safely)
```python
from clients.models import Client
from invoicing.models import Invoice

# Filter by workspace (never query without workspace in multi-tenant code)
qs = Invoice.objects.filter(workspace__slug='aisync-software-solutions', status='sent')
print(qs.query)  # Inspect generated SQL without executing
for inv in qs.select_related('client'):
    print(inv.invoice_number, inv.client.display_name, inv.grand_total)
```

---

## Chapter 6: Workspace and Multi-Tenant Architecture

AIsync Invoices uses **shared-database, shared-schema multi-tenancy**: all workspaces share the same PostgreSQL tables, separated by a `workspace_id` foreign key on every tenant-owned table.

### Role Definitions (Verified Implementation)
- **Platform Super Master** (`UserProfile.is_platform_super_master = True`): Platform owner. Views `/platform/dashboard/`, manages workspace plans/limits/status, and must create an explicit `SupportAccessRequest` (with reason, scope, and expiry) to access customer records.
- **Workspace Master Admin** (`WorkspaceMembership.ROLE_MASTER_ADMIN`): Full control over their workspace, members, roles, settings, and billing records. Protected against removing/demoting the last active Master Admin (`ensure_not_last_master_admin_loss`).
- **Workspace Admin** (`ROLE_ADMIN`): Manages operational records and non-Master-Admin members. Cannot modify Master Admins or workspace-level settings (`workspace.settings` / `workspace.manage`).
- **Workspace Member** (`ROLE_MEMBER`): Creates and edits clients, projects, services, invoices, quotations, payments, and expenses. Cannot manage members, roles, or delete/void invoices.
- **Workspace Viewer** (`ROLE_VIEWER`): Read-only access (`*.view`, `reports.view`).

### Verified Authorization Matrix

| Action / Permission | Platform Super Master | Master Admin | Workspace Admin | Member | Viewer |
|---|---|---|---|---|---|
| Access `/platform/dashboard/` | ✓ | — | — | — | — |
| Request audited support access | ✓ | — | — | — | — |
| `workspace.settings` | Support (`full`) | ✓ | — | — | — |
| `members.invite` / `members.remove` | Support (`full`) | ✓ | ✓ (non-Master) | — | — |
| `invoices.delete` (Void/Cancel) | Support (`full`) | ✓ | ✓ | — | — |
| `invoices.create` / `invoices.edit` | Support (`full`) | ✓ | ✓ | ✓ | — |
| `invoices.view` / `reports.view` | Support (`read_only`/`full`) | ✓ | ✓ | ✓ | ✓ |

### Why Workspace Scoping Prevents IDOR
```python
# UNSAFE (IDOR vulnerability — any logged-in user who guesses pk=42 could read another tenant's invoice)
Invoice.objects.get(pk=invoice_id)

# SAFE (Implemented in invoicing/views.py:296)
get_object_or_404(Invoice, pk=pk, workspace=request.workspace)
```

### Workspace Routing & Switching
- **Explicit URLs**: `/w/<workspace_slug>/dashboard/`, `/w/<workspace_slug>/members/`, `/w/<workspace_slug>/audit/`, `/w/<workspace_slug>/settings/`, `/w/<workspace_slug>/invoices/`, etc.
- **Backward-Compatible Root URLs**: `/`, `/invoices/`, `/clients/`, etc. resolve the active workspace from `request.session['active_workspace_id']` or `UserProfile.last_workspace` via `WorkspaceMiddleware`.

```mermaid
flowchart LR
    U[Authenticated User] --> MW[WorkspaceMiddleware]
    MW -->|/w/slug/...| M1{Active Membership or SupportAccessRequest?}
    MW -->|Root URL| M2[Session / last_workspace / Single Membership]
    M1 -->|Yes & Workspace Active| OK[Set request.workspace + workspace_perms]
    M1 -->|No| DENY[403 PermissionDenied]
    M2 -->|Suspended/Archived| SUSP[403 workspaces/suspended.html]
```

---

## Chapter 7: Authentication and Authorization

- **Authentication (`accounts/backends.py`)**: `EmailOrUsernameBackend` normalizes input (`strip().lower()`), matches `email__iexact` (with `username__iexact` fallback), checks PBKDF2 password hash, and verifies `is_active`.
- **Registration & Email Verification (`accounts/views.py:114-199`)**: Creates an inactive user (`is_active=False`), a `pending_verification` `Workspace`, a `WorkspaceMembership` (`master_admin`), a `BusinessProfile`, and a SHA-256 hashed `EmailVerificationToken` inside `transaction.atomic()`. Only after consuming the token are the user and workspace activated.
- **Brute-Force Protection (`accounts/security.py`)**: `LoginThrottle` locks an `(IP, email)` pair for 15 minutes after 5 failed attempts and always returns a generic `"Invalid email or password."` error to prevent account enumeration.
- **Two-Factor Authentication (`accounts/totp.py`)**: Pure-Python RFC 6238 TOTP (`generate_totp_secret`, `verify_totp`). Note: `REQUIRE_ADMIN_2FA` exists in `config/settings.py:165` as a configuration flag; currently 2FA is challenged when `profile.totp_enabled` is `True` (`PARTIALLY IMPLEMENTED` for mandatory enforcement—see Audit Report).
- **Sessions & Reauthentication**: `track_user_session` logs active sessions in `UserSession`, allowing remote revocation (`accounts:revoke_session`). Creating an additional workspace requires `has_recent_reauth` (`accounts/reauth.html`).

```mermaid
flowchart TD
    L[POST /accounts/login/] --> T{LoginThrottle locked?}
    T -->|Yes| E1[Generic Throttle Error]
    T -->|No| A[EmailOrUsernameBackend.authenticate]
    A -->|Fail| RF[record_failed_login -> Generic Error]
    A -->|Pass| EV{email_verified or superuser?}
    EV -->|No| E2[Verify Email Prompt]
    EV -->|Yes| TFA{totp_enabled?}
    TFA -->|Yes| C2[Redirect /accounts/verify-2fa/]
    TFA -->|No| OK[login + track_user_session -> post_login_redirect]
```

---

## Chapter 8: Client, Project and Service Management

Hierarchy: `Workspace → Client → Project → Invoice / Quotation / ResourceExpense`.
- **`Client` (`clients/models.py`)**: Stores contact info, billing address, `state_code` (2-digit GST code), `gstin`, `pan`, and `is_archived`. Aggregated properties (`total_invoiced`, `total_paid`, `outstanding_balance`) exclude `draft`, `cancelled`, and `void` invoices.
- **`Project` (`projects/models.py`)**: Links to `Client` with `on_delete=models.PROTECT` (prevents deleting a client with projects). Tracks `status`, `billing_type` (`fixed`, `hourly`, `mixed`), `quoted_price`, `hourly_rate`, dates, and `net_profit` (`total_invoiced - total_expenses`).
- **`ServiceItem` (`services/models.py`)**: Reusable catalogue (`default_price`, `default_unit`, `default_gst_rate`, `sac_code`). `services/views.py:seed_services` populates 9 default freelance software services per workspace.

---

## Chapter 9: Invoice Architecture

### Actual Invoice Statuses (`invoicing/models.py:55-72`)
`draft`, `sent`, `partially_paid`, `paid`, `overdue`, `cancelled`, `void`.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> sent: Issue / Save & Issue
    draft --> partially_paid: Save with Partial Payment
    draft --> paid: Save & Mark as Paid
    sent --> partially_paid: Partial Payment Recorded
    sent --> paid: Full Payment Recorded
    partially_paid --> paid: Remaining Payment Recorded
    draft --> cancelled: Cancel
    draft --> void: Void
    sent --> void: Void (if 0 payments)
```

- **Editability**: `Invoice.is_locked` (`invoicing/models.py:265-268`) returns `True` only for `cancelled` and `void`. Active invoices (`draft`, `sent`, `partially_paid`, `overdue`) can be edited via `invoice_edit`, which recalculates totals and runs `sync_payment_status(save=True)` so `amount_paid` and `balance_due` stay reconciled.
- **Duplicate**: `invoice_duplicate` creates a fresh `draft` invoice with a new sequence number.

---

## Chapter 10: Financial Calculations

All financial math lives exclusively in `invoicing/calculations.py` using `Decimal` with `ROUND_HALF_UP` to `0.01`. Frontend JS in `invoice_builder.html` is **preview-only**; the server ignores client-submitted totals and recomputes everything from line items.

### Verified Line & Document Formulas (`invoicing/calculations.py:61-196`)
```text
Work Amount (fixed)  = Quantity × Unit Price
Work Amount (hourly) = Hours × Hourly Rate
Base Amount          = round2(Work Amount + Resource Charges)
Item Discount        = min(round2(Discount Amount), Base Amount)
Net Amount           = round2(Base Amount − Item Discount)
```
If an invoice-level discount (`flat` or `percent`) is present, `calculate_document_totals` prorates it proportionally across item `net_amount` values (assigning any rounding remainder to the last item) before computing GST so line taxes and grand total reconcile to the exact paisa (`taxable_amount + tax_total + additional_charges == grand_total`).

**Numerical Example (Mixed + Invoice % Discount, Inter-State 18%):**
- Item: `1 × ₹10,000.00`, `10%` invoice discount → `discount_total = ₹1,000.00`, `taxable_amount = ₹9,000.00`, `igst_total = ₹1,620.00`, `grand_total = ₹10,620.00` (verified in `invoicing/tests.py:109-125`).

---

## Chapter 11: GST and Tax Management

- **Tax Modes** (`Invoice.TAX_MODE_CHOICES`): `none` (No Tax), `exclusive` (GST added on top), `inclusive` (GST extracted from gross amount).
- **Supply Types** (`Invoice.SUPPLY_TYPE_CHOICES`): `intra_state` (CGST + SGST) and `inter_state` (IGST). The builder auto-suggests `intra_state` when `Client.state_code == BusinessProfile.state_code`.
- **Inclusive Tax Extraction (`invoicing/calculations.py:97-100`)**:
  ```python
  line_total = net_amount
  divisor = Decimal('1') + (rate / HUNDRED)
  taxable_amount = round_money(line_total / divisor)
  tax_amount = round_money(line_total - taxable_amount)
  ```
- **Zero Penny Drift Split (`invoicing/calculations.py:49-58`)**:
  `cgst = round_money(tax_amount / Decimal('2'))` and `sgst = tax_amount - cgst`, guaranteeing `cgst + sgst == tax_amount` even on odd amounts like `₹5.05` (`2.53 + 2.52`).
- *Note*: Software tax calculations implement standard arithmetic formulas and do not constitute legal or chartered accountancy advice.

---

## Chapter 12: Invoice Number Generation

**Source:** `invoicing/models.py:25-50`
```python
@classmethod
def next_number(cls, doc_type: str, prefix: str, ref_date=None, workspace=None) -> str:
    fy = get_current_financial_year(ref_date)
    with transaction.atomic():
        seq, _ = cls.objects.select_for_update().get_or_create(
            workspace=workspace,
            doc_type=doc_type,
            prefix=prefix,
            financial_year=fy,
            defaults={'last_number': 0},
        )
        seq.last_number += 1
        seq.save(update_fields=['last_number'])
        return f'{prefix}-{fy}-{seq.last_number:04d}'
```
- **Why `Invoice.objects.count() + 1` is unsafe**: Concurrent requests read the same count and collide, and deleting/voiding breaks numbering.
- **How this works**: `select_for_update()` acquires a row-level lock in PostgreSQL inside `transaction.atomic()`, scoped per `(workspace, doc_type, prefix, financial_year)` (Indian FY April–March, e.g. `INV-2026-27-0001`), backed by `UniqueConstraint(fields=['workspace', 'invoice_number'])`.

---

## Chapter 13: Quotations and Estimates

`Quotation` and `QuotationItem` (`quotations/models.py`) reuse the exact same `calculate_document_totals` engine.
- Tracks `title`, `project_scope`, `deliverables`, `payment_milestones`, `valid_until`, and `status` (`draft`, `sent`, `accepted`, `rejected`, `expired`, `converted`).
- **Conversion (`quotations/views.py:164-224`)**: Inside `transaction.atomic()`, `quotation_convert` creates a new `draft` `Invoice` linked via `source_quotation=qtn`, copies all `QuotationItem` rows into `InvoiceItem`, recalculates totals, and marks the quotation `converted` while **preserving the original quotation and its items intact**. Duplicate conversion returns the existing converted invoice.

```mermaid
flowchart LR
    Q[Quotation] -->|POST /quotations/pk/convert/| CHK{Already converted?}
    CHK -->|Yes| EX[Redirect to existing Invoice]
    CHK -->|No| TX[transaction.atomic]
    TX --> INV[Create Draft Invoice + Copy Items + Recalculate]
    INV --> UPD[Mark Quotation status='converted']
    UPD --> LOG[ActivityLog + Redirect to Invoice]
```

---

## Chapter 14: Payment Management

- **`Payment` (`payments/models.py`)**: Supports `upi`, `bank_transfer`, `cash`, `card`, `other`, plus optional `screenshot_path` (Supabase Storage object path) and `idempotency_key` (`unique=True`).
- **Validation (`Payment.clean`)**: Rejects `amount <= 0`, blocks payments on `cancelled`/`void` invoices, and rejects overpayments (`existing_other + self.amount > self.invoice.grand_total`).
- **Automatic Status Sync (`Payment.save`)**: Runs `full_clean()` and `self.invoice.sync_payment_status(save=True)` inside `transaction.atomic()` so `amount_paid`, `balance_due`, and `Invoice.status` (`partially_paid` / `paid`) are always consistent.
- **Duplicate Prevention**: Both `PaymentForm` (`idempotency_key` UUID) and `static/js/app.js` (submit button disable) prevent double submissions.

```mermaid
flowchart TD
    P[Submit Payment + Optional Screenshot] --> IDEM{idempotency_key exists?}
    IDEM -->|Yes| DUP[Prevent Duplicate & Redirect]
    IDEM -->|No| VAL[Validate Form & Image File]
    VAL --> UP[Upload Screenshot to Private Supabase Storage]
    UP -->|Fail| ERR[Show Error, No DB Record Created]
    UP -->|OK| TX[transaction.atomic: Save Payment + sync_payment_status]
    TX -->|DB Error| DEL[Delete Uploaded Storage Object]
    TX -->|OK| DONE[Redirect to Invoice Detail]
```

---

## Chapter 15: Expense Management

- **`ResourceExpense` (`expenses/models.py`)**: Tracks internal costs (`hosting`, `domains`, `subscriptions`, `apis`, `software`, `other`), `vendor`, `amount > 0`, `expense_date`, and `is_billable`.
- **Profitability (`projects/models.py:72-74`)**: `Project.net_profit = total_invoiced - total_expenses`.
- *Limitation*: `total_invoiced` uses invoiced `grand_total` (including GST) rather than collected cash excluding GST (`PARTIALLY IMPLEMENTED` for strict net-of-tax cash profitability).

---

## Chapter 16: Business Logic and Service Layer

- **Where logic lives**: Financial calculations (`invoicing/calculations.py`), PDF rendering (`invoicing/pdf.py`), storage (`core/storage.py`), RBAC (`workspaces/permissions.py`), and auth throttling/TOTP (`accounts/security.py`, `accounts/totp.py`) are cleanly modularized into dedicated modules.
- **Fat Views / Duplication**: `invoicing/views.py` and `quotations/views.py` share `_extract_items_from_post` and have similar `_builder_context` helpers, and `invoice_create`/`invoice_edit` handle form+items orchestration directly in the view. Extracting an `invoicing/services.py` (`PROPOSED IMPROVEMENT`) would make views thinner.

---

## Chapter 17: Django Forms and Validation

Every user-editable model uses a Django `ModelForm` or `Form`:
- `BusinessProfileForm` (`core/forms.py`): normalizes `gstin`, `pan`, `ifsc_code` to uppercase via `clean_<field>()`.
- `ClientForm` (`clients/forms.py`), `ProjectForm` (`projects/forms.py`), `InvoiceForm` (`invoicing/forms.py`), `QuotationForm` (`quotations/forms.py`), `PaymentForm` (`payments/forms.py`), `ResourceExpenseForm` (`expenses/forms.py`): accept `workspace=request.workspace` in `__init__` to restrict foreign-key `<select>` querysets strictly to the active tenant.
- `WorkspaceRegistrationForm` (`accounts/forms.py`): validates case-insensitive email uniqueness (`User.objects.filter(email__iexact=email).exists()`) and runs Django's `validate_password`.
- `PaymentForm.clean_screenshot()` (`payments/forms.py`): calls `validate_image_upload` (`core/validators.py`) checking extension, `MAX_UPLOAD_SIZE_MB`, and Pillow `img.verify()`.
- **Why server-side validation is mandatory**: HTML `required`, `min`, and `accept` attributes can be bypassed with `curl` or DevTools; Django validates all inputs on the server before `save()`.

---

## Chapter 18: Frontend Architecture

- **Layout & Styling**: `templates/base.html` loads Tailwind CSS (`cdn.tailwindcss.com`), Inter font, and `static/css/app.css` (custom design tokens, `.card`, `.btn-primary`, `.btn-secondary`, `.form-input`, mobile `16px` input rule, `44px` touch targets, `prefers-reduced-motion`, and drawer styles).
- **Navigation**: `templates/includes/sidebar.html` (desktop fixed sidebar, mobile slide-over drawer) + `templates/includes/topbar.html` (sticky header with `#sidebar-open-btn`, `aria-expanded`, and `+ New Invoice` CTA). `static/js/app.js` handles drawer open/close, `Escape` key, body scroll lock (`drawer-open`), alert dismissal, and duplicate-submit prevention.
- **Dynamic Builders**: `templates/invoicing/invoice_builder.html` and `templates/quotations/quotation_builder.html` share `templates/invoicing/_builder_row.html`. Django passes `services_json`, `clients_state_json`, and `projects_json` safely; JS clones `<template id="item-row-template">` for new rows, filters projects by client, and updates the sticky INR summary preview.
- **Mobile Audit Status**: Verified with Playwright across `320px`, `360px`, `390px`, `430px`, `667px` landscape, `768px`, and `1440px` (`124/124` checks passed, zero horizontal overflow). Note: `templates/base.html` uses the Tailwind Play CDN (`PARTIALLY IMPLEMENTED` for production performance—see Chapter 24 & 31).

---

## Chapter 19: PDF Generation

- **Engine**: **WeasyPrint 70.0** (`invoicing/pdf.py`).
- **Templates**: `templates/invoicing/invoice_pdf.html` and `templates/quotations/quotation_pdf.html` use dedicated A4 `@page` CSS (`size: A4; margin: 14mm 14mm 18mm 14mm`), `@bottom-left` / `@bottom-right` page counters, `thead { display: table-header-group; }` for repeated headers across pages, `tr { page-break-inside: avoid; }`, and `DejaVu Sans` for Unicode `₹` rendering.
- **Logo Resolution (`invoicing/pdf.py:9-26`)**: If `BusinessProfile.logo_path` is set in Supabase Storage, generates a short-lived signed URL; otherwise resolves the local file URI (`logo_path.as_uri()`).
- **Preview vs Download**: `/invoices/<pk>/preview/` renders HTML with a Print/Download bar (`overflow-x: auto` on narrow screens); `/invoices/<pk>/pdf/` streams `application/pdf` bytes.

```mermaid
flowchart LR
    REQ[GET /invoices/pk/pdf/] --> AUTH[Workspace Auth Check]
    AUTH --> LOGO[Resolve Signed URL or Local Logo URI]
    LOGO --> HTML[render_to_string invoice_pdf.html]
    HTML --> WP[weasyprint.HTML.write_pdf]
    WP --> RES[HttpResponse application/pdf]
```

---

## Chapter 20: API Architecture

**Status:** `NOT IMPLEMENTED` (no Django REST Framework or JSON REST API endpoints exist).
The application is a server-rendered Django template monolith. The only JSON embedded for frontend UX is read-only template context (`services_json`, `clients_state_json`, `projects_json`) inside the authenticated invoice/quotation builders.

---

## Chapter 21: Database Transactions and Data Integrity

- **Atomic Operations**:
  - `InvoiceSequence.next_number` (`invoicing/models.py:41`): `transaction.atomic()` + `select_for_update()` prevents duplicate invoice numbers under concurrency.
  - `invoice_create` / `invoice_edit` / `quotation_convert`: wrap document creation, item creation, total recalculation, and optional immediate payment in `transaction.atomic()`. If any step raises `ValidationError` or `StorageServiceError`, the entire DB transaction rolls back cleanly.
  - `Payment.save` (`payments/models.py:72-78`): wraps `full_clean()`, `save()`, and `invoice.sync_payment_status()` atomically.
- **SQLite vs PostgreSQL**: SQLite serializes writes at the database file level (ignoring row locks), whereas Supabase PostgreSQL enforces true row-level locking on `select_for_update()`.

---

## Chapter 22: Historical Data and Financial Snapshots

When `Invoice.capture_snapshots()` (`invoicing/models.py:166-204`) or `Quotation.capture_snapshots()` runs, it copies `BusinessProfile` fields into `business_snapshot` (`JSONField`) and `Client` fields into `client_snapshot` (`JSONField`).
- **What is protected**: Changing a client's name/address/GSTIN or your business address/bank details later does **not** alter previously issued invoice PDFs (`invoice_pdf.html` reads `biz=invoice.business_snapshot` and `cli=invoice.client_snapshot`).
- **Limitation**: `logo_url` in `business_snapshot` is not used when Supabase Storage is active (because signed URLs expire); instead `invoicing/pdf.py` generates a fresh signed URL from `BusinessProfile.logo_path`.

---

## Chapter 23: Security Audit

| Severity | Location | Problem | Risk | Recommended Fix |
|---|---|---|---|---|
| Medium | `config/settings.py:165` | `REQUIRE_ADMIN_2FA` env flag is defined but not yet enforced in `accounts/views.py` if an admin has `totp_enabled=False`. | Admin accounts without 2FA enabled can still log in even when `REQUIRE_ADMIN_2FA=True`. | Enforce redirect to `accounts:totp_setup` in `WorkspaceMiddleware` or `login_view` when `REQUIRE_ADMIN_2FA=True` and user is admin/super-master (`PROPOSED IMPROVEMENT`). |
| Medium | `templates/base.html:8` | Tailwind CSS loaded from `https://cdn.tailwindcss.com` without SRI hash. | Third-party CDN dependency in production; slower mobile First Contentful Paint. | Compile Tailwind CSS into `static/css/tailwind.min.css` during build (`PROPOSED IMPROVEMENT`). |
| Low | `invoicing/views.py:210-217` | `invoice_create` / `invoice_edit` accept `payment_date` directly from POST without explicit date-format validation before `Payment.objects.create`. | Malformed date string raises `ValidationError` caught by outer handler (safe, no 500), but loses item rows on re-render. | Parse/validate `payment_date` via a small `PaymentInlineForm` before saving (`PROPOSED IMPROVEMENT`). |
| Info | `config/settings.py` | Verified protections active: CSRF middleware, `SESSION_COOKIE_HTTPONLY`, `CSRF_COOKIE_HTTPONLY`, `X_FRAME_OPTIONS='DENY'`, `SECURE_CONTENT_TYPE_NOSNIFF`, PBKDF2 hashing, SHA-256 token hashing, `LoginThrottle`, `url_has_allowed_host_and_scheme`, `WorkspaceMiddleware` isolation. | — | Keep `DEBUG=False` and strong `SECRET_KEY` in production. |

---

## Chapter 24: Performance and Optimization

- **Implemented**: `select_related` and `prefetch_related` on `invoice_detail`, `quotation_detail`, `payment_list`, `expense_list`, `project_list`, and `WorkspaceMiddleware` (`select_related('workspace')`). Database indexes on `(workspace, status)`, `(workspace, -created_at)`, `(status, due_date)`, `(client, -issue_date)`, `(project, -expense_date)`.
- **Bottlenecks / Opportunities**:
  - **Unpaginated list views**: `invoice_list`, `client_list`, `payment_list`, `expense_list` load full QuerySets (`PROPOSED IMPROVEMENT`: add Django `Paginator` with 25 items/page).
  - **Client/Project list N+1**: `client_list.html` calls `{{ client.outstanding_balance }}` per row, which executes a `Sum('balance_due')` query per client (`PROPOSED IMPROVEMENT`: annotate `outstanding_balance` in `clients/views.py:client_list`).
  - **Tailwind CDN**: Replacing CDN JS compiler with a prebuilt CSS bundle will significantly improve mobile Lighthouse Performance.

---

## Chapter 25: Testing and Quality Assurance

### Test Coverage Matrix (Verified: 37/37 Passing)

| Feature | Test File | Expected Result | Status |
|---|---|---|---|
| Currency formatting & BusinessProfile + logo validation | `core/tests.py` | Formats `₹1,23,456.78`, rejects `.exe` | Passed |
| End-to-end 17-route auth & full billing workflow | `core/tests_e2e.py` | Redirects unauth, creates client→project→quote→invoice→PDF→payment→expense→dashboard | Passed |
| Registration, email verification, duplicate email | `workspaces/tests.py` | Activates workspace on token, blocks replay & dup email | Passed |
| Login throttling & TOTP 2FA | `workspaces/tests.py` | Locks after 5 fails, verifies 6-digit TOTP | Passed |
| Cross-workspace IDOR & FK manipulation | `workspaces/tests.py` | Returns 404/403 and blocks cross-tenant FK | Passed |
| RBAC role boundaries & last Master Admin | `workspaces/tests.py` | Viewer blocked (403); last Master Admin protected | Passed |
| Invitations & Platform Super Master support access | `workspaces/tests.py` | Token single-use; audited `SupportAccessRequest` works | Passed |
| GST Exclusive/Inclusive/No-Tax, penny split, PDF, Save-as-Paid, Partial Paid | `invoicing/tests.py` | Exact `Decimal` totals, `%PDF-`, payment records created | Passed |
| Quotation create & conversion | `quotations/tests.py` | Preserves original quotation, creates draft invoice | Passed |
| Partial/full payments, idempotency, Supabase Storage mocks | `payments/tests.py` | Prevents dupes, rejects invalid/oversized, signed URL + 404 cross-tenant | Passed |
| Projects, Services, Expenses, Dashboard | `projects/tests.py`, `services/tests.py`, `expenses/tests.py`, `dashboard/tests.py` | All CRUD and KPIs accurate | Passed |

**Verified Commands:**
```bash
wsl bash -c "DATABASE_URL='' SUPABASE_SECRET_KEY='' ./env/bin/python manage.py check"
wsl bash -c "DATABASE_URL='' SUPABASE_SECRET_KEY='' ./env/bin/python manage.py makemigrations --check --dry-run"
wsl bash -c "DATABASE_URL='' SUPABASE_SECRET_KEY='' ./env/bin/python manage.py test"
```

---

## Chapter 26: Configuration and Environment Variables

Safe template (see `.env.example` — never commit `.env`):
```env
SECRET_KEY=replace-with-your-own-long-random-secret
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,.onrender.com
CSRF_TRUSTED_ORIGINS=https://yourdomain.com
DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE
DB_USE_TRANSACTION_POOLER=False
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SECRET_KEY=replace-with-supabase-secret-key
SUPABASE_STORAGE_BUCKET=payment-screenshots
SUPABASE_SIGNED_URL_EXPIRY=300
MAX_UPLOAD_SIZE_MB=5
TIME_ZONE=Asia/Kolkata
CURRENCY_SYMBOL=₹
CURRENCY_CODE=INR
SESSION_COOKIE_AGE_SECONDS=1209600
REQUIRE_ADMIN_2FA=False
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=True
DEFAULT_FROM_EMAIL=noreply@yourdomain.com
```

---

## Chapter 27: Installation and Local Development

### Linux / macOS / WSL
```bash
python3 -m venv env
source env/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Keep DATABASE_URL empty for local SQLite
python manage.py migrate
python manage.py provision_super_master --email you@example.com --name "Your Name"
python manage.py runserver
```

### Windows PowerShell
```powershell
python -m venv env
.\env\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py provision_super_master --email you@example.com --name "Your Name"
python manage.py runserver
```
*Common Issue*: On Linux/WSL, WeasyPrint requires system Pango/Cairo libraries; if `import weasyprint` fails with `OSError`, install `libpango-1.0-0 libpangocairo-1.0-0 libcairo2 libgdk-pixbuf2.0-0`.

---

## Chapter 28: Deployment Architecture

```mermaid
flowchart LR
    U[HTTPS Client] --> R[Render / Reverse Proxy HTTPS]
    R --> G[Gunicorn WSGI config.wsgi:application]
    G --> WN[WhiteNoise Static Files]
    G --> DJ[Django 6.1.4]
    DJ --> PG[(Supabase PostgreSQL Pooler SSL)]
    DJ --> ST[(Supabase Private Storage Bucket)]
    DJ --> SMTP[SMTP Email Provider]
```

- **Procfile**: `web: gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
- **Build Command**: `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate`
- **Production Checklist**: `DEBUG=False`, unique `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `DATABASE_URL` (SSL), private `payment-screenshots` bucket, SMTP credentials configured, `manage.py check --deploy` passing with 0 issues.

---

## Chapter 29: Debugging Handbook

1. **Login Redirect Loop / Redirected to `/workspaces/select/`**: User is active/verified but has 0 active `WorkspaceMembership`s. *Fix*: Run `assign_initial_workspace` or create a workspace via `/workspaces/create/`.
2. **`404` on Invoice/Client that exists in DB**: The record belongs to a different `workspace` (or `workspace=None`). *Investigate*: Check `Invoice.objects.filter(pk=...).values('id', 'workspace_id')`.
3. **Database URL Password with `@` Fails**: Special characters in `DATABASE_URL` password must be URL-encoded (e.g. `@` → `%40`).
4. **WeasyPrint Missing Logo / Font**: Ensure `SUPABASE_SECRET_KEY` is valid for signed URLs or local `media/` exists, and `DejaVu Sans` is installed.
5. **CSRF 403 on Production**: Add your exact `https://...` domain to `CSRF_TRUSTED_ORIGINS` and ensure `SECURE_PROXY_SSL_HEADER` is active (`DEBUG=False`).
6. **`manage.py test` Fails on Remote Supabase Pooler**: Run unit tests with `DATABASE_URL='' SUPABASE_SECRET_KEY=''` so Django uses an isolated local test database.

---

## Chapter 30: Feature Implementation Tutorials

### Adding a New Workspace-Scoped Model & Feature
1. **Model**: Add `workspace = models.ForeignKey('workspaces.Workspace', on_delete=models.CASCADE, related_name='...')` and inherit `TimeStampedModel` (`core/models.py`).
2. **Migration**: Run `python manage.py makemigrations <app>` and `python manage.py migrate`.
3. **Permission**: Add a permission key (e.g. `'notes.manage'`) to `ALL_PERMISSIONS` and relevant role sets in `workspaces/permissions.py`.
4. **Form**: Pass `workspace=None` to `__init__` and filter any `ModelChoiceField` querysets by `workspace`.
5. **View**: Decorate with `@login_required` and `@workspace_permission_required('notes.manage')`; filter queries by `workspace=request.workspace` and assign `obj.workspace = request.workspace` on create.
6. **URL & Template**: Register in `<app>/urls.py`, extend `base.html`, and add a sidebar link gated by `{% if 'notes.manage' in workspace_perms %}`.
7. **Test**: Add unit tests including a cross-workspace IDOR test (`setup_user_workspace` for User A and User B, assert 404).

---

## Chapter 31: Architecture Review and Technical Debt

| Priority | Problem | Evidence | Impact | Recommended Improvement |
|---|---|---|---|---|
| High | Tailwind Play CDN used in `base.html` | `templates/base.html:8` | Slower mobile load & external CDN dependency | Build compiled Tailwind CSS into `static/css/` |
| Medium | `REQUIRE_ADMIN_2FA` setting not enforced on login | `config/settings.py:165` | Admins without 2FA are not forced to enroll | Enforce enrollment redirect when `REQUIRE_ADMIN_2FA=True` |
| Medium | Unpaginated list views & `client_list` N+1 property | `clients/views.py`, `invoicing/views.py` | Slower rendering as data grows past 100+ rows | Add `Paginator` and `annotate()` in `client_list` |
| Low | Duplicated `_extract_items_from_post` / builder JS | `invoicing/views.py`, `quotation_builder.html` | Two places to update if line-item fields change | Extract shared `static/js/document_builder.js` |

---

## Chapter 32: Recommended Production Roadmap

- **Phase 1 (Immediate)**: Configure production SMTP (`EMAIL_HOST*`) so verification and invitation emails deliver externally.
- **Phase 2 (Security)**: Enforce `REQUIRE_ADMIN_2FA=True` enrollment for `Platform Super Master` and `Workspace Master Admin`.
- **Phase 3 (Performance)**: Compile Tailwind CSS locally for production (`whitenoise`), add `Paginator` to list views, and annotate `client_list` balances.
- **Phase 4 (Operations)**: Enable automated daily PostgreSQL backups in Supabase and error monitoring (e.g., Sentry).

---

## Chapter 33: Glossary

- **ORM**: Django's Object-Relational Mapper—translates Python model classes into SQL queries.
- **QuerySet**: A lazy database query object (`Invoice.objects.filter(...)`) that executes SQL only when evaluated.
- **Migration**: Versioned Python file describing schema changes (`makemigrations` / `migrate`).
- **Middleware**: Request/response hook (`WorkspaceMiddleware`) executed around every view.
- **Authentication vs Authorization**: Authentication proves *who you are* (login); authorization decides *what you can do* (`workspace_permission_required`).
- **Tenant / Workspace**: An isolated customer organization (`Workspace`) whose records are separated by `workspace_id`.
- **IDOR**: Insecure Direct Object Reference—accessing another tenant's record by guessing its ID; prevented by filtering with `workspace=request.workspace`.
- **Decimal / Quantize**: Fixed-point base-10 arithmetic (`ROUND_HALF_UP`) used to avoid floating-point rounding errors.
- **Transaction / Atomicity**: `transaction.atomic()` ensures multi-step writes succeed together or roll back completely.
- **Idempotency**: Ensuring duplicate submissions (e.g., `Payment.idempotency_key`) do not create duplicate financial records.
- **Snapshot**: Frozen JSON copy of business/client details stored on an issued `Invoice` (`business_snapshot`, `client_snapshot`).

---

## Mandatory Codebase Audit Report

- **Repository Overview**: Modular monolithic Django 6.1.4 application with 11 installed custom apps (`core`, `accounts`, `workspaces`, `clients`, `projects`, `services`, `invoicing`, `quotations`, `payments`, `expenses`, `dashboard`), PostgreSQL (Supabase) + SQLite fallback, private Supabase Storage, and WeasyPrint A4 PDF generation.
- **Models Discovered**: `UserProfile`, `EmailVerificationToken`, `LoginThrottle`, `UserSession`, `Workspace`, `WorkspaceMembership`, `WorkspaceInvitation`, `SupportAccessRequest`, `BusinessProfile`, `ActivityLog`, `Client`, `Project`, `ServiceItem`, `InvoiceSequence`, `Invoice`, `InvoiceItem`, `Quotation`, `QuotationItem`, `Payment`, `ResourceExpense`.
- **Views & Services Discovered**: Function-based views across all 11 apps protected by `@login_required` and `@workspace_permission_required` (plus `@platform_super_master_required`), backed by `invoicing/calculations.py`, `invoicing/pdf.py`, `core/storage.py`, `workspaces/permissions.py`, `workspaces/middleware.py`, `accounts/security.py`, and `accounts/totp.py`.
- **APIs Discovered**: None (`NOT IMPLEMENTED`; server-rendered HTML application).
- **Verified Issues & Risks**: `REQUIRE_ADMIN_2FA` flag not yet enforced on login (`config/settings.py:165`); Tailwind loaded via CDN (`templates/base.html:8`); list views unpaginated; `Project.net_profit` includes GST in `total_invoiced`.
- **Checks Executed**: `manage.py check` (0 issues), `manage.py makemigrations --check --dry-run` (no changes detected), `manage.py test` (37/37 tests passed in isolated mode).

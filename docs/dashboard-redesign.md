# Invoicia Dashboard & Project Financial Management Redesign

## 1. Architecture Overview
The dashboard and project financial reporting layer has been centralized into **`dashboard/reporting.py`** while preserving all existing Django models, migrations, and workspace isolation rules.

- **Business Dashboard (`/`)**: Consolidated workspace-wide financial overview across all projects plus an explicit **Unassigned** bucket (`project__isnull=True`).
- **Dedicated Project Dashboard (`/projects/<pk>/`)**: Isolated project-level financial hub with lifetime vs. period totals, contract utilization, cash-based contribution, and 7 navigation tabs (`Overview`, `Invoices`, `Quotations`, `Payments`, `Expenses`, `Services`, `Activity`).
- **Information Architecture**: Sidebar reorganized into `WORKSPACE`, `BILLING`, `OPERATIONS`, and `ADMINISTRATION`.

## 2. Centralized Financial Reporting Service (`dashboard/reporting.py`)
All financial aggregations use `Decimal` (`ZERO = Decimal('0.00')`) and workspace-scoped queries (`workspace=request.workspace`):

- **Total Invoiced**: Sum of `grand_total` on qualifying invoices (`exclude(status__in=['draft', 'cancelled', 'void'])`) filtered by `issue_date` within the selected period.
- **Payments Collected**: Sum of `Payment.amount` (excluding cancelled/void invoices) filtered by `payment_date` within the selected period.
- **Outstanding Receivables**: Point-in-time sum of `Invoice.balance_due` (`balance_due > 0`) on qualifying invoices.
- **Overdue Receivables**: Point-in-time sum of `Invoice.balance_due` and count where `due_date < today`.
- **Expenses**: Sum of `ResourceExpense.amount` filtered by `expense_date`.
- **Project Breakdown**: Computed via 4 grouped `values(...).annotate(Sum(...))` queries (zero N+1 queries) plus an explicit **Unassigned** row when `project_id=None` records exist.
- **Project Contribution**: Explicitly labeled as **Cash-based contribution** (`Payments Collected − Project Expenses`) and **Invoiced contribution** (`Total Invoiced − Project Expenses`).

## 3. Global Date Filters
Supported presets (`DATE_PRESETS`): `this_month` (default on Business Dashboard), `last_month`, `this_week`, `last_week`, `today`, `yesterday`, `this_quarter`, `this_fy` (Indian FY April–March), `last_fy`, `all_time` (default on Project Dashboard), and `custom` (validated so `start_date <= end_date`).

## 4. Easy Editing & Unassigned Record Management
- `?project=unassigned` and `?project=<id>` filters added to `invoicing:list` and `expenses:list`.
- `invoicing:assign_project`, `expenses:assign_project`, and `projects:update_deadline` (`@require_POST`, `@workspace_permission_required`) allow fast assignment and deadline updates with `ActivityLog` audit entries.

## 5. Security & Mobile Responsiveness
- Every reporting query, project dashboard, and assignment endpoint enforces `@login_required`, `@workspace_permission_required`, and `workspace=request.workspace`.
- Mobile (`< 768px`) renders stacked project financial cards instead of wide tables and horizontally scrollable project tabs.

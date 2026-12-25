"""
Centralized financial reporting service for AIsync Invoices.
All dashboard and project financial metrics use Decimal arithmetic and workspace-scoped queries.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone
from clients.models import Client
from core.models import ActivityLog
from expenses.models import ResourceExpense
from invoicing.models import Invoice
from payments.models import Payment
from projects.models import Project
from quotations.models import Quotation

ZERO = Decimal('0.00')
EXCLUDED_INVOICE_STATUSES = [Invoice.STATUS_DRAFT, Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID]

DATE_PRESETS = [
    ('this_month', 'This month'),
    ('last_month', 'Last month'),
    ('this_week', 'This week'),
    ('last_week', 'Last week'),
    ('today', 'Today'),
    ('yesterday', 'Yesterday'),
    ('this_quarter', 'This quarter'),
    ('this_fy', 'This financial year'),
    ('last_fy', 'Last financial year'),
    ('all_time', 'All time'),
    ('custom', 'Custom range'),
]


@dataclass
class DateRangeSelection:
    preset: str
    label: str
    start_date: date | None
    end_date: date | None
    prev_start: date | None
    prev_end: date | None
    error: str = ''


def _indian_fy_bounds(ref_date: date):
    """Return (fy_start, fy_end) for Indian Financial Year (April 1 - March 31)."""
    if ref_date.month >= 4:
        return date(ref_date.year, 4, 1), date(ref_date.year + 1, 3, 31)
    return date(ref_date.year - 1, 4, 1), date(ref_date.year, 3, 31)


def _month_bounds(year: int, month: int):
    start = date(year, month, 1)
    if month == 12:
        end = date(year, 12, 31)
    else:
        end = date(year, month + 1, 1) - timedelta(days=1)
    return start, end


def resolve_date_range(preset: str = 'this_month', start_str: str = '', end_str: str = '', today: date = None) -> DateRangeSelection:
    """Resolve a date preset or custom range into exact start/end dates and comparison period."""
    today = today or timezone.localdate()
    valid_presets = dict(DATE_PRESETS)
    if preset not in valid_presets:
        preset = 'this_month'

    start_date = None
    end_date = None
    prev_start = None
    prev_end = None
    error = ''

    if preset == 'today':
        start_date = end_date = today
        prev_start = prev_end = today - timedelta(days=1)
    elif preset == 'yesterday':
        start_date = end_date = today - timedelta(days=1)
        prev_start = prev_end = today - timedelta(days=2)
    elif preset == 'this_week':
        start_date = today - timedelta(days=today.weekday())
        end_date = start_date + timedelta(days=6)
        prev_start = start_date - timedelta(days=7)
        prev_end = start_date - timedelta(days=1)
    elif preset == 'last_week':
        this_mon = today - timedelta(days=today.weekday())
        start_date = this_mon - timedelta(days=7)
        end_date = this_mon - timedelta(days=1)
        prev_start = start_date - timedelta(days=7)
        prev_end = start_date - timedelta(days=1)
    elif preset == 'this_month':
        start_date, end_date = _month_bounds(today.year, today.month)
        pm_year = today.year - 1 if today.month == 1 else today.year
        pm_month = 12 if today.month == 1 else today.month - 1
        prev_start, prev_end = _month_bounds(pm_year, pm_month)
    elif preset == 'last_month':
        lm_year = today.year - 1 if today.month == 1 else today.year
        lm_month = 12 if today.month == 1 else today.month - 1
        start_date, end_date = _month_bounds(lm_year, lm_month)
        pm_year = lm_year - 1 if lm_month == 1 else lm_year
        pm_month = 12 if lm_month == 1 else lm_month - 1
        prev_start, prev_end = _month_bounds(pm_year, pm_month)
    elif preset == 'this_quarter':
        q_start_month = ((today.month - 1) // 3) * 3 + 1
        start_date = date(today.year, q_start_month, 1)
        _, end_date = _month_bounds(today.year, q_start_month + 2)
        pq_year = today.year - 1 if q_start_month == 1 else today.year
        pq_month = 10 if q_start_month == 1 else q_start_month - 3
        prev_start = date(pq_year, pq_month, 1)
        _, prev_end = _month_bounds(pq_year, pq_month + 2)
    elif preset == 'this_fy':
        start_date, end_date = _indian_fy_bounds(today)
        prev_start = date(start_date.year - 1, 4, 1)
        prev_end = date(start_date.year, 3, 31)
    elif preset == 'last_fy':
        cur_start, _ = _indian_fy_bounds(today)
        start_date = date(cur_start.year - 1, 4, 1)
        end_date = date(cur_start.year, 3, 31)
        prev_start = date(cur_start.year - 2, 4, 1)
        prev_end = date(cur_start.year - 1, 3, 31)
    elif preset == 'custom':
        try:
            if start_str and end_str:
                start_date = date.fromisoformat(start_str)
                end_date = date.fromisoformat(end_str)
                if start_date > end_date:
                    error = 'Start date cannot be after end date.'
                    start_date, end_date = _month_bounds(today.year, today.month)
            else:
                error = 'Please select both start and end dates for a custom range.'
                start_date, end_date = _month_bounds(today.year, today.month)
        except ValueError:
            error = 'Invalid custom date format.'
            start_date, end_date = _month_bounds(today.year, today.month)

    return DateRangeSelection(
        preset=preset,
        label=valid_presets[preset],
        start_date=start_date,
        end_date=end_date,
        prev_start=prev_start,
        prev_end=prev_end,
        error=error,
    )


def _filter_date(qs, field_name: str, start_date: date | None, end_date: date | None):
    if start_date and end_date:
        return qs.filter(**{f'{field_name}__gte': start_date, f'{field_name}__lte': end_date})
    return qs


def get_workspace_financial_summary(workspace, dr: DateRangeSelection, today: date = None) -> dict:
    """Compute authoritative workspace-wide KPIs, separating period totals from point-in-time balances."""
    today = today or timezone.localdate()

    qualifying_invoices = Invoice.objects.filter(workspace=workspace).exclude(status__in=EXCLUDED_INVOICE_STATUSES)
    period_invoices = _filter_date(qualifying_invoices, 'issue_date', dr.start_date, dr.end_date)

    qualifying_payments = Payment.objects.filter(workspace=workspace).exclude(invoice__status__in=[Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID])
    period_payments = _filter_date(qualifying_payments, 'payment_date', dr.start_date, dr.end_date)

    all_expenses = ResourceExpense.objects.filter(workspace=workspace)
    period_expenses = _filter_date(all_expenses, 'expense_date', dr.start_date, dr.end_date)

    total_invoiced = period_invoices.aggregate(total=Sum('grand_total'))['total'] or ZERO
    total_invoiced_count = period_invoices.count()

    total_collected = period_payments.aggregate(total=Sum('amount'))['total'] or ZERO
    total_collected_count = period_payments.count()

    total_expenses = period_expenses.aggregate(total=Sum('amount'))['total'] or ZERO

    # Point-in-time receivables as of today
    outstanding_qs = qualifying_invoices.filter(balance_due__gt=ZERO)
    outstanding_receivables = outstanding_qs.aggregate(total=Sum('balance_due'))['total'] or ZERO
    outstanding_count = outstanding_qs.count()

    overdue_qs = outstanding_qs.filter(due_date__lt=today)
    overdue_receivables = overdue_qs.aggregate(total=Sum('balance_due'))['total'] or ZERO
    overdue_count = overdue_qs.count()

    # Previous period comparison (when applicable)
    prev_invoiced = None
    prev_collected = None
    if dr.prev_start and dr.prev_end:
        prev_invoiced = (
            _filter_date(qualifying_invoices, 'issue_date', dr.prev_start, dr.prev_end)
            .aggregate(total=Sum('grand_total'))['total'] or ZERO
        )
        prev_collected = (
            _filter_date(qualifying_payments, 'payment_date', dr.prev_start, dr.prev_end)
            .aggregate(total=Sum('amount'))['total'] or ZERO
        )

    # Operational & unassigned counts
    unassigned_invoices_qs = qualifying_invoices.filter(project__isnull=True)
    unassigned_expenses_qs = all_expenses.filter(project__isnull=True)

    return {
        'total_invoiced': total_invoiced,
        'total_invoiced_count': total_invoiced_count,
        'prev_invoiced': prev_invoiced,
        'total_collected': total_collected,
        'total_collected_count': total_collected_count,
        'prev_collected': prev_collected,
        'outstanding_receivables': outstanding_receivables,
        'outstanding_count': outstanding_count,
        'overdue_receivables': overdue_receivables,
        'overdue_count': overdue_count,
        'total_expenses': total_expenses,
        'active_projects': Project.objects.filter(
            workspace=workspace,
            status__in=[Project.STATUS_PLANNED, Project.STATUS_IN_PROGRESS],
        ).count(),
        'active_clients': Client.objects.filter(workspace=workspace, is_archived=False).count(),
        'unassigned_invoice_count': unassigned_invoices_qs.count(),
        'unassigned_invoice_total': unassigned_invoices_qs.aggregate(total=Sum('grand_total'))['total'] or ZERO,
        'unassigned_expense_count': unassigned_expenses_qs.count(),
        'unassigned_expense_total': unassigned_expenses_qs.aggregate(total=Sum('amount'))['total'] or ZERO,
    }


def get_project_breakdown(workspace, dr: DateRangeSelection, search: str = '', status_filter: str = '', sort_by: str = 'invoiced', today: date = None) -> list:
    """
    Aggregate invoiced, collected, outstanding, and expenses per project in 4 grouped SQL queries (zero N+1).
    Includes an explicit 'Unassigned' row for records with project=None.
    """
    today = today or timezone.localdate()
    projects_qs = Project.objects.filter(workspace=workspace).select_related('client')
    if search:
        projects_qs = projects_qs.filter(
            Q(name__icontains=search) | Q(client__name__icontains=search) | Q(client__company_name__icontains=search)
        )
    if status_filter:
        projects_qs = projects_qs.filter(status=status_filter)

    qualifying_invoices = Invoice.objects.filter(workspace=workspace).exclude(status__in=EXCLUDED_INVOICE_STATUSES)
    period_invoices = _filter_date(qualifying_invoices, 'issue_date', dr.start_date, dr.end_date)

    qualifying_payments = Payment.objects.filter(workspace=workspace).exclude(invoice__status__in=[Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID])
    period_payments = _filter_date(qualifying_payments, 'payment_date', dr.start_date, dr.end_date)

    period_expenses = _filter_date(ResourceExpense.objects.filter(workspace=workspace), 'expense_date', dr.start_date, dr.end_date)

    inv_map = {
        row['project_id']: row['total'] or ZERO
        for row in period_invoices.values('project_id').annotate(total=Sum('grand_total'))
    }
    col_map = {
        row['invoice__project_id']: row['total'] or ZERO
        for row in period_payments.values('invoice__project_id').annotate(total=Sum('amount'))
    }
    out_map = {
        row['project_id']: row['total'] or ZERO
        for row in qualifying_invoices.filter(balance_due__gt=ZERO).values('project_id').annotate(total=Sum('balance_due'))
    }
    exp_map = {
        row['project_id']: row['total'] or ZERO
        for row in period_expenses.values('project_id').annotate(total=Sum('amount'))
    }

    rows = []
    for proj in projects_qs:
        invoiced = inv_map.get(proj.pk, ZERO)
        collected = col_map.get(proj.pk, ZERO)
        outstanding = out_map.get(proj.pk, ZERO)
        expenses = exp_map.get(proj.pk, ZERO)
        is_overdue_deadline = bool(
            proj.completion_date and proj.completion_date < today and proj.status in (Project.STATUS_PLANNED, Project.STATUS_IN_PROGRESS)
        )
        rows.append({
            'is_unassigned': False,
            'project': proj,
            'name': proj.name,
            'client_name': proj.client.display_name,
            'client_id': proj.client_id,
            'invoiced': invoiced,
            'collected': collected,
            'outstanding': outstanding,
            'expenses': expenses,
            'status_display': proj.get_status_display(),
            'status': proj.status,
            'deadline': proj.completion_date,
            'is_overdue_deadline': is_overdue_deadline,
        })

    reverse_sort = True
    key_map = {
        'invoiced': lambda r: r['invoiced'],
        'collected': lambda r: r['collected'],
        'outstanding': lambda r: r['outstanding'],
        'expenses': lambda r: r['expenses'],
        'name': lambda r: r['name'].lower(),
    }
    if sort_by == 'name':
        reverse_sort = False
    rows.sort(key=key_map.get(sort_by, key_map['invoiced']), reverse=reverse_sort)

    # Always append Unassigned row if any unassigned activity exists (unless searching for a specific project name)
    u_inv = inv_map.get(None, ZERO)
    u_col = col_map.get(None, ZERO)
    u_out = out_map.get(None, ZERO)
    u_exp = exp_map.get(None, ZERO)
    if not search and not status_filter and (u_inv > ZERO or u_col > ZERO or u_out > ZERO or u_exp > ZERO):
        rows.append({
            'is_unassigned': True,
            'project': None,
            'name': 'Unassigned',
            'client_name': 'Multiple / Standalone',
            'client_id': None,
            'invoiced': u_inv,
            'collected': u_col,
            'outstanding': u_out,
            'expenses': u_exp,
            'status_display': 'Unassigned',
            'status': 'unassigned',
            'deadline': None,
            'is_overdue_deadline': False,
        })

    return rows


def get_monthly_trend(workspace, months: int = 6, today: date = None) -> list:
    """Return monthly invoiced, collected, and expenses for the last N months with bar heights."""
    today = today or timezone.localdate()
    # Build ordered list of (year, month) for last N months
    ym_list = []
    y, m = today.year, today.month
    for _ in range(months):
        ym_list.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    ym_list.reverse()
    start_bound = date(ym_list[0][0], ym_list[0][1], 1)

    inv_by_month = {
        (r['m'].year, r['m'].month): r['total'] or ZERO
        for r in Invoice.objects.filter(workspace=workspace, issue_date__gte=start_bound)
        .exclude(status__in=EXCLUDED_INVOICE_STATUSES)
        .annotate(m=TruncMonth('issue_date'))
        .values('m')
        .annotate(total=Sum('grand_total'))
    }
    col_by_month = {
        (r['m'].year, r['m'].month): r['total'] or ZERO
        for r in Payment.objects.filter(workspace=workspace, payment_date__gte=start_bound)
        .exclude(invoice__status__in=[Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID])
        .annotate(m=TruncMonth('payment_date'))
        .values('m')
        .annotate(total=Sum('amount'))
    }
    exp_by_month = {
        (r['m'].year, r['m'].month): r['total'] or ZERO
        for r in ResourceExpense.objects.filter(workspace=workspace, expense_date__gte=start_bound)
        .annotate(m=TruncMonth('expense_date'))
        .values('m')
        .annotate(total=Sum('amount'))
    }

    trend = []
    max_val = Decimal('1.00')
    for yy, mm in ym_list:
        inv_v = inv_by_month.get((yy, mm), ZERO)
        col_v = col_by_month.get((yy, mm), ZERO)
        exp_v = exp_by_month.get((yy, mm), ZERO)
        max_val = max(max_val, inv_v, col_v, exp_v)
        trend.append({
            'month_date': date(yy, mm, 1),
            'invoiced': inv_v,
            'collected': col_v,
            'expenses': exp_v,
        })

    for row in trend:
        row['invoiced_pct'] = int((row['invoiced'] / max_val) * 100) if row['invoiced'] > ZERO else 0
        row['collected_pct'] = int((row['collected'] / max_val) * 100) if row['collected'] > ZERO else 0
        row['expenses_pct'] = int((row['expenses'] / max_val) * 100) if row['expenses'] > ZERO else 0

    return trend


def get_attention_items(workspace, today: date = None) -> list:
    """Build priority-sorted list of overdue invoices, due-soon invoices, deadlines, and unassigned records."""
    today = today or timezone.localdate()
    in_7_days = today + timedelta(days=7)
    items = []

    overdue_invoices = (
        Invoice.objects.filter(workspace=workspace, balance_due__gt=ZERO, due_date__lt=today)
        .exclude(status__in=EXCLUDED_INVOICE_STATUSES)
        .select_related('client', 'project')
        .order_by('due_date')[:5]
    )
    for inv in overdue_invoices:
        items.append({
            'priority': 1,
            'level': 'danger',
            'badge': 'Overdue Invoice',
            'title': f'{inv.invoice_number} · {inv.client.display_name}',
            'subtitle': f'Due {inv.due_date} · {inv.project.name if inv.project else "Unassigned project"}',
            'amount': inv.balance_due,
            'invoice': inv,
            'project': inv.project,
        })

    due_soon = (
        Invoice.objects.filter(workspace=workspace, balance_due__gt=ZERO, due_date__gte=today, due_date__lte=in_7_days)
        .exclude(status__in=EXCLUDED_INVOICE_STATUSES)
        .select_related('client', 'project')
        .order_by('due_date')[:5]
    )
    for inv in due_soon:
        items.append({
            'priority': 2,
            'level': 'warning',
            'badge': 'Due Within 7 Days',
            'title': f'{inv.invoice_number} · {inv.client.display_name}',
            'subtitle': f'Due {inv.due_date} · {inv.project.name if inv.project else "Unassigned project"}',
            'amount': inv.balance_due,
            'invoice': inv,
            'project': inv.project,
        })

    upcoming_deadlines = Project.objects.filter(
        workspace=workspace,
        status__in=[Project.STATUS_PLANNED, Project.STATUS_IN_PROGRESS],
        completion_date__lte=in_7_days,
    ).select_related('client').order_by('completion_date')[:5]
    for proj in upcoming_deadlines:
        is_past = proj.completion_date < today
        items.append({
            'priority': 2 if is_past else 3,
            'level': 'danger' if is_past else 'warning',
            'badge': 'Deadline Passed' if is_past else 'Upcoming Deadline',
            'title': f'{proj.name} · {proj.client.display_name}',
            'subtitle': f'Deadline {proj.completion_date}',
            'amount': None,
            'invoice': None,
            'project': proj,
        })

    unassigned_inv = (
        Invoice.objects.filter(workspace=workspace, project__isnull=True)
        .exclude(status__in=EXCLUDED_INVOICE_STATUSES)
        .select_related('client')[:3]
    )
    for inv in unassigned_inv:
        items.append({
            'priority': 4,
            'level': 'neutral',
            'badge': 'Unassigned Invoice',
            'title': f'{inv.invoice_number} · {inv.client.display_name}',
            'subtitle': f'Issued {inv.issue_date} · Assign to a project',
            'amount': inv.grand_total,
            'invoice': inv,
            'project': None,
        })

    items.sort(key=lambda x: x['priority'])
    return items[:10]


def get_project_dashboard_data(project: Project, dr: DateRangeSelection, today: date = None) -> dict:
    """Compute lifetime and period-filtered financials + tabbed data for a dedicated project dashboard."""
    today = today or timezone.localdate()
    ws = project.workspace

    all_invoices = Invoice.objects.filter(workspace=ws, project=project).select_related('client')
    qualifying_invoices = all_invoices.exclude(status__in=EXCLUDED_INVOICE_STATUSES)
    period_invoices = _filter_date(qualifying_invoices, 'issue_date', dr.start_date, dr.end_date)

    all_payments = Payment.objects.filter(workspace=ws, invoice__project=project).exclude(
        invoice__status__in=[Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID]
    ).select_related('invoice', 'uploaded_by')
    period_payments = _filter_date(all_payments, 'payment_date', dr.start_date, dr.end_date)

    all_expenses = ResourceExpense.objects.filter(workspace=ws, project=project)
    period_expenses = _filter_date(all_expenses, 'expense_date', dr.start_date, dr.end_date)

    all_quotations = Quotation.objects.filter(workspace=ws, project=project).select_related('client')

    lifetime_invoiced = qualifying_invoices.aggregate(total=Sum('grand_total'))['total'] or ZERO
    lifetime_collected = all_payments.aggregate(total=Sum('amount'))['total'] or ZERO
    lifetime_outstanding = qualifying_invoices.filter(balance_due__gt=ZERO).aggregate(total=Sum('balance_due'))['total'] or ZERO
    lifetime_overdue = qualifying_invoices.filter(balance_due__gt=ZERO, due_date__lt=today).aggregate(total=Sum('balance_due'))['total'] or ZERO
    lifetime_expenses = all_expenses.aggregate(total=Sum('amount'))['total'] or ZERO

    period_invoiced = period_invoices.aggregate(total=Sum('grand_total'))['total'] or ZERO
    period_collected = period_payments.aggregate(total=Sum('amount'))['total'] or ZERO
    period_expenses_total = period_expenses.aggregate(total=Sum('amount'))['total'] or ZERO

    contract_value = project.quoted_price or ZERO
    remaining_uninvoiced = max(ZERO, contract_value - lifetime_invoiced) if contract_value > ZERO else ZERO
    cash_contribution = lifetime_collected - lifetime_expenses
    invoiced_contribution = lifetime_invoiced - lifetime_expenses

    # Chronological project timeline from ActivityLog
    inv_ids = [str(pk) for pk in all_invoices.values_list('id', flat=True)]
    pmt_ids = [str(pk) for pk in all_payments.values_list('id', flat=True)]
    exp_ids = [str(pk) for pk in all_expenses.values_list('id', flat=True)]
    qtn_ids = [str(pk) for pk in all_quotations.values_list('id', flat=True)]

    timeline = ActivityLog.objects.filter(workspace=ws).filter(
        Q(entity_type='Project', entity_id=str(project.pk))
        | Q(entity_type='Invoice', entity_id__in=inv_ids)
        | Q(entity_type='Payment', entity_id__in=pmt_ids)
        | Q(entity_type='ResourceExpense', entity_id__in=exp_ids)
        | Q(entity_type='Quotation', entity_id__in=qtn_ids)
    ).select_related('user')[:40]

    # Services billed on this project
    billed_services = (
        all_invoices.filter(items__service__isnull=False)
        .values('items__service__id', 'items__service__name', 'items__service__category')
        .distinct()
    )

    return {
        'lifetime': {
            'contract_value': contract_value,
            'invoiced': lifetime_invoiced,
            'collected': lifetime_collected,
            'outstanding': lifetime_outstanding,
            'overdue': lifetime_overdue,
            'expenses': lifetime_expenses,
            'remaining_uninvoiced': remaining_uninvoiced,
            'cash_contribution': cash_contribution,
            'invoiced_contribution': invoiced_contribution,
        },
        'period': {
            'invoiced': period_invoiced,
            'collected': period_collected,
            'expenses': period_expenses_total,
        },
        'invoices': all_invoices,
        'quotations': all_quotations,
        'payments': all_payments,
        'expenses': all_expenses,
        'billed_services': list(billed_services),
        'timeline': timeline,
    }

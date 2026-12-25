from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from core.models import ActivityLog
from dashboard.reporting import (
    DATE_PRESETS,
    get_attention_items,
    get_monthly_trend,
    get_project_breakdown,
    get_workspace_financial_summary,
    resolve_date_range,
)
from expenses.models import ResourceExpense
from invoicing.models import Invoice
from payments.models import Payment
from projects.models import Project
from workspaces.permissions import has_workspace_permission, workspace_permission_required


@login_required
@workspace_permission_required('reports.view')
def index(request):
    ws = request.workspace
    preset = request.GET.get('period', 'this_month').strip()
    start_str = request.GET.get('start', '').strip()
    end_str = request.GET.get('end', '').strip()
    dr = resolve_date_range(preset=preset, start_str=start_str, end_str=end_str)

    search = request.GET.get('p_q', '').strip()
    status_filter = request.GET.get('p_status', '').strip()
    sort_by = request.GET.get('p_sort', 'invoiced').strip()

    summary = get_workspace_financial_summary(ws, dr)
    project_rows = get_project_breakdown(ws, dr, search=search, status_filter=status_filter, sort_by=sort_by)
    monthly_trend = get_monthly_trend(ws, months=6)
    attention_items = get_attention_items(ws)

    recent_invoices = Invoice.objects.filter(workspace=ws).select_related('client', 'project')[:8]
    recent_payments = Payment.objects.filter(workspace=ws).select_related('invoice', 'invoice__client', 'invoice__project')[:8]
    recent_expenses = ResourceExpense.objects.filter(workspace=ws).select_related('project', 'project__client')[:8]
    recent_projects = Project.objects.filter(workspace=ws).select_related('client')[:8]
    audit_logs = (
        ActivityLog.objects.filter(workspace=ws).select_related('user')[:10]
        if has_workspace_permission(request, 'audit.view')
        else []
    )

    return render(
        request,
        'dashboard/index.html',
        {
            'dr': dr,
            'date_presets': DATE_PRESETS,
            'summary': summary,
            'project_rows': project_rows,
            'monthly_trend': monthly_trend,
            'attention_items': attention_items,
            'p_search': search,
            'p_status': status_filter,
            'p_sort': sort_by,
            'project_status_choices': Project.STATUS_CHOICES,
            'recent_invoices': recent_invoices,
            'recent_payments': recent_payments,
            'recent_expenses': recent_expenses,
            'recent_projects': recent_projects,
            'audit_logs': audit_logs,
            # Backward-compatible keys for any template/test references
            'total_invoiced': summary['total_invoiced'],
            'total_collected': summary['total_collected'],
            'outstanding_payments': summary['outstanding_receivables'],
            'overdue_count': summary['overdue_count'],
            'overdue_amount': summary['overdue_receivables'],
            'total_clients': summary['active_clients'],
            'active_projects': summary['active_projects'],
            'total_expenses': summary['total_expenses'],
        },
    )

from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.shortcuts import render
from django.utils import timezone
from clients.models import Client
from expenses.models import ResourceExpense
from invoicing.models import Invoice
from payments.models import Payment
from projects.models import Project
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('reports.view')
def index(request):
    ws = request.workspace
    today = timezone.localdate()
    active_invoices = Invoice.objects.filter(workspace=ws).exclude(
        status__in=[Invoice.STATUS_DRAFT, Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID]
    )

    total_invoiced = active_invoices.aggregate(total=Sum('grand_total'))['total'] or Decimal('0.00')
    total_collected = Payment.objects.filter(workspace=ws).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    outstanding_payments = active_invoices.aggregate(total=Sum('balance_due'))['total'] or Decimal('0.00')

    overdue_qs = active_invoices.filter(due_date__lt=today, balance_due__gt=Decimal('0.00'))
    overdue_count = overdue_qs.count()
    overdue_amount = overdue_qs.aggregate(total=Sum('balance_due'))['total'] or Decimal('0.00')

    total_clients = Client.objects.filter(workspace=ws, is_archived=False).count()
    active_projects = Project.objects.filter(
        workspace=ws,
        status__in=[Project.STATUS_PLANNED, Project.STATUS_IN_PROGRESS],
    ).count()
    total_expenses = ResourceExpense.objects.filter(workspace=ws).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')

    recent_invoices = Invoice.objects.filter(workspace=ws).select_related('client')[:5]
    recent_payments = Payment.objects.filter(workspace=ws).select_related('invoice', 'invoice__client')[:5]

    monthly_revenue = (
        Payment.objects.filter(workspace=ws)
        .annotate(month=TruncMonth('payment_date'))
        .values('month')
        .annotate(total=Sum('amount'))
        .order_by('-month')[:6]
    )

    return render(
        request,
        'dashboard/index.html',
        {
            'total_invoiced': total_invoiced,
            'total_collected': total_collected,
            'outstanding_payments': outstanding_payments,
            'overdue_count': overdue_count,
            'overdue_amount': overdue_amount,
            'total_clients': total_clients,
            'active_projects': active_projects,
            'total_expenses': total_expenses,
            'recent_invoices': recent_invoices,
            'recent_payments': recent_payments,
            'monthly_revenue': list(reversed(list(monthly_revenue))),
        },
    )

from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.models import ActivityLog
from expenses.forms import ResourceExpenseForm
from expenses.models import ResourceExpense
from projects.models import Project
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('expenses.view')
def expense_list(request):
    ws = request.workspace
    category_filter = request.GET.get('category', '').strip()
    project_filter = request.GET.get('project', '').strip()
    expenses = ResourceExpense.objects.filter(workspace=ws).select_related('project', 'project__client')
    if category_filter:
        expenses = expenses.filter(category=category_filter)
    if project_filter == 'unassigned':
        expenses = expenses.filter(project__isnull=True)
    elif project_filter.isdigit():
        expenses = expenses.filter(project_id=int(project_filter))

    total_expenses = expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    billable_total = expenses.filter(is_billable=True).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    non_billable_total = total_expenses - billable_total
    projects_profitability = Project.objects.filter(workspace=ws).select_related('client')[:10]

    return render(
        request,
        'expenses/expense_list.html',
        {
            'expenses': expenses,
            'category_filter': category_filter,
            'project_filter': project_filter,
            'projects': Project.objects.filter(workspace=ws).order_by('name'),
            'category_choices': ResourceExpense.CATEGORY_CHOICES,
            'total_expenses': total_expenses,
            'billable_total': billable_total,
            'non_billable_total': non_billable_total,
            'projects_profitability': projects_profitability,
        },
    )


@login_required
@workspace_permission_required('expenses.manage')
@require_POST
def expense_assign_project(request, pk):
    ws = request.workspace
    exp = get_object_or_404(ResourceExpense, pk=pk, workspace=ws)
    proj_id = request.POST.get('project_id', '').strip()
    if proj_id:
        exp.project = get_object_or_404(Project, pk=proj_id, workspace=ws)
    else:
        exp.project = None
    exp.save(update_fields=['project', 'updated_at'])
    ActivityLog.log(
        request.user,
        'assigned_project',
        'ResourceExpense',
        exp.pk,
        f'Assigned expense "{exp.title}" to project {exp.project.name if exp.project else "Unassigned"}.',
        workspace=ws,
    )
    messages.success(request, f'Updated project for "{exp.title}".')
    return redirect(request.META.get('HTTP_REFERER') or 'expenses:list')


@login_required
@workspace_permission_required('expenses.manage')
def expense_create(request):
    ws = request.workspace
    initial = {'expense_date': timezone.localdate()}
    if request.GET.get('project'):
        initial['project'] = request.GET.get('project')

    if request.method == 'POST':
        form = ResourceExpenseForm(request.POST, workspace=ws)
        if form.is_valid():
            exp = form.save(commit=False)
            exp.workspace = ws
            exp.save()
            ActivityLog.log(request.user, 'created', 'ResourceExpense', exp.pk, f'Logged expense "{exp.title}" ({exp.amount}).', workspace=ws)
            messages.success(request, f'Expense "{exp.title}" recorded.')
            return redirect('expenses:list')
    else:
        form = ResourceExpenseForm(initial=initial, workspace=ws)
    return render(request, 'expenses/expense_form.html', {'form': form, 'is_edit': False})


@login_required
@workspace_permission_required('expenses.manage')
def expense_edit(request, pk):
    ws = request.workspace
    exp = get_object_or_404(ResourceExpense, pk=pk, workspace=ws)
    if request.method == 'POST':
        form = ResourceExpenseForm(request.POST, instance=exp, workspace=ws)
        if form.is_valid():
            exp = form.save()
            ActivityLog.log(request.user, 'updated', 'ResourceExpense', exp.pk, f'Updated expense "{exp.title}".', workspace=ws)
            messages.success(request, f'Expense "{exp.title}" updated.')
            return redirect('expenses:list')
    else:
        form = ResourceExpenseForm(instance=exp, workspace=ws)
    return render(request, 'expenses/expense_form.html', {'form': form, 'expense': exp, 'is_edit': True})


@login_required
@workspace_permission_required('expenses.manage')
@require_POST
def expense_delete(request, pk):
    ws = request.workspace
    exp = get_object_or_404(ResourceExpense, pk=pk, workspace=ws)
    title = exp.title
    exp.delete()
    ActivityLog.log(request.user, 'deleted', 'ResourceExpense', pk, f'Deleted expense "{title}".', workspace=ws)
    messages.success(request, f'Expense "{title}" deleted.')
    return redirect('expenses:list')

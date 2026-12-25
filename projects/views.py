from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import ActivityLog
from dashboard.reporting import DATE_PRESETS, get_project_dashboard_data, resolve_date_range
from projects.forms import ProjectForm
from projects.models import Project
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('projects.view')
def project_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    projects = Project.objects.filter(workspace=request.workspace).select_related('client')
    if query:
        projects = projects.filter(
            Q(name__icontains=query) | Q(client__name__icontains=query) | Q(client__company_name__icontains=query)
        )
    if status_filter:
        projects = projects.filter(status=status_filter)

    return render(
        request,
        'projects/project_list.html',
        {
            'projects': projects,
            'query': query,
            'status_filter': status_filter,
            'status_choices': Project.STATUS_CHOICES,
        },
    )


@login_required
@workspace_permission_required('projects.manage')
def project_create(request):
    initial = {}
    client_id = request.GET.get('client')
    if client_id:
        initial['client'] = client_id

    if request.method == 'POST':
        form = ProjectForm(request.POST, workspace=request.workspace)
        if form.is_valid():
            project = form.save(commit=False)
            project.workspace = request.workspace
            project.save()
            ActivityLog.log(
                request.user,
                action='created',
                entity_type='Project',
                entity_id=project.pk,
                description=f'Created project "{project.name}" for {project.client.display_name}.',
                workspace=request.workspace,
            )
            messages.success(request, f'Project "{project.name}" created.')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm(initial=initial, workspace=request.workspace)

    return render(request, 'projects/project_form.html', {'form': form, 'is_edit': False})


@login_required
@workspace_permission_required('projects.manage')
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk, workspace=request.workspace)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project, workspace=request.workspace)
        if form.is_valid():
            project = form.save()
            ActivityLog.log(
                request.user,
                action='updated',
                entity_type='Project',
                entity_id=project.pk,
                description=f'Updated project "{project.name}".',
                workspace=request.workspace,
            )
            messages.success(request, f'Project "{project.name}" updated.')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm(instance=project, workspace=request.workspace)

    return render(request, 'projects/project_form.html', {'form': form, 'project': project, 'is_edit': True})


@login_required
@workspace_permission_required('projects.view')
def project_detail(request, pk):
    project = get_object_or_404(Project.objects.select_related('client'), pk=pk, workspace=request.workspace)
    preset = request.GET.get('period', 'all_time').strip()
    start_str = request.GET.get('start', '').strip()
    end_str = request.GET.get('end', '').strip()
    active_tab = request.GET.get('tab', 'overview').strip()
    dr = resolve_date_range(preset=preset, start_str=start_str, end_str=end_str)
    data = get_project_dashboard_data(project, dr)

    return render(
        request,
        'projects/project_detail.html',
        {
            'project': project,
            'dr': dr,
            'date_presets': DATE_PRESETS,
            'active_tab': active_tab,
            'lifetime': data['lifetime'],
            'period_totals': data['period'],
            'invoices': data['invoices'],
            'quotations': data['quotations'],
            'payments': data['payments'],
            'expenses': data['expenses'],
            'billed_services': data['billed_services'],
            'timeline': data['timeline'],
        },
    )


@login_required
@workspace_permission_required('projects.manage')
@require_POST
def project_update_deadline(request, pk):
    project = get_object_or_404(Project, pk=pk, workspace=request.workspace)
    new_deadline = request.POST.get('completion_date', '').strip()
    if new_deadline:
        from datetime import date
        try:
            parsed = date.fromisoformat(new_deadline)
            if project.start_date and parsed < project.start_date:
                messages.error(request, 'Deadline cannot be before project start date.')
            else:
                project.completion_date = parsed
                project.save(update_fields=['completion_date', 'updated_at'])
                ActivityLog.log(
                    request.user,
                    'deadline_updated',
                    'Project',
                    project.pk,
                    f'Updated deadline for "{project.name}" to {parsed}.',
                    workspace=request.workspace,
                )
                messages.success(request, f'Project deadline updated to {parsed}.')
        except ValueError:
            messages.error(request, 'Invalid date format.')
    return redirect('projects:detail', pk=project.pk)


@login_required
@workspace_permission_required('projects.manage')
@require_POST
def project_delete(request, pk):
    project = get_object_or_404(Project, pk=pk, workspace=request.workspace)
    if project.invoices.exists() or project.quotations.exists():
        messages.error(request, 'Cannot delete a project that has linked invoices or quotations.')
        return redirect('projects:detail', pk=project.pk)
    name = project.name
    project.delete()
    ActivityLog.log(request.user, 'deleted', 'Project', pk, f'Deleted project "{name}".', workspace=request.workspace)
    messages.success(request, f'Project "{name}" deleted.')
    return redirect('projects:list')

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from core.models import ActivityLog
from projects.forms import ProjectForm
from projects.models import Project


@login_required
def project_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    projects = Project.objects.select_related('client').all()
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
def project_create(request):
    initial = {}
    client_id = request.GET.get('client')
    if client_id:
        initial['client'] = client_id

    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save()
            ActivityLog.log(
                request.user,
                action='created',
                entity_type='Project',
                entity_id=project.pk,
                description=f'Created project "{project.name}" for {project.client.display_name}.',
            )
            messages.success(request, f'Project "{project.name}" created.')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm(initial=initial)

    return render(request, 'projects/project_form.html', {'form': form, 'is_edit': False})


@login_required
def project_edit(request, pk):
    project = get_object_or_404(Project, pk=pk)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            project = form.save()
            ActivityLog.log(
                request.user,
                action='updated',
                entity_type='Project',
                entity_id=project.pk,
                description=f'Updated project "{project.name}".',
            )
            messages.success(request, f'Project "{project.name}" updated.')
            return redirect('projects:detail', pk=project.pk)
    else:
        form = ProjectForm(instance=project)

    return render(request, 'projects/project_form.html', {'form': form, 'project': project, 'is_edit': True})


@login_required
def project_detail(request, pk):
    project = get_object_or_404(Project.objects.select_related('client'), pk=pk)
    invoices = project.invoices.all() if hasattr(project, 'invoices') else []
    expenses = project.expenses.all() if hasattr(project, 'expenses') else []
    return render(
        request,
        'projects/project_detail.html',
        {
            'project': project,
            'invoices': invoices,
            'expenses': expenses,
        },
    )

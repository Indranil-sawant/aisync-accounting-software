from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from clients.forms import ClientForm
from clients.models import Client
from core.models import ActivityLog
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('clients.view')
def client_list(request):
    query = request.GET.get('q', '').strip()
    show_archived = request.GET.get('archived') == '1'

    clients = Client.objects.filter(workspace=request.workspace, is_archived=show_archived)
    if query:
        clients = clients.filter(
            Q(name__icontains=query)
            | Q(company_name__icontains=query)
            | Q(email__icontains=query)
            | Q(phone__icontains=query)
            | Q(gstin__icontains=query)
        )

    return render(
        request,
        'clients/client_list.html',
        {
            'clients': clients,
            'query': query,
            'show_archived': show_archived,
        },
    )


@login_required
@workspace_permission_required('clients.manage')
def client_create(request):
    if request.method == 'POST':
        form = ClientForm(request.POST)
        if form.is_valid():
            client = form.save(commit=False)
            client.workspace = request.workspace
            client.save()
            ActivityLog.log(
                request.user,
                action='created',
                entity_type='Client',
                entity_id=client.pk,
                description=f'Created client "{client.display_name}".',
                workspace=request.workspace,
            )
            messages.success(request, f'Client "{client.display_name}" created.')
            return redirect('clients:detail', pk=client.pk)
    else:
        form = ClientForm()

    return render(request, 'clients/client_form.html', {'form': form, 'is_edit': False})


@login_required
@workspace_permission_required('clients.manage')
def client_edit(request, pk):
    client = get_object_or_404(Client, pk=pk, workspace=request.workspace)
    if request.method == 'POST':
        form = ClientForm(request.POST, instance=client)
        if form.is_valid():
            client = form.save()
            ActivityLog.log(
                request.user,
                action='updated',
                entity_type='Client',
                entity_id=client.pk,
                description=f'Updated client "{client.display_name}".',
                workspace=request.workspace,
            )
            messages.success(request, f'Client "{client.display_name}" updated.')
            return redirect('clients:detail', pk=client.pk)
    else:
        form = ClientForm(instance=client)

    return render(request, 'clients/client_form.html', {'form': form, 'client': client, 'is_edit': True})


@login_required
@workspace_permission_required('clients.view')
def client_detail(request, pk):
    client = get_object_or_404(Client, pk=pk, workspace=request.workspace)
    projects = client.projects.filter(workspace=request.workspace) if hasattr(client, 'projects') else []
    invoices = client.invoices.filter(workspace=request.workspace) if hasattr(client, 'invoices') else []
    quotations = client.quotations.filter(workspace=request.workspace) if hasattr(client, 'quotations') else []

    return render(
        request,
        'clients/client_detail.html',
        {
            'client': client,
            'projects': projects,
            'invoices': invoices,
            'quotations': quotations,
        },
    )


@login_required
@workspace_permission_required('clients.manage')
@require_POST
def client_toggle_archive(request, pk):
    client = get_object_or_404(Client, pk=pk, workspace=request.workspace)
    client.is_archived = not client.is_archived
    client.save(update_fields=['is_archived', 'updated_at'])
    action = 'archived' if client.is_archived else 'restored'
    ActivityLog.log(
        request.user,
        action=action,
        entity_type='Client',
        entity_id=client.pk,
        description=f'{action.capitalize()} client "{client.display_name}".',
        workspace=request.workspace,
    )
    messages.success(request, f'Client "{client.display_name}" {action}.')
    return redirect('clients:list')


@login_required
@workspace_permission_required('clients.manage')
@require_POST
def client_delete(request, pk):
    from django.db.models import ProtectedError
    client = get_object_or_404(Client, pk=pk, workspace=request.workspace)
    name = client.display_name
    try:
        client.delete()
        ActivityLog.log(request.user, 'deleted', 'Client', pk, f'Deleted client "{name}".', workspace=request.workspace)
        messages.success(request, f'Client "{name}" deleted.')
        return redirect('clients:list')
    except ProtectedError:
        messages.error(request, f'Cannot delete "{name}" because it has linked projects, invoices, or quotations. Archive it instead.')
        return redirect('clients:detail', pk=client.pk)

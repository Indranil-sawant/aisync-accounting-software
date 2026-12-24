from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from clients.forms import ClientForm
from clients.models import Client
from core.models import ActivityLog


@login_required
def client_list(request):
    query = request.GET.get('q', '').strip()
    show_archived = request.GET.get('archived') == '1'

    clients = Client.objects.filter(is_archived=show_archived)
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
def client_create(request):
    if request.method == 'POST':
        form = ClientForm(request.POST)
        if form.is_valid():
            client = form.save()
            ActivityLog.log(
                request.user,
                action='created',
                entity_type='Client',
                entity_id=client.pk,
                description=f'Created client "{client.display_name}".',
            )
            messages.success(request, f'Client "{client.display_name}" created.')
            return redirect('clients:detail', pk=client.pk)
    else:
        form = ClientForm()

    return render(request, 'clients/client_form.html', {'form': form, 'is_edit': False})


@login_required
def client_edit(request, pk):
    client = get_object_or_404(Client, pk=pk)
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
            )
            messages.success(request, f'Client "{client.display_name}" updated.')
            return redirect('clients:detail', pk=client.pk)
    else:
        form = ClientForm(instance=client)

    return render(request, 'clients/client_form.html', {'form': form, 'client': client, 'is_edit': True})


@login_required
def client_detail(request, pk):
    client = get_object_or_404(Client, pk=pk)
    projects = client.projects.all() if hasattr(client, 'projects') else []
    invoices = client.invoices.all() if hasattr(client, 'invoices') else []
    quotations = client.quotations.all() if hasattr(client, 'quotations') else []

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
@require_POST
def client_toggle_archive(request, pk):
    client = get_object_or_404(Client, pk=pk)
    client.is_archived = not client.is_archived
    client.save(update_fields=['is_archived', 'updated_at'])
    action = 'archived' if client.is_archived else 'restored'
    ActivityLog.log(
        request.user,
        action=action,
        entity_type='Client',
        entity_id=client.pk,
        description=f'{action.capitalize()} client "{client.display_name}".',
    )
    messages.success(request, f'Client "{client.display_name}" {action}.')
    return redirect('clients:list')

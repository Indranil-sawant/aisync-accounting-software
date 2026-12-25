from decimal import Decimal
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from core.models import ActivityLog
from services.forms import ServiceItemForm
from services.models import ServiceItem
from workspaces.permissions import workspace_permission_required

DEFAULT_SERVICES = [
    ('Website Development', 'website_dev', 'Custom responsive website design and development.', 'fixed', Decimal('25000.00'), 'Project'),
    ('Website Redesign', 'website_redesign', 'UI/UX modernization, performance optimization, and mobile responsiveness.', 'fixed', Decimal('18000.00'), 'Project'),
    ('E-commerce Development', 'ecommerce', 'Online store setup with catalog, cart, checkout, and payment gateway integration.', 'fixed', Decimal('45000.00'), 'Project'),
    ('SEO Services', 'seo', 'Technical SEO audit, on-page optimization, and search ranking improvements.', 'fixed', Decimal('12000.00'), 'Month'),
    ('Web Application Development', 'web_app', 'Full-stack custom web application engineering and database architecture.', 'fixed', Decimal('60000.00'), 'Project'),
    ('API Development', 'api_dev', 'RESTful / GraphQL API design, authentication, and third-party integrations.', 'hourly', Decimal('1500.00'), 'Hour'),
    ('Business Automation', 'automation', 'Workflow automation, scripts, and internal business process integrations.', 'fixed', Decimal('20000.00'), 'Project'),
    ('Graphic Design', 'graphic_design', 'Brand assets, UI graphics, social creatives, and marketing collateral.', 'fixed', Decimal('5000.00'), 'Deliverable'),
    ('Maintenance & Technical Support', 'maintenance', 'Ongoing monitoring, security updates, bug fixes, and server maintenance.', 'fixed', Decimal('8000.00'), 'Month'),
]


@login_required
@workspace_permission_required('services.view')
def service_list(request):
    services = ServiceItem.objects.filter(workspace=request.workspace)
    return render(request, 'services/service_list.html', {'services': services})


@login_required
@workspace_permission_required('services.manage')
def service_create(request):
    if request.method == 'POST':
        form = ServiceItemForm(request.POST)
        if form.is_valid():
            service = form.save(commit=False)
            service.workspace = request.workspace
            service.save()
            ActivityLog.log(request.user, 'created', 'ServiceItem', service.pk, f'Created service "{service.name}".', workspace=request.workspace)
            messages.success(request, f'Service "{service.name}" created.')
            return redirect('services:list')
    else:
        form = ServiceItemForm()
    return render(request, 'services/service_form.html', {'form': form, 'is_edit': False})


@login_required
@workspace_permission_required('services.manage')
def service_edit(request, pk):
    service = get_object_or_404(ServiceItem, pk=pk, workspace=request.workspace)
    if request.method == 'POST':
        form = ServiceItemForm(request.POST, instance=service)
        if form.is_valid():
            service = form.save()
            ActivityLog.log(request.user, 'updated', 'ServiceItem', service.pk, f'Updated service "{service.name}".', workspace=request.workspace)
            messages.success(request, f'Service "{service.name}" updated.')
            return redirect('services:list')
    else:
        form = ServiceItemForm(instance=service)
    return render(request, 'services/service_form.html', {'form': form, 'service': service, 'is_edit': True})


@login_required
@workspace_permission_required('services.manage')
@require_POST
def seed_services(request):
    created_count = 0
    for name, cat, desc, pricing, price, unit in DEFAULT_SERVICES:
        _, created = ServiceItem.objects.get_or_create(
            workspace=request.workspace,
            name=name,
            defaults={
                'category': cat,
                'description': desc,
                'pricing_model': pricing,
                'default_price': price,
                'default_unit': unit,
                'default_gst_rate': Decimal('18.00'),
                'sac_code': '998314',
            },
        )
        if created:
            created_count += 1
    messages.success(request, f'Added {created_count} default services to your workspace catalogue.')
    return redirect('services:list')


@login_required
@workspace_permission_required('services.manage')
@require_POST
def service_delete(request, pk):
    service = get_object_or_404(ServiceItem, pk=pk, workspace=request.workspace)
    name = service.name
    service.delete()
    ActivityLog.log(request.user, 'deleted', 'ServiceItem', pk, f'Deleted service "{name}".', workspace=request.workspace)
    messages.success(request, f'Service "{name}" deleted.')
    return redirect('services:list')

import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from clients.models import Client
from core.models import ActivityLog, BusinessProfile
from core.storage import StorageServiceError, storage_service
from core.validators import validate_image_upload
from invoicing.forms import InvoiceForm
from invoicing.models import Invoice, InvoiceItem, InvoiceSequence
from payments.models import Payment
from projects.models import Project
from services.models import ServiceItem
from workspaces.permissions import workspace_permission_required


def _parse_decimal(val, default='0.00'):
    try:
        if val is None or str(val).strip() == '':
            return Decimal(default)
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return Decimal(default)


def _extract_items_from_post(post_data, workspace=None):
    """Parse dynamic line item arrays from Smart Invoice Builder POST payload."""
    descriptions = post_data.getlist('item_description')
    services = post_data.getlist('item_service')
    sac_codes = post_data.getlist('item_sac_code')
    billing_modes = post_data.getlist('item_billing_mode')
    quantities = post_data.getlist('item_quantity')
    units = post_data.getlist('item_unit')
    unit_prices = post_data.getlist('item_unit_price')
    hours_list = post_data.getlist('item_hours')
    hourly_rates = post_data.getlist('item_hourly_rate')
    resource_charges = post_data.getlist('item_resource_charges')
    discounts = post_data.getlist('item_discount_amount')
    gst_rates = post_data.getlist('item_gst_rate')

    valid_service_ids = set()
    if workspace is not None:
        valid_service_ids = set(ServiceItem.objects.filter(workspace=workspace).values_list('id', flat=True))

    items = []
    for idx, desc in enumerate(descriptions):
        desc_clean = (desc or '').strip()
        if not desc_clean:
            continue
        svc_id = services[idx] if idx < len(services) else ''
        parsed_svc_id = int(svc_id) if str(svc_id).isdigit() else None
        if workspace is not None and parsed_svc_id not in valid_service_ids:
            parsed_svc_id = None
        items.append({
            'service_id': parsed_svc_id,
            'description': desc_clean,
            'sac_code': (sac_codes[idx] if idx < len(sac_codes) else '').strip(),
            'billing_mode': billing_modes[idx] if idx < len(billing_modes) and billing_modes[idx] in ('fixed', 'hourly') else 'fixed',
            'quantity': max(_parse_decimal(quantities[idx] if idx < len(quantities) else '1', '1'), Decimal('0')),
            'unit': (units[idx] if idx < len(units) else 'Unit').strip() or 'Unit',
            'unit_price': max(_parse_decimal(unit_prices[idx] if idx < len(unit_prices) else '0'), Decimal('0')),
            'hours': max(_parse_decimal(hours_list[idx] if idx < len(hours_list) else '0'), Decimal('0')),
            'hourly_rate': max(_parse_decimal(hourly_rates[idx] if idx < len(hourly_rates) else '0'), Decimal('0')),
            'resource_charges': max(_parse_decimal(resource_charges[idx] if idx < len(resource_charges) else '0'), Decimal('0')),
            'discount_amount': max(_parse_decimal(discounts[idx] if idx < len(discounts) else '0'), Decimal('0')),
            'gst_rate': max(_parse_decimal(gst_rates[idx] if idx < len(gst_rates) else '0'), Decimal('0')),
            'sort_order': idx,
        })
    return items


def _builder_context(form, workspace, invoice=None, items=None):
    profile = BusinessProfile.get_for_workspace(workspace)
    services = ServiceItem.objects.filter(workspace=workspace, is_active=True)
    services_json = json.dumps([
        {
            'id': s.pk,
            'name': s.name,
            'description': s.description or s.name,
            'pricing_model': s.pricing_model,
            'default_price': str(s.default_price),
            'default_unit': s.default_unit,
            'default_gst_rate': str(s.default_gst_rate),
            'sac_code': s.sac_code,
        }
        for s in services
    ])
    clients_state_json = json.dumps({
        str(c.pk): c.state_code for c in Client.objects.filter(workspace=workspace, is_archived=False)
    })
    projects_json = json.dumps([
        {'id': p.pk, 'name': p.name, 'client_id': p.client_id}
        for p in Project.objects.filter(workspace=workspace).order_by('name')
    ])
    return {
        'form': form,
        'invoice': invoice,
        'items': items or [],
        'services': services,
        'services_json': services_json,
        'clients_state_json': clients_state_json,
        'projects_json': projects_json,
        'payment_methods': Payment.METHOD_CHOICES,
        'today_str': timezone.localdate().isoformat(),
        'business_state_code': profile.state_code,
        'default_gst_rate': str(profile.default_gst_rate),
        'is_edit': invoice is not None,
    }


@login_required
@workspace_permission_required('invoices.view')
def invoice_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    project_filter = request.GET.get('project', '').strip()
    invoices = Invoice.objects.filter(workspace=request.workspace).select_related('client', 'project')
    if query:
        invoices = invoices.filter(
            Q(invoice_number__icontains=query)
            | Q(client__name__icontains=query)
            | Q(client__company_name__icontains=query)
        )
    if status_filter:
        invoices = invoices.filter(status=status_filter)
    if project_filter == 'unassigned':
        invoices = invoices.filter(project__isnull=True)
    elif project_filter.isdigit():
        invoices = invoices.filter(project_id=int(project_filter))

    return render(
        request,
        'invoicing/invoice_list.html',
        {
            'invoices': invoices,
            'query': query,
            'status_filter': status_filter,
            'project_filter': project_filter,
            'projects': Project.objects.filter(workspace=request.workspace).order_by('name'),
            'status_choices': Invoice.STATUS_CHOICES,
        },
    )


@login_required
@workspace_permission_required('invoices.edit')
@require_POST
def invoice_assign_project(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk, workspace=request.workspace)
    proj_id = request.POST.get('project_id', '').strip()
    if proj_id:
        proj = get_object_or_404(Project, pk=proj_id, workspace=request.workspace)
        invoice.project = proj
    else:
        invoice.project = None
    invoice.save(update_fields=['project', 'updated_at'])
    ActivityLog.log(
        request.user,
        'assigned_project',
        'Invoice',
        invoice.pk,
        f'Assigned invoice {invoice.invoice_number} to project {invoice.project.name if invoice.project else "Unassigned"}.',
        workspace=request.workspace,
    )
    messages.success(request, f'Updated project for {invoice.invoice_number}.')
    return redirect(request.META.get('HTTP_REFERER') or 'invoicing:detail', pk=invoice.pk) if not request.META.get('HTTP_REFERER') else redirect(request.META['HTTP_REFERER'])


def _record_immediate_payment(request, invoice, payment_mode: str):
    """Create a full or partial Payment record for the remaining balance."""
    remaining = max(Decimal('0.00'), invoice.grand_total - invoice.amount_paid)
    if remaining <= Decimal('0.00'):
        return

    if payment_mode == 'partial':
        pay_amount = _parse_decimal(request.POST.get('payment_amount'), '0.00')
        if pay_amount <= Decimal('0.00'):
            raise ValidationError('Amount paid must be greater than zero for a partial payment.')
        if pay_amount > remaining:
            raise ValidationError(f'Amount paid (₹{pay_amount}) cannot exceed remaining balance (₹{remaining}).')
    else:
        pay_amount = remaining

    method = request.POST.get('payment_method', Payment.METHOD_UPI)
    if method not in dict(Payment.METHOD_CHOICES):
        method = Payment.METHOD_UPI
    payment_date_raw = request.POST.get('payment_date') or timezone.localdate().isoformat()
    tx_ref = (request.POST.get('payment_reference') or '').strip()

    screenshot_path = None
    screenshot_file = request.FILES.get('payment_screenshot')
    if screenshot_file:
        validate_image_upload(screenshot_file)
        screenshot_path = storage_service.upload_image(
            screenshot_file,
            user_id=request.user.pk,
            folder='payment-screenshots',
        )

    Payment.objects.create(
        workspace=invoice.workspace,
        invoice=invoice,
        amount=pay_amount,
        payment_date=payment_date_raw,
        method=method,
        transaction_reference=tx_ref,
        screenshot_path=screenshot_path,
        uploaded_by=request.user,
        notes='Recorded upon invoice creation.',
    )


@login_required
@workspace_permission_required('invoices.create')
def invoice_create(request):
    ws = request.workspace
    profile = BusinessProfile.get_for_workspace(ws)
    initial = {
        'issue_date': timezone.localdate(),
        'due_date': timezone.localdate() + timedelta(days=15),
        'terms_and_conditions': profile.terms_and_conditions,
    }
    if request.GET.get('client'):
        initial['client'] = request.GET.get('client')
    if request.GET.get('project'):
        initial['project'] = request.GET.get('project')

    if request.method == 'POST':
        form = InvoiceForm(request.POST, workspace=ws)
        parsed_items = _extract_items_from_post(request.POST, workspace=ws)
        if not parsed_items:
            messages.error(request, 'Please add at least one invoice line item.')
        elif form.is_valid():
            action = request.POST.get('submit_action', 'draft')
            payment_mode = request.POST.get('initial_payment_mode', 'unpaid')
            if action == 'paid':
                payment_mode = 'paid'
            has_payment = payment_mode in ('paid', 'partial')
            try:
                with transaction.atomic():
                    invoice = form.save(commit=False)
                    invoice.workspace = ws
                    invoice.invoice_number = InvoiceSequence.next_number(
                        InvoiceSequence.DOC_INVOICE,
                        profile.invoice_prefix or 'INV',
                        ref_date=invoice.issue_date,
                        workspace=ws,
                    )
                    invoice.status = Invoice.STATUS_SENT if (action == 'issue' or has_payment) else Invoice.STATUS_DRAFT
                    invoice.capture_snapshots()
                    invoice.save()

                    for item_data in parsed_items:
                        InvoiceItem.objects.create(invoice=invoice, **item_data)

                    invoice.recalculate_totals(save=True)
                    invoice.sync_payment_status(save=True)

                    if has_payment:
                        _record_immediate_payment(request, invoice, payment_mode=payment_mode)

                    ActivityLog.log(
                        request.user,
                        action='created',
                        entity_type='Invoice',
                        entity_id=invoice.pk,
                        description=f'Created invoice {invoice.invoice_number} ({invoice.get_status_display()}).',
                        workspace=ws,
                    )
                messages.success(request, f'Invoice {invoice.invoice_number} saved ({invoice.get_status_display()}).')
                return redirect('invoicing:detail', pk=invoice.pk)
            except (ValidationError, StorageServiceError) as exc:
                messages.error(request, str(exc))
    else:
        form = InvoiceForm(initial=initial, workspace=ws)

    return render(request, 'invoicing/invoice_builder.html', _builder_context(form, workspace=ws))


@login_required
@workspace_permission_required('invoices.edit')
def invoice_edit(request, pk):
    ws = request.workspace
    invoice = get_object_or_404(Invoice, pk=pk, workspace=ws)
    if invoice.is_locked:
        messages.warning(request, 'Cancelled or void invoices cannot be edited. Duplicate it to create a new draft.')
        return redirect('invoicing:detail', pk=invoice.pk)

    if request.method == 'POST':
        form = InvoiceForm(request.POST, instance=invoice, workspace=ws)
        parsed_items = _extract_items_from_post(request.POST, workspace=ws)
        if not parsed_items:
            messages.error(request, 'Please add at least one invoice line item.')
        elif form.is_valid():
            action = request.POST.get('submit_action', 'draft')
            payment_mode = request.POST.get('initial_payment_mode', 'unpaid')
            if action == 'paid':
                payment_mode = 'paid'
            has_payment = payment_mode in ('paid', 'partial')
            try:
                with transaction.atomic():
                    invoice = form.save(commit=False)
                    if action == 'issue' or has_payment:
                        invoice.status = Invoice.STATUS_SENT
                    invoice.capture_snapshots()
                    invoice.save()
                    invoice.items.all().delete()
                    for item_data in parsed_items:
                        InvoiceItem.objects.create(invoice=invoice, **item_data)
                    invoice.recalculate_totals(save=True)
                    invoice.sync_payment_status(save=True)

                    if has_payment:
                        _record_immediate_payment(request, invoice, payment_mode=payment_mode)

                    ActivityLog.log(
                        request.user,
                        action='updated',
                        entity_type='Invoice',
                        entity_id=invoice.pk,
                        description=f'Updated invoice {invoice.invoice_number}.',
                        workspace=ws,
                    )
                messages.success(request, f'Invoice {invoice.invoice_number} updated.')
                return redirect('invoicing:detail', pk=invoice.pk)
            except (ValidationError, StorageServiceError) as exc:
                messages.error(request, str(exc))
    else:
        form = InvoiceForm(instance=invoice, workspace=ws)

    return render(
        request,
        'invoicing/invoice_builder.html',
        _builder_context(form, workspace=ws, invoice=invoice, items=list(invoice.items.all())),
    )


@login_required
@workspace_permission_required('invoices.view')
def invoice_detail(request, pk):
    invoice = get_object_or_404(
        Invoice.objects.select_related('client', 'project', 'source_quotation').prefetch_related('items', 'payments'),
        pk=pk,
        workspace=request.workspace,
    )
    return render(request, 'invoicing/invoice_detail.html', {'invoice': invoice})


@login_required
@workspace_permission_required('invoices.edit')
@require_POST
def invoice_issue(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk, workspace=request.workspace)
    if invoice.status == Invoice.STATUS_DRAFT:
        with transaction.atomic():
            invoice.status = Invoice.STATUS_SENT
            invoice.capture_snapshots()
            invoice.recalculate_totals(save=True)
            invoice.save(update_fields=['status', 'business_snapshot', 'client_snapshot', 'updated_at'])
            ActivityLog.log(request.user, 'issued', 'Invoice', invoice.pk, f'Issued invoice {invoice.invoice_number}.', workspace=request.workspace)
        messages.success(request, f'Invoice {invoice.invoice_number} marked as Sent / Issued.')
    return redirect('invoicing:detail', pk=invoice.pk)


@login_required
@workspace_permission_required('invoices.delete')
@require_POST
def invoice_cancel(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk, workspace=request.workspace)
    new_status = request.POST.get('status', Invoice.STATUS_CANCELLED)
    if new_status not in (Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID):
        new_status = Invoice.STATUS_CANCELLED
    if invoice.payments.exists():
        messages.error(request, 'Cannot cancel/void an invoice that already has recorded payments.')
        return redirect('invoicing:detail', pk=invoice.pk)
    invoice.status = new_status
    invoice.save(update_fields=['status', 'updated_at'])
    ActivityLog.log(request.user, new_status, 'Invoice', invoice.pk, f'Marked invoice {invoice.invoice_number} as {new_status}.', workspace=request.workspace)
    messages.success(request, f'Invoice {invoice.invoice_number} marked as {invoice.get_status_display()}.')
    return redirect('invoicing:detail', pk=invoice.pk)


@login_required
@workspace_permission_required('invoices.delete')
@require_POST
def invoice_delete(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk, workspace=request.workspace)
    if invoice.payments.exists():
        messages.error(request, 'Cannot delete an invoice that has recorded payments. Delete its payments first.')
        return redirect('invoicing:detail', pk=invoice.pk)
    num = invoice.invoice_number
    invoice.delete()
    ActivityLog.log(request.user, 'deleted', 'Invoice', pk, f'Deleted invoice {num}.', workspace=request.workspace)
    messages.success(request, f'Invoice {num} deleted.')
    return redirect('invoicing:list')


@login_required
@workspace_permission_required('invoices.create')
@require_POST
def invoice_duplicate(request, pk):
    ws = request.workspace
    original = get_object_or_404(Invoice.objects.prefetch_related('items'), pk=pk, workspace=ws)
    profile = BusinessProfile.get_for_workspace(ws)
    with transaction.atomic():
        new_inv = Invoice.objects.create(
            workspace=ws,
            invoice_number=InvoiceSequence.next_number(InvoiceSequence.DOC_INVOICE, profile.invoice_prefix or 'INV', workspace=ws),
            client=original.client,
            project=original.project,
            status=Invoice.STATUS_DRAFT,
            issue_date=timezone.localdate(),
            due_date=timezone.localdate() + timedelta(days=15),
            tax_mode=original.tax_mode,
            supply_type=original.supply_type,
            discount_type=original.discount_type,
            discount_value=original.discount_value,
            additional_charges=original.additional_charges,
            additional_charges_label=original.additional_charges_label,
            notes=original.notes,
            terms_and_conditions=original.terms_and_conditions,
        )
        new_inv.capture_snapshots()
        new_inv.save()
        for item in original.items.all():
            InvoiceItem.objects.create(
                invoice=new_inv,
                service=item.service,
                description=item.description,
                sac_code=item.sac_code,
                billing_mode=item.billing_mode,
                quantity=item.quantity,
                unit=item.unit,
                unit_price=item.unit_price,
                hours=item.hours,
                hourly_rate=item.hourly_rate,
                resource_charges=item.resource_charges,
                discount_amount=item.discount_amount,
                gst_rate=item.gst_rate,
                sort_order=item.sort_order,
            )
        new_inv.recalculate_totals(save=True)
        ActivityLog.log(request.user, 'duplicated', 'Invoice', new_inv.pk, f'Duplicated {original.invoice_number} to {new_inv.invoice_number}.', workspace=ws)
    messages.success(request, f'Duplicated to new draft invoice {new_inv.invoice_number}.')
    return redirect('invoicing:edit', pk=new_inv.pk)


@login_required
@workspace_permission_required('invoices.view')
def invoice_preview(request, pk):
    invoice = get_object_or_404(
        Invoice.objects.select_related('client', 'project').prefetch_related('items', 'payments'),
        pk=pk,
        workspace=request.workspace,
    )
    return render(request, 'invoicing/invoice_pdf.html', {'invoice': invoice, 'is_preview': True})


@login_required
@workspace_permission_required('invoices.view')
def invoice_pdf(request, pk):
    from invoicing.pdf import render_invoice_pdf
    invoice = get_object_or_404(
        Invoice.objects.select_related('client', 'project').prefetch_related('items', 'payments'),
        pk=pk,
        workspace=request.workspace,
    )
    pdf_bytes = render_invoice_pdf(invoice, request=request)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    disposition = 'inline' if request.GET.get('inline') == '1' else 'attachment'
    response['Content-Disposition'] = f'{disposition}; filename="{invoice.invoice_number}.pdf"'
    return response

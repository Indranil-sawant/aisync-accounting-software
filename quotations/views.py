import json
from datetime import timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from clients.models import Client
from core.models import ActivityLog, BusinessProfile
from invoicing.models import Invoice, InvoiceItem, InvoiceSequence
from invoicing.views import _extract_items_from_post
from projects.models import Project
from quotations.forms import QuotationForm
from quotations.models import Quotation, QuotationItem
from services.models import ServiceItem
from workspaces.permissions import workspace_permission_required


def _quotation_builder_context(form, workspace, quotation=None, items=None):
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
        'quotation': quotation,
        'items': items or [],
        'services': services,
        'services_json': services_json,
        'clients_state_json': clients_state_json,
        'projects_json': projects_json,
        'business_state_code': profile.state_code,
        'default_gst_rate': str(profile.default_gst_rate),
        'is_edit': quotation is not None,
    }


@login_required
@workspace_permission_required('quotations.view')
def quotation_list(request):
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    quotations = Quotation.objects.filter(workspace=request.workspace).select_related('client', 'project')
    if query:
        quotations = quotations.filter(
            Q(quotation_number__icontains=query)
            | Q(title__icontains=query)
            | Q(client__name__icontains=query)
            | Q(client__company_name__icontains=query)
        )
    if status_filter:
        quotations = quotations.filter(status=status_filter)

    return render(
        request,
        'quotations/quotation_list.html',
        {
            'quotations': quotations,
            'query': query,
            'status_filter': status_filter,
            'status_choices': Quotation.STATUS_CHOICES,
        },
    )


@login_required
@workspace_permission_required('quotations.create')
def quotation_create(request):
    ws = request.workspace
    profile = BusinessProfile.get_for_workspace(ws)
    initial = {
        'issue_date': timezone.localdate(),
        'valid_until': timezone.localdate() + timedelta(days=30),
        'terms_and_conditions': profile.terms_and_conditions,
    }
    if request.method == 'POST':
        form = QuotationForm(request.POST, workspace=ws)
        parsed_items = _extract_items_from_post(request.POST, workspace=ws)
        if not parsed_items:
            messages.error(request, 'Please add at least one line item.')
        elif form.is_valid():
            with transaction.atomic():
                qtn = form.save(commit=False)
                qtn.workspace = ws
                qtn.quotation_number = InvoiceSequence.next_number(
                    InvoiceSequence.DOC_QUOTATION,
                    profile.quotation_prefix or 'QTN',
                    ref_date=qtn.issue_date,
                    workspace=ws,
                )
                qtn.capture_snapshots()
                qtn.save()
                for item_data in parsed_items:
                    QuotationItem.objects.create(quotation=qtn, **item_data)
                qtn.recalculate_totals(save=True)
                ActivityLog.log(request.user, 'created', 'Quotation', qtn.pk, f'Created quotation {qtn.quotation_number}.', workspace=ws)
            messages.success(request, f'Quotation {qtn.quotation_number} created.')
            return redirect('quotations:detail', pk=qtn.pk)
    else:
        form = QuotationForm(initial=initial, workspace=ws)

    return render(request, 'quotations/quotation_builder.html', _quotation_builder_context(form, workspace=ws))


@login_required
@workspace_permission_required('quotations.edit')
def quotation_edit(request, pk):
    ws = request.workspace
    qtn = get_object_or_404(Quotation, pk=pk, workspace=ws)
    if qtn.status == Quotation.STATUS_CONVERTED:
        messages.warning(request, 'Converted quotations are preserved as historical records and cannot be edited.')
        return redirect('quotations:detail', pk=qtn.pk)

    if request.method == 'POST':
        form = QuotationForm(request.POST, instance=qtn, workspace=ws)
        parsed_items = _extract_items_from_post(request.POST, workspace=ws)
        if not parsed_items:
            messages.error(request, 'Please add at least one line item.')
        elif form.is_valid():
            with transaction.atomic():
                qtn = form.save(commit=False)
                qtn.capture_snapshots()
                qtn.save()
                qtn.items.all().delete()
                for item_data in parsed_items:
                    QuotationItem.objects.create(quotation=qtn, **item_data)
                qtn.recalculate_totals(save=True)
                ActivityLog.log(request.user, 'updated', 'Quotation', qtn.pk, f'Updated quotation {qtn.quotation_number}.', workspace=ws)
            messages.success(request, f'Quotation {qtn.quotation_number} updated.')
            return redirect('quotations:detail', pk=qtn.pk)
    else:
        form = QuotationForm(instance=qtn, workspace=ws)

    return render(
        request,
        'quotations/quotation_builder.html',
        _quotation_builder_context(form, workspace=ws, quotation=qtn, items=list(qtn.items.all())),
    )


@login_required
@workspace_permission_required('quotations.view')
def quotation_detail(request, pk):
    qtn = get_object_or_404(
        Quotation.objects.select_related('client', 'project').prefetch_related('items', 'converted_invoices'),
        pk=pk,
        workspace=request.workspace,
    )
    return render(request, 'quotations/quotation_detail.html', {'quotation': qtn})


@login_required
@workspace_permission_required('quotations.edit')
@require_POST
def quotation_set_status(request, pk):
    qtn = get_object_or_404(Quotation, pk=pk, workspace=request.workspace)
    new_status = request.POST.get('status')
    allowed = {Quotation.STATUS_SENT, Quotation.STATUS_ACCEPTED, Quotation.STATUS_REJECTED, Quotation.STATUS_EXPIRED}
    if new_status in allowed and qtn.status != Quotation.STATUS_CONVERTED:
        qtn.status = new_status
        qtn.save(update_fields=['status', 'updated_at'])
        ActivityLog.log(request.user, 'status_changed', 'Quotation', qtn.pk, f'Quotation {qtn.quotation_number} marked as {new_status}.', workspace=request.workspace)
        messages.success(request, f'Quotation {qtn.quotation_number} marked as {qtn.get_status_display()}.')
    return redirect('quotations:detail', pk=qtn.pk)


@login_required
@workspace_permission_required('quotations.convert')
@require_POST
def quotation_convert(request, pk):
    """Convert an accepted (or sent/draft) quotation into an invoice while preserving the original quotation."""
    ws = request.workspace
    qtn = get_object_or_404(Quotation.objects.prefetch_related('items'), pk=pk, workspace=ws)
    if qtn.status == Quotation.STATUS_CONVERTED and qtn.converted_invoices.exists():
        existing = qtn.converted_invoices.first()
        messages.info(request, f'Quotation was already converted to {existing.invoice_number}.')
        return redirect('invoicing:detail', pk=existing.pk)

    profile = BusinessProfile.get_for_workspace(ws)
    with transaction.atomic():
        inv = Invoice.objects.create(
            workspace=ws,
            invoice_number=InvoiceSequence.next_number(InvoiceSequence.DOC_INVOICE, profile.invoice_prefix or 'INV', workspace=ws),
            client=qtn.client,
            project=qtn.project,
            source_quotation=qtn,
            status=Invoice.STATUS_DRAFT,
            issue_date=timezone.localdate(),
            due_date=timezone.localdate() + timedelta(days=15),
            tax_mode=qtn.tax_mode,
            supply_type=qtn.supply_type,
            discount_type=qtn.discount_type,
            discount_value=qtn.discount_value,
            additional_charges=qtn.additional_charges,
            notes=qtn.title,
            terms_and_conditions=qtn.terms_and_conditions,
        )
        inv.capture_snapshots()
        inv.save()

        for item in qtn.items.all():
            InvoiceItem.objects.create(
                invoice=inv,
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
        inv.recalculate_totals(save=True)

        qtn.status = Quotation.STATUS_CONVERTED
        qtn.save(update_fields=['status', 'updated_at'])
        ActivityLog.log(
            request.user,
            'converted',
            'Quotation',
            qtn.pk,
            f'Converted quotation {qtn.quotation_number} to invoice {inv.invoice_number}.',
            workspace=ws,
        )

    messages.success(request, f'Converted {qtn.quotation_number} to draft invoice {inv.invoice_number}.')
    return redirect('invoicing:detail', pk=inv.pk)


@login_required
@workspace_permission_required('quotations.view')
def quotation_preview(request, pk):
    qtn = get_object_or_404(Quotation.objects.select_related('client', 'project').prefetch_related('items'), pk=pk, workspace=request.workspace)
    return render(request, 'quotations/quotation_pdf.html', {'quotation': qtn, 'is_preview': True})


@login_required
@workspace_permission_required('quotations.view')
def quotation_pdf(request, pk):
    from invoicing.pdf import render_quotation_pdf
    qtn = get_object_or_404(Quotation.objects.select_related('client', 'project').prefetch_related('items'), pk=pk, workspace=request.workspace)
    pdf_bytes = render_quotation_pdf(qtn, request=request)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    disposition = 'inline' if request.GET.get('inline') == '1' else 'attachment'
    response['Content-Disposition'] = f'{disposition}; filename="{qtn.quotation_number}.pdf"'
    return response


@login_required
@workspace_permission_required('quotations.edit')
@require_POST
def quotation_delete(request, pk):
    qtn = get_object_or_404(Quotation, pk=pk, workspace=request.workspace)
    if qtn.status == Quotation.STATUS_CONVERTED:
        messages.error(request, 'Converted quotations cannot be deleted.')
        return redirect('quotations:detail', pk=qtn.pk)
    num = qtn.quotation_number
    qtn.delete()
    ActivityLog.log(request.user, 'deleted', 'Quotation', pk, f'Deleted quotation {num}.', workspace=request.workspace)
    messages.success(request, f'Quotation {num} deleted.')
    return redirect('quotations:list')

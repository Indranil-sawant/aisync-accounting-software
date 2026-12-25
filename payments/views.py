import uuid
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from core.models import ActivityLog
from core.storage import StorageServiceError, storage_service
from core.validators import validate_image_upload
from invoicing.models import Invoice
from payments.forms import PaymentForm
from payments.models import Payment
from workspaces.permissions import workspace_permission_required


@login_required
@workspace_permission_required('payments.view')
def payment_list(request):
    method_filter = request.GET.get('method', '').strip()
    payments = Payment.objects.filter(workspace=request.workspace).select_related('invoice', 'invoice__client')
    if method_filter:
        payments = payments.filter(method=method_filter)

    return render(
        request,
        'payments/payment_list.html',
        {
            'payments': payments,
            'method_filter': method_filter,
            'method_choices': Payment.METHOD_CHOICES,
        },
    )


@login_required
@workspace_permission_required('payments.create')
def payment_create(request):
    ws = request.workspace
    initial = {'payment_date': timezone.localdate(), 'idempotency_key': uuid.uuid4().hex}
    inv_id = request.GET.get('invoice')
    selected_invoice = None
    if inv_id and inv_id.isdigit():
        selected_invoice = get_object_or_404(Invoice, pk=int(inv_id), workspace=ws)
        initial['invoice'] = selected_invoice.pk
        initial['amount'] = selected_invoice.balance_due

    if request.method == 'POST':
        form = PaymentForm(request.POST, request.FILES, workspace=ws)
        idem_key = (request.POST.get('idempotency_key') or '').strip()
        if idem_key and Payment.objects.filter(idempotency_key=idem_key, workspace=ws).exists():
            existing = Payment.objects.get(idempotency_key=idem_key, workspace=ws)
            messages.info(request, 'Duplicate payment submission prevented.')
            return redirect('invoicing:detail', pk=existing.invoice_id)

        if form.is_valid():
            screenshot_file = form.cleaned_data.get('screenshot')
            uploaded_path = None
            if screenshot_file:
                try:
                    uploaded_path = storage_service.upload_image(
                        screenshot_file,
                        user_id=request.user.pk,
                        folder='payment-screenshots',
                    )
                except StorageServiceError as exc:
                    messages.error(request, str(exc))
                    return render(request, 'payments/payment_form.html', {'form': form, 'selected_invoice': selected_invoice})

            try:
                with transaction.atomic():
                    pmt = form.save(commit=False)
                    pmt.workspace = ws
                    if not pmt.idempotency_key:
                        pmt.idempotency_key = uuid.uuid4().hex
                    if uploaded_path:
                        pmt.screenshot_path = uploaded_path
                    pmt.uploaded_by = request.user
                    pmt.save()
                    ActivityLog.log(
                        request.user,
                        action='payment_recorded',
                        entity_type='Payment',
                        entity_id=pmt.pk,
                        description=f'Recorded {pmt.amount} ({pmt.get_method_display()}) for {pmt.invoice.invoice_number}.',
                        workspace=ws,
                    )
                messages.success(request, f'Payment of ₹{pmt.amount} recorded for {pmt.invoice.invoice_number}.')
                return redirect('invoicing:detail', pk=pmt.invoice_id)
            except IntegrityError:
                if uploaded_path:
                    storage_service.delete_file(uploaded_path)
                messages.info(request, 'Duplicate payment submission prevented.')
                return redirect('payments:list')
            except Exception:
                if uploaded_path:
                    storage_service.delete_file(uploaded_path)
                raise
    else:
        form = PaymentForm(initial=initial, workspace=ws)

    return render(request, 'payments/payment_form.html', {'form': form, 'selected_invoice': selected_invoice})


@login_required
@workspace_permission_required('payments.view')
def payment_screenshot(request, pk):
    """Generate a short-lived signed URL for an authorized workspace member to view a payment screenshot."""
    payment = get_object_or_404(Payment, pk=pk, workspace=request.workspace)
    if not payment.screenshot_path:
        raise Http404('No screenshot attached to this payment.')
    try:
        signed_url = storage_service.get_signed_url(payment.screenshot_path)
    except StorageServiceError as exc:
        messages.error(request, str(exc))
        return redirect('invoicing:detail', pk=payment.invoice_id)
    return redirect(signed_url)


@login_required
@workspace_permission_required('payments.manage_proofs')
@require_POST
def payment_screenshot_replace(request, pk):
    """Safely replace an existing payment screenshot in Supabase Storage."""
    payment = get_object_or_404(Payment, pk=pk, workspace=request.workspace)
    file_obj = request.FILES.get('screenshot')
    if not file_obj:
        messages.error(request, 'Please select an image file to upload.')
        return redirect('invoicing:detail', pk=payment.invoice_id)

    try:
        validate_image_upload(file_obj)
        new_path = storage_service.replace_image(
            file_obj,
            old_path=payment.screenshot_path or '',
            user_id=request.user.pk,
            folder='payment-screenshots',
        )
        payment.screenshot_path = new_path
        if payment.uploaded_by_id is None:
            payment.uploaded_by = request.user
        payment.save(update_fields=['screenshot_path', 'uploaded_by', 'updated_at'])
        ActivityLog.log(
            request.user,
            action='updated',
            entity_type='Payment',
            entity_id=payment.pk,
            description=f'Updated payment screenshot for {payment.invoice.invoice_number}.',
            workspace=request.workspace,
        )
        messages.success(request, 'Payment screenshot updated.')
    except (ValidationError, StorageServiceError) as exc:
        messages.error(request, str(exc))

    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('invoicing:detail', pk=payment.invoice_id)


@login_required
@workspace_permission_required('payments.manage_proofs')
@require_POST
def payment_delete(request, pk):
    """Delete a payment, remove any private screenshot, and recalculate invoice balance/status."""
    payment = get_object_or_404(Payment, pk=pk, workspace=request.workspace)
    invoice = payment.invoice
    old_path = payment.screenshot_path
    amount = payment.amount
    with transaction.atomic():
        payment.delete()
        invoice.sync_payment_status(save=True)
        ActivityLog.log(
            request.user,
            action='deleted',
            entity_type='Payment',
            entity_id=pk,
            description=f'Deleted payment of ₹{amount} from {invoice.invoice_number}.',
            workspace=request.workspace,
        )
    if old_path:
        storage_service.delete_file(old_path)
    messages.success(request, f'Payment of ₹{amount} deleted and invoice balance updated.')
    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('invoicing:detail', pk=invoice.pk)


@login_required
@workspace_permission_required('payments.manage_proofs')
@require_POST
def payment_screenshot_delete(request, pk):
    """Delete a payment screenshot from Supabase Storage and clear the DB path."""
    payment = get_object_or_404(Payment, pk=pk, workspace=request.workspace)
    if payment.screenshot_path:
        old_path = payment.screenshot_path
        payment.screenshot_path = None
        payment.save(update_fields=['screenshot_path', 'updated_at'])
        storage_service.delete_file(old_path)
        ActivityLog.log(
            request.user,
            action='deleted',
            entity_type='PaymentScreenshot',
            entity_id=payment.pk,
            description=f'Removed payment screenshot for {payment.invoice.invoice_number}.',
            workspace=request.workspace,
        )
        messages.success(request, 'Payment screenshot deleted.')
    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('invoicing:detail', pk=payment.invoice_id)


@login_required
@workspace_permission_required('payments.manage_proofs')
@require_POST
def payment_delete(request, pk):
    """Delete a payment, remove any private screenshot, and recalculate invoice balance/status."""
    payment = get_object_or_404(Payment, pk=pk, workspace=request.workspace)
    invoice = payment.invoice
    old_path = payment.screenshot_path
    amount = payment.amount
    with transaction.atomic():
        payment.delete()
        invoice.sync_payment_status(save=True)
        ActivityLog.log(
            request.user,
            action='deleted',
            entity_type='Payment',
            entity_id=pk,
            description=f'Deleted payment of ₹{amount} from {invoice.invoice_number}.',
            workspace=request.workspace,
        )
    if old_path:
        storage_service.delete_file(old_path)
    messages.success(request, f'Payment of ₹{amount} deleted and invoice balance updated.')
    next_url = request.POST.get('next', '').strip()
    if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        return redirect(next_url)
    return redirect('invoicing:detail', pk=invoice.pk)

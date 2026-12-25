from django import forms
from core.validators import validate_image_upload
from invoicing.models import Invoice
from payments.models import Payment


class PaymentForm(forms.ModelForm):
    idempotency_key = forms.CharField(widget=forms.HiddenInput(), required=False)
    screenshot = forms.FileField(
        required=False,
        widget=forms.ClearableFileInput(attrs={'class': 'form-input text-xs', 'accept': '.png,.jpg,.jpeg,.webp'}),
    )

    class Meta:
        model = Payment
        fields = ['invoice', 'amount', 'payment_date', 'method', 'transaction_reference', 'notes', 'idempotency_key']
        widgets = {
            'invoice': forms.Select(attrs={'class': 'form-select'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0.01'}),
            'payment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'method': forms.Select(attrs={'class': 'form-select'}),
            'transaction_reference': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'UTR / Transaction ID'}),
            'notes': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
        }

    def __init__(self, *args, workspace=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Invoice.objects.exclude(
            status__in=[Invoice.STATUS_CANCELLED, Invoice.STATUS_VOID, Invoice.STATUS_PAID]
        ).select_related('client')
        if workspace is not None:
            qs = qs.filter(workspace=workspace)
        self.fields['invoice'].queryset = qs

    def clean_screenshot(self):
        file_obj = self.cleaned_data.get('screenshot')
        if file_obj:
            validate_image_upload(file_obj)
        return file_obj

from django import forms
from core.models import BusinessProfile


class BusinessProfileForm(forms.ModelForm):
    class Meta:
        model = BusinessProfile
        fields = [
            'business_name', 'tagline', 'owner_name', 'logo', 'brand_color',
            'email', 'phone', 'website',
            'address_line_1', 'address_line_2', 'city', 'state', 'state_code', 'postal_code', 'country',
            'gstin', 'pan',
            'bank_name', 'account_holder_name', 'account_number', 'ifsc_code', 'branch_name',
            'upi_id', 'payment_instructions',
            'invoice_prefix', 'quotation_prefix', 'default_gst_rate',
            'invoice_footer', 'terms_and_conditions',
        ]
        widgets = {
            'business_name': forms.TextInput(attrs={'class': 'form-input'}),
            'tagline': forms.TextInput(attrs={'class': 'form-input'}),
            'owner_name': forms.TextInput(attrs={'class': 'form-input'}),
            'logo': forms.ClearableFileInput(attrs={'class': 'form-input text-xs', 'accept': '.png,.jpg,.jpeg,.webp'}),
            'brand_color': forms.TextInput(attrs={'type': 'color', 'class': 'h-9 w-16 rounded border border-slate-300 cursor-pointer'}),
            'email': forms.EmailInput(attrs={'class': 'form-input'}),
            'phone': forms.TextInput(attrs={'class': 'form-input'}),
            'website': forms.URLInput(attrs={'class': 'form-input'}),
            'address_line_1': forms.TextInput(attrs={'class': 'form-input'}),
            'address_line_2': forms.TextInput(attrs={'class': 'form-input'}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'state': forms.TextInput(attrs={'class': 'form-input'}),
            'state_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. 27'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input'}),
            'country': forms.TextInput(attrs={'class': 'form-input'}),
            'gstin': forms.TextInput(attrs={'class': 'form-input uppercase', 'placeholder': '27ABCDE1234F1Z5'}),
            'pan': forms.TextInput(attrs={'class': 'form-input uppercase', 'placeholder': 'ABCDE1234F'}),
            'bank_name': forms.TextInput(attrs={'class': 'form-input'}),
            'account_holder_name': forms.TextInput(attrs={'class': 'form-input'}),
            'account_number': forms.TextInput(attrs={'class': 'form-input'}),
            'ifsc_code': forms.TextInput(attrs={'class': 'form-input uppercase'}),
            'branch_name': forms.TextInput(attrs={'class': 'form-input'}),
            'upi_id': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'name@upi'}),
            'payment_instructions': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'invoice_prefix': forms.TextInput(attrs={'class': 'form-input uppercase'}),
            'quotation_prefix': forms.TextInput(attrs={'class': 'form-input uppercase'}),
            'default_gst_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'max': '100'}),
            'invoice_footer': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
            'terms_and_conditions': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4}),
        }

    def clean_gstin(self):
        return (self.cleaned_data.get('gstin') or '').strip().upper()

    def clean_pan(self):
        return (self.cleaned_data.get('pan') or '').strip().upper()

    def clean_ifsc_code(self):
        return (self.cleaned_data.get('ifsc_code') or '').strip().upper()

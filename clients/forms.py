from django import forms
from clients.models import Client


class ClientForm(forms.ModelForm):
    class Meta:
        model = Client
        fields = [
            'name', 'company_name', 'email', 'phone',
            'address_line_1', 'address_line_2', 'city', 'state', 'state_code', 'postal_code', 'country',
            'gstin', 'pan', 'notes',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Contact person name'}),
            'company_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Company / Organization (optional)'}),
            'email': forms.EmailInput(attrs={'class': 'form-input', 'placeholder': 'billing@company.com'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '+91 98765 43210'}),
            'address_line_1': forms.TextInput(attrs={'class': 'form-input'}),
            'address_line_2': forms.TextInput(attrs={'class': 'form-input'}),
            'city': forms.TextInput(attrs={'class': 'form-input'}),
            'state': forms.TextInput(attrs={'class': 'form-input'}),
            'state_code': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. 27'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-input'}),
            'country': forms.TextInput(attrs={'class': 'form-input'}),
            'gstin': forms.TextInput(attrs={'class': 'form-input uppercase', 'placeholder': '27ABCDE1234F1Z5'}),
            'pan': forms.TextInput(attrs={'class': 'form-input uppercase', 'placeholder': 'ABCDE1234F'}),
            'notes': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
        }

    def clean_gstin(self):
        return (self.cleaned_data.get('gstin') or '').strip().upper()

    def clean_pan(self):
        return (self.cleaned_data.get('pan') or '').strip().upper()

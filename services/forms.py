from django import forms
from services.models import ServiceItem


class ServiceItemForm(forms.ModelForm):
    class Meta:
        model = ServiceItem
        fields = [
            'name', 'category', 'description', 'pricing_model',
            'default_price', 'default_unit', 'default_gst_rate', 'sac_code', 'is_active',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Custom Web Application Development'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'description': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'pricing_model': forms.Select(attrs={'class': 'form-select'}),
            'default_price': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
            'default_unit': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Project / Hour / Month'}),
            'default_gst_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'max': '100'}),
            'sac_code': forms.TextInput(attrs={'class': 'form-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-slate-900'}),
        }

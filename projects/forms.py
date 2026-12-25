from django import forms
from clients.models import Client
from projects.models import Project


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = [
            'client', 'name', 'status', 'billing_type',
            'quoted_price', 'hourly_rate', 'start_date', 'completion_date', 'notes',
        ]
        widgets = {
            'client': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Company Website Redesign'}),
            'status': forms.Select(attrs={'class': 'form-select'}),
            'billing_type': forms.Select(attrs={'class': 'form-select'}),
            'quoted_price': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
            'hourly_rate': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0'}),
            'start_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'completion_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'notes': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
        }

    def __init__(self, *args, workspace=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Client.objects.filter(is_archived=False)
        if workspace is not None:
            qs = qs.filter(workspace=workspace)
        self.fields['client'].queryset = qs

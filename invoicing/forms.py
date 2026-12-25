from django import forms
from clients.models import Client
from invoicing.models import Invoice
from projects.models import Project


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = [
            'client', 'project', 'issue_date', 'due_date',
            'tax_mode', 'supply_type',
            'discount_type', 'discount_value',
            'additional_charges', 'additional_charges_label',
            'notes', 'terms_and_conditions',
        ]
        widgets = {
            'client': forms.Select(attrs={'class': 'form-select', 'id': 'id_client'}),
            'project': forms.Select(attrs={'class': 'form-select', 'id': 'id_project'}),
            'issue_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'due_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'tax_mode': forms.Select(attrs={'class': 'form-select', 'id': 'id_tax_mode'}),
            'supply_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_supply_type'}),
            'discount_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_discount_type'}),
            'discount_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'id': 'id_discount_value'}),
            'additional_charges': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'id': 'id_additional_charges'}),
            'additional_charges_label': forms.TextInput(attrs={'class': 'form-input'}),
            'notes': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
            'terms_and_conditions': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
        }

    def __init__(self, *args, workspace=None, **kwargs):
        super().__init__(*args, **kwargs)
        client_qs = Client.objects.filter(is_archived=False)
        project_qs = Project.objects.select_related('client').all()
        if workspace is not None:
            client_qs = client_qs.filter(workspace=workspace)
            project_qs = project_qs.filter(workspace=workspace)
        self.fields['client'].queryset = client_qs
        self.fields['project'].queryset = project_qs
        self.fields['project'].required = False

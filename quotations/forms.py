from django import forms
from clients.models import Client
from projects.models import Project
from quotations.models import Quotation


class QuotationForm(forms.ModelForm):
    class Meta:
        model = Quotation
        fields = [
            'client', 'project', 'title', 'issue_date', 'valid_until',
            'tax_mode', 'supply_type', 'discount_type', 'discount_value', 'additional_charges',
            'project_scope', 'deliverables', 'payment_milestones', 'terms_and_conditions',
        ]
        widgets = {
            'client': forms.Select(attrs={'class': 'form-select', 'id': 'id_client'}),
            'project': forms.Select(attrs={'class': 'form-select', 'id': 'id_project'}),
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. E-Commerce Web Application Proposal'}),
            'issue_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'valid_until': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'tax_mode': forms.Select(attrs={'class': 'form-select', 'id': 'id_tax_mode'}),
            'supply_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_supply_type'}),
            'discount_type': forms.Select(attrs={'class': 'form-select', 'id': 'id_discount_type'}),
            'discount_value': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'id': 'id_discount_value'}),
            'additional_charges': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0', 'id': 'id_additional_charges'}),
            'project_scope': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'deliverables': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 3}),
            'payment_milestones': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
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

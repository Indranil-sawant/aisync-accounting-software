from django import forms
from expenses.models import ResourceExpense
from projects.models import Project


class ResourceExpenseForm(forms.ModelForm):
    class Meta:
        model = ResourceExpense
        fields = ['project', 'category', 'title', 'vendor', 'amount', 'expense_date', 'is_billable', 'notes']
        widgets = {
            'project': forms.Select(attrs={'class': 'form-select'}),
            'category': forms.Select(attrs={'class': 'form-select'}),
            'title': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. DigitalOcean Droplet / Domain Renewal'}),
            'vendor': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. DigitalOcean / Cloudflare'}),
            'amount': forms.NumberInput(attrs={'class': 'form-input', 'step': '0.01', 'min': '0.01'}),
            'expense_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-input'}),
            'is_billable': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-slate-900'}),
            'notes': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 2}),
        }

    def __init__(self, *args, workspace=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = Project.objects.select_related('client').all()
        if workspace is not None:
            qs = qs.filter(workspace=workspace)
        self.fields['project'].queryset = qs
        self.fields['project'].required = False

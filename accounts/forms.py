from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from accounts.security import normalize_email

User = get_user_model()


class EmailLoginForm(forms.Form):
    email = forms.CharField(
        label='Email or Username',
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'autocomplete': 'username',
            'autocapitalize': 'none',
            'placeholder': 'you@company.com',
        }),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-input pr-16',
            'autocomplete': 'current-password',
            'placeholder': 'Enter your password',
        }),
    )


class WorkspaceRegistrationForm(forms.Form):
    full_name = forms.CharField(
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Your full name'}),
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-input', 'autocomplete': 'email', 'placeholder': 'you@company.com'}),
    )
    workspace_name = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Acme Studio'}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'autocomplete': 'new-password', 'placeholder': 'Create a strong password'}),
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'autocomplete': 'new-password', 'placeholder': 'Confirm password'}),
    )

    def clean_email(self):
        email = normalize_email(self.cleaned_data.get('email'))
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get('password')
        cpw = cleaned.get('confirm_password')
        if pw and cpw and pw != cpw:
            self.add_error('confirm_password', 'Passwords do not match.')
        if pw:
            validate_password(pw)
        return cleaned


class ReauthForm(forms.Form):
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'autocomplete': 'current-password', 'placeholder': 'Confirm your password'}),
    )


class TotpVerifyForm(forms.Form):
    code = forms.CharField(
        max_length=10,
        widget=forms.TextInput(attrs={'class': 'form-input text-center tracking-widest', 'inputmode': 'numeric', 'autocomplete': 'one-time-code', 'placeholder': '000000'}),
    )

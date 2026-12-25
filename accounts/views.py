from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from accounts.forms import EmailLoginForm, ReauthForm, TotpVerifyForm, WorkspaceRegistrationForm
from accounts.models import EmailVerificationToken, UserSession, get_user_profile
from accounts.security import (
    clear_login_throttle,
    get_client_ip,
    is_login_throttled,
    normalize_email,
    record_failed_login,
    track_user_session,
)
from accounts.totp import generate_totp_secret, get_totp_uri, verify_totp
from core.models import ActivityLog, BusinessProfile
from workspaces.models import Workspace, WorkspaceMembership

User = get_user_model()


def _send_verification_email(request, user, raw_token: str, workspace: Workspace):
    verify_url = request.build_absolute_uri(reverse('accounts:verify_email', args=[raw_token]))
    send_mail(
        subject=f'Verify your email for {workspace.name}',
        message=(
            f'Hello {user.first_name or user.email},\n\n'
            f'Please verify your email to activate your workspace "{workspace.name}":\n'
            f'{verify_url}\n\n'
            f'This link expires in 24 hours.'
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )


def login_view(request):
    if request.user.is_authenticated:
        return redirect('workspaces:post_login_redirect')

    next_url = request.GET.get('next') or request.POST.get('next') or ''
    if request.method == 'POST':
        form = EmailLoginForm(request.POST)
        if form.is_valid():
            identifier = form.cleaned_data['email']
            password = form.cleaned_data['password']
            ip = get_client_ip(request)

            if is_login_throttled(ip, identifier):
                messages.error(request, 'Too many failed login attempts. Please try again in 15 minutes.')
                return render(request, 'accounts/login.html', {'form': form, 'next': next_url})

            user = authenticate(request, username=identifier, password=password)
            if user is None:
                candidate = User.objects.filter(email__iexact=normalize_email(identifier)).first()
                if candidate and not candidate.is_active and candidate.check_password(password):
                    clear_login_throttle(ip, identifier)
                    messages.warning(request, 'Your account is pending administrator approval. Please wait for an admin to activate your workspace.')
                    return render(request, 'accounts/login.html', {'form': form, 'next': next_url})
                record_failed_login(ip, identifier)
                messages.error(request, 'Invalid email or password.')
                return render(request, 'accounts/login.html', {'form': form, 'next': next_url})

            profile = get_user_profile(user)
            if not profile.email_verified and not user.is_superuser:
                messages.warning(request, 'Your account is pending administrator approval.')
                return render(request, 'accounts/login.html', {'form': form, 'next': next_url})

            # Optional / Enforced TOTP 2FA challenge
            if profile.totp_enabled and profile.totp_secret:
                request.session['pending_2fa_user_id'] = user.pk
                request.session['pending_2fa_next'] = next_url
                return redirect('accounts:verify_2fa')

            clear_login_throttle(ip, identifier)
            login(request, user)
            track_user_session(request, user)
            ActivityLog.log(user, 'login', 'User', user.pk, f'User {user.email or user.username} signed in.')

            if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect('workspaces:post_login_redirect')
    else:
        form = EmailLoginForm()

    return render(request, 'accounts/login.html', {'form': form, 'next': next_url})


def verify_2fa_view(request):
    user_id = request.session.get('pending_2fa_user_id')
    if not user_id:
        return redirect('accounts:login')
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if not user:
        return redirect('accounts:login')
    profile = get_user_profile(user)

    if request.method == 'POST':
        form = TotpVerifyForm(request.POST)
        if form.is_valid():
            if verify_totp(profile.totp_secret, form.cleaned_data['code']):
                next_url = request.session.pop('pending_2fa_next', '')
                request.session.pop('pending_2fa_user_id', None)
                clear_login_throttle(get_client_ip(request), user.email or user.username)
                login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
                track_user_session(request, user)
                ActivityLog.log(user, 'login_2fa', 'User', user.pk, f'User {user.email or user.username} completed 2FA.')
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                    return redirect(next_url)
                return redirect('workspaces:post_login_redirect')
            messages.error(request, 'Invalid authentication code.')
    else:
        form = TotpVerifyForm()
    return render(request, 'accounts/verify_2fa.html', {'form': form})


def register_workspace_view(request):
    if request.user.is_authenticated:
        return redirect('workspaces:create')

    if request.method == 'POST':
        form = WorkspaceRegistrationForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            full_name = form.cleaned_data['full_name'].strip()
            ws_name = form.cleaned_data['workspace_name'].strip()
            password = form.cleaned_data['password']

            with transaction.atomic():
                user = User.objects.create_user(
                    username=email,
                    email=email,
                    password=password,
                    first_name=full_name[:150],
                    is_active=False,
                )
                profile = get_user_profile(user)
                profile.email_verified = False
                profile.save(update_fields=['email_verified'])

                ws = Workspace.objects.create(
                    name=ws_name,
                    slug=Workspace.generate_unique_slug(ws_name),
                    contact_email=email,
                    status=Workspace.STATUS_PENDING,
                    created_by=user,
                )
                WorkspaceMembership.objects.create(
                    user=user,
                    workspace=ws,
                    role=WorkspaceMembership.ROLE_MASTER_ADMIN,
                    status=WorkspaceMembership.STATUS_ACTIVE,
                    joined_at=timezone.now(),
                )
                BusinessProfile.objects.create(
                    workspace=ws,
                    business_name=ws_name,
                    owner_name=full_name,
                    email=email,
                )
                ActivityLog.log(user, 'registered', 'Workspace', ws.pk, f'Registered workspace "{ws.name}" (pending admin approval).', workspace=ws)

            return render(
                request,
                'accounts/verification_sent.html',
                {'email': email, 'workspace_name': ws.name},
            )
    else:
        form = WorkspaceRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def verify_email_view(request, token):
    tok = EmailVerificationToken.verify_and_consume(token)
    if not tok:
        return render(request, 'accounts/verification_invalid.html', status=400)

    with transaction.atomic():
        user = tok.user
        user.is_active = True
        user.save(update_fields=['is_active'])
        profile = get_user_profile(user)
        profile.email_verified = True
        profile.save(update_fields=['email_verified', 'updated_at'])

        if tok.workspace and tok.workspace.status == Workspace.STATUS_PENDING:
            tok.workspace.status = Workspace.STATUS_ACTIVE
            tok.workspace.save(update_fields=['status', 'updated_at'])
            ActivityLog.log(user, 'verified', 'Workspace', tok.workspace.pk, f'Verified and activated workspace "{tok.workspace.name}".', workspace=tok.workspace)

    login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
    track_user_session(request, user)
    if tok.workspace:
        request.session['active_workspace_id'] = str(tok.workspace.id)
        request.session['show_onboarding_checklist'] = True
        messages.success(request, f'Welcome! Your workspace "{tok.workspace.name}" is now active.')
        return redirect('ws:workspace_dashboard', workspace_slug=tok.workspace.slug)
    return redirect('workspaces:post_login_redirect')


@login_required
def security_settings_view(request):
    profile = get_user_profile(request.user)
    sessions = UserSession.objects.filter(user=request.user)
    current_key = request.session.session_key
    return render(
        request,
        'accounts/security.html',
        {
            'profile': profile,
            'sessions': sessions,
            'current_session_key': current_key,
        },
    )


@login_required
@require_POST
def revoke_session_view(request, session_id):
    sess = UserSession.objects.filter(pk=session_id, user=request.user).first()
    if sess:
        from django.contrib.sessions.models import Session
        Session.objects.filter(session_key=sess.session_key).delete()
        sess.delete()
        messages.success(request, 'Session revoked.')
    return redirect('accounts:security')


@login_required
def totp_setup_view(request):
    profile = get_user_profile(request.user)
    if not profile.totp_secret:
        profile.totp_secret = generate_totp_secret()
        profile.save(update_fields=['totp_secret', 'updated_at'])

    if request.method == 'POST':
        form = TotpVerifyForm(request.POST)
        if form.is_valid():
            if verify_totp(profile.totp_secret, form.cleaned_data['code']):
                profile.totp_enabled = True
                profile.save(update_fields=['totp_enabled', 'updated_at'])
                request.session.cycle_key()
                ActivityLog.log(request.user, '2fa_enabled', 'User', request.user.pk, 'Enabled TOTP two-factor authentication.')
                messages.success(request, 'Two-factor authentication enabled.')
                return redirect('accounts:security')
            messages.error(request, 'Invalid code. Please check your authenticator app.')
    else:
        form = TotpVerifyForm()

    otp_uri = get_totp_uri(profile.totp_secret, request.user.email or request.user.username)
    return render(
        request,
        'accounts/totp_setup.html',
        {'form': form, 'secret': profile.totp_secret, 'otp_uri': otp_uri, 'profile': profile},
    )


@login_required
@require_POST
def totp_disable_view(request):
    profile = get_user_profile(request.user)
    profile.totp_enabled = False
    profile.totp_secret = ''
    profile.save(update_fields=['totp_enabled', 'totp_secret', 'updated_at'])
    request.session.cycle_key()
    ActivityLog.log(request.user, '2fa_disabled', 'User', request.user.pk, 'Disabled TOTP two-factor authentication.')
    messages.success(request, 'Two-factor authentication disabled.')
    return redirect('accounts:security')


@login_required
def reauth_view(request):
    next_url = request.GET.get('next') or request.POST.get('next') or reverse('workspaces:select')
    if request.method == 'POST':
        form = ReauthForm(request.POST)
        if form.is_valid():
            if request.user.check_password(form.cleaned_data['password']):
                profile = get_user_profile(request.user)
                profile.last_reauth_at = timezone.now()
                profile.save(update_fields=['last_reauth_at', 'updated_at'])
                if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                    return redirect(next_url)
                return redirect('workspaces:select')
            messages.error(request, 'Incorrect password.')
    else:
        form = ReauthForm()
    return render(request, 'accounts/reauth.html', {'form': form, 'next': next_url})

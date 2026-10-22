"""
Authentication and Profile Views for EduPredict
"""

from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from .forms import LoginForm


def login_view(request):
    """
    Handle user login via email and password with security checks and next-url redirection.
    """
    if request.user.is_authenticated:
        return redirect('core:home')

    redirect_to = request.POST.get('next', request.GET.get('next', ''))

    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)

            # Session duration
            if form.cleaned_data.get('remember_me'):
                request.session.set_expiry(60 * 60 * 24 * 30)  # 30 days
            else:
                request.session.set_expiry(0)  # Browser session only

            messages.success(request, _(f'Welcome back, {user.get_full_name()}!'))

            # Security check: Ensure redirect target is safe
            if url_has_allowed_host_and_scheme(
                url=redirect_to,
                allowed_hosts={request.get_host()},
                require_https=request.is_secure(),
            ):
                return redirect(redirect_to)

            return redirect('core:home')
    else:
        form = LoginForm(request=request)

    context = {
        'form': form,
        'next': redirect_to,
        'page_title': 'Sign In to EduPredict',
    }
    return render(request, 'accounts/login.html', context)


def logout_view(request):
    """
    Handle user logout cleanly and redirect to the login page.
    """
    if request.user.is_authenticated:
        user_name = request.user.get_full_name()
        logout(request)
        messages.info(request, _('You have been securely signed out.'))
    return redirect('accounts:login')


@login_required
def profile_view(request):
    """
    Display the current authenticated user's profile and account settings.
    """
    context = {
        'user': request.user,
        'page_title': 'My Profile',
    }
    return render(request, 'accounts/profile.html', context)

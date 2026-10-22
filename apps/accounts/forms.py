"""
Authentication and User Forms for EduPredict
"""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.utils.translation import gettext_lazy as _
from .models import CustomUser


class LoginForm(forms.Form):
    """
    Form for authenticating users via email and password.
    """

    email = forms.EmailField(
        label=_('Email Address'),
        widget=forms.EmailInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm transition',
                'placeholder': 'name@school.edu.ng',
                'autocomplete': 'email',
                'required': 'required',
            }
        ),
    )
    password = forms.CharField(
        label=_('Password'),
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-sm transition',
                'placeholder': '••••••••',
                'autocomplete': 'current-password',
                'required': 'required',
            }
        ),
    )
    remember_me = forms.BooleanField(
        label=_('Remember me for 30 days'),
        required=False,
        initial=True,
        widget=forms.CheckboxInput(
            attrs={
                'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500',
            }
        ),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        email = self.cleaned_data.get('email')
        password = self.cleaned_data.get('password')

        if email and password:
            self.user_cache = authenticate(self.request, email=email, password=password)
            if self.user_cache is None:
                existing_user = CustomUser.objects.filter(email__iexact=email).first()
                if existing_user and existing_user.check_password(password) and not existing_user.is_active:
                    raise forms.ValidationError(
                        _('This account has been deactivated. Please contact your school administrator.'),
                        code='inactive',
                    )
                raise forms.ValidationError(
                    _('Invalid email or password. Please verify your credentials and try again.'),
                    code='invalid_login',
                )
        return self.cleaned_data

    def get_user(self):
        return self.user_cache


class CustomUserCreationForm(UserCreationForm):
    """A form for creating new users with CustomUser."""

    class Meta:
        model = CustomUser
        fields = ('email', 'first_name', 'last_name', 'phone_number')


class CustomUserChangeForm(UserChangeForm):
    """A form for updating users."""

    class Meta:
        model = CustomUser
        fields = ('email', 'first_name', 'last_name', 'phone_number', 'is_active', 'is_staff')

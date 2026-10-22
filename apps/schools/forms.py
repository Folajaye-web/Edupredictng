"""
Forms for School Registration, Teacher Onboarding, and Student Onboarding
"""

from django import forms
from django.db import transaction
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from .models import School, SchoolMembership, Role, TeacherProfile, StudentProfile

User = get_user_model()


class SchoolRegistrationForm(forms.Form):
    """
    Form allowing a new school owner to register their school and owner account.
    Executed in an atomic transaction to guarantee relational integrity.
    """

    # School details
    school_name = forms.CharField(
        label=_('School Name'),
        max_length=200,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': 'e.g. Lagos Model College',
                'required': 'required',
            }
        ),
    )
    school_code = forms.CharField(
        label=_('School Code (Unique Identifier)'),
        max_length=20,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm uppercase',
                'placeholder': 'e.g. LMC-001',
                'required': 'required',
            }
        ),
    )
    school_email = forms.EmailField(
        label=_('Official School Contact Email'),
        widget=forms.EmailInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': 'info@lagosmodel.edu.ng',
                'required': 'required',
            }
        ),
    )
    phone_number = forms.CharField(
        label=_('School Contact Phone'),
        max_length=30,
        required=False,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': '+2348012345678',
            }
        ),
    )
    address = forms.CharField(
        label=_('School Address'),
        required=False,
        widget=forms.Textarea(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'rows': 2,
                'placeholder': 'Victoria Island, Lagos, Nigeria',
            }
        ),
    )

    # Owner details
    owner_first_name = forms.CharField(
        label=_('Owner First Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': 'Chukwuma',
                'required': 'required',
            }
        ),
    )
    owner_last_name = forms.CharField(
        label=_('Owner Last Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': 'Eze',
                'required': 'required',
            }
        ),
    )
    owner_email = forms.EmailField(
        label=_('Owner Login Email'),
        widget=forms.EmailInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': 'owner@lagosmodel.edu.ng',
                'required': 'required',
            }
        ),
    )
    password = forms.CharField(
        label=_('Password'),
        widget=forms.PasswordInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': '••••••••',
                'required': 'required',
            }
        ),
    )
    password_confirm = forms.CharField(
        label=_('Confirm Password'),
        widget=forms.PasswordInput(
            attrs={
                'class': 'w-full px-4 py-2.5 rounded-lg border border-slate-300 text-slate-900 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500 text-sm',
                'placeholder': '••••••••',
                'required': 'required',
            }
        ),
    )

    def clean_school_code(self):
        code = self.cleaned_data['school_code'].strip().upper()
        if School.objects.filter(code=code).exists():
            raise forms.ValidationError(_('A school with this code is already registered.'))
        return code

    def clean_owner_email(self):
        email = self.cleaned_data['owner_email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('A user with this email address already exists.'))
        return email

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        password_confirm = cleaned_data.get('password_confirm')

        if password and password_confirm:
            if password != password_confirm:
                self.add_error('password_confirm', _('Passwords do not match.'))
            else:
                try:
                    validate_password(password)
                except ValidationError as e:
                    self.add_error('password', e)

        return cleaned_data

    @transaction.atomic
    def save(self):
        """Create School, Owner CustomUser, and SchoolMembership atomically."""
        cleaned_data = self.cleaned_data

        # 1. Create School
        school = School.objects.create(
            name=cleaned_data['school_name'].strip(),
            code=cleaned_data['school_code'],
            contact_email=cleaned_data['school_email'].strip(),
            phone_number=cleaned_data.get('phone_number', '').strip(),
            address=cleaned_data.get('address', '').strip(),
            is_active=True,
        )

        # 2. Create Owner User
        user = User.objects.create_user(
            email=cleaned_data['owner_email'],
            password=cleaned_data['password'],
            first_name=cleaned_data['owner_first_name'].strip(),
            last_name=cleaned_data['owner_last_name'].strip(),
            phone_number=cleaned_data.get('phone_number', '').strip(),
            is_staff=False,
        )

        # 3. Create SchoolMembership linking Owner to School
        SchoolMembership.objects.create(
            user=user,
            school=school,
            role=Role.SCHOOL_OWNER,
            is_primary=True,
            is_active=True,
        )

        return school, user


class TeacherCreationForm(forms.Form):
    """
    Form allowing a School Owner to add a Teacher to their authorized school.
    School is bound server-side to prevent tampering.
    """

    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'Amina',
                'required': 'required',
            }
        ),
    )
    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'Bello',
                'required': 'required',
            }
        ),
    )
    email = forms.EmailField(
        label=_('Email Address'),
        widget=forms.EmailInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'teacher@school.edu.ng',
                'required': 'required',
            }
        ),
    )
    staff_id = forms.CharField(
        label=_('Staff ID'),
        max_length=50,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500 uppercase',
                'placeholder': 'TCH-001',
                'required': 'required',
            }
        ),
    )
    qualification = forms.CharField(
        label=_('Qualification'),
        max_length=150,
        required=False,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'B.Ed Mathematics, M.Sc Education',
            }
        ),
    )
    password = forms.CharField(
        label=_('Initial Password'),
        widget=forms.PasswordInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': '••••••••',
                'required': 'required',
            }
        ),
    )

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('A user with this email address already exists.'))
        return email

    def clean_staff_id(self):
        staff_id = self.cleaned_data['staff_id'].strip().upper()
        if TeacherProfile.objects.filter(school=self.school, staff_id=staff_id).exists():
            raise forms.ValidationError(_('A teacher with this Staff ID already exists in your school.'))
        return staff_id

    @transaction.atomic
    def save(self):
        cleaned_data = self.cleaned_data

        user = User.objects.create_user(
            email=cleaned_data['email'],
            password=cleaned_data['password'],
            first_name=cleaned_data['first_name'].strip(),
            last_name=cleaned_data['last_name'].strip(),
            is_staff=False,
        )

        SchoolMembership.objects.create(
            user=user,
            school=self.school,
            role=Role.TEACHER,
            is_primary=True,
            is_active=True,
        )

        profile = TeacherProfile.objects.create(
            user=user,
            school=self.school,
            staff_id=cleaned_data['staff_id'],
            qualification=cleaned_data.get('qualification', '').strip(),
        )

        return user, profile


class StudentCreationForm(forms.Form):
    """
    Form allowing a School Owner to add a Student to their authorized school.
    School is bound server-side to prevent tampering.
    """

    first_name = forms.CharField(
        label=_('First Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'Emeka',
                'required': 'required',
            }
        ),
    )
    last_name = forms.CharField(
        label=_('Last Name'),
        max_length=150,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'Okafor',
                'required': 'required',
            }
        ),
    )
    email = forms.EmailField(
        label=_('Student Login Email'),
        widget=forms.EmailInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': 'student@school.edu.ng',
                'required': 'required',
            }
        ),
    )
    admission_number = forms.CharField(
        label=_('Admission / Student ID Number'),
        max_length=50,
        widget=forms.TextInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500 uppercase',
                'placeholder': 'STD-2026-001',
                'required': 'required',
            }
        ),
    )
    date_of_birth = forms.DateField(
        label=_('Date of Birth'),
        required=False,
        widget=forms.DateInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'type': 'date',
            }
        ),
    )
    gender = forms.ChoiceField(
        label=_('Gender'),
        choices=[('', '-- Select Gender --'), ('Male', 'Male'), ('Female', 'Female')],
        required=False,
        widget=forms.Select(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
            }
        ),
    )
    password = forms.CharField(
        label=_('Initial Password'),
        widget=forms.PasswordInput(
            attrs={
                'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-slate-900 text-sm focus:ring-2 focus:ring-indigo-500',
                'placeholder': '••••••••',
                'required': 'required',
            }
        ),
    )

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email=email).exists():
            raise forms.ValidationError(_('A user with this email address already exists.'))
        return email

    def clean_admission_number(self):
        admission_number = self.cleaned_data['admission_number'].strip().upper()
        if StudentProfile.objects.filter(school=self.school, admission_number=admission_number).exists():
            raise forms.ValidationError(_('A student with this Admission Number already exists in your school.'))
        return admission_number

    @transaction.atomic
    def save(self):
        cleaned_data = self.cleaned_data

        user = User.objects.create_user(
            email=cleaned_data['email'],
            password=cleaned_data['password'],
            first_name=cleaned_data['first_name'].strip(),
            last_name=cleaned_data['last_name'].strip(),
            is_staff=False,
        )

        SchoolMembership.objects.create(
            user=user,
            school=self.school,
            role=Role.STUDENT,
            is_primary=True,
            is_active=True,
        )

        profile = StudentProfile.objects.create(
            user=user,
            school=self.school,
            admission_number=cleaned_data['admission_number'],
            date_of_birth=cleaned_data.get('date_of_birth'),
            gender=cleaned_data.get('gender', ''),
        )

        return user, profile

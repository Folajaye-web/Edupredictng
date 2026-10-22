"""
Forms for Grading Schemes, Assessment Components, Grade Bands, Assessments, and Student Scores
"""

from decimal import Decimal
from django import forms
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError

from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    Assessment,
    StudentScore,
    AttendanceRecord,
)
from apps.academics.models import ClassSubject, AcademicSession, Term, ClassGroup
from apps.schools.models import StudentProfile


class TailwindFormMixin:
    """Standardizes modern, accessible styling for form controls."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.update({
                    'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'
                })
            elif isinstance(widget, forms.Select):
                widget.attrs.update({
                    'class': 'block w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-slate-800 shadow-sm focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 text-sm transition-all'
                })
            else:
                widget.attrs.update({
                    'class': 'block w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-slate-800 shadow-sm placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 text-sm transition-all'
                })


class GradingSchemeForm(TailwindFormMixin, forms.ModelForm):
    """Form to create or update a school-specific Grading Scheme."""

    class Meta:
        model = GradingScheme
        fields = ['name', 'rounding_rule', 'decimal_places', 'attendance_enabled', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': _('e.g. Standard Secondary Grading (20% CA, 80% Exam)')}),
        }

    def __init__(self, *args, **kwargs):
        self.school = kwargs.pop('school', None)
        super().__init__(*args, **kwargs)

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.school:
            instance.school = self.school
        if commit:
            instance.save()
        return instance


class AssessmentComponentForm(TailwindFormMixin, forms.ModelForm):
    """Form to add or edit an Assessment Component within a Grading Scheme."""

    class Meta:
        model = AssessmentComponent
        fields = ['name', 'component_type', 'weight_percentage', 'order', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': _('e.g. Continuous Assessment 1, Mid-Term Test, Final Exam')}),
            'weight_percentage': forms.NumberInput(attrs={'step': '0.01', 'min': '0.00', 'max': '100.00'}),
            'order': forms.NumberInput(attrs={'min': '1'}),
        }

    def __init__(self, *args, **kwargs):
        self.scheme = kwargs.pop('scheme', None)
        self.school = kwargs.pop('school', None)
        super().__init__(*args, **kwargs)

    def clean_weight_percentage(self):
        weight = self.cleaned_data.get('weight_percentage')
        if weight is not None and weight < Decimal('0'):
            raise ValidationError(_('Weight cannot be negative.'))
        if weight is not None and weight > Decimal('100'):
            raise ValidationError(_('Weight cannot exceed 100%.'))
        return weight

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.scheme:
            instance.scheme = self.scheme
        if self.school:
            instance.school = self.school
        elif self.scheme:
            instance.school = self.scheme.school
        if commit:
            instance.save()
        return instance


class GradeBandForm(TailwindFormMixin, forms.ModelForm):
    """Form to define a Grade Band (e.g. A1: 75-100%)."""

    class Meta:
        model = GradeBand
        fields = ['grade_letter', 'min_score', 'max_score', 'grade_point', 'remark']
        widgets = {
            'grade_letter': forms.TextInput(attrs={'placeholder': _('e.g. A1, B2, C4, F9')}),
            'min_score': forms.NumberInput(attrs={'step': '0.01', 'min': '0.00', 'max': '100.00'}),
            'max_score': forms.NumberInput(attrs={'step': '0.01', 'min': '0.00', 'max': '100.00'}),
            'grade_point': forms.NumberInput(attrs={'step': '0.01', 'min': '0.00', 'max': '10.00'}),
            'remark': forms.TextInput(attrs={'placeholder': _('e.g. Distinction, Credit, Pass')}),
        }

    def __init__(self, *args, **kwargs):
        self.scheme = kwargs.pop('scheme', None)
        self.school = kwargs.pop('school', None)
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        min_score = cleaned_data.get('min_score')
        max_score = cleaned_data.get('max_score')
        if min_score is not None and max_score is not None and min_score > max_score:
            raise ValidationError({'max_score': _('Maximum score cannot be less than minimum score.')})
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.scheme:
            instance.scheme = self.scheme
        if self.school:
            instance.school = self.school
        elif self.scheme:
            instance.school = self.scheme.school
        if commit:
            instance.save()
        return instance


class AssessmentForm(TailwindFormMixin, forms.ModelForm):
    """Form to create or edit an assessment instance."""

    class Meta:
        model = Assessment
        fields = ['class_subject', 'session', 'term', 'component', 'title', 'max_raw_marks', 'date_conducted']
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': _('e.g. Mid-Term Test 1, Chemistry Practical Quiz')}),
            'max_raw_marks': forms.NumberInput(attrs={'step': '0.5', 'min': '1.0'}),
            'date_conducted': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        self.school = kwargs.pop('school', None)
        super().__init__(*args, **kwargs)

        if self.school:
            self.fields['class_subject'].queryset = ClassSubject.objects.filter(
                school=self.school, is_active=True
            ).select_related('class_group__class_level', 'subject')
            self.fields['session'].queryset = AcademicSession.objects.filter(school=self.school)
            self.fields['term'].queryset = Term.objects.filter(school=self.school)
            self.fields['component'].queryset = AssessmentComponent.objects.filter(
                school=self.school, is_active=True
            ).select_related('scheme')

    def clean_max_raw_marks(self):
        max_marks = self.cleaned_data.get('max_raw_marks')
        if max_marks is not None and max_marks <= Decimal('0'):
            raise ValidationError(_('Maximum raw marks must be greater than zero.'))
        return max_marks

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.school:
            instance.school = self.school
        if commit:
            instance.save()
        return instance


class StudentScoreForm(TailwindFormMixin, forms.ModelForm):
    """Form to enter or update an individual student's score."""

    class Meta:
        model = StudentScore
        fields = ['raw_mark', 'is_absent']
        widgets = {
            'raw_mark': forms.NumberInput(attrs={'step': '0.5', 'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        self.assessment = kwargs.pop('assessment', None)
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        raw_mark = cleaned_data.get('raw_mark')
        is_absent = cleaned_data.get('is_absent')

        if is_absent:
            cleaned_data['raw_mark'] = None
        elif raw_mark is not None and self.assessment:
            if raw_mark < Decimal('0'):
                raise ValidationError({'raw_mark': _('Score cannot be negative.')})
            if raw_mark > self.assessment.max_raw_marks:
                raise ValidationError({
                    'raw_mark': _(f'Score ({raw_mark}) exceeds maximum raw marks ({self.assessment.max_raw_marks}).')
                })
        return cleaned_data


class AttendanceRecordForm(TailwindFormMixin, forms.ModelForm):
    """Form to log student attendance meetings."""

    class Meta:
        model = AttendanceRecord
        fields = ['student', 'class_group', 'session', 'term', 'times_present', 'times_absent', 'total_meetings', 'notes']
        widgets = {
            'notes': forms.TextInput(attrs={'placeholder': _('Optional notes (e.g. Excused illness)')}),
            'times_present': forms.NumberInput(attrs={'min': '0'}),
            'times_absent': forms.NumberInput(attrs={'min': '0'}),
            'total_meetings': forms.NumberInput(attrs={'min': '0'}),
        }

    def __init__(self, *args, **kwargs):
        self.school = kwargs.pop('school', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if self.school:
            self.fields['session'].queryset = AcademicSession.objects.filter(school=self.school)
            self.fields['term'].queryset = Term.objects.filter(school=self.school)

            # Scoping based on user role (Teacher vs School Owner)
            from apps.schools.models import SchoolMembership, Role
            if self.user and hasattr(self.user, 'teacher_profile') and SchoolMembership.objects.filter(user=self.user, school=self.school, role=Role.TEACHER, is_active=True).exists():
                teacher_prof = self.user.teacher_profile
                assigned_groups = ClassGroup.objects.filter(
                    class_subjects__assignments__teacher=teacher_prof,
                    class_subjects__assignments__school=self.school,
                    class_subjects__assignments__is_active=True,
                    is_active=True,
                ).distinct()
                self.fields['class_group'].queryset = assigned_groups
                self.fields['student'].queryset = StudentProfile.objects.filter(
                    school=self.school,
                    enrollments__class_group__in=assigned_groups,
                    enrollments__is_active=True,
                ).distinct()
            else:
                self.fields['class_group'].queryset = ClassGroup.objects.filter(school=self.school, is_active=True)
                self.fields['student'].queryset = StudentProfile.objects.filter(school=self.school)

    def clean(self):
        cleaned_data = super().clean()
        present = cleaned_data.get('times_present')
        absent = cleaned_data.get('times_absent')
        total = cleaned_data.get('total_meetings')
        class_group = cleaned_data.get('class_group')
        student = cleaned_data.get('student')
        session = cleaned_data.get('session')

        if present is not None and present < 0:
            raise ValidationError({'times_present': _('Times present cannot be negative.')})
        if absent is not None and absent < 0:
            raise ValidationError({'times_absent': _('Times absent cannot be negative.')})
        if total is not None and total < 0:
            raise ValidationError({'total_meetings': _('Total meetings cannot be negative.')})

        if present is not None and absent is not None and total is not None:
            if present + absent > total:
                raise ValidationError({
                    'total_meetings': _(f'Total meetings ({total}) cannot be less than present ({present}) plus absent ({absent}).')
                })

        # Verify teacher authorization for the class group
        if self.user and class_group:
            from apps.schools.models import Role, SchoolMembership
            is_owner = SchoolMembership.objects.filter(user=self.user, school=self.school, role=Role.SCHOOL_OWNER, is_active=True).exists()
            if not is_owner and not self.user.is_superuser:
                teacher_prof = getattr(self.user, 'teacher_profile', None)
                if not teacher_prof:
                    raise ValidationError(_('You do not have a teacher profile.'))
                is_assigned = ClassGroup.objects.filter(
                    pk=class_group.pk,
                    class_subjects__assignments__teacher=teacher_prof,
                    class_subjects__assignments__school=self.school,
                    class_subjects__assignments__is_active=True,
                ).exists()
                if not is_assigned:
                    raise ValidationError({'class_group': _('You are not assigned to teach this class group.')})

        # Verify student enrollment in the selected class group and session
        if student and class_group and session and self.school:
            from apps.academics.models import StudentEnrollment
            if not StudentEnrollment.objects.filter(
                school=self.school,
                student=student,
                class_group=class_group,
                session=session,
                is_active=True,
            ).exists():
                raise ValidationError({
                    'student': _(f'Student is not actively enrolled in {class_group.get_full_name()} for session {session.name}.')
                })

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.school:
            instance.school = self.school
        if self.user and not instance.recorded_by:
            instance.recorded_by = self.user
        if commit:
            instance.save()
        return instance

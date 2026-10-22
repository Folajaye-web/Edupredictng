"""
Forms for Academic Curriculum, Classes, Subjects, Enrolments, and Teacher Assignments
"""

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from .models import (
    AcademicSession,
    Term,
    ClassLevel,
    ClassGroup,
    Subject,
    ClassSubject,
    StudentEnrollment,
    TeacherAssignment,
)
from apps.schools.models import StudentProfile, TeacherProfile


class AcademicSessionForm(forms.ModelForm):
    """Form to create or update an Academic Session for a school."""

    class Meta:
        model = AcademicSession
        fields = ['name', 'start_date', 'end_date', 'is_current']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'placeholder': 'e.g. 2025/2026'}),
            'start_date': forms.DateInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'type': 'date'}),
            'is_current': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = AcademicSession.objects.filter(school=self.school, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(_('An academic session with this name already exists in your school.'))
        return name

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')
        if start and end and start >= end:
            self.add_error('end_date', _('End date must be after the start date.'))
        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
            if instance.is_current:
                instance.set_as_current()
        return instance


class TermForm(forms.ModelForm):
    """Form to create or update an Academic Term within a Session."""

    class Meta:
        model = Term
        fields = ['session', 'name', 'term_number', 'start_date', 'end_date', 'is_current']
        widgets = {
            'session': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'name': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'placeholder': 'e.g. First Term, Second Term, Fall Semester'}),
            'term_number': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'min': 1, 'max': 10}),
            'start_date': forms.DateInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'type': 'date'}),
            'end_date': forms.DateInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'type': 'date'}),
            'is_current': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)
        # Strictly scope session queryset to the active school
        self.fields['session'].queryset = AcademicSession.objects.for_school(self.school)

    def clean(self):
        cleaned_data = super().clean()
        session = cleaned_data.get('session')
        term_number = cleaned_data.get('term_number')
        name = cleaned_data.get('name')
        start = cleaned_data.get('start_date')
        end = cleaned_data.get('end_date')

        if session:
            # Tenant integrity check
            if session.school_id != self.school.id:
                raise ValidationError(_('Unauthorized session selection.'))

            if term_number:
                qs_num = Term.objects.filter(session=session, term_number=term_number)
                if self.instance.pk:
                    qs_num = qs_num.exclude(pk=self.instance.pk)
                if qs_num.exists():
                    self.add_error('term_number', _(f'Term sequence {term_number} already exists in this session.'))

            if name:
                qs_name = Term.objects.filter(session=session, name__iexact=name.strip())
                if self.instance.pk:
                    qs_name = qs_name.exclude(pk=self.instance.pk)
                if qs_name.exists():
                    self.add_error('name', _(f'A term named "{name}" already exists in this session.'))

        if start and end and start >= end:
            self.add_error('end_date', _('Term end date must be after the start date.'))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
            if instance.is_current:
                instance.set_as_current()
        return instance


class ClassLevelForm(forms.ModelForm):
    """Form to create or update an educational stage/class level."""

    class Meta:
        model = ClassLevel
        fields = ['name', 'order_rank']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'placeholder': 'e.g. Primary 1, JSS 1, Grade 7'}),
            'order_rank': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'min': 1}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)

    def clean_name(self):
        name = self.cleaned_data['name'].strip()
        qs = ClassLevel.objects.filter(school=self.school, name__iexact=name)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(_('A class level with this name already exists in your school.'))
        return name

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance


class ClassGroupForm(forms.ModelForm):
    """Form to create or update a class group/stream within a class level."""

    class Meta:
        model = ClassGroup
        fields = ['class_level', 'name']
        widgets = {
            'class_level': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'name': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'placeholder': 'e.g. Gold, Blue, Stream A'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)
        self.fields['class_level'].queryset = ClassLevel.objects.for_school(self.school).filter(is_active=True)

    def clean(self):
        cleaned_data = super().clean()
        class_level = cleaned_data.get('class_level')
        name = cleaned_data.get('name')

        if class_level and name:
            if class_level.school_id != self.school.id:
                raise ValidationError(_('Invalid class level selected.'))

            qs = ClassGroup.objects.filter(class_level=class_level, name__iexact=name.strip())
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                self.add_error('name', _(f'Group "{name}" already exists in {class_level.name}.'))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance


class SubjectForm(forms.ModelForm):
    """Form to create or update a subject in the school catalogue."""

    class Meta:
        model = Subject
        fields = ['name', 'code', 'is_active']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500', 'placeholder': 'e.g. Mathematics, English Language'}),
            'code': forms.TextInput(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500 uppercase', 'placeholder': 'e.g. MTH, ENG'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)

    def clean_code(self):
        code = self.cleaned_data['code'].strip().upper()
        qs = Subject.objects.filter(school=self.school, code=code)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError(_('A subject with this code already exists in your school.'))
        return code

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance


class ClassSubjectForm(forms.ModelForm):
    """Form to associate a class group with an active subject."""

    class Meta:
        model = ClassSubject
        fields = ['class_group', 'subject']
        widgets = {
            'class_group': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'subject': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)
        self.fields['class_group'].queryset = ClassGroup.objects.for_school(self.school).filter(is_active=True).select_related('class_level')
        self.fields['subject'].queryset = Subject.objects.for_school(self.school).filter(is_active=True)

    def clean(self):
        cleaned_data = super().clean()
        class_group = cleaned_data.get('class_group')
        subject = cleaned_data.get('subject')

        if class_group and subject:
            if class_group.school_id != self.school.id or subject.school_id != self.school.id:
                raise ValidationError(_('Invalid class group or subject selection.'))

            qs = ClassSubject.objects.filter(class_group=class_group, subject=subject)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(_(f'{subject.name} is already assigned to {class_group.get_full_name()}.'))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance


class StudentEnrollmentForm(forms.ModelForm):
    """Form to enroll a student in a class group for an academic session."""

    class Meta:
        model = StudentEnrollment
        fields = ['student', 'session', 'class_group']
        widgets = {
            'student': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'session': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'class_group': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)
        self.fields['student'].queryset = StudentProfile.objects.for_school(self.school).select_related('user')
        self.fields['session'].queryset = AcademicSession.objects.for_school(self.school)
        self.fields['class_group'].queryset = ClassGroup.objects.for_school(self.school).filter(is_active=True).select_related('class_level')

    def clean(self):
        cleaned_data = super().clean()
        student = cleaned_data.get('student')
        session = cleaned_data.get('session')
        class_group = cleaned_data.get('class_group')

        if student and session and class_group:
            # Tenant cross-boundary check
            if student.school_id != self.school.id or session.school_id != self.school.id or class_group.school_id != self.school.id:
                raise ValidationError(_('Security error: Cross-school object assignment attempted.'))

            # Prevent duplicate active enrollment in the same session
            qs = StudentEnrollment.objects.filter(student=student, session=session, is_active=True)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                existing = qs.first()
                raise ValidationError(_(f'{student.user.get_full_name()} is already actively enrolled in {existing.class_group.get_full_name()} for {session.name}.'))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance


class TeacherAssignmentForm(forms.ModelForm):
    """Form to assign a teacher to teach a ClassSubject during a session."""

    class Meta:
        model = TeacherAssignment
        fields = ['teacher', 'class_subject', 'session']
        widgets = {
            'teacher': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'class_subject': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
            'session': forms.Select(attrs={'class': 'w-full px-3 py-2 rounded-lg border border-slate-300 text-sm focus:ring-2 focus:ring-indigo-500'}),
        }

    def __init__(self, school, *args, **kwargs):
        self.school = school
        super().__init__(*args, **kwargs)
        self.fields['teacher'].queryset = TeacherProfile.objects.for_school(self.school).select_related('user')
        self.fields['class_subject'].queryset = ClassSubject.objects.for_school(self.school).filter(is_active=True).select_related('class_group__class_level', 'subject')
        self.fields['session'].queryset = AcademicSession.objects.for_school(self.school)

    def clean(self):
        cleaned_data = super().clean()
        teacher = cleaned_data.get('teacher')
        class_subject = cleaned_data.get('class_subject')
        session = cleaned_data.get('session')

        if teacher and class_subject and session:
            # Cross-school security check
            if teacher.school_id != self.school.id or class_subject.school_id != self.school.id or session.school_id != self.school.id:
                raise ValidationError(_('Security error: Cross-school teacher assignment attempted.'))

            # Prevent duplicate active assignment
            qs = TeacherAssignment.objects.filter(teacher=teacher, class_subject=class_subject, session=session, is_active=True)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise ValidationError(_(f'{teacher.user.get_full_name()} is already assigned to teach {class_subject} in {session.name}.'))

        return cleaned_data

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.school = self.school
        if commit:
            instance.save()
        return instance

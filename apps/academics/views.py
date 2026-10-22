"""
Views for Academic Structure: Sessions, Terms, Classes, Subjects, Enrolments, and Assignments
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from apps.schools.permissions import school_owner_required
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
from .forms import (
    AcademicSessionForm,
    TermForm,
    ClassLevelForm,
    ClassGroupForm,
    SubjectForm,
    ClassSubjectForm,
    StudentEnrollmentForm,
    TeacherAssignmentForm,
)


@school_owner_required
def sessions_view(request):
    """
    Manage academic sessions and configure terms within sessions.
    Strictly scoped to request.active_school.
    """
    school = request.active_school

    if request.method == 'POST':
        action = request.POST.get('action', 'add_session')
        if action == 'add_session':
            session_form = AcademicSessionForm(school=school, data=request.POST)
            term_form = TermForm(school=school)
            if session_form.is_valid():
                session = session_form.save()
                messages.success(request, _(f'Academic session "{session.name}" created successfully.'))
                return redirect('academics:sessions')
        elif action == 'add_term':
            term_form = TermForm(school=school, data=request.POST)
            session_form = AcademicSessionForm(school=school)
            if term_form.is_valid():
                term = term_form.save()
                messages.success(request, _(f'Term "{term.name}" added to session {term.session.name}.'))
                return redirect('academics:sessions')
        else:
            session_form = AcademicSessionForm(school=school)
            term_form = TermForm(school=school)
    else:
        session_form = AcademicSessionForm(school=school)
        term_form = TermForm(school=school)

    sessions = (
        AcademicSession.objects.for_school(school)
        .prefetch_related('terms')
        .order_by('-start_date')
    )

    context = {
        'school': school,
        'sessions': sessions,
        'session_form': session_form,
        'term_form': term_form,
        'page_title': f"Academic Sessions & Terms - {school.name}",
    }
    return render(request, 'academics/sessions.html', context)


@school_owner_required
@require_POST
def session_set_current_view(request, session_id):
    """Mark an academic session as current for the active school."""
    session = get_object_or_404(AcademicSession, pk=session_id, school=request.active_school)
    session.set_as_current()
    messages.success(request, _(f'Session "{session.name}" is now marked as current.'))
    return redirect('academics:sessions')


@school_owner_required
@require_POST
def term_set_current_view(request, term_id):
    """Mark a term as current for the active school."""
    term = get_object_or_404(Term, pk=term_id, school=request.active_school)
    term.set_as_current()
    messages.success(request, _(f'Term "{term.name}" ({term.session.name}) is now marked as current.'))
    return redirect('academics:sessions')


@school_owner_required
def classes_view(request):
    """
    Manage class levels (e.g. Primary 1, JSS 1) and streams/groups (e.g. Gold, Blue).
    Strictly scoped to request.active_school.
    """
    school = request.active_school

    if request.method == 'POST':
        action = request.POST.get('action', 'add_level')
        if action == 'add_level':
            level_form = ClassLevelForm(school=school, data=request.POST)
            group_form = ClassGroupForm(school=school)
            if level_form.is_valid():
                level = level_form.save()
                messages.success(request, _(f'Class Level "{level.name}" added successfully.'))
                return redirect('academics:classes')
        elif action == 'add_group':
            group_form = ClassGroupForm(school=school, data=request.POST)
            level_form = ClassLevelForm(school=school)
            if group_form.is_valid():
                group = group_form.save()
                messages.success(request, _(f'Stream/Group "{group.get_full_name()}" added successfully.'))
                return redirect('academics:classes')
        else:
            level_form = ClassLevelForm(school=school)
            group_form = ClassGroupForm(school=school)
    else:
        level_form = ClassLevelForm(school=school)
        group_form = ClassGroupForm(school=school)

    class_levels = (
        ClassLevel.objects.for_school(school)
        .prefetch_related('groups')
        .order_by('order_rank', 'name')
    )

    context = {
        'school': school,
        'class_levels': class_levels,
        'level_form': level_form,
        'group_form': group_form,
        'page_title': f"Class Levels & Groups - {school.name}",
    }
    return render(request, 'academics/classes.html', context)


@school_owner_required
def subjects_view(request):
    """
    Manage school subject catalogue and associate subjects with class groups.
    Strictly scoped to request.active_school.
    """
    school = request.active_school

    if request.method == 'POST':
        action = request.POST.get('action', 'add_subject')
        if action == 'add_subject':
            subject_form = SubjectForm(school=school, data=request.POST)
            class_subject_form = ClassSubjectForm(school=school)
            if subject_form.is_valid():
                subject = subject_form.save()
                messages.success(request, _(f'Subject "{subject.name}" ({subject.code}) registered successfully.'))
                return redirect('academics:subjects')
        elif action == 'add_class_subject':
            class_subject_form = ClassSubjectForm(school=school, data=request.POST)
            subject_form = SubjectForm(school=school)
            if class_subject_form.is_valid():
                cs = class_subject_form.save()
                messages.success(request, _(f'Subject "{cs.subject.name}" linked to {cs.class_group.get_full_name()}.'))
                return redirect('academics:subjects')
        else:
            subject_form = SubjectForm(school=school)
            class_subject_form = ClassSubjectForm(school=school)
    else:
        subject_form = SubjectForm(school=school)
        class_subject_form = ClassSubjectForm(school=school)

    subjects = Subject.objects.for_school(school).order_by('name')
    class_subjects = (
        ClassSubject.objects.for_school(school)
        .select_related('class_group__class_level', 'subject')
        .order_by('class_group__class_level__order_rank', 'class_group__name', 'subject__name')
    )

    context = {
        'school': school,
        'subjects': subjects,
        'class_subjects': class_subjects,
        'subject_form': subject_form,
        'class_subject_form': class_subject_form,
        'page_title': f"Subjects Catalogue - {school.name}",
    }
    return render(request, 'academics/subjects.html', context)


@school_owner_required
@require_POST
def subject_toggle_view(request, subject_id):
    """Activate or deactivate a subject in the school catalogue."""
    subject = get_object_or_404(Subject, pk=subject_id, school=request.active_school)
    subject.is_active = not subject.is_active
    subject.save(update_fields=['is_active', 'updated_at'])
    status_str = "activated" if subject.is_active else "deactivated"
    messages.success(request, _(f'Subject "{subject.name}" has been {status_str}.'))
    return redirect('academics:subjects')


@school_owner_required
def enrollments_view(request):
    """
    Manage student session enrollments.
    Enrolls existing student accounts into class groups for a specific session.
    """
    school = request.active_school

    if request.method == 'POST':
        form = StudentEnrollmentForm(school=school, data=request.POST)
        if form.is_valid():
            enrollment = form.save()
            messages.success(
                request,
                _(f'Student {enrollment.student.user.get_full_name()} enrolled in {enrollment.class_group.get_full_name()} for {enrollment.session.name}.'),
            )
            return redirect('academics:enrollments')
    else:
        form = StudentEnrollmentForm(school=school)

    enrollments = (
        StudentEnrollment.objects.for_school(school)
        .select_related('student__user', 'session', 'class_group__class_level')
        .order_by('-session__start_date', 'class_group__class_level__order_rank', 'student__admission_number')
    )

    context = {
        'school': school,
        'enrollments': enrollments,
        'form': form,
        'page_title': f"Student Enrolment - {school.name}",
    }
    return render(request, 'academics/enrollments.html', context)


@school_owner_required
def teacher_assignments_view(request):
    """
    Manage teacher assignments to specific class subjects during an academic session.
    """
    school = request.active_school

    if request.method == 'POST':
        form = TeacherAssignmentForm(school=school, data=request.POST)
        if form.is_valid():
            assignment = form.save()
            messages.success(
                request,
                _(f'Teacher {assignment.teacher.user.get_full_name()} assigned to {assignment.class_subject} for {assignment.session.name}.'),
            )
            return redirect('academics:assignments')
    else:
        form = TeacherAssignmentForm(school=school)

    assignments = (
        TeacherAssignment.objects.for_school(school)
        .select_related('teacher__user', 'class_subject__class_group__class_level', 'class_subject__subject', 'session')
        .order_by('-session__start_date', 'class_subject__class_group__class_level__order_rank', 'class_subject__subject__name')
    )

    context = {
        'school': school,
        'assignments': assignments,
        'form': form,
        'page_title': f"Teacher Assignments - {school.name}",
    }
    return render(request, 'academics/assignments.html', context)

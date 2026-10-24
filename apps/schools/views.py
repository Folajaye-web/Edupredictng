"""
Views for Multi-School Management, Dashboard Dispatch, and Role-Based Dashboards
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from .models import School, SchoolMembership, Role, TeacherProfile, StudentProfile
from .forms import SchoolRegistrationForm, TeacherCreationForm, StudentCreationForm
from .permissions import (
    get_user_primary_membership,
    school_owner_required,
    teacher_required,
    student_required,
    super_admin_required,
)


@login_required
def dashboard_dispatch_view(request):
    """
    Intelligent routing hub dispatching authenticated users to their authorized role dashboard.
    """
    membership = get_user_primary_membership(request.user)

    if not membership:
        if request.user.is_superuser:
            return redirect('schools:super_admin_dashboard')
        messages.warning(request, _('Your account is not linked to any active school membership.'))
        return redirect('accounts:profile')

    if membership.role == Role.SUPER_ADMIN:
        return redirect('schools:super_admin_dashboard')
    elif membership.role == Role.SCHOOL_OWNER:
        return redirect('schools:owner_dashboard')
    elif membership.role == Role.TEACHER:
        return redirect('schools:teacher_dashboard')
    elif membership.role == Role.STUDENT:
        return redirect('schools:student_dashboard')

    return redirect('accounts:profile')


def school_register_view(request):
    """
    Public registration endpoint for new school owners to register their institution.
    """
    if request.user.is_authenticated:
        return redirect('schools:dashboard_dispatch')

    if request.method == 'POST':
        form = SchoolRegistrationForm(request.POST)
        if form.is_valid():
            school, owner_user = form.save()
            login(request, owner_user)
            messages.success(
                request,
                _(f'Congratulations! {school.name} ({school.code}) has been registered successfully.'),
            )
            return redirect('schools:owner_dashboard')
    else:
        form = SchoolRegistrationForm()

    context = {
        'form': form,
        'page_title': 'Register School - EduPredict',
    }
    return render(request, 'schools/register.html', context)


# ==========================================
# DASHBOARD C: SCHOOL OWNER VIEWS
# ==========================================

@school_owner_required
def owner_dashboard_view(request):
    """
    School Owner overview dashboard showing institutional metrics and quick actions.
    Strictly isolated to request.active_school.
    """
    from apps.grading.models import SubjectResultSubmission, ResultStatus

    school = request.active_school

    teachers_count = TeacherProfile.objects.for_school(school).count()
    students_count = StudentProfile.objects.for_school(school).count()

    # Submissions awaiting owner approval
    pending_submissions_count = SubjectResultSubmission.objects.filter(
        school=school,
        status=ResultStatus.SUBMITTED,
    ).count()
    published_submissions_count = SubjectResultSubmission.objects.filter(
        school=school,
        status=ResultStatus.PUBLISHED,
    ).count()

    context = {
        'school': school,
        'teachers_count': teachers_count,
        'students_count': students_count,
        'pending_submissions_count': pending_submissions_count,
        'published_submissions_count': published_submissions_count,
        'page_title': f"{school.name} - Owner Dashboard",
    }
    return render(request, 'dashboards/school_owner/dashboard.html', context)


@school_owner_required
def owner_teachers_view(request):
    """
    Manage school teachers. Allows listing existing teachers and onboarding new staff.
    Guaranteed server-side scoping to request.active_school.
    """
    school = request.active_school

    if request.method == 'POST':
        form = TeacherCreationForm(school=school, data=request.POST)
        if form.is_valid():
            user, profile = form.save()
            messages.success(request, _(f'Teacher {user.get_full_name()} ({profile.staff_id}) added successfully.'))
            return redirect('schools:owner_teachers')
    else:
        form = TeacherCreationForm(school=school)

    teachers = TeacherProfile.objects.for_school(school).select_related('user').order_by('staff_id')

    context = {
        'school': school,
        'teachers': teachers,
        'form': form,
        'page_title': f"Manage Teachers - {school.name}",
    }
    return render(request, 'dashboards/school_owner/teachers.html', context)


@school_owner_required
def owner_students_view(request):
    """
    Manage school students. Allows listing existing students and enrolling new students.
    Guaranteed server-side scoping to request.active_school.
    """
    school = request.active_school

    if request.method == 'POST':
        form = StudentCreationForm(school=school, data=request.POST)
        if form.is_valid():
            user, profile = form.save()
            messages.success(request, _(f'Student {user.get_full_name()} ({profile.admission_number}) added successfully.'))
            return redirect('schools:owner_students')
    else:
        form = StudentCreationForm(school=school)

    students = StudentProfile.objects.for_school(school).select_related('user').order_by('admission_number')

    context = {
        'school': school,
        'students': students,
        'form': form,
        'page_title': f"Manage Students - {school.name}",
    }
    return render(request, 'dashboards/school_owner/students.html', context)


# ==========================================
# DASHBOARD B: TEACHER VIEWS
# ==========================================

@teacher_required
def teacher_dashboard_view(request):
    """
    Teacher personal dashboard displaying assigned school context, active status,
    assigned subjects, and results submission status.
    """
    from apps.grading.models import SubjectResultSubmission, ResultStatus
    from apps.academics.models import TeacherAssignment

    school = request.active_school

    # Gracefully retrieve or initialize TeacherProfile for the user
    profile = TeacherProfile.objects.filter(user=request.user, school=school).first()
    if not profile:
        profile = TeacherProfile.objects.filter(user=request.user).first()
    if not profile:
        staff_id = f"TCH-{request.user.id:04d}"
        profile, _ = TeacherProfile.objects.get_or_create(
            user=request.user,
            defaults={
                'school': school,
                'staff_id': staff_id,
                'qualification': "Registered Teaching Staff",
            }
        )

    # Fetch active teaching assignments directly
    teacher_assignments = list(
        TeacherAssignment.objects.filter(
            teacher=profile,
            is_active=True,
        ).select_related('class_subject__subject', 'class_subject__class_group__class_level')
    )
    assigned_cs_ids = [a.class_subject_id for a in teacher_assignments if a.class_subject_id]

    teacher_pending_count = 0
    teacher_rejected_count = 0
    teacher_published_count = 0
    recent_submissions = []

    if assigned_cs_ids:
        try:
            # Query submissions using class_subject_id__in (fast, index-friendly, no complex distinct join)
            submissions_qs = SubjectResultSubmission.objects.filter(
                school=school,
                class_subject_id__in=assigned_cs_ids,
            )
            teacher_pending_count = submissions_qs.filter(status=ResultStatus.SUBMITTED).count()
            teacher_rejected_count = submissions_qs.filter(status=ResultStatus.REJECTED).count()
            teacher_published_count = submissions_qs.filter(status=ResultStatus.PUBLISHED).count()
            recent_submissions = list(
                submissions_qs.select_related(
                    'class_subject__subject',
                    'class_subject__class_group',
                    'session',
                    'term',
                ).order_by('-updated_at')[:5]
            )
        except Exception as exc:
            # Defensive fallback to ensure dashboard always renders reliably
            print(f"[Teacher Dashboard] Notice querying submissions: {exc}")

    context = {
        'school': school,
        'profile': profile,
        'assignments': teacher_assignments,
        'assignments_count': len(teacher_assignments),
        'teacher_pending_count': teacher_pending_count,
        'teacher_rejected_count': teacher_rejected_count,
        'teacher_published_count': teacher_published_count,
        'recent_submissions': recent_submissions,
        'page_title': f"Teacher Dashboard - {request.user.get_full_name()}",
    }
    return render(request, 'dashboards/teacher/dashboard.html', context)



@teacher_required
def teacher_students_view(request):
    """
    Teacher view to enroll and manage students belonging to their active school.
    Allows teachers to add new student accounts and view school students.
    """
    school = request.active_school

    if request.method == 'POST':
        form = StudentCreationForm(school=school, data=request.POST)
        if form.is_valid():
            user, profile = form.save()
            messages.success(request, _(f'Student {user.get_full_name()} ({profile.admission_number}) added successfully.'))
            return redirect('schools:teacher_students')
    else:
        form = StudentCreationForm(school=school)

    students = StudentProfile.objects.for_school(school).select_related('user').order_by('admission_number')

    context = {
        'school': school,
        'students': students,
        'form': form,
        'page_title': f"Manage Students - {school.name}",
    }
    return render(request, 'dashboards/teacher/students.html', context)


# ==========================================
# DASHBOARD A: STUDENT VIEWS
# ==========================================

@student_required
def student_dashboard_view(request):
    """
    Student personal dashboard displaying enrollment details, verified academic context,
    and official PUBLISHED results. Draft and unapproved results are strictly hidden.
    """
    from decimal import Decimal
    from apps.academics.models import AcademicSession, Term
    from apps.grading.models import FinalizedSubjectResult, ResultStatus, AttendanceRecord
    from apps.grading.services import round_decimal

    school = request.active_school
    profile = get_object_or_404(StudentProfile, user=request.user, school=school)

    # Current academic session & term
    current_session = AcademicSession.objects.filter(school=school, is_current=True).first()
    current_term = Term.objects.filter(school=school, session=current_session, is_current=True).first() if current_session else None

    # Strictly published results only
    published_results = FinalizedSubjectResult.objects.filter(
        school=school,
        student=profile,
        session=current_session,
        term=current_term,
        status=ResultStatus.PUBLISHED,
    ).select_related('class_subject__subject') if (current_session and current_term) else FinalizedSubjectResult.objects.none()

    term_average = None
    if published_results.exists():
        term_average = round_decimal(sum(r.final_score for r in published_results) / Decimal(str(published_results.count())), 2)

    attendance_record = AttendanceRecord.objects.filter(
        school=school,
        student=profile,
        session=current_session,
        term=current_term,
    ).first() if (current_session and current_term) else None

    context = {
        'school': school,
        'profile': profile,
        'current_session': current_session,
        'current_term': current_term,
        'published_results': published_results,
        'term_average': term_average,
        'attendance_record': attendance_record,
        'page_title': f"Student Dashboard - {request.user.get_full_name()}",
    }
    return render(request, 'dashboards/student/dashboard.html', context)


# ==========================================
# DASHBOARD D: SUPER ADMIN VIEWS
# ==========================================

@super_admin_required
def super_admin_dashboard_view(request):
    """
    Platform oversight dashboard.
    Enables Super Admin to monitor institutional tenants and configure platform access,
    without routine exposure to detailed student academic records.
    """
    schools = School.objects.all().order_by('-created_at')

    total_schools = schools.count()
    active_schools = schools.filter(is_active=True).count()
    suspended_schools = schools.filter(is_active=False).count()

    context = {
        'schools': schools,
        'total_schools': total_schools,
        'active_schools': active_schools,
        'suspended_schools': suspended_schools,
        'page_title': 'Super Admin - Platform School Governance',
    }
    return render(request, 'dashboards/super_admin/dashboard.html', context)


@super_admin_required
@require_POST
def super_admin_toggle_school_status_view(request, school_id):
    """
    Super Admin action to suspend or reactivate school access.
    Suspending a school blocks all member access immediately without deleting institutional records.
    """
    school = get_object_or_404(School, pk=school_id)
    school.is_active = not school.is_active
    school.save(update_fields=['is_active', 'updated_at'])

    status_str = "activated" if school.is_active else "suspended"
    messages.success(request, _(f'School "{school.name}" has been {status_str} successfully.'))
    return redirect('schools:super_admin_dashboard')

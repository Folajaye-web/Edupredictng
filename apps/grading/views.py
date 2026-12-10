"""
Views for Grading Schemes, Assessments, Student Scores, and Term Calculations
"""

from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.db.models import Q

from apps.schools.models import Role, StudentProfile, TeacherProfile
from apps.schools.permissions import (
    school_owner_required,
    owner_or_teacher_required,
    student_required,
    get_user_active_school,
    get_user_primary_membership,
    is_super_admin,
)
from apps.grading.analytics import (
    get_school_overview_analytics,
    get_class_and_subject_breakdown_analytics,
    get_teacher_performance_analytics,
    get_student_academic_history,
    TEACHER_REPORTING_DISCLAIMER,
    COMPARATIVE_LOWER_DISCLAIMER,
)
from apps.academics.models import (
    ClassSubject,
    AcademicSession,
    Term,
    ClassGroup,
    StudentEnrollment,
    TeacherAssignment,
    Subject,
)
from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    Assessment,
    StudentScore,
    AttendanceRecord,
    FinalizedSubjectResult,
    SubjectResultSubmission,
    ResultStatus,
    ResultAuditLog,
)
from apps.grading.forms import (
    GradingSchemeForm,
    AssessmentComponentForm,
    GradeBandForm,
    AssessmentForm,
    AttendanceRecordForm,
)
from apps.grading.services import (
    validate_scheme_weights,
    validate_ca_allocation,
    calculate_student_term_scores,
    CalculationError,
    normalize_percentage,
    calculate_weighted_contribution,
    calculate_attendance_percentage,
    calculate_attendance_contribution,
    round_decimal,
    validate_results_submission_eligibility,
    submit_subject_results,
    approve_subject_results,
    reject_subject_results,
    publish_subject_results,
    reopen_subject_results_for_correction,
)


@school_owner_required
def schemes_list_view(request):
    """Lists and creates versioned Grading Schemes for the school."""
    school = request.active_school
    schemes = GradingScheme.objects.filter(school=school).prefetch_related('components', 'grade_bands')

    if request.method == 'POST':
        form = GradingSchemeForm(request.POST, school=school)
        if form.is_valid():
            new_scheme = form.save()
            messages.success(request, _(f"Grading Scheme '{new_scheme.name}' (Version {new_scheme.version}) created."))
            return redirect('grading:scheme_detail', pk=new_scheme.pk)
        else:
            messages.error(request, _('Please correct the errors in the form.'))
    else:
        form = GradingSchemeForm(school=school)

    context = {
        'school': school,
        'schemes': schemes,
        'form': form,
    }
    return render(request, 'grading/schemes.html', context)


@school_owner_required
def scheme_detail_view(request, pk):
    """Detailed view for a specific Grading Scheme version."""
    school = request.active_school
    scheme = get_object_or_404(GradingScheme, pk=pk, school=school)

    component_form = AssessmentComponentForm(scheme=scheme, school=school)
    grade_band_form = GradeBandForm(scheme=scheme, school=school)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_component':
            component_form = AssessmentComponentForm(request.POST, scheme=scheme, school=school)
            if component_form.is_valid():
                comp = component_form.save()
                messages.success(request, _(f"Component '{comp.name}' ({comp.weight_percentage}%) added."))
                return redirect('grading:scheme_detail', pk=scheme.pk)
            else:
                messages.error(request, _('Failed to add component. Check errors below.'))

        elif action == 'add_grade_band':
            grade_band_form = GradeBandForm(request.POST, scheme=scheme, school=school)
            if grade_band_form.is_valid():
                band = grade_band_form.save()
                messages.success(request, _(f"Grade Band '{band.grade_letter}' ({band.min_score}% - {band.max_score}%) added."))
                return redirect('grading:scheme_detail', pk=scheme.pk)
            else:
                messages.error(request, _('Failed to add grade band. Check errors below.'))

        elif action == 'clone_new_version':
            new_version = scheme.create_new_version()
            messages.success(request, _(f"New Version {new_version.version} created for '{scheme.name}'. Historical version {scheme.version} is preserved."))
            return redirect('grading:scheme_detail', pk=new_version.pk)

        elif action == 'toggle_attendance':
            enable = request.POST.get('enable_attendance') == 'true'
            try:
                if enable:
                    scheme.restore_attendance()
                    messages.success(request, _("Attendance grading restored. Original component weights reinstated."))
                else:
                    scheme.disable_attendance()
                    messages.success(request, _("Attendance grading disabled. Remaining component weights proportionally redistributed to sum to 100.00%."))
            except CalculationError as e:
                messages.error(request, _(f"Redistribution error: {str(e)}"))
            return redirect('grading:scheme_detail', pk=scheme.pk)

    # Component weights audit
    components_data = scheme.get_components_data()
    is_valid_weights, total_weight, weight_msg = validate_scheme_weights(components_data)
    is_valid_ca, ca_total, ca_msg = validate_ca_allocation(components_data)

    context = {
        'school': school,
        'scheme': scheme,
        'components': scheme.components.all().order_by('order', 'id'),
        'grade_bands': scheme.grade_bands.all().order_by('-min_score'),
        'component_form': component_form,
        'grade_band_form': grade_band_form,
        'is_valid_weights': is_valid_weights,
        'total_weight': total_weight,
        'weight_msg': weight_msg,
        'is_valid_ca': is_valid_ca,
        'ca_total': ca_total,
        'ca_msg': ca_msg,
    }
    return render(request, 'grading/scheme_detail.html', context)


@owner_or_teacher_required
def assessments_list_view(request):
    """Lists assessments and allows creating new tests/exams."""
    school = request.active_school

    assessments = Assessment.objects.filter(school=school).select_related(
        'class_subject__class_group__class_level',
        'class_subject__subject',
        'session',
        'term',
        'component__scheme',
    )

    # If teacher, filter assessments to subjects they are assigned to
    if request.active_membership.role == Role.TEACHER:
        teacher_profile = TeacherProfile.objects.filter(user=request.user, school=school).first()
        if teacher_profile:
            assigned_class_subjects = teacher_profile.assignments.filter(
                is_active=True
            ).values_list('class_subject_id', flat=True)
            assessments = assessments.filter(class_subject_id__in=assigned_class_subjects)
        else:
            assessments = assessments.none()

    teacher_cs_ids = None
    if request.active_membership.role == Role.TEACHER:
        teacher_profile = TeacherProfile.objects.filter(user=request.user, school=school).first()
        teacher_cs_ids = list(
            teacher_profile.assignments.filter(is_active=True).values_list('class_subject_id', flat=True)
        ) if teacher_profile else []

    if request.method == 'POST':
        form = AssessmentForm(request.POST, school=school)
        if teacher_cs_ids is not None:
            form.fields['class_subject'].queryset = form.fields['class_subject'].queryset.filter(id__in=teacher_cs_ids)
        if form.is_valid():
            assessment = form.save()
            messages.success(request, _(f"Assessment '{assessment.title}' created successfully."))
            return redirect('grading:assessment_scores', pk=assessment.pk)
        else:
            messages.error(request, _('Could not create assessment. Please check form errors.'))
    else:
        form = AssessmentForm(school=school)
        if teacher_cs_ids is not None:
            form.fields['class_subject'].queryset = form.fields['class_subject'].queryset.filter(id__in=teacher_cs_ids)

    context = {
        'school': school,
        'assessments': assessments,
        'form': form,
    }
    return render(request, 'grading/assessments.html', context)


@owner_or_teacher_required
def assessment_scores_view(request, pk):
    """
    Mark entry sheet for a specific Assessment.
    Lists all enrolled students in the class group for that session.
    """
    school = request.active_school
    assessment = get_object_or_404(Assessment, pk=pk, school=school)

    # Teachers may only view / enter marks for class subjects they are assigned to
    if request.active_membership.role == Role.TEACHER:
        teacher_prof = TeacherProfile.objects.filter(user=request.user, school=school).first()
        if not teacher_prof or not TeacherAssignment.objects.filter(
            school=school,
            teacher=teacher_prof,
            class_subject=assessment.class_subject,
            is_active=True,
        ).exists():
            raise PermissionDenied("You are not assigned to this class subject.")

    class_group = assessment.class_subject.class_group

    # Active student enrollments for this class group and session
    enrollments = StudentEnrollment.objects.filter(
        school=school,
        class_group=class_group,
        session=assessment.session,
        is_active=True,
    ).select_related('student__user')

    existing_scores = {
        score.student_id: score
        for score in StudentScore.objects.filter(assessment=assessment)
    }

    if request.method == 'POST' and not assessment.is_finalized:
        updated_count = 0
        error_count = 0
        lock_message = None

        with transaction.atomic():
            for enrollment in enrollments:
                student = enrollment.student
                raw_input = request.POST.get(f'raw_mark_{student.id}', '').strip()
                absent_input = request.POST.get(f'absent_{student.id}') == 'on'

                score_obj = existing_scores.get(student.id)
                if not score_obj:
                    score_obj = StudentScore(
                        school=school,
                        assessment=assessment,
                        student=student,
                    )

                if absent_input:
                    score_obj.is_absent = True
                    score_obj.raw_mark = None
                elif raw_input:
                    try:
                        raw_decimal = Decimal(raw_input)
                    except (ArithmeticError, ValueError):
                        error_count += 1
                        continue
                    if not raw_decimal.is_finite() or raw_decimal < Decimal('0') or raw_decimal > assessment.max_raw_marks:
                        error_count += 1
                        continue
                    score_obj.raw_mark = raw_decimal
                    score_obj.is_absent = False
                else:
                    continue

                # Run model validation so the submission lock in StudentScore.clean()
                # (no edits once results are submitted/approved/published) is enforced.
                try:
                    score_obj.full_clean(exclude=['school', 'assessment', 'student'])
                except ValidationError as e:
                    error_count += 1
                    if lock_message is None and e.messages:
                        lock_message = e.messages[0]
                    continue
                score_obj.save()
                updated_count += 1

        if lock_message:
            messages.error(request, lock_message)
        elif error_count > 0:
            messages.warning(request, _(f"Saved {updated_count} scores, but {error_count} entries were invalid and skipped."))
        else:
            messages.success(request, _(f"All {updated_count} scores saved successfully."))

        return redirect('grading:assessment_scores', pk=assessment.pk)

    # Prepare student rows with existing scores and normalized calculation
    student_rows = []
    for enrollment in enrollments:
        student = enrollment.student
        score_obj = existing_scores.get(student.id)
        raw_mark = score_obj.raw_mark if score_obj else None
        is_absent = score_obj.is_absent if score_obj else False

        norm_pct = Decimal('0.00')
        weight_contrib = Decimal('0.00')
        if not is_absent and raw_mark is not None and assessment.max_raw_marks > 0:
            norm_pct = normalize_percentage(raw_mark, assessment.max_raw_marks)
            weight_contrib = calculate_weighted_contribution(norm_pct, assessment.component.weight_percentage)

        student_rows.append({
            'enrollment': enrollment,
            'student': student,
            'score': score_obj,
            'raw_mark': raw_mark,
            'is_absent': is_absent,
            'norm_pct': norm_pct,
            'weight_contrib': weight_contrib,
        })

    context = {
        'school': school,
        'assessment': assessment,
        'student_rows': student_rows,
        'max_marks': assessment.max_raw_marks,
    }
    return render(request, 'grading/assessment_scores.html', context)


@owner_or_teacher_required
def subject_results_sheet_view(request, class_subject_id):
    """
    Master term score calculation sheet for a ClassSubject.
    Centralizes numerical computations across all assessments, shows grade distribution,
    enforces teacher scoping, and drives the submission, approval, rejection, and publication workflow.
    """
    school = request.active_school
    class_subject = get_object_or_404(
        ClassSubject.objects.select_related('class_group__class_level', 'subject'),
        pk=class_subject_id,
        school=school
    )

    is_owner = (request.active_membership.role == Role.SCHOOL_OWNER) or request.user.is_superuser
    if not is_owner:
        teacher_prof = getattr(request.user, 'teacher_profile', None)
        if not teacher_prof or not TeacherAssignment.objects.filter(
            teacher=teacher_prof,
            class_subject=class_subject,
            school=school,
            is_active=True,
        ).exists():
            raise PermissionDenied("You are not authorized to view results for this subject.")

    # Retrieve current active session and term or selection from GET parameters
    session_id = request.GET.get('session')
    term_id = request.GET.get('term')

    sessions = AcademicSession.objects.filter(school=school)
    if session_id:
        selected_session = sessions.filter(pk=session_id).first()
    else:
        selected_session = sessions.filter(is_current=True).first() or sessions.first()

    terms = Term.objects.filter(school=school, session=selected_session) if selected_session else Term.objects.none()
    if term_id:
        selected_term = terms.filter(pk=term_id).first()
    else:
        selected_term = terms.filter(is_current=True).first() or terms.first()

    schemes = GradingScheme.objects.filter(school=school, is_active=True).prefetch_related('grade_bands', 'components')
    active_scheme = schemes.first()

    # Submission and Audit history
    submission = SubjectResultSubmission.objects.filter(
        school=school,
        class_subject=class_subject,
        session=selected_session,
        term=selected_term,
    ).first() if (selected_session and selected_term) else None

    audit_logs = submission.audit_logs.all().select_related('actor').order_by('-created_at') if submission else []

    # Assessments conducted for this class subject, session, and term
    assessments = Assessment.objects.filter(
        school=school,
        class_subject=class_subject,
        session=selected_session,
        term=selected_term,
    ).select_related('component') if (selected_session and selected_term) else Assessment.objects.none()

    # Check if attendance is active in the grading scheme
    attendance_comp = None
    if active_scheme and active_scheme.attendance_enabled:
        attendance_comp = active_scheme.components.filter(
            component_type=AssessmentComponent.COMPONENT_TYPE_ATTENDANCE,
            is_active=True,
        ).first()

    # Pre-fetch attendance records for all enrolled students
    attendance_records = {
        r.student_id: r
        for r in AttendanceRecord.objects.filter(
            school=school,
            class_group=class_subject.class_group,
            session=selected_session,
            term=selected_term,
        )
    } if (selected_session and selected_term) else {}

    # Enrolled students
    enrollments = StudentEnrollment.objects.filter(
        school=school,
        class_group=class_subject.class_group,
        session=selected_session,
        is_active=True,
    ).select_related('student__user') if selected_session else StudentEnrollment.objects.none()

    # Finalized results if locked
    finalized_results = {
        res.student_id: res
        for res in FinalizedSubjectResult.objects.filter(
            school=school,
            class_subject=class_subject,
            session=selected_session,
            term=selected_term,
        )
    } if (selected_session and selected_term) else {}

    grade_bands_data = active_scheme.get_grade_bands_data() if active_scheme else []

    # Calculate per student
    students_results = []
    is_submission_locked = bool(submission and submission.is_locked)

    for enrollment in enrollments:
        student = enrollment.student
        finalized_obj = finalized_results.get(student.id)

        if finalized_obj and is_submission_locked:
            # Historical finalized result is locked and preserved
            students_results.append({
                'student': student,
                'finalized': True,
                'ca_total': finalized_obj.ca_total,
                'exam_total': finalized_obj.exam_total,
                'attendance_total': finalized_obj.attendance_total,
                'final_score': finalized_obj.final_score,
                'grade_letter': finalized_obj.grade_letter,
                'grade_point': finalized_obj.grade_point,
                'remark': finalized_obj.remark,
                'scheme_version': finalized_obj.scheme_version_used,
            })
        else:
            # Live calculation using centralized service
            assessments_data = []
            for a in assessments:
                score = StudentScore.objects.filter(assessment=a, student=student).first()
                assessments_data.append({
                    'title': a.title,
                    'component_type': a.component.component_type,
                    'raw_mark': score.raw_mark if score else None,
                    'max_raw_marks': a.max_raw_marks,
                    'weight_percentage': a.component.weight_percentage,
                    'is_absent': score.is_absent if score else False,
                    'is_exempt': score.is_exempt if score else False,
                })

            # Add attendance component if attendance grading is enabled in the scheme
            if attendance_comp:
                att = attendance_records.get(student.id)
                if att and att.total_meetings > 0:
                    assessments_data.append({
                        'title': _('Attendance'),
                        'component_type': 'ATTENDANCE',
                        'raw_mark': Decimal(att.times_present),
                        'max_raw_marks': Decimal(att.total_meetings),
                        'weight_percentage': attendance_comp.weight_percentage,
                        'is_absent': False,
                        'is_exempt': False,
                    })
                else:
                    # Missing or unrecorded attendance blocks calculation
                    assessments_data.append({
                        'title': _('Attendance'),
                        'component_type': 'ATTENDANCE',
                        'raw_mark': None,
                        'max_raw_marks': Decimal('100.00'),
                        'weight_percentage': attendance_comp.weight_percentage,
                        'is_absent': False,
                        'is_exempt': False,
                    })

            calculated = calculate_student_term_scores(
                assessments_data,
                grade_bands_data,
                decimal_places=active_scheme.decimal_places if active_scheme else 2,
                rounding_rule=active_scheme.rounding_rule if active_scheme else 'ROUND_HALF_UP',
            )

            students_results.append({
                'student': student,
                'finalized': False,
                'ca_total': calculated['ca_total'],
                'exam_total': calculated['exam_total'],
                'attendance_total': calculated['attendance_total'],
                'final_score': calculated['final_score'],
                'grade_letter': calculated['grade_letter'],
                'grade_point': calculated['grade_point'],
                'remark': calculated['remark'],
                'breakdown': calculated['breakdown'],
                'scheme_version': active_scheme.version if active_scheme else 1,
            })

    # Validate eligibility for submission
    is_eligible, validation_errors, eligible_students = validate_results_submission_eligibility(
        school, class_subject, selected_session, selected_term, active_scheme
    ) if (selected_session and selected_term and active_scheme) else (False, [_("Active grading scheme, session, and term required.")], [])

    # Handle POST Actions
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'submit_results':
            # Teachers and owners can submit results
            try:
                sub = submit_subject_results(school, class_subject, selected_session, selected_term, request.user)
                messages.success(request, _("Results successfully submitted for School Owner review and locked from editing."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Submission failed: {msg}"))
            return redirect(request.get_full_path())

        elif action == 'approve_results':
            if not is_owner:
                raise PermissionDenied("Only School Owners are authorized to approve results.")
            try:
                sub = approve_subject_results(school, class_subject, selected_session, selected_term, request.user)
                messages.success(request, _("Results approved successfully. They are now ready for publication."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Approval failed: {msg}"))
            return redirect(request.get_full_path())

        elif action == 'reject_results':
            if not is_owner:
                raise PermissionDenied("Only School Owners are authorized to reject results.")
            reason = request.POST.get('rejection_reason', '').strip()
            if not reason:
                messages.error(request, _("A rejection reason is required to return results with feedback."))
                return redirect(request.get_full_path())
            try:
                sub = reject_subject_results(school, class_subject, selected_session, selected_term, request.user, reason=reason)
                messages.warning(request, _("Results rejected and returned to teacher with feedback."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Rejection failed: {msg}"))
            return redirect(request.get_full_path())

        elif action == 'publish_results':
            if not is_owner:
                raise PermissionDenied("Only School Owners are authorized to publish results.")
            try:
                sub = publish_subject_results(school, class_subject, selected_session, selected_term, request.user)
                messages.success(request, _("Results successfully published! Students can now view their official results."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Publication failed: {msg}"))
            return redirect(request.get_full_path())

        elif action == 'reopen_results':
            if not is_owner:
                raise PermissionDenied("Only School Owners are authorized to reopen results for correction.")
            reason = request.POST.get('reopen_reason', '').strip()
            if not reason:
                messages.error(request, _("A reason for reopening results is required."))
                return redirect(request.get_full_path())
            try:
                sub = reopen_subject_results_for_correction(school, class_subject, selected_session, selected_term, request.user, reason=reason)
                messages.info(request, _("Results reopened for correction. Teacher can now adjust marks and resubmit."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Reopen failed: {msg}"))
            return redirect(request.get_full_path())

        elif action == 'finalize_results':
            # Backward-compatible action for owner
            if not is_owner:
                raise PermissionDenied("Only School Owners are authorized to finalize or lock subject results.")
            try:
                # Submit first if draft, then approve and publish
                sub = submit_subject_results(school, class_subject, selected_session, selected_term, request.user)
                sub = approve_subject_results(school, class_subject, selected_session, selected_term, request.user)
                sub = publish_subject_results(school, class_subject, selected_session, selected_term, request.user)
                messages.success(request, _("Successfully finalized, approved, and published all student subject results."))
            except (ValidationError, PermissionDenied) as e:
                msg = e.message if hasattr(e, 'message') else str(e)
                messages.error(request, _(f"Finalization failed: {msg}"))
            return redirect(request.get_full_path())

    context = {
        'school': school,
        'class_subject': class_subject,
        'sessions': sessions,
        'selected_session': selected_session,
        'terms': terms,
        'selected_term': selected_term,
        'active_scheme': active_scheme,
        'attendance_comp': attendance_comp,
        'attendance_records': attendance_records,
        'assessments': assessments,
        'students_results': students_results,
        'submission': submission,
        'audit_logs': audit_logs,
        'is_eligible': is_eligible,
        'validation_errors': validation_errors,
        'is_owner': is_owner,
    }
    return render(request, 'grading/subject_results.html', context)


@owner_or_teacher_required
def attendance_management_view(request):
    """
    Phase 5 Attendance Management:
    - Scoped to authorized classes (School Owner can access all; Teachers only assigned classes).
    - Session, Term, and Class Group filtering.
    - Bulk Register entry with instant full-attendance fill-downs and atomic persistence.
    - Count validations preventing negative numbers or impossible totals.
    - Historical finalized result locking to prevent tampering.
    - Summary analytics (class average, at-risk alerts, perfect attendance).
    - Single student attendance logging form.
    """
    school = request.active_school
    is_owner = (request.active_membership.role == Role.SCHOOL_OWNER) or request.user.is_superuser

    # Role-based scoping of class groups
    if is_owner:
        authorized_groups = ClassGroup.objects.filter(school=school, is_active=True).select_related('class_level')
    else:
        teacher_prof = getattr(request.user, 'teacher_profile', None)
        if not teacher_prof:
            messages.error(request, _("Teacher profile not found."))
            return redirect('schools:dashboard_dispatch')
        authorized_groups = ClassGroup.objects.filter(
            class_subjects__assignments__teacher=teacher_prof,
            class_subjects__assignments__school=school,
            class_subjects__assignments__is_active=True,
            is_active=True,
        ).select_related('class_level').distinct()

    # Session & Term selection
    session_id = request.GET.get('session') or request.POST.get('session')
    term_id = request.GET.get('term') or request.POST.get('term')
    group_id = request.GET.get('class_group') or request.POST.get('class_group')

    sessions = AcademicSession.objects.filter(school=school)
    if session_id:
        selected_session = sessions.filter(pk=session_id).first()
    else:
        selected_session = sessions.filter(is_current=True).first() or sessions.first()

    terms = Term.objects.filter(school=school, session=selected_session) if selected_session else Term.objects.none()
    if term_id:
        selected_term = terms.filter(pk=term_id).first()
    else:
        selected_term = terms.filter(is_current=True).first() or terms.first()

    # Selected class group verification
    selected_group = None
    if group_id:
        selected_group = authorized_groups.filter(pk=group_id).first()
        if not selected_group:
            raise PermissionDenied("You are not authorized to view or record attendance for this class group.")
    else:
        selected_group = authorized_groups.first()

    # Handle POST Submissions
    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'bulk_save':
            if not selected_group:
                messages.error(request, _("Please select a class group to record attendance."))
                return redirect('grading:attendance')

            if not selected_session or not selected_term:
                messages.error(request, _("Both session and term are required to record attendance."))
                return redirect('grading:attendance')

            # Double-check authorization
            if not authorized_groups.filter(pk=selected_group.pk).exists():
                raise PermissionDenied("You are not authorized to record attendance for this class group.")

            enrollments = StudentEnrollment.objects.filter(
                school=school,
                class_group=selected_group,
                session=selected_session,
                is_active=True,
            ).select_related('student__user')

            finalized_student_ids = set(
                FinalizedSubjectResult.objects.filter(
                    school=school,
                    session=selected_session,
                    term=selected_term,
                    student_id__in=[e.student_id for e in enrollments],
                ).exclude(status=ResultStatus.REJECTED).values_list('student_id', flat=True)
            )

            updated_count = 0
            skipped_locked_count = 0
            errors = []

            # Pre-validate all rows before committing transaction
            records_to_save = []
            for enrollment in enrollments:
                student = enrollment.student
                s_id = str(student.id)

                present_raw = request.POST.get(f'present_{s_id}')
                absent_raw = request.POST.get(f'absent_{s_id}')
                total_raw = request.POST.get(f'total_{s_id}')
                notes = request.POST.get(f'notes_{s_id}', '').strip()

                # If all fields empty, skip
                if (present_raw is None or present_raw == '') and (total_raw is None or total_raw == ''):
                    continue

                if student.id in finalized_student_ids:
                    skipped_locked_count += 1
                    continue

                try:
                    present = int(present_raw) if present_raw else 0
                    absent = int(absent_raw) if (absent_raw is not None and absent_raw != '') else 0
                    total = int(total_raw) if total_raw else 0
                except ValueError:
                    errors.append(f"{student.user.get_full_name()}: Attendance counts must be whole integers.")
                    continue

                if present < 0 or absent < 0 or total < 0:
                    errors.append(f"{student.user.get_full_name()}: Attendance counts cannot be negative.")
                    continue

                if present + absent > total:
                    errors.append(
                        f"{student.user.get_full_name()}: Total meetings ({total}) cannot be less than present ({present}) + absent ({absent})."
                    )
                    continue

                records_to_save.append({
                    'student': student,
                    'present': present,
                    'absent': absent,
                    'total': total,
                    'notes': notes,
                })

            if errors:
                for err in errors[:5]:
                    messages.error(request, err)
                if len(errors) > 5:
                    messages.error(request, _(f"...and {len(errors) - 5} more validation errors. No records were saved."))
            elif records_to_save:
                with transaction.atomic():
                    for item in records_to_save:
                        AttendanceRecord.objects.update_or_create(
                            school=school,
                            student=item['student'],
                            class_group=selected_group,
                            session=selected_session,
                            term=selected_term,
                            defaults={
                                'times_present': item['present'],
                                'times_absent': item['absent'],
                                'total_meetings': item['total'],
                                'notes': item['notes'],
                                'recorded_by': request.user,
                            }
                        )
                        updated_count += 1

                msg = f"Successfully saved attendance for {updated_count} students in {selected_group.get_full_name()}."
                if skipped_locked_count > 0:
                    msg += f" ({skipped_locked_count} locked students with finalized results were unchanged)."
                messages.success(request, _(msg))
            else:
                if skipped_locked_count > 0:
                    messages.info(request, _(f"All {skipped_locked_count} enrolled students have finalized results and cannot be modified."))
                else:
                    messages.info(request, _("No attendance changes were entered to save."))

            redirect_url = f"{reverse('grading:attendance')}?session={selected_session.id}&term={selected_term.id}&class_group={selected_group.id}"
            return redirect(redirect_url)

        elif action == 'single_save':
            form = AttendanceRecordForm(request.POST, school=school, user=request.user)
            if form.is_valid():
                rec = form.save()
                messages.success(request, _(f"Attendance recorded for {rec.student.user.get_full_name()} ({rec.percentage_display})."))
                redirect_url = f"{reverse('grading:attendance')}?session={rec.session_id}&term={rec.term_id}&class_group={rec.class_group_id}"
                return redirect(redirect_url)
            else:
                messages.error(request, _("Failed to save student attendance record. Please review form errors."))

    # Prepare GET context data
    enrollments = StudentEnrollment.objects.filter(
        school=school,
        class_group=selected_group,
        session=selected_session,
        is_active=True,
    ).select_related('student__user') if (selected_group and selected_session) else StudentEnrollment.objects.none()

    existing_records = {
        r.student_id: r
        for r in AttendanceRecord.objects.filter(
            school=school,
            class_group=selected_group,
            session=selected_session,
            term=selected_term,
        )
    } if (selected_group and selected_session and selected_term) else {}

    finalized_student_ids = set(
        FinalizedSubjectResult.objects.filter(
            school=school,
            session=selected_session,
            term=selected_term,
            student_id__in=[e.student_id for e in enrollments],
        ).exclude(status=ResultStatus.REJECTED).values_list('student_id', flat=True)
    ) if (selected_session and selected_term and enrollments) else set()

    student_attendance_rows = []
    for enrollment in enrollments:
        student = enrollment.student
        rec = existing_records.get(student.id)
        is_locked = student.id in finalized_student_ids
        pct = rec.percentage if rec else None
        pct_display = rec.percentage_display if rec else 'Not Logged'

        # Badge status calculation
        if is_locked:
            status_badge = 'LOCKED'
        elif pct is None:
            status_badge = 'UNRECORDED'
        elif pct == Decimal('100.00'):
            status_badge = 'PERFECT'
        elif pct >= Decimal('80.00'):
            status_badge = 'GOOD'
        elif pct >= Decimal('75.00'):
            status_badge = 'WARNING'
        else:
            status_badge = 'AT_RISK'

        student_attendance_rows.append({
            'enrollment': enrollment,
            'student': student,
            'record': rec,
            'is_locked': is_locked,
            'times_present': rec.times_present if rec else '',
            'times_absent': rec.times_absent if rec else '',
            'total_meetings': rec.total_meetings if rec else '',
            'notes': rec.notes if rec else '',
            'percentage': pct,
            'percentage_display': pct_display,
            'status_badge': status_badge,
        })

    # Summary analytics
    total_enrolled = len(enrollments)
    recorded_count = sum(1 for r in existing_records.values() if r.total_meetings > 0)
    valid_percentages = [r.percentage for r in existing_records.values() if r.percentage is not None]
    class_avg_percentage = round_decimal(sum(valid_percentages) / Decimal(len(valid_percentages)), 2) if valid_percentages else None
    at_risk_count = sum(1 for p in valid_percentages if p < Decimal('75.00'))
    perfect_count = sum(1 for p in valid_percentages if p == Decimal('100.00'))
    locked_count = len(finalized_student_ids)

    # Active scheme info
    active_scheme = GradingScheme.objects.filter(school=school, is_active=True).first()
    attendance_enabled = active_scheme.attendance_enabled if active_scheme else False
    attendance_weight = active_scheme.components.filter(
        component_type=AssessmentComponent.COMPONENT_TYPE_ATTENDANCE,
        is_active=True,
    ).first().weight_percentage if (active_scheme and attendance_enabled and active_scheme.components.filter(component_type=AssessmentComponent.COMPONENT_TYPE_ATTENDANCE, is_active=True).exists()) else Decimal('0.00')

    single_form = AttendanceRecordForm(school=school, user=request.user)

    context = {
        'school': school,
        'is_owner': is_owner,
        'authorized_groups': authorized_groups,
        'selected_group': selected_group,
        'sessions': sessions,
        'selected_session': selected_session,
        'terms': terms,
        'selected_term': selected_term,
        'student_attendance_rows': student_attendance_rows,
        'total_enrolled': total_enrolled,
        'recorded_count': recorded_count,
        'class_avg_percentage': class_avg_percentage,
        'at_risk_count': at_risk_count,
        'perfect_count': perfect_count,
        'locked_count': locked_count,
        'active_scheme': active_scheme,
        'attendance_enabled': attendance_enabled,
        'attendance_weight': attendance_weight,
        'single_form': single_form,
    }
    return render(request, 'grading/attendance.html', context)


# ==============================================================================
# PHASE 6: RESULTS SUBMISSION, OWNER APPROVAL, AND PUBLICATION VIEWS
# ==============================================================================

@owner_or_teacher_required
def result_submissions_list_view(request):
    """
    Submissions and Approvals Dashboard:
    - Lists subject result submission batches.
    - School Owner sees all school subjects; Teachers see assigned subjects only.
    - Filterable by Session, Term, Class Group, and Status.
    - Bulk Approve and Bulk Publish support for School Owner.
    - Quick metrics: Total, Pending Review, Approved, Published, Rejected.
    """
    school = request.active_school
    is_owner = (request.active_membership.role == Role.SCHOOL_OWNER) or request.user.is_superuser

    # Sessions & terms
    sessions = AcademicSession.objects.filter(school=school)
    session_id = request.GET.get('session')
    if session_id:
        selected_session = sessions.filter(pk=session_id).first()
    else:
        selected_session = sessions.filter(is_current=True).first() or sessions.first()

    terms = Term.objects.filter(school=school, session=selected_session) if selected_session else Term.objects.none()
    term_id = request.GET.get('term')
    if term_id:
        selected_term = terms.filter(pk=term_id).first()
    else:
        selected_term = terms.filter(is_current=True).first() or terms.first()

    # Scope ClassSubjects
    if is_owner:
        all_class_subjects = ClassSubject.objects.filter(
            school=school
        ).select_related('class_group__class_level', 'subject').order_by('class_group__class_level__order_rank', 'class_group__name', 'subject__name')
    else:
        teacher_prof = getattr(request.user, 'teacher_profile', None) or TeacherProfile.objects.filter(user=request.user).first()
        if not teacher_prof:
            messages.error(request, _("Teacher profile not found."))
            return redirect('schools:dashboard_dispatch')
        assigned_cs_ids = TeacherAssignment.objects.filter(
            teacher=teacher_prof,
            is_active=True,
        ).values_list('class_subject_id', flat=True)
        all_class_subjects = ClassSubject.objects.filter(
            school=school,
            id__in=assigned_cs_ids,
        ).select_related('class_group__class_level', 'subject').order_by('class_group__class_level__order_rank', 'class_group__name', 'subject__name')

    # Filters
    group_id = request.GET.get('class_group')
    status_filter = request.GET.get('status', 'ALL')

    # Handle Bulk Actions (Owner only)
    if request.method == 'POST' and is_owner:
        bulk_action = request.POST.get('bulk_action')
        selected_ids = request.POST.getlist('selected_submissions')
        if not selected_ids:
            messages.warning(request, _("No submissions were selected for bulk action."))
        else:
            targets = SubjectResultSubmission.objects.filter(
                school=school,
                id__in=selected_ids,
            )
            success_count = 0
            err_count = 0
            if bulk_action == 'bulk_approve':
                for s in targets:
                    if s.can_be_approved:
                        try:
                            approve_subject_results(school, s.class_subject, s.session, s.term, request.user)
                            success_count += 1
                        except ValidationError:
                            err_count += 1
                messages.success(request, _(f"Successfully approved {success_count} submission(s)."))
            elif bulk_action == 'bulk_publish':
                for s in targets:
                    if s.can_be_published or s.can_be_approved:
                        try:
                            if s.can_be_approved:
                                approve_subject_results(school, s.class_subject, s.session, s.term, request.user)
                            publish_subject_results(school, s.class_subject, s.session, s.term, request.user)
                            success_count += 1
                        except ValidationError:
                            err_count += 1
                messages.success(request, _(f"Successfully published {success_count} submission(s)."))
        return redirect(request.get_full_path())

    # Build rows
    existing_submissions = {
        s.class_subject_id: s
        for s in SubjectResultSubmission.objects.filter(
            school=school,
            session=selected_session,
            term=selected_term,
            class_subject__in=all_class_subjects,
        ).select_related('submitted_by', 'reviewed_by', 'published_by', 'scheme')
    } if (selected_session and selected_term) else {}

    submission_rows = []
    for cs in all_class_subjects:
        if group_id and str(cs.class_group_id) != str(group_id):
            continue

        sub = existing_submissions.get(cs.id)
        current_status = sub.status if sub else 'DRAFT'

        if status_filter != 'ALL' and current_status != status_filter:
            continue

        # Get assigned teacher
        active_assignment = cs.assignments.filter(is_active=True).select_related('teacher__user').first()
        teacher_name = active_assignment.teacher.user.get_full_name() if active_assignment else _("Unassigned")

        submission_rows.append({
            'class_subject': cs,
            'submission': sub,
            'status': current_status,
            'teacher_name': teacher_name,
            'total_students': sub.total_students if sub else cs.class_group.enrollments.filter(session=selected_session, is_active=True).count() if selected_session else 0,
            'average_score': sub.average_score if sub else None,
            'submitted_at': sub.submitted_at if sub else None,
            'rejection_reason': sub.rejection_reason if sub else '',
        })

    # Metrics
    all_subs_for_term = SubjectResultSubmission.objects.filter(
        school=school,
        session=selected_session,
        term=selected_term,
        class_subject__in=all_class_subjects,
    )
    metric_total = all_class_subjects.count()
    metric_pending = all_subs_for_term.filter(status=ResultStatus.SUBMITTED).count()
    metric_approved = all_subs_for_term.filter(status=ResultStatus.APPROVED).count()
    metric_published = all_subs_for_term.filter(status=ResultStatus.PUBLISHED).count()
    metric_rejected = all_subs_for_term.filter(status=ResultStatus.REJECTED).count()

    class_groups = ClassGroup.objects.filter(school=school, is_active=True).select_related('class_level')

    context = {
        'school': school,
        'is_owner': is_owner,
        'sessions': sessions,
        'selected_session': selected_session,
        'terms': terms,
        'selected_term': selected_term,
        'class_groups': class_groups,
        'selected_group_id': group_id,
        'status_filter': status_filter,
        'submission_rows': submission_rows,
        'metric_total': metric_total,
        'metric_pending': metric_pending,
        'metric_approved': metric_approved,
        'metric_published': metric_published,
        'metric_rejected': metric_rejected,
    }
    return render(request, 'grading/submissions_list.html', context)


@require_POST
@school_owner_required
def submission_action_view(request, submission_id):
    """
    Direct action handler (Approve, Reject, Publish, Reopen) from submissions list.
    """
    school = request.active_school
    submission = get_object_or_404(
        SubjectResultSubmission.objects.select_related('class_subject'),
        pk=submission_id,
        school=school
    )
    action = request.POST.get('action')
    next_url = request.POST.get('next') or ''
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = reverse('grading:submissions')

    try:
        if action == 'approve':
            approve_subject_results(school, submission.class_subject, submission.session, submission.term, request.user)
            messages.success(request, _(f"Approved results for {submission.class_subject}."))
        elif action == 'reject':
            reason = request.POST.get('rejection_reason', '').strip()
            if not reason:
                messages.error(request, _("Rejection reason is required."))
                return redirect(next_url)
            reject_subject_results(school, submission.class_subject, submission.session, submission.term, request.user, reason=reason)
            messages.warning(request, _(f"Rejected results for {submission.class_subject} with feedback."))
        elif action == 'publish':
            publish_subject_results(school, submission.class_subject, submission.session, submission.term, request.user)
            messages.success(request, _(f"Published results for {submission.class_subject}! Students can now view their grades."))
        elif action == 'reopen':
            reason = request.POST.get('reopen_reason', '').strip()
            if not reason:
                messages.error(request, _("Reason for reopening results is required."))
                return redirect(next_url)
            reopen_subject_results_for_correction(school, submission.class_subject, submission.session, submission.term, request.user, reason=reason)
            messages.info(request, _(f"Reopened results for {submission.class_subject}."))
        else:
            messages.error(request, _("Invalid action requested."))
    except (ValidationError, PermissionDenied) as e:
        msg = e.message if hasattr(e, 'message') else str(e)
        messages.error(request, _(f"Action failed: {msg}"))

    return redirect(next_url)


@login_required
def student_results_view(request):
    """
    Academic Report Card Portal.
    Accessible to:
    - Students (viewing their own published report card).
    - Teachers (viewing students in their school / assigned classes).
    - School Owners & Super Admins (viewing any student in their school).
    """
    from apps.schools.permissions import (
        get_user_active_school,
        get_user_primary_membership,
        is_school_owner,
        is_teacher,
        is_student,
        is_super_admin,
    )

    school = getattr(request, 'active_school', None) or get_user_active_school(request.user)
    if not school and not (request.user.is_superuser or is_super_admin(request.user)):
        messages.error(request, _("No active school associated with your account."))
        return redirect('schools:dashboard_dispatch')

    membership = get_user_primary_membership(request.user)
    user_role = membership.role if membership else None
    is_owner = is_school_owner(request.user, school) or request.user.is_superuser or is_super_admin(request.user)
    is_teacher_role = is_teacher(request.user, school)
    is_student_role = is_student(request.user, school)

    # Resolve Student Profile
    student_profile = None
    available_students = StudentProfile.objects.none()

    if is_student_role and not (is_owner or is_teacher_role):
        student_profile = get_object_or_404(StudentProfile, user=request.user, school=school)
    else:
        # Teacher or Owner / Super Admin
        if is_owner:
            available_students = StudentProfile.objects.for_school(school).select_related('user').order_by('admission_number')
        elif is_teacher_role:
            teacher_prof = TeacherProfile.objects.filter(user=request.user, school=school).first()
            if teacher_prof:
                assigned_cs = ClassSubject.objects.filter(school=school, assignments__teacher=teacher_prof, assignments__is_active=True)
                assigned_group_ids = assigned_cs.values_list('class_group_id', flat=True).distinct()
                available_students = StudentProfile.objects.filter(
                    school=school,
                    enrollments__class_group_id__in=assigned_group_ids,
                    enrollments__is_active=True,
                ).distinct().select_related('user').order_by('admission_number')

        student_id = request.GET.get('student_id')
        if student_id:
            # Only students the viewer is allowed to see (owners: whole school; teachers: assigned classes)
            student_profile = available_students.filter(pk=student_id).first() if str(student_id).isdigit() else None
            if not student_profile:
                student_profile = available_students.first()
        else:
            student_profile = available_students.first()

    if not student_profile:
        messages.info(request, _("No enrolled student records found to generate a report card."))
        if is_owner:
            return redirect('schools:owner_students')
        elif is_teacher_role:
            return redirect('schools:teacher_students')
        return redirect('schools:dashboard_dispatch')

    # Sessions & terms for the school
    sessions = AcademicSession.objects.filter(school=school)
    session_id = request.GET.get('session')
    if session_id:
        selected_session = sessions.filter(pk=session_id).first()
    else:
        selected_session = sessions.filter(is_current=True).first() or sessions.first()

    terms = Term.objects.filter(school=school, session=selected_session) if selected_session else Term.objects.none()
    term_id = request.GET.get('term')
    if term_id:
        selected_term = terms.filter(pk=term_id).first()
    else:
        selected_term = terms.filter(is_current=True).first() or terms.first()

    # Strictly published results
    published_results = FinalizedSubjectResult.objects.filter(
        school=school,
        student=student_profile,
        session=selected_session,
        term=selected_term,
        status=ResultStatus.PUBLISHED,
    ).select_related('class_subject__subject', 'class_subject__class_group__class_level', 'scheme').order_by('class_subject__subject__name') if (selected_session and selected_term) else FinalizedSubjectResult.objects.none()

    # Attendance summary
    attendance_record = AttendanceRecord.objects.filter(
        school=school,
        student=student_profile,
        session=selected_session,
        term=selected_term,
    ).first() if (selected_session and selected_term) else None

    # Performance summary
    total_subjects = published_results.count()
    if total_subjects > 0:
        term_average = round_decimal(sum(r.final_score for r in published_results) / Decimal(str(total_subjects)), 2)
        passed_count = sum(1 for r in published_results if r.final_score >= Decimal('50.00'))
    else:
        term_average = None
        passed_count = 0

    context = {
        'school': school,
        'profile': student_profile,
        'available_students': available_students,
        'is_staff_viewer': is_owner or is_teacher_role,
        'is_owner': is_owner,
        'is_teacher': is_teacher_role,
        'sessions': sessions,
        'selected_session': selected_session,
        'terms': terms,
        'selected_term': selected_term,
        'published_results': published_results,
        'attendance_record': attendance_record,
        'total_subjects': total_subjects,
        'term_average': term_average,
        'passed_count': passed_count,
        'page_title': f"Report Card - {student_profile.user.get_full_name()} ({student_profile.admission_number})",
    }
    return render(request, 'grading/student_results.html', context)


# ==============================================================================
# PHASE 7: SCHOOL PERFORMANCE ANALYTICS AND REPORTING
# ==============================================================================

@owner_or_teacher_required
def school_analytics_dashboard_view(request):
    """
    Descriptive School Performance Analytics & Reporting Dashboard.
    Strictly aggregates official PUBLISHED results.
    School Owners: full school-wide access across sessions, terms, classes, subjects, and teachers.
    Teachers: strictly scoped to assigned class subjects and enrolled students.
    """
    from apps.schools.models import SchoolMembership

    school = request.active_school
    is_owner = SchoolMembership.objects.filter(
        user=request.user,
        school=school,
        role=Role.SCHOOL_OWNER,
        is_active=True,
    ).exists()

    class_subjects_qs = None
    teacher_profile = None

    if not is_owner:
        teacher_profile = getattr(request.user, 'teacher_profile', None)
        if teacher_profile:
            assigned_cs_ids = TeacherAssignment.objects.filter(
                school=school,
                teacher=teacher_profile,
                is_active=True,
            ).values_list('class_subject_id', flat=True)
            class_subjects_qs = ClassSubject.objects.filter(id__in=assigned_cs_ids)
        else:
            class_subjects_qs = ClassSubject.objects.none()

    sessions = AcademicSession.objects.filter(school=school).order_by('-start_date')
    session_id = request.GET.get('session')
    if session_id:
        selected_session = sessions.filter(pk=session_id).first()
    else:
        selected_session = sessions.filter(is_current=True).first() or sessions.first()

    terms = Term.objects.filter(school=school, session=selected_session).order_by('id') if selected_session else Term.objects.none()
    term_id = request.GET.get('term')
    if term_id:
        selected_term = terms.filter(pk=term_id).first()
    else:
        selected_term = terms.filter(is_current=True).first() or terms.first()

    active_tab = request.GET.get('tab', 'overview')

    # Granular class & subject filters
    selected_group_id = request.GET.get('class_group')
    selected_subject_id = request.GET.get('subject')

    filter_class_group = None
    if selected_group_id:
        filter_class_group = ClassGroup.objects.filter(school=school, pk=selected_group_id).first()

    filter_subject = None
    if selected_subject_id:
        filter_subject = Subject.objects.filter(school=school, pk=selected_subject_id).first()

    # 1. School Overview Analytics
    overview_data = get_school_overview_analytics(
        school=school,
        session=selected_session,
        term=selected_term,
        class_subjects_qs=class_subjects_qs,
    )

    # 2. Granular Class and Subject Analytics + Grade Band Distribution
    class_subject_data = {}
    if selected_session and selected_term:
        class_subject_data = get_class_and_subject_breakdown_analytics(
            school=school,
            session=selected_session,
            term=selected_term,
            class_subjects_qs=class_subjects_qs,
            filter_class_group=filter_class_group,
            filter_subject=filter_subject,
        )

    # 3. Teacher-Related Reporting (Available to Owner)
    teacher_reporting_data = {}
    if is_owner and selected_session and selected_term:
        teacher_reporting_data = get_teacher_performance_analytics(
            school=school,
            session=selected_session,
            term=selected_term,
        )

    # 4. Student Roster for Academic History Drilldown
    student_search_query = request.GET.get('q', '').strip()
    if is_owner:
        students_qs = StudentProfile.objects.filter(school=school, user__is_active=True).select_related('user')
    else:
        if class_subjects_qs is not None:
            teacher_class_group_ids = class_subjects_qs.values_list('class_group_id', flat=True)
            enrolled_student_ids = StudentEnrollment.objects.filter(
                school=school,
                class_group_id__in=teacher_class_group_ids,
                is_active=True,
            ).values_list('student_id', flat=True)
            students_qs = StudentProfile.objects.filter(id__in=enrolled_student_ids).select_related('user')
        else:
            students_qs = StudentProfile.objects.none()

    if student_search_query:
        students_qs = students_qs.filter(
            Q(user__first_name__icontains=student_search_query) |
            Q(user__last_name__icontains=student_search_query) |
            Q(admission_number__icontains=student_search_query)
        )
    students_list = students_qs.order_by('admission_number')[:30]

    # Available filter dropdowns
    available_groups = ClassGroup.objects.filter(school=school, is_active=True).select_related('class_level')
    available_subjects = Subject.objects.filter(school=school, is_active=True)
    if not is_owner and class_subjects_qs is not None:
        available_groups = available_groups.filter(id__in=class_subjects_qs.values_list('class_group_id', flat=True))
        available_subjects = available_subjects.filter(id__in=class_subjects_qs.values_list('subject_id', flat=True))

    context = {
        'school': school,
        'is_owner': is_owner,
        'teacher_profile': teacher_profile,
        'sessions': sessions,
        'selected_session': selected_session,
        'terms': terms,
        'selected_term': selected_term,
        'active_tab': active_tab,
        'overview': overview_data,
        'class_subject_data': class_subject_data,
        'teacher_reporting': teacher_reporting_data,
        'students_list': students_list,
        'student_search_query': student_search_query,
        'available_groups': available_groups,
        'available_subjects': available_subjects,
        'selected_group_id': selected_group_id,
        'selected_subject_id': selected_subject_id,
        'teacher_disclaimer': TEACHER_REPORTING_DISCLAIMER,
        'comparative_disclaimer': COMPARATIVE_LOWER_DISCLAIMER,
        'page_title': f"Performance Analytics - {school.name}",
    }
    return render(request, 'grading/analytics_dashboard.html', context)


@login_required
def student_analytics_detail_view(request, student_id):
    """
    Detailed academic performance and history view for an individual student across all available terms.
    Strictly displays PUBLISHED results.
    School Owner: permitted for students within their school.
    Teacher: permitted only if student is enrolled in at least one assigned class.
    Student: permitted strictly for their own profile.
    Super Admin: blocked (routine student academic sheets are inaccessible).
    """
    from apps.schools.models import SchoolMembership

    if is_super_admin(request.user):
        raise PermissionDenied("Super Administrators do not have routine access to student academic sheets.")

    membership = get_user_primary_membership(request.user)
    if not membership or not membership.school or not membership.school.is_active:
        raise PermissionDenied("Active school membership required.")

    school = membership.school
    student = get_object_or_404(
        StudentProfile.objects.select_related('user', 'school'),
        pk=student_id,
        school=school,
    )

    # Permission check
    if membership.role == Role.STUDENT:
        if student.user != request.user:
            raise PermissionDenied("Students may only view their own academic performance records.")
    elif membership.role == Role.TEACHER:
        teacher_prof = getattr(request.user, 'teacher_profile', None)
        if not teacher_prof:
            raise PermissionDenied("Teacher profile not found.")
        assigned_group_ids = TeacherAssignment.objects.filter(
            school=school,
            teacher=teacher_prof,
            is_active=True,
        ).values_list('class_subject__class_group_id', flat=True)
        is_enrolled = StudentEnrollment.objects.filter(
            school=school,
            student=student,
            class_group_id__in=assigned_group_ids,
            is_active=True,
        ).exists()
        if not is_enrolled:
            raise PermissionDenied("You can only inspect academic records for students enrolled in your assigned classes.")
    elif membership.role == Role.SCHOOL_OWNER:
        pass
    else:
        raise PermissionDenied("Unauthorized role.")

    history_data = get_student_academic_history(school=school, student_profile=student)

    context = {
        'school': school,
        'membership_role': membership.role,
        'student': student,
        'history': history_data,
        'page_title': f"Academic History - {student.user.get_full_name()} ({student.admission_number})",
    }
    return render(request, 'grading/student_analytics_detail.html', context)

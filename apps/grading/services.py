"""
EduPredict Grading and Assessment Calculation Services
Centralized, pure Python numerical calculation services using Decimal arithmetic.
"""

from decimal import Decimal, ROUND_HALF_UP, ROUND_UP, ROUND_DOWN
from typing import Dict, List, Optional, Tuple, Any


# Rounding rule choices
ROUNDING_HALF_UP = 'ROUND_HALF_UP'
ROUNDING_UP = 'ROUND_UP'
ROUNDING_DOWN = 'ROUND_DOWN'
ROUNDING_NEAREST_HALF = 'ROUND_NEAREST_HALF'

ROUNDING_CHOICES = (
    (ROUNDING_HALF_UP, 'Standard Round Half Up (e.g. 74.55 -> 74.6)'),
    (ROUNDING_UP, 'Round Up / Ceiling (e.g. 74.01 -> 75.0)'),
    (ROUNDING_DOWN, 'Round Down / Truncation (e.g. 74.99 -> 74.0)'),
    (ROUNDING_NEAREST_HALF, 'Round to Nearest 0.5 (e.g. 74.3 -> 74.5)'),
)


class CalculationError(ValueError):
    """Raised when calculation parameters are invalid or constraint checks fail."""
    pass


def round_decimal(
    value: Decimal,
    decimal_places: int = 2,
    rule: str = ROUNDING_HALF_UP
) -> Decimal:
    """
    Rounds a Decimal value using the specified rounding rule and decimal places.
    """
    if not isinstance(value, Decimal):
        value = Decimal(str(value))

    if rule == ROUNDING_NEAREST_HALF:
        # Scale by 2, round to nearest integer according to ROUND_HALF_UP, divide by 2
        doubled = value * Decimal('2')
        quantizer = Decimal('1')
        rounded_doubled = doubled.quantize(quantizer, rounding=ROUND_HALF_UP)
        result = rounded_doubled / Decimal('2')
        # Format to desired decimal places
        quantizer_target = Decimal('10') ** -decimal_places
        return result.quantize(quantizer_target)

    quantizer = Decimal('10') ** -decimal_places
    if rule == ROUNDING_UP:
        return value.quantize(quantizer, rounding=ROUND_UP)
    elif rule == ROUNDING_DOWN:
        return value.quantize(quantizer, rounding=ROUND_DOWN)
    else:  # Default ROUNDING_HALF_UP
        return value.quantize(quantizer, rounding=ROUND_HALF_UP)


def normalize_percentage(
    raw_mark: Optional[Decimal],
    max_raw_marks: Decimal,
    decimal_places: int = 2,
    rounding_rule: str = ROUNDING_HALF_UP
) -> Decimal:
    """
    Converts a raw student score into a normalized percentage: (raw / max) * 100.
    
    Validation:
    - max_raw_marks must be greater than 0
    - raw_mark must not be negative
    - raw_mark must not exceed max_raw_marks
    """
    if max_raw_marks is None or Decimal(str(max_raw_marks)) <= Decimal('0'):
        raise CalculationError(f"Maximum raw marks must be greater than 0. Got: {max_raw_marks}")

    max_marks_dec = Decimal(str(max_raw_marks))

    if raw_mark is None:
        return Decimal('0.00').quantize(Decimal('10') ** -decimal_places)

    raw_dec = Decimal(str(raw_mark))

    if raw_dec < Decimal('0'):
        raise CalculationError(f"Raw mark cannot be negative. Got: {raw_dec}")

    if raw_dec > max_marks_dec:
        raise CalculationError(
            f"Raw mark ({raw_dec}) cannot exceed maximum marks ({max_marks_dec})."
        )

    percentage = (raw_dec / max_marks_dec) * Decimal('100')
    return round_decimal(percentage, decimal_places=decimal_places, rule=rounding_rule)


def calculate_weighted_contribution(
    normalized_percentage: Decimal,
    weight_percentage: Decimal,
    decimal_places: int = 2,
    rounding_rule: str = ROUNDING_HALF_UP
) -> Decimal:
    """
    Calculates the component's weighted contribution to the final 100% grade:
    (normalized_percentage * weight_percentage) / 100
    """
    norm_dec = Decimal(str(normalized_percentage))
    weight_dec = Decimal(str(weight_percentage))

    if weight_dec < Decimal('0'):
        raise CalculationError(f"Weight percentage cannot be negative. Got: {weight_dec}")

    contribution = (norm_dec * weight_dec) / Decimal('100')
    return round_decimal(contribution, decimal_places=decimal_places, rule=rounding_rule)


def calculate_attendance_percentage(
    times_present: int,
    total_meetings: int,
    decimal_places: int = 2,
    rounding_rule: str = ROUNDING_HALF_UP,
) -> Optional[Decimal]:
    """
    Calculates attendance percentage: (times_present / total_meetings) * 100.
    Policy: When total_meetings is 0, returns None (N/A / uncalculated).
    Validations:
    - times_present and total_meetings must be non-negative
    - times_present cannot exceed total_meetings
    """
    if times_present < 0:
        raise CalculationError(f"Times present cannot be negative. Got: {times_present}")
    if total_meetings < 0:
        raise CalculationError(f"Total meetings cannot be negative. Got: {total_meetings}")
    if times_present > total_meetings:
        raise CalculationError(
            f"Times present ({times_present}) cannot exceed total meetings ({total_meetings})."
        )
    if total_meetings == 0:
        return None

    pct = (Decimal(str(times_present)) / Decimal(str(total_meetings))) * Decimal('100.00')
    return round_decimal(pct, decimal_places=decimal_places, rule=rounding_rule)


def calculate_attendance_contribution(
    times_present: int,
    total_meetings: int,
    weight_percentage: Decimal,
    decimal_places: int = 2,
    rounding_rule: str = ROUNDING_HALF_UP,
) -> Decimal:
    """
    Calculates attendance contribution to final grade:
    (attendance_percentage * weight_percentage) / 100.
    If total_meetings == 0, returns Decimal('0.00').
    """
    pct = calculate_attendance_percentage(times_present, total_meetings, decimal_places, rounding_rule)
    if pct is None:
        return Decimal('0.00').quantize(Decimal('10') ** -decimal_places)
    return calculate_weighted_contribution(pct, weight_percentage, decimal_places, rounding_rule)


def validate_scheme_weights(
    components: List[Dict[str, Any]],
    expected_total: Decimal = Decimal('100.00'),
    tolerance: Decimal = Decimal('0.01')
) -> Tuple[bool, Decimal, str]:
    """
    Validates that the active grading components sum to exactly expected_total (100.00%).
    Returns (is_valid, total_weight, message).
    """
    active_components = [c for c in components if c.get('is_active', True)]
    total = sum(Decimal(str(c['weight_percentage'])) for c in active_components) if active_components else Decimal('0')

    diff = abs(total - expected_total)
    if diff > tolerance:
        return False, total, f"Active component weights must sum to {expected_total}%. Current sum: {total}%."
    return True, total, "Component weights are valid."


def validate_ca_allocation(
    components: List[Dict[str, Any]],
    allowed_allocations: Optional[List[Decimal]] = None
) -> Tuple[bool, Decimal, str]:
    """
    Validates Continuous Assessment (CA) percentage allocation (e.g. 20% or 30%).
    Sum of all active components of type 'CA'.
    """
    if allowed_allocations is None:
        allowed_allocations = [Decimal('20.00'), Decimal('30.00')]

    ca_components = [
        c for c in components
        if c.get('is_active', True) and c.get('component_type') == 'CA'
    ]
    ca_total = sum(Decimal(str(c['weight_percentage'])) for c in ca_components) if ca_components else Decimal('0')

    # Check if matches any allowed allocation within 0.01 tolerance
    matches = any(abs(ca_total - alloc) <= Decimal('0.01') for alloc in allowed_allocations)
    if not matches:
        allowed_str = ", ".join(f"{a}%" for a in allowed_allocations)
        return False, ca_total, f"Total active CA weight is {ca_total}%. Supported allocations: {allowed_str}."

    return True, ca_total, f"CA allocation of {ca_total}% is valid."


def redistribute_weights_disabling_attendance(
    components: List[Dict[str, Any]],
    decimal_places: int = 2
) -> List[Dict[str, Any]]:
    """
    When attendance grading is disabled, this redistributes the attendance weight
    proportionally across the remaining active components (CA, Exam) so they sum
    to exactly 100.00%.
    
    Formula for remaining component i:
    new_weight_i = (original_weight_i / sum_non_attendance_weights) * 100
    
    Any rounding remainder (e.g. 0.01%) is reconciled into the component with largest weight.
    """
    attendance_comp = next((c for c in components if c.get('component_type') == 'ATTENDANCE'), None)
    if not attendance_comp:
        # No attendance component, nothing to redistribute
        return [dict(c) for c in components]

    non_attendance_comps = [c for c in components if c.get('component_type') != 'ATTENDANCE' and c.get('is_active', True)]
    if not non_attendance_comps:
        raise CalculationError("Cannot redistribute weights: no remaining active components.")

    original_remaining_total = sum(Decimal(str(c['weight_percentage'])) for c in non_attendance_comps)
    if original_remaining_total <= Decimal('0'):
        raise CalculationError("Sum of remaining component weights must be greater than 0.")

    result: List[Dict[str, Any]] = []
    quantizer = Decimal('10') ** -decimal_places
    new_weights: List[Decimal] = []

    for c in non_attendance_comps:
        orig_w = Decimal(str(c['weight_percentage']))
        proportional_w = (orig_w / original_remaining_total) * Decimal('100.00')
        rounded_w = proportional_w.quantize(quantizer, rounding=ROUND_HALF_UP)
        new_weights.append(rounded_w)

    # Reconcile sum to exactly 100.00
    total_new = sum(new_weights)
    difference = Decimal('100.00') - total_new
    if difference != Decimal('0'):
        # Add the difference to the largest component
        max_idx = new_weights.index(max(new_weights))
        new_weights[max_idx] += difference

    idx = 0
    for c in components:
        comp_copy = dict(c)
        if c.get('component_type') == 'ATTENDANCE':
            comp_copy['is_active'] = False
            comp_copy['stored_original_weight'] = str(c['weight_percentage'])
            comp_copy['weight_percentage'] = Decimal('0.00')
        elif c.get('is_active', True):
            comp_copy['stored_original_weight'] = str(c['weight_percentage'])
            comp_copy['weight_percentage'] = new_weights[idx]
            idx += 1
        result.append(comp_copy)

    return result


def restore_attendance_weights(
    components: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """
    Restores the original weights of components prior to attendance redistribution.
    Re-enables the attendance component and resets weights to their stored original weights.
    """
    result: List[Dict[str, Any]] = []
    for c in components:
        comp_copy = dict(c)
        if 'stored_original_weight' in comp_copy and comp_copy['stored_original_weight']:
            comp_copy['weight_percentage'] = Decimal(str(comp_copy['stored_original_weight']))
            del comp_copy['stored_original_weight']
        if c.get('component_type') == 'ATTENDANCE':
            comp_copy['is_active'] = True
        result.append(comp_copy)

    return result


def calculate_student_term_scores(
    assessments_data: List[Dict[str, Any]],
    grade_bands: List[Dict[str, Any]],
    decimal_places: int = 2,
    rounding_rule: str = ROUNDING_HALF_UP
) -> Dict[str, Any]:
    """
    Computes a student's term score breakdown:
    - Normalizes each assessment score
    - Calculates weighted contribution for each component
    - Aggregates CA total, Exam total, Attendance total (if applicable)
    - Computes Cumulative Final Score (0 - 100)
    - Determines Grade letter, Grade Point, and Remark from grade bands.
    
    Each assessment item in assessments_data:
    {
        'title': str,
        'component_type': 'CA' | 'EXAM' | 'ATTENDANCE',
        'raw_mark': Decimal | None,
        'max_raw_marks': Decimal,
        'weight_percentage': Decimal,
        'is_absent': bool
    }
    
    grade_bands:
    List of {
        'grade_letter': 'A1',
        'min_score': Decimal('75.00'),
        'max_score': Decimal('100.00'),
        'grade_point': Decimal('5.0'),
        'remark': 'Excellent'
    } sorted by min_score descending.
    """
    breakdown = []
    ca_total = Decimal('0.00')
    exam_total = Decimal('0.00')
    attendance_total = Decimal('0.00')
    final_score = Decimal('0.00')
    missing_count = 0

    for item in assessments_data:
        raw_mark = item.get('raw_mark')
        max_marks = Decimal(str(item['max_raw_marks']))
        weight = Decimal(str(item['weight_percentage']))
        comp_type = item.get('component_type', 'CA')
        is_absent = item.get('is_absent', False)
        is_exempt = item.get('is_exempt', False)

        if is_exempt:
            status = 'EXEMPT'
            actual_raw = None
            norm_pct = Decimal('0.00')
            contribution = Decimal('0.00')
        elif is_absent:
            status = 'ABSENT'
            actual_raw = None
            norm_pct = Decimal('0.00')
            contribution = Decimal('0.00')
        elif raw_mark is None:
            status = 'MISSING'
            actual_raw = None
            norm_pct = Decimal('0.00')
            contribution = Decimal('0.00')
            missing_count += 1
        else:
            actual_raw = Decimal(str(raw_mark))
            status = 'ZERO' if actual_raw == Decimal('0.00') else 'ENTERED'
            norm_pct = normalize_percentage(actual_raw, max_marks, decimal_places, rounding_rule)
            contribution = calculate_weighted_contribution(norm_pct, weight, decimal_places, rounding_rule)

        if comp_type == 'CA':
            ca_total += contribution
        elif comp_type == 'EXAM':
            exam_total += contribution
        elif comp_type == 'ATTENDANCE':
            attendance_total += contribution

        final_score += contribution

        breakdown.append({
            'title': item.get('title', ''),
            'component_type': comp_type,
            'raw_mark': actual_raw,
            'max_raw_marks': max_marks,
            'normalized_percentage': norm_pct,
            'weight_percentage': weight,
            'weighted_contribution': contribution,
            'is_absent': is_absent,
            'is_exempt': is_exempt,
            'status': status,
        })

    # Round final aggregated score
    final_score = round_decimal(final_score, decimal_places=decimal_places, rule=rounding_rule)
    # Clamp to 100.00 maximum
    if final_score > Decimal('100.00'):
        final_score = Decimal('100.00')

    ca_total = round_decimal(ca_total, decimal_places=decimal_places, rule=rounding_rule)
    exam_total = round_decimal(exam_total, decimal_places=decimal_places, rule=rounding_rule)
    attendance_total = round_decimal(attendance_total, decimal_places=decimal_places, rule=rounding_rule)

    # Determine grade
    grade_letter = 'N/A'
    grade_point = Decimal('0.0')
    remark = 'Ungraded'

    # Sort bands by min_score descending to pick highest matching band
    sorted_bands = sorted(grade_bands, key=lambda b: Decimal(str(b['min_score'])), reverse=True)
    for band in sorted_bands:
        b_min = Decimal(str(band['min_score']))
        b_max = Decimal(str(band['max_score']))
        if b_min <= final_score <= b_max:
            grade_letter = band['grade_letter']
            grade_point = Decimal(str(band.get('grade_point', '0.0')))
            remark = band.get('remark', '')
            break

    return {
        'breakdown': breakdown,
        'ca_total': ca_total,
        'exam_total': exam_total,
        'attendance_total': attendance_total,
        'final_score': final_score,
        'grade_letter': grade_letter,
        'grade_point': grade_point,
        'remark': remark,
        'is_complete': (missing_count == 0),
        'missing_count': missing_count,
    }


def validate_results_submission_eligibility(
    school,
    class_subject,
    session,
    term,
    active_scheme,
) -> Tuple[bool, List[str], List[Dict[str, Any]]]:
    """
    Validates whether subject results are eligible for submission:
    - Active scheme must exist and sum to 100%.
    - Enrolled students must exist.
    - All required assessment components must have assessments conducted.
    - If attendance is enabled, attendance must be logged.
    - Every student must have complete marks (missing marks block submission; zero, absent, exempt allowed).
    """
    from apps.academics.models import StudentEnrollment
    from apps.grading.models import (
        Assessment,
        StudentScore,
        AttendanceRecord,
        AssessmentComponent,
    )

    errors = []
    if not active_scheme:
        return False, ["No active grading scheme found for this school."], []

    comps_data = active_scheme.get_components_data()
    is_valid, total_w, msg = validate_scheme_weights(comps_data)
    if not is_valid:
        return False, [f"Grading scheme components are invalid: {msg}"], []

    enrollments = StudentEnrollment.objects.filter(
        school=school,
        class_group=class_subject.class_group,
        session=session,
        is_active=True,
    ).select_related('student__user')

    if not enrollments.exists():
        return False, ["No active student enrollments found in this class group."], []

    # Required non-attendance components must have assessments
    active_comps = active_scheme.components.filter(is_active=True)
    assessments = Assessment.objects.filter(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
    ).select_related('component')

    for comp in active_comps:
        if comp.component_type != AssessmentComponent.COMPONENT_TYPE_ATTENDANCE:
            if not assessments.filter(component=comp).exists():
                errors.append(f"Missing assessment for required grading component: '{comp.name}' ({comp.weight_percentage}%).")

    attendance_comp = None
    if active_scheme.attendance_enabled:
        attendance_comp = active_comps.filter(component_type=AssessmentComponent.COMPONENT_TYPE_ATTENDANCE).first()

    attendance_records = {
        r.student_id: r
        for r in AttendanceRecord.objects.filter(
            school=school,
            class_group=class_subject.class_group,
            session=session,
            term=term,
        )
    }

    grade_bands_data = active_scheme.get_grade_bands_data()
    students_results = []

    for enrollment in enrollments:
        student = enrollment.student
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

        if attendance_comp:
            att = attendance_records.get(student.id)
            if att and att.total_meetings > 0:
                assessments_data.append({
                    'title': 'Attendance',
                    'component_type': 'ATTENDANCE',
                    'raw_mark': Decimal(att.times_present),
                    'max_raw_marks': Decimal(att.total_meetings),
                    'weight_percentage': attendance_comp.weight_percentage,
                    'is_absent': False,
                    'is_exempt': False,
                })
            else:
                assessments_data.append({
                    'title': 'Attendance',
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
            decimal_places=active_scheme.decimal_places,
            rounding_rule=active_scheme.rounding_rule,
        )

        if not calculated['is_complete'] or calculated['missing_count'] > 0:
            errors.append(
                f"Student {student.user.get_full_name()} has {calculated['missing_count']} missing mark(s). Missing scores block submission."
            )

        students_results.append({
            'student': student,
            'ca_total': calculated['ca_total'],
            'exam_total': calculated['exam_total'],
            'attendance_total': calculated['attendance_total'],
            'final_score': calculated['final_score'],
            'grade_letter': calculated['grade_letter'],
            'grade_point': calculated['grade_point'],
            'remark': calculated['remark'],
            'breakdown': calculated['breakdown'],
            'is_complete': calculated['is_complete'],
        })

    is_eligible = (len(errors) == 0)
    return is_eligible, errors, students_results


def submit_subject_results(school, class_subject, session, term, teacher_user):
    """
    Submits subject results for School Owner review.
    Blocks submission if missing marks exist or teacher is unauthorized.
    Locks results from direct teacher editing.
    """
    from django.utils import timezone
    from django.db import transaction
    from django.core.exceptions import ValidationError, PermissionDenied
    from apps.schools.models import Role, SchoolMembership
    from apps.academics.models import TeacherAssignment
    from apps.grading.models import (
        GradingScheme,
        SubjectResultSubmission,
        ResultStatus,
        FinalizedSubjectResult,
        ResultAuditLog,
    )

    is_owner = SchoolMembership.objects.filter(user=teacher_user, school=school, role=Role.SCHOOL_OWNER, is_active=True).exists()
    if not is_owner and not teacher_user.is_superuser:
        teacher_prof = getattr(teacher_user, 'teacher_profile', None)
        if not teacher_prof or not TeacherAssignment.objects.filter(
            teacher=teacher_prof,
            class_subject=class_subject,
            school=school,
            is_active=True,
        ).exists():
            raise PermissionDenied("You are not assigned to teach this subject.")

    active_scheme = GradingScheme.objects.filter(school=school, is_active=True).first()
    if not active_scheme:
        raise ValidationError("Cannot submit results without an active grading scheme.")

    submission, created = SubjectResultSubmission.objects.get_or_create(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
        defaults={
            'scheme': active_scheme,
            'scheme_version_used': active_scheme.version,
            'status': ResultStatus.DRAFT,
        }
    )

    if not submission.can_be_submitted:
        raise ValidationError(f"Results cannot be submitted from status '{submission.get_status_display()}'.")

    is_eligible, errors, students_results = validate_results_submission_eligibility(
        school, class_subject, session, term, active_scheme
    )
    if not is_eligible:
        raise ValidationError(errors[0] if len(errors) == 1 else f"{len(errors)} validation errors: {errors[0]}")

    with transaction.atomic():
        from_status = submission.status
        action = 'SUBMIT' if from_status == ResultStatus.DRAFT else 'RESUBMIT'

        total_students = len(students_results)
        avg_score = round_decimal(sum(r['final_score'] for r in students_results) / Decimal(str(total_students)), 2)

        submission.status = ResultStatus.SUBMITTED
        submission.submitted_by = teacher_user
        submission.submitted_at = timezone.now()
        submission.scheme = active_scheme
        submission.scheme_version_used = active_scheme.version
        submission.total_students = total_students
        submission.average_score = avg_score
        submission.rejection_reason = ''
        submission.save()

        # Update or create FinalizedSubjectResult records
        for row in students_results:
            clean_breakdown = []
            for b in row.get('breakdown', []):
                clean_breakdown.append({
                    k: (str(v) if isinstance(v, Decimal) else v)
                    for k, v in b.items()
                })

            FinalizedSubjectResult.objects.update_or_create(
                school=school,
                student=row['student'],
                class_subject=class_subject,
                session=session,
                term=term,
                defaults={
                    'submission': submission,
                    'scheme': active_scheme,
                    'scheme_version_used': active_scheme.version,
                    'status': ResultStatus.SUBMITTED,
                    'ca_total': row['ca_total'],
                    'exam_total': row['exam_total'],
                    'attendance_total': row['attendance_total'],
                    'final_score': row['final_score'],
                    'grade_letter': row['grade_letter'],
                    'grade_point': row['grade_point'],
                    'remark': row['remark'],
                    'breakdown_snapshot': clean_breakdown,
                    'finalized_by': teacher_user,
                }
            )

        ResultAuditLog.objects.create(
            school=school,
            submission=submission,
            actor=teacher_user,
            action=action,
            from_status=from_status,
            to_status=ResultStatus.SUBMITTED,
            reason="Submitted for School Owner review.",
        )

    return submission


def approve_subject_results(school, class_subject, session, term, owner_user):
    """
    School Owner approves a submitted result batch.
    Re-validates submitted data on the server.
    Approved results are locked but not yet published to students.
    """
    from django.utils import timezone
    from django.db import transaction
    from django.core.exceptions import ValidationError, PermissionDenied
    from apps.schools.models import Role, SchoolMembership
    from apps.grading.models import (
        SubjectResultSubmission,
        ResultStatus,
        FinalizedSubjectResult,
        ResultAuditLog,
    )

    is_owner = SchoolMembership.objects.filter(user=owner_user, school=school, role=Role.SCHOOL_OWNER, is_active=True).exists()
    if not is_owner and not owner_user.is_superuser:
        raise PermissionDenied("Only School Owners are authorized to approve results.")

    submission = SubjectResultSubmission.objects.filter(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
    ).first()

    if not submission:
        raise ValidationError("No submission record found for this subject and term.")

    if not submission.can_be_approved:
        raise ValidationError(f"Cannot approve submission in status '{submission.get_status_display()}'.")

    # Re-validate on server
    is_eligible, errors, _ = validate_results_submission_eligibility(
        school, class_subject, session, term, submission.scheme
    )
    if not is_eligible:
        raise ValidationError(f"Server re-validation failed: {errors[0]}")

    with transaction.atomic():
        submission.status = ResultStatus.APPROVED
        submission.reviewed_by = owner_user
        submission.reviewed_at = timezone.now()
        submission.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'updated_at'])

        FinalizedSubjectResult.objects.filter(submission=submission).update(status=ResultStatus.APPROVED)

        ResultAuditLog.objects.create(
            school=school,
            submission=submission,
            actor=owner_user,
            action='APPROVE',
            from_status=ResultStatus.SUBMITTED,
            to_status=ResultStatus.APPROVED,
            reason="Approved by School Owner. Ready for publication.",
        )

    return submission


def reject_subject_results(school, class_subject, session, term, owner_user, reason: str):
    """
    School Owner rejects a submitted result batch with a mandatory reason.
    Enables controlled correction and resubmission by the teacher.
    """
    from django.utils import timezone
    from django.db import transaction
    from django.core.exceptions import ValidationError, PermissionDenied
    from apps.schools.models import Role, SchoolMembership
    from apps.grading.models import (
        SubjectResultSubmission,
        ResultStatus,
        FinalizedSubjectResult,
        ResultAuditLog,
    )

    is_owner = SchoolMembership.objects.filter(user=owner_user, school=school, role=Role.SCHOOL_OWNER, is_active=True).exists()
    if not is_owner and not owner_user.is_superuser:
        raise PermissionDenied("Only School Owners are authorized to reject submissions.")

    clean_reason = (reason or '').strip()
    if not clean_reason:
        raise ValidationError("A rejection reason is required.")

    submission = SubjectResultSubmission.objects.filter(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
    ).first()

    if not submission:
        raise ValidationError("No submission record found for this subject and term.")

    if submission.status not in [ResultStatus.SUBMITTED, ResultStatus.APPROVED]:
        raise ValidationError(f"Cannot reject submission in status '{submission.get_status_display()}'.")

    with transaction.atomic():
        from_status = submission.status
        submission.status = ResultStatus.REJECTED
        submission.reviewed_by = owner_user
        submission.reviewed_at = timezone.now()
        submission.rejection_reason = clean_reason
        submission.save(update_fields=['status', 'reviewed_by', 'reviewed_at', 'rejection_reason', 'updated_at'])

        FinalizedSubjectResult.objects.filter(submission=submission).update(status=ResultStatus.REJECTED)

        ResultAuditLog.objects.create(
            school=school,
            submission=submission,
            actor=owner_user,
            action='REJECT',
            from_status=from_status,
            to_status=ResultStatus.REJECTED,
            reason=clean_reason,
        )

    return submission


def publish_subject_results(school, class_subject, session, term, owner_user):
    """
    School Owner publishes approved results, making them visible to students.
    Only approved results can be published.
    """
    from django.utils import timezone
    from django.db import transaction
    from django.core.exceptions import ValidationError, PermissionDenied
    from apps.schools.models import Role, SchoolMembership
    from apps.grading.models import (
        SubjectResultSubmission,
        ResultStatus,
        FinalizedSubjectResult,
        ResultAuditLog,
    )

    is_owner = SchoolMembership.objects.filter(user=owner_user, school=school, role=Role.SCHOOL_OWNER, is_active=True).exists()
    if not is_owner and not owner_user.is_superuser:
        raise PermissionDenied("Only School Owners are authorized to publish results.")

    submission = SubjectResultSubmission.objects.filter(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
    ).first()

    if not submission:
        raise ValidationError("No submission record found for this subject and term.")

    if not submission.can_be_published:
        raise ValidationError(f"Only owner-approved results can be published. Current status: '{submission.get_status_display()}'.")

    with transaction.atomic():
        submission.status = ResultStatus.PUBLISHED
        submission.published_by = owner_user
        submission.published_at = timezone.now()
        submission.save(update_fields=['status', 'published_by', 'published_at', 'updated_at'])

        FinalizedSubjectResult.objects.filter(submission=submission).update(status=ResultStatus.PUBLISHED)

        ResultAuditLog.objects.create(
            school=school,
            submission=submission,
            actor=owner_user,
            action='PUBLISH',
            from_status=ResultStatus.APPROVED,
            to_status=ResultStatus.PUBLISHED,
            reason="Results published and made visible to enrolled students.",
        )

    return submission


def reopen_subject_results_for_correction(school, class_subject, session, term, owner_user, reason: str):
    """
    Explicit authorized correction workflow for published results.
    Un-publishes results so students cannot see incomplete edits, and enables teacher correction.
    """
    from django.db import transaction
    from django.core.exceptions import ValidationError, PermissionDenied
    from apps.schools.models import Role, SchoolMembership
    from apps.grading.models import (
        SubjectResultSubmission,
        ResultStatus,
        FinalizedSubjectResult,
        ResultAuditLog,
    )

    is_owner = SchoolMembership.objects.filter(user=owner_user, school=school, role=Role.SCHOOL_OWNER, is_active=True).exists()
    if not is_owner and not owner_user.is_superuser:
        raise PermissionDenied("Only School Owners are authorized to reopen results for correction.")

    clean_reason = (reason or '').strip()
    if not clean_reason:
        raise ValidationError("A reason for reopening results for correction is required.")

    submission = SubjectResultSubmission.objects.filter(
        school=school,
        class_subject=class_subject,
        session=session,
        term=term,
    ).first()

    if not submission:
        raise ValidationError("No submission record found for this subject and term.")

    if submission.status != ResultStatus.PUBLISHED:
        raise ValidationError("Only published results can be reopened for correction.")

    with transaction.atomic():
        submission.status = ResultStatus.REJECTED
        submission.rejection_reason = f"Correction authorized: {clean_reason}"
        submission.save(update_fields=['status', 'rejection_reason', 'updated_at'])

        FinalizedSubjectResult.objects.filter(submission=submission).update(status=ResultStatus.REJECTED)

        ResultAuditLog.objects.create(
            school=school,
            submission=submission,
            actor=owner_user,
            action='REOPEN_CORRECTION',
            from_status=ResultStatus.PUBLISHED,
            to_status=ResultStatus.REJECTED,
            reason=clean_reason,
        )

    return submission


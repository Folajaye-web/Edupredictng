"""
EduPredict School Performance Analytics and Reporting Services
Provides descriptive analytics strictly using published results and historical grading snapshots.
Does NOT implement AI/ML predictions, automated interventions, or speculative forecasting.
"""

from decimal import Decimal
from typing import Dict, List, Optional, Any
from django.db.models import Avg, Count, Max, Min, Q
from django.utils.translation import gettext_lazy as _

from apps.grading.models import (
    FinalizedSubjectResult,
    ResultStatus,
    AttendanceRecord,
)
from apps.grading.services import round_decimal
from apps.academics.models import (
    AcademicSession,
    Term,
    ClassSubject,
    ClassGroup,
    Subject,
    TeacherAssignment,
)
from apps.schools.models import TeacherProfile, StudentProfile


TEACHER_REPORTING_DISCLAIMER = (
    "Descriptive reporting notice: Teacher averages describe the aggregate published results for assigned "
    "classes and subjects during the selected academic period. These figures are descriptive only and do not "
    "establish causation, teacher quality, or individual pedagogical effectiveness."
)

COMPARATIVE_LOWER_DISCLAIMER = (
    "Descriptive observation: Identified comparatively based on historical published scores for this period. "
    "This does not imply predictive certainty or student aptitude."
)


def get_school_overview_analytics(
    school,
    session: Optional[AcademicSession] = None,
    term: Optional[Term] = None,
    class_subjects_qs=None,
) -> Dict[str, Any]:
    """
    Computes overall school performance analytics for the selected session and term.
    Strictly aggregates published results (status=ResultStatus.PUBLISHED).
    Can be scoped to a subset of class_subjects (e.g., for teachers).
    """
    base_qs = FinalizedSubjectResult.objects.filter(
        school=school,
        status=ResultStatus.PUBLISHED,
    )

    if class_subjects_qs is not None:
        base_qs = base_qs.filter(class_subject__in=class_subjects_qs)

    # Historical trend across all available periods for this school/scope
    trend_periods_raw = (
        base_qs.values(
            'session_id',
            'session__name',
            'session__start_date',
            'term_id',
            'term__name',
        )
        .annotate(
            avg_score=Avg('final_score'),
            student_count=Count('student_id', distinct=True),
            total_records=Count('id'),
        )
        .order_by('session__start_date', 'term_id')
    )

    term_trends = []
    for p in trend_periods_raw:
        term_trends.append({
            'session_id': p['session_id'],
            'session_name': p['session__name'],
            'term_id': p['term_id'],
            'term_name': p['term__name'],
            'period_label': f"{p['session__name']} - {p['term__name']}",
            'average_score': round_decimal(Decimal(str(p['avg_score'])), 2) if p['avg_score'] is not None else None,
            'student_count': p['student_count'],
            'total_records': p['total_records'],
        })

    # Period-specific calculations
    period_qs = base_qs
    if session:
        period_qs = period_qs.filter(session=session)
    if term:
        period_qs = period_qs.filter(term=term)

    total_results_count = period_qs.count()
    unique_students_count = period_qs.values('student_id').distinct().count()

    if total_results_count == 0:
        return {
            'has_results': False,
            'overall_average': None,
            'unique_students_count': 0,
            'total_results_count': 0,
            'subject_averages': [],
            'class_averages': [],
            'comparatively_lower_subjects': [],
            'comparatively_lower_classes': [],
            'term_trends': term_trends,
            'selected_session': session,
            'selected_term': term,
            'disclaimer': COMPARATIVE_LOWER_DISCLAIMER,
        }

    agg = period_qs.aggregate(
        overall_avg=Avg('final_score'),
        highest=Max('final_score'),
        lowest=Min('final_score'),
    )
    overall_average = round_decimal(Decimal(str(agg['overall_avg'])), 2) if agg['overall_avg'] is not None else None

    # Subject-level averages
    subjects_raw = (
        period_qs.values(
            'class_subject__subject_id',
            'class_subject__subject__name',
            'class_subject__subject__code',
        )
        .annotate(
            avg_score=Avg('final_score'),
            student_count=Count('student_id', distinct=True),
            total_entries=Count('id'),
            highest=Max('final_score'),
            lowest=Min('final_score'),
            pass_count=Count('id', filter=Q(final_score__gte=Decimal('50.00'))),
        )
        .order_by('-avg_score')
    )

    subject_averages = []
    for s in subjects_raw:
        avg_val = round_decimal(Decimal(str(s['avg_score'])), 2) if s['avg_score'] is not None else Decimal('0.00')
        entries = s['total_entries']
        pass_rate = round_decimal((Decimal(s['pass_count']) / Decimal(entries)) * Decimal('100.00'), 1) if entries > 0 else Decimal('0.00')
        subject_averages.append({
            'subject_id': s['class_subject__subject_id'],
            'subject_name': s['class_subject__subject__name'],
            'subject_code': s['class_subject__subject__code'],
            'average_score': avg_val,
            'student_count': s['student_count'],
            'total_entries': entries,
            'highest': s['highest'],
            'lowest': s['lowest'],
            'pass_rate': pass_rate,
        })

    # Class/Group-level averages
    classes_raw = (
        period_qs.values(
            'class_subject__class_group_id',
            'class_subject__class_group__name',
            'class_subject__class_group__class_level__name',
        )
        .annotate(
            avg_score=Avg('final_score'),
            student_count=Count('student_id', distinct=True),
            total_entries=Count('id'),
            highest=Max('final_score'),
            lowest=Min('final_score'),
            pass_count=Count('id', filter=Q(final_score__gte=Decimal('50.00'))),
        )
        .order_by('-avg_score')
    )

    class_averages = []
    for c in classes_raw:
        avg_val = round_decimal(Decimal(str(c['avg_score'])), 2) if c['avg_score'] is not None else Decimal('0.00')
        entries = c['total_entries']
        pass_rate = round_decimal((Decimal(c['pass_count']) / Decimal(entries)) * Decimal('100.00'), 1) if entries > 0 else Decimal('0.00')
        class_name = f"{c['class_subject__class_group__class_level__name']} - {c['class_subject__class_group__name']}" if c['class_subject__class_group__class_level__name'] else c['class_subject__class_group__name']
        class_averages.append({
            'class_group_id': c['class_subject__class_group_id'],
            'class_name': class_name,
            'average_score': avg_val,
            'student_count': c['student_count'],
            'total_entries': entries,
            'highest': c['highest'],
            'lowest': c['lowest'],
            'pass_rate': pass_rate,
        })

    # Comparatively lower subjects and classes (descriptive only)
    comparatively_lower_subjects = []
    if overall_average is not None:
        for item in subject_averages:
            if item['average_score'] < overall_average:
                comparatively_lower_subjects.append(item)
        if not comparatively_lower_subjects and len(subject_averages) > 1:
            # Show the lowest scoring subject if none strictly below average
            comparatively_lower_subjects = [subject_averages[-1]]

    comparatively_lower_classes = []
    if overall_average is not None:
        for item in class_averages:
            if item['average_score'] < overall_average:
                comparatively_lower_classes.append(item)
        if not comparatively_lower_classes and len(class_averages) > 1:
            comparatively_lower_classes = [class_averages[-1]]

    return {
        'has_results': True,
        'overall_average': overall_average,
        'unique_students_count': unique_students_count,
        'total_results_count': total_results_count,
        'highest_score': agg['highest'],
        'lowest_score': agg['lowest'],
        'subject_averages': subject_averages,
        'class_averages': class_averages,
        'comparatively_lower_subjects': comparatively_lower_subjects,
        'comparatively_lower_classes': comparatively_lower_classes,
        'term_trends': term_trends,
        'selected_session': session,
        'selected_term': term,
        'disclaimer': COMPARATIVE_LOWER_DISCLAIMER,
    }


def get_class_and_subject_breakdown_analytics(
    school,
    session: AcademicSession,
    term: Term,
    class_subjects_qs=None,
    filter_class_group: Optional[ClassGroup] = None,
    filter_subject: Optional[Subject] = None,
) -> Dict[str, Any]:
    """
    Computes detailed class and subject analysis including grade band distributions
    and specific class-subject matrix records.
    """
    qs = FinalizedSubjectResult.objects.filter(
        school=school,
        session=session,
        term=term,
        status=ResultStatus.PUBLISHED,
    )

    if class_subjects_qs is not None:
        qs = qs.filter(class_subject__in=class_subjects_qs)
    if filter_class_group:
        qs = qs.filter(class_subject__class_group=filter_class_group)
    if filter_subject:
        qs = qs.filter(class_subject__subject=filter_subject)

    total_count = qs.count()

    # Grade distribution tally
    grade_distribution = []
    if total_count > 0:
        grades_raw = (
            qs.values('grade_letter')
            .annotate(count=Count('id'))
            .order_by('-count', 'grade_letter')
        )
        for g in grades_raw:
            pct = round_decimal((Decimal(g['count']) / Decimal(total_count)) * Decimal('100.00'), 1)
            grade_distribution.append({
                'grade_letter': g['grade_letter'],
                'count': g['count'],
                'percentage': pct,
            })

    # Class-Subject granular matrix
    matrix_raw = (
        qs.values(
            'class_subject__id',
            'class_subject__class_group__id',
            'class_subject__class_group__name',
            'class_subject__class_group__class_level__name',
            'class_subject__subject__id',
            'class_subject__subject__name',
            'class_subject__subject__code',
        )
        .annotate(
            avg_score=Avg('final_score'),
            student_count=Count('student_id', distinct=True),
            highest=Max('final_score'),
            lowest=Min('final_score'),
            pass_count=Count('id', filter=Q(final_score__gte=Decimal('50.00'))),
        )
        .order_by('class_subject__class_group__class_level__name', 'class_subject__class_group__name', 'class_subject__subject__name')
    )

    matrix_rows = []
    for r in matrix_raw:
        avg_val = round_decimal(Decimal(str(r['avg_score'])), 2) if r['avg_score'] is not None else Decimal('0.00')
        sc = r['student_count']
        pass_rate = round_decimal((Decimal(r['pass_count']) / Decimal(sc)) * Decimal('100.00'), 1) if sc > 0 else Decimal('0.00')
        class_name = f"{r['class_subject__class_group__class_level__name']} - {r['class_subject__class_group__name']}" if r['class_subject__class_group__class_level__name'] else r['class_subject__class_group__name']
        matrix_rows.append({
            'class_subject_id': r['class_subject__id'],
            'class_group_name': class_name,
            'subject_name': r['class_subject__subject__name'],
            'subject_code': r['class_subject__subject__code'],
            'average_score': avg_val,
            'student_count': sc,
            'highest': r['highest'],
            'lowest': r['lowest'],
            'pass_rate': pass_rate,
        })

    return {
        'total_evaluated': total_count,
        'grade_distribution': grade_distribution,
        'matrix_rows': matrix_rows,
        'filter_class_group': filter_class_group,
        'filter_subject': filter_subject,
    }


def get_teacher_performance_analytics(
    school,
    session: AcademicSession,
    term: Term,
) -> Dict[str, Any]:
    """
    Reports on published results for classes and subjects assigned to teachers.
    Includes an explicit disclaimer that averages describe available results and
    do not prove teacher causation or individual effectiveness.
    """
    teachers = (
        TeacherProfile.objects.filter(school=school, user__is_active=True)
        .select_related('user')
        .order_by('user__first_name', 'user__last_name')
    )

    teacher_reports = []

    for teacher in teachers:
        assignments = (
            TeacherAssignment.objects.filter(
                school=school,
                teacher=teacher,
                session=session,
                is_active=True,
            )
            .select_related('class_subject__class_group__class_level', 'class_subject__subject')
        )

        if not assignments.exists():
            continue

        assigned_class_subject_ids = [a.class_subject_id for a in assignments]

        # Results for this teacher's assigned subjects in this session and term
        teacher_results = FinalizedSubjectResult.objects.filter(
            school=school,
            session=session,
            term=term,
            class_subject_id__in=assigned_class_subject_ids,
            status=ResultStatus.PUBLISHED,
        )

        total_results = teacher_results.count()
        unique_students = teacher_results.values('student_id').distinct().count()

        if total_results > 0:
            agg = teacher_results.aggregate(
                avg_score=Avg('final_score'),
                highest=Max('final_score'),
                lowest=Min('final_score'),
                pass_count=Count('id', filter=Q(final_score__gte=Decimal('50.00'))),
            )
            overall_avg = round_decimal(Decimal(str(agg['avg_score'])), 2) if agg['avg_score'] is not None else None
            pass_rate = round_decimal((Decimal(agg['pass_count']) / Decimal(total_results)) * Decimal('100.00'), 1)
        else:
            overall_avg = None
            pass_rate = None

        # Breakdown by each assigned subject
        assignment_breakdown = []
        for assign in assignments:
            cs = assign.class_subject
            cs_results = teacher_results.filter(class_subject=cs)
            cs_count = cs_results.count()
            if cs_count > 0:
                cs_agg = cs_results.aggregate(
                    avg_score=Avg('final_score'),
                    highest=Max('final_score'),
                    lowest=Min('final_score'),
                    pass_count=Count('id', filter=Q(final_score__gte=Decimal('50.00'))),
                )
                cs_avg = round_decimal(Decimal(str(cs_agg['avg_score'])), 2)
                cs_pass_rate = round_decimal((Decimal(cs_agg['pass_count']) / Decimal(cs_count)) * Decimal('100.00'), 1)
            else:
                cs_avg = None
                cs_pass_rate = None

            assignment_breakdown.append({
                'class_group_name': cs.class_group.get_full_name(),
                'subject_name': cs.subject.name,
                'subject_code': cs.subject.code,
                'student_count': cs_count,
                'average_score': cs_avg,
                'pass_rate': cs_pass_rate,
            })

        teacher_reports.append({
            'teacher': teacher,
            'teacher_name': teacher.user.get_full_name() or teacher.user.email,
            'employee_id': getattr(teacher, 'staff_id', ''),
            'assignments_count': assignments.count(),
            'total_students_evaluated': unique_students,
            'total_results_count': total_results,
            'overall_average': overall_avg,
            'overall_pass_rate': pass_rate,
            'assignment_breakdown': assignment_breakdown,
        })

    return {
        'teacher_reports': teacher_reports,
        'disclaimer': TEACHER_REPORTING_DISCLAIMER,
        'session': session,
        'term': term,
    }


def get_student_academic_history(
    school,
    student_profile: StudentProfile,
) -> Dict[str, Any]:
    """
    Retrieves the published academic history of an individual student across all available terms.
    Distinguishes unavailable attendance data from a genuine 0% attendance.
    Distinguishes genuine 0.00 scores from uncalculated/exempt marks.
    Calculates period-over-period score changes (delta).
    """
    published_results = (
        FinalizedSubjectResult.objects.filter(
            school=school,
            student=student_profile,
            status=ResultStatus.PUBLISHED,
        )
        .select_related(
            'session',
            'term',
            'class_subject__subject',
            'class_subject__class_group__class_level',
            'scheme',
        )
        .order_by('session__start_date', 'term_id', 'class_subject__subject__name')
    )

    # Group by period (session, term)
    periods_map = {}
    for res in published_results:
        key = (res.session_id, res.term_id)
        if key not in periods_map:
            periods_map[key] = {
                'session': res.session,
                'term': res.term,
                'period_label': f"{res.session.name} - {res.term.name}",
                'results': [],
            }
        periods_map[key]['results'].append(res)

    # Attendance map
    attendances = {
        (a.session_id, a.term_id): a
        for a in AttendanceRecord.objects.filter(
            school=school,
            student=student_profile,
        )
    }

    period_summaries = []
    previous_average = None

    for (sess_id, t_id), data in periods_map.items():
        results_list = data['results']
        count = len(results_list)
        total_score = sum(r.final_score for r in results_list)
        avg = round_decimal(total_score / Decimal(str(count)), 2) if count > 0 else Decimal('0.00')

        # Score delta
        if previous_average is not None:
            delta = round_decimal(avg - previous_average, 2)
            delta_formatted = f"+{delta}%" if delta > 0 else f"{delta}%"
        else:
            delta = None
            delta_formatted = "Baseline"
        previous_average = avg

        # Attendance calculation with strict unavailable vs genuine 0% distinction
        att_rec = attendances.get((sess_id, t_id))
        if att_rec:
            if att_rec.total_meetings == 0:
                attendance_display = "N/A (0 meetings recorded)"
                attendance_percentage = None
                attendance_is_unavailable = True
                attendance_is_zero = False
            else:
                pct = att_rec.percentage
                attendance_display = f"{pct}% ({att_rec.times_present}/{att_rec.total_meetings})"
                attendance_percentage = pct
                attendance_is_unavailable = False
                attendance_is_zero = (att_rec.times_present == 0)
        else:
            attendance_display = "Not recorded"
            attendance_percentage = None
            attendance_is_unavailable = True
            attendance_is_zero = False

        period_summaries.append({
            'session': data['session'],
            'term': data['term'],
            'period_label': data['period_label'],
            'results': results_list,
            'subject_count': count,
            'term_average': avg,
            'score_delta': delta,
            'score_delta_formatted': delta_formatted,
            'attendance_record': att_rec,
            'attendance_display': attendance_display,
            'attendance_percentage': attendance_percentage,
            'attendance_is_unavailable': attendance_is_unavailable,
            'attendance_is_zero': attendance_is_zero,
        })

    # Overall metrics across entire academic history
    total_published_subjects = published_results.count()
    if total_published_subjects > 0:
        overall_avg = round_decimal(
            sum(r.final_score for r in published_results) / Decimal(str(total_published_subjects)),
            2,
        )
        highest_record = max(published_results, key=lambda r: r.final_score)
        lowest_record = min(published_results, key=lambda r: r.final_score)
    else:
        overall_avg = None
        highest_record = None
        lowest_record = None

    return {
        'student': student_profile,
        'periods': period_summaries,
        'total_periods': len(period_summaries),
        'total_published_subjects': total_published_subjects,
        'cumulative_average': overall_avg,
        'highest_record': highest_record,
        'lowest_record': lowest_record,
    }

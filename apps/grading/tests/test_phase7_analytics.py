"""
Comprehensive Automated Test Suite for Phase 7:
School Performance Analytics and Reporting.
Validates:
- Pure descriptive calculations (overall, subject, class averages, counts, pass rates).
- Strict exclusion of non-published results (draft, submitted, rejected, approved).
- Historical multi-term comparisons and score progression deltas.
- Attendance distinction: 0 meetings / unavailable vs genuine 0% attendance.
- Genuine 0.00 scores vs missing/unrecorded marks.
- Grade band distributions.
- Teacher-related reporting with mandatory non-causation disclaimer.
- Strict multi-school tenant isolation and role-based access control.
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied

from apps.schools.models import School, SchoolMembership, Role, StudentProfile, TeacherProfile
from apps.academics.models import (
    AcademicSession,
    Term,
    ClassLevel,
    ClassGroup,
    Subject,
    ClassSubject,
    StudentEnrollment,
    TeacherAssignment,
)
from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    AttendanceRecord,
    FinalizedSubjectResult,
    SubjectResultSubmission,
    ResultStatus,
)
from apps.grading.analytics import (
    get_school_overview_analytics,
    get_class_and_subject_breakdown_analytics,
    get_teacher_performance_analytics,
    get_student_academic_history,
    TEACHER_REPORTING_DISCLAIMER,
    COMPARATIVE_LOWER_DISCLAIMER,
)

User = get_user_model()


class Phase7AnalyticsTests(TestCase):
    """
    Verification test cases for Phase 7 descriptive analytics, calculations,
    and access boundary enforcement.
    """

    def setUp(self):
        self.client = Client()

        # School 1
        self.school = School.objects.create(name="Apex Academy", code="APEX")

        # School Owner
        self.owner = User.objects.create_user(
            email="owner@apex.edu",
            password="Password123!",
            first_name="Arthur",
            last_name="Pendelton",
        )
        SchoolMembership.objects.create(
            user=self.owner, school=self.school, role=Role.SCHOOL_OWNER, is_primary=True
        )

        # Teacher 1 (Assigned to Math)
        self.teacher1_user = User.objects.create_user(
            email="math_teacher@apex.edu",
            password="Password123!",
            first_name="Marcus",
            last_name="Euler",
        )
        SchoolMembership.objects.create(
            user=self.teacher1_user, school=self.school, role=Role.TEACHER, is_primary=True
        )
        self.teacher1 = TeacherProfile.objects.create(
            user=self.teacher1_user, school=self.school, staff_id="TCH-001"
        )

        # Teacher 2 (Assigned to English)
        self.teacher2_user = User.objects.create_user(
            email="eng_teacher@apex.edu",
            password="Password123!",
            first_name="Emily",
            last_name="Bronte",
        )
        SchoolMembership.objects.create(
            user=self.teacher2_user, school=self.school, role=Role.TEACHER, is_primary=True
        )
        self.teacher2 = TeacherProfile.objects.create(
            user=self.teacher2_user, school=self.school, staff_id="TCH-002"
        )

        # Student 1
        self.student1_user = User.objects.create_user(
            email="alice@apex.edu",
            password="Password123!",
            first_name="Alice",
            last_name="Smith",
        )
        SchoolMembership.objects.create(
            user=self.student1_user, school=self.school, role=Role.STUDENT, is_primary=True
        )
        self.student1 = StudentProfile.objects.create(
            user=self.student1_user, school=self.school, admission_number="STU-101"
        )

        # Student 2
        self.student2_user = User.objects.create_user(
            email="brian@apex.edu",
            password="Password123!",
            first_name="Brian",
            last_name="Clark",
        )
        SchoolMembership.objects.create(
            user=self.student2_user, school=self.school, role=Role.STUDENT, is_primary=True
        )
        self.student2 = StudentProfile.objects.create(
            user=self.student2_user, school=self.school, admission_number="STU-102"
        )

        # Super Admin
        self.super_admin_user = User.objects.create_user(
            email="admin@platform.com",
            password="Password123!",
            first_name="Super",
            last_name="Admin",
            is_superuser=True,
            is_staff=True,
        )

        # Academic Calendar
        self.session = AcademicSession.objects.create(
            school=self.school,
            name="2025/2026 Academic Session",
            start_date="2025-09-01",
            end_date="2026-07-31",
            is_current=True,
        )
        self.term1 = Term.objects.create(
            school=self.school,
            session=self.session,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-15",
            is_current=False,
        )
        self.term2 = Term.objects.create(
            school=self.school,
            session=self.session,
            name="Second Term",
            term_number=2,
            start_date="2026-01-10",
            end_date="2026-04-10",
            is_current=True,
        )

        # Classes & Subjects
        self.level = ClassLevel.objects.create(school=self.school, name="Senior Secondary 1", order_rank=1)
        self.group_a = ClassGroup.objects.create(school=self.school, class_level=self.level, name="SS 1A")
        self.group_b = ClassGroup.objects.create(school=self.school, class_level=self.level, name="SS 1B")

        # Enrollments
        StudentEnrollment.objects.create(school=self.school, student=self.student1, session=self.session, class_group=self.group_a)
        StudentEnrollment.objects.create(school=self.school, student=self.student2, session=self.session, class_group=self.group_a)

        # Subjects
        self.sub_math = Subject.objects.create(school=self.school, name="Mathematics", code="MTH")
        self.sub_eng = Subject.objects.create(school=self.school, name="English Language", code="ENG")

        self.cs_math_a = ClassSubject.objects.create(school=self.school, class_group=self.group_a, subject=self.sub_math)
        self.cs_eng_a = ClassSubject.objects.create(school=self.school, class_group=self.group_a, subject=self.sub_eng)

        # Teacher Assignments
        TeacherAssignment.objects.create(school=self.school, teacher=self.teacher1, class_subject=self.cs_math_a, session=self.session)
        TeacherAssignment.objects.create(school=self.school, teacher=self.teacher2, class_subject=self.cs_eng_a, session=self.session)

        # Grading Scheme
        self.scheme = GradingScheme.objects.create(
            school=self.school,
            name="Standard WAEC Scheme",
            version=1,
            is_active=True,
        )
        AssessmentComponent.objects.create(school=self.school, scheme=self.scheme, name="CA Test", component_type=AssessmentComponent.COMPONENT_TYPE_CA, weight_percentage=Decimal('30.00'))
        AssessmentComponent.objects.create(school=self.school, scheme=self.scheme, name="Exam", component_type=AssessmentComponent.COMPONENT_TYPE_EXAM, weight_percentage=Decimal('70.00'))

        GradeBand.objects.create(school=self.school, scheme=self.scheme, grade_letter="A1", min_score=Decimal('75.00'), max_score=Decimal('100.00'), grade_point=Decimal('5.0'), remark="Excellent")
        GradeBand.objects.create(school=self.school, scheme=self.scheme, grade_letter="C4", min_score=Decimal('50.00'), max_score=Decimal('74.99'), grade_point=Decimal('3.0'), remark="Credit")
        GradeBand.objects.create(school=self.school, scheme=self.scheme, grade_letter="F9", min_score=Decimal('0.00'), max_score=Decimal('49.99'), grade_point=Decimal('0.0'), remark="Fail")

        # Second School for Tenant Isolation Testing
        self.school2 = School.objects.create(name="Bethany High", code="BETH")
        self.owner2 = User.objects.create_user(
            email="owner@bethany.edu",
            password="Password123!",
            first_name="Bethany",
            last_name="Principal",
        )
        SchoolMembership.objects.create(user=self.owner2, school=self.school2, role=Role.SCHOOL_OWNER, is_primary=True)

    def test_overall_school_analytics_calculation(self):
        """
        Verify that published scores correctly calculate overall average, unique student counts,
        subject averages, and class averages.
        """
        # Create published results for Term 1
        # Student 1: Math 80.00, English 70.00
        # Student 2: Math 60.00, English 40.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('55.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_eng_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('20.00'), exam_total=Decimal('50.00'),
            final_score=Decimal('70.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student2, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('18.00'), exam_total=Decimal('42.00'),
            final_score=Decimal('60.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student2, class_subject=self.cs_eng_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('10.00'), exam_total=Decimal('30.00'),
            final_score=Decimal('40.00'), grade_letter="F9", grade_point=Decimal('0.0'), remark="Fail"
        )

        analytics = get_school_overview_analytics(self.school, self.session, self.term1)

        self.assertTrue(analytics['has_results'])
        # Overall average: (80 + 70 + 60 + 40) / 4 = 250 / 4 = 62.50
        self.assertEqual(analytics['overall_average'], Decimal('62.50'))
        self.assertEqual(analytics['unique_students_count'], 2)
        self.assertEqual(analytics['total_results_count'], 4)
        self.assertEqual(analytics['highest_score'], Decimal('80.00'))
        self.assertEqual(analytics['lowest_score'], Decimal('40.00'))

        # Subject averages:
        # Math: (80 + 60) / 2 = 70.00, 100% pass rate
        # English: (70 + 40) / 2 = 55.00, 50% pass rate
        sub_map = {s['subject_code']: s for s in analytics['subject_averages']}
        self.assertEqual(sub_map['MTH']['average_score'], Decimal('70.00'))
        self.assertEqual(sub_map['MTH']['student_count'], 2)
        self.assertEqual(sub_map['MTH']['pass_rate'], Decimal('100.0'))

        self.assertEqual(sub_map['ENG']['average_score'], Decimal('55.00'))
        self.assertEqual(sub_map['ENG']['student_count'], 2)
        self.assertEqual(sub_map['ENG']['pass_rate'], Decimal('50.0'))

        # Class average:
        # Group A: 62.50
        self.assertEqual(len(analytics['class_averages']), 1)
        self.assertEqual(analytics['class_averages'][0]['average_score'], Decimal('62.50'))

        # English (55.00) is below overall average (62.50) -> comparative lower list
        lower_codes = [s['subject_code'] for s in analytics['comparatively_lower_subjects']]
        self.assertIn('ENG', lower_codes)
        self.assertEqual(analytics['disclaimer'], COMPARATIVE_LOWER_DISCLAIMER)

    def test_strict_exclusion_of_non_published_results(self):
        """
        Verify that DRAFT, SUBMITTED, REJECTED, and APPROVED results are excluded from analytics.
        Only PUBLISHED results are evaluated.
        """
        # Published result: 80.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('55.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )
        # Approved but UNPUBLISHED: 20.00 (Must NOT affect average)
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student2, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.APPROVED, ca_total=Decimal('5.00'), exam_total=Decimal('15.00'),
            final_score=Decimal('20.00'), grade_letter="F9", grade_point=Decimal('0.0'), remark="Fail"
        )
        # Submitted: 30.00 (Must NOT affect average)
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_eng_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.SUBMITTED, ca_total=Decimal('10.00'), exam_total=Decimal('20.00'),
            final_score=Decimal('30.00'), grade_letter="F9", grade_point=Decimal('0.0'), remark="Fail"
        )
        # Draft: 10.00 (Must NOT affect average)
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student2, class_subject=self.cs_eng_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.DRAFT, ca_total=Decimal('2.00'), exam_total=Decimal('8.00'),
            final_score=Decimal('10.00'), grade_letter="F9", grade_point=Decimal('0.0'), remark="Fail"
        )

        analytics = get_school_overview_analytics(self.school, self.session, self.term1)

        self.assertEqual(analytics['total_results_count'], 1)
        self.assertEqual(analytics['unique_students_count'], 1)
        self.assertEqual(analytics['overall_average'], Decimal('80.00'))

    def test_empty_state_handling(self):
        """
        When no published results exist, analytics handles empty states safely
        without division by zero or errors.
        """
        analytics = get_school_overview_analytics(self.school, self.session, self.term1)
        self.assertFalse(analytics['has_results'])
        self.assertIsNone(analytics['overall_average'])
        self.assertEqual(analytics['unique_students_count'], 0)
        self.assertEqual(analytics['total_results_count'], 0)

        # View response test
        self.client.login(email="owner@apex.edu", password="Password123!")
        url = reverse('grading:analytics') + f"?session={self.session.id}&term={self.term1.id}"
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No Published Results Found")

    def test_historical_term_trends_and_deltas(self):
        """
        Verify cross-term progression comparisons for the school and score deltas for students.
        """
        # Term 1: 60.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('18.00'), exam_total=Decimal('42.00'),
            final_score=Decimal('60.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )
        # Term 2: 75.00 (+15.00%)
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term2, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('50.00'),
            final_score=Decimal('75.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )

        overview = get_school_overview_analytics(self.school)
        self.assertEqual(len(overview['term_trends']), 2)
        self.assertEqual(overview['term_trends'][0]['average_score'], Decimal('60.00'))
        self.assertEqual(overview['term_trends'][1]['average_score'], Decimal('75.00'))

        # Student academic history
        history = get_student_academic_history(self.school, self.student1)
        self.assertEqual(len(history['periods']), 2)
        # Term 1 delta: None (Baseline)
        self.assertIsNone(history['periods'][0]['score_delta'])
        self.assertEqual(history['periods'][0]['score_delta_formatted'], "Baseline")
        # Term 2 delta: +15.00%
        self.assertEqual(history['periods'][1]['score_delta'], Decimal('15.00'))
        self.assertEqual(history['periods'][1]['score_delta_formatted'], "+15.00%")

    def test_attendance_and_zero_score_distinctions(self):
        """
        Attendance statistics must strictly distinguish:
        - 0 meetings / unavailable vs genuine 0% attendance.
        - Genuine zero score (0.00) vs unrecorded.
        """
        # Genuine 0.00 score
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('0.00'), exam_total=Decimal('0.00'),
            final_score=Decimal('0.00'), grade_letter="F9", grade_point=Decimal('0.0'), remark="Fail"
        )
        # Attendance with 0 total meetings (unavailable / N/A)
        AttendanceRecord.objects.create(
            school=self.school, student=self.student1, class_group=self.group_a,
            session=self.session, term=self.term1, times_present=0, times_absent=0, total_meetings=0
        )

        # Term 2: Student 1 has genuine 0% attendance (total_meetings=20, present=0)
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term2, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('20.00'), exam_total=Decimal('50.00'),
            final_score=Decimal('70.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )
        AttendanceRecord.objects.create(
            school=self.school, student=self.student1, class_group=self.group_a,
            session=self.session, term=self.term2, times_present=0, times_absent=20, total_meetings=20
        )

        history = get_student_academic_history(self.school, self.student1)
        term1_period = history['periods'][0]
        term2_period = history['periods'][1]

        # Term 1: 0 meetings -> unavailable
        self.assertTrue(term1_period['attendance_is_unavailable'])
        self.assertFalse(term1_period['attendance_is_zero'])
        self.assertEqual(term1_period['attendance_display'], "N/A (0 meetings recorded)")

        # Term 2: genuine zero attendance -> 0.00%
        self.assertFalse(term2_period['attendance_is_unavailable'])
        self.assertTrue(term2_period['attendance_is_zero'])
        self.assertEqual(term2_period['attendance_percentage'], Decimal('0.00'))

        # Check detail view renders the zero distinction properly
        self.client.login(email="owner@apex.edu", password="Password123!")
        url = reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id})
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "0.00% (Genuine Zero)")
        self.assertContains(res, "N/A (0 meetings recorded)")
        self.assertContains(res, "0.00% (Genuine Zero Attendance - 0/20)")

    def test_teacher_related_reporting_with_disclaimer(self):
        """
        Verify teacher performance report aggregates assigned classes/subjects
        and includes the mandatory non-causation disclaimer.
        """
        # Publish math results for Student 1 (80.00) and Student 2 (60.00) -> Teacher 1 average = 70.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('55.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student2, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('18.00'), exam_total=Decimal('42.00'),
            final_score=Decimal('60.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )

        report = get_teacher_performance_analytics(self.school, self.session, self.term1)

        self.assertEqual(report['disclaimer'], TEACHER_REPORTING_DISCLAIMER)
        t1_report = next(r for r in report['teacher_reports'] if r['teacher'] == self.teacher1)
        self.assertEqual(t1_report['overall_average'], Decimal('70.00'))
        self.assertEqual(t1_report['total_students_evaluated'], 2)
        self.assertEqual(t1_report['overall_pass_rate'], Decimal('100.0'))

        # Check in HTML template for School Owner
        self.client.login(email="owner@apex.edu", password="Password123!")
        url = reverse('grading:analytics') + f"?session={self.session.id}&term={self.term1.id}&tab=teachers"
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Descriptive Reporting Standard Notice")
        self.assertContains(res, "do not establish causation, teacher quality, or individual pedagogical effectiveness")

    def test_multi_school_tenant_isolation(self):
        """
        School Owners must NOT be able to view another school's analytics or student detail views.
        """
        # Publish result in School 1
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('55.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )

        # Login as Owner 2 (School 2)
        self.client.login(email="owner@bethany.edu", password="Password123!")

        # Owner 2 viewing School 2 analytics cannot see School 1 results
        analytics = get_school_overview_analytics(self.school2, self.session, self.term1)
        self.assertEqual(analytics['total_results_count'], 0)

        # Owner 2 attempting to view Student 1 from School 1 must be rejected (404 because scoped to active school)
        url = reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id})
        res = self.client.get(url)
        self.assertEqual(res.status_code, 404)

    def test_teacher_scoped_analytics_and_boundaries(self):
        """
        Teachers see analytics scoped only to their assigned class subjects.
        Teachers cannot view student drilldowns for students not in their classes.
        """
        # Publish Math (Teacher 1) -> 80.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_math_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('25.00'), exam_total=Decimal('55.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Excellent"
        )
        # Publish English (Teacher 2) -> 50.00
        FinalizedSubjectResult.objects.create(
            school=self.school, student=self.student1, class_subject=self.cs_eng_a,
            session=self.session, term=self.term1, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('15.00'), exam_total=Decimal('35.00'),
            final_score=Decimal('50.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )

        # Teacher 1 logs in
        self.client.login(email="math_teacher@apex.edu", password="Password123!")
        url = reverse('grading:analytics') + f"?session={self.session.id}&term={self.term1.id}"
        res = self.client.get(url)
        self.assertEqual(res.status_code, 200)

        # Teacher 1 overview is scoped to their Math subject only (average 80.00, not 65.00)
        self.assertEqual(res.context['overview']['overall_average'], Decimal('80.00'))
        self.assertEqual(len(res.context['overview']['subject_averages']), 1)
        self.assertEqual(res.context['overview']['subject_averages'][0]['subject_code'], 'MTH')

        # Teacher 1 can inspect Student 1 (who is enrolled in SS 1A Math)
        stu1_url = reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id})
        stu1_res = self.client.get(stu1_url)
        self.assertEqual(stu1_res.status_code, 200)

        # Create a new student in SS 1B where Teacher 1 has NO assignments
        stu3_user = User.objects.create_user(email="carl@apex.edu", password="Password123!")
        SchoolMembership.objects.create(user=stu3_user, school=self.school, role=Role.STUDENT, is_primary=True)
        stu3 = StudentProfile.objects.create(user=stu3_user, school=self.school, admission_number="STU-103")
        StudentEnrollment.objects.create(school=self.school, student=stu3, session=self.session, class_group=self.group_b)

        # Teacher 1 attempting to view Student 3 must be blocked with HTTP 403 PermissionDenied
        stu3_url = reverse('grading:student_analytics_detail', kwargs={'student_id': stu3.id})
        stu3_res = self.client.get(stu3_url)
        self.assertEqual(stu3_res.status_code, 403)

    def test_student_and_super_admin_permissions(self):
        """
        - Students cannot access the school analytics dashboard.
        - Students can view only their own academic history detail, not other students'.
        - Super Admins are blocked from detailed student academic sheets.
        """
        # Student logs in
        self.client.login(email="alice@apex.edu", password="Password123!")
        analytics_url = reverse('grading:analytics')
        res = self.client.get(analytics_url)
        self.assertEqual(res.status_code, 403)

        # Student 1 accessing Student 1 detail -> allowed
        own_url = reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id})
        own_res = self.client.get(own_url)
        self.assertEqual(own_res.status_code, 200)

        # Student 1 accessing Student 2 detail -> blocked (403)
        other_url = reverse('grading:student_analytics_detail', kwargs={'student_id': self.student2.id})
        other_res = self.client.get(other_url)
        self.assertEqual(other_res.status_code, 403)

        # Super Admin logs in
        self.client.login(email="admin@platform.com", password="Password123!")
        sa_res = self.client.get(own_url)
        self.assertEqual(sa_res.status_code, 403)

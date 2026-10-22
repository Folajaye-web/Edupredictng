"""
Comprehensive Verification Test Suite for Phase 4 Requirements
Verifies:
1. Multiple CA assessments aggregation policy and different max marks
2. Distinguishability of missing scores, entered zeroes, absences, and exemptions
3. Result finalization permissions (Teachers blocked with HTTP 403, School Owners authorized)
4. Historical immutability of finalized results across scheme revisions and protected deletions
5. Strict 20% and 30% CA allocations, 100% active weights, and proportional attendance redistribution
6. Multi-school cross-tenant attack defense (URL manipulation and direct POST tampering)
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.db.models import ProtectedError
from django.contrib.auth import get_user_model

from apps.schools.models import School, SchoolMembership, Role, StudentProfile, TeacherProfile
from apps.academics.models import AcademicSession, Term, ClassLevel, ClassGroup, Subject, ClassSubject, StudentEnrollment
from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    Assessment,
    StudentScore,
    AttendanceRecord,
    FinalizedSubjectResult,
)
from apps.grading.services import (
    normalize_percentage,
    calculate_weighted_contribution,
    validate_scheme_weights,
    validate_ca_allocation,
    redistribute_weights_disabling_attendance,
    restore_attendance_weights,
    calculate_student_term_scores,
)

User = get_user_model()


class Phase4VerificationTests(TestCase):
    """Rigorous verification test suite for Phase 4 review."""

    def setUp(self):
        self.client = Client()

        # School A (Premier Academy)
        self.school_a = School.objects.create(name="Premier Academy", code="PREMIER")

        self.owner_a = User.objects.create_user(
            email="owner@premier.edu",
            password="StrongPassword123!",
            first_name="Paul",
            last_name="Owner"
        )
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_a = User.objects.create_user(
            email="teacher@premier.edu",
            password="StrongPassword123!",
            first_name="Tina",
            last_name="Teacher"
        )
        SchoolMembership.objects.create(user=self.teacher_a, school=self.school_a, role=Role.TEACHER, is_primary=True)
        self.teacher_profile_a = TeacherProfile.objects.create(user=self.teacher_a, school=self.school_a, staff_id="PRM-T01")

        self.student_a = User.objects.create_user(
            email="student@premier.edu",
            password="StrongPassword123!",
            first_name="Ada",
            last_name="Student"
        )
        SchoolMembership.objects.create(user=self.student_a, school=self.school_a, role=Role.STUDENT, is_primary=True)
        self.student_profile_a = StudentProfile.objects.create(user=self.student_a, school=self.school_a, admission_number="PRM-S01")

        # Academic structure for School A
        self.session_a = AcademicSession.objects.create(
            school=self.school_a,
            name="2025/2026",
            start_date="2025-09-01",
            end_date="2026-07-20",
            is_current=True
        )
        self.term_a = Term.objects.create(
            school=self.school_a,
            session=self.session_a,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-15",
            is_current=True
        )
        self.level_a = ClassLevel.objects.create(school=self.school_a, name="JSS 1", order_rank=7)
        self.group_a = ClassGroup.objects.create(school=self.school_a, class_level=self.level_a, name="Arm Gold")
        self.subject_a = Subject.objects.create(school=self.school_a, name="Basic Science", code="BSC")
        self.class_subject_a = ClassSubject.objects.create(school=self.school_a, class_group=self.group_a, subject=self.subject_a)

        self.enrollment_a = StudentEnrollment.objects.create(
            school=self.school_a,
            student=self.student_profile_a,
            session=self.session_a,
            class_group=self.group_a,
            is_active=True
        )

        # School B (Apex College) for Cross-Tenant tests
        self.school_b = School.objects.create(name="Apex College", code="APEX")
        self.owner_b = User.objects.create_user(
            email="owner@apex.edu",
            password="StrongPassword123!",
            first_name="Arthur",
            last_name="Apex"
        )
        SchoolMembership.objects.create(user=self.owner_b, school=self.school_b, role=Role.SCHOOL_OWNER, is_primary=True)

        self.level_b = ClassLevel.objects.create(school=self.school_b, name="Grade 7", order_rank=7)
        self.group_b = ClassGroup.objects.create(school=self.school_b, class_level=self.level_b, name="Stream 1")
        self.subject_b = Subject.objects.create(school=self.school_b, name="Physics", code="PHY")
        self.class_subject_b = ClassSubject.objects.create(school=self.school_b, class_group=self.group_b, subject=self.subject_b)
        self.session_b = AcademicSession.objects.create(school=self.school_b, name="2025/2026", start_date="2025-09-01", end_date="2026-07-20")
        self.term_b = Term.objects.create(school=self.school_b, session=self.session_b, name="Term 1", term_number=1, start_date="2025-09-01", end_date="2025-12-15")

        self.scheme_b = GradingScheme.objects.create(school=self.school_b, name="Apex Grading", version=1)
        self.comp_b = AssessmentComponent.objects.create(school=self.school_b, scheme=self.scheme_b, name="Final Exam", weight_percentage=Decimal('100.00'))
        self.assessment_b = Assessment.objects.create(
            school=self.school_b,
            class_subject=self.class_subject_b,
            session=self.session_b,
            term=self.term_b,
            component=self.comp_b,
            title="Apex Term Exam",
            max_raw_marks=Decimal('100.00')
        )

    # -------------------------------------------------------------
    # 1. Multiple CA Assessments Policy & Different Max Marks
    # -------------------------------------------------------------
    def test_multiple_ca_assessments_with_different_max_marks(self):
        """
        Verify how multiple CA assessments with different maximum marks are combined:
        - Assessment 1 (Quiz): max 20 raw marks, student scored 16/20 (80.00%). Component weight = 15.00%.
          Contribution = 80.00% * 15.00% = 12.00%.
        - Assessment 2 (Mid-Term Test): max 50 raw marks, student scored 45/50 (90.00%). Component weight = 15.00%.
          Contribution = 90.00% * 15.00% = 13.50%.
        - Terminal Exam: max 100 raw marks, student scored 70/100 (70.00%). Component weight = 70.00%.
          Contribution = 70.00% * 70.00% = 49.00%.
        Total CA = 12.00% + 13.50% = 25.50% (out of 30.00% CA allocation).
        Final Score = 25.50% + 49.00% = 74.50%.
        """
        grade_bands = [
            {'grade_letter': 'A1', 'min_score': Decimal('75.00'), 'max_score': Decimal('100.00'), 'grade_point': Decimal('5.0'), 'remark': 'Distinction'},
            {'grade_letter': 'B2', 'min_score': Decimal('65.00'), 'max_score': Decimal('74.99'), 'grade_point': Decimal('4.0'), 'remark': 'Very Good'},
            {'grade_letter': 'F9', 'min_score': Decimal('0.00'), 'max_score': Decimal('64.99'), 'grade_point': Decimal('0.0'), 'remark': 'Fail'},
        ]

        assessments_data = [
            {
                'title': 'Continuous Assessment Quiz 1',
                'component_type': 'CA',
                'raw_mark': Decimal('16.00'),
                'max_raw_marks': Decimal('20.00'),
                'weight_percentage': Decimal('15.00'),
                'is_absent': False
            },
            {
                'title': 'Mid-Term Test',
                'component_type': 'CA',
                'raw_mark': Decimal('45.00'),
                'max_raw_marks': Decimal('50.00'),
                'weight_percentage': Decimal('15.00'),
                'is_absent': False
            },
            {
                'title': 'Terminal Examination',
                'component_type': 'EXAM',
                'raw_mark': Decimal('70.00'),
                'max_raw_marks': Decimal('100.00'),
                'weight_percentage': Decimal('70.00'),
                'is_absent': False
            },
        ]

        results = calculate_student_term_scores(assessments_data, grade_bands, decimal_places=2)

        self.assertEqual(results['ca_total'], Decimal('25.50'))
        self.assertEqual(results['exam_total'], Decimal('49.00'))
        self.assertEqual(results['final_score'], Decimal('74.50'))
        self.assertEqual(results['grade_letter'], 'B2')
        self.assertTrue(results['is_complete'])
        self.assertEqual(results['missing_count'], 0)

    # -------------------------------------------------------------
    # 2. Missing vs Entered Zero vs Absent vs Exempt Distinguishability
    # -------------------------------------------------------------
    def test_missing_vs_entered_zero_vs_absent_vs_exempt(self):
        """
        Verify that:
        1. An entered zero (raw_mark=0) has status='ZERO', actual_raw=0.00.
        2. An absent student (is_absent=True) has status='ABSENT', actual_raw=None.
        3. A missing mark (raw_mark=None) has status='MISSING', actual_raw=None.
        4. An exempt assessment (is_exempt=True) has status='EXEMPT', actual_raw=None.
        5. When missing marks exist, is_complete is False and missing_count is tracked.
        """
        grade_bands = [
            {'grade_letter': 'A1', 'min_score': Decimal('75.00'), 'max_score': Decimal('100.00')},
            {'grade_letter': 'F9', 'min_score': Decimal('0.00'), 'max_score': Decimal('74.99')},
        ]

        # Student with 4 assessments:
        # A1: Entered Zero (0/20)
        # A2: Absent (is_absent=True)
        # A3: Exempt (is_exempt=True)
        # A4: Missing / Unrecorded (raw_mark=None)
        assessments_data = [
            {'title': 'Test 1', 'component_type': 'CA', 'raw_mark': Decimal('0.00'), 'max_raw_marks': Decimal('20.00'), 'weight_percentage': Decimal('15.00'), 'is_absent': False},
            {'title': 'Test 2', 'component_type': 'CA', 'raw_mark': None, 'max_raw_marks': Decimal('20.00'), 'weight_percentage': Decimal('15.00'), 'is_absent': True},
            {'title': 'Quiz 1', 'component_type': 'CA', 'raw_mark': None, 'max_raw_marks': Decimal('10.00'), 'weight_percentage': Decimal('10.00'), 'is_exempt': True},
            {'title': 'Terminal Exam', 'component_type': 'EXAM', 'raw_mark': None, 'max_raw_marks': Decimal('100.00'), 'weight_percentage': Decimal('60.00'), 'is_absent': False},
        ]

        results = calculate_student_term_scores(assessments_data, grade_bands)
        breakdown = results['breakdown']

        # 1. Entered Zero
        self.assertEqual(breakdown[0]['status'], 'ZERO')
        self.assertEqual(breakdown[0]['raw_mark'], Decimal('0.00'))
        self.assertFalse(breakdown[0]['is_absent'])

        # 2. Absent
        self.assertEqual(breakdown[1]['status'], 'ABSENT')
        self.assertIsNone(breakdown[1]['raw_mark'])
        self.assertTrue(breakdown[1]['is_absent'])

        # 3. Exempt
        self.assertEqual(breakdown[2]['status'], 'EXEMPT')
        self.assertIsNone(breakdown[2]['raw_mark'])
        self.assertTrue(breakdown[2]['is_exempt'])

        # 4. Missing
        self.assertEqual(breakdown[3]['status'], 'MISSING')
        self.assertIsNone(breakdown[3]['raw_mark'])
        self.assertFalse(breakdown[3]['is_absent'])

        # Incomplete flag must be False because Assessment 4 is missing
        self.assertFalse(results['is_complete'])
        self.assertEqual(results['missing_count'], 1)

    # -------------------------------------------------------------
    # 3. Result Finalization Permissions
    # -------------------------------------------------------------
    def test_teacher_cannot_finalize_results_and_owner_can(self):
        """
        Verify server-side role authorization on result finalization:
        - Teachers are rejected with HTTP 403 Forbidden.
        - School Owners are permitted to finalize results.
        """
        scheme = GradingScheme.objects.create(school=self.school_a, name="Premier Standard", version=1, is_active=True)
        comp = AssessmentComponent.objects.create(school=self.school_a, scheme=scheme, name="Exam", weight_percentage=Decimal('100.00'))
        GradeBand.objects.create(school=self.school_a, scheme=scheme, grade_letter="A1", min_score=Decimal('70.00'), max_score=Decimal('100.00'), grade_point=Decimal('5.0'), remark="Excellent")

        assessment = Assessment.objects.create(
            school=self.school_a,
            class_subject=self.class_subject_a,
            session=self.session_a,
            term=self.term_a,
            component=comp,
            title="Term Exam",
            max_raw_marks=Decimal('100.00')
        )
        StudentScore.objects.create(school=self.school_a, assessment=assessment, student=self.student_profile_a, raw_mark=Decimal('85.00'))

        results_url = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject_a.pk})

        # 1. Teacher attempts to finalize results via POST -> MUST return HTTP 403 Forbidden
        self.client.force_login(self.teacher_a)
        res_teacher = self.client.post(
            f"{results_url}?session={self.session_a.pk}&term={self.term_a.pk}",
            {'action': 'finalize_results'}
        )
        self.assertEqual(res_teacher.status_code, 403)
        self.assertFalse(FinalizedSubjectResult.objects.filter(school=self.school_a).exists())

        # 2. School Owner attempts to finalize results via POST -> MUST succeed (HTTP 302 redirect)
        self.client.force_login(self.owner_a)
        res_owner = self.client.post(
            f"{results_url}?session={self.session_a.pk}&term={self.term_a.pk}",
            {'action': 'finalize_results'}
        )
        self.assertEqual(res_owner.status_code, 302)
        self.assertTrue(FinalizedSubjectResult.objects.filter(school=self.school_a, student=self.student_profile_a).exists())

    # -------------------------------------------------------------
    # 4. Historical Immutability Across Scheme Revisions & Protected Deletion
    # -------------------------------------------------------------
    def test_historical_immutability_and_protected_deletion(self):
        """
        Verify that:
        1. A finalized result retains its exact score, grade, scheme version, and JSON breakdown
           even when the scheme is subsequently mutated or versioned.
        2. Attempting to delete a scheme linked to finalized results raises ProtectedError.
        """
        scheme = GradingScheme.objects.create(
            school=self.school_a,
            name="Immutability Test Scheme",
            version=1,
            attendance_enabled=True,
            is_active=True
        )
        comp_ca = AssessmentComponent.objects.create(school=self.school_a, scheme=scheme, name="CA", component_type='CA', weight_percentage=Decimal('20.00'))
        comp_att = AssessmentComponent.objects.create(school=self.school_a, scheme=scheme, name="Attendance", component_type='ATTENDANCE', weight_percentage=Decimal('10.00'))
        comp_exam = AssessmentComponent.objects.create(school=self.school_a, scheme=scheme, name="Exam", component_type='EXAM', weight_percentage=Decimal('70.00'))
        GradeBand.objects.create(school=self.school_a, scheme=scheme, grade_letter="A1", min_score=Decimal('75.00'), max_score=Decimal('100.00'), grade_point=Decimal('5.0'), remark="Distinction")

        # Create finalized result using Version 1
        original_snapshot = [{'title': 'Mid-Term', 'raw_mark': '18.00', 'weight_percentage': '20.00'}]
        finalized_res = FinalizedSubjectResult.objects.create(
            school=self.school_a,
            student=self.student_profile_a,
            class_subject=self.class_subject_a,
            session=self.session_a,
            term=self.term_a,
            scheme=scheme,
            scheme_version_used=1,
            ca_total=Decimal('18.00'),
            exam_total=Decimal('56.00'),
            attendance_total=Decimal('10.00'),
            final_score=Decimal('84.00'),
            grade_letter="A1",
            grade_point=Decimal('5.0'),
            remark="Distinction",
            breakdown_snapshot=original_snapshot,
            finalized_by=self.owner_a
        )

        # Action: School Owner mutates scheme by disabling attendance and redistributing weights
        scheme.disable_attendance()
        self.assertFalse(scheme.attendance_enabled)

        # Action: School Owner creates a new scheme version (Version 2)
        scheme_v2 = scheme.create_new_version()
        self.assertEqual(scheme_v2.version, 2)

        # Verify historical finalized result is UNTOUCHED
        finalized_res.refresh_from_db()
        self.assertEqual(finalized_res.scheme_version_used, 1)
        self.assertEqual(finalized_res.final_score, Decimal('84.00'))
        self.assertEqual(finalized_res.ca_total, Decimal('18.00'))
        self.assertEqual(finalized_res.attendance_total, Decimal('10.00'))
        self.assertEqual(finalized_res.breakdown_snapshot, original_snapshot)

        # Verify database protected deletion: Scheme cannot be deleted while referenced by finalized result
        with self.assertRaises(ProtectedError):
            scheme.delete()

    # -------------------------------------------------------------
    # 5. Grading Configuration: CA Allocations & 100% Active Weights
    # -------------------------------------------------------------
    def test_ca_allocation_restricted_and_weights_validated(self):
        """
        Verify that:
        - 20.00% and 30.00% CA allocations are valid.
        - Arbitrary allocations (e.g. 25%, 35%) are rejected.
        - Active weights must sum to exactly 100.00%.
        """
        # Valid 20% CA
        comps_20 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('20.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('80.00'), 'is_active': True},
        ]
        is_ca_valid, ca_sum, _ = validate_ca_allocation(comps_20)
        is_w_valid, w_sum, _ = validate_scheme_weights(comps_20)
        self.assertTrue(is_ca_valid)
        self.assertEqual(ca_sum, Decimal('20.00'))
        self.assertTrue(is_w_valid)
        self.assertEqual(w_sum, Decimal('100.00'))

        # Valid 30% CA (two tests)
        comps_30 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('15.00'), 'is_active': True},
            {'component_type': 'CA', 'weight_percentage': Decimal('15.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('70.00'), 'is_active': True},
        ]
        is_ca_valid, ca_sum, _ = validate_ca_allocation(comps_30)
        is_w_valid, w_sum, _ = validate_scheme_weights(comps_30)
        self.assertTrue(is_ca_valid)
        self.assertEqual(ca_sum, Decimal('30.00'))
        self.assertTrue(is_w_valid)
        self.assertEqual(w_sum, Decimal('100.00'))

        # Invalid 25% CA (rejected)
        comps_25 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('25.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('75.00'), 'is_active': True},
        ]
        is_ca_valid, ca_sum, _ = validate_ca_allocation(comps_25)
        self.assertFalse(is_ca_valid)

        # Invalid weights (95% total, rejected)
        comps_95 = [
            {'component_type': 'CA', 'weight_percentage': Decimal('20.00'), 'is_active': True},
            {'component_type': 'EXAM', 'weight_percentage': Decimal('75.00'), 'is_active': True},
        ]
        is_w_valid, w_sum, _ = validate_scheme_weights(comps_95)
        self.assertFalse(is_w_valid)

    # -------------------------------------------------------------
    # 6. Multi-School Security: Tampering and Direct POST Rejection
    # -------------------------------------------------------------
    def test_multi_school_direct_post_and_tampering_blocked(self):
        """
        Verify that School A users cannot tamper with School B records:
        1. Teacher A cannot POST scores to School B assessment (HTTP 404).
        2. Owner A cannot POST finalization to School B class subject (HTTP 404).
        3. Owner A cannot access School B grading scheme detail (HTTP 404).
        """
        # 1. Teacher A attempts to POST scores to School B Assessment
        self.client.force_login(self.teacher_a)
        post_scores_url = reverse('grading:assessment_scores', kwargs={'pk': self.assessment_b.pk})
        res_score_tamper = self.client.post(post_scores_url, {'raw_mark_1': '45.0'})
        self.assertEqual(res_score_tamper.status_code, 404)

        # 2. Owner A attempts to POST finalization to School B Class Subject
        self.client.force_login(self.owner_a)
        post_finalize_url = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject_b.pk})
        res_finalize_tamper = self.client.post(post_finalize_url, {'action': 'finalize_results'})
        self.assertEqual(res_finalize_tamper.status_code, 404)

        # 3. Owner A attempts to view School B scheme detail
        scheme_url = reverse('grading:scheme_detail', kwargs={'pk': self.scheme_b.pk})
        res_scheme_tamper = self.client.get(scheme_url)
        self.assertEqual(res_scheme_tamper.status_code, 404)

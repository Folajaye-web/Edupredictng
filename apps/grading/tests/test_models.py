"""
Unit Tests for Grading Models: Schemes, Components, Bands, Assessments, Scores, Attendance, and Final Results
"""

from decimal import Decimal
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.contrib.auth import get_user_model

from apps.schools.models import School, SchoolMembership, Role, StudentProfile, TeacherProfile
from apps.academics.models import AcademicSession, Term, ClassLevel, ClassGroup, Subject, ClassSubject
from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    Assessment,
    StudentScore,
    AttendanceRecord,
    FinalizedSubjectResult,
)

User = get_user_model()


class GradingModelTests(TestCase):
    """Test suite covering model constraints, versioning, and validation logic."""

    def setUp(self):
        self.school = School.objects.create(name="St. Jude Academy", code="STJUDE")
        self.owner_user = User.objects.create_user(
            email="owner@stjude.com",
            password="StrongPassword123!",
            first_name="Jude",
            last_name="Owner",
        )
        SchoolMembership.objects.create(
            user=self.owner_user,
            school=self.school,
            role=Role.SCHOOL_OWNER,
            is_primary=True,
        )

        self.session = AcademicSession.objects.create(
            school=self.school,
            name="2025/2026",
            start_date="2025-09-01",
            end_date="2026-07-20",
            is_current=True
        )
        self.term = Term.objects.create(
            school=self.school,
            session=self.session,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-15"
        )
        self.class_level = ClassLevel.objects.create(school=self.school, name="Senior Secondary 1", order_rank=10)
        self.class_group = ClassGroup.objects.create(school=self.school, class_level=self.class_level, name="Science A")
        self.subject = Subject.objects.create(school=self.school, name="Mathematics", code="MTH")
        self.class_subject = ClassSubject.objects.create(
            school=self.school,
            class_group=self.class_group,
            subject=self.subject
        )

        # Student Profile
        self.student_user = User.objects.create_user(
            email="student@stjude.com",
            password="StrongPassword123!",
            first_name="Ada",
            last_name="Lovelace",
        )
        SchoolMembership.objects.create(
            user=self.student_user,
            school=self.school,
            role=Role.STUDENT,
            is_primary=True,
        )
        self.student = StudentProfile.objects.create(
            user=self.student_user,
            school=self.school,
            admission_number="STJ-001"
        )

    def test_grading_scheme_creation_and_versioning(self):
        scheme = GradingScheme.objects.create(
            school=self.school,
            name="Standard WASSCE Scheme",
            version=1,
            attendance_enabled=True,
            decimal_places=2
        )
        self.assertEqual(scheme.version, 1)
        self.assertTrue(scheme.is_active)

        # Unique constraint on (school, name, version)
        with self.assertRaises(IntegrityError):
            GradingScheme.objects.create(
                school=self.school,
                name="Standard WASSCE Scheme",
                version=1
            )

    def test_assessment_component_weights(self):
        scheme = GradingScheme.objects.create(
            school=self.school,
            name="Junior Secondary Scheme",
            version=1
        )
        comp_ca = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="Continuous Assessment 1",
            component_type=AssessmentComponent.COMPONENT_TYPE_CA,
            weight_percentage=Decimal('20.00'),
            order=1
        )
        comp_exam = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="Terminal Examination",
            component_type=AssessmentComponent.COMPONENT_TYPE_EXAM,
            weight_percentage=Decimal('80.00'),
            order=2
        )

        self.assertEqual(comp_ca.weight_percentage + comp_exam.weight_percentage, Decimal('100.00'))

        # Negative weight is rejected
        comp_invalid = AssessmentComponent(
            school=self.school,
            scheme=scheme,
            name="Invalid Component",
            weight_percentage=Decimal('-5.00')
        )
        with self.assertRaises(ValidationError):
            comp_invalid.clean()

    def test_grade_band_validation(self):
        scheme = GradingScheme.objects.create(school=self.school, name="Test Scheme")
        band = GradeBand.objects.create(
            school=self.school,
            scheme=scheme,
            grade_letter="A1",
            min_score=Decimal('75.00'),
            max_score=Decimal('100.00'),
            grade_point=Decimal('5.0'),
            remark="Distinction"
        )
        self.assertEqual(str(band), f"A1 (75.00% - 100.00%) - {scheme.name}")

        # Invalid: min_score > max_score
        invalid_band = GradeBand(
            school=self.school,
            scheme=scheme,
            grade_letter="X",
            min_score=Decimal('80.00'),
            max_score=Decimal('60.00'),
            remark="Invalid"
        )
        with self.assertRaises(ValidationError):
            invalid_band.clean()

    def test_assessment_and_student_score_validation(self):
        scheme = GradingScheme.objects.create(school=self.school, name="Test Scheme")
        comp = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="Mid-Term Test",
            component_type=AssessmentComponent.COMPONENT_TYPE_CA,
            weight_percentage=Decimal('20.00')
        )

        assessment = Assessment.objects.create(
            school=self.school,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=comp,
            title="Quiz 1",
            max_raw_marks=Decimal('20.00')
        )

        # Valid score
        score = StudentScore.objects.create(
            school=self.school,
            assessment=assessment,
            student=self.student,
            raw_mark=Decimal('16.50')
        )
        self.assertEqual(score.raw_mark, Decimal('16.50'))

        # Score exceeding maximum marks raises ValidationError
        invalid_score = StudentScore(
            school=self.school,
            assessment=assessment,
            student=self.student,
            raw_mark=Decimal('25.00')
        )
        with self.assertRaises(ValidationError):
            invalid_score.clean()

        # Negative score raises ValidationError
        negative_score = StudentScore(
            school=self.school,
            assessment=assessment,
            student=self.student,
            raw_mark=Decimal('-2.00')
        )
        with self.assertRaises(ValidationError):
            negative_score.clean()

    def test_attendance_record_tracking(self):
        att = AttendanceRecord.objects.create(
            school=self.school,
            student=self.student,
            class_group=self.class_group,
            session=self.session,
            term=self.term,
            times_present=45,
            times_absent=5,
            total_meetings=50
        )
        # 45 / 50 = 90.00%
        self.assertEqual(att.percentage, Decimal('90.00'))

    def test_scheme_cloning_and_new_version(self):
        scheme_v1 = GradingScheme.objects.create(
            school=self.school,
            name="Primary Foundation Scale",
            version=1
        )
        AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme_v1,
            name="CA",
            weight_percentage=Decimal('30.00')
        )
        AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme_v1,
            name="Exam",
            weight_percentage=Decimal('70.00')
        )
        GradeBand.objects.create(
            school=self.school,
            scheme=scheme_v1,
            grade_letter="A",
            min_score=Decimal('70.00'),
            max_score=Decimal('100.00'),
            remark="Excellent"
        )

        # Clone into version 2
        scheme_v2 = scheme_v1.create_new_version()
        self.assertEqual(scheme_v2.version, 2)
        self.assertEqual(scheme_v2.components.count(), 2)
        self.assertEqual(scheme_v2.grade_bands.count(), 1)
        self.assertEqual(scheme_v1.version, 1)

    def test_finalized_historical_result_preservation(self):
        scheme = GradingScheme.objects.create(
            school=self.school,
            name="Secondary Scheme",
            version=1
        )
        final_res = FinalizedSubjectResult.objects.create(
            school=self.school,
            student=self.student,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            scheme=scheme,
            scheme_version_used=1,
            ca_total=Decimal('25.50'),
            exam_total=Decimal('54.00'),
            final_score=Decimal('79.50'),
            grade_letter="A1",
            grade_point=Decimal('5.0'),
            remark="Distinction",
            breakdown_snapshot={"test": 15, "exam": 54}
        )

        # Result is safely recorded
        self.assertEqual(final_res.final_score, Decimal('79.50'))
        self.assertEqual(final_res.scheme_version_used, 1)

"""
Multi-School Data Isolation and Security Tests for Grading and Assessments
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

from apps.schools.models import School, SchoolMembership, Role, StudentProfile, TeacherProfile
from apps.academics.models import AcademicSession, Term, ClassLevel, ClassGroup, Subject, ClassSubject
from apps.grading.models import GradingScheme, AssessmentComponent, Assessment

User = get_user_model()


class GradingDataIsolationTests(TestCase):
    """
    Validates that:
    1. Cross-school ID manipulation returns HTTP 404
    2. Student role is blocked with HTTP 403
    3. Teachers cannot access school-owner grading scheme configuration
    """

    def setUp(self):
        self.client = Client()

        # School A
        self.school_a = School.objects.create(name="School Alpha", code="ALPHA")
        self.owner_a = User.objects.create_user(
            email="owner@alpha.com",
            password="StrongPassword123!",
            first_name="Alice",
            last_name="Owner",
        )
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER, is_primary=True)

        self.student_a = User.objects.create_user(
            email="student@alpha.com",
            password="StrongPassword123!",
            first_name="Student",
            last_name="Alpha",
        )
        SchoolMembership.objects.create(user=self.student_a, school=self.school_a, role=Role.STUDENT, is_primary=True)

        self.teacher_a = User.objects.create_user(
            email="teacher@alpha.com",
            password="StrongPassword123!",
            first_name="Teacher",
            last_name="Alpha",
        )
        SchoolMembership.objects.create(user=self.teacher_a, school=self.school_a, role=Role.TEACHER, is_primary=True)
        TeacherProfile.objects.create(user=self.teacher_a, school=self.school_a, staff_id="TCH-A1")

        # School B
        self.school_b = School.objects.create(name="School Beta", code="BETA")
        self.owner_b = User.objects.create_user(
            email="owner@beta.com",
            password="StrongPassword123!",
            first_name="Bob",
            last_name="Owner",
        )
        SchoolMembership.objects.create(user=self.owner_b, school=self.school_b, role=Role.SCHOOL_OWNER, is_primary=True)

        # School B scheme and assessment
        self.scheme_b = GradingScheme.objects.create(school=self.school_b, name="Beta Scheme", version=1)
        self.comp_b = AssessmentComponent.objects.create(
            school=self.school_b,
            scheme=self.scheme_b,
            name="Beta Test",
            weight_percentage=Decimal('100.00')
        )
        self.session_b = AcademicSession.objects.create(
            school=self.school_b,
            name="2025/2026",
            start_date="2025-09-01",
            end_date="2026-07-20"
        )
        self.term_b = Term.objects.create(
            school=self.school_b,
            session=self.session_b,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-15"
        )
        self.level_b = ClassLevel.objects.create(school=self.school_b, name="Grade 8", order_rank=8)
        self.group_b = ClassGroup.objects.create(school=self.school_b, class_level=self.level_b, name="Arm 1")
        self.subject_b = Subject.objects.create(school=self.school_b, name="Physics", code="PHY")
        self.class_subject_b = ClassSubject.objects.create(school=self.school_b, class_group=self.group_b, subject=self.subject_b)

        self.assessment_b = Assessment.objects.create(
            school=self.school_b,
            class_subject=self.class_subject_b,
            session=self.session_b,
            term=self.term_b,
            component=self.comp_b,
            title="Beta Physics Test",
            max_raw_marks=Decimal('50.00')
        )

    def test_owner_a_cannot_access_school_b_scheme(self):
        # Owner A attempts to access School B's scheme via URL manipulation
        self.client.force_login(self.owner_a)
        response = self.client.get(reverse('grading:scheme_detail', kwargs={'pk': self.scheme_b.pk}))
        self.assertEqual(response.status_code, 404)

    def test_owner_a_cannot_access_school_b_assessment_scores(self):
        # Owner A attempts to access School B's assessment score sheet
        self.client.force_login(self.owner_a)
        response = self.client.get(reverse('grading:assessment_scores', kwargs={'pk': self.assessment_b.pk}))
        self.assertEqual(response.status_code, 404)

    def test_teacher_cannot_manage_grading_schemes(self):
        # Teacher receives HTTP 403 on scheme management
        self.client.force_login(self.teacher_a)
        response = self.client.get(reverse('grading:schemes'))
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_grading_views(self):
        # Student receives HTTP 403 on schemes and score entry
        self.client.force_login(self.student_a)
        res_schemes = self.client.get(reverse('grading:schemes'))
        self.assertEqual(res_schemes.status_code, 403)

        res_assessments = self.client.get(reverse('grading:assessments'))
        self.assertEqual(res_assessments.status_code, 403)

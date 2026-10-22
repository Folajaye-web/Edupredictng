"""
Automated Unit Tests for Grading Views and Workflows
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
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

User = get_user_model()


class GradingViewsTests(TestCase):
    """Test suite for grading and assessment views."""

    def setUp(self):
        self.client = Client()
        self.school = School.objects.create(name="Federal Academy", code="FEDACAD")

        self.owner = User.objects.create_user(
            email="owner@fedacad.com",
            password="StrongPassword123!",
            first_name="Felix",
            last_name="Owner",
        )
        SchoolMembership.objects.create(user=self.owner, school=self.school, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher = User.objects.create_user(
            email="teacher@fedacad.com",
            password="StrongPassword123!",
            first_name="Teresa",
            last_name="Teacher",
        )
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role=Role.TEACHER, is_primary=True)
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher, school=self.school, staff_id="TCH-001")

        self.student = User.objects.create_user(
            email="student@fedacad.com",
            password="StrongPassword123!",
            first_name="Sam",
            last_name="Student",
        )
        SchoolMembership.objects.create(user=self.student, school=self.school, role=Role.STUDENT, is_primary=True)
        self.student_profile = StudentProfile.objects.create(user=self.student, school=self.school, admission_number="STU-001")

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
            end_date="2025-12-15",
            is_current=True
        )
        self.class_level = ClassLevel.objects.create(school=self.school, name="JSS 1", order_rank=7)
        self.class_group = ClassGroup.objects.create(school=self.school, class_level=self.class_level, name="Arm A")
        self.subject = Subject.objects.create(school=self.school, name="English Language", code="ENG")
        self.class_subject = ClassSubject.objects.create(school=self.school, class_group=self.class_group, subject=self.subject)

        # Enrol student
        self.enrollment = StudentEnrollment.objects.create(
            school=self.school,
            student=self.student_profile,
            session=self.session,
            class_group=self.class_group,
            is_active=True
        )

    def test_schemes_list_view_get_and_post(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse('grading:schemes'))
        self.assertEqual(response.status_code, 200)

        post_data = {
            'name': 'Primary Standard Scale',
            'rounding_rule': 'ROUND_HALF_UP',
            'decimal_places': 2,
            'attendance_enabled': True,
            'is_active': True,
        }
        post_response = self.client.post(reverse('grading:schemes'), post_data)
        self.assertEqual(post_response.status_code, 302)
        self.assertTrue(GradingScheme.objects.filter(name='Primary Standard Scale', school=self.school).exists())

    def test_scheme_detail_add_components_and_bands(self):
        self.client.force_login(self.owner)
        scheme = GradingScheme.objects.create(school=self.school, name="Secondary Standard", version=1)

        # Add CA component
        res_comp = self.client.post(reverse('grading:scheme_detail', kwargs={'pk': scheme.pk}), {
            'action': 'add_component',
            'name': 'Mid-Term Test',
            'component_type': 'CA',
            'weight_percentage': '30.00',
            'order': 1,
            'is_active': True,
        })
        self.assertEqual(res_comp.status_code, 302)
        self.assertEqual(scheme.components.count(), 1)

        # Add Grade Band
        res_band = self.client.post(reverse('grading:scheme_detail', kwargs={'pk': scheme.pk}), {
            'action': 'add_grade_band',
            'grade_letter': 'A1',
            'min_score': '75.00',
            'max_score': '100.00',
            'grade_point': '5.0',
            'remark': 'Distinction',
        })
        self.assertEqual(res_band.status_code, 302)
        self.assertEqual(scheme.grade_bands.count(), 1)

    def test_assessment_creation_and_score_entry(self):
        self.client.force_login(self.owner)
        scheme = GradingScheme.objects.create(school=self.school, name="Secondary Standard")
        comp = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="CA 1",
            weight_percentage=Decimal('20.00')
        )

        # Create assessment
        res_create = self.client.post(reverse('grading:assessments'), {
            'title': 'English Grammar Quiz',
            'class_subject': self.class_subject.pk,
            'session': self.session.pk,
            'term': self.term.pk,
            'component': comp.pk,
            'max_raw_marks': '20.00',
            'date_conducted': '2025-10-15',
        })
        self.assertEqual(res_create.status_code, 302)

        assessment = Assessment.objects.filter(title='English Grammar Quiz', school=self.school).first()
        self.assertIsNotNone(assessment)

        # Score entry
        res_scores = self.client.post(reverse('grading:assessment_scores', kwargs={'pk': assessment.pk}), {
            f'raw_mark_{self.student_profile.id}': '18.0',
        })
        self.assertEqual(res_scores.status_code, 302)

        score = StudentScore.objects.filter(assessment=assessment, student=self.student_profile).first()
        self.assertIsNotNone(score)
        self.assertEqual(score.raw_mark, Decimal('18.00'))

    def test_subject_results_sheet_and_finalization(self):
        self.client.force_login(self.owner)
        scheme = GradingScheme.objects.create(
            school=self.school,
            name="Standard WASSCE",
            version=1,
            is_active=True
        )
        comp_ca = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="Test",
            component_type='CA',
            weight_percentage=Decimal('20.00')
        )
        comp_exam = AssessmentComponent.objects.create(
            school=self.school,
            scheme=scheme,
            name="Exam",
            component_type='EXAM',
            weight_percentage=Decimal('80.00')
        )
        GradeBand.objects.create(
            school=self.school,
            scheme=scheme,
            grade_letter="A1",
            min_score=Decimal('75.00'),
            max_score=Decimal('100.00'),
            grade_point=Decimal('5.0'),
            remark="Distinction"
        )

        test_assessment = Assessment.objects.create(
            school=self.school,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=comp_ca,
            title="Grammar Test",
            max_raw_marks=Decimal('20.00')
        )
        exam_assessment = Assessment.objects.create(
            school=self.school,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=comp_exam,
            title="Terminal Exam",
            max_raw_marks=Decimal('100.00')
        )

        # Ada scored 18/20 on Test (90% * 20% = 18.00%) and 80/100 on Exam (80% * 80% = 64.00%) -> Final 82.00%
        StudentScore.objects.create(
            school=self.school,
            assessment=test_assessment,
            student=self.student_profile,
            raw_mark=Decimal('18.00')
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=exam_assessment,
            student=self.student_profile,
            raw_mark=Decimal('80.00')
        )

        # View results sheet
        sheet_url = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject.pk})
        res_sheet = self.client.get(sheet_url, {'session': self.session.pk, 'term': self.term.pk})
        self.assertEqual(res_sheet.status_code, 200)

        # Finalize results
        res_finalize = self.client.post(
            f"{sheet_url}?session={self.session.pk}&term={self.term.pk}",
            {'action': 'finalize_results'}
        )
        self.assertEqual(res_finalize.status_code, 302)

        finalized = FinalizedSubjectResult.objects.filter(
            school=self.school,
            student=self.student_profile,
            class_subject=self.class_subject
        ).first()
        self.assertIsNotNone(finalized)
        self.assertEqual(finalized.final_score, Decimal('82.00'))
        self.assertEqual(finalized.grade_letter, 'A1')
        self.assertEqual(finalized.scheme_version_used, 1)

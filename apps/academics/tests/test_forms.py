"""
Automated Unit Tests for Academic Forms
"""

from datetime import date
from django.test import TestCase
from django.contrib.auth import get_user_model
from apps.schools.models import School, TeacherProfile, StudentProfile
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
from apps.academics.forms import (
    AcademicSessionForm,
    TermForm,
    ClassLevelForm,
    ClassGroupForm,
    SubjectForm,
    ClassSubjectForm,
    StudentEnrollmentForm,
    TeacherAssignmentForm,
)

User = get_user_model()


class AcademicFormsTests(TestCase):
    """Test suite for academic form validation rules."""

    def setUp(self):
        self.school = School.objects.create(name='Corona School', code='CRN-01', contact_email='info@corona.edu', is_active=True)

        self.teacher_user = User.objects.create_user(email='teacher@corona.edu', password='Password123!', first_name='Amina', last_name='Ali')
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher_user, school=self.school, staff_id='CRN-T01')

        self.student_user = User.objects.create_user(email='student@corona.edu', password='Password123!', first_name='Kola', last_name='Ade')
        self.student_profile = StudentProfile.objects.create(user=self.student_user, school=self.school, admission_number='CRN-S01')

        self.session = AcademicSession.objects.create(school=self.school, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        self.level = ClassLevel.objects.create(school=self.school, name='Primary 1', order_rank=1)
        self.group = ClassGroup.objects.create(school=self.school, class_level=self.level, name='Gold')
        self.subject = Subject.objects.create(school=self.school, name='Mathematics', code='MTH')
        self.class_subject = ClassSubject.objects.create(school=self.school, class_group=self.group, subject=self.subject)

    def test_session_form_date_validation(self):
        """Test session form rejects invalid end_date <= start_date."""
        form = AcademicSessionForm(
            school=self.school,
            data={'name': '2026/2027', 'start_date': '2027-01-01', 'end_date': '2026-01-01'},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('end_date', form.errors)

    def test_term_form_duplicate_term_number_validation(self):
        """Test term form rejects duplicate term number within same session."""
        Term.objects.create(school=self.school, session=self.session, name='First Term', term_number=1, start_date=date(2025, 9, 1), end_date=date(2025, 12, 15))

        form = TermForm(
            school=self.school,
            data={
                'session': self.session.id,
                'name': 'Duplicate Term Number',
                'term_number': 1,
                'start_date': '2026-01-08',
                'end_date': '2026-04-05',
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn('term_number', form.errors)

    def test_class_level_duplicate_name_rejected(self):
        """Test class level form rejects duplicate name in same school."""
        form = ClassLevelForm(
            school=self.school,
            data={'name': 'Primary 1', 'order_rank': 2},
        )
        self.assertFalse(form.is_valid())
        self.assertIn('name', form.errors)

    def test_subject_form_code_normalization(self):
        """Test subject form cleans and normalizes code to uppercase."""
        form = SubjectForm(
            school=self.school,
            data={'name': 'English Language', 'code': 'eng', 'is_active': True},
        )
        self.assertTrue(form.is_valid())
        instance = form.save()
        self.assertEqual(instance.code, 'ENG')

    def test_student_enrollment_form_prevents_duplicate_active_enrollment(self):
        """Test enrollment form prevents multiple active enrollments in same session."""
        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student_profile,
            session=self.session,
            class_group=self.group,
        )

        form = StudentEnrollmentForm(
            school=self.school,
            data={
                'student': self.student_profile.id,
                'session': self.session.id,
                'class_group': self.group.id,
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn('__all__', form.errors)

    def test_teacher_assignment_form_prevents_duplicate_active_assignment(self):
        """Test teacher assignment form prevents assigning same teacher to same subject twice."""
        TeacherAssignment.objects.create(
            school=self.school,
            teacher=self.teacher_profile,
            class_subject=self.class_subject,
            session=self.session,
        )

        form = TeacherAssignmentForm(
            school=self.school,
            data={
                'teacher': self.teacher_profile.id,
                'class_subject': self.class_subject.id,
                'session': self.session.id,
            },
        )
        self.assertFalse(form.is_valid())
        self.assertIn('__all__', form.errors)

"""
Automated Unit Tests for Academic Models and Constraints
"""

from datetime import date
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import ProtectedError
from apps.schools.models import School, SchoolMembership, Role, TeacherProfile, StudentProfile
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

User = get_user_model()


class AcademicModelTests(TestCase):
    """Test suite for academic models and relational constraints."""

    def setUp(self):
        self.school = School.objects.create(name='Kings College', code='KC-01', contact_email='info@kc.edu', is_active=True)

        self.teacher_user = User.objects.create_user(email='teacher@kc.edu', password='Password123!', first_name='Tunde', last_name='Bakare')
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher_user, school=self.school, staff_id='KC-T01')

        self.student_user = User.objects.create_user(email='student@kc.edu', password='Password123!', first_name='Chinedu', last_name='Okeke')
        self.student_profile = StudentProfile.objects.create(user=self.student_user, school=self.school, admission_number='KC-S01')

    def test_session_creation_and_uniqueness(self):
        """Test academic session creation and unique constraint per school."""
        session = AcademicSession.objects.create(
            school=self.school,
            name='2025/2026',
            start_date=date(2025, 9, 1),
            end_date=date(2026, 7, 20),
        )
        self.assertEqual(session.name, '2025/2026')

        # Duplicate session name in the SAME school must fail
        with self.assertRaises(IntegrityError):
            AcademicSession.objects.create(
                school=self.school,
                name='2025/2026',
                start_date=date(2025, 9, 1),
                end_date=date(2026, 7, 20),
            )

    def test_session_invalid_dates_rejected(self):
        """Test that start_date >= end_date raises ValidationError."""
        session = AcademicSession(
            school=self.school,
            name='2025/2026',
            start_date=date(2026, 7, 20),
            end_date=date(2025, 9, 1),
        )
        with self.assertRaises(ValidationError):
            session.clean()

    def test_configurable_terms_supports_arbitrary_term_counts(self):
        """Test that a school can configure 4 terms (e.g. Quarters) rather than exactly 3."""
        session = AcademicSession.objects.create(
            school=self.school,
            name='2025/2026',
            start_date=date(2025, 9, 1),
            end_date=date(2026, 7, 20),
        )

        term_names = ['Quarter 1', 'Quarter 2', 'Quarter 3', 'Quarter 4']
        for i, name in enumerate(term_names, start=1):
            term = Term.objects.create(
                school=self.school,
                session=session,
                name=name,
                term_number=i,
                start_date=date(2025, 9, 1),
                end_date=date(2025, 11, 30),
            )
            self.assertEqual(term.term_number, i)

        self.assertEqual(session.terms.count(), 4)

    def test_term_uniqueness_within_session(self):
        """Test that duplicate term number or duplicate term name within session is rejected."""
        session = AcademicSession.objects.create(
            school=self.school,
            name='2025/2026',
            start_date=date(2025, 9, 1),
            end_date=date(2026, 7, 20),
        )
        Term.objects.create(
            school=self.school,
            session=session,
            name='First Term',
            term_number=1,
            start_date=date(2025, 9, 1),
            end_date=date(2025, 12, 15),
        )

        from django.db import transaction
        # Duplicate term_number in same session
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                Term.objects.create(
                    school=self.school,
                    session=session,
                    name='Different Name',
                    term_number=1,
                    start_date=date(2025, 9, 1),
                    end_date=date(2025, 12, 15),
                )

        # Duplicate name in same session
        with transaction.atomic():
            with self.assertRaises(IntegrityError):
                Term.objects.create(
                    school=self.school,
                    session=session,
                    name='First Term',
                    term_number=2,
                    start_date=date(2026, 1, 8),
                    end_date=date(2026, 4, 5),
                )

    def test_class_level_and_group_creation(self):
        """Test ClassLevel and ClassGroup creation and hierarchical constraints."""
        level = ClassLevel.objects.create(school=self.school, name='JSS 1', order_rank=7)
        group_a = ClassGroup.objects.create(school=self.school, class_level=level, name='Gold')
        self.assertEqual(group_a.get_full_name(), 'JSS 1 Gold')

        # Duplicate group name within same level
        with self.assertRaises(IntegrityError):
            ClassGroup.objects.create(school=self.school, class_level=level, name='Gold')

    def test_subject_and_class_subject_association(self):
        """Test subject catalog and linking subject to a class group."""
        level = ClassLevel.objects.create(school=self.school, name='JSS 1', order_rank=7)
        group = ClassGroup.objects.create(school=self.school, class_level=level, name='Gold')
        subject = Subject.objects.create(school=self.school, name='Mathematics', code='MTH')

        cs = ClassSubject.objects.create(school=self.school, class_group=group, subject=subject)
        self.assertEqual(cs.subject.name, 'Mathematics')

        # Duplicate class subject assignment must fail
        with self.assertRaises(IntegrityError):
            ClassSubject.objects.create(school=self.school, class_group=group, subject=subject)

    def test_student_enrollment_uniqueness_per_session(self):
        """Test student enrollment uniqueness constraint prevents duplicate enrollment in same session."""
        session = AcademicSession.objects.create(school=self.school, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        level = ClassLevel.objects.create(school=self.school, name='Primary 1', order_rank=1)
        group_1 = ClassGroup.objects.create(school=self.school, class_level=level, name='Gold')
        group_2 = ClassGroup.objects.create(school=self.school, class_level=level, name='Blue')

        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student_profile,
            session=session,
            class_group=group_1,
        )

        # Attempting second enrollment for same student and session
        with self.assertRaises(IntegrityError):
            StudentEnrollment.objects.create(
                school=self.school,
                student=self.student_profile,
                session=session,
                class_group=group_2,
            )

    def test_enrollment_historical_protection_on_delete(self):
        """
        Test that deleting a student or session with historical enrollments
        is blocked by models.PROTECT to protect academic history.
        """
        session = AcademicSession.objects.create(school=self.school, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        level = ClassLevel.objects.create(school=self.school, name='Primary 1', order_rank=1)
        group = ClassGroup.objects.create(school=self.school, class_level=level, name='Gold')

        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student_profile,
            session=session,
            class_group=group,
        )

        with self.assertRaises(ProtectedError):
            session.delete()

        with self.assertRaises(ProtectedError):
            self.student_profile.delete()

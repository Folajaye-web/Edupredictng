"""
Critical Multi-School Cross-Tenant Isolation Tests for Academic Structure
"""

from datetime import date
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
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


class AcademicIsolationTests(TestCase):
    """
    Exhaustive security test suite verifying that academic sessions, classes, subjects,
    enrolments, and teacher assignments cannot leak or cross school boundaries.
    """

    def setUp(self):
        self.client = Client()

        # School A (Lagos Model College)
        self.school_a = School.objects.create(name='Lagos Model College', code='LMC-01', contact_email='info@lmc.edu', is_active=True)
        self.owner_a = User.objects.create_user(email='owner@lmc.edu', password='Password123!', first_name='Chukwuma', last_name='Eze')
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_a_user = User.objects.create_user(email='teacher@lmc.edu', password='Password123!', first_name='Amina', last_name='Bello')
        SchoolMembership.objects.create(user=self.teacher_a_user, school=self.school_a, role=Role.TEACHER, is_primary=True)
        self.teacher_a = TeacherProfile.objects.create(user=self.teacher_a_user, school=self.school_a, staff_id='LMC-T01')

        self.student_a_user = User.objects.create_user(email='student@lmc.edu', password='Password123!', first_name='Emeka', last_name='Okafor')
        SchoolMembership.objects.create(user=self.student_a_user, school=self.school_a, role=Role.STUDENT, is_primary=True)
        self.student_a = StudentProfile.objects.create(user=self.student_a_user, school=self.school_a, admission_number='LMC-S01')

        self.session_a = AcademicSession.objects.create(school=self.school_a, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        self.level_a = ClassLevel.objects.create(school=self.school_a, name='Primary 1', order_rank=1)
        self.group_a = ClassGroup.objects.create(school=self.school_a, class_level=self.level_a, name='Gold')
        self.subject_a = Subject.objects.create(school=self.school_a, name='Mathematics', code='MTH')
        self.cs_a = ClassSubject.objects.create(school=self.school_a, class_group=self.group_a, subject=self.subject_a)

        # School B (Greensprings Academy)
        self.school_b = School.objects.create(name='Greensprings Academy', code='GSA-02', contact_email='info@gsa.edu', is_active=True)
        self.owner_b = User.objects.create_user(email='owner@gsa.edu', password='Password123!', first_name='Folashade', last_name='Adefisayo')
        SchoolMembership.objects.create(user=self.owner_b, school=self.school_b, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_b_user = User.objects.create_user(email='teacher@gsa.edu', password='Password123!', first_name='Babajide', last_name='Sanwo')
        SchoolMembership.objects.create(user=self.teacher_b_user, school=self.school_b, role=Role.TEACHER, is_primary=True)
        self.teacher_b = TeacherProfile.objects.create(user=self.teacher_b_user, school=self.school_b, staff_id='GSA-T01')

        self.student_b_user = User.objects.create_user(email='student@gsa.edu', password='Password123!', first_name='Kelechi', last_name='Iheanacho')
        SchoolMembership.objects.create(user=self.student_b_user, school=self.school_b, role=Role.STUDENT, is_primary=True)
        self.student_b = StudentProfile.objects.create(user=self.student_b_user, school=self.school_b, admission_number='GSA-S01')

        self.session_b = AcademicSession.objects.create(school=self.school_b, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        self.level_b = ClassLevel.objects.create(school=self.school_b, name='Senior High 3', order_rank=12)
        self.group_b = ClassGroup.objects.create(school=self.school_b, class_level=self.level_b, name='Emerald')
        self.subject_b = Subject.objects.create(school=self.school_b, name='Physics', code='PHY')
        self.cs_b = ClassSubject.objects.create(school=self.school_b, class_group=self.group_b, subject=self.subject_b)

    def test_owner_a_cannot_see_school_b_curriculum(self):
        """Verify School A owner only sees School A sessions, classes, and subjects."""
        self.client.login(email='owner@lmc.edu', password='Password123!')

        # Classes page
        response = self.client.get(reverse('academics:classes'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Primary 1')
        self.assertContains(response, 'Gold')
        self.assertNotContains(response, 'Senior High 3')
        self.assertNotContains(response, 'Emerald')

        # Subjects page
        response = self.client.get(reverse('academics:subjects'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Mathematics')
        self.assertContains(response, 'MTH')
        self.assertNotContains(response, 'Physics')
        self.assertNotContains(response, 'PHY')

    def test_cross_school_student_enrollment_rejected(self):
        """Verify that enrolling School A student into School B's class group raises ValidationError."""
        enrollment = StudentEnrollment(
            school=self.school_a,
            student=self.student_a,
            session=self.session_a,
            class_group=self.group_b,  # Belongs to School B!
        )
        with self.assertRaises(ValidationError):
            enrollment.clean()

    def test_cross_school_teacher_assignment_rejected(self):
        """Verify that assigning School A teacher to School B's class subject raises ValidationError."""
        assignment = TeacherAssignment(
            school=self.school_a,
            teacher=self.teacher_a,
            class_subject=self.cs_b,  # Belongs to School B!
            session=self.session_a,
        )
        with self.assertRaises(ValidationError):
            assignment.clean()

    def test_teacher_cannot_manage_academic_structure(self):
        """Verify teachers receive HTTP 403 if they attempt to access academic structure views."""
        self.client.login(email='teacher@lmc.edu', password='Password123!')

        for route_name in ['academics:sessions', 'academics:classes', 'academics:subjects', 'academics:enrollments', 'academics:assignments']:
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 403)

    def test_student_cannot_manage_academic_structure(self):
        """Verify students receive HTTP 403 if they attempt to access academic structure views."""
        self.client.login(email='student@lmc.edu', password='Password123!')

        for route_name in ['academics:sessions', 'academics:classes', 'academics:subjects', 'academics:enrollments', 'academics:assignments']:
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 403)

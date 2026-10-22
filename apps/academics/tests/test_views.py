"""
Automated Unit Tests for Academic Management Views
"""

from datetime import date
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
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


class AcademicViewsTests(TestCase):
    """Test suite for academic management views."""

    def setUp(self):
        self.client = Client()

        # School A
        self.school_a = School.objects.create(name='Lagos Model College', code='LMC-01', contact_email='info@lmc.edu', is_active=True)
        self.owner_a = User.objects.create_user(email='owner@lmc.edu', password='Password123!', first_name='Chukwuma', last_name='Eze')
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_a_user = User.objects.create_user(email='teacher@lmc.edu', password='Password123!', first_name='Amina', last_name='Bello')
        SchoolMembership.objects.create(user=self.teacher_a_user, school=self.school_a, role=Role.TEACHER, is_primary=True)
        self.teacher_a = TeacherProfile.objects.create(user=self.teacher_a_user, school=self.school_a, staff_id='LMC-T01')

        self.student_a_user = User.objects.create_user(email='student@lmc.edu', password='Password123!', first_name='Emeka', last_name='Okafor')
        SchoolMembership.objects.create(user=self.student_a_user, school=self.school_a, role=Role.STUDENT, is_primary=True)
        self.student_a = StudentProfile.objects.create(user=self.student_a_user, school=self.school_a, admission_number='LMC-S01')

        # School B
        self.school_b = School.objects.create(name='Greensprings Academy', code='GSA-02', contact_email='info@gsa.edu', is_active=True)
        self.subject_b = Subject.objects.create(school=self.school_b, name='Physics', code='PHY')

    def test_sessions_view_renders_and_creates_session(self):
        """Test GET and POST on academics:sessions view."""
        self.client.login(email='owner@lmc.edu', password='Password123!')

        # GET
        response = self.client.get(reverse('academics:sessions'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'academics/sessions.html')

        # POST add session
        post_response = self.client.post(
            reverse('academics:sessions'),
            {
                'action': 'add_session',
                'name': '2026/2027',
                'start_date': '2026-09-01',
                'end_date': '2027-07-20',
                'is_current': True,
            },
        )
        self.assertEqual(post_response.status_code, 302)
        created_session = AcademicSession.objects.get(school=self.school_a, name='2026/2027')
        self.assertTrue(created_session.is_current)

    def test_classes_view_creates_level_and_group(self):
        """Test creating class levels and streams via academics:classes."""
        self.client.login(email='owner@lmc.edu', password='Password123!')

        # POST add level
        resp_level = self.client.post(
            reverse('academics:classes'),
            {
                'action': 'add_level',
                'name': 'Primary 1',
                'order_rank': 1,
            },
        )
        self.assertEqual(resp_level.status_code, 302)
        level = ClassLevel.objects.get(school=self.school_a, name='Primary 1')

        # POST add group
        resp_group = self.client.post(
            reverse('academics:classes'),
            {
                'action': 'add_group',
                'class_level': level.id,
                'name': 'Gold',
            },
        )
        self.assertEqual(resp_group.status_code, 302)
        self.assertTrue(ClassGroup.objects.filter(school=self.school_a, class_level=level, name='Gold').exists())

    def test_subjects_view_and_toggle_activation(self):
        """Test adding subject and toggling its active status."""
        self.client.login(email='owner@lmc.edu', password='Password123!')

        # POST add subject
        self.client.post(
            reverse('academics:subjects'),
            {
                'action': 'add_subject',
                'name': 'Mathematics',
                'code': 'MTH',
                'is_active': True,
            },
        )
        subject = Subject.objects.get(school=self.school_a, code='MTH')
        self.assertTrue(subject.is_active)

        # Toggle status
        toggle_url = reverse('academics:subject_toggle', kwargs={'subject_id': subject.id})
        self.client.post(toggle_url)
        subject.refresh_from_db()
        self.assertFalse(subject.is_active)

    def test_cross_school_object_lookup_returns_404(self):
        """Test attempting to modify another school's subject returns HTTP 404."""
        self.client.login(email='owner@lmc.edu', password='Password123!')

        # Attempt to toggle School B's subject
        toggle_url = reverse('academics:subject_toggle', kwargs={'subject_id': self.subject_b.id})
        response = self.client.post(toggle_url)
        self.assertEqual(response.status_code, 404)

    def test_enrollments_view_flow(self):
        """Test enrolling student into session and class group."""
        self.client.login(email='owner@lmc.edu', password='Password123!')
        session = AcademicSession.objects.create(school=self.school_a, name='2025/2026', start_date=date(2025, 9, 1), end_date=date(2026, 7, 20))
        level = ClassLevel.objects.create(school=self.school_a, name='Primary 1', order_rank=1)
        group = ClassGroup.objects.create(school=self.school_a, class_level=level, name='Gold')

        response = self.client.post(
            reverse('academics:enrollments'),
            {
                'student': self.student_a.id,
                'session': session.id,
                'class_group': group.id,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(StudentEnrollment.objects.filter(school=self.school_a, student=self.student_a, session=session).exists())

"""
Critical Multi-School Cross-Tenant Security and Data Isolation Test Suite
"""

from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from apps.schools.models import School, SchoolMembership, Role, TeacherProfile, StudentProfile

User = get_user_model()


class MultiSchoolIsolationTests(TestCase):
    """
    Exhaustive tests verifying that records, querysets, views, and actions
    are strictly isolated between independent schools.
    """

    def setUp(self):
        self.client = Client()

        # School A (Lagos Model College)
        self.school_a = School.objects.create(name='Lagos Model College', code='LMC-01', contact_email='info@lmc.edu', is_active=True)
        self.owner_a = User.objects.create_user(email='owner@lmc.edu', password='Password123!', first_name='Chukwuma', last_name='Eze')
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_a_user = User.objects.create_user(email='teacher@lmc.edu', password='Password123!', first_name='Amina', last_name='Bello')
        SchoolMembership.objects.create(user=self.teacher_a_user, school=self.school_a, role=Role.TEACHER, is_primary=True)
        self.teacher_a_profile = TeacherProfile.objects.create(user=self.teacher_a_user, school=self.school_a, staff_id='LMC-T01')

        self.student_a_user = User.objects.create_user(email='student@lmc.edu', password='Password123!', first_name='Emeka', last_name='Okafor')
        SchoolMembership.objects.create(user=self.student_a_user, school=self.school_a, role=Role.STUDENT, is_primary=True)
        self.student_a_profile = StudentProfile.objects.create(user=self.student_a_user, school=self.school_a, admission_number='LMC-S01')

        # School B (Greensprings Academy)
        self.school_b = School.objects.create(name='Greensprings Academy', code='GSA-02', contact_email='info@gsa.edu', is_active=True)
        self.owner_b = User.objects.create_user(email='owner@gsa.edu', password='Password123!', first_name='Folashade', last_name='Adefisayo')
        SchoolMembership.objects.create(user=self.owner_b, school=self.school_b, role=Role.SCHOOL_OWNER, is_primary=True)

        self.teacher_b_user = User.objects.create_user(email='teacher@gsa.edu', password='Password123!', first_name='Babajide', last_name='Sanwo')
        SchoolMembership.objects.create(user=self.teacher_b_user, school=self.school_b, role=Role.TEACHER, is_primary=True)
        self.teacher_b_profile = TeacherProfile.objects.create(user=self.teacher_b_user, school=self.school_b, staff_id='GSA-T01')

        self.student_b_user = User.objects.create_user(email='student@gsa.edu', password='Password123!', first_name='Kelechi', last_name='Iheanacho')
        SchoolMembership.objects.create(user=self.student_b_user, school=self.school_b, role=Role.STUDENT, is_primary=True)
        self.student_b_profile = StudentProfile.objects.create(user=self.student_b_user, school=self.school_b, admission_number='GSA-S01')

    def test_owner_a_cannot_see_school_b_teachers(self):
        """Verify School A owner only sees School A teachers and never School B teachers."""
        self.client.login(email='owner@lmc.edu', password='Password123!')
        response = self.client.get(reverse('schools:owner_teachers'))
        self.assertEqual(response.status_code, 200)

        # School A teacher must be visible
        self.assertContains(response, 'LMC-T01')
        self.assertContains(response, 'Amina Bello')

        # School B teacher must NOT be visible
        self.assertNotContains(response, 'GSA-T01')
        self.assertNotContains(response, 'Babajide Sanwo')

    def test_owner_a_cannot_see_school_b_students(self):
        """Verify School A owner only sees School A students and never School B students."""
        self.client.login(email='owner@lmc.edu', password='Password123!')
        response = self.client.get(reverse('schools:owner_students'))
        self.assertEqual(response.status_code, 200)

        # School A student must be visible
        self.assertContains(response, 'LMC-S01')
        self.assertContains(response, 'Emeka Okafor')

        # School B student must NOT be visible
        self.assertNotContains(response, 'GSA-S01')
        self.assertNotContains(response, 'Kelechi Iheanacho')

    def test_owner_a_cannot_add_teacher_to_school_b(self):
        """
        Verify that even if an attacker modifies the POST payload to submit school_id=school_b.id,
        the server ignores it and binds the teacher strictly to the authenticated owner's school.
        """
        self.client.login(email='owner@lmc.edu', password='Password123!')
        response = self.client.post(
            reverse('schools:owner_teachers'),
            {
                'first_name': 'Injected',
                'last_name': 'Teacher',
                'email': 'injected.teacher@tampered.com',
                'staff_id': 'INJ-001',
                'qualification': 'B.Sc Tampering',
                'password': 'SecurePassword123!',
                'school_id': self.school_b.id,  # Tampered field
                'school': self.school_b.id,     # Tampered field
            },
        )
        self.assertEqual(response.status_code, 302)

        # The new teacher MUST belong to School A, NEVER School B
        injected_profile = TeacherProfile.objects.get(staff_id='INJ-001')
        self.assertEqual(injected_profile.school, self.school_a)
        self.assertNotEqual(injected_profile.school, self.school_b)

    def test_owner_a_cannot_add_student_to_school_b(self):
        """
        Verify that student enrollment binds strictly to the authenticated owner's school,
        ignoring any client-submitted school identifiers.
        """
        self.client.login(email='owner@lmc.edu', password='Password123!')
        response = self.client.post(
            reverse('schools:owner_students'),
            {
                'first_name': 'Injected',
                'last_name': 'Student',
                'email': 'injected.student@tampered.com',
                'admission_number': 'INJ-S001',
                'date_of_birth': '2010-05-15',
                'gender': 'Male',
                'password': 'SecurePassword123!',
                'school_id': self.school_b.id,
            },
        )
        self.assertEqual(response.status_code, 302)

        injected_profile = StudentProfile.objects.get(admission_number='INJ-S001')
        self.assertEqual(injected_profile.school, self.school_a)
        self.assertNotEqual(injected_profile.school, self.school_b)

    def test_teacher_cannot_access_owner_dashboard(self):
        """Verify teachers are denied access to school owner dashboards with HTTP 403."""
        self.client.login(email='teacher@lmc.edu', password='Password123!')
        response = self.client.get(reverse('schools:owner_dashboard'))
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_access_owner_or_teacher_dashboards(self):
        """Verify students are denied access to teacher and owner dashboards with HTTP 403."""
        self.client.login(email='student@lmc.edu', password='Password123!')
        response_owner = self.client.get(reverse('schools:owner_dashboard'))
        self.assertEqual(response_owner.status_code, 403)

        response_teacher = self.client.get(reverse('schools:teacher_dashboard'))
        self.assertEqual(response_teacher.status_code, 403)

    def test_suspended_school_blocks_all_members_without_data_deletion(self):
        """
        Verify that suspending a school blocks teacher and student access immediately,
        while preserving all database records.
        """
        # Suspend School A
        self.school_a.is_active = False
        self.school_a.save()

        # Teacher A attempts access -> Blocked (HTTP 403)
        self.client.login(email='teacher@lmc.edu', password='Password123!')
        response_teacher = self.client.get(reverse('schools:teacher_dashboard'))
        self.assertEqual(response_teacher.status_code, 403)
        self.assertContains(response_teacher, 'Temporarily Suspended', status_code=403)

        # Student A attempts access -> Blocked (HTTP 403)
        self.client.login(email='student@lmc.edu', password='Password123!')
        response_student = self.client.get(reverse('schools:student_dashboard'))
        self.assertEqual(response_student.status_code, 403)
        self.assertContains(response_student, 'Temporarily Suspended', status_code=403)

        # Owner A attempts access -> Blocked (HTTP 403)
        self.client.login(email='owner@lmc.edu', password='Password123!')
        response_owner = self.client.get(reverse('schools:owner_dashboard'))
        self.assertEqual(response_owner.status_code, 403)

        # Confirm data is still intact in the database
        self.assertTrue(TeacherProfile.objects.filter(staff_id='LMC-T01').exists())
        self.assertTrue(StudentProfile.objects.filter(admission_number='LMC-S01').exists())
        self.assertEqual(self.school_a.memberships.count(), 3)

    def test_teacher_can_view_and_add_students(self):
        """Verify teacher can view students for their school and enroll new students."""
        self.client.login(email='teacher@lmc.edu', password='Password123!')
        response = self.client.get(reverse('schools:teacher_students'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'LMC-S01')
        self.assertNotContains(response, 'GSA-S01')

        # Teacher adds a new student to School A
        post_response = self.client.post(
            reverse('schools:teacher_students'),
            {
                'first_name': 'Chidi',
                'last_name': 'Nnamdi',
                'email': 'chidi.nnamdi@lmc.edu',
                'admission_number': 'LMC-S02',
                'date_of_birth': '2011-03-20',
                'gender': 'Male',
                'password': 'SecureStudentPass123!',
            },
        )
        self.assertEqual(post_response.status_code, 302)

        # Confirm new student is created and bound to School A
        new_student = StudentProfile.objects.get(admission_number='LMC-S02')
        self.assertEqual(new_student.school, self.school_a)
        self.assertEqual(new_student.user.get_full_name(), 'Chidi Nnamdi')
        self.assertTrue(
            SchoolMembership.objects.filter(
                user=new_student.user,
                school=self.school_a,
                role=Role.STUDENT,
            ).exists()
        )

    def test_student_cannot_access_teacher_students_view(self):
        """Verify student is denied access to teacher student management view."""
        self.client.login(email='student@lmc.edu', password='Password123!')
        response = self.client.get(reverse('schools:teacher_students'))
        self.assertEqual(response.status_code, 403)


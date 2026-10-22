"""
Automated Tests for Server-Side Role and School Permissions
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from apps.schools.models import School, SchoolMembership, Role
from apps.schools.permissions import (
    is_super_admin,
    is_school_owner,
    is_teacher,
    is_student,
    validate_school_access,
    get_user_active_school,
)

User = get_user_model()


class PermissionHelperTests(TestCase):
    """Test suite for role checking helpers and school access validators."""

    def setUp(self):
        self.school_a = School.objects.create(name='School A', code='SCH-A', contact_email='a@sch.com', is_active=True)
        self.school_b = School.objects.create(name='School B', code='SCH-B', contact_email='b@sch.com', is_active=True)
        self.suspended_school = School.objects.create(name='Suspended School', code='SCH-S', contact_email='s@sch.com', is_active=False)

        # Users
        self.owner_a = User.objects.create_user(email='owner.a@sch.com', password='Password123!', first_name='Owner', last_name='A')
        SchoolMembership.objects.create(user=self.owner_a, school=self.school_a, role=Role.SCHOOL_OWNER)

        self.teacher_a = User.objects.create_user(email='teacher.a@sch.com', password='Password123!', first_name='Teacher', last_name='A')
        SchoolMembership.objects.create(user=self.teacher_a, school=self.school_a, role=Role.TEACHER)

        self.student_a = User.objects.create_user(email='student.a@sch.com', password='Password123!', first_name='Student', last_name='A')
        SchoolMembership.objects.create(user=self.student_a, school=self.school_a, role=Role.STUDENT)

        self.super_admin = User.objects.create_superuser(email='super@edupredict.com', password='Password123!', first_name='Super', last_name='Admin')

        self.suspended_teacher = User.objects.create_user(email='teacher.sus@sch.com', password='Password123!', first_name='Teacher', last_name='Sus')
        SchoolMembership.objects.create(user=self.suspended_teacher, school=self.suspended_school, role=Role.TEACHER)

    def test_role_resolution(self):
        """Test each role check returns correct boolean."""
        self.assertTrue(is_school_owner(self.owner_a))
        self.assertFalse(is_teacher(self.owner_a))
        self.assertFalse(is_student(self.owner_a))

        self.assertTrue(is_teacher(self.teacher_a))
        self.assertFalse(is_school_owner(self.teacher_a))
        self.assertFalse(is_student(self.teacher_a))

        self.assertTrue(is_student(self.student_a))
        self.assertFalse(is_school_owner(self.student_a))
        self.assertFalse(is_teacher(self.student_a))

        self.assertTrue(is_super_admin(self.super_admin))
        self.assertFalse(is_school_owner(self.super_admin))

    def test_get_user_active_school(self):
        """Test retrieving the user's active school."""
        self.assertEqual(get_user_active_school(self.owner_a), self.school_a)
        self.assertEqual(get_user_active_school(self.teacher_a), self.school_a)
        self.assertEqual(get_user_active_school(self.student_a), self.school_a)
        self.assertIsNone(get_user_active_school(self.super_admin))

    def test_validate_school_access_own_school_passes(self):
        """Test user accessing their own school passes validation."""
        self.assertTrue(validate_school_access(self.owner_a, self.school_a))
        self.assertTrue(validate_school_access(self.teacher_a, self.school_a))

    def test_validate_school_access_other_school_raises_permission_denied(self):
        """Test user attempting to access another school raises PermissionDenied."""
        with self.assertRaises(PermissionDenied):
            validate_school_access(self.owner_a, self.school_b)

        with self.assertRaises(PermissionDenied):
            validate_school_access(self.teacher_a, self.school_b)

        with self.assertRaises(PermissionDenied):
            validate_school_access(self.student_a, self.school_b)

    def test_validate_school_access_suspended_school_raises_permission_denied(self):
        """Test user belonging to a suspended school is blocked."""
        with self.assertRaises(PermissionDenied):
            validate_school_access(self.suspended_teacher, self.suspended_school)

"""
Automated Tests for School, SchoolMembership, and Profiles
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from apps.schools.models import School, SchoolMembership, Role, TeacherProfile, StudentProfile

User = get_user_model()


class SchoolModelTests(TestCase):
    """Test suite for School and SchoolMembership models."""

    def setUp(self):
        self.school = School.objects.create(
            name='Kings College Lagos',
            code='KCL-001',
            contact_email='admin@kingscollege.edu.ng',
            phone_number='+2348011112222',
            address='Lagos Island, Lagos',
            is_active=True,
        )
        self.user = User.objects.create_user(
            email='principal@kingscollege.edu.ng',
            password='TestPassword123!',
            first_name='Aliyu',
            last_name='Mohammed',
        )

    def test_school_creation(self):
        """Test school fields and string representation."""
        self.assertEqual(str(self.school), 'Kings College Lagos (KCL-001)')
        self.assertTrue(self.school.is_active)

    def test_duplicate_school_code_rejected(self):
        """Test database unique constraint on school code."""
        with self.assertRaises(IntegrityError):
            School.objects.create(
                name='Duplicate Code School',
                code='KCL-001',
                contact_email='other@kingscollege.edu.ng',
            )

    def test_school_membership_creation(self):
        """Test creating school membership for owner."""
        membership = SchoolMembership.objects.create(
            user=self.user,
            school=self.school,
            role=Role.SCHOOL_OWNER,
            is_primary=True,
        )
        self.assertEqual(membership.role, Role.SCHOOL_OWNER)
        self.assertEqual(membership.school, self.school)
        self.assertTrue(membership.is_primary)

    def test_duplicate_user_school_role_membership_rejected(self):
        """Test uniqueness constraint on (user, school, role)."""
        SchoolMembership.objects.create(
            user=self.user,
            school=self.school,
            role=Role.SCHOOL_OWNER,
        )
        with self.assertRaises(IntegrityError):
            SchoolMembership.objects.create(
                user=self.user,
                school=self.school,
                role=Role.SCHOOL_OWNER,
            )

    def test_teacher_profile_creation_and_uniqueness(self):
        """Test teacher profile creation and unique staff_id per school."""
        teacher_user = User.objects.create_user(
            email='maths.teacher@kingscollege.edu.ng',
            password='Password123!',
            first_name='Emeka',
            last_name='Ani',
        )
        SchoolMembership.objects.create(
            user=teacher_user,
            school=self.school,
            role=Role.TEACHER,
        )
        profile = TeacherProfile.objects.create(
            user=teacher_user,
            school=self.school,
            staff_id='STAFF-001',
            qualification='B.Sc Mathematics',
        )
        self.assertEqual(profile.staff_id, 'STAFF-001')
        self.assertEqual(profile.school, self.school)

        # Duplicate staff_id in the SAME school must fail
        other_user = User.objects.create_user(
            email='physics.teacher@kingscollege.edu.ng',
            password='Password123!',
            first_name='Tunde',
            last_name='Bakare',
        )
        with self.assertRaises(IntegrityError):
            TeacherProfile.objects.create(
                user=other_user,
                school=self.school,
                staff_id='STAFF-001',
            )

    def test_student_profile_creation_and_uniqueness(self):
        """Test student profile creation and unique admission_number per school."""
        student_user = User.objects.create_user(
            email='student.one@kingscollege.edu.ng',
            password='Password123!',
            first_name='Chidi',
            last_name='Obi',
        )
        SchoolMembership.objects.create(
            user=student_user,
            school=self.school,
            role=Role.STUDENT,
        )
        profile = StudentProfile.objects.create(
            user=student_user,
            school=self.school,
            admission_number='ADM-2026-001',
            gender='Male',
        )
        self.assertEqual(profile.admission_number, 'ADM-2026-001')

        # Duplicate admission number in the SAME school must fail
        other_student = User.objects.create_user(
            email='student.two@kingscollege.edu.ng',
            password='Password123!',
            first_name='Ngozi',
            last_name='Eze',
        )
        with self.assertRaises(IntegrityError):
            StudentProfile.objects.create(
                user=other_student,
                school=self.school,
                admission_number='ADM-2026-001',
            )

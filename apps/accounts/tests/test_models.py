"""
Automated Unit Tests for CustomUser Model and CustomUserManager
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.db import IntegrityError

User = get_user_model()


class CustomUserModelTests(TestCase):
    """Test suite for CustomUser model and manager."""

    def test_create_user_successful(self):
        """Test creating a regular user with valid email and password."""
        user = User.objects.create_user(
            email='teacher@greensprings.edu.ng',
            password='SecurePassword123!',
            first_name='Adebayo',
            last_name='Ogunlesi',
            phone_number='+2348012345678',
        )
        self.assertEqual(user.email, 'teacher@greensprings.edu.ng')
        self.assertEqual(user.first_name, 'Adebayo')
        self.assertEqual(user.last_name, 'Ogunlesi')
        self.assertEqual(user.get_full_name(), 'Adebayo Ogunlesi')
        self.assertTrue(user.check_password('SecurePassword123!'))
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(str(user), 'Adebayo Ogunlesi')

    def test_create_user_email_normalized(self):
        """Test that user email domain is automatically normalized to lowercase."""
        user = User.objects.create_user(
            email='Principal@CoronaSchools.EDU.NG',
            password='SecurePassword123!',
            first_name='Folashade',
            last_name='Adefisayo',
        )
        self.assertEqual(user.email, 'Principal@coronaschools.edu.ng')

    def test_create_user_missing_email_raises_error(self):
        """Test that creating a user without an email raises ValueError."""
        with self.assertRaises(ValueError):
            User.objects.create_user(
                email='',
                password='SecurePassword123!',
                first_name='No',
                last_name='Email',
            )

        with self.assertRaises(ValueError):
            User.objects.create_user(
                email=None,
                password='SecurePassword123!',
                first_name='No',
                last_name='Email',
            )

    def test_create_superuser_successful(self):
        """Test creating a superuser with is_staff=True and is_superuser=True."""
        admin_user = User.objects.create_superuser(
            email='superadmin@edupredict.com',
            password='AdminPassword123!',
            first_name='System',
            last_name='Administrator',
        )
        self.assertEqual(admin_user.email, 'superadmin@edupredict.com')
        self.assertTrue(admin_user.is_active)
        self.assertTrue(admin_user.is_staff)
        self.assertTrue(admin_user.is_superuser)

    def test_create_superuser_invalid_flags_raise_error(self):
        """Test that creating superuser with False staff/superuser flags raises ValueError."""
        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email='fakeadmin1@edupredict.com',
                password='AdminPassword123!',
                is_staff=False,
            )

        with self.assertRaises(ValueError):
            User.objects.create_superuser(
                email='fakeadmin2@edupredict.com',
                password='AdminPassword123!',
                is_superuser=False,
            )

    def test_duplicate_email_rejected_by_database(self):
        """Test that database enforces unique constraint on email."""
        User.objects.create_user(
            email='duplicate@school.edu.ng',
            password='Password123!',
            first_name='First',
            last_name='User',
        )
        with self.assertRaises(IntegrityError):
            User.objects.create_user(
                email='duplicate@school.edu.ng',
                password='Password456!',
                first_name='Second',
                last_name='User',
            )

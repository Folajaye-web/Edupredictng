"""
Automated Tests for School Views, Registration, and Super Admin Management
"""

from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from apps.schools.models import School, SchoolMembership, Role

User = get_user_model()


class SchoolViewsTests(TestCase):
    """Test suite for school registration, dashboard dispatch, and super admin governance."""

    def setUp(self):
        self.client = Client()
        self.school = School.objects.create(name='Atlantic Hall', code='AH-01', contact_email='info@ah.edu', is_active=True)

        # Owner
        self.owner = User.objects.create_user(email='owner@ah.edu', password='Password123!', first_name='Taiwo', last_name='Aluko')
        SchoolMembership.objects.create(user=self.owner, school=self.school, role=Role.SCHOOL_OWNER, is_primary=True)

        # Super Admin
        self.super_admin = User.objects.create_superuser(email='super@edupredict.com', password='Password123!', first_name='Platform', last_name='Admin')

    def test_school_registration_page_renders_200(self):
        """Test GET request to school registration renders form."""
        response = self.client.get(reverse('schools:register'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'schools/register.html')
        self.assertContains(response, 'Register Your School')

    def test_school_registration_creates_school_and_owner_atomically(self):
        """Test valid POST registers school and logs in the new owner."""
        response = self.client.post(
            reverse('schools:register'),
            {
                'school_name': 'Corona High School',
                'school_code': 'CHS-01',
                'school_email': 'contact@coronahigh.edu.ng',
                'phone_number': '+2348033334444',
                'address': 'Agbara, Ogun State',
                'owner_first_name': 'Adedoyin',
                'owner_last_name': 'Adesina',
                'owner_email': 'owner@coronahigh.edu.ng',
                'password': 'SecurePassword2026!',
                'password_confirm': 'SecurePassword2026!',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('schools:owner_dashboard'))

        # Verify DB records
        created_school = School.objects.get(code='CHS-01')
        self.assertEqual(created_school.name, 'Corona High School')

        created_user = User.objects.get(email='owner@coronahigh.edu.ng')
        self.assertEqual(created_user.first_name, 'Adedoyin')

        membership = SchoolMembership.objects.get(user=created_user, school=created_school)
        self.assertEqual(membership.role, Role.SCHOOL_OWNER)

        # Verify session is logged in
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(int(self.client.session['_auth_user_id']), created_user.pk)

    def test_dashboard_dispatch_routes_by_role(self):
        """Test /dashboard/ intelligently dispatches users based on role."""
        # Log in as owner -> routes to owner_dashboard
        self.client.login(email='owner@ah.edu', password='Password123!')
        response = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('schools:owner_dashboard'))

        # Log in as super admin -> routes to super_admin_dashboard
        self.client.login(email='super@edupredict.com', password='Password123!')
        response = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('schools:super_admin_dashboard'))

    def test_super_admin_dashboard_access_control(self):
        """Test only Super Admins can access platform oversight dashboard."""
        # School owner rejected with HTTP 403
        self.client.login(email='owner@ah.edu', password='Password123!')
        response_owner = self.client.get(reverse('schools:super_admin_dashboard'))
        self.assertEqual(response_owner.status_code, 403)

        # Super Admin allowed (HTTP 200)
        self.client.login(email='super@edupredict.com', password='Password123!')
        response_admin = self.client.get(reverse('schools:super_admin_dashboard'))
        self.assertEqual(response_admin.status_code, 200)
        self.assertContains(response_admin, 'Institutional Tenant Governance')

    def test_super_admin_toggle_school_suspension(self):
        """Test super admin toggling school is_active status."""
        self.client.login(email='super@edupredict.com', password='Password123!')
        self.assertTrue(self.school.is_active)

        # POST to toggle -> should suspend
        toggle_url = reverse('schools:super_admin_toggle_status', kwargs={'school_id': self.school.id})
        response = self.client.post(toggle_url)
        self.assertEqual(response.status_code, 302)

        self.school.refresh_from_db()
        self.assertFalse(self.school.is_active)

        # POST again -> should restore
        response2 = self.client.post(toggle_url)
        self.assertEqual(response2.status_code, 302)

        self.school.refresh_from_db()
        self.assertTrue(self.school.is_active)

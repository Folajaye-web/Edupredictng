"""
Automated Unit Tests for Authentication and Profile Views
"""

from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model

User = get_user_model()


class AuthenticationViewsTests(TestCase):
    """Test suite for login, logout, and profile views."""

    def setUp(self):
        self.client = Client()
        self.password = 'StrongSecret2026!'
        self.user = User.objects.create_user(
            email='teacher.ada@lagosmodel.edu.ng',
            password=self.password,
            first_name='Ada',
            last_name='Nnadi',
        )
        self.inactive_user = User.objects.create_user(
            email='suspended@lagosmodel.edu.ng',
            password=self.password,
            first_name='Suspended',
            last_name='User',
            is_active=False,
        )

    def test_login_page_renders_status_200(self):
        """Test GET request to login page returns HTTP 200 with template."""
        response = self.client.get(reverse('accounts:login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/login.html')
        self.assertContains(response, 'Sign in to EduPredict')

    def test_valid_login_redirects_and_creates_session(self):
        """Test POST request with valid credentials authenticates user."""
        response = self.client.post(
            reverse('accounts:login'),
            {
                'email': 'teacher.ada@lagosmodel.edu.ng',
                'password': self.password,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('core:home'))

        # Check session is authenticated
        self.assertIn('_auth_user_id', self.client.session)
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_with_next_url_redirects_correctly(self):
        """Test login preserves and redirects to safe next parameter."""
        target_url = reverse('accounts:profile')
        response = self.client.post(
            f"{reverse('accounts:login')}?next={target_url}",
            {
                'email': 'teacher.ada@lagosmodel.edu.ng',
                'password': self.password,
            },
        )
        self.assertRedirects(response, target_url)

    def test_invalid_password_rejected(self):
        """Test POST request with incorrect password fails and renders error."""
        response = self.client.post(
            reverse('accounts:login'),
            {
                'email': 'teacher.ada@lagosmodel.edu.ng',
                'password': 'WrongPassword!',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Invalid email or password')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_inactive_user_cannot_login(self):
        """Test deactivated accounts cannot authenticate."""
        response = self.client.post(
            reverse('accounts:login'),
            {
                'email': 'suspended@lagosmodel.edu.ng',
                'password': self.password,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'This account has been deactivated')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_view_clears_session_and_redirects(self):
        """Test logout clears session and redirects to login."""
        self.client.login(email='teacher.ada@lagosmodel.edu.ng', password=self.password)
        self.assertIn('_auth_user_id', self.client.session)

        response = self.client.get(reverse('accounts:logout'))
        self.assertEqual(response.status_code, 302)
        self.assertRedirects(response, reverse('accounts:login'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_profile_requires_login(self):
        """Test unauthenticated access to profile redirects to login."""
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 302)
        expected_url = f"{reverse('accounts:login')}?next={reverse('accounts:profile')}"
        self.assertRedirects(response, expected_url)

    def test_authenticated_profile_view_renders_200(self):
        """Test authenticated user can access their own profile."""
        self.client.login(email='teacher.ada@lagosmodel.edu.ng', password=self.password)
        response = self.client.get(reverse('accounts:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'accounts/profile.html')
        self.assertContains(response, 'Ada Nnadi')
        self.assertContains(response, 'teacher.ada@lagosmodel.edu.ng')

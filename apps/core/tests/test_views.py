"""
Automated Unit Tests for Core Views
"""

from django.test import TestCase, Client
from django.urls import reverse


class CoreViewsTests(TestCase):
    """Test suite for core views, templates, and CSRF protection."""

    def setUp(self):
        self.client = Client()

    def test_home_page_status_200(self):
        """Test GET request to home page returns HTTP 200."""
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'home.html')
        self.assertTemplateUsed(response, 'base.html')

    def test_home_page_contains_four_dashboards(self):
        """Test home page displays descriptions for the 4 core dashboards."""
        response = self.client.get(reverse('core:home'))
        content = response.content.decode('utf-8')
        self.assertIn('Student Dashboard', content)
        self.assertIn('Teacher Dashboard', content)
        self.assertIn('School Owner Dashboard', content)
        self.assertIn('Super Admin Dashboard', content)

    def test_csrf_token_present_in_login_form(self):
        """Test that the login form includes a valid CSRF token."""
        response = self.client.get(reverse('accounts:login'))
        self.assertContains(response, 'csrfmiddlewaretoken')

    def test_static_css_output_file_exists(self):
        """Test that the compiled Tailwind CSS file is generated and non-empty."""
        import os
        from django.conf import settings
        output_css_path = os.path.join(settings.STATICFILES_DIRS[0], 'css', 'output.css')
        self.assertTrue(os.path.exists(output_css_path))
        self.assertGreater(os.path.getsize(output_css_path), 1000)

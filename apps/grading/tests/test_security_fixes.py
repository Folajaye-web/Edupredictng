"""
Regression tests for the security / permission fixes:
- Teachers can only enter marks for class subjects they are assigned to.
- Score entry respects the results submission lock.
- Teachers can only create assessments for their own class subjects.
- Teachers can only open report cards for students in their assigned classes.
- The submission action "next" parameter cannot redirect off-site.
- Untrusted Origin headers are not added to the CSRF trusted list.
"""

from decimal import Decimal

from django.test import TestCase, Client
from django.urls import reverse

from apps.schools.models import SchoolMembership, Role, StudentProfile
from apps.academics.models import StudentEnrollment, ClassGroup
from apps.grading.models import Assessment, StudentScore, SubjectResultSubmission
from apps.grading.services import submit_subject_results
from apps.grading.tests.test_phase6_results_workflow import Phase6ResultsWorkflowTests, User


class SecurityFixTests(TestCase):
    # Reuse the Phase 6 fixture (school, owner, two teachers, students, Maths/Physics, assessments)
    setUp = Phase6ResultsWorkflowTests.setUp
    _enter_full_scores = Phase6ResultsWorkflowTests._enter_full_scores

    def test_unassigned_teacher_cannot_view_or_enter_marks(self):
        # other_teacher teaches Physics, not Mathematics
        self.client.force_login(self.other_teacher)
        url = reverse('grading:assessment_scores', kwargs={'pk': self.ca_assessment.pk})
        self.assertEqual(self.client.get(url).status_code, 403)
        res = self.client.post(url, {f'raw_mark_{self.student1.id}': '10'})
        self.assertEqual(res.status_code, 403)
        self.assertFalse(StudentScore.objects.filter(assessment=self.ca_assessment).exists())

    def test_assigned_teacher_can_enter_marks(self):
        self.client.force_login(self.teacher)
        url = reverse('grading:assessment_scores', kwargs={'pk': self.ca_assessment.pk})
        res = self.client.post(url, {f'raw_mark_{self.student1.id}': '20'})
        self.assertEqual(res.status_code, 302)
        score = StudentScore.objects.get(assessment=self.ca_assessment, student=self.student1)
        self.assertEqual(score.raw_mark, Decimal('20.00'))

    def test_scores_locked_after_submission(self):
        self._enter_full_scores()
        submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)
        self.assertTrue(
            SubjectResultSubmission.objects.get(school=self.school, class_subject=self.class_subject).is_locked
        )
        before = StudentScore.objects.get(assessment=self.ca_assessment, student=self.student1).raw_mark

        self.client.force_login(self.teacher)
        url = reverse('grading:assessment_scores', kwargs={'pk': self.ca_assessment.pk})
        self.client.post(url, {f'raw_mark_{self.student1.id}': '1'})

        after = StudentScore.objects.get(assessment=self.ca_assessment, student=self.student1).raw_mark
        self.assertEqual(before, after)

    def test_invalid_marks_are_skipped(self):
        self.client.force_login(self.teacher)
        url = reverse('grading:assessment_scores', kwargs={'pk': self.ca_assessment.pk})
        self.client.post(url, {
            f'raw_mark_{self.student1.id}': 'NaN',
            f'raw_mark_{self.student2.id}': '999',
        })
        self.assertFalse(StudentScore.objects.filter(assessment=self.ca_assessment).exists())

    def test_teacher_cannot_create_assessment_for_unassigned_subject(self):
        self.client.force_login(self.teacher)
        self.client.post(reverse('grading:assessments'), {
            'title': 'Sneaky Physics Quiz',
            'class_subject': self.other_class_subject.pk,
            'session': self.session.pk,
            'term': self.term.pk,
            'component': self.comp_ca.pk,
            'max_raw_marks': '10.00',
            'date_conducted': '2025-10-15',
        })
        self.assertFalse(Assessment.objects.filter(title='Sneaky Physics Quiz').exists())

    def test_teacher_cannot_open_report_card_of_student_outside_their_classes(self):
        # A student in the same school but in a class the teacher does not teach
        outsider_user = User.objects.create_user(
            email="outsider@stmary.com", password="StrongPassword123!",
            first_name="Out", last_name="Sider",
        )
        SchoolMembership.objects.create(user=outsider_user, school=self.school, role=Role.STUDENT, is_primary=True)
        outsider = StudentProfile.objects.create(user=outsider_user, school=self.school, admission_number="STU-999")
        other_group = ClassGroup.objects.create(school=self.school, class_level=self.class_level, name="Ruby")
        StudentEnrollment.objects.create(
            school=self.school, student=outsider, session=self.session,
            class_group=other_group, is_active=True,
        )

        self.client.force_login(self.teacher)
        res = self.client.get(reverse('grading:student_results'), {'student_id': outsider.pk})
        self.assertNotEqual(res.context['profile'].pk, outsider.pk)
        self.assertNotIn(outsider, list(res.context['available_students']))

    def test_submission_action_ignores_offsite_next(self):
        self._enter_full_scores()
        sub = submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)
        self.client.force_login(self.owner)
        res = self.client.post(
            reverse('grading:submission_action', kwargs={'submission_id': sub.pk}),
            {'action': 'approve', 'next': 'https://evil.example.com/phish'},
        )
        self.assertEqual(res.status_code, 302)
        self.assertNotIn('evil.example.com', res['Location'])

    def test_untrusted_origin_is_not_trusted_for_csrf(self):
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.owner)
        csrf_client.get(reverse('grading:submissions'))  # obtain csrf cookie
        token = csrf_client.cookies['csrftoken'].value if 'csrftoken' in csrf_client.cookies else ''
        res = csrf_client.post(
            reverse('grading:submissions'),
            {'csrfmiddlewaretoken': token, 'bulk_action': 'bulk_approve'},
            HTTP_ORIGIN='https://evil.example.com',
            secure=True,
        )
        self.assertEqual(res.status_code, 403)

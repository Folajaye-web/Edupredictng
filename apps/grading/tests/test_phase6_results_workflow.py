"""
Comprehensive Automated Test Suite for Phase 6:
Results Submission, School Owner Approval, Rejection Feedback, and Publication Workflow.
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, PermissionDenied

from apps.schools.models import School, SchoolMembership, Role, StudentProfile, TeacherProfile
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
from apps.grading.models import (
    GradingScheme,
    AssessmentComponent,
    GradeBand,
    Assessment,
    StudentScore,
    AttendanceRecord,
    FinalizedSubjectResult,
    SubjectResultSubmission,
    ResultStatus,
    ResultAuditLog,
)
from apps.grading.services import (
    submit_subject_results,
    approve_subject_results,
    reject_subject_results,
    publish_subject_results,
    reopen_subject_results_for_correction,
    validate_results_submission_eligibility,
)

User = get_user_model()


class Phase6ResultsWorkflowTests(TestCase):
    """
    Verification test cases for Phase 6 results lifecycle, permission enforcement,
    locking mechanisms, student privacy, and audit logging.
    """

    def setUp(self):
        self.client = Client()

        # School 1
        self.school = School.objects.create(name="St. Mary's High School", code="STMARY")

        # School Owner
        self.owner = User.objects.create_user(
            email="owner@stmary.com",
            password="StrongPassword123!",
            first_name="Sister",
            last_name="Clara",
        )
        SchoolMembership.objects.create(user=self.owner, school=self.school, role=Role.SCHOOL_OWNER, is_primary=True)

        # Authorized Teacher
        self.teacher = User.objects.create_user(
            email="teacher@stmary.com",
            password="StrongPassword123!",
            first_name="John",
            last_name="Eze",
        )
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role=Role.TEACHER, is_primary=True)
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher, school=self.school, staff_id="TCH-01")

        # Unauthorized Teacher (assigned to a different subject)
        self.other_teacher = User.objects.create_user(
            email="other_teacher@stmary.com",
            password="StrongPassword123!",
            first_name="Mary",
            last_name="Okon",
        )
        SchoolMembership.objects.create(user=self.other_teacher, school=self.school, role=Role.TEACHER, is_primary=True)
        self.other_teacher_profile = TeacherProfile.objects.create(user=self.other_teacher, school=self.school, staff_id="TCH-02")

        # Students
        self.student_user1 = User.objects.create_user(
            email="ada@stmary.com",
            password="StrongPassword123!",
            first_name="Ada",
            last_name="Obi",
        )
        SchoolMembership.objects.create(user=self.student_user1, school=self.school, role=Role.STUDENT, is_primary=True)
        self.student1 = StudentProfile.objects.create(user=self.student_user1, school=self.school, admission_number="STU-001")

        self.student_user2 = User.objects.create_user(
            email="bob@stmary.com",
            password="StrongPassword123!",
            first_name="Bob",
            last_name="Kanu",
        )
        SchoolMembership.objects.create(user=self.student_user2, school=self.school, role=Role.STUDENT, is_primary=True)
        self.student2 = StudentProfile.objects.create(user=self.student_user2, school=self.school, admission_number="STU-002")

        # School 2 (Tenant isolation test)
        self.school2 = School.objects.create(name="Greenwood Academy", code="GREENWD")
        self.student_user_other_school = User.objects.create_user(
            email="chidi@greenwood.com",
            password="StrongPassword123!",
            first_name="Chidi",
            last_name="Nnamdi",
        )
        SchoolMembership.objects.create(user=self.student_user_other_school, school=self.school2, role=Role.STUDENT, is_primary=True)
        self.student_other_school = StudentProfile.objects.create(user=self.student_user_other_school, school=self.school2, admission_number="GW-001")

        # Academics setup
        self.session = AcademicSession.objects.create(
            school=self.school,
            name="2025/2026",
            start_date="2025-09-01",
            end_date="2026-07-20",
            is_current=True,
        )
        self.term = Term.objects.create(
            school=self.school,
            session=self.session,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-15",
            is_current=True,
        )

        self.class_level = ClassLevel.objects.create(school=self.school, name="SSS 1", order_rank=10)
        self.class_group = ClassGroup.objects.create(school=self.school, class_level=self.class_level, name="Diamond")
        self.subject = Subject.objects.create(school=self.school, name="Mathematics", code="MTH")
        self.class_subject = ClassSubject.objects.create(school=self.school, class_group=self.class_group, subject=self.subject)

        # Other subject (for teacher scoping)
        self.other_subject = Subject.objects.create(school=self.school, name="Physics", code="PHY")
        self.other_class_subject = ClassSubject.objects.create(school=self.school, class_group=self.class_group, subject=self.other_subject)

        # Enroll students in Diamond class
        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student1,
            session=self.session,
            class_group=self.class_group,
            is_active=True,
        )
        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student2,
            session=self.session,
            class_group=self.class_group,
            is_active=True,
        )

        # Assign teacher to Mathematics
        TeacherAssignment.objects.create(
            school=self.school,
            teacher=self.teacher_profile,
            class_subject=self.class_subject,
            session=self.session,
            is_active=True,
        )
        # Assign other teacher to Physics
        TeacherAssignment.objects.create(
            school=self.school,
            teacher=self.other_teacher_profile,
            class_subject=self.other_class_subject,
            session=self.session,
            is_active=True,
        )

        # Grading Scheme setup: Standard 30% CA, 70% Exam
        self.scheme = GradingScheme.objects.create(
            school=self.school,
            name="Senior Secondary Scale",
            version=1,
            is_active=True,
            decimal_places=2,
            rounding_rule='ROUND_HALF_UP',
            attendance_enabled=False,
        )
        self.comp_ca = AssessmentComponent.objects.create(
            school=self.school,
            scheme=self.scheme,
            name="Continuous Assessment",
            component_type=AssessmentComponent.COMPONENT_TYPE_CA,
            weight_percentage=Decimal('30.00'),
            order=1,
        )
        self.comp_exam = AssessmentComponent.objects.create(
            school=self.school,
            scheme=self.scheme,
            name="Final Examination",
            component_type=AssessmentComponent.COMPONENT_TYPE_EXAM,
            weight_percentage=Decimal('70.00'),
            order=2,
        )
        GradeBand.objects.create(
            school=self.school,
            scheme=self.scheme,
            grade_letter="A",
            min_score=Decimal('70.00'),
            max_score=Decimal('100.00'),
            grade_point=Decimal('5.0'),
            remark="Excellent",
        )
        GradeBand.objects.create(
            school=self.school,
            scheme=self.scheme,
            grade_letter="C",
            min_score=Decimal('50.00'),
            max_score=Decimal('69.99'),
            grade_point=Decimal('3.0'),
            remark="Credit",
        )
        GradeBand.objects.create(
            school=self.school,
            scheme=self.scheme,
            grade_letter="F",
            min_score=Decimal('0.00'),
            max_score=Decimal('49.99'),
            grade_point=Decimal('0.0'),
            remark="Fail",
        )

        # Assessments
        self.ca_assessment = Assessment.objects.create(
            school=self.school,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=self.comp_ca,
            title="Mid-Term Test",
            max_raw_marks=Decimal('30.00'),
        )
        self.exam_assessment = Assessment.objects.create(
            school=self.school,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=self.comp_exam,
            title="Term Examination",
            max_raw_marks=Decimal('70.00'),
        )

    def _enter_full_scores(self):
        """Helper: enter complete valid scores for both students."""
        # Ada: 25/30 CA (83.33% * 30% = 25.00%), 60/70 Exam (85.71% * 70% = 60.00%) -> Final 85.00% (Grade A)
        StudentScore.objects.create(
            school=self.school,
            assessment=self.ca_assessment,
            student=self.student1,
            raw_mark=Decimal('25.00'),
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=self.exam_assessment,
            student=self.student1,
            raw_mark=Decimal('60.00'),
        )
        # Bob: 15/30 CA, 40/70 Exam -> Final 55.00% (Grade C)
        StudentScore.objects.create(
            school=self.school,
            assessment=self.ca_assessment,
            student=self.student2,
            raw_mark=Decimal('15.00'),
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=self.exam_assessment,
            student=self.student2,
            raw_mark=Decimal('40.00'),
        )

    # -------------------------------------------------------------------------
    # 1. Teacher Scoping and Permissions
    # -------------------------------------------------------------------------

    def test_teacher_can_view_only_assigned_subject_results(self):
        """Authorized teacher can access assigned subject; unauthorized teacher receives 403."""
        self.client.force_login(self.teacher)
        url_assigned = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject.id})
        response = self.client.get(f"{url_assigned}?session={self.session.id}&term={self.term.id}")
        self.assertEqual(response.status_code, 200)

        # Attempt to access Physics (assigned to other_teacher) -> 403
        url_unassigned = reverse('grading:subject_results', kwargs={'class_subject_id': self.other_class_subject.id})
        response_unassigned = self.client.get(f"{url_unassigned}?session={self.session.id}&term={self.term.id}")
        self.assertEqual(response_unassigned.status_code, 403)

    def test_school_owner_can_view_all_subjects(self):
        """School Owner has institutional oversight to view any subject's results."""
        self.client.force_login(self.owner)
        url = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject.id})
        res = self.client.get(f"{url}?session={self.session.id}&term={self.term.id}")
        self.assertEqual(res.status_code, 200)

    # -------------------------------------------------------------------------
    # 2. Submission Readiness & Missing Marks Validation
    # -------------------------------------------------------------------------

    def test_missing_scores_block_submission(self):
        """A missing score blocks submission, while zero, absent, and exempt do not."""
        # Only enter score for student1; student2 has missing marks
        StudentScore.objects.create(
            school=self.school,
            assessment=self.ca_assessment,
            student=self.student1,
            raw_mark=Decimal('25.00'),
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=self.exam_assessment,
            student=self.student1,
            raw_mark=Decimal('60.00'),
        )

        is_eligible, errors, _ = validate_results_submission_eligibility(
            self.school, self.class_subject, self.session, self.term, self.scheme
        )
        self.assertFalse(is_eligible)
        self.assertTrue(any("Bob Kanu" in e and "missing" in e for e in errors))

        # Attempting submit raises ValidationError
        with self.assertRaises(ValidationError):
            submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)

    def test_absent_and_exempt_scores_allow_submission(self):
        """Absent and exempt marks are distinguished from missing and permit submission."""
        # Ada: regular score
        StudentScore.objects.create(
            school=self.school,
            assessment=self.ca_assessment,
            student=self.student1,
            raw_mark=Decimal('20.00'),
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=self.exam_assessment,
            student=self.student1,
            raw_mark=Decimal('50.00'),
        )
        # Bob: Absent on CA, Exempt on Exam
        StudentScore.objects.create(
            school=self.school,
            assessment=self.ca_assessment,
            student=self.student2,
            is_absent=True,
        )
        StudentScore.objects.create(
            school=self.school,
            assessment=self.exam_assessment,
            student=self.student2,
            is_exempt=True,
        )

        is_eligible, errors, students_results = validate_results_submission_eligibility(
            self.school, self.class_subject, self.session, self.term, self.scheme
        )
        self.assertTrue(is_eligible, f"Expected eligible but got: {errors}")
        self.assertEqual(len(students_results), 2)

    # -------------------------------------------------------------------------
    # 3. Complete Submission -> Owner Approval -> Publication Lifecycle
    # -------------------------------------------------------------------------

    def test_complete_submission_approval_and_publication_workflow(self):
        """
        Tests the full sequential workflow:
        Draft -> Submit (Teacher) -> Lock -> Approve (Owner) -> Publish (Owner) -> Student visibility.
        """
        self._enter_full_scores()

        # Step A: Teacher submits results
        self.client.force_login(self.teacher)
        url = reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject.id})
        res_submit = self.client.post(
            f"{url}?session={self.session.id}&term={self.term.id}",
            {'action': 'submit_results'}
        )
        self.assertEqual(res_submit.status_code, 302)

        submission = SubjectResultSubmission.objects.get(
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
        )
        self.assertEqual(submission.status, ResultStatus.SUBMITTED)
        self.assertEqual(submission.submitted_by, self.teacher)
        self.assertTrue(submission.is_locked)
        self.assertEqual(submission.total_students, 2)
        self.assertEqual(submission.average_score, Decimal('70.00'))

        # Verify audit log recorded
        audit = ResultAuditLog.objects.filter(submission=submission, action='SUBMIT').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.actor, self.teacher)
        self.assertEqual(audit.from_status, ResultStatus.DRAFT)
        self.assertEqual(audit.to_status, ResultStatus.SUBMITTED)

        # Step B: Scores are locked from teacher editing
        score_ada = StudentScore.objects.filter(assessment=self.ca_assessment, student=self.student1).first()
        score_ada.raw_mark = Decimal('29.00')
        with self.assertRaises(ValidationError):
            score_ada.clean()

        with self.assertRaises(ValidationError):
            score_ada.delete()

        # Step C: Teacher cannot approve or publish (strictly Owner role)
        res_illegal_approve = self.client.post(
            f"{url}?session={self.session.id}&term={self.term.id}",
            {'action': 'approve_results'}
        )
        self.assertEqual(res_illegal_approve.status_code, 403)

        res_illegal_publish = self.client.post(
            f"{url}?session={self.session.id}&term={self.term.id}",
            {'action': 'publish_results'}
        )
        self.assertEqual(res_illegal_publish.status_code, 403)

        # Step D: Student CANNOT see submitted/approved results before publication
        self.client.force_login(self.student_user1)
        res_student_before = self.client.get(reverse('grading:student_results'))
        self.assertEqual(res_student_before.status_code, 200)
        self.assertEqual(len(res_student_before.context['published_results']), 0)

        # Step E: School Owner approves results
        self.client.force_login(self.owner)
        res_approve = self.client.post(
            f"{url}?session={self.session.id}&term={self.term.id}",
            {'action': 'approve_results'}
        )
        self.assertEqual(res_approve.status_code, 302)

        submission.refresh_from_db()
        self.assertEqual(submission.status, ResultStatus.APPROVED)
        self.assertEqual(submission.reviewed_by, self.owner)
        self.assertTrue(submission.can_be_published)

        # Step F: School Owner publishes results
        res_publish = self.client.post(
            f"{url}?session={self.session.id}&term={self.term.id}",
            {'action': 'publish_results'}
        )
        self.assertEqual(res_publish.status_code, 302)

        submission.refresh_from_db()
        self.assertEqual(submission.status, ResultStatus.PUBLISHED)
        self.assertEqual(submission.published_by, self.owner)

        # Verify finalized records exist and are marked published
        finalized_ada = FinalizedSubjectResult.objects.get(
            student=self.student1,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
        )
        self.assertEqual(finalized_ada.status, ResultStatus.PUBLISHED)
        self.assertEqual(finalized_ada.final_score, Decimal('85.00'))
        self.assertEqual(finalized_ada.grade_letter, 'A')

        # Step G: Student Ada now sees official published grade
        self.client.force_login(self.student_user1)
        res_student_after = self.client.get(reverse('grading:student_results'))
        self.assertEqual(res_student_after.status_code, 200)
        self.assertEqual(len(res_student_after.context['published_results']), 1)
        self.assertEqual(res_student_after.context['published_results'][0].final_score, Decimal('85.00'))

    # -------------------------------------------------------------------------
    # 4. Rejection and Resubmission Workflow
    # -------------------------------------------------------------------------

    def test_owner_rejection_with_feedback_unlocks_scores_for_teacher(self):
        """School Owner rejection requires a reason, unlocks scores, and enables resubmission."""
        self._enter_full_scores()

        # Submit
        submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)

        # Owner rejects without reason -> raises ValidationError
        with self.assertRaises(ValidationError):
            reject_subject_results(self.school, self.class_subject, self.session, self.term, self.owner, reason="")

        # Owner rejects with reason
        feedback = "Please review Bob's CA score; mark entered does not match register."
        sub = reject_subject_results(self.school, self.class_subject, self.session, self.term, self.owner, reason=feedback)

        self.assertEqual(sub.status, ResultStatus.REJECTED)
        self.assertEqual(sub.rejection_reason, feedback)
        self.assertFalse(sub.is_locked)
        self.assertTrue(sub.can_be_submitted)

        # Audit log verification
        audit = ResultAuditLog.objects.filter(submission=sub, action='REJECT').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.actor, self.owner)
        self.assertEqual(audit.reason, feedback)

        # Teacher adjusts Bob's score (unlocked)
        score_bob = StudentScore.objects.get(assessment=self.ca_assessment, student=self.student2)
        score_bob.raw_mark = Decimal('20.00')  # Corrected from 15 to 20
        score_bob.full_clean()
        score_bob.save()

        # Teacher resubmits
        sub_resubmit = submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)
        self.assertEqual(sub_resubmit.status, ResultStatus.SUBMITTED)
        self.assertTrue(sub_resubmit.is_locked)

        # Audit log for resubmit
        audit_resubmit = ResultAuditLog.objects.filter(submission=sub, action='RESUBMIT').first()
        self.assertIsNotNone(audit_resubmit)

    # -------------------------------------------------------------------------
    # 5. Reopening Published Results (Administrative Governance)
    # -------------------------------------------------------------------------

    def test_owner_can_reopen_published_results_for_correction(self):
        """Published results can be reopened by owner with mandatory reason, hiding them from students."""
        self._enter_full_scores()
        submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)
        approve_subject_results(self.school, self.class_subject, self.session, self.term, self.owner)
        publish_subject_results(self.school, self.class_subject, self.session, self.term, self.owner)

        # Reopen
        reason = "Committee authorized remarking of question 4"
        sub = reopen_subject_results_for_correction(
            self.school, self.class_subject, self.session, self.term, self.owner, reason=reason
        )
        self.assertEqual(sub.status, ResultStatus.REJECTED)
        self.assertFalse(sub.is_locked)

        # Student cannot see reopened results
        self.client.force_login(self.student_user1)
        res_student = self.client.get(reverse('grading:student_results'))
        self.assertEqual(len(res_student.context['published_results']), 0)

    # -------------------------------------------------------------------------
    # 6. Student Privacy and Multi-Tenant Isolation
    # -------------------------------------------------------------------------

    def test_student_cannot_view_other_students_or_other_schools_results(self):
        """Strict isolation ensures students only ever see their own records."""
        self._enter_full_scores()
        submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)
        approve_subject_results(self.school, self.class_subject, self.session, self.term, self.owner)
        publish_subject_results(self.school, self.class_subject, self.session, self.term, self.owner)

        # Ada logs in
        self.client.force_login(self.student_user1)
        res = self.client.get(reverse('grading:student_results'))
        results = res.context['published_results']
        for r in results:
            self.assertEqual(r.student, self.student1)
            self.assertNotEqual(r.student, self.student2)

        # Student from School B logs in -> gets 0 results from School A
        self.client.force_login(self.student_user_other_school)
        res_other = self.client.get(reverse('grading:student_results'))
        self.assertEqual(len(res_other.context['published_results']), 0)

    # -------------------------------------------------------------------------
    # 7. Submissions Dashboard and Bulk Actions
    # -------------------------------------------------------------------------

    def test_submissions_list_view_and_bulk_owner_actions(self):
        """Owner can view submissions list and perform bulk approval and publication."""
        self._enter_full_scores()
        submit_subject_results(self.school, self.class_subject, self.session, self.term, self.teacher)

        submission = SubjectResultSubmission.objects.get(
            class_subject=self.class_subject, session=self.session, term=self.term
        )

        self.client.force_login(self.owner)
        list_url = reverse('grading:submissions')
        res_list = self.client.get(f"{list_url}?session={self.session.id}&term={self.term.id}")
        self.assertEqual(res_list.status_code, 200)
        self.assertEqual(res_list.context['metric_pending'], 1)

        # Bulk approve via POST
        res_bulk_approve = self.client.post(
            f"{list_url}?session={self.session.id}&term={self.term.id}",
            {
                'bulk_action': 'bulk_approve',
                'selected_submissions': [submission.id],
            }
        )
        self.assertEqual(res_bulk_approve.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, ResultStatus.APPROVED)

        # Bulk publish via POST
        res_bulk_publish = self.client.post(
            f"{list_url}?session={self.session.id}&term={self.term.id}",
            {
                'bulk_action': 'bulk_publish',
                'selected_submissions': [submission.id],
            }
        )
        self.assertEqual(res_bulk_publish.status_code, 302)
        submission.refresh_from_db()
        self.assertEqual(submission.status, ResultStatus.PUBLISHED)

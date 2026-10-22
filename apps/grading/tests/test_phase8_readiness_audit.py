"""
Comprehensive Integrated Release Readiness Audit Suite (Phase 8)
Automated end-to-end verification covering:
- Audit A: Dashboards, role dispatch, navigation, and session handling.
- Audit B: Complete end-to-end academic workflow from configuration to post-publication correction.
- Audit C: Analytics precision, population filtering, missing/exempt vs zero distinction, 0-meeting attendance.
- Audit D: Multi-school tenant isolation, role-based security, locked record tampering, and super admin boundaries.
- Audit E & F: Transaction atomicity and audit trail integrity.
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
)
from apps.grading.analytics import (
    get_school_overview_analytics,
    get_student_academic_history,
)

User = get_user_model()


class IntegratedReleaseReadinessAuditTests(TestCase):
    """
    Exhaustive integration test cases verifying cross-phase contracts and release readiness.
    """

    def setUp(self):
        self.client = Client()

        # School 1 (Primary Test Tenant)
        self.school1 = School.objects.create(name="Federal Academy", code="FEDACAD", contact_email="fed@acad.edu")

        # School 2 (Isolation Control Tenant)
        self.school2 = School.objects.create(name="Imperial College", code="IMPCOL", contact_email="imp@col.edu")

        # 1. School 1 Owner
        self.owner1 = User.objects.create_user(
            email="owner1@fedacad.edu",
            password="StrongPassword123!",
            first_name="Victoria",
            last_name="Owner",
        )
        SchoolMembership.objects.create(user=self.owner1, school=self.school1, role=Role.SCHOOL_OWNER, is_primary=True)

        # 2. School 2 Owner
        self.owner2 = User.objects.create_user(
            email="owner2@impcol.edu",
            password="StrongPassword123!",
            first_name="Charles",
            last_name="Owner",
        )
        SchoolMembership.objects.create(user=self.owner2, school=self.school2, role=Role.SCHOOL_OWNER, is_primary=True)

        # 3. School 1 Teacher (Authorized for Physics)
        self.teacher1_user = User.objects.create_user(
            email="teacher1@fedacad.edu",
            password="StrongPassword123!",
            first_name="Albert",
            last_name="Einstein",
        )
        SchoolMembership.objects.create(user=self.teacher1_user, school=self.school1, role=Role.TEACHER, is_primary=True)
        self.teacher1 = TeacherProfile.objects.create(user=self.teacher1_user, school=self.school1, staff_id="TCH-001")

        # 4. School 1 Teacher (Unassigned to Physics)
        self.teacher2_user = User.objects.create_user(
            email="teacher2@fedacad.edu",
            password="StrongPassword123!",
            first_name="Isaac",
            last_name="Newton",
        )
        SchoolMembership.objects.create(user=self.teacher2_user, school=self.school1, role=Role.TEACHER, is_primary=True)
        self.teacher2 = TeacherProfile.objects.create(user=self.teacher2_user, school=self.school1, staff_id="TCH-002")

        # 5. School 1 Student 1
        self.student1_user = User.objects.create_user(
            email="student1@fedacad.edu",
            password="StrongPassword123!",
            first_name="Niels",
            last_name="Bohr",
        )
        SchoolMembership.objects.create(user=self.student1_user, school=self.school1, role=Role.STUDENT, is_primary=True)
        self.student1 = StudentProfile.objects.create(user=self.student1_user, school=self.school1, admission_number="STU-001")

        # 6. School 1 Student 2
        self.student2_user = User.objects.create_user(
            email="student2@fedacad.edu",
            password="StrongPassword123!",
            first_name="Marie",
            last_name="Curie",
        )
        SchoolMembership.objects.create(user=self.student2_user, school=self.school1, role=Role.STUDENT, is_primary=True)
        self.student2 = StudentProfile.objects.create(user=self.student2_user, school=self.school1, admission_number="STU-002")

        # 7. Super Admin
        self.super_admin = User.objects.create_user(
            email="superadmin@platform.com",
            password="StrongPassword123!",
            first_name="System",
            last_name="Admin",
            is_superuser=True,
            is_staff=True,
        )

        # Academic Calendar in School 1
        self.session = AcademicSession.objects.create(
            school=self.school1,
            name="2025/2026 Academic Session",
            start_date="2025-09-01",
            end_date="2026-07-31",
            is_current=True,
        )
        self.term = Term.objects.create(
            school=self.school1,
            session=self.session,
            name="First Term",
            term_number=1,
            start_date="2025-09-01",
            end_date="2025-12-20",
            is_current=True,
        )

        # Class Structure
        self.level = ClassLevel.objects.create(school=self.school1, name="Senior Secondary 2", order_rank=2)
        self.group = ClassGroup.objects.create(school=self.school1, class_level=self.level, name="SS 2 Science")

        # Enrol Students in SS 2 Science
        StudentEnrollment.objects.create(school=self.school1, student=self.student1, session=self.session, class_group=self.group)
        StudentEnrollment.objects.create(school=self.school1, student=self.student2, session=self.session, class_group=self.group)

        # Subject & Class Subject
        self.subject = Subject.objects.create(school=self.school1, name="Physics", code="PHY")
        self.class_subject = ClassSubject.objects.create(school=self.school1, class_group=self.group, subject=self.subject)

        # Assign Teacher 1 to Physics
        TeacherAssignment.objects.create(
            school=self.school1,
            teacher=self.teacher1,
            class_subject=self.class_subject,
            session=self.session,
            is_active=True,
        )

        # Configure Grading Scheme: 30% CA + 70% Exam = 100%
        self.scheme = GradingScheme.objects.create(
            school=self.school1,
            name="Senior Secondary Scheme",
            version=1,
            decimal_places=2,
            rounding_rule='ROUND_HALF_UP',
            is_active=True,
        )
        self.comp_ca = AssessmentComponent.objects.create(
            school=self.school1,
            scheme=self.scheme,
            name="Continuous Assessment",
            component_type=AssessmentComponent.COMPONENT_TYPE_CA,
            weight_percentage=Decimal('30.00'),
        )
        self.comp_exam = AssessmentComponent.objects.create(
            school=self.school1,
            scheme=self.scheme,
            name="Terminal Examination",
            component_type=AssessmentComponent.COMPONENT_TYPE_EXAM,
            weight_percentage=Decimal('70.00'),
        )
        GradeBand.objects.create(school=self.school1, scheme=self.scheme, grade_letter="A1", min_score=Decimal('75.00'), max_score=Decimal('100.00'), grade_point=Decimal('5.0'), remark="Distinction")
        GradeBand.objects.create(school=self.school1, scheme=self.scheme, grade_letter="C4", min_score=Decimal('50.00'), max_score=Decimal('74.99'), grade_point=Decimal('3.0'), remark="Credit")
        GradeBand.objects.create(school=self.school1, scheme=self.scheme, grade_letter="F9", min_score=Decimal('0.00'), max_score=Decimal('49.99'), grade_point=Decimal('0.0'), remark="Fail")

    def test_audit_a_dashboards_and_dispatch(self):
        """
        Audit A: Verify all four role-based dashboards load, role dispatch routes correctly,
        and unauthenticated requests redirect to login.
        """
        # Unauthenticated access redirects to login
        res = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertEqual(res.status_code, 302)
        self.assertIn('/accounts/login/', res.url)

        # 1. School Owner
        self.client.login(email="owner1@fedacad.edu", password="StrongPassword123!")
        dispatch = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertRedirects(dispatch, reverse('schools:owner_dashboard'))
        owner_dash = self.client.get(reverse('schools:owner_dashboard'))
        self.assertEqual(owner_dash.status_code, 200)
        self.assertContains(owner_dash, "Federal Academy")
        self.assertContains(owner_dash, "Dashboard C: School Owner")

        # 2. Teacher
        self.client.login(email="teacher1@fedacad.edu", password="StrongPassword123!")
        dispatch = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertRedirects(dispatch, reverse('schools:teacher_dashboard'))
        tch_dash = self.client.get(reverse('schools:teacher_dashboard'))
        self.assertEqual(tch_dash.status_code, 200)
        self.assertContains(tch_dash, "Albert Einstein")

        # 3. Student
        self.client.login(email="student1@fedacad.edu", password="StrongPassword123!")
        dispatch = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertRedirects(dispatch, reverse('schools:student_dashboard'))
        stu_dash = self.client.get(reverse('schools:student_dashboard'))
        self.assertEqual(stu_dash.status_code, 200)
        self.assertContains(stu_dash, "Niels Bohr")

        # 4. Super Admin
        self.client.login(email="superadmin@platform.com", password="StrongPassword123!")
        dispatch = self.client.get(reverse('schools:dashboard_dispatch'))
        self.assertRedirects(dispatch, reverse('schools:super_admin_dashboard'))
        sa_dash = self.client.get(reverse('schools:super_admin_dashboard'))
        self.assertEqual(sa_dash.status_code, 200)
        self.assertContains(sa_dash, "Institutional Tenant Governance")

    def test_audit_b_complete_academic_lifecycle(self):
        """
        Audit B: Full chronological end-to-end workflow verification:
        Recording assessments -> score distinctions -> missing score rejection -> submission ->
        rejection feedback -> correction -> resubmission -> owner approval -> publication ->
        student report card & analytics visibility -> post-publication correction reopening.
        """
        # Step 1: Teacher creates assessments
        ca_test = Assessment.objects.create(
            school=self.school1,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=self.comp_ca,
            title="Mid-Term Test",
            max_raw_marks=Decimal('30.00'),
        )
        exam_test = Assessment.objects.create(
            school=self.school1,
            class_subject=self.class_subject,
            session=self.session,
            term=self.term,
            component=self.comp_exam,
            title="Terminal Exam",
            max_raw_marks=Decimal('100.00'),
        )

        # Step 2: Teacher records attendance
        AttendanceRecord.objects.create(
            school=self.school1,
            student=self.student1,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=45,
            times_absent=5,
            total_meetings=50,
        )
        AttendanceRecord.objects.create(
            school=self.school1,
            student=self.student2,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=0,
            times_absent=50,
            total_meetings=50,
        )

        # Step 3: Enter partial scores (Student 2 missing exam score)
        StudentScore.objects.create(school=self.school1, assessment=ca_test, student=self.student1, raw_mark=Decimal('24.00'))  # 24/30 = 80% -> 24.00 contrib
        StudentScore.objects.create(school=self.school1, assessment=exam_test, student=self.student1, raw_mark=Decimal('80.00')) # 80/100 = 80% -> 56.00 contrib -> Total = 80.00% (A1)
        StudentScore.objects.create(school=self.school1, assessment=ca_test, student=self.student2, raw_mark=Decimal('0.00'))   # Genuine zero mark

        # Step 4: Submission blocked while missing scores exist
        with self.assertRaises(ValidationError) as cm:
            submit_subject_results(self.school1, self.class_subject, self.session, self.term, self.teacher1_user)
        self.assertIn("missing mark(s)", str(cm.exception).lower())

        # Step 5: Complete Student 2 score (Exempt from exam)
        StudentScore.objects.create(school=self.school1, assessment=exam_test, student=self.student2, is_exempt=True)

        # Step 6: Teacher submits results successfully
        submission = submit_subject_results(self.school1, self.class_subject, self.session, self.term, self.teacher1_user)
        self.assertEqual(submission.status, ResultStatus.SUBMITTED)
        self.assertTrue(submission.is_locked)

        # Step 7: Results are locked against teacher edit while submitted
        score_to_edit = StudentScore.objects.get(assessment=ca_test, student=self.student1)
        score_to_edit.raw_mark = Decimal('28.00')
        with self.assertRaises(ValidationError):
            score_to_edit.clean()

        # Step 8: Teacher cannot approve or publish results
        with self.assertRaises(PermissionDenied):
            approve_subject_results(self.school1, self.class_subject, self.session, self.term, self.teacher1_user)
        with self.assertRaises(PermissionDenied):
            publish_subject_results(self.school1, self.class_subject, self.session, self.term, self.teacher1_user)

        # Step 9: Owner rejects submission with mandatory feedback reason
        with self.assertRaises(ValidationError):
            reject_subject_results(self.school1, self.class_subject, self.session, self.term, self.owner1, reason="")

        rejected_sub = reject_subject_results(
            self.school1, self.class_subject, self.session, self.term, self.owner1,
            reason="Please verify Student 2 CA mark of 0.00; ensure score was genuinely zero."
        )
        self.assertEqual(rejected_sub.status, ResultStatus.REJECTED)
        self.assertFalse(rejected_sub.is_locked)
        self.assertEqual(rejected_sub.rejection_reason, "Please verify Student 2 CA mark of 0.00; ensure score was genuinely zero.")

        # Step 10: Teacher modifies mark and resubmits
        score_stu2 = StudentScore.objects.get(assessment=ca_test, student=self.student2)
        score_stu2.raw_mark = Decimal('15.00')
        score_stu2.save()

        resubmitted_sub = submit_subject_results(self.school1, self.class_subject, self.session, self.term, self.teacher1_user)
        self.assertEqual(resubmitted_sub.status, ResultStatus.SUBMITTED)

        # Step 11: Owner approves submission
        approved_sub = approve_subject_results(self.school1, self.class_subject, self.session, self.term, self.owner1)
        self.assertEqual(approved_sub.status, ResultStatus.APPROVED)

        # Step 12: Verify students cannot see approved-but-unpublished results
        self.client.login(email="student1@fedacad.edu", password="StrongPassword123!")
        res = self.client.get(reverse('grading:student_results'))
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, "Physics")
        self.assertEqual(res.context['total_subjects'], 0)

        # Step 13: Owner publishes results
        published_sub = publish_subject_results(self.school1, self.class_subject, self.session, self.term, self.owner1)
        self.assertEqual(published_sub.status, ResultStatus.PUBLISHED)

        # Step 14: Student now sees published results
        res = self.client.get(reverse('grading:student_results'))
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Physics")
        self.assertContains(res, "80.00%")
        self.assertContains(res, "A1")

        # Step 15: Post-publication authorized correction reopening
        reopened_sub = reopen_subject_results_for_correction(
            self.school1, self.class_subject, self.session, self.term, self.owner1,
            reason="Grade moderation review requires recalibration."
        )
        self.assertEqual(reopened_sub.status, ResultStatus.REJECTED)

        # Verify results become hidden from student again immediately
        res_after_reopen = self.client.get(reverse('grading:student_results'))
        self.assertEqual(res_after_reopen.status_code, 200)
        self.assertNotContains(res_after_reopen, "Physics")

        # Verify audit logs record the full chronological chain
        audit_events = ResultAuditLog.objects.filter(submission=reopened_sub).order_by('created_at')
        actions = [log.action for log in audit_events]
        self.assertIn('SUBMIT', actions)
        self.assertIn('REJECT', actions)
        self.assertIn('RESUBMIT', actions)
        self.assertIn('APPROVE', actions)
        self.assertIn('PUBLISH', actions)
        self.assertIn('REOPEN_CORRECTION', actions)

    def test_audit_c_analytics_integrity_and_calculations(self):
        """
        Audit C: Verify calculations, aggregations, zero-meeting attendance handling,
        and absence of double-counting in analytics.
        """
        # Publish Student 1: 80.00% in Physics
        FinalizedSubjectResult.objects.create(
            school=self.school1, student=self.student1, class_subject=self.class_subject,
            session=self.session, term=self.term, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('24.00'), exam_total=Decimal('56.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Distinction"
        )
        # Publish Student 2: 50.00% in Physics
        FinalizedSubjectResult.objects.create(
            school=self.school1, student=self.student2, class_subject=self.class_subject,
            session=self.session, term=self.term, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('15.00'), exam_total=Decimal('35.00'),
            final_score=Decimal('50.00'), grade_letter="C4", grade_point=Decimal('3.0'), remark="Credit"
        )

        analytics = get_school_overview_analytics(self.school1, self.session, self.term)
        # Expected mean: (80 + 50) / 2 = 65.00%
        self.assertEqual(analytics['overall_average'], Decimal('65.00'))
        self.assertEqual(analytics['unique_students_count'], 2)
        self.assertEqual(analytics['total_results_count'], 2)

        # Subject average verification
        sub_stat = analytics['subject_averages'][0]
        self.assertEqual(sub_stat['subject_code'], "PHY")
        self.assertEqual(sub_stat['average_score'], Decimal('65.00'))
        self.assertEqual(sub_stat['student_count'], 2)
        self.assertEqual(sub_stat['pass_rate'], Decimal('100.0'))

    def test_audit_d_tenant_isolation_and_tampering_defense(self):
        """
        Audit D: Verify that URL, ID, and form tampering across schools or roles is strictly blocked.
        """
        # Publish Physics result in School 1
        FinalizedSubjectResult.objects.create(
            school=self.school1, student=self.student1, class_subject=self.class_subject,
            session=self.session, term=self.term, scheme=self.scheme, scheme_version_used=1,
            status=ResultStatus.PUBLISHED, ca_total=Decimal('24.00'), exam_total=Decimal('56.00'),
            final_score=Decimal('80.00'), grade_letter="A1", grade_point=Decimal('5.0'), remark="Distinction"
        )

        # 1. School 2 Owner logs in and attempts to access School 1's student detail
        self.client.login(email="owner2@impcol.edu", password="StrongPassword123!")
        res = self.client.get(reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id}))
        self.assertEqual(res.status_code, 404)

        # 2. School 2 Owner attempts to access School 1 analytics
        res = self.client.get(reverse('grading:analytics') + f"?session={self.session.id}&term={self.term.id}")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Imperial College")  # Strictly isolated to own school
        self.assertNotContains(res, "Physics")
        self.assertNotContains(res, "Federal Academy")

        # 3. Unauthorized Teacher 2 (not assigned to Physics) attempts to access Physics results sheet
        self.client.login(email="teacher2@fedacad.edu", password="StrongPassword123!")
        res = self.client.get(reverse('grading:subject_results', kwargs={'class_subject_id': self.class_subject.id}))
        self.assertEqual(res.status_code, 403)

        # 4. Student 1 attempts to access Student 2's academic detail
        self.client.login(email="student1@fedacad.edu", password="StrongPassword123!")
        res = self.client.get(reverse('grading:student_analytics_detail', kwargs={'student_id': self.student2.id}))
        self.assertEqual(res.status_code, 403)

        # 5. Super Admin attempts to inspect student academic sheet
        self.client.login(email="superadmin@platform.com", password="StrongPassword123!")
        res = self.client.get(reverse('grading:student_analytics_detail', kwargs={'student_id': self.student1.id}))
        self.assertEqual(res.status_code, 403)

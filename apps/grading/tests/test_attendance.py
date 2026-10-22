"""
Comprehensive Unit and Integration Tests for Phase 5: Student Attendance
- Numerical attendance percentage and contribution services
- AttendanceRecord model validations and impossible count rejections
- Teacher authorization and class scoping
- Cross-tenant isolation
- Historical immutability when term results are finalized
- Attendance disabling/restoring weight redistribution preserving attendance logs
- Bulk register save and single student logging views
"""

from decimal import Decimal
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError, PermissionDenied

from apps.schools.models import School, SchoolMembership, Role, TeacherProfile, StudentProfile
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
)
from apps.grading.services import (
    CalculationError,
    calculate_attendance_percentage,
    calculate_attendance_contribution,
    calculate_student_term_scores,
    ROUNDING_HALF_UP,
)
from apps.grading.forms import AttendanceRecordForm

User = get_user_model()


class AttendanceServicesTests(TestCase):
    """Numerical precision and validation unit tests for attendance calculation services."""

    def test_calculate_attendance_percentage_standard(self):
        # 45 out of 50 meetings = 90.00%
        pct = calculate_attendance_percentage(45, 50)
        self.assertEqual(pct, Decimal('90.00'))

        # Full attendance 60 out of 60 = 100.00%
        pct = calculate_attendance_percentage(60, 60)
        self.assertEqual(pct, Decimal('100.00'))

        # Zero present 0 out of 50 = 0.00%
        pct = calculate_attendance_percentage(0, 50)
        self.assertEqual(pct, Decimal('0.00'))

    def test_calculate_attendance_percentage_zero_total_policy(self):
        # Policy: When total meetings is zero, returns None (N/A)
        pct = calculate_attendance_percentage(0, 0)
        self.assertIsNone(pct)

    def test_calculate_attendance_percentage_negative_rejected(self):
        with self.assertRaises(CalculationError):
            calculate_attendance_percentage(-1, 50)

        with self.assertRaises(CalculationError):
            calculate_attendance_percentage(10, -5)

    def test_calculate_attendance_percentage_impossible_present_rejected(self):
        with self.assertRaises(CalculationError):
            calculate_attendance_percentage(55, 50)

    def test_calculate_attendance_contribution(self):
        # 90% attendance with a 10% scheme weight = 9.00 contribution
        contrib = calculate_attendance_contribution(45, 50, Decimal('10.00'))
        self.assertEqual(contrib, Decimal('9.00'))

        # Zero meetings = 0.00 contribution
        contrib_zero = calculate_attendance_contribution(0, 0, Decimal('10.00'))
        self.assertEqual(contrib_zero, Decimal('0.00'))

        # 85.5% attendance with a 5% scheme weight: 85.5 * 5 / 100 = 4.275 -> 4.28 (half up)
        contrib_round = calculate_attendance_contribution(171, 200, Decimal('5.00'))
        self.assertEqual(contrib_round, Decimal('4.28'))


class AttendanceModelAndValidationTests(TestCase):
    """Tests for AttendanceRecord validation, isolation, and lifecycle."""

    def setUp(self):
        self.school = School.objects.create(name="St. Jude Academy", code="SJA-ATT", contact_email="sja@test.com")
        self.school_b = School.objects.create(name="Beacon College", code="BCN-ATT", contact_email="bcn@test.com")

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

        self.level = ClassLevel.objects.create(school=self.school, name="Grade 10", order_rank=10)
        self.group = ClassGroup.objects.create(school=self.school, class_level=self.level, name="A")

        # Student user and profile
        self.student_user = User.objects.create_user(
            email="attendee@sja.edu", password="password123", first_name="Kemi", last_name="Adebayo"
        )
        SchoolMembership.objects.create(user=self.student_user, school=self.school, role=Role.STUDENT, is_active=True)
        self.student_prof = StudentProfile.objects.create(
            user=self.student_user, school=self.school, admission_number="SJA-2025-001"
        )

        # Active enrollment
        StudentEnrollment.objects.create(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            is_active=True,
        )

    def test_valid_attendance_record(self):
        rec = AttendanceRecord(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=48,
            times_absent=2,
            total_meetings=50,
            notes="Regular student",
        )
        rec.full_clean()
        rec.save()

        self.assertEqual(rec.percentage, Decimal('96.00'))
        self.assertEqual(rec.percentage_display, '96.00%')
        self.assertFalse(rec.is_locked)

    def test_zero_meetings_policy_display(self):
        rec = AttendanceRecord.objects.create(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=0,
            times_absent=0,
            total_meetings=0,
        )
        self.assertIsNone(rec.percentage)
        self.assertIn("N/A", rec.percentage_display)

    def test_reject_negative_counts(self):
        rec = AttendanceRecord(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=-5,
            times_absent=0,
            total_meetings=50,
        )
        with self.assertRaises(ValidationError):
            rec.full_clean()

    def test_reject_impossible_total_less_than_present_plus_absent(self):
        rec = AttendanceRecord(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=40,
            times_absent=20,
            total_meetings=50,  # 40 + 20 = 60 > 50
        )
        with self.assertRaises(ValidationError):
            rec.full_clean()

    def test_reject_student_not_enrolled_in_class(self):
        other_level = ClassLevel.objects.create(school=self.school, name="Grade 11", order_rank=11)
        other_group = ClassGroup.objects.create(school=self.school, class_level=other_level, name="B")

        rec = AttendanceRecord(
            school=self.school,
            student=self.student_prof,
            class_group=other_group,
            session=self.session,
            term=self.term,
            times_present=30,
            times_absent=0,
            total_meetings=30,
        )
        with self.assertRaises(ValidationError):
            rec.full_clean()

    def test_cross_school_isolation_rejected(self):
        # Attempting to assign school B student to school A attendance record
        user_b = User.objects.create_user(email="intruder@bcn.edu", password="password123")
        prof_b = StudentProfile.objects.create(user=user_b, school=self.school_b, admission_number="BCN-001")

        rec = AttendanceRecord(
            school=self.school,
            student=prof_b,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=20,
            times_absent=0,
            total_meetings=20,
        )
        with self.assertRaises(ValidationError):
            rec.full_clean()

    def test_finalized_results_lock_attendance_record(self):
        # Create an attendance record
        rec = AttendanceRecord.objects.create(
            school=self.school,
            student=self.student_prof,
            class_group=self.group,
            session=self.session,
            term=self.term,
            times_present=40,
            times_absent=5,
            total_meetings=45,
        )

        # Create a Subject and FinalizedSubjectResult for this student, session, and term
        sub = Subject.objects.create(school=self.school, name="Mathematics", code="MTH10")
        cs = ClassSubject.objects.create(school=self.school, class_group=self.group, subject=sub)
        scheme = GradingScheme.objects.create(school=self.school, name="Standard Scheme", version=1)

        FinalizedSubjectResult.objects.create(
            school=self.school,
            student=self.student_prof,
            class_subject=cs,
            session=self.session,
            term=self.term,
            scheme=scheme,
            scheme_version_used=1,
            ca_total=Decimal('25.00'),
            exam_total=Decimal('60.00'),
            attendance_total=Decimal('8.89'),
            final_score=Decimal('93.89'),
            grade_letter='A1',
            grade_point=Decimal('5.0'),
            remark='Excellent',
            breakdown_snapshot=[],
        )

        self.assertTrue(rec.is_locked)

        # Modifying the attendance record must now be blocked
        rec.times_present = 45
        with self.assertRaises(ValidationError):
            rec.clean()

        # Deleting the attendance record must now be blocked
        with self.assertRaises(ValidationError):
            rec.delete()


class AttendanceGradingIntegrationTests(TestCase):
    """Tests verifying attendance weight contribution, disable/restore, and retention."""

    def setUp(self):
        self.school = School.objects.create(name="Apex International", code="APX-ATT", contact_email="apex@test.com")
        self.session = AcademicSession.objects.create(
            school=self.school, name="2025/2026", start_date="2025-09-01", end_date="2026-07-20", is_current=True
        )
        self.term = Term.objects.create(
            school=self.school, session=self.session, name="First Term", term_number=1,
            start_date="2025-09-01", end_date="2025-12-15", is_current=True
        )

        self.level = ClassLevel.objects.create(school=self.school, name="Grade 9", order_rank=9)
        self.group = ClassGroup.objects.create(school=self.school, class_level=self.level, name="A")
        self.subject = Subject.objects.create(school=self.school, name="Physics", code="PHY9")
        self.class_subject = ClassSubject.objects.create(school=self.school, class_group=self.group, subject=self.subject)

        # Enrolled student
        user = User.objects.create_user(email="phy_student@apx.edu", password="password123", first_name="Tunde", last_name="Lawal")
        SchoolMembership.objects.create(user=user, school=self.school, role=Role.STUDENT, is_active=True)
        self.student = StudentProfile.objects.create(user=user, school=self.school, admission_number="APX-001")
        StudentEnrollment.objects.create(
            school=self.school, student=self.student, class_group=self.group, session=self.session, is_active=True
        )

        # Grading Scheme: CA 20%, Exam 70%, Attendance 10% (Sum = 100%)
        self.scheme = GradingScheme.objects.create(
            school=self.school,
            name="Apex Scheme with Attendance",
            version=1,
            is_active=True,
            attendance_enabled=True,
            decimal_places=2,
        )
        self.comp_ca = AssessmentComponent.objects.create(
            school=self.school, scheme=self.scheme, name="Continuous Assessment", component_type='CA',
            weight_percentage=Decimal('20.00'), is_active=True
        )
        self.comp_exam = AssessmentComponent.objects.create(
            school=self.school, scheme=self.scheme, name="Terminal Exam", component_type='EXAM',
            weight_percentage=Decimal('70.00'), is_active=True
        )
        self.comp_att = AssessmentComponent.objects.create(
            school=self.school, scheme=self.scheme, name="Term Attendance", component_type='ATTENDANCE',
            weight_percentage=Decimal('10.00'), is_active=True
        )

        GradeBand.objects.create(school=self.school, scheme=self.scheme, grade_letter='A1', min_score=Decimal('75.00'), max_score=Decimal('100.00'))
        GradeBand.objects.create(school=self.school, scheme=self.scheme, grade_letter='F9', min_score=Decimal('0.00'), max_score=Decimal('74.99'))

    def test_attendance_contributes_to_student_score(self):
        # 50 out of 50 meetings = 100% attendance -> 10.00 marks contribution
        AttendanceRecord.objects.create(
            school=self.school, student=self.student, class_group=self.group,
            session=self.session, term=self.term, times_present=50, times_absent=0, total_meetings=50
        )

        assessments_data = [
            {'title': 'CA 1', 'component_type': 'CA', 'raw_mark': Decimal('20.00'), 'max_raw_marks': Decimal('20.00'), 'weight_percentage': Decimal('20.00')},
            {'title': 'Exam', 'component_type': 'EXAM', 'raw_mark': Decimal('70.00'), 'max_raw_marks': Decimal('70.00'), 'weight_percentage': Decimal('70.00')},
            {'title': 'Attendance', 'component_type': 'ATTENDANCE', 'raw_mark': Decimal('50'), 'max_raw_marks': Decimal('50'), 'weight_percentage': Decimal('10.00')},
        ]

        grade_bands = self.scheme.get_grade_bands_data()
        result = calculate_student_term_scores(assessments_data, grade_bands)

        self.assertEqual(result['ca_total'], Decimal('20.00'))
        self.assertEqual(result['exam_total'], Decimal('70.00'))
        self.assertEqual(result['attendance_total'], Decimal('10.00'))
        self.assertEqual(result['final_score'], Decimal('100.00'))
        self.assertEqual(result['grade_letter'], 'A1')
        self.assertTrue(result['is_complete'])

    def test_disabling_attendance_redistributes_weights_retaining_records(self):
        # Record attendance log first
        att_rec = AttendanceRecord.objects.create(
            school=self.school, student=self.student, class_group=self.group,
            session=self.session, term=self.term, times_present=45, times_absent=5, total_meetings=50
        )

        # Disable attendance on scheme
        self.scheme.disable_attendance()
        self.scheme.refresh_from_db()

        self.assertFalse(self.scheme.attendance_enabled)
        # Verify AttendanceRecord is still preserved in database
        self.assertTrue(AttendanceRecord.objects.filter(pk=att_rec.pk).exists())
        self.assertEqual(AttendanceRecord.objects.get(pk=att_rec.pk).times_present, 45)

        # Components redistributed: CA 20/(20+70)*100 = 22.22%, Exam = 77.78% (Sum = 100.00%)
        active_comps = self.scheme.get_active_components()
        self.assertEqual(sum(c.weight_percentage for c in active_comps), Decimal('100.00'))

        # Restore attendance
        self.scheme.restore_attendance()
        self.scheme.refresh_from_db()
        self.assertTrue(self.scheme.attendance_enabled)

        # Check weights restored
        self.assertEqual(self.scheme.components.get(component_type='CA').weight_percentage, Decimal('20.00'))
        self.assertEqual(self.scheme.components.get(component_type='EXAM').weight_percentage, Decimal('70.00'))
        self.assertEqual(self.scheme.components.get(component_type='ATTENDANCE').weight_percentage, Decimal('10.00'))


class AttendanceViewAndAuthorizationTests(TestCase):
    """Tests verifying role-based authorization and bulk/single recording in attendance views."""

    def setUp(self):
        self.school = School.objects.create(name="St. Andrews High", code="SAH-ATT", contact_email="sah@test.com")
        self.session = AcademicSession.objects.create(
            school=self.school, name="2025/2026", start_date="2025-09-01", end_date="2026-07-20", is_current=True
        )
        self.term = Term.objects.create(
            school=self.school, session=self.session, name="First Term", term_number=1,
            start_date="2025-09-01", end_date="2025-12-15", is_current=True
        )

        self.level = ClassLevel.objects.create(school=self.school, name="Grade 8", order_rank=8)
        self.group_assigned = ClassGroup.objects.create(school=self.school, class_level=self.level, name="A")
        self.group_unassigned = ClassGroup.objects.create(school=self.school, class_level=self.level, name="B")

        self.sub = Subject.objects.create(school=self.school, name="Chemistry", code="CHM8")
        self.cs_assigned = ClassSubject.objects.create(school=self.school, class_group=self.group_assigned, subject=self.sub)

        # School Owner
        self.owner_user = User.objects.create_user(email="owner@sah.edu", password="password123", first_name="School", last_name="Owner")
        SchoolMembership.objects.create(user=self.owner_user, school=self.school, role=Role.SCHOOL_OWNER, is_active=True, is_primary=True)

        # Teacher
        self.teacher_user = User.objects.create_user(email="teacher@sah.edu", password="password123", first_name="Jane", last_name="Teacher")
        SchoolMembership.objects.create(user=self.teacher_user, school=self.school, role=Role.TEACHER, is_active=True, is_primary=True)
        self.teacher_prof = TeacherProfile.objects.create(user=self.teacher_user, school=self.school, staff_id="SAH-T01")

        # Assign Teacher to cs_assigned (group_assigned)
        TeacherAssignment.objects.create(
            school=self.school, teacher=self.teacher_prof, class_subject=self.cs_assigned, session=self.session, is_active=True
        )

        # Students in group_assigned
        self.stu1_user = User.objects.create_user(email="stu1@sah.edu", password="password123", first_name="Amina", last_name="Ali")
        SchoolMembership.objects.create(user=self.stu1_user, school=self.school, role=Role.STUDENT, is_active=True)
        self.stu1 = StudentProfile.objects.create(user=self.stu1_user, school=self.school, admission_number="SAH-S01")
        StudentEnrollment.objects.create(
            school=self.school, student=self.stu1, class_group=self.group_assigned, session=self.session, is_active=True
        )

        self.stu2_user = User.objects.create_user(email="stu2@sah.edu", password="password123", first_name="Chidi", last_name="Okonkwo")
        SchoolMembership.objects.create(user=self.stu2_user, school=self.school, role=Role.STUDENT, is_active=True)
        self.stu2 = StudentProfile.objects.create(user=self.stu2_user, school=self.school, admission_number="SAH-S02")
        StudentEnrollment.objects.create(
            school=self.school, student=self.stu2, class_group=self.group_assigned, session=self.session, is_active=True
        )

        self.client = Client()

    def test_school_owner_can_view_all_classes(self):
        self.client.force_login(self.owner_user)
        url = reverse('grading:attendance')
        res = self.client.get(url, {'class_group': self.group_unassigned.id})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Student Attendance Register")

    def test_teacher_can_access_assigned_class(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading:attendance')
        res = self.client.get(url, {'class_group': self.group_assigned.id})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Amina Ali")

    def test_teacher_denied_access_to_unassigned_class(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading:attendance')
        res = self.client.get(url, {'class_group': self.group_unassigned.id})
        # Access to unassigned class raises PermissionDenied (403)
        self.assertEqual(res.status_code, 403)

    def test_teacher_bulk_save_attendance(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading:attendance')

        post_data = {
            'action': 'bulk_save',
            'session': self.session.id,
            'term': self.term.id,
            'class_group': self.group_assigned.id,
            f'present_{self.stu1.id}': '48',
            f'absent_{self.stu1.id}': '2',
            f'total_{self.stu1.id}': '50',
            f'notes_{self.stu1.id}': 'Excellent punctuality',
            f'present_{self.stu2.id}': '35',
            f'absent_{self.stu2.id}': '15',
            f'total_{self.stu2.id}': '50',
            f'notes_{self.stu2.id}': 'Sick leave recorded',
        }

        res = self.client.post(url, post_data)
        self.assertEqual(res.status_code, 302)

        # Verify records created in database
        rec1 = AttendanceRecord.objects.get(student=self.stu1, session=self.session, term=self.term)
        self.assertEqual(rec1.times_present, 48)
        self.assertEqual(rec1.times_absent, 2)
        self.assertEqual(rec1.total_meetings, 50)
        self.assertEqual(rec1.percentage, Decimal('96.00'))
        self.assertEqual(rec1.recorded_by, self.teacher_user)

        rec2 = AttendanceRecord.objects.get(student=self.stu2, session=self.session, term=self.term)
        self.assertEqual(rec2.times_present, 35)
        self.assertEqual(rec2.times_absent, 15)
        self.assertEqual(rec2.total_meetings, 50)
        self.assertEqual(rec2.percentage, Decimal('70.00'))

    def test_bulk_save_rejects_impossible_counts(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading:attendance')

        post_data = {
            'action': 'bulk_save',
            'session': self.session.id,
            'term': self.term.id,
            'class_group': self.group_assigned.id,
            f'present_{self.stu1.id}': '55',
            f'absent_{self.stu1.id}': '5',
            f'total_{self.stu1.id}': '50',  # 55 + 5 = 60 > 50
        }

        res = self.client.post(url, post_data, follow=True)
        self.assertEqual(res.status_code, 200)
        # Should not save record
        self.assertFalse(AttendanceRecord.objects.filter(student=self.stu1, session=self.session, term=self.term).exists())
        self.assertContains(res, "cannot be less than present")

    def test_single_save_attendance(self):
        self.client.force_login(self.teacher_user)
        url = reverse('grading:attendance')

        post_data = {
            'action': 'single_save',
            'student': self.stu1.id,
            'class_group': self.group_assigned.id,
            'session': self.session.id,
            'term': self.term.id,
            'times_present': '58',
            'times_absent': '2',
            'total_meetings': '60',
            'notes': 'Consistent attendee',
        }

        res = self.client.post(url, post_data)
        self.assertEqual(res.status_code, 302)

        rec = AttendanceRecord.objects.get(student=self.stu1, session=self.session, term=self.term)
        self.assertEqual(rec.times_present, 58)
        self.assertEqual(rec.total_meetings, 60)
        self.assertEqual(rec.recorded_by, self.teacher_user)

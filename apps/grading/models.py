"""
Models for School-Specific Versioned Grading Schemes, Components, Assessments, Scores, and Results
"""

from decimal import Decimal
from django.db import models
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from django.conf import settings

from apps.schools.models import SchoolIsolatedModel, School
from apps.academics.models import AcademicSession, Term, ClassSubject, ClassGroup
from apps.schools.models import StudentProfile, TeacherProfile
from apps.grading.services import (
    ROUNDING_CHOICES,
    ROUNDING_HALF_UP,
    CalculationError,
    normalize_percentage,
    calculate_weighted_contribution,
    round_decimal,
    validate_scheme_weights,
    redistribute_weights_disabling_attendance,
    restore_attendance_weights,
    calculate_student_term_scores,
)


class GradingScheme(SchoolIsolatedModel):
    """
    Versioned, school-specific grading scheme.
    Each revision creates an incremented version to guarantee historical stability.
    """

    name = models.CharField(
        _('Scheme Name'),
        max_length=120,
        help_text=_('e.g. Standard Secondary Grading (20% CA, 80% Exam)'),
    )
    version = models.PositiveIntegerField(
        _('Scheme Version'),
        default=1,
        help_text=_('Incremented when a new revision is finalized.'),
    )
    is_active = models.BooleanField(
        _('Active Scheme'),
        default=True,
        help_text=_('Only active schemes can be selected for new assessments.'),
    )
    rounding_rule = models.CharField(
        _('Rounding Rule'),
        max_length=30,
        choices=ROUNDING_CHOICES,
        default=ROUNDING_HALF_UP,
    )
    decimal_places = models.PositiveSmallIntegerField(
        _('Decimal Precision'),
        default=2,
        help_text=_('Decimal places for intermediate and final grade calculations (0, 1, or 2).'),
    )
    attendance_enabled = models.BooleanField(
        _('Attendance Grading Enabled'),
        default=False,
        help_text=_('Whether attendance contributes to the final score.'),
    )

    class Meta:
        verbose_name = _('Grading Scheme')
        verbose_name_plural = _('Grading Schemes')
        ordering = ['name', '-version']
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'name', 'version'],
                name='unique_school_scheme_name_version',
            )
        ]

    def __str__(self):
        return f"{self.name} (v{self.version}) - {self.school.code}"

    def get_active_components(self):
        return self.components.filter(is_active=True).order_by('order', 'id')

    def get_components_data(self):
        return [
            {
                'id': c.id,
                'name': c.name,
                'component_type': c.component_type,
                'weight_percentage': c.weight_percentage,
                'is_active': c.is_active,
                'stored_original_weight': str(c.stored_original_weight) if c.stored_original_weight is not None else None,
            }
            for c in self.components.all().order_by('order', 'id')
        ]

    def get_grade_bands_data(self):
        return [
            {
                'grade_letter': b.grade_letter,
                'min_score': b.min_score,
                'max_score': b.max_score,
                'grade_point': b.grade_point,
                'remark': b.remark,
            }
            for b in self.grade_bands.all().order_by('-min_score')
        ]

    def create_new_version(self):
        """
        Creates a new version of this scheme, cloning its components and grade bands.
        The current scheme is kept as a historical snapshot.
        """
        new_version_num = self.version + 1
        new_scheme = GradingScheme.objects.create(
            school=self.school,
            name=self.name,
            version=new_version_num,
            is_active=True,
            rounding_rule=self.rounding_rule,
            decimal_places=self.decimal_places,
            attendance_enabled=self.attendance_enabled,
        )

        for comp in self.components.all():
            AssessmentComponent.objects.create(
                school=self.school,
                scheme=new_scheme,
                name=comp.name,
                component_type=comp.component_type,
                weight_percentage=comp.weight_percentage,
                is_active=comp.is_active,
                stored_original_weight=comp.stored_original_weight,
                order=comp.order,
            )

        for band in self.grade_bands.all():
            GradeBand.objects.create(
                school=self.school,
                scheme=new_scheme,
                grade_letter=band.grade_letter,
                min_score=band.min_score,
                max_score=band.max_score,
                grade_point=band.grade_point,
                remark=band.remark,
            )

        return new_scheme

    def disable_attendance(self):
        """
        Disables attendance grading and proportionally redistributes its weight
        across active CA and Exam components so their sum is exactly 100.00%.
        """
        comps_data = self.get_components_data()
        redistributed = redistribute_weights_disabling_attendance(comps_data, decimal_places=self.decimal_places)

        for item in redistributed:
            comp_id = item.get('id')
            if comp_id:
                comp = self.components.filter(pk=comp_id).first()
                if comp:
                    comp.is_active = item['is_active']
                    comp.weight_percentage = item['weight_percentage']
                    if 'stored_original_weight' in item:
                        comp.stored_original_weight = Decimal(item['stored_original_weight'])
                    comp.save(update_fields=['is_active', 'weight_percentage', 'stored_original_weight', 'updated_at'])

        self.attendance_enabled = False
        self.save(update_fields=['attendance_enabled', 'updated_at'])

    def restore_attendance(self):
        """
        Restores the original weights of components prior to attendance redistribution.
        """
        comps_data = self.get_components_data()
        restored = restore_attendance_weights(comps_data)

        for item in restored:
            comp_id = item.get('id')
            if comp_id:
                comp = self.components.filter(pk=comp_id).first()
                if comp:
                    comp.is_active = item['is_active']
                    comp.weight_percentage = item['weight_percentage']
                    comp.stored_original_weight = None
                    comp.save(update_fields=['is_active', 'weight_percentage', 'stored_original_weight', 'updated_at'])

        self.attendance_enabled = True
        self.save(update_fields=['attendance_enabled', 'updated_at'])


class AssessmentComponent(SchoolIsolatedModel):
    """
    Component within a grading scheme (e.g. Continuous Assessment 1, Exam, Attendance).
    """

    COMPONENT_TYPE_CA = 'CA'
    COMPONENT_TYPE_EXAM = 'EXAM'
    COMPONENT_TYPE_ATTENDANCE = 'ATTENDANCE'

    COMPONENT_TYPE_CHOICES = (
        (COMPONENT_TYPE_CA, _('Continuous Assessment (CA)')),
        (COMPONENT_TYPE_EXAM, _('Final Examination')),
        (COMPONENT_TYPE_ATTENDANCE, _('Attendance')),
    )

    scheme = models.ForeignKey(
        GradingScheme,
        on_delete=models.CASCADE,
        related_name='components',
        verbose_name=_('Grading Scheme'),
    )
    name = models.CharField(_('Component Name'), max_length=100)
    component_type = models.CharField(
        _('Component Type'),
        max_length=20,
        choices=COMPONENT_TYPE_CHOICES,
        default=COMPONENT_TYPE_CA,
    )
    weight_percentage = models.DecimalField(
        _('Weight Percentage (%)'),
        max_digits=5,
        decimal_places=2,
        help_text=_('Active components within the scheme must sum to exactly 100.00%.'),
    )
    is_active = models.BooleanField(_('Active Status'), default=True)
    stored_original_weight = models.DecimalField(
        _('Stored Original Weight'),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_('Preserves weight when attendance redistribution is applied.'),
    )
    order = models.PositiveSmallIntegerField(_('Display Order'), default=1)

    class Meta:
        verbose_name = _('Assessment Component')
        verbose_name_plural = _('Assessment Components')
        ordering = ['order', 'id']
        constraints = [
            models.UniqueConstraint(
                fields=['scheme', 'name'],
                name='unique_scheme_component_name',
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.weight_percentage}%) - {self.scheme.name}"

    def clean(self):
        super().clean()
        if self.scheme_id and self.school_id and self.scheme.school_id != self.school_id:
            raise ValidationError({'scheme': _('The grading scheme must belong to your school.')})
        if self.weight_percentage is not None and self.weight_percentage < Decimal('0'):
            raise ValidationError({'weight_percentage': _('Weight percentage cannot be negative.')})


class GradeBand(SchoolIsolatedModel):
    """
    Defines a grade cutoff, letter, grade point, and qualitative remark.
    """

    scheme = models.ForeignKey(
        GradingScheme,
        on_delete=models.CASCADE,
        related_name='grade_bands',
        verbose_name=_('Grading Scheme'),
    )
    grade_letter = models.CharField(_('Grade Letter'), max_length=10, help_text=_('e.g. A1, B2, C4, F9'))
    min_score = models.DecimalField(_('Minimum Score (%)'), max_digits=5, decimal_places=2)
    max_score = models.DecimalField(_('Maximum Score (%)'), max_digits=5, decimal_places=2)
    grade_point = models.DecimalField(_('Grade Point'), max_digits=4, decimal_places=2, default=Decimal('0.00'))
    remark = models.CharField(_('Remark'), max_length=100, help_text=_('e.g. Distinction, Credit, Pass, Fail'))

    class Meta:
        verbose_name = _('Grade Band')
        verbose_name_plural = _('Grade Bands')
        ordering = ['-min_score']

    def __str__(self):
        return f"{self.grade_letter} ({self.min_score}% - {self.max_score}%) - {self.scheme.name}"

    def clean(self):
        super().clean()
        if self.scheme_id and self.school_id and self.scheme.school_id != self.school_id:
            raise ValidationError({'scheme': _('The grading scheme must belong to your school.')})
        if self.min_score is not None and self.max_score is not None and self.min_score > self.max_score:
            raise ValidationError({'max_score': _('Maximum score cannot be less than minimum score.')})


class Assessment(SchoolIsolatedModel):
    """
    An assessment instance conducted for a ClassSubject during an Academic Session and Term.
    """

    class_subject = models.ForeignKey(
        ClassSubject,
        on_delete=models.CASCADE,
        related_name='assessments',
        verbose_name=_('Class Subject'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='assessments',
        verbose_name=_('Academic Session'),
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.CASCADE,
        related_name='assessments',
        verbose_name=_('Term'),
    )
    component = models.ForeignKey(
        AssessmentComponent,
        on_delete=models.CASCADE,
        related_name='assessments',
        verbose_name=_('Grading Component'),
    )
    title = models.CharField(
        _('Assessment Title'),
        max_length=150,
        help_text=_('e.g. Mid-Term Test, Assignment 1, Terminal Examination'),
    )
    max_raw_marks = models.DecimalField(
        _('Maximum Raw Marks'),
        max_digits=6,
        decimal_places=2,
        default=Decimal('100.00'),
        help_text=_('The highest possible raw score for this test/exam (e.g. 20, 40, 100).'),
    )
    date_conducted = models.DateField(_('Date Conducted'), null=True, blank=True)
    is_finalized = models.BooleanField(
        _('Finalized / Locked'),
        default=False,
        help_text=_('Finalized assessments prevent unintended edits.'),
    )

    class Meta:
        verbose_name = _('Assessment')
        verbose_name_plural = _('Assessments')
        ordering = ['-date_conducted', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['class_subject', 'session', 'term', 'title'],
                name='unique_class_subject_session_term_assessment_title',
            ),
            models.UniqueConstraint(
                fields=['class_subject', 'session', 'term', 'component'],
                name='unique_class_subject_session_term_component',
            ),
        ]

    def __str__(self):
        return f"{self.title} - {self.class_subject} [{self.term.name}]"

    def clean(self):
        super().clean()
        if self.class_subject_id and self.school_id and self.class_subject.school_id != self.school_id:
            raise ValidationError({'class_subject': _('Class subject must belong to your school.')})
        if self.session_id and self.school_id and self.session.school_id != self.school_id:
            raise ValidationError({'session': _('Academic session must belong to your school.')})
        if self.term_id and self.school_id and self.term.school_id != self.school_id:
            raise ValidationError({'term': _('Term must belong to your school.')})
        if self.component_id and self.school_id and self.component.school_id != self.school_id:
            raise ValidationError({'component': _('Grading component must belong to your school.')})
        if self.max_raw_marks is not None and self.max_raw_marks <= Decimal('0'):
            raise ValidationError({'max_raw_marks': _('Maximum raw marks must be greater than zero.')})

        # Policy Decision 1: Enforce one assessment per grading component
        if self.class_subject_id and self.session_id and self.term_id and self.component_id:
            qs = Assessment.objects.filter(
                class_subject_id=self.class_subject_id,
                session_id=self.session_id,
                term_id=self.term_id,
                component_id=self.component_id,
            )
            if self.pk:
                qs = qs.exclude(pk=self.pk)
            if qs.exists():
                raise ValidationError({
                    'component': _('An assessment already exists for this grading component. Each assessment must have its own separately configured component with an explicit weight.')
                })

        # Lock assessment creation or modification if results have been submitted, approved, or published (Phase 6)
        if self.class_subject_id and self.session_id and self.term_id:
            SubmissionModel = self.__class__._meta.apps.get_model('grading', 'SubjectResultSubmission')
            sub = SubmissionModel.objects.filter(
                school_id=self.school_id,
                class_subject_id=self.class_subject_id,
                session_id=self.session_id,
                term_id=self.term_id,
            ).first()
            if sub and sub.is_locked:
                raise ValidationError(_(f"Assessments cannot be created or modified because results are currently {sub.get_status_display()}."))

    def delete(self, *args, **kwargs):
        if self.class_subject_id and self.session_id and self.term_id:
            SubmissionModel = self.__class__._meta.apps.get_model('grading', 'SubjectResultSubmission')
            sub = SubmissionModel.objects.filter(
                school_id=self.school_id,
                class_subject_id=self.class_subject_id,
                session_id=self.session_id,
                term_id=self.term_id,
            ).first()
            if sub and sub.is_locked:
                raise ValidationError(_(f"Assessment cannot be deleted because results are currently {sub.get_status_display()}."))
        return super().delete(*args, **kwargs)


class StudentScore(SchoolIsolatedModel):
    """
    Score entered for a student on a specific assessment.
    """

    assessment = models.ForeignKey(
        Assessment,
        on_delete=models.CASCADE,
        related_name='scores',
        verbose_name=_('Assessment'),
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='assessment_scores',
        verbose_name=_('Student Profile'),
    )
    raw_mark = models.DecimalField(
        _('Raw Mark'),
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_('Raw score achieved by the student.'),
    )
    is_absent = models.BooleanField(
        _('Absent'),
        default=False,
        help_text=_('Mark whether student was absent for this assessment.'),
    )
    is_exempt = models.BooleanField(
        _('Exempt'),
        default=False,
        help_text=_('Mark whether student is officially exempt from this assessment.'),
    )

    class Meta:
        verbose_name = _('Student Score')
        verbose_name_plural = _('Student Scores')
        ordering = ['assessment', 'student__admission_number']
        constraints = [
            models.UniqueConstraint(
                fields=['assessment', 'student'],
                name='unique_assessment_student_score',
            )
        ]

    def __str__(self):
        return f"{self.student.user.get_full_name()} : {self.raw_mark}/{self.assessment.max_raw_marks} in {self.assessment.title}"

    def clean(self):
        super().clean()
        if self.assessment_id and self.school_id and self.assessment.school_id != self.school_id:
            raise ValidationError({'assessment': _('Assessment must belong to your school.')})
        if self.student_id and self.school_id and self.student.school_id != self.school_id:
            raise ValidationError({'student': _('Student must belong to your school.')})

        if self.is_exempt:
            if self.raw_mark is not None:
                raise ValidationError({'raw_mark': _('An exempt assessment cannot have a raw score.')})
            if self.is_absent:
                raise ValidationError({'is_absent': _('An assessment cannot be marked both absent and exempt.')})

        if self.is_absent:
            if self.raw_mark is not None:
                raise ValidationError({'raw_mark': _('An absent student cannot have a raw score.')})

        if self.raw_mark is not None:
            if self.raw_mark < Decimal('0'):
                raise ValidationError({'raw_mark': _('Raw mark cannot be negative.')})
            if self.assessment_id and self.raw_mark > self.assessment.max_raw_marks:
                raise ValidationError({
                    'raw_mark': _(f'Raw mark ({self.raw_mark}) cannot exceed maximum allowed ({self.assessment.max_raw_marks}).')
                })

        # Lock score editing if results have been submitted, approved, or published (Phase 6)
        if self.assessment_id and self.assessment.class_subject_id:
            SubmissionModel = self.__class__._meta.apps.get_model('grading', 'SubjectResultSubmission')
            sub = SubmissionModel.objects.filter(
                school_id=self.school_id,
                class_subject_id=self.assessment.class_subject_id,
                session_id=self.assessment.session_id,
                term_id=self.assessment.term_id,
            ).first()
            if sub and sub.is_locked:
                raise ValidationError(_(f"Scores cannot be modified because results are currently {sub.get_status_display()}."))

    def delete(self, *args, **kwargs):
        if self.assessment_id and self.assessment.class_subject_id:
            SubmissionModel = self.__class__._meta.apps.get_model('grading', 'SubjectResultSubmission')
            sub = SubmissionModel.objects.filter(
                school_id=self.school_id,
                class_subject_id=self.assessment.class_subject_id,
                session_id=self.assessment.session_id,
                term_id=self.assessment.term_id,
            ).first()
            if sub and sub.is_locked:
                raise ValidationError(_(f"Scores cannot be deleted because results are currently {sub.get_status_display()}."))
        return super().delete(*args, **kwargs)


class AttendanceRecord(SchoolIsolatedModel):
    """
    Tracks attendance count independently of grading to guarantee attendance logs
    are permanently retained even when attendance grading is toggled or redistributed.
    """

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        verbose_name=_('Student Profile'),
    )
    class_group = models.ForeignKey(
        ClassGroup,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        verbose_name=_('Class Group'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        verbose_name=_('Academic Session'),
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.CASCADE,
        related_name='attendance_records',
        verbose_name=_('Term'),
    )
    times_present = models.PositiveIntegerField(_('Times Present'), default=0)
    times_absent = models.PositiveIntegerField(_('Times Absent'), default=0)
    total_meetings = models.PositiveIntegerField(_('Total School Meetings'), default=0)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='recorded_attendances',
        verbose_name=_('Recorded By'),
    )
    notes = models.CharField(_('Notes'), max_length=255, blank=True)

    class Meta:
        verbose_name = _('Attendance Record')
        verbose_name_plural = _('Attendance Records')
        ordering = ['session', 'term', 'student__admission_number']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'class_group', 'session', 'term'],
                name='unique_student_group_session_term_attendance',
            )
        ]

    def __str__(self):
        return f"{self.student.user.get_full_name()} Attendance: {self.times_present}/{self.total_meetings} ({self.term.name})"

    def clean(self):
        super().clean()
        if self.times_present < 0 or self.times_absent < 0 or self.total_meetings < 0:
            raise ValidationError(_('Attendance counts cannot be negative.'))

        if self.times_present + self.times_absent > self.total_meetings:
            raise ValidationError({
                'total_meetings': _(
                    f'Total meetings ({self.total_meetings}) cannot be less than present ({self.times_present}) plus absent ({self.times_absent}) counts.'
                )
            })

        # Tenant isolation
        if self.student_id and self.school_id and self.student.school_id != self.school_id:
            raise ValidationError({'student': _('Student must belong to your school.')})
        if self.class_group_id and self.school_id and self.class_group.school_id != self.school_id:
            raise ValidationError({'class_group': _('Class group must belong to your school.')})
        if self.session_id and self.school_id and self.session.school_id != self.school_id:
            raise ValidationError({'session': _('Academic session must belong to your school.')})
        if self.term_id and self.school_id and self.term.school_id != self.school_id:
            raise ValidationError({'term': _('Term must belong to your school.')})

        if self.term_id and self.session_id and self.term.session_id != self.session_id:
            raise ValidationError({'term': _('Term does not belong to the selected academic session.')})

        # Verify active enrollment
        if self.student_id and self.class_group_id and self.session_id and self.school_id:
            from apps.academics.models import StudentEnrollment
            if not StudentEnrollment.objects.filter(
                school_id=self.school_id,
                student_id=self.student_id,
                class_group_id=self.class_group_id,
                session_id=self.session_id,
                is_active=True,
            ).exists():
                raise ValidationError({
                    'student': _(f'Student is not actively enrolled in {self.class_group.get_full_name()} for session {self.session.name}.')
                })

        # Check historical finalized results immutability (Phase 5 Objective 9 & Phase 6 Workflow)
        if self.school_id and self.session_id and self.term_id and self.student_id:
            FinalizedModel = self.__class__._meta.apps.get_model('grading', 'FinalizedSubjectResult')
            if FinalizedModel.objects.filter(
                school_id=self.school_id,
                session_id=self.session_id,
                term_id=self.term_id,
                student_id=self.student_id,
            ).exclude(status='REJECTED').exists():
                if self.pk:
                    orig = AttendanceRecord.objects.filter(pk=self.pk).values(
                        'times_present', 'times_absent', 'total_meetings'
                    ).first()
                    if orig and (
                        orig['times_present'] != self.times_present
                        or orig['times_absent'] != self.times_absent
                        or orig['total_meetings'] != self.total_meetings
                    ):
                        raise ValidationError(_('Attendance record cannot be modified because term results have already been finalized or submitted for this student.'))
                else:
                    raise ValidationError(_('Cannot create attendance record because term results have already been finalized or submitted for this student.'))

    def delete(self, *args, **kwargs):
        FinalizedModel = self.__class__._meta.apps.get_model('grading', 'FinalizedSubjectResult')
        if FinalizedModel.objects.filter(
            school_id=self.school_id,
            session_id=self.session_id,
            term_id=self.term_id,
            student_id=self.student_id,
        ).exclude(status='REJECTED').exists():
            raise ValidationError(_('Attendance record cannot be deleted because term results are currently locked or submitted for this student.'))
        return super().delete(*args, **kwargs)

    @property
    def percentage(self):
        if self.total_meetings == 0:
            return None
        return round_decimal((Decimal(self.times_present) / Decimal(self.total_meetings)) * Decimal('100.00'), decimal_places=2)

    @property
    def percentage_display(self) -> str:
        pct = self.percentage
        if pct is None:
            return _('N/A (0 meetings)')
        return f"{pct}%"

    @property
    def is_locked(self) -> bool:
        FinalizedModel = self.__class__._meta.apps.get_model('grading', 'FinalizedSubjectResult')
        return FinalizedModel.objects.filter(
            school_id=self.school_id,
            session_id=self.session_id,
            term_id=self.term_id,
            student_id=self.student_id,
        ).exclude(status='REJECTED').exists()


from django.core.serializers.json import DjangoJSONEncoder


class ResultStatus(models.TextChoices):
    """Workflow states for subject result batches and student grades."""
    DRAFT = 'DRAFT', _('Draft')
    SUBMITTED = 'SUBMITTED', _('Submitted for Review')
    REJECTED = 'REJECTED', _('Rejected')
    APPROVED = 'APPROVED', _('Approved')
    PUBLISHED = 'PUBLISHED', _('Published')


class SubjectResultSubmission(SchoolIsolatedModel):
    """
    Manages the lifecycle of a subject class's results for a session and term.
    Workflow transitions:
    Draft -> Submitted for review -> Approved or Rejected -> Published.
    """

    class_subject = models.ForeignKey(
        ClassSubject,
        on_delete=models.CASCADE,
        related_name='result_submissions',
        verbose_name=_('Class Subject'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='result_submissions',
        verbose_name=_('Academic Session'),
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.CASCADE,
        related_name='result_submissions',
        verbose_name=_('Term'),
    )
    scheme = models.ForeignKey(
        GradingScheme,
        on_delete=models.PROTECT,
        related_name='result_submissions',
        verbose_name=_('Grading Scheme Used'),
    )
    scheme_version_used = models.PositiveIntegerField(_('Scheme Version Used'), default=1)
    status = models.CharField(
        _('Submission Status'),
        max_length=20,
        choices=ResultStatus.choices,
        default=ResultStatus.DRAFT,
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_result_batches',
        verbose_name=_('Submitted By Teacher'),
    )
    submitted_at = models.DateTimeField(_('Submitted At'), null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_result_batches',
        verbose_name=_('Reviewed By Owner'),
    )
    reviewed_at = models.DateTimeField(_('Reviewed At'), null=True, blank=True)
    rejection_reason = models.TextField(_('Rejection Reason'), blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='published_result_batches',
        verbose_name=_('Published By Owner'),
    )
    published_at = models.DateTimeField(_('Published At'), null=True, blank=True)
    total_students = models.PositiveIntegerField(_('Total Students Count'), default=0)
    average_score = models.DecimalField(_('Average Score'), max_digits=5, decimal_places=2, null=True, blank=True)

    class Meta:
        verbose_name = _('Subject Result Submission')
        verbose_name_plural = _('Subject Result Submissions')
        ordering = ['-session__start_date', 'term', 'class_subject']
        constraints = [
            models.UniqueConstraint(
                fields=['class_subject', 'session', 'term'],
                name='unique_class_subject_session_term_submission',
            )
        ]

    def __str__(self):
        return f"{self.class_subject} [{self.session.name} - {self.term.name}] - {self.get_status_display()}"

    @property
    def is_locked(self) -> bool:
        """Teachers cannot edit scores when submitted, approved, or published."""
        return self.status in [ResultStatus.SUBMITTED, ResultStatus.APPROVED, ResultStatus.PUBLISHED]

    @property
    def can_be_submitted(self) -> bool:
        return self.status in [ResultStatus.DRAFT, ResultStatus.REJECTED]

    @property
    def can_be_approved(self) -> bool:
        return self.status == ResultStatus.SUBMITTED

    @property
    def can_be_published(self) -> bool:
        return self.status == ResultStatus.APPROVED


class FinalizedSubjectResult(SchoolIsolatedModel):
    """
    Preserved historical finalized term result.
    Locked and immutable: retains the scheme version, score contributions, and breakdown snapshot
    used at the exact moment of finalization.
    """

    submission = models.ForeignKey(
        SubjectResultSubmission,
        on_delete=models.CASCADE,
        related_name='finalized_results',
        null=True,
        blank=True,
        verbose_name=_('Result Submission Batch'),
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.PROTECT,
        related_name='finalized_results',
        verbose_name=_('Student Profile'),
    )
    class_subject = models.ForeignKey(
        ClassSubject,
        on_delete=models.PROTECT,
        related_name='finalized_results',
        verbose_name=_('Class Subject'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.PROTECT,
        related_name='finalized_results',
        verbose_name=_('Academic Session'),
    )
    term = models.ForeignKey(
        Term,
        on_delete=models.PROTECT,
        related_name='finalized_results',
        verbose_name=_('Term'),
    )
    scheme = models.ForeignKey(
        GradingScheme,
        on_delete=models.PROTECT,
        related_name='finalized_results',
        verbose_name=_('Grading Scheme Used'),
    )
    scheme_version_used = models.PositiveIntegerField(_('Scheme Version Used'))
    status = models.CharField(
        _('Result Status'),
        max_length=20,
        choices=ResultStatus.choices,
        default=ResultStatus.DRAFT,
    )
    ca_total = models.DecimalField(_('CA Total Contribution'), max_digits=6, decimal_places=2)
    exam_total = models.DecimalField(_('Exam Contribution'), max_digits=6, decimal_places=2)
    attendance_total = models.DecimalField(_('Attendance Contribution'), max_digits=6, decimal_places=2, default=Decimal('0.00'))
    final_score = models.DecimalField(_('Final Score (0-100)'), max_digits=6, decimal_places=2)
    grade_letter = models.CharField(_('Grade Letter'), max_length=10)
    grade_point = models.DecimalField(_('Grade Point'), max_digits=4, decimal_places=2)
    remark = models.CharField(_('Remark'), max_length=100)
    breakdown_snapshot = models.JSONField(
        _('Breakdown Snapshot'),
        default=dict,
        encoder=DjangoJSONEncoder,
        help_text=_('JSON snapshot of component scores, raw marks, weights, and attendance at finalization.'),
    )
    finalized_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='finalized_academic_results',
        verbose_name=_('Finalized By User'),
    )
    finalized_at = models.DateTimeField(_('Finalized Timestamp'), auto_now_add=True)

    class Meta:
        verbose_name = _('Finalized Subject Result')
        verbose_name_plural = _('Finalized Subject Results')
        ordering = ['-session__start_date', 'term', 'student__admission_number']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'class_subject', 'session', 'term'],
                name='unique_student_subject_session_term_final_result',
            )
        ]

    def __str__(self):
        return f"{self.student.user.get_full_name()} - {self.class_subject} : {self.final_score}% ({self.grade_letter}) [{self.get_status_display()}]"

    @property
    def is_published(self) -> bool:
        return self.status == ResultStatus.PUBLISHED


class ResultAuditLog(SchoolIsolatedModel):
    """
    Auditable history of all submission, rejection, approval, publication, and correction events.
    """

    submission = models.ForeignKey(
        SubjectResultSubmission,
        on_delete=models.CASCADE,
        related_name='audit_logs',
        verbose_name=_('Result Submission'),
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='result_audit_events',
        verbose_name=_('Actor'),
    )
    action = models.CharField(_('Action Performed'), max_length=40)
    from_status = models.CharField(_('Previous Status'), max_length=20)
    to_status = models.CharField(_('New Status'), max_length=20)
    reason = models.TextField(_('Reason / Note'), blank=True)
    created_at = models.DateTimeField(_('Timestamp'), auto_now_add=True)

    class Meta:
        verbose_name = _('Result Audit Log')
        verbose_name_plural = _('Result Audit Logs')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} on {self.submission}: {self.from_status} -> {self.to_status} by {self.actor}"


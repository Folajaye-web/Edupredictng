"""
Models for Academic Sessions, Terms, Classes, Subjects, Enrolment, and Teacher Assignments
"""

from django.db import models
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from apps.schools.models import SchoolIsolatedModel, School


class AcademicSession(SchoolIsolatedModel):
    """
    Represents an academic school year (e.g. 2025/2026).
    Scoped strictly to one school.
    """

    name = models.CharField(
        _('Session Name'),
        max_length=50,
        help_text=_('e.g. 2025/2026 or 2026 Academic Year'),
    )
    start_date = models.DateField(_('Start Date'))
    end_date = models.DateField(_('End Date'))
    is_current = models.BooleanField(
        _('Current Academic Session'),
        default=False,
        help_text=_('Mark this session as currently in progress.'),
    )

    class Meta:
        verbose_name = _('Academic Session')
        verbose_name_plural = _('Academic Sessions')
        ordering = ['-start_date']
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'name'],
                name='unique_school_session_name',
            )
        ]

    def __str__(self):
        return f"{self.name} - {self.school.code}"

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.start_date >= self.end_date:
            raise ValidationError({'end_date': _('Session end date must be after the start date.')})

    def set_as_current(self):
        """Set this session as current, demoting all other sessions for this school."""
        AcademicSession.objects.filter(school=self.school).exclude(pk=self.pk).update(is_current=False)
        self.is_current = True
        self.save(update_fields=['is_current', 'updated_at'])


class Term(SchoolIsolatedModel):
    """
    Configurable academic division within an Academic Session.
    Supports any number of terms (e.g. 1 to 4) with school-defined names.
    """

    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='terms',
        verbose_name=_('Academic Session'),
    )
    name = models.CharField(
        _('Term Name'),
        max_length=50,
        help_text=_('e.g. First Term, Second Term, Fall Semester, Trimester 1'),
    )
    term_number = models.PositiveSmallIntegerField(
        _('Term Sequence Number'),
        help_text=_('Numerical order within the session (1, 2, 3, etc.)'),
    )
    start_date = models.DateField(_('Start Date'))
    end_date = models.DateField(_('End Date'))
    is_current = models.BooleanField(
        _('Current Term'),
        default=False,
    )

    class Meta:
        verbose_name = _('Academic Term')
        verbose_name_plural = _('Academic Terms')
        ordering = ['session', 'term_number']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'term_number'],
                name='unique_session_term_number',
            ),
            models.UniqueConstraint(
                fields=['session', 'name'],
                name='unique_session_term_name',
            ),
        ]

    def __str__(self):
        return f"{self.session.name} - {self.name} ({self.school.code})"

    def clean(self):
        super().clean()
        # Cross-school tenant integrity
        if self.session_id and self.school_id and self.session.school_id != self.school_id:
            raise ValidationError({'session': _('The academic session must belong to your school.')})

        if self.start_date and self.end_date and self.start_date >= self.end_date:
            raise ValidationError({'end_date': _('Term end date must be after the start date.')})

    def set_as_current(self):
        """Set this term as current, demoting other terms in this school."""
        Term.objects.filter(school=self.school).exclude(pk=self.pk).update(is_current=False)
        self.is_current = True
        self.save(update_fields=['is_current', 'updated_at'])


class ClassLevel(SchoolIsolatedModel):
    """
    Configurable educational grade/level (e.g. Primary 1, JSS 1, SSS 3, Grade 7).
    """

    name = models.CharField(_('Class Level Name'), max_length=100)
    order_rank = models.PositiveIntegerField(
        _('Academic Hierarchy Rank'),
        default=1,
        help_text=_('Ordering rank from lowest to highest educational stage.'),
    )
    is_active = models.BooleanField(_('Active Status'), default=True)

    class Meta:
        verbose_name = _('Class Level')
        verbose_name_plural = _('Class Levels')
        ordering = ['order_rank', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'name'],
                name='unique_school_class_level_name',
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.school.code})"


class ClassGroup(SchoolIsolatedModel):
    """
    Specific stream or arm within a Class Level (e.g. Primary 1 Gold, JSS 1A).
    """

    class_level = models.ForeignKey(
        ClassLevel,
        on_delete=models.CASCADE,
        related_name='groups',
        verbose_name=_('Class Level'),
    )
    name = models.CharField(
        _('Stream / Group Name'),
        max_length=50,
        help_text=_('e.g. Gold, Blue, Arm A, Stream 1'),
    )
    is_active = models.BooleanField(_('Active Status'), default=True)

    class Meta:
        verbose_name = _('Class Group / Stream')
        verbose_name_plural = _('Class Groups / Streams')
        ordering = ['class_level__order_rank', 'name']
        constraints = [
            models.UniqueConstraint(
                fields=['class_level', 'name'],
                name='unique_class_level_group_name',
            )
        ]

    def __str__(self):
        return f"{self.class_level.name} - {self.name} ({self.school.code})"

    def clean(self):
        super().clean()
        if self.class_level_id and self.school_id and self.class_level.school_id != self.school_id:
            raise ValidationError({'class_level': _('The class level must belong to your school.')})

    def get_full_name(self):
        return f"{self.class_level.name} {self.name}".strip()


class Subject(SchoolIsolatedModel):
    """
    School-scoped subject catalogue item (e.g. Mathematics, English, Biology).
    """

    name = models.CharField(_('Subject Name'), max_length=100)
    code = models.CharField(
        _('Subject Code'),
        max_length=20,
        help_text=_('Unique code within school, e.g. MTH, ENG, BIO'),
    )
    is_active = models.BooleanField(_('Active Status'), default=True)

    class Meta:
        verbose_name = _('Subject')
        verbose_name_plural = _('Subjects')
        ordering = ['name']
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'code'],
                name='unique_school_subject_code',
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.code}) - {self.school.code}"

    def clean(self):
        super().clean()
        if self.code:
            self.code = self.code.strip().upper()


class ClassSubject(SchoolIsolatedModel):
    """
    Associates a specific Class Group with an active Subject.
    """

    class_group = models.ForeignKey(
        ClassGroup,
        on_delete=models.CASCADE,
        related_name='class_subjects',
        verbose_name=_('Class Group'),
    )
    subject = models.ForeignKey(
        Subject,
        on_delete=models.CASCADE,
        related_name='class_subjects',
        verbose_name=_('Subject'),
    )
    is_active = models.BooleanField(_('Active Status'), default=True)

    class Meta:
        verbose_name = _('Class Subject Association')
        verbose_name_plural = _('Class Subject Associations')
        ordering = ['class_group', 'subject__name']
        constraints = [
            models.UniqueConstraint(
                fields=['class_group', 'subject'],
                name='unique_class_group_subject',
            )
        ]

    def __str__(self):
        return f"{self.class_group.get_full_name()} : {self.subject.name} ({self.school.code})"

    def clean(self):
        super().clean()
        if self.class_group_id and self.school_id and self.class_group.school_id != self.school_id:
            raise ValidationError({'class_group': _('The class group must belong to your school.')})
        if self.subject_id and self.school_id and self.subject.school_id != self.school_id:
            raise ValidationError({'subject': _('The subject must belong to your school.')})


class StudentEnrollment(SchoolIsolatedModel):
    """
    Enrols a student in a specific class group for an academic session.
    Protects historical academic records by preventing deletion.
    """

    student = models.ForeignKey(
        'schools.StudentProfile',
        on_delete=models.PROTECT,
        related_name='enrollments',
        verbose_name=_('Student Profile'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.PROTECT,
        related_name='enrollments',
        verbose_name=_('Academic Session'),
    )
    class_group = models.ForeignKey(
        ClassGroup,
        on_delete=models.PROTECT,
        related_name='enrollments',
        verbose_name=_('Class Group'),
    )
    enrollment_date = models.DateField(_('Enrollment Date'), auto_now_add=True)
    is_active = models.BooleanField(
        _('Active in Session'),
        default=True,
        help_text=_('Set to false upon student transfer or completed session progression.'),
    )

    class Meta:
        verbose_name = _('Student Enrollment')
        verbose_name_plural = _('Student Enrollments')
        ordering = ['-session__start_date', 'class_group', 'student__admission_number']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'session'],
                name='unique_student_session_enrollment',
            )
        ]

    def __str__(self):
        return f"{self.student.user.get_full_name()} in {self.class_group.get_full_name()} ({self.session.name})"

    def clean(self):
        super().clean()
        if self.student_id and self.school_id and self.student.school_id != self.school_id:
            raise ValidationError({'student': _('The student must belong to your school.')})
        if self.session_id and self.school_id and self.session.school_id != self.school_id:
            raise ValidationError({'session': _('The academic session must belong to your school.')})
        if self.class_group_id and self.school_id and self.class_group.school_id != self.school_id:
            raise ValidationError({'class_group': _('The class group must belong to your school.')})


class TeacherAssignment(SchoolIsolatedModel):
    """
    Assigns an authorized teacher to teach a ClassSubject during an Academic Session.
    """

    teacher = models.ForeignKey(
        'schools.TeacherProfile',
        on_delete=models.CASCADE,
        related_name='assignments',
        verbose_name=_('Teacher Profile'),
    )
    class_subject = models.ForeignKey(
        ClassSubject,
        on_delete=models.CASCADE,
        related_name='assignments',
        verbose_name=_('Class Subject'),
    )
    session = models.ForeignKey(
        AcademicSession,
        on_delete=models.CASCADE,
        related_name='assignments',
        verbose_name=_('Academic Session'),
    )
    is_active = models.BooleanField(_('Active Assignment'), default=True)

    class Meta:
        verbose_name = _('Teacher Assignment')
        verbose_name_plural = _('Teacher Assignments')
        ordering = ['session', 'class_subject', 'teacher']
        constraints = [
            models.UniqueConstraint(
                fields=['teacher', 'class_subject', 'session'],
                name='unique_teacher_class_subject_session',
            )
        ]

    def __str__(self):
        return f"{self.teacher.user.get_full_name()} teaching {self.class_subject} [{self.session.name}]"

    def clean(self):
        super().clean()
        if self.teacher_id and self.school_id and self.teacher.school_id != self.school_id:
            raise ValidationError({'teacher': _('The teacher must belong to your school.')})
        if self.class_subject_id and self.school_id and self.class_subject.school_id != self.school_id:
            raise ValidationError({'class_subject': _('The class subject must belong to your school.')})
        if self.session_id and self.school_id and self.session.school_id != self.school_id:
            raise ValidationError({'session': _('The academic session must belong to your school.')})

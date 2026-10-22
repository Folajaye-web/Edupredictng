"""
School and Membership Models for Multi-Tenant Data Isolation
"""

from django.db import models
from django.conf import settings
from django.utils.translation import gettext_lazy as _
from .managers import SchoolIsolatedManager


class Role(models.TextChoices):
    """The four official EduPredict user roles."""
    SUPER_ADMIN = 'SUPER_ADMIN', _('Super Admin')
    SCHOOL_OWNER = 'SCHOOL_OWNER', _('School Owner')
    TEACHER = 'TEACHER', _('Teacher')
    STUDENT = 'STUDENT', _('Student')


class School(models.Model):
    """
    Primary multi-tenant boundary model.
    Every school owns its independent academic data, staff, and students.
    """

    name = models.CharField(_('School Name'), max_length=200)
    code = models.CharField(
        _('School Code'),
        max_length=20,
        unique=True,
        help_text=_('Unique school identifier code, e.g. LMS-01'),
    )
    contact_email = models.EmailField(_('Contact Email'))
    phone_number = models.CharField(_('Phone Number'), max_length=30, blank=True)
    address = models.TextField(_('Physical Address'), blank=True)

    is_active = models.BooleanField(
        _('Active Status'),
        default=True,
        help_text=_(
            'Designates whether this school has active platform access. '
            'Suspending a school preserves all records while blocking non-admin user operations.'
        ),
    )

    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('School')
        verbose_name_plural = _('Schools')
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.code})"

    def clean(self):
        if self.code:
            self.code = self.code.strip().upper()


class SchoolMembership(models.Model):
    """
    Associates a User with a School and a specific Role.
    Provides server-side role resolution and data boundary validation.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='memberships',
        verbose_name=_('User'),
    )
    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name='memberships',
        null=True,
        blank=True,
        verbose_name=_('School'),
        help_text=_('Null for platform-wide Super Admins; mandatory for school-bound roles.'),
    )
    role = models.CharField(
        _('Assigned Role'),
        max_length=20,
        choices=Role.choices,
    )
    is_primary = models.BooleanField(
        _('Primary Membership'),
        default=True,
        help_text=_('Designates the default active role and school context upon login.'),
    )
    is_active = models.BooleanField(
        _('Active Membership'),
        default=True,
    )

    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    class Meta:
        verbose_name = _('School Membership')
        verbose_name_plural = _('School Memberships')
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'school', 'role'],
                name='unique_user_school_role',
            )
        ]
        ordering = ['-is_primary', 'school__name']

    def __str__(self):
        school_name = self.school.name if self.school else 'Platform Wide'
        return f"{self.user.get_full_name()} - {self.get_role_display()} at {school_name}"

    def clean(self):
        # Super admin cannot be tied to a specific school
        if self.role == Role.SUPER_ADMIN:
            self.school = None
        elif self.role in (Role.SCHOOL_OWNER, Role.TEACHER, Role.STUDENT) and not self.school:
            from django.core.exceptions import ValidationError
            raise ValidationError({'school': _('School is required for this role.')})


class SchoolIsolatedModel(models.Model):
    """
    Abstract base model that enforces school ownership and multi-tenant isolation.
    All school-specific data models inherit from this base class.
    """

    school = models.ForeignKey(
        School,
        on_delete=models.CASCADE,
        related_name='%(app_label)s_%(class)ss',
        verbose_name=_('School'),
    )
    created_at = models.DateTimeField(_('Created At'), auto_now_add=True)
    updated_at = models.DateTimeField(_('Updated At'), auto_now=True)

    objects = SchoolIsolatedManager()

    class Meta:
        abstract = True


class TeacherProfile(SchoolIsolatedModel):
    """
    School-specific teacher profile.
    Linked 1:1 to CustomUser, and bound to the teacher's authorized school.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='teacher_profile',
        verbose_name=_('User'),
    )
    staff_id = models.CharField(_('Staff ID'), max_length=50)
    qualification = models.CharField(_('Highest Qualification'), max_length=150, blank=True)

    class Meta:
        verbose_name = _('Teacher Profile')
        verbose_name_plural = _('Teacher Profiles')
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'staff_id'],
                name='unique_school_staff_id',
            )
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.staff_id}) - {self.school.name}"


class StudentProfile(SchoolIsolatedModel):
    """
    School-specific student profile.
    Linked 1:1 to CustomUser, and bound to the student's authorized school.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='student_profile',
        verbose_name=_('User'),
    )
    admission_number = models.CharField(_('Admission / Student ID Number'), max_length=50)
    date_of_birth = models.DateField(_('Date of Birth'), null=True, blank=True)
    gender = models.CharField(_('Gender'), max_length=20, blank=True)

    class Meta:
        verbose_name = _('Student Profile')
        verbose_name_plural = _('Student Profiles')
        constraints = [
            models.UniqueConstraint(
                fields=['school', 'admission_number'],
                name='unique_school_admission_number',
            )
        ]

    def __str__(self):
        return f"{self.user.get_full_name()} ({self.admission_number}) - {self.school.name}"

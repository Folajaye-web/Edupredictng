"""
Server-Side Role-Based Access Control and School Isolation Enforcement
"""

from functools import wraps
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from .models import SchoolMembership, Role, School


def get_user_primary_membership(user):
    """
    Retrieve the active primary SchoolMembership for the authenticated user.
    """
    if not user or not user.is_authenticated:
        return None
    return (
        SchoolMembership.objects.filter(user=user, is_active=True)
        .select_related('school')
        .order_by('-is_primary', '-created_at')
        .first()
    )


def get_user_active_school(user):
    """
    Retrieve the active School instance for the authenticated user.
    Returns None for Super Admins (who operate platform-wide).
    """
    membership = get_user_primary_membership(user)
    return membership.school if membership else None


def is_super_admin(user):
    """Check if the user is a platform-level Super Administrator."""
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return SchoolMembership.objects.filter(
        user=user,
        role=Role.SUPER_ADMIN,
        is_active=True,
    ).exists()


def is_school_owner(user, school=None):
    """Check if user has School Owner role (optionally restricted to a specific school)."""
    if not user or not user.is_authenticated:
        return False
    qs = SchoolMembership.objects.filter(
        user=user,
        role=Role.SCHOOL_OWNER,
        is_active=True,
    )
    if school:
        qs = qs.filter(school=school)
    return qs.exists()


def is_teacher(user, school=None):
    """Check if user has Teacher role (optionally restricted to a specific school)."""
    if not user or not user.is_authenticated:
        return False
    qs = SchoolMembership.objects.filter(
        user=user,
        role=Role.TEACHER,
        is_active=True,
    )
    if school:
        qs = qs.filter(school=school)
    return qs.exists()


def is_student(user, school=None):
    """Check if user has Student role (optionally restricted to a specific school)."""
    if not user or not user.is_authenticated:
        return False
    qs = SchoolMembership.objects.filter(
        user=user,
        role=Role.STUDENT,
        is_active=True,
    )
    if school:
        qs = qs.filter(school=school)
    return qs.exists()


def validate_school_access(user, target_school_or_id):
    """
    Strict server-side validation verifying the user is authorized to access the given school.
    Raises PermissionDenied (HTTP 403) if cross-school access is attempted.
    """
    if not user or not user.is_authenticated:
        raise PermissionDenied("Authentication required.")

    target_id = (
        target_school_or_id.id
        if isinstance(target_school_or_id, School)
        else target_school_or_id
    )

    # Super Admin can manage school-level platform status, but must not manipulate academic tenant data
    if is_super_admin(user):
        return True

    user_school = get_user_active_school(user)
    if not user_school or user_school.id != int(target_id):
        raise PermissionDenied("Cross-school access violation detected and blocked.")

    if not user_school.is_active:
        raise PermissionDenied("Access blocked: This school has been suspended by the platform.")

    return True


# View Decorators

def school_owner_required(view_func):
    """Decorator ensuring the user is an authenticated owner of an active school."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        membership = get_user_primary_membership(request.user)
        if not membership or membership.role != Role.SCHOOL_OWNER:
            raise PermissionDenied("Access restricted to School Owners.")

        if not membership.school or not membership.school.is_active:
            return render(request, 'schools/suspended.html', {'school': membership.school}, status=403)

        request.active_school = membership.school
        request.active_membership = membership
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def teacher_required(view_func):
    """Decorator ensuring the user is an authenticated teacher in an active school."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        membership = get_user_primary_membership(request.user)
        if not membership or membership.role != Role.TEACHER:
            raise PermissionDenied("Access restricted to Teachers.")

        if not membership.school or not membership.school.is_active:
            return render(request, 'schools/suspended.html', {'school': membership.school}, status=403)

        request.active_school = membership.school
        request.active_membership = membership
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def owner_or_teacher_required(view_func):
    """Decorator ensuring the user is an authenticated owner or teacher in an active school."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        membership = get_user_primary_membership(request.user)
        if not membership or membership.role not in [Role.SCHOOL_OWNER, Role.TEACHER]:
            raise PermissionDenied("Access restricted to School Owners and Teachers.")

        if not membership.school or not membership.school.is_active:
            return render(request, 'schools/suspended.html', {'school': membership.school}, status=403)

        request.active_school = membership.school
        request.active_membership = membership
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def student_required(view_func):
    """Decorator ensuring the user is an authenticated student in an active school."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        membership = get_user_primary_membership(request.user)
        if not membership or membership.role != Role.STUDENT:
            raise PermissionDenied("Access restricted to Students.")

        if not membership.school or not membership.school.is_active:
            return render(request, 'schools/suspended.html', {'school': membership.school}, status=403)

        request.active_school = membership.school
        request.active_membership = membership
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def super_admin_required(view_func):
    """Decorator ensuring the user is an authenticated platform Super Admin."""
    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')

        if not is_super_admin(request.user):
            raise PermissionDenied("Access restricted to Platform Super Administrators.")

        return view_func(request, *args, **kwargs)

    return _wrapped_view

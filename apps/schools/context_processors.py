"""
Global context processor providing active school, primary membership, and role indicators.
"""
from .permissions import (
    get_user_primary_membership,
    get_user_active_school,
    is_super_admin,
    is_school_owner,
    is_teacher,
    is_student,
)


def school_context(request):
    """
    Exposes active tenant and user role membership consistently to all templates.
    """
    if not request.user.is_authenticated:
        return {
            'active_membership': None,
            'active_school': None,
            'is_super_admin_user': False,
            'is_school_owner_user': False,
            'is_teacher_user': False,
            'is_student_user': False,
        }

    membership = getattr(request, 'active_membership', None)
    if not membership:
        membership = get_user_primary_membership(request.user)

    school = getattr(request, 'active_school', None)
    if not school:
        school = get_user_active_school(request.user)

    role_val = membership.role if membership else None

    return {
        'active_membership': membership,
        'active_school': school,
        'user_role': role_val,
        'is_super_admin_user': is_super_admin(request.user) or request.user.is_superuser,
        'is_school_owner_user': role_val == 'SCHOOL_OWNER' or is_school_owner(request.user),
        'is_teacher_user': role_val == 'TEACHER' or is_teacher(request.user),
        'is_student_user': role_val == 'STUDENT' or is_student(request.user),
    }

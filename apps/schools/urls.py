"""
School and Dashboard Routing Configurations
"""

from django.urls import path
from . import views

app_name = 'schools'

urlpatterns = [
    # Registration & Routing Hub
    path('register/', views.school_register_view, name='register'),
    path('dashboard/', views.dashboard_dispatch_view, name='dashboard_dispatch'),

    # Dashboard C: School Owner
    path('owner/dashboard/', views.owner_dashboard_view, name='owner_dashboard'),
    path('owner/teachers/', views.owner_teachers_view, name='owner_teachers'),
    path('owner/students/', views.owner_students_view, name='owner_students'),

    # Dashboard B: Teacher
    path('teacher/dashboard/', views.teacher_dashboard_view, name='teacher_dashboard'),
    path('teacher/students/', views.teacher_students_view, name='teacher_students'),

    # Dashboard A: Student
    path('student/dashboard/', views.student_dashboard_view, name='student_dashboard'),

    # Dashboard D: Super Admin
    path('admin/dashboard/', views.super_admin_dashboard_view, name='super_admin_dashboard'),
    path(
        'admin/schools/<int:school_id>/toggle-status/',
        views.super_admin_toggle_school_status_view,
        name='super_admin_toggle_status',
    ),
]

"""
Academic Structure URL Routing
"""

from django.urls import path
from . import views

app_name = 'academics'

urlpatterns = [
    # Sessions & Terms
    path('sessions/', views.sessions_view, name='sessions'),
    path('sessions/<int:session_id>/set-current/', views.session_set_current_view, name='session_set_current'),
    path('terms/<int:term_id>/set-current/', views.term_set_current_view, name='term_set_current'),

    # Classes & Groups
    path('classes/', views.classes_view, name='classes'),

    # Subjects & Class Subjects
    path('subjects/', views.subjects_view, name='subjects'),
    path('subjects/<int:subject_id>/toggle/', views.subject_toggle_view, name='subject_toggle'),

    # Student Enrolment
    path('enrollments/', views.enrollments_view, name='enrollments'),

    # Teacher Assignments
    path('assignments/', views.teacher_assignments_view, name='assignments'),
]

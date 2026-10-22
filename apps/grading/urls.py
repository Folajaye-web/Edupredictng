"""
Grading URL Configuration
"""

from django.urls import path
from apps.grading import views

app_name = 'grading'

urlpatterns = [
    path('schemes/', views.schemes_list_view, name='schemes'),
    path('schemes/<int:pk>/', views.scheme_detail_view, name='scheme_detail'),
    path('assessments/', views.assessments_list_view, name='assessments'),
    path('assessments/<int:pk>/scores/', views.assessment_scores_view, name='assessment_scores'),
    path('results/<int:class_subject_id>/', views.subject_results_sheet_view, name='subject_results'),
    path('attendance/', views.attendance_management_view, name='attendance'),
    path('submissions/', views.result_submissions_list_view, name='submissions'),
    path('submissions/<int:submission_id>/action/', views.submission_action_view, name='submission_action'),
    path('my-results/', views.student_results_view, name='student_results'),
    path('analytics/', views.school_analytics_dashboard_view, name='analytics'),
    path('analytics/student/<int:student_id>/', views.student_analytics_detail_view, name='student_analytics_detail'),
]

"""URL routes for the Online Quiz Portal application."""

from django.urls import path

from . import views

urlpatterns = [
    path('', views.home_view, name='home'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('quizzes/', views.quiz_list_view, name='quiz_list'),
    path('quiz/<int:quiz_id>/', views.attempt_quiz_view, name='attempt_quiz'),
    path('quiz/<int:quiz_id>/result/', views.quiz_result_view, name='quiz_result'),
    path('results/', views.student_results_view, name='student_results'),
    path('dashboard/', views.student_dashboard_view, name='student_dashboard'),
    path('teacher/', views.teacher_dashboard_view, name='teacher_dashboard'),
    path('teacher/attempt/<int:attempt_id>/', views.teacher_attempt_detail_view, name='teacher_attempt_detail'),
    path('teacher/unlock/', views.unlock_account_view, name='unlock_account'),
]

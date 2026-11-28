"""Django admin registrations for managing quizzes, users, lockouts, and attempts."""

from django.contrib import admin

from .models import LoginTracker, Question, QuestionResponse, Quiz, QuizAttempt, UserProfile


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    list_display = ('title', 'question_count', 'total_marks', 'created_at')
    inlines = [QuestionInline]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role')
    list_filter = ('role',)


@admin.register(LoginTracker)
class LoginTrackerAdmin(admin.ModelAdmin):
    list_display = ('username_key', 'failed_attempts', 'is_locked', 'locked_at', 'updated_at')
    list_filter = ('is_locked',)


@admin.register(QuizAttempt)
class QuizAttemptAdmin(admin.ModelAdmin):
    list_display = ('student', 'quiz', 'score', 'max_marks', 'percentage', 'grade', 'submitted_at')
    list_filter = ('grade', 'quiz')


@admin.register(QuestionResponse)
class QuestionResponseAdmin(admin.ModelAdmin):
    list_display = ('attempt', 'question', 'selected_option', 'is_correct', 'marks_awarded')

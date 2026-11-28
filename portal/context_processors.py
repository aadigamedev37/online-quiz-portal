"""Template context processors for user role flags, avatar initials, and live notifications."""

from django.db.models import Count

from .models import LoginTracker, Quiz, QuizAttempt
from .services import is_student, is_teacher


def _compute_initials(user) -> str:
    """Builds 1-2 uppercase initials from full name or username."""
    full_name = (user.get_full_name() or '').strip()
    if full_name:
        parts = [p for p in full_name.split() if p]
        if len(parts) >= 2:
            return f'{parts[0][0]}{parts[-1][0]}'.upper()
        return parts[0][:2].upper()
    return (user.username[:2] or 'U').upper()


def user_role_context(request) -> dict:
    """Provides role flags, initials, and live DB-backed notifications across templates."""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {
            'is_teacher_user': False,
            'is_student_user': False,
            'user_initials': '',
            'portal_notifications': [],
        }

    teacher = is_teacher(user)
    student = is_student(user)
    notifications = []

    if teacher:
        locked = LoginTracker.objects.filter(is_locked=True).order_by('username_key')
        for tracker in locked:
            notifications.append({
                'title': f"Account locked: {tracker.username_key}",
                'meta': '3 failed login attempts',
                'tone': 'danger',
            })
        recent_attempts = (
            QuizAttempt.objects.select_related('student', 'quiz')
            .order_by('-submitted_at')[:3]
        )
        for attempt in recent_attempts:
            student_name = attempt.student.get_full_name() or attempt.student.username
            notifications.append({
                'title': f'{student_name} completed {attempt.quiz.title}',
                'meta': f'{attempt.score}/{attempt.max_marks} ({attempt.grade})',
                'tone': 'neutral',
            })
    elif student:
        attempted_ids = set(
            QuizAttempt.objects.filter(student=user).values_list('quiz_id', flat=True)
        )
        pending_quizzes = (
            Quiz.objects.exclude(id__in=attempted_ids)
            .annotate(num_q=Count('questions'))
            .order_by('id')[:3]
        )
        for quiz in pending_quizzes:
            notifications.append({
                'title': f'Quiz available: {quiz.title}',
                'meta': f'{quiz.num_q} questions · {quiz.num_q * 4} marks',
                'tone': 'primary',
            })
        latest_attempt = (
            QuizAttempt.objects.filter(student=user)
            .select_related('quiz')
            .order_by('-submitted_at')
            .first()
        )
        if latest_attempt is not None:
            notifications.append({
                'title': f'Latest result: {latest_attempt.quiz.title}',
                'meta': f'{latest_attempt.score}/{latest_attempt.max_marks} ({latest_attempt.grade})',
                'tone': 'success',
            })

    return {
        'is_teacher_user': teacher,
        'is_student_user': student,
        'user_initials': _compute_initials(user),
        'portal_notifications': notifications[:5],
    }

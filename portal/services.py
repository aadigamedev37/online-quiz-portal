"""
Domain services for authentication lockout, quiz evaluation, and grading.

Keeping business logic here ensures views remain clean and focused on
HTTP request/response handling while scoring rules are easy to unit-test.
"""

from decimal import Decimal

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from .models import (
    MARKS_PER_CORRECT,
    MARKS_PER_UNANSWERED,
    MARKS_PER_WRONG,
    LoginTracker,
    QuestionResponse,
    Quiz,
    QuizAttempt,
    UserProfile,
)

MAX_FAILED_LOGIN_ATTEMPTS = 3
VALID_OPTIONS = {'A', 'B', 'C', 'D'}


def normalize_username(username: str) -> str:
    """Normalizes usernames for consistent case-insensitive lockout tracking."""
    return username.strip().lower()


def get_user_role(user: User) -> str:
    """Returns 'teacher' or 'student' for an authenticated user."""
    if not user or not user.is_authenticated:
        return ''
    profile = getattr(user, 'profile', None)
    if profile is not None:
        return profile.role
    if user.is_staff or user.is_superuser:
        return UserProfile.ROLE_TEACHER
    return UserProfile.ROLE_STUDENT


def is_teacher(user: User) -> bool:
    """Returns True when the logged-in user has the teacher role."""
    return get_user_role(user) == UserProfile.ROLE_TEACHER


def is_student(user: User) -> bool:
    """Returns True when the logged-in user has the student role."""
    return get_user_role(user) == UserProfile.ROLE_STUDENT


def is_login_blocked(username: str) -> bool:
    """Checks whether the given username is currently blocked after 3 failed attempts."""
    key = normalize_username(username)
    if not key:
        return False
    return LoginTracker.objects.filter(username_key=key, is_locked=True).exists()


def record_failed_login(username: str) -> tuple[LoginTracker, int]:
    """
    Increments the failed attempt counter for a username and locks login on attempt 3.

    Returns a tuple of (tracker, remaining_attempts).
    """
    key = normalize_username(username)
    tracker, _ = LoginTracker.objects.get_or_create(username_key=key)

    if not tracker.is_locked:
        tracker.failed_attempts += 1
        if tracker.failed_attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            tracker.is_locked = True
            tracker.locked_at = timezone.now()
        tracker.save()

    remaining = max(0, MAX_FAILED_LOGIN_ATTEMPTS - tracker.failed_attempts)
    return tracker, remaining


def reset_login_tracker(username: str) -> None:
    """Clears failed login attempts and unlocks the account after success or teacher reset."""
    key = normalize_username(username)
    if not key:
        return
    LoginTracker.objects.filter(username_key=key).update(
        failed_attempts=0,
        is_locked=False,
        locked_at=None,
    )


def calculate_grade(percentage: float | Decimal) -> str:
    """
    Maps a percentage score to an institute grade:
    A >= 80%, B >= 60% to 79.x%, C >= 40% to 59.x%, Fail < 40%.
    """
    pct = float(percentage)
    if pct >= 80.0:
        return 'A'
    if pct >= 60.0:
        return 'B'
    if pct >= 40.0:
        return 'C'
    return 'Fail'


def evaluate_quiz_submission(quiz: Quiz, submitted_answers: dict[int, str]) -> dict:
    """
    Checks student answers against a quiz's questions and computes score and grade.

    Rules:
    - +4 marks for each correct answer
    - -1 mark for each wrong answer
    - 0 marks for an unanswered question
    - Final score is floored at 0 (never negative)
    - Rejects submissions where every question is left unanswered
    """
    questions = list(quiz.questions.order_by('order', 'id'))
    if not questions:
        raise ValueError('This quiz currently has no questions.')

    correct_count = 0
    wrong_count = 0
    unanswered_count = 0
    question_results = []

    for question in questions:
        raw_choice = (submitted_answers.get(question.id) or '').strip().upper()
        selected = raw_choice if raw_choice in VALID_OPTIONS else ''

        if not selected:
            unanswered_count += 1
            is_correct = False
            marks = MARKS_PER_UNANSWERED
        elif selected == question.correct_option:
            correct_count += 1
            is_correct = True
            marks = MARKS_PER_CORRECT
        else:
            wrong_count += 1
            is_correct = False
            marks = MARKS_PER_WRONG

        question_results.append({
            'question': question,
            'selected_option': selected,
            'is_correct': is_correct,
            'marks_awarded': marks,
        })

    if correct_count + wrong_count == 0:
        raise ValueError('Cannot submit quiz: please answer at least one question.')

    raw_score = (correct_count * MARKS_PER_CORRECT) + (wrong_count * MARKS_PER_WRONG)
    final_score = max(0, raw_score)
    max_marks = len(questions) * MARKS_PER_CORRECT
    percentage = round((Decimal(final_score) / Decimal(max_marks)) * Decimal('100'), 2)
    grade = calculate_grade(percentage)

    return {
        'correct_count': correct_count,
        'wrong_count': wrong_count,
        'unanswered_count': unanswered_count,
        'score': final_score,
        'max_marks': max_marks,
        'percentage': percentage,
        'grade': grade,
        'question_results': question_results,
    }


@transaction.atomic
def save_quiz_attempt(student: User, quiz: Quiz, submitted_answers: dict[int, str]) -> QuizAttempt:
    """
    Evaluates answers and persists a student's single attempt atomically.

    Raises ValueError if all questions are unanswered or the quiz has no questions.
    Raises IntegrityError if the student already attempted this quiz.
    """
    evaluation = evaluate_quiz_submission(quiz, submitted_answers)

    attempt = QuizAttempt.objects.create(
        student=student,
        quiz=quiz,
        correct_count=evaluation['correct_count'],
        wrong_count=evaluation['wrong_count'],
        unanswered_count=evaluation['unanswered_count'],
        score=evaluation['score'],
        max_marks=evaluation['max_marks'],
        percentage=evaluation['percentage'],
        grade=evaluation['grade'],
    )

    QuestionResponse.objects.bulk_create([
        QuestionResponse(
            attempt=attempt,
            question=item['question'],
            selected_option=item['selected_option'],
            is_correct=item['is_correct'],
            marks_awarded=item['marks_awarded'],
        )
        for item in evaluation['question_results']
    ])

    return attempt

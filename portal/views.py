"""
Views for the Online Quiz Portal.

Handles authentication with 3-attempt lockout, quiz listing, single-attempt
quiz submission, automatic scoring, analytics charts, and separate
student/teacher dashboards.
"""

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.db.models import Avg, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .decorators import student_required, teacher_required
from .models import LoginTracker, Quiz, QuizAttempt, UserProfile
from .services import (
    MARKS_PER_CORRECT,
    calculate_grade,
    is_login_blocked,
    is_teacher,
    record_failed_login,
    reset_login_tracker,
    save_quiz_attempt,
)

AVATAR_TONES = ['tone-indigo', 'tone-teal', 'tone-amber', 'tone-rose']


def _initials_for_user(user: User) -> str:
    """Returns 1-2 character initials for displaying student avatars safely."""
    full_name = (user.get_full_name() or '').strip()
    if full_name:
        parts = [p for p in full_name.split() if p]
        if len(parts) >= 2:
            return f'{parts[0][0]}{parts[-1][0]}'.upper()
        return parts[0][:2].upper()
    return (user.username[:2] or 'S').upper()


def _short_student_label(user: User) -> str:
    """Formats a compact legend label like 'A. Sharma' from a user's name."""
    full_name = (user.get_full_name() or '').strip()
    if full_name:
        parts = [p for p in full_name.split() if p]
        if len(parts) >= 2:
            return f'{parts[0][0]}. {parts[-1]}'
        return parts[0]
    return user.username


def _build_top_scorers(limit: int = 5) -> list[dict]:
    """
    Aggregates real student performance rankings from saved QuizAttempt records.
    Exposes only non-sensitive display names, initials, best quiz, and percentage.
    """
    students = (
        User.objects.filter(profile__role=UserProfile.ROLE_STUDENT, quiz_attempts__isnull=False)
        .annotate(
            avg_pct=Avg('quiz_attempts__percentage'),
            attempt_count=Count('quiz_attempts'),
        )
        .order_by('-avg_pct', '-attempt_count', 'username')
    )

    top_list = []
    for idx, student in enumerate(students[:limit], start=1):
        best_attempt = (
            QuizAttempt.objects.filter(student=student)
            .select_related('quiz')
            .order_by('-percentage', '-submitted_at')
            .first()
        )
        avg_val = round(float(student.avg_pct or 0), 1)
        top_list.append({
            'rank': idx,
            'display_name': student.get_full_name() or student.username,
            'subtitle': (
                f"{student.attempt_count} quiz completed"
                if student.attempt_count == 1
                else f"{student.attempt_count} quizzes completed"
            ),
            'initials': _initials_for_user(student),
            'avatar_tone': AVATAR_TONES[(idx - 1) % len(AVATAR_TONES)],
            'subject': best_attempt.quiz.title if best_attempt else 'General',
            'course': 'MCA Sem I',
            'percentage': avg_val,
            'grade': calculate_grade(avg_val),
        })
    return top_list


@never_cache
def home_view(request):
    """Routes authenticated users to their role landing page and guests to login."""
    if not request.user.is_authenticated:
        return redirect('login')
    if is_teacher(request.user):
        return redirect('teacher_dashboard')
    return redirect('quiz_list')


@never_cache
def login_view(request):
    """
    Authenticates students and teachers while enforcing a 3-failed-attempt lockout.
    """
    if request.user.is_authenticated:
        return redirect('home')

    error_message = ''
    is_blocked = False
    entered_username = ''

    if request.method == 'POST':
        entered_username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not entered_username or not password:
            error_message = 'Please enter both username and password.'
        elif is_login_blocked(entered_username):
            is_blocked = True
            error_message = (
                f"Login blocked for '{entered_username}' after 3 failed attempts. "
                'Ask a teacher or administrator to unlock the account.'
            )
        else:
            user = authenticate(request, username=entered_username, password=password)
            if user is not None and user.is_active:
                reset_login_tracker(entered_username)
                login(request, user)

                next_url = request.POST.get('next') or request.GET.get('next')
                if next_url and url_has_allowed_host_and_scheme(
                    next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    return redirect(next_url)
                if is_teacher(user):
                    return redirect('teacher_dashboard')
                return redirect('quiz_list')

            tracker, remaining = record_failed_login(entered_username)
            if tracker.is_locked:
                is_blocked = True
                error_message = (
                    f"Login blocked for '{entered_username}': 3 failed attempts reached."
                )
            else:
                error_message = (
                    f'Invalid username or password. {remaining} attempt(s) remaining '
                    'before login is blocked.'
                )

    return render(
        request,
        'portal/login.html',
        {
            'error_message': error_message,
            'is_blocked': is_blocked,
            'entered_username': entered_username,
            'next_url': request.GET.get('next', ''),
        },
    )


@require_POST
def logout_view(request):
    """Ends the active session completely and returns the user to the login page."""
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('login')


@login_required
@never_cache
def quiz_list_view(request):
    """
    Displays all available quizzes with question count, total marks, and attempt status.
    """
    quizzes = list(Quiz.objects.annotate(num_questions=Count('questions')).order_by('id'))
    teacher_user = is_teacher(request.user)

    attempts_by_quiz = {}
    if not teacher_user:
        student_attempts = QuizAttempt.objects.filter(student=request.user)
        attempts_by_quiz = {attempt.quiz_id: attempt for attempt in student_attempts}

    quiz_rows = []
    attempted_total = 0
    for quiz in quizzes:
        attempt = attempts_by_quiz.get(quiz.id)
        is_done = attempt is not None
        if is_done:
            attempted_total += 1
        quiz_rows.append({
            'quiz': quiz,
            'num_questions': quiz.num_questions,
            'total_marks': quiz.num_questions * MARKS_PER_CORRECT,
            'attempt': attempt,
            'is_attempted': is_done,
        })

    return render(
        request,
        'portal/quiz_list.html',
        {
            'quiz_rows': quiz_rows,
            'is_teacher_view': teacher_user,
            'total_quizzes': len(quizzes),
            'attempted_total': attempted_total,
            'available_total': max(0, len(quizzes) - attempted_total),
        },
    )


@student_required
@never_cache
def attempt_quiz_view(request, quiz_id: int):
    """
    Renders MCQ questions for a quiz and validates/grades a student's single submission.
    """
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    existing_attempt = QuizAttempt.objects.filter(student=request.user, quiz=quiz).first()
    if existing_attempt is not None:
        messages.info(request, 'You have already attempted this quiz.')
        return redirect('quiz_result', quiz_id=quiz.id)

    questions = list(quiz.questions.order_by('order', 'id'))
    error_message = ''
    selected_answers = {}

    if request.method == 'POST':
        selected_answers = {
            question.id: request.POST.get(f'question_{question.id}', '').strip().upper()
            for question in questions
        }
        try:
            save_quiz_attempt(request.user, quiz, selected_answers)
            return redirect('quiz_result', quiz_id=quiz.id)
        except ValueError as exc:
            error_message = str(exc)
        except IntegrityError:
            messages.info(request, 'You have already attempted this quiz.')
            return redirect('quiz_result', quiz_id=quiz.id)

    question_entries = [
        {
            'question': question,
            'options': question.get_options(),
            'selected': selected_answers.get(question.id, ''),
        }
        for question in questions
    ]

    return render(
        request,
        'portal/attempt_quiz.html',
        {
            'quiz': quiz,
            'question_entries': question_entries,
            'question_count': len(questions),
            'total_marks': len(questions) * MARKS_PER_CORRECT,
            'error_message': error_message,
        },
    )


def _build_review_rows(attempt: QuizAttempt) -> list[dict]:
    """Builds display-ready question review records for result templates."""
    responses = attempt.responses.select_related('question').order_by('question__order', 'question__id')
    rows = []
    for index, response in enumerate(responses, start=1):
        question = response.question
        selected_text = question.get_option_text(response.selected_option)
        correct_text = question.get_option_text(question.correct_option)
        rows.append({
            'number': index,
            'prompt': question.prompt,
            'selected_option': response.selected_option,
            'selected_text': selected_text,
            'correct_option': question.correct_option,
            'correct_text': correct_text,
            'is_correct': response.is_correct,
            'is_unanswered': response.selected_option == '',
            'marks_awarded': response.marks_awarded,
        })
    return rows


@student_required
@never_cache
def quiz_result_view(request, quiz_id: int):
    """Displays a student's scored result, grade, and per-question answer review."""
    quiz = get_object_or_404(Quiz, pk=quiz_id)
    attempt = QuizAttempt.objects.filter(student=request.user, quiz=quiz).first()
    if attempt is None:
        messages.info(request, 'Complete this quiz first to view your result.')
        return redirect('attempt_quiz', quiz_id=quiz.id)

    return render(
        request,
        'portal/quiz_result.html',
        {
            'attempt': attempt,
            'quiz': quiz,
            'review_rows': _build_review_rows(attempt),
            'back_url': 'student_dashboard',
            'back_label': 'Back to Dashboard',
        },
    )


@login_required
@never_cache
def student_results_view(request):
    """Redirects teachers to Teacher Dashboard or shows a student's full results archive."""
    if is_teacher(request.user):
        return redirect('teacher_dashboard')

    attempts = list(
        QuizAttempt.objects.filter(student=request.user)
        .select_related('quiz')
        .order_by('-submitted_at')
    )
    attempted_count = len(attempts)
    avg_percentage = (
        round(sum(float(a.percentage) for a in attempts) / attempted_count, 1)
        if attempted_count > 0
        else 0
    )
    overall_grade = calculate_grade(avg_percentage) if attempted_count > 0 else '--'

    return render(
        request,
        'portal/student_results.html',
        {
            'attempts': attempts,
            'attempted_count': attempted_count,
            'avg_percentage': avg_percentage,
            'overall_grade': overall_grade,
        },
    )


@login_required
@never_cache
def student_dashboard_view(request):
    """
    Displays the reference-inspired Student Dashboard with real DB analytics,
    top performing students, available quiz cards, and past attempt history.
    """
    if is_teacher(request.user):
        return redirect('teacher_dashboard')

    attempts = list(
        QuizAttempt.objects.filter(student=request.user)
        .select_related('quiz')
        .order_by('-submitted_at')
    )
    attempts_by_quiz = {attempt.quiz_id: attempt for attempt in attempts}
    quizzes = list(Quiz.objects.annotate(num_questions=Count('questions')).order_by('id'))

    total_quizzes = len(quizzes)
    attempted_count = len(attempts)
    avg_percentage = (
        round(sum(float(a.percentage) for a in attempts) / attempted_count, 1)
        if attempted_count > 0
        else 0
    )
    overall_grade = calculate_grade(avg_percentage) if attempted_count > 0 else '--'
    last_updated = attempts[0].submitted_at if attempts else timezone.now()

    chart_scope = request.GET.get('scope', 'all').strip()
    if chart_scope not in {'all', 'attempted'}:
        chart_scope = 'all'

    class_avgs = dict(
        QuizAttempt.objects.values('quiz_id')
        .annotate(avg_pct=Avg('percentage'))
        .values_list('quiz_id', 'avg_pct')
    )

    chart_bars = []
    quiz_cards = []
    for quiz in quizzes:
        attempt = attempts_by_quiz.get(quiz.id)
        is_done = attempt is not None
        total_marks = quiz.num_questions * MARKS_PER_CORRECT

        quiz_cards.append({
            'quiz': quiz,
            'num_questions': quiz.num_questions,
            'total_marks': total_marks,
            'attempt': attempt,
            'is_attempted': is_done,
        })

        if chart_scope == 'attempted' and not is_done:
            continue

        student_pct = round(float(attempt.percentage), 1) if is_done else 0.0
        class_avg_pct = round(float(class_avgs.get(quiz.id) or 0.0), 1)
        chart_bars.append({
            'quiz_id': quiz.id,
            'label': quiz.title,
            'full_title': quiz.title,
            'student_pct': student_pct,
            'student_height': max(4, student_pct) if is_done else 0,
            'class_avg_pct': class_avg_pct,
            'class_avg_height': max(4, class_avg_pct) if class_avg_pct > 0 else 0,
            'has_attempt': is_done,
            'score_text': f'{attempt.score}/{attempt.max_marks} ({attempt.grade})' if is_done else 'Not attempted',
        })

    return render(
        request,
        'portal/student_dashboard.html',
        {
            'attempts': attempts,
            'total_quizzes': total_quizzes,
            'attempted_count': attempted_count,
            'remaining_count': max(0, total_quizzes - attempted_count),
            'avg_percentage': avg_percentage,
            'overall_grade': overall_grade,
            'last_updated': last_updated,
            'student_short_name': _short_student_label(request.user),
            'chart_bars': chart_bars,
            'chart_scope': chart_scope,
            'top_scorers': _build_top_scorers(limit=5),
            'quiz_cards': quiz_cards,
        },
    )


@teacher_required
@never_cache
def teacher_dashboard_view(request):
    """
    Displays every student's score across each quiz, analytics chart,
    filterable/searchable submissions table, and locked-account recovery.
    """
    quizzes = list(Quiz.objects.annotate(num_questions=Count('questions')).order_by('id'))
    students = list(
        User.objects.filter(profile__role=UserProfile.ROLE_STUDENT).order_by('username')
    )
    all_attempts = list(
        QuizAttempt.objects.select_related('student', 'quiz').order_by('-submitted_at')
    )

    attempt_lookup = {(a.student_id, a.quiz_id): a for a in all_attempts}

    student_matrix = []
    for idx, student in enumerate(students, start=1):
        cells = [attempt_lookup.get((student.id, quiz.id)) for quiz in quizzes]
        completed_cells = [c for c in cells if c is not None]
        if completed_cells:
            student_avg = round(
                sum(float(c.percentage) for c in completed_cells) / len(completed_cells),
                1,
            )
            student_grade = calculate_grade(student_avg)
        else:
            student_avg = None
            student_grade = '--'

        student_matrix.append({
            'student': student,
            'initials': _initials_for_user(student),
            'avatar_tone': AVATAR_TONES[(idx - 1) % len(AVATAR_TONES)],
            'cells': cells,
            'overall_avg': student_avg,
            'overall_grade': student_grade,
        })

    selected_quiz_id = request.GET.get('quiz', '').strip()
    filtered_attempts = all_attempts
    if selected_quiz_id.isdigit():
        quiz_pk = int(selected_quiz_id)
        filtered_attempts = [a for a in all_attempts if a.quiz_id == quiz_pk]

    overall_avg = QuizAttempt.objects.aggregate(avg_pct=Avg('percentage'))['avg_pct']
    overall_avg_val = round(float(overall_avg), 1) if overall_avg is not None else 0
    overall_grade = calculate_grade(overall_avg_val) if all_attempts else '--'
    last_updated = all_attempts[0].submitted_at if all_attempts else timezone.now()
    locked_trackers = list(LoginTracker.objects.filter(is_locked=True).order_by('username_key'))

    # Quiz analytics bars for teacher overview (class average % + completion rate %)
    student_count = max(1, len(students))
    teacher_chart_bars = []
    for quiz in quizzes:
        quiz_attempts = [a for a in all_attempts if a.quiz_id == quiz.id]
        avg_pct = (
            round(sum(float(a.percentage) for a in quiz_attempts) / len(quiz_attempts), 1)
            if quiz_attempts
            else 0.0
        )
        completion_pct = round((len(quiz_attempts) / student_count) * 100, 1) if students else 0.0
        teacher_chart_bars.append({
            'label': quiz.title,
            'full_title': quiz.title,
            'avg_pct': avg_pct,
            'avg_height': max(4, avg_pct) if quiz_attempts else 0,
            'completion_pct': completion_pct,
            'completion_height': max(4, completion_pct) if quiz_attempts else 0,
            'submission_count': len(quiz_attempts),
        })

    return render(
        request,
        'portal/teacher_dashboard.html',
        {
            'quizzes': quizzes,
            'student_matrix': student_matrix,
            'attempts': filtered_attempts,
            'selected_quiz_id': selected_quiz_id,
            'total_students': len(students),
            'total_quizzes': len(quizzes),
            'total_attempts': len(all_attempts),
            'overall_avg': overall_avg_val,
            'overall_grade': overall_grade,
            'last_updated': last_updated,
            'teacher_chart_bars': teacher_chart_bars,
            'locked_trackers': locked_trackers,
        },
    )


@teacher_required
@never_cache
def teacher_attempt_detail_view(request, attempt_id: int):
    """Allows a teacher to review any student's scored quiz attempt breakdown."""
    attempt = get_object_or_404(QuizAttempt.objects.select_related('student', 'quiz'), pk=attempt_id)
    return render(
        request,
        'portal/quiz_result.html',
        {
            'attempt': attempt,
            'quiz': attempt.quiz,
            'review_rows': _build_review_rows(attempt),
            'back_url': 'teacher_dashboard',
            'back_label': 'Back to Teacher Dashboard',
            'viewing_as_teacher': True,
        },
    )


@teacher_required
@require_POST
def unlock_account_view(request):
    """Unlocks a student account that was blocked after 3 failed login attempts."""
    username_key = request.POST.get('username_key', '').strip()
    if username_key:
        reset_login_tracker(username_key)
        messages.success(request, f"Account '{username_key}' has been unlocked.")
    return redirect('teacher_dashboard')

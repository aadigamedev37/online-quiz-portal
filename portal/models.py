"""
Database models for the Online Quiz Portal.

Defines user roles, login attempt tracking for 3-attempt lockout,
quizzes, multiple-choice questions, student quiz attempts, and
per-question response records.
"""

from django.contrib.auth.models import User
from django.db import models

# Scoring constants defined by the institute assessment rules
MARKS_PER_CORRECT = 4
MARKS_PER_WRONG = -1
MARKS_PER_UNANSWERED = 0


class UserProfile(models.Model):
    """Stores the portal role (student or teacher) for each Django user."""

    ROLE_STUDENT = 'student'
    ROLE_TEACHER = 'teacher'
    ROLE_CHOICES = [
        (ROLE_STUDENT, 'Student'),
        (ROLE_TEACHER, 'Teacher'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=16, choices=ROLE_CHOICES, default=ROLE_STUDENT)

    @property
    def is_teacher(self) -> bool:
        return self.role == self.ROLE_TEACHER

    @property
    def is_student(self) -> bool:
        return self.role == self.ROLE_STUDENT

    def __str__(self) -> str:
        return f'{self.user.username} ({self.get_role_display()})'


class LoginTracker(models.Model):
    """Tracks consecutive failed login attempts per username and enforces lockout."""

    username_key = models.CharField(max_length=150, unique=True)
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    is_locked = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        status = 'Locked' if self.is_locked else f'{self.failed_attempts} failed'
        return f'{self.username_key}: {status}'


class Quiz(models.Model):
    """Represents a multiple-choice quiz published on the portal."""

    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        verbose_name_plural = 'Quizzes'

    @property
    def question_count(self) -> int:
        return self.questions.count()

    @property
    def total_marks(self) -> int:
        return self.question_count * MARKS_PER_CORRECT

    def __str__(self) -> str:
        return self.title


class Question(models.Model):
    """Stores one multiple-choice question with four options (A-D)."""

    OPTION_CHOICES = [
        ('A', 'Option A'),
        ('B', 'Option B'),
        ('C', 'Option C'),
        ('D', 'Option D'),
    ]

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='questions')
    order = models.PositiveSmallIntegerField(default=1)
    prompt = models.TextField()
    option_a = models.CharField(max_length=255)
    option_b = models.CharField(max_length=255)
    option_c = models.CharField(max_length=255)
    option_d = models.CharField(max_length=255)
    correct_option = models.CharField(max_length=1, choices=OPTION_CHOICES)

    class Meta:
        ordering = ['order', 'id']

    def get_options(self) -> list[tuple[str, str]]:
        """Returns ordered (key, label) tuples for template rendering."""
        return [
            ('A', self.option_a),
            ('B', self.option_b),
            ('C', self.option_c),
            ('D', self.option_d),
        ]

    def get_option_text(self, option_key: str) -> str:
        """Returns the text of option A/B/C/D, or empty string if unanswered."""
        mapping = dict(self.get_options())
        return mapping.get(option_key, '')

    def __str__(self) -> str:
        return f'{self.quiz.title} - Q{self.order}'


class QuizAttempt(models.Model):
    """Stores a student's single scored submission for a quiz."""

    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name='quiz_attempts')
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    correct_count = models.PositiveSmallIntegerField(default=0)
    wrong_count = models.PositiveSmallIntegerField(default=0)
    unanswered_count = models.PositiveSmallIntegerField(default=0)
    score = models.IntegerField(default=0)
    max_marks = models.PositiveIntegerField(default=0)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    grade = models.CharField(max_length=10)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [
            models.UniqueConstraint(
                fields=['student', 'quiz'],
                name='unique_student_quiz_attempt',
            ),
        ]

    def __str__(self) -> str:
        return f'{self.student.username} - {self.quiz.title} ({self.score}/{self.max_marks})'


class QuestionResponse(models.Model):
    """Stores a student's selected option and awarded marks for one question."""

    attempt = models.ForeignKey(QuizAttempt, on_delete=models.CASCADE, related_name='responses')
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_option = models.CharField(max_length=1, blank=True, default='')
    is_correct = models.BooleanField(default=False)
    marks_awarded = models.IntegerField(default=0)

    class Meta:
        ordering = ['question__order', 'question__id']
        constraints = [
            models.UniqueConstraint(
                fields=['attempt', 'question'],
                name='unique_attempt_question_response',
            ),
        ]

    def __str__(self) -> str:
        chosen = self.selected_option or 'Unanswered'
        return f'{self.attempt.student.username} Q{self.question.order}: {chosen}'

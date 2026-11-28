"""
Management command to seed sample users, quizzes, MCQs, and initial attempts.

Run with: python manage.py seed_data
"""

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand

from portal.models import Question, Quiz, QuizAttempt, UserProfile
from portal.services import reset_login_tracker, save_quiz_attempt

QUIZ_SEED_DATA = [
    {
        'title': 'Python Fundamentals',
        'description': 'Core Python syntax, built-in types, functions, and control flow.',
        'questions': [
            {
                'prompt': 'Which built-in Python data type is immutable?',
                'option_a': 'list',
                'option_b': 'dict',
                'option_c': 'tuple',
                'option_d': 'set',
                'correct_option': 'C',
            },
            {
                'prompt': 'What is the output of len({1, 2, 2, 3}) in Python?',
                'option_a': '4',
                'option_b': '3',
                'option_c': '2',
                'option_d': 'TypeError',
                'correct_option': 'B',
            },
            {
                'prompt': 'Which keyword is used to define a function in Python?',
                'option_a': 'func',
                'option_b': 'define',
                'option_c': 'def',
                'option_d': 'lambda',
                'correct_option': 'C',
            },
            {
                'prompt': 'What does the // operator perform in Python 3?',
                'option_a': 'Floor division',
                'option_b': 'Exponentiation',
                'option_c': 'Modulo remainder',
                'option_d': 'Bitwise XOR',
                'correct_option': 'A',
            },
            {
                'prompt': 'Which statement handles exceptions raised inside a try block?',
                'option_a': 'catch',
                'option_b': 'except',
                'option_c': 'error',
                'option_d': 'handle',
                'correct_option': 'B',
            },
        ],
    },
    {
        'title': 'Data Structures in Python',
        'description': 'Lists, dictionaries, stacks, sets, and time complexity concepts.',
        'questions': [
            {
                'prompt': 'What is the average-case time complexity of looking up a key in a Python dict?',
                'option_a': 'O(n)',
                'option_b': 'O(log n)',
                'option_c': 'O(1)',
                'option_d': 'O(n log n)',
                'correct_option': 'C',
            },
            {
                'prompt': 'Which list method removes and returns the last element by default?',
                'option_a': 'remove()',
                'option_b': 'pop()',
                'option_c': 'discard()',
                'option_d': 'clear()',
                'correct_option': 'B',
            },
            {
                'prompt': 'Which data structure follows Last-In, First-Out (LIFO) ordering?',
                'option_a': 'Queue',
                'option_b': 'Stack',
                'option_c': 'Linked List',
                'option_d': 'Hash Table',
                'correct_option': 'B',
            },
            {
                'prompt': 'What does [x * 2 for x in range(3)] evaluate to?',
                'option_a': '[0, 2, 4]',
                'option_b': '[2, 4, 6]',
                'option_c': '[0, 1, 2]',
                'option_d': '(0, 2, 4)',
                'correct_option': 'A',
            },
            {
                'prompt': 'Which method safely retrieves a dictionary value with a fallback when the key is missing?',
                'option_a': 'dict.fetch()',
                'option_b': 'dict.find()',
                'option_c': 'dict.get()',
                'option_d': 'dict.lookup()',
                'correct_option': 'C',
            },
        ],
    },
    {
        'title': 'Web & Django Basics',
        'description': 'HTTP request lifecycle, Django MVT architecture, ORM, and templates.',
        'questions': [
            {
                'prompt': 'What architectural pattern does Django follow?',
                'option_a': 'Model-View-Template (MVT)',
                'option_b': 'Model-View-Presenter (MVP)',
                'option_c': 'Client-Server Peer',
                'option_d': 'Event Sourcing Only',
                'correct_option': 'A',
            },
            {
                'prompt': 'Which file maps URL paths to Django view functions?',
                'option_a': 'models.py',
                'option_b': 'urls.py',
                'option_c': 'wsgi.py',
                'option_d': 'admin.py',
                'correct_option': 'B',
            },
            {
                'prompt': 'Which template tag prevents Cross-Site Request Forgery in Django POST forms?',
                'option_a': '{% auth_token %}',
                'option_b': '{% session_key %}',
                'option_c': '{% csrf_token %}',
                'option_d': '{% form_guard %}',
                'correct_option': 'C',
            },
            {
                'prompt': 'Which Django decorator restricts a view so only logged-in users can open it?',
                'option_a': '@login_required',
                'option_b': '@session_only',
                'option_c': '@require_auth',
                'option_d': '@authenticated_view',
                'correct_option': 'A',
            },
            {
                'prompt': 'Which command applies pending database migrations in Django?',
                'option_a': 'python manage.py sync',
                'option_b': 'python manage.py migrate',
                'option_c': 'python manage.py runserver',
                'option_d': 'python manage.py builddb',
                'correct_option': 'B',
            },
        ],
    },
]


def _upsert_user(username: str, password: str, full_name: str, role: str) -> User:
    """Creates or updates a user with the requested role profile."""
    first_name, _, last_name = full_name.partition(' ')
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            'first_name': first_name,
            'last_name': last_name,
            'is_staff': role == UserProfile.ROLE_TEACHER,
        },
    )
    user.first_name = first_name
    user.last_name = last_name
    user.is_staff = role == UserProfile.ROLE_TEACHER
    if created:
        user.set_password(password)
    user.save()

    UserProfile.objects.update_or_create(
        user=user,
        defaults={'role': role},
    )
    reset_login_tracker(username)
    return user


class Command(BaseCommand):
    help = 'Seeds demo teacher/student accounts, sample quizzes, and initial attempts.'

    def handle(self, *args, **options):
        _upsert_user('teacher1', 'Teach@123', 'Kavita Rao', UserProfile.ROLE_TEACHER)
        student1 = _upsert_user('student1', 'Study@123', 'Aarav Sharma', UserProfile.ROLE_STUDENT)
        student2 = _upsert_user('student2', 'Study@123', 'Priya Nair', UserProfile.ROLE_STUDENT)
        student3 = _upsert_user('student3', 'Study@123', 'Rohan Verma', UserProfile.ROLE_STUDENT)

        seeded_quizzes = []
        for quiz_spec in QUIZ_SEED_DATA:
            quiz, _ = Quiz.objects.get_or_create(
                title=quiz_spec['title'],
                defaults={'description': quiz_spec['description']},
            )
            if quiz.description != quiz_spec['description']:
                quiz.description = quiz_spec['description']
                quiz.save(update_fields=['description'])

            if quiz.questions.count() == 0:
                Question.objects.bulk_create([
                    Question(
                        quiz=quiz,
                        order=idx,
                        prompt=q['prompt'],
                        option_a=q['option_a'],
                        option_b=q['option_b'],
                        option_c=q['option_c'],
                        option_d=q['option_d'],
                        correct_option=q['correct_option'],
                    )
                    for idx, q in enumerate(quiz_spec['questions'], start=1)
                ])
            seeded_quizzes.append(quiz)

        # Seed realistic sample attempts only when absent so reruns stay idempotent
        python_quiz, ds_quiz, django_quiz = seeded_quizzes

        if not QuizAttempt.objects.filter(student=student1, quiz=python_quiz).exists():
            questions = list(python_quiz.questions.order_by('order'))
            # 4 correct, 1 wrong -> 15/20 (75% -> Grade B)
            save_quiz_attempt(student1, python_quiz, {
                questions[0].id: questions[0].correct_option,
                questions[1].id: questions[1].correct_option,
                questions[2].id: questions[2].correct_option,
                questions[3].id: questions[3].correct_option,
                questions[4].id: 'A',
            })

        if not QuizAttempt.objects.filter(student=student2, quiz=python_quiz).exists():
            questions = list(python_quiz.questions.order_by('order'))
            # 5 correct -> 20/20 (100% -> Grade A)
            save_quiz_attempt(student2, python_quiz, {
                q.id: q.correct_option for q in questions
            })

        if not QuizAttempt.objects.filter(student=student2, quiz=ds_quiz).exists():
            questions = list(ds_quiz.questions.order_by('order'))
            # 3 correct, 1 wrong, 1 unanswered -> 11/20 (55% -> Grade C)
            save_quiz_attempt(student2, ds_quiz, {
                questions[0].id: questions[0].correct_option,
                questions[1].id: questions[1].correct_option,
                questions[2].id: questions[2].correct_option,
                questions[3].id: 'D',
                questions[4].id: '',
            })

        if not QuizAttempt.objects.filter(student=student3, quiz=django_quiz).exists():
            questions = list(django_quiz.questions.order_by('order'))
            # 1 correct, 3 wrong, 1 unanswered -> 1/20 (5% -> Fail)
            save_quiz_attempt(student3, django_quiz, {
                questions[0].id: questions[0].correct_option,
                questions[1].id: 'D',
                questions[2].id: 'A',
                questions[3].id: 'D',
                questions[4].id: '',
            })

        self.stdout.write(self.style.SUCCESS('Seeded demo accounts, 3 quizzes, and sample attempts.'))

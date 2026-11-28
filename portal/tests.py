"""
Automated tests covering authentication, lockout, quiz attempts,
scoring/grading rules, dashboards, and student/teacher role isolation.
"""

from django.contrib.auth.models import User
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from portal.models import LoginTracker, Question, Quiz, QuizAttempt, UserProfile
from portal.services import calculate_grade, evaluate_quiz_submission


class QuizPortalTests(TestCase):
    """End-to-end tests for all Online Quiz Portal functional requirements."""

    def setUp(self):
        self.teacher = User.objects.create_user(
            username='teacher1',
            password='TeachPassword1',
            first_name='Kavita',
            last_name='Rao',
            is_staff=True,
        )
        UserProfile.objects.create(user=self.teacher, role=UserProfile.ROLE_TEACHER)

        self.student = User.objects.create_user(
            username='student1',
            password='StudyPassword1',
            first_name='Aarav',
            last_name='Sharma',
        )
        UserProfile.objects.create(user=self.student, role=UserProfile.ROLE_STUDENT)

        self.other_student = User.objects.create_user(
            username='student2',
            password='StudyPassword2',
            first_name='Priya',
            last_name='Nair',
        )
        UserProfile.objects.create(user=self.other_student, role=UserProfile.ROLE_STUDENT)

        self.quiz = Quiz.objects.create(
            title='Python Core Quiz',
            description='Five foundational Python questions.',
        )
        self.questions = [
            Question.objects.create(
                quiz=self.quiz,
                order=idx,
                prompt=f'Question {idx}',
                option_a='Alpha',
                option_b='Beta',
                option_c='Gamma',
                option_d='Delta',
                correct_option='A',
            )
            for idx in range(1, 6)
        ]

    def test_unauthenticated_users_cannot_open_protected_pages(self):
        protected_urls = [
            reverse('quiz_list'),
            reverse('attempt_quiz', args=[self.quiz.id]),
            reverse('quiz_result', args=[self.quiz.id]),
            reverse('student_dashboard'),
            reverse('teacher_dashboard'),
        ]
        for url in protected_urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('login'), response.url)

    def test_login_blocks_after_three_failed_attempts_even_with_correct_password(self):
        login_url = reverse('login')

        resp1 = self.client.post(login_url, {'username': 'student1', 'password': 'wrong'})
        self.assertContains(resp1, '2 attempt(s) remaining')

        resp2 = self.client.post(login_url, {'username': 'student1', 'password': 'wrong'})
        self.assertContains(resp2, '1 attempt(s) remaining')

        resp3 = self.client.post(login_url, {'username': 'student1', 'password': 'wrong'})
        self.assertContains(resp3, 'Login blocked')

        tracker = LoginTracker.objects.get(username_key='student1')
        self.assertTrue(tracker.is_locked)
        self.assertEqual(tracker.failed_attempts, 3)

        # Correct password must remain blocked once locked
        resp4 = self.client.post(login_url, {'username': 'student1', 'password': 'StudyPassword1'})
        self.assertContains(resp4, 'Login blocked')
        self.assertFalse(resp4.wsgi_request.user.is_authenticated)

    def test_successful_login_resets_failed_attempts_and_logout_ends_session(self):
        login_url = reverse('login')
        self.client.post(login_url, {'username': 'student1', 'password': 'wrong'})

        ok_resp = self.client.post(login_url, {'username': 'student1', 'password': 'StudyPassword1'})
        self.assertRedirects(ok_resp, reverse('quiz_list'), fetch_redirect_response=False)

        tracker = LoginTracker.objects.get(username_key='student1')
        self.assertEqual(tracker.failed_attempts, 0)
        self.assertFalse(tracker.is_locked)

        logout_resp = self.client.post(reverse('logout'))
        self.assertRedirects(logout_resp, reverse('login'))

        after_logout = self.client.get(reverse('quiz_list'))
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn(reverse('login'), after_logout.url)

    def test_cannot_submit_quiz_with_all_questions_unanswered(self):
        self.client.login(username='student1', password='StudyPassword1')
        response = self.client.post(reverse('attempt_quiz', args=[self.quiz.id]), {})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Cannot submit quiz: please answer at least one question')
        self.assertEqual(QuizAttempt.objects.count(), 0)

    def test_scoring_rules_grade_boundaries_and_floor_at_zero(self):
        # 3 correct (+12), 1 wrong (-1), 1 unanswered (0) => 11/20 = 55% => Grade C
        eval_c = evaluate_quiz_submission(self.quiz, {
            self.questions[0].id: 'A',
            self.questions[1].id: 'A',
            self.questions[2].id: 'A',
            self.questions[3].id: 'B',
            self.questions[4].id: '',
        })
        self.assertEqual(eval_c['score'], 11)
        self.assertEqual(eval_c['max_marks'], 20)
        self.assertEqual(float(eval_c['percentage']), 55.0)
        self.assertEqual(eval_c['grade'], 'C')

        # 0 correct, 4 wrong (-4), 1 unanswered => floored at 0 (never negative)
        eval_neg = evaluate_quiz_submission(self.quiz, {
            self.questions[0].id: 'B',
            self.questions[1].id: 'C',
            self.questions[2].id: 'D',
            self.questions[3].id: 'B',
            self.questions[4].id: '',
        })
        self.assertEqual(eval_neg['score'], 0)
        self.assertEqual(eval_neg['grade'], 'Fail')

        # Exact grade boundary checks
        self.assertEqual(calculate_grade(80), 'A')
        self.assertEqual(calculate_grade(79.99), 'B')
        self.assertEqual(calculate_grade(60), 'B')
        self.assertEqual(calculate_grade(59.99), 'C')
        self.assertEqual(calculate_grade(40), 'C')
        self.assertEqual(calculate_grade(39.99), 'Fail')

    def test_student_can_attempt_quiz_only_once_and_quiz_list_shows_attempted(self):
        self.client.login(username='student1', password='StudyPassword1')

        # Before attempt
        list_before = self.client.get(reverse('quiz_list'))
        self.assertContains(list_before, 'Python Core Quiz')
        self.assertContains(list_before, '20')
        self.assertContains(list_before, 'Not Attempted')

        # First attempt: 4 correct, 1 wrong => 15/20 = 75% => Grade B
        post_data = {
            f'question_{self.questions[0].id}': 'A',
            f'question_{self.questions[1].id}': 'A',
            f'question_{self.questions[2].id}': 'A',
            f'question_{self.questions[3].id}': 'A',
            f'question_{self.questions[4].id}': 'B',
        }
        submit_resp = self.client.post(reverse('attempt_quiz', args=[self.quiz.id]), post_data)
        self.assertRedirects(submit_resp, reverse('quiz_result', args=[self.quiz.id]))

        # Quiz list now shows Attempted
        list_after = self.client.get(reverse('quiz_list'))
        self.assertContains(list_after, 'Attempted')

        # Second attempt is blocked and redirected to saved result
        second_get = self.client.get(reverse('attempt_quiz', args=[self.quiz.id]))
        self.assertRedirects(second_get, reverse('quiz_result', args=[self.quiz.id]))
        self.assertEqual(QuizAttempt.objects.filter(student=self.student, quiz=self.quiz).count(), 1)

        # DB constraint also prevents duplicate attempts
        with self.assertRaises(IntegrityError):
            QuizAttempt.objects.create(
                student=self.student,
                quiz=self.quiz,
                score=20,
                max_marks=20,
                percentage=100,
                grade='A',
            )

    def test_student_dashboard_and_teacher_dashboard_permissions(self):
        # Record one attempt for student1
        self.client.login(username='student1', password='StudyPassword1')
        self.client.post(
            reverse('attempt_quiz', args=[self.quiz.id]),
            {f'question_{q.id}': 'A' for q in self.questions},
        )

        student_dash = self.client.get(reverse('student_dashboard'))
        self.assertContains(student_dash, 'Python Core Quiz')
        self.assertContains(student_dash, '20 / 20')
        self.assertContains(student_dash, 'A')

        # Student cannot open Teacher Dashboard
        forbidden_teacher = self.client.get(reverse('teacher_dashboard'))
        self.assertEqual(forbidden_teacher.status_code, 403)

        # Teacher logs in: can view every student's score, cannot attempt quizzes
        self.client.logout()
        self.client.login(username='teacher1', password='TeachPassword1')

        teacher_dash = self.client.get(reverse('teacher_dashboard'))
        self.assertEqual(teacher_dash.status_code, 200)
        self.assertContains(teacher_dash, 'Aarav Sharma')
        self.assertContains(teacher_dash, 'Priya Nair')
        self.assertContains(teacher_dash, '20/20')
        self.assertContains(teacher_dash, 'Not attempted')

        teacher_attempt_get = self.client.get(reverse('attempt_quiz', args=[self.quiz.id]))
        self.assertEqual(teacher_attempt_get.status_code, 403)
        teacher_attempt_post = self.client.post(
            reverse('attempt_quiz', args=[self.quiz.id]),
            {f'question_{self.questions[0].id}': 'A'},
        )
        self.assertEqual(teacher_attempt_post.status_code, 403)

    def test_teacher_can_unlock_locked_student_account(self):
        login_url = reverse('login')
        for _ in range(3):
            self.client.post(login_url, {'username': 'student2', 'password': 'wrong'})
        self.assertTrue(LoginTracker.objects.get(username_key='student2').is_locked)

        self.client.login(username='teacher1', password='TeachPassword1')
        unlock_resp = self.client.post(reverse('unlock_account'), {'username_key': 'student2'})
        self.assertRedirects(unlock_resp, reverse('teacher_dashboard'))
        self.assertFalse(LoginTracker.objects.get(username_key='student2').is_locked)

        self.client.logout()
        login_resp = self.client.post(login_url, {'username': 'student2', 'password': 'StudyPassword2'})
        self.assertRedirects(login_resp, reverse('quiz_list'))

    def test_student_results_page_and_dashboard_analytics_context(self):
        self.client.login(username='student1', password='StudyPassword1')
        self.client.post(
            reverse('attempt_quiz', args=[self.quiz.id]),
            {f'question_{q.id}': 'A' for q in self.questions},
        )

        dash_resp = self.client.get(reverse('student_dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'Stay on top')
        self.assertContains(dash_resp, 'Top Performing Students')
        self.assertContains(dash_resp, 'Quiz Performance Analytics')
        self.assertEqual(dash_resp.context['overall_grade'], 'A')
        self.assertEqual(dash_resp.context['avg_percentage'], 100.0)
        self.assertEqual(len(dash_resp.context['chart_bars']), 1)

        results_resp = self.client.get(reverse('student_results'))
        self.assertEqual(results_resp.status_code, 200)
        self.assertContains(results_resp, 'My Quiz Results')
        self.assertContains(results_resp, 'Python Core Quiz')

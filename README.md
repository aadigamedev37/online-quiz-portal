# Online Quiz Portal

A clean Django web application for conducting timed multiple-choice quizzes with automatic negative-marked scoring, grade calculation, 3-attempt login lockout, and dedicated Student & Teacher dashboards.

## Key Features
- **Login & Session Security:** Username/password authentication with per-account lockout after 3 consecutive failed attempts, `@login_required` protection across all pages, cache-prevention headers, and full session termination on logout.
- **Quiz Catalog:** Tabular listing showing Quiz Title, Number of Questions, Total Marks (`questions × 4`), and real-time `"Attempted"` status for completed quizzes.
- **Quiz Attempt Validation:** Single-attempt enforcement (at both view and database levels) and server-side validation rejecting submissions where every question is left unanswered. Teachers are blocked from attempting quizzes.
- **Automated Scoring & Grading:**
  - `+4` marks per correct answer
  - `-1` mark per wrong answer
  - `0` marks per unanswered question
  - Minimum score floored at `0` (never negative)
  - Grades: **A** (`>= 80%`), **B** (`60%–79%`), **C** (`40%–59%`), **Fail** (`< 40%`)
- **Role Dashboards:**
  - **Student Dashboard:** Lists all past attempts with score, percentage, grade, and question-by-question review.
  - **Teacher Dashboard:** Matrix of every student's score across each quiz, filterable submissions table, and locked-account unlock controls.

## Architecture
- `quiz_portal/` — Django project settings and root URL routing.
- `portal/models.py` — `UserProfile`, `LoginTracker`, `Quiz`, `Question`, `QuizAttempt`, `QuestionResponse`.
- `portal/services.py` — Pure Python scoring, grading, and login-lockout logic separated from HTTP views.
- `portal/decorators.py` — `student_required` and `teacher_required` access-control decorators.
- `portal/views.py` — Thin view controllers orchestrating requests and rendering templates.
- `portal/templates/portal/` & `portal/static/portal/styles.css` — HTML templates and styling separated from Python logic.

## Quick Start
```bash
cd OnlineQuizPortal
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

## Demo Accounts
| Role | Username | Password |
| :--- | :--- | :--- |
| Teacher | `teacher1` | `Teach@123` |
| Student 1 | `student1` | `Study@123` |
| Student 2 | `student2` | `Study@123` |
| Student 3 | `student3` | `Study@123` |

## Run Automated Tests
```bash
python manage.py test
```

"""
Role-based access control decorators for student and teacher views.
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .services import is_student, is_teacher


def student_required(view_func):
    """Allows only authenticated students; blocks teachers with HTTP 403."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not is_student(request.user):
            return render(
                request,
                'portal/access_denied.html',
                {
                    'error_title': 'Quiz Attempt Restricted',
                    'error_message': 'Teachers cannot attempt quizzes. Use the Teacher Dashboard to monitor student scores.',
                },
                status=403,
            )
        return view_func(request, *args, **kwargs)

    return wrapper


def teacher_required(view_func):
    """Allows only authenticated teachers; blocks students with HTTP 403."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not is_teacher(request.user):
            return render(
                request,
                'portal/access_denied.html',
                {
                    'error_title': 'Teacher Access Only',
                    'error_message': 'You do not have permission to view the Teacher Dashboard.',
                },
                status=403,
            )
        return view_func(request, *args, **kwargs)

    return wrapper

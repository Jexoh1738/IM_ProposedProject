from itertools import groupby

from django.db.models import Subquery

from .models import Answer, Question, SurveyResponse

def answers_with_details(user):
    return (
        Answer.objects
        .filter(response__user=user)
        .select_related("question", "response__survey")
        .order_by("-response__week_start", "response_id", "question_id")
    )


def checkin_history(user):
    rows = answers_with_details(user)
    return [(group[0].response, group) for group in
            (list(g) for _, g in groupby(rows, key=lambda a: a.response_id))]


def checkins_with_reported_discomfort(user):
    yes_answers = (
        Answer.objects
        .filter(question__answer_type=Question.AnswerType.BOOLEAN, value="true")
        .values("response_id")
    )
    return (
        SurveyResponse.objects
        .filter(user=user, id__in=Subquery(yes_answers))
        .select_related("survey")
        .order_by("-week_start")
    )

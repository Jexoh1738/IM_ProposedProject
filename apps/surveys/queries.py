from itertools import groupby

from django.db.models import Subquery

from .models import Answer, Question, SurveyResponse

def answers_with_details(user):
    return (
        Answer.objects
        .filter(response__user=user)
        .select_related("question", "response__survey", "response__visit__facility")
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


def scale_answers(user):
    """
    The user's 1-5 rating answers, oldest check-in first, for the progress chart.

    JOIN across three tables (answer -> question, answer -> check-in):

        SELECT a.value, q.id, q.text, r.id, r.week_start
        FROM surveys_answer a
        INNER JOIN surveys_question       q ON a.question_id = q.id
        INNER JOIN surveys_surveyresponse r ON a.response_id = r.id
        WHERE r.user_id = <user id> AND q.answer_type = 4      -- 4 = rating scale question
        ORDER BY r.week_start, q.id;
    """
    return (
        Answer.objects
        .filter(response__user=user, question__answer_type=Question.AnswerType.SCALE)
        .select_related("question", "response")
        .order_by("response__week_start", "question_id")
    )

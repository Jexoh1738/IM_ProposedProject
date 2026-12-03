"""
Decides whether a finished check-in should gently point the person to support.

Deliberately simple and conservative. It only reads the 1-5 ratings (never the free-text note), and it
never claims to diagnose anything: the page only offers help, it does not label the person.
"""
from .models import Question
from .progress import _describe


def needs_support(answers):
    """True when mood is very low, stress is at its highest, or low mood and high stress come together."""
    ratings = {}
    for a in answers:
        if a.question.answer_type != Question.AnswerType.SCALE:
            continue
        try:
            value = int(a.value)
        except (TypeError, ValueError):
            continue
        if 1 <= value <= 5:
            ratings[_describe(a.question.text, 0)[0]] = value

    mood, stress = ratings.get("Mood"), ratings.get("Stress")
    return bool(
        (mood is not None and mood <= 1)
        or (stress is not None and stress >= 5)
        or (mood is not None and stress is not None and mood <= 2 and stress >= 4)
    )

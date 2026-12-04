"""
Numbers and chart geometry for the Progress page (mood / sleep / stress over the weeks).

Kept free of any HTML so it can be tested directly. The template draws the SVG from these values.
"""
from django.utils import timezone

from apps.facilities.models import CheckupVisit

from .queries import scale_answers

WIDTH, HEIGHT = 640, 300
PAD_LEFT, PAD_RIGHT, PAD_TOP, PAD_BOTTOM = 44, 24, 20, 46
MAX_CHECKINS = 12

# keyword in the question text -> (label, colour, dash pattern, higher_is_better, hint)
KNOWN = [
    ("mood", "Mood", "#1f6b55", "", True, "Higher is better"),
    ("sleep", "Sleep", "#c8921f", "7 5", True, "Higher is better"),
    ("stress", "Stress", "#d97859", "2 5", False, "Lower is calmer"),
]
FALLBACK = [("#5b7f95", ""), ("#8a6fb0", "7 5"), ("#7a8f3c", "2 5")]


def _x(i, n):
    inner = WIDTH - PAD_LEFT - PAD_RIGHT
    return PAD_LEFT + inner / 2 if n == 1 else PAD_LEFT + inner * i / (n - 1)


def _y(value):
    return PAD_TOP + (5 - value) / 4 * (HEIGHT - PAD_TOP - PAD_BOTTOM)


def _describe(question_text, fallback_index):
    lowered = question_text.lower()
    for key, label, color, dash, higher_is_better, hint in KNOWN:
        if key in lowered:
            return label, color, dash, higher_is_better, hint
    color, dash = FALLBACK[fallback_index % len(FALLBACK)]
    return " ".join(question_text.rstrip("?").split()[:3]), color, dash, True, "Higher is better"


def _change_text(change, n_values):
    if n_values < 2:
        return "Check in again to start seeing a trend."
    if change == 0:
        return "Same as your last check-in."
    return f"{'Up' if change > 0 else 'Down'} {abs(change)} from your last check-in."


def _direction(delta, higher_is_better):
    if delta == 0:
        return "about the same", "steady"
    word = f"{'up' if delta > 0 else 'down'} {abs(delta):.1f}"
    return word, ("better" if (delta > 0) == higher_is_better else "worse")


def _checkup_marker_and_summary(user, ids, responses, weeks, metrics):
    """
    Where the user's most recent checkup falls among the charted check-ins, and the average of each
    rating before and since it. Only a comparison of the person's own numbers, never a claim of cause.
    """
    visit = CheckupVisit.objects.filter(user=user).select_related("facility", "category").first()
    if visit is None or not ids:
        return None, None
    submitted = [timezone.localtime(responses[r].submitted_at).date() for r in ids]
    before = [i for i, d in enumerate(submitted) if d < visit.visited_at]
    after = [i for i, d in enumerate(submitted) if d >= visit.visited_at]
    if not before or not after:
        return None, None

    marker = None
    if after[0] == before[-1] + 1:
        marker = {"x": round((weeks[before[-1]]["x"] + weeks[after[0]]["x"]) / 2, 1)}

    rows = []
    for m in metrics:
        b = [m["values"][i] for i in before if m["values"][i] is not None]
        a = [m["values"][i] for i in after if m["values"][i] is not None]
        if not b or not a:
            continue
        avg_b, avg_a = sum(b) / len(b), sum(a) / len(a)
        word, trend = _direction(round(avg_a - avg_b, 1), m["higher_is_better"])
        rows.append({"label": m["label"], "before": round(avg_b, 1), "after": round(avg_a, 1),
                     "word": word, "trend": trend})
    since = {"facility": visit.facility.name, "category": visit.category.name, "date": visit.visited_at,
             "rows": rows, "n_before": len(before), "n_after": len(after)} if rows else None
    return marker, since


def build_progress(user, limit=MAX_CHECKINS):
    rows = list(scale_answers(user))

    responses = {}
    for a in rows:
        responses.setdefault(a.response_id, a.response)
    ids = list(responses)[-limit:]
    index = {rid: i for i, rid in enumerate(ids)}
    n = len(ids)

    weeks = [{"label": f"{responses[r].week_start:%b} {responses[r].week_start.day}",
              "x": round(_x(i, n), 1)} for i, r in enumerate(ids)]

    metrics = {}
    for a in rows:
        if a.response_id not in index:
            continue
        try:
            value = int(a.value)
        except (TypeError, ValueError):
            continue
        if not 1 <= value <= 5:
            continue
        if a.question_id not in metrics:
            label, color, dash, higher_is_better, hint = _describe(a.question.text, len(metrics))
            metrics[a.question_id] = {"label": label, "color": color, "dash": dash, "hint": hint,
                                      "higher_is_better": higher_is_better, "values": [None] * n}
        metrics[a.question_id]["values"][index[a.response_id]] = value

    result = []
    for m in metrics.values():
        present = [(i, v) for i, v in enumerate(m["values"]) if v is not None]
        values_only = [v for _, v in present]
        change = values_only[-1] - values_only[-2] if len(values_only) >= 2 else 0

        segments, run = [], []                       # a gap (missing answer) breaks the line
        for i, v in enumerate(m["values"]):
            if v is None:
                if len(run) > 1:
                    segments.append(" ".join(run))
                run = []
            else:
                run.append(f"{_x(i, n):.1f},{_y(v):.1f}")
        if len(run) > 1:
            segments.append(" ".join(run))

        if len(values_only) < 2 or change == 0:
            trend = "steady"
        else:
            trend = "better" if (change > 0) == m["higher_is_better"] else "worse"

        m.update({
            "latest": values_only[-1], "average": round(sum(values_only) / len(values_only), 1),
            "change": change, "change_text": _change_text(change, len(values_only)), "trend": trend,
            "segments": segments,
            "points": [{"x": round(_x(i, n), 1), "y": round(_y(v), 1), "value": v, "week": weeks[i]["label"]}
                       for i, v in present],
        })
        result.append(m)

    marker, since = _checkup_marker_and_summary(user, ids, responses, weeks, result)

    show_every_label = n <= 6
    return {
        "marker": marker, "since": since, "top": PAD_TOP,
        "n": n, "metrics": result, "weeks": weeks,
        "table": [{"label": weeks[i]["label"], "values": [m["values"][i] for m in result]} for i in range(n)],
        "grid": [{"value": v, "y": round(_y(v), 1), "text_y": round(_y(v) + 4, 1)} for v in range(1, 6)],
        "label_x": PAD_LEFT - 12,
        "x_labels": [{**w, "show": show_every_label or (n - 1 - i) % 2 == 0} for i, w in enumerate(weeks)],
        "width": WIDTH, "height": HEIGHT, "left": PAD_LEFT, "right": WIDTH - PAD_RIGHT,
        "bottom": HEIGHT - PAD_BOTTOM, "label_y": HEIGHT - PAD_BOTTOM + 22,
    }

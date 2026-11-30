from django.contrib import admin

from .models import Answer, Question, Survey, SurveyResponse


class AnswerInline(admin.TabularInline):
    """Answers of one check-in. The add form shows 5 empty rows (one per survey question)."""
    model = Answer
    fields = ("question", "value")

    def get_extra(self, request, obj=None, **kwargs):
        return 5 if obj is None else 0


@admin.register(SurveyResponse)
class SurveyResponseAdmin(admin.ModelAdmin):
    list_display = ("user", "survey", "week_start", "submitted_at")
    list_filter = ("survey", "week_start")
    inlines = [AnswerInline]


admin.site.register(Survey)
admin.site.register(Question)

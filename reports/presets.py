from datetime import timedelta
from django.utils import timezone

def resolve_preset_dates(preset):
    today=timezone.localdate();kind=preset.date_range_type
    if kind=="custom":return preset.date_from,preset.date_to
    if kind=="today":return today,today
    if kind=="yesterday":day=today-timedelta(days=1);return day,day
    if kind=="this_week":return today-timedelta(days=today.weekday()),today
    if kind=="this_month":return today.replace(day=1),today
    if kind=="last_month":
        end=today.replace(day=1)-timedelta(days=1);return end.replace(day=1),end
    if kind=="this_year":return today.replace(month=1,day=1),today
    if kind=="all_time":return None,None
    return preset.date_from,preset.date_to

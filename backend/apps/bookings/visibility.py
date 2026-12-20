from .models import DashboardRecordVisibility


def hidden_record_ids(user, record_type):
    """Return IDs hidden only from the requesting user's dashboard."""
    return DashboardRecordVisibility.objects.filter(
        user=user,
        record_type=record_type,
    ).values_list("record_id", flat=True)

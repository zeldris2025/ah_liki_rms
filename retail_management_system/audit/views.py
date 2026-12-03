"""The Audit Log page: every add, change and delete, when, and by whom. Managers only, and read-only: entries
can only be deleted by a superuser, in the admin panel."""
import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.utils import timezone

from shops.access import MANAGER, deny, roles_of

from .models import AuditEntry


def _local_day(value, tz):
    """'2026-12-04' → the start of that day in the office's time zone, or None."""
    try:
        return timezone.make_aware(datetime.datetime.combine(datetime.date.fromisoformat(value), datetime.time.min), tz)
    except ValueError:
        return None


@login_required(login_url='login')
def audit_log(request):
    """?q= search, ?action=added|changed|deleted, ?who=username, ?what=content type id, ?start= / ?end= dates."""
    if MANAGER not in roles_of(request.user):
        return deny(request, 'the audit log')
    tz = ZoneInfo(settings.CAR_TIME_ZONE)   # the office's clock (Samoa)
    f = {k: request.GET.get(k, '').strip() for k in ('q', 'action', 'who', 'what', 'start', 'end')}
    entries = AuditEntry.objects.select_related('content_type')
    if f['q']:
        entries = entries.filter(Q(object_repr__icontains=f['q']) | Q(username__icontains=f['q']) |
                                 Q(path__icontains=f['q']) | Q(object_id=f['q']))
    if f['action'] in dict(AuditEntry.ACTIONS):
        entries = entries.filter(action=f['action'])
    if f['who']:
        entries = entries.filter(username=f['who'])
    if f['what'].isdigit():
        entries = entries.filter(content_type_id=int(f['what']))
    start, end = _local_day(f['start'], tz), _local_day(f['end'], tz)
    if start:
        entries = entries.filter(at__gte=start)
    if end:
        entries = entries.filter(at__lt=end + datetime.timedelta(days=1))   # the whole of the end day

    page = Paginator(entries, 50).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    # The dropdowns only offer people and kinds of item that are in the log
    kinds = []
    for ct in ContentType.objects.filter(pk__in=AuditEntry.objects.values('content_type').distinct()):
        model = ct.model_class()
        kinds.append((ct.pk, model._meta.verbose_name.capitalize() if model else ct.model))
    return render(request, 'audit/log.html', {
        'page_obj': page, 'f': f, 'query': params.urlencode(), 'tz': settings.CAR_TIME_ZONE,
        'actions': AuditEntry.ACTIONS, 'total': AuditEntry.objects.count(),
        'people': AuditEntry.objects.order_by('username').values_list('username', flat=True).distinct(),
        'kinds': sorted(kinds, key=lambda k: k[1]),
        'is_filtered': any(f.values()),
    })

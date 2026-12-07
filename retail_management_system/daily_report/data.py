"""Everything the daily report shows, for one office day: this month's sales and forecast for each corporate stream
and each site, the social numbers, and the Product Sales quick links (pinned products and product groups).

The forecast is the one the Analytics page's target check uses (shops.analytics): sales so far over the trading days
they cover (Monday to Saturday, up to the day of the latest upload), carried over every trading day in the month.
A forecast at or above target is "On track", at 90–99% "Almost there", lower "Needs a boost".
"""
import calendar
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Max, Sum
from django.utils import timezone

from shops import analytics, corporate, product_sales, sites
from shops.models import MonthlySales, ProductSales, Site, SiteSales, SiteTarget
from social.models import SocialCount
from social.views import COMPANY_COLORS, COMPANY_NAMES

NO_DATA = ('nodata', 'No figures yet')
# Statuses that count as "will meet the target"
MEETING = ('reached', 'on')


def office_tz():
    return ZoneInfo(settings.CAR_TIME_ZONE)


def office_now():
    return timezone.localtime(timezone=office_tz())


def coverage(last_updated, month, today):
    """(trading days the month's figures cover, trading days in the month, the day they run to), like
    shops.analytics.days_covered but for any upload and in office time. None runs to: nothing uploaded yet."""
    days = analytics.days_in(month)
    end = date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])
    if last_updated is None:
        return 0, days, None
    if today > end:
        return days, days, end
    as_of = min(max(timezone.localtime(last_updated, office_tz()).date(), month), today)
    return analytics.trading_days(month, as_of.day), days, as_of


def forecast(actual, target, covered, days, uploaded=True):
    """Sales so far, the month-end forecast and how both compare with the target."""
    actual = float(actual or 0)
    target = float(target) if target else None
    projected = actual / covered * days if covered and covered < days else actual
    goal = analytics._goal(actual, target, projected, covered, days)
    if not uploaded:   # nothing to forecast from yet
        goal['status'], goal['status_label'] = NO_DATA
        goal['pct_projected'] = goal['needed_per_day'] = None
    if goal['status'] == 'missed':
        goal['status_label'] = 'Missed target'
    return {'actual': actual, 'target': target, 'projected': projected, **goal}


def _floats(values):
    return [float(v) if v is not None else None for v in values]


def _counts(rows):
    targeted = [r for r in rows if r['target']]
    return {'targeted': len(targeted), 'meeting': sum(1 for r in targeted if r['status'] in MEETING),
            'risk': sum(1 for r in targeted if r['status'] == 'risk'),
            'behind': sum(1 for r in targeted if r['status'] in ('off', 'missed'))}


# ── Corporate sales ─────────────────────────────────────────────────────────────

def corporate_section(month, today):
    uploaded = MonthlySales.objects.filter(month=month).exists()
    last = MonthlySales.objects.filter(month=month).aggregate(u=Max('updated_at'))['u']
    covered, days, as_of = coverage(last, month, today)
    a = analytics.month_analysis(month, today)
    year = corporate.year_summary(month.year, today)[0]
    ytd = {s['key']: s for s in year}
    combined = corporate.combined_summary(year)

    rows = []
    for s in a['streams']:
        y = ytd.get(s['key'], {})
        rows.append({'name': s['name'], 'color': s['color'], 'sub': ', '.join(s['streams']),
                     'clients': s['clients'], 'active': s['active'],
                     'ytd_actual': float(y.get('ytd_actual_on_target') or 0) if y.get('ytd_target') else float(y.get('ytd_actual') or 0),
                     'ytd_target': float(y['ytd_target']) if y.get('ytd_target') else None,
                     'ytd_pct': y.get('ytd_pct'),
                     'last_year': s['financial'],
                     **forecast(s['actual'], s['target'], covered, days, uploaded)})
    total = forecast(sum(r['actual'] for r in rows), sum(r['target'] for r in rows if r['target']) or None,
                     covered, days, uploaded)
    ytd_target = sum(r['ytd_target'] for r in rows if r['ytd_target'])
    ytd_actual = sum(r['ytd_actual'] for r in rows if r['ytd_target'])
    total.update({'name': 'All streams', 'last_year': sum(r['last_year'] or 0 for r in rows) or None,
                  'ytd_actual': ytd_actual, 'ytd_target': ytd_target or None,
                  'ytd_pct': round(ytd_actual / ytd_target * 100) if ytd_target else None})
    return {'rows': rows, 'total': total, 'covered': covered, 'days': days, 'as_of': as_of, 'uploaded': uploaded,
            'counts': _counts(rows), 'top_clients': a['top_clients'][:5], 'quiet_count': a['quiet_count'],
            'chart': {'actual': _floats(combined['actual']), 'target': _floats(combined['target'])},
            'quiet_value': a['quiet_value']}


# ── Sites sales ─────────────────────────────────────────────────────────────────

def sites_section(month, today):
    site_list = list(Site.objects.filter(active=True))
    sales = dict(SiteSales.objects.filter(month=month, site__in=site_list).values('site_id')
                 .annotate(t=Sum('sales')).values_list('site_id', 't'))
    targets = dict(SiteTarget.objects.filter(month=month, site__in=site_list).values_list('site_id', 'amount'))
    last_year = dict(SiteSales.objects.filter(month=date(month.year - 1, month.month, 1), site__in=site_list)
                     .values('site_id').annotate(t=Sum('sales')).values_list('site_id', 't'))
    last = SiteSales.objects.filter(month=month).aggregate(u=Max('updated_at'))['u']
    covered, days, as_of = coverage(last, month, today)
    uploaded = bool(sales)
    summary = sites.year_summary(month.year, today)
    ytd_table = next((t for t in summary['tables'] if t['key'] == 'ytd'), {'rows': []})
    ytd = {r['name']: r for r in ytd_table['rows']}

    rows = []
    for s in site_list:
        y = ytd.get(s.name, {})
        ytd_target = float(y['target']) if y.get('target') else None
        ytd_actual = float(y.get('actual') or 0)
        rows.append({'name': s.name, 'color': s.color, 'sub': '',
                     'last_year': float(last_year[s.id]) if last_year.get(s.id) else None,
                     'ytd_actual': ytd_actual, 'ytd_target': ytd_target,
                     'ytd_pct': round(ytd_actual / ytd_target * 100) if ytd_target else None,
                     **forecast(sales.get(s.id), targets.get(s.id), covered, days, uploaded)})
    total = forecast(sum(r['actual'] for r in rows), sum(r['target'] for r in rows if r['target']) or None,
                     covered, days, uploaded)
    ytd_target = sum(r['ytd_target'] for r in rows if r['ytd_target'])
    ytd_actual = sum(r['ytd_actual'] for r in rows if r['ytd_target'])
    total.update({'name': 'All sites', 'last_year': sum(r['last_year'] or 0 for r in rows) or None,
                  'ytd_actual': ytd_actual, 'ytd_target': ytd_target or None,
                  'ytd_pct': round(ytd_actual / ytd_target * 100) if ytd_target else None})
    chart = summary['chart']

    def month_total(key, i):
        values = [s[key][i] for s in chart['sites'] if s[key][i] is not None]
        return sum(values) if values else None
    return {'rows': rows, 'total': total, 'covered': covered, 'days': days, 'as_of': as_of, 'uploaded': uploaded,
            'counts': _counts(rows), 'has_sites': bool(site_list),
            'chart': {'actual': [month_total('actual', i) for i in range(12)],
                      'target': [month_total('target', i) for i in range(12)]}}


# ── Social numbers ──────────────────────────────────────────────────────────────

def _diff(now, before):
    return now - before if now is not None and before is not None else None


def social_section(month, today):
    grouped = {}
    for c in SocialCount.objects.filter(date__lte=today).order_by('-date'):
        grouped.setdefault(c.company, []).append(c)
    rows = []
    for key, name in COMPANY_NAMES.items():
        counts = grouped.get(key, [])
        now = counts[0] if counts else None
        before = counts[1] if len(counts) > 1 else None
        # the month's starting point: the last count before the month began (or its first count, if none)
        base = next((c for c in counts if c.date < month), None) or next((c for c in reversed(counts) if c.date >= month), None)
        row = {'key': key, 'name': name, 'color': COMPANY_COLORS[key][0], 'date': now.date if now else None,
               'platforms': {}}
        for p in ('facebook', 'instagram'):
            value = getattr(now, p) if now else None
            row['platforms'][p] = {'value': value,
                                   'change': _diff(value, getattr(before, p)) if before else None,
                                   'month': _diff(value, getattr(base, p)) if base and base is not now else None}

        def add(field):
            vals = [row['platforms'][p][field] for p in ('facebook', 'instagram')]
            return None if all(v is None for v in vals) else sum(v or 0 for v in vals)
        row['total'], row['change'], row['month_change'] = add('value'), add('change'), add('month')
        rows.append(row)

    def add_all(field):
        vals = [r[field] for r in rows if r[field] is not None]
        return sum(vals) if vals else None
    dates = [r['date'] for r in rows if r['date']]
    platform_totals = {p: add_all_platform(rows, p) for p in ('facebook', 'instagram')}
    return {'rows': rows, 'total': add_all('total'), 'change': add_all('change'), 'month_change': add_all('month_change'),
            'latest': max(dates) if dates else None, 'platforms': platform_totals}


def add_all_platform(rows, platform):
    vals = [r['platforms'][platform]['value'] for r in rows if r['platforms'][platform]['value'] is not None]
    return sum(vals) if vals else None


# ── Product Sales quick links ───────────────────────────────────────────────────

def products_section(month, today):
    """The pinned products and product groups on Product Sales: this month's sales against their target (set by
    hand on Product Sales, otherwise the same month last year), with the month-end forecast."""
    i = month.month - 1
    links = product_sales.sort_quick_links(product_sales.group_links(month.year, month.year - 1, i),
                                           product_sales.quick_links(month.year, month.year - 1, i))
    uploaded = ProductSales.objects.filter(month=month).exists()
    last = ProductSales.objects.filter(month=month).aggregate(u=Max('updated_at'))['u']
    covered, days, as_of = coverage(last, month, today)
    rows = []
    for q in links:
        if q['kind'] == 'group':
            sub = f"Group of {q['products']} product{'s' if q['products'] != 1 else ''}"
        else:
            sub = q['code']
        rows.append({'name': q['name'], 'kind': q['kind'], 'sub': sub, 'manual_target': q['manual_target'],
                     'growth': q['growth'],
                     **forecast(q['month_sales'], q['target'], covered, days, uploaded)})
    # furthest below target first, then the ones on track, then those without a target
    order = {'off': 0, 'missed': 0, 'risk': 1, 'nodata': 2, 'on': 3, 'reached': 4, 'none': 5}
    rows.sort(key=lambda r: (order.get(r['status'], 5), r['pct_projected'] if r['pct_projected'] is not None else 0,
                             r['name'].lower()))
    return {'rows': rows, 'covered': covered, 'days': days, 'as_of': as_of, 'uploaded': uploaded,
            'counts': _counts(rows)}


# ── The whole report ────────────────────────────────────────────────────────────

def build(today=None):
    """The report for an office day (today in Samoa by default): figures for the month that day falls in."""
    now = office_now()
    today = today or now.date()
    month = today.replace(day=1)
    generated = now if now.date() == today else datetime.combine(today, time(7, 0), office_tz())
    return {
        'today': today, 'month': month, 'month_label': f'{month:%B %Y}', 'generated': generated,
        'trading_days': analytics.days_in(month), 'days_done': analytics.trading_days(month, today.day),
        'corporate': corporate_section(month, today),
        'sites': sites_section(month, today),
        'social': social_section(month, today),
        'products': products_section(month, today),
    }

"""The executive dashboard's figures: everything comes from the database, worked out by the same code the
Corporate Sales, Analytics and Sites pages use, so the dashboard can never disagree with them.

- Year to date, targets and last year: corporate.year_summary() and corporate.combined_summary()
  (Financial Target = the same months last year; Commercial Target = the saved monthly target; year to date only
  counts months that have a target, like the rep cards).
- The month panel and its projection: analytics.month_analysis() (average per trading day, Monday to Saturday).
  A projection is never shown as a sale: it is labelled as one everywhere it appears.
- Our sites: sites.year_summary().

Each section is only worked out for people whose access level opens that area (request.blocked_areas), and a rep
linked to a Sales Rep record only gets their own stream, as on Corporate Sales.
"""
from datetime import date

from django.db.models import Count, Q, Sum

from . import analytics, corporate, sites
from .models import CustomerProductSales, MonthlySales, Promotion, Shop, Sponsorship, Survey, SurveyResponse


def _f(v):
    return float(v) if v is not None else None


def _pct(new, old):
    return round((new - old) / old * 100, 1) if old else None


def _months_back(month, n):
    return analytics.add_months(month, -n)


def year_choices(today=None):
    today = today or date.today()
    return list(range(today.year, today.year - 4, -1))


def corporate_section(request, year, stream='', month=None, today=None):
    """Corporate sales for the reps this person may see. Returns None when Corporate Sales is closed to them."""
    if 'corporate_sales' in getattr(request, 'blocked_areas', set()):
        return None
    today = today or date.today()
    own = corporate.own_rep_key(request.user)
    everyone, _ = corporate.year_summary(year, today)
    reps = [m for m in everyone if m['key'] == own] if own else everyone
    picked = ''
    if not own and stream and any(m['key'] == stream for m in everyone):
        reps, picked = [m for m in everyone if m['key'] == stream], stream
    if not reps:
        return {'empty': True, 'own': own, 'stream': picked, 'reps': [], 'all_reps': [] if own else everyone}

    combined = corporate.combined_summary(reps)
    ytd_table = next((t for t in combined['tables'] if t['key'] == 'ytd'), None)
    ids = [pk for m in reps for pk in m['client_ids']]

    # Year to date: every month that has started; against target: only the months with one (like the rep cards)
    ytd_actual = sum(m['ytd_actual'] for m in reps)
    targeted = [m for m in reps if m['ytd_target']]
    ytd_target = sum(m['ytd_target'] for m in targeted)
    ytd_on_target = sum(m['ytd_actual_on_target'] for m in targeted)
    ytd_previous_all = sum(sum(v or 0 for v in m['previous'][:max(m['month_index'] + 1, 0)]) for m in reps)

    # The month panel: the latest month with uploaded sales (or the one picked), never after this month
    months = analytics.available_months(today)
    if month not in months:
        month = months[0] if months else None
    month_block = None
    if month:
        data = analytics.month_analysis(month, today)
        keys = {m['key'] for m in reps}
        if len(keys) == len(everyone) and not own and not picked:
            fig = data['corporate']
        else:
            fig = next((s for s in data['streams'] if s['key'] in keys), data['corporate'])
        prev, last_year = _months_back(month, 1), date(month.year - 1, month.month, 1)
        totals = dict(MonthlySales.objects.filter(shop_id__in=ids, month__in=[month, prev, last_year])
                      .values_list('month').annotate(t=Sum('sales')))
        # the 13 months to this one, for the trend line; months with no upload are gaps, not zeros
        span = [_months_back(month, i) for i in range(12, -1, -1)]
        trend = dict(MonthlySales.objects.filter(shop_id__in=ids, month__gte=span[0], month__lte=month)
                     .values_list('month').annotate(t=Sum('sales')))
        month_block = {
            'month': month, 'months': months[:24], 'prev': prev, 'last_year': last_year,
            'actual': fig['actual'], 'prev_total': _f(totals.get(prev)), 'ly_total': _f(totals.get(last_year)),
            'vs_prev': _pct(fig['actual'], _f(totals.get(prev))) if totals.get(prev) else None,
            'vs_ly': _pct(fig['actual'], _f(totals.get(last_year))) if totals.get(last_year) else None,
            'in_progress': data['in_progress'], 'covered': data['covered'], 'days': data['days'],
            'days_left': data['days_left'], 'as_of': data['as_of'],
            'per_day': fig['per_day'], 'projected': fig['projected'],
            'target': fig['target'], 'financial': fig['financial'],
            'status': fig['status'], 'status_label': fig['status_label'], 'status_detail': fig['status_detail'],
            'pct_so_far': fig['pct_so_far'], 'pct_projected': fig['pct_projected'],
            'needed_per_day': fig['needed_per_day'],
            'fin': fig['goals'][1],
            'trend': {'labels': [f'{corporate.MONTH_LABELS[m.month - 1]} {m:%y}' for m in span],
                      'values': [_f(trend.get(m)) for m in span]},
        }

    top_clients = list(MonthlySales.objects.filter(shop_id__in=ids, month__year=year)
                       .values('shop_id', 'shop__name', 'shop__customer_type')
                       .annotate(total=Sum('sales')).order_by('-total')[:10])
    total_year = sum(m['ytd_actual'] for m in reps) or 0
    streams = []
    for m in reps:
        share = round(m['ytd_actual'] / total_year * 100, 1) if total_year else None
        streams.append({
            'key': m['key'], 'name': m['name'], 'color': m['color'], 'streams': m['streams'],
            'ytd_actual': _f(m['ytd_actual']), 'ytd_target': _f(m['ytd_target']) or None,
            'ytd_pct': m['ytd_pct'], 'ytd_previous': _f(m['ytd_previous']), 'share': share,
            'month_label': m['month_label'], 'month_pct': m['month_pct'], 'client_count': m['client_count'],
            'bar': min(m['ytd_pct'] or 0, 130) / 1.3 if m['ytd_pct'] is not None else None,
        })

    return {
        'empty': False, 'own': own, 'stream': picked, 'reps': reps, 'all_reps': [] if own else everyone,
        'year': year, 'ytd_months': reps[0]['ytd_months'],
        'ytd_actual': ytd_actual, 'ytd_previous_all': ytd_previous_all,
        'ytd_target': ytd_target or None, 'ytd_on_target': ytd_on_target,
        'ytd_pct': round(ytd_on_target / ytd_target * 100) if ytd_target else None,
        'ytd_variance': (ytd_on_target - ytd_target) if ytd_target else None,
        # the months the target and last-year comparisons cover (only months with a target, when any have one)
        'target_months': corporate.month_span(sorted({i for m in targeted for i in range(max(m['month_index'] + 1, 0))
                                                      if m['target'][i] is not None})),
        # the All table's growth figure: actual against the Financial Target (last year's same months)
        'growth_pct': ytd_table['total']['fin_variance_pct'] if ytd_table else None,
        'growth_variance': ytd_table['total']['fin_variance'] if ytd_table else None,
        'client_count': combined['client_count'],
        'streams': streams,
        'top_clients': [{'id': r['shop_id'], 'name': r['shop__name'], 'type': r['shop__customer_type'],
                         'total': float(r['total'])} for r in top_clients],
        'top_products': corporate.top_products(ids, year),
        'month': month_block,
        'chart': {'labels': corporate.MONTH_LABELS,
                  'actual': [_f(v) for v in combined['actual']],
                  'target': [_f(v) for v in combined['target']],
                  'previous': [_f(v) for v in combined['previous']],
                  'current': (today.month - 1) if year == today.year else -1,
                  'streams': [{'name': s['name'], 'color': s['color'], 'value': s['ytd_actual'] or 0} for s in streams]},
    }


def sites_section(request, year, today=None):
    """Our own sites' year to date against target, for those who see every stream on Corporate Sales."""
    if 'corporate_sales' in getattr(request, 'blocked_areas', set()) or corporate.own_rep_key(request.user):
        return None
    data = sites.year_summary(year, today)
    if not data['has_data']:
        return None
    ytd = next((t for t in data['tables'] if t['key'] == 'ytd'), None)
    if not ytd:
        return None
    top = max([r['actual'] for r in ytd['rows']] + [r['target'] or 0 for r in ytd['rows']] + [1])
    rows = [{**r, 'pct': round(r['actual'] / r['target'] * 100) if r['target'] else None,
             'bar': float(r['actual'] / top * 100), 'mark': float(r['target'] / top * 100) if r['target'] else None}
            for r in ytd['rows']]
    return {'label': ytd['label'], 'rows': rows, 'total': ytd['total']}


def marketing_section(request):
    blocked = getattr(request, 'blocked_areas', set())
    out = {}
    if 'sponsorships' not in blocked:
        by_status = {r['status']: r for r in Sponsorship.objects.values('status')
                     .annotate(n=Count('id'), value=Sum('value'))}
        by_type = {r['sponsorship_type']: float(r['value'] or 0) for r in Sponsorship.objects.filter(status='Active')
                   .values('sponsorship_type').annotate(value=Sum('value'))}
        out['sponsorships'] = {
            'statuses': [{'key': k, 'n': by_status.get(k, {}).get('n', 0), 'value': _f(by_status.get(k, {}).get('value')) or 0}
                         for k, _ in Sponsorship.STATUS_CHOICES],
            'cash': by_type.get('Cash Value', 0), 'in_kind': by_type.get('In-Kind Value', 0),
            'total': Sponsorship.objects.count(),
        }
    if 'surveys' not in blocked:
        latest = Survey.objects.annotate(n=Count('responses')).order_by('-created_at').first()
        out['surveys'] = {
            'count': Survey.objects.count(), 'responses': SurveyResponse.objects.count(),
            'products': SurveyResponse.objects.exclude(product='').values('product').distinct().count(),
            'customers': SurveyResponse.objects.exclude(customer='').values('customer').distinct().count(),
            'latest': latest,
        }
    if 'promotions' not in blocked:
        out['promotions'] = {
            'active': Promotion.objects.filter(Promotion.status_q('Active')).count(),
            'upcoming': Promotion.objects.filter(Promotion.status_q('Upcoming')).count(),
            'ended': Promotion.objects.filter(Promotion.status_q('Ended')).count(),
        }
    if 'social' not in blocked:
        from social.models import SocialCount
        from social.views import COMPANY_COLORS, COMPANY_NAMES
        rows, latest_day = [], None
        grouped = {}
        for c in SocialCount.objects.order_by('-date'):
            grouped.setdefault(c.company, []).append(c)
        for key, name in COMPANY_NAMES.items():
            counts = grouped.get(key, [])
            now = counts[0] if counts else None
            before = counts[1] if len(counts) > 1 else None

            def total(c):
                return None if c is None or (c.facebook is None and c.instagram is None) else (c.facebook or 0) + (c.instagram or 0)
            t_now, t_before = total(now), total(before)
            rows.append({'key': key, 'name': name, 'color': COMPANY_COLORS[key][0],
                         'facebook': now.facebook if now else None, 'instagram': now.instagram if now else None,
                         'total': t_now, 'date': now.date if now else None,
                         'change': (t_now - t_before) if t_now is not None and t_before is not None else None})
            if now and (latest_day is None or now.date > latest_day):
                latest_day = now.date
        rows.sort(key=lambda r: -(r['total'] or 0))
        out['social'] = {'rows': rows, 'latest_day': latest_day,
                         'total': sum(r['total'] or 0 for r in rows), 'change': sum(r['change'] or 0 for r in rows)}
    return out


def fe_section(request):
    """Field operations, for those who open FE Ordering."""
    if 'fe_ordering' in getattr(request, 'blocked_areas', set()):
        return None
    from datetime import timedelta

    from django.utils import timezone

    from fe_orders.models import Issue, Order, OrderItem, Product
    by_status = dict(Order.objects.values_list('status').annotate(n=Count('id')))
    issues = dict(Issue.objects.values_list('status').annotate(n=Count('id')))
    since = timezone.now() - timedelta(days=30)
    top_products = list(OrderItem.objects.filter(order__created_at__gte=since).exclude(order__status='Cancelled')
                        .values('product__name').annotate(units=Sum('quantity')).order_by('-units')[:6])
    failed = Order.objects.filter(Q(telegram_status__startswith='Failed') | Q(whatsapp_status__startswith='Failed')
                                  | Q(email_status__startswith='Failed')).count()
    issue_email_failed = Issue.objects.filter(email_status__startswith='Failed').count()
    return {
        'orders': [{'key': k, 'n': by_status.get(k, 0)} for k, _ in Order.STATUS_CHOICES],
        'order_total': sum(by_status.values()),
        'issues': [{'key': k, 'n': issues.get(k, 0)} for k, _ in Issue.STATUS_CHOICES],
        'open_issues': issues.get('Open', 0) + issues.get('In Progress', 0),
        'top_products': top_products,
        'failed_notifications': failed + issue_email_failed,
        'out_of_stock': Product.objects.filter(available=False).count(),
    }


def clients_section():
    by_island = dict(Shop.objects.values_list('island').annotate(n=Count('id')))
    by_type = list(Shop.objects.exclude(customer_type='').values('customer_type').annotate(n=Count('id')).order_by('-n')[:8])
    programmes = Shop.objects.aggregate(tip_top=Count('id', filter=Q(tip_top=True)),
                                        taula=Count('id', filter=Q(taula_fridge=True)),
                                        talofa=Count('id', filter=Q(talofa_voucher=True)),
                                        faakau=Count('id', filter=Q(faakau_com=True)))
    return {'islands': by_island, 'types': by_type, 'programmes': programmes,
            'with_products': CustomerProductSales.objects.values('shop').distinct().count()}

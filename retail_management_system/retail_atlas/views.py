import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from shops.models import Shop

from .gazetteer import SAVAII_CENTER, UPOLU_CENTER, locate
from .models import SAMOA_BOUNDS, CompanyLocation, ShopLocation


UNASSIGNED = 'Unassigned'


def _shop_payload(shop, details=False):
    """One client on the map. details=True adds what only the office levels may see on a client's page (customer code,
    type and photos); Finance, Social, staff with no access level and field executives get the map as before."""
    loc = getattr(shop, 'atlas_location', None)
    if loc:
        lat, lng, manual = float(loc.latitude), float(loc.longitude), True
    else:
        lat, lng = locate(shop.address) or (None, None)
        manual = False
    return {
        'id':        shop.id,
        'name':      shop.name,
        'address':   shop.address if shop.address and shop.address.lower() != 'n/a' else '',
        'owner':     shop.contact_person if shop.contact_person and shop.contact_person.lower() != 'n/a' else '',
        'phone':     shop.phone if shop.phone and shop.phone.lower() != 'n/a' else '',
        'island':    shop.island,
        'territory': shop.territory or UNASSIGNED,
        'tip_top':   shop.tip_top,
        'taula':     shop.taula_fridge,
        'talofa':    shop.talofa_voucher,
        'faakau':    shop.faakau_com,
        'lat':       lat,
        'lng':       lng,
        'manual':    manual,
        'url':       reverse('shop_detail', args=[shop.id]),
        'pin_url':   reverse('atlas_shop_location', args=[shop.id]),
        **(_details(shop) if details else {}),
    }


def _details(shop):
    photos = list(shop.photos.all())   # prefetched by the page
    return {
        'code':   shop.customer_code or '',
        'type':   shop.customer_type or '',
        'photos': [{'url': p.image.url, 'note': p.note} for p in photos[:4]],
        'photo_count': len(photos),
    }


def _company_payload(user):
    """Our own companies' sites (CompanyLocation, set in the admin), with an admin link for those who may edit."""
    can_edit = user.is_staff and user.has_perm('retail_atlas.change_companylocation')
    kinds = dict(CompanyLocation.KINDS)
    return [{
        'id':       loc.id,
        'company':  loc.company,
        'name':     loc.name,
        'kind':     kinds.get(loc.kind, ''),
        'address':  loc.address,
        'phone':    loc.phone,
        'notes':    loc.notes,
        'lat':      float(loc.latitude),
        'lng':      float(loc.longitude),
        'edit_url': reverse('admin:retail_atlas_companylocation_change', args=[loc.id]) if can_edit else '',
    } for loc in CompanyLocation.objects.filter(is_published=True)]


@login_required(login_url='login')
def atlas(request):
    read_only = any(getattr(request, f, False) for f in ('is_finance', 'is_social', 'is_viewer'))
    details = not read_only and not request.is_fe   # Sales, Marketing and Managers, who can open the client pages
    qs = Shop.objects.select_related('atlas_location').order_by('name')
    if details:
        qs = qs.prefetch_related('photos')
    shops = [_shop_payload(s, details) for s in qs]
    territories = [code for code, _ in Shop.TERRITORY_CHOICES]
    if any(s['territory'] == UNASSIGNED for s in shops):
        territories.append(UNASSIGNED)
    return render(request, 'retail_atlas/atlas.html', {
        'atlas_data': {
            'shops':       shops,
            'companies':   _company_payload(request.user),
            'territories': territories,
            'upolu':       UPOLU_CENTER,
            'savaii':      SAVAII_CENTER,
            'bounds':      SAMOA_BOUNDS,
            'is_fe':       request.is_fe,
            # Finance, Social and staff with no access level look but don't touch
            'read_only':   read_only,
            'details':     details,
            'order_url':   reverse('fe_place_order'),
        },
    })


@login_required(login_url='login')
@require_POST
def shop_location(request, shop_id):
    """Pin a shop to a clicked point (`{"lat", "lng"}`) or drop the pin (`{"reset": true}`)."""
    shop = get_object_or_404(Shop, id=shop_id)
    try:
        body = json.loads(request.body or '{}')
    except ValueError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    if body.get('reset'):
        ShopLocation.objects.filter(shop=shop).delete()
        shop.atlas_location = None
        return JsonResponse(_shop_payload(shop))

    try:
        lat, lng = float(body['lat']), float(body['lng'])
    except (KeyError, TypeError, ValueError):
        return JsonResponse({'error': 'lat and lng are required numbers'}, status=400)
    b = SAMOA_BOUNDS
    if not (b['south'] <= lat <= b['north'] and b['west'] <= lng <= b['east']):
        return JsonResponse({'error': 'That point is outside Samoa'}, status=400)

    loc, _ = ShopLocation.objects.update_or_create(
        shop=shop,
        defaults={'latitude': round(lat, 6), 'longitude': round(lng, 6),
                  'updated_by': request.user.get_username()},
    )
    shop.atlas_location = loc
    return JsonResponse(_shop_payload(shop))

"""Draws the daily report (from daily_report.data.build) as a one-page A4 PDF and as a PNG image of that page.

Designed with Hallmark's rules, kept to the SMS brand (navy, the gold rule, the blue accent, Inter):
- a masthead, then one row of four headline figures parted by hairlines (no cards);
- each sales section is a list of target bars beside the year's monthly columns;
- social followers and the Product Sales quick links sit side by side at the foot;
- one accent (the SMS blue) carries every chart, lighter steps of it for a second series; text stays ink or grey;
- labels in sentence case, two weights of one family, figures in tabular digits;
- a status is a word on a tint, never colour alone and never a dot.

The image is the PDF's page rasterised with pdfium, so the two always match. A long list of quick links can push the
PDF onto a second page; the image then grows to fit.

The fonts are static cuts of the SMS's own Inter (shops/static/vendor/fonts), made once with fontTools, with
tabular digits as the default figures.
"""
import io
import math
import os

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, SimpleDocTemplate, Spacer, Table, TableStyle

from shops.corporate import MONTH_LABELS
from shops.product_sales import short_money

# ── Tokens ──────────────────────────────────────────────────────────────────────

_FONTS = os.path.join(os.path.dirname(__file__), 'fonts')
pdfmetrics.registerFont(TTFont('Inter', os.path.join(_FONTS, 'Inter-Regular.ttf')))
pdfmetrics.registerFont(TTFont('Inter-Bold', os.path.join(_FONTS, 'Inter-Bold.ttf')))
FONT, BOLD = 'Inter', 'Inter-Bold'

HEX = colors.HexColor
NAVY = HEX('#14243A')       # headings
INK = HEX('#172B4D')        # figures and names
INK_2 = HEX('#3B4B66')      # running text
MUTED = HEX('#64748B')      # labels, captions, axes
RULE = HEX('#E3E8F0')       # hairlines
RULE_2 = HEX('#EEF1F6')     # row rules, empty bar tracks
WELL = HEX('#F4F6FA')       # the totals row
GOLD = HEX('#C8A45D')       # the brand's rule under the masthead
ACCENT = HEX('#2457A7')     # the one series a chart argues from
ACCENT_2 = HEX('#9BB5E0')   # a lighter step of it: the forecast, or a second series
STATUS = {   # (word, tint)
    'reached': (HEX('#0B7A6B'), HEX('#E2F5F2')),
    'on':      (HEX('#0B7A6B'), HEX('#E2F5F2')),
    'risk':    (HEX('#8F5D12'), HEX('#FBF1DE')),
    'off':     (HEX('#B02E24'), HEX('#FCEBE9')),
    'missed':  (HEX('#B02E24'), HEX('#FCEBE9')),
    'none':    (MUTED, WELL),
    'nodata':  (MUTED, WELL),
}

MARGIN = 32
WIDTH = A4[0] - 2 * MARGIN - 12   # inside the frame's 6pt padding on each side
GAP = 20                          # between two columns
FOOTER = 30
TALL = 14000                      # the image's first pass lays the page out this tall, then trims it
MAX_PRODUCTS = 6                  # quick links with a target listed, furthest behind first; the rest are counted

# type scale, points
T_TITLE, T_HEAD, T_FIGURE, T_BODY, T_SMALL, T_LABEL = 17, 11, 19, 8, 7.2, 6.6


# ── Formatting ──────────────────────────────────────────────────────────────────

def money(v):
    return 'n/a' if v is None else short_money(v)


def pct(v):
    return 'n/a' if v is None else f'{v}%'


def count(v):
    return 'n/a' if v is None else f'{v:,}'


def signed(v):
    if v is None:
        return 'n/a'
    return f'+{v:,}' if v > 0 else (f'−{abs(v):,}' if v < 0 else '0')   # a true minus sign


def day_label(d):
    return f'{d:%a} {d.day} {d:%b}' if d else ''


def fit(text, width, font=FONT, size=T_BODY):
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + '…', font, size) > width:
        text = text[:-1]
    return text.rstrip() + '…'


# ── Drawing helpers ─────────────────────────────────────────────────────────────

def bar_h(c, x, y, w, h, fill, r=2):
    """A horizontal bar from a zero baseline at x, rounded only at its data end."""
    if w <= 0:
        return
    r = min(r, w / 2, h / 2)
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x + w - r, y)
    p.arcTo(x + w - 2 * r, y, x + w, y + 2 * r, startAng=270, extent=90)
    p.lineTo(x + w, y + h - r)
    p.arcTo(x + w - 2 * r, y + h - 2 * r, x + w, y + h, startAng=0, extent=90)
    p.lineTo(x, y + h)
    p.close()
    c.setFillColor(fill)
    c.drawPath(p, stroke=0, fill=1)


def bar_v(c, x, y, w, h, fill, r=1.5):
    """A column standing on a zero baseline at y, rounded only at its top."""
    if h <= 0:
        return
    r = min(r, w / 2, h / 2)
    p = c.beginPath()
    p.moveTo(x, y)
    p.lineTo(x + w, y)
    p.lineTo(x + w, y + h - r)
    p.arcTo(x + w - 2 * r, y + h - 2 * r, x + w, y + h, startAng=0, extent=90)
    p.lineTo(x + r, y + h)
    p.arcTo(x, y + h - 2 * r, x + 2 * r, y + h, startAng=90, extent=90)
    p.close()
    c.setFillColor(fill)
    c.drawPath(p, stroke=0, fill=1)


def status_word(c, x_right, y, status, label):
    """A status as its word on a tint, right-aligned at x_right. Returns its width."""
    ink, tint = STATUS.get(status, STATUS['none'])
    w = stringWidth(label, BOLD, T_LABEL) + 12
    c.setFillColor(tint)
    c.roundRect(x_right - w, y, w, 12.5, 3, stroke=0, fill=1)
    c.setFillColor(ink)
    c.setFont(BOLD, T_LABEL)
    c.drawString(x_right - w + 6, y + 4, label)
    return w


def legend(c, x, y, items):
    """items: (kind, colour, label), kind 'swatch' or 'tick'; set left to right from (x, y). Returns the end x."""
    c.setFont(FONT, T_LABEL)
    for kind, fill, label in items:
        if kind == 'tick':
            c.setStrokeColor(fill)
            c.setLineWidth(1.3)
            c.line(x + 1, y - 1.5, x + 1, y + 6.5)
            x += 5
        else:
            c.setFillColor(fill)
            c.rect(x, y + 0.5, 9, 5, stroke=0, fill=1)
            x += 12
        c.setFillColor(MUTED)
        c.drawString(x, y, label)
        x += stringWidth(label, FONT, T_LABEL) + 10
    return x


def legend_width(items):
    return sum((5 if kind == 'tick' else 12) + stringWidth(label, FONT, T_LABEL) + 10 for kind, _, label in items) - 10


def rule(c, x1, y, x2, colour=RULE, width=0.6):
    c.setStrokeColor(colour)
    c.setLineWidth(width)
    c.line(x1, y, x2, y)


SALES_LEGEND = [('swatch', ACCENT, 'So far'), ('swatch', ACCENT_2, 'Forecast'), ('tick', NAVY, 'Target')]


# ── Pieces ──────────────────────────────────────────────────────────────────────

_LOGO = {}


def _logo():
    """The Ah Liki logo, made small once so the PDF stays light."""
    if 'img' not in _LOGO:
        path = os.path.join(settings.BASE_DIR, 'shops', 'static', 'imgs', 'ahliki_logo.png')
        try:
            from PIL import Image
            img = Image.open(path).convert('RGBA')
            img.thumbnail((200, 200))
            buf = io.BytesIO()
            img.save(buf, 'PNG')
            buf.seek(0)
            _LOGO['img'] = ImageReader(buf)
        except OSError:
            _LOGO['img'] = None
    return _LOGO['img']


class Masthead(Flowable):
    H = 50

    def __init__(self, report):
        super().__init__()
        self.r = report

    def wrap(self, aw, ah):
        return WIDTH, self.H

    def draw(self):
        c, r = self.canv, self.r
        x = 0
        logo = _logo()
        if logo:
            c.drawImage(logo, 0, 9, width=40, height=37, mask='auto', preserveAspectRatio=True)
            x = 50
        c.setFillColor(MUTED)
        c.setFont(FONT, T_SMALL)
        c.drawString(x, 35, 'Ah Liki Investment Corp')
        c.setFillColor(NAVY)
        c.setFont(BOLD, T_TITLE)
        c.drawString(x, 16, 'Daily management report')
        today = r['today']
        c.setFillColor(INK)
        c.setFont(BOLD, 9)
        c.drawRightString(WIDTH, 30, f'{today:%A} {today.day} {today:%B %Y}')
        c.setFillColor(MUTED)
        c.setFont(FONT, T_SMALL)
        c.drawRightString(WIDTH, 17, f'Trading day {r["days_done"]} of {r["trading_days"]}, '
                                     f'prepared {r["generated"]:%H:%M} Samoa time')
        c.setStrokeColor(GOLD)
        c.setLineWidth(1.6)
        c.line(0, 1, WIDTH, 1)


class StatRow(Flowable):
    """Four headline figures across the page, parted by vertical hairlines."""
    H = 62

    def __init__(self, stats):
        super().__init__()
        self.stats = stats

    def wrap(self, aw, ah):
        return WIDTH, self.H

    def draw(self):
        c, n = self.canv, len(self.stats)
        col = WIDTH / n
        for i, s in enumerate(self.stats):
            x = i * col + (16 if i else 0)        # no leading padding on the first
            room = col - (16 if i else 0) - 14
            if i:
                c.setStrokeColor(RULE)
                c.setLineWidth(0.6)
                c.line(i * col, 2, i * col, self.H - 2)
            c.setFillColor(MUTED)
            c.setFont(FONT, T_SMALL)
            c.drawString(x, self.H - 10, s['label'])
            size = T_FIGURE   # the figure steps down rather than run into the next column
            while size > 12 and stringWidth(s['value'], BOLD, size) > room:
                size -= 1
            c.setFillColor(INK)
            c.setFont(BOLD, size)
            c.drawString(x, self.H - 32, s['value'])
            if s.get('of'):
                c.setFillColor(MUTED)
                c.setFont(FONT, T_SMALL)
                c.drawString(x + stringWidth(s['value'], BOLD, size) + 4, self.H - 32, s['of'])
            c.setFillColor(INK_2)
            c.setFont(FONT, T_SMALL)
            c.drawString(x, 18, fit(s['sub'], room, FONT, T_SMALL))
            if s.get('note'):
                if s.get('status'):
                    ink, tint = STATUS[s['status']]
                    w = stringWidth(s['note'], BOLD, T_LABEL) + 12
                    c.setFillColor(tint)
                    c.roundRect(x, 0, w, 12.5, 3, stroke=0, fill=1)
                    c.setFillColor(ink)
                    c.setFont(BOLD, T_LABEL)
                    c.drawString(x + 6, 4, s['note'])
                else:
                    c.setFillColor(MUTED)
                    c.setFont(FONT, T_SMALL)
                    c.drawString(x, 4, fit(s['note'], room, FONT, T_SMALL))


class Heading(Flowable):
    """A section heading, flush left, with the fact the reader needs about its figures on the right."""
    def __init__(self, title, fact='', width=WIDTH):
        super().__init__()
        self.title, self.fact, self.width = title, fact, width

    def wrap(self, aw, ah):
        return self.width, 20

    def draw(self):
        c = self.canv
        c.setFillColor(NAVY)
        c.setFont(BOLD, T_HEAD)
        c.drawString(0, 7, self.title)
        room = self.width - stringWidth(self.title, BOLD, T_HEAD) - 12
        c.setFillColor(MUTED)
        c.setFont(FONT, T_LABEL)
        c.drawRightString(self.width, 7.5, fit(self.fact, room, FONT, T_LABEL))
        rule(c, 0, 0.5, self.width, RULE, 0.8)


class TargetBars(Flowable):
    """One row per rep, site or product: the name and its sales against target, a bar, the forecast and whether it
    will make it. The target mark sits at the same place on every row (TARGET_AT of the track), so rows compare at a
    glance; the lighter part of the bar is the forecast to month end. A narrow column stacks each row in two lines."""
    TARGET_AT, BAR = 0.8, 6

    def __init__(self, rows, width, total=None, more=''):
        super().__init__()
        self.rows, self.width, self.total, self.more = rows, width, total, more
        self.narrow = width < 300
        self.row_h = 25 if self.narrow else 22

    def _all(self):
        return self.rows + ([self.total] if self.total else [])

    def wrap(self, aw, ah):
        return self.width, 14 + len(self._all()) * self.row_h + (13 if self.more else 0)

    def _track(self, c, r, x, y, w):
        c.setFillColor(RULE_2)
        c.rect(x, y, w, self.BAR, stroke=0, fill=1)
        if not r['target']:
            return

        def at(v):
            return max(0.0, min(v / r['target'] * self.TARGET_AT, 1.0)) * w
        actual, projected = at(r['actual']), at(r['projected'])
        if projected > actual + 2:
            bar_h(c, x, y, projected, self.BAR, ACCENT_2)
        if actual:
            bar_h(c, x, y, max(actual, 3), self.BAR, ACCENT)
        c.setStrokeColor(NAVY)
        c.setLineWidth(1.3)
        tx = x + w * self.TARGET_AT
        c.line(tx, y - 3, tx, y + self.BAR + 3)

    @staticmethod
    def _figures(r):
        if r['target']:
            return f'{money(r["actual"])} of {money(r["target"])}'
        return f'{money(r["actual"])}, no target'

    def draw(self):
        c, w = self.canv, self.width
        top = self.wrap(0, 0)[1]
        if self.narrow:
            legend(c, 0, top - 8, SALES_LEGEND)
        else:
            name_w = w * 0.30
            bar_x, pct_x = name_w, w - 92
            bar_w = pct_x - 36 - bar_x
            legend(c, 0, top - 8, SALES_LEGEND)
            c.setFillColor(MUTED)
            c.setFont(FONT, T_LABEL)
            c.drawRightString(pct_x, top - 8, 'Forecast')
        y = top - 14
        for r in self._all():
            y -= self.row_h
            is_total = r is self.total
            if is_total:
                c.setFillColor(WELL)
                c.rect(-5, y, w + 10, self.row_h, stroke=0, fill=1)
            else:
                rule(c, 0, y, w, RULE_2, 0.5)
            if self.narrow:
                label_w = status_word(c, w, y + self.row_h - 15, r['status'], r['status_label'])
                fc = pct(r['pct_projected'])
                c.setFillColor(INK)
                c.setFont(BOLD, T_BODY)
                c.drawRightString(w - label_w - 6, y + self.row_h - 11.5, fc)
                c.drawString(0, y + self.row_h - 11.5,
                             fit(r['name'], w - label_w - 16 - stringWidth(fc, BOLD, T_BODY), BOLD, T_BODY))
                track_w = w * 0.6
                self._track(c, r, 0, y + 5, track_w)
                c.setFillColor(MUTED)
                c.setFont(FONT, T_LABEL)
                c.drawRightString(w, y + 5, fit(self._figures(r), w - track_w - 10, FONT, T_LABEL))
            else:
                c.setFillColor(INK)
                c.setFont(BOLD, T_BODY)
                c.drawString(0, y + 12, fit(r['name'], name_w - 8, BOLD, T_BODY))
                c.setFillColor(MUTED)
                c.setFont(FONT, T_LABEL)
                c.drawString(0, y + 4, fit(self._figures(r), name_w - 8, FONT, T_LABEL))
                self._track(c, r, bar_x, y + (self.row_h - self.BAR) / 2, bar_w)
                c.setFillColor(INK)
                c.setFont(BOLD, T_BODY)
                c.drawRightString(pct_x, y + 8, pct(r['pct_projected']))
                status_word(c, w, y + 5, r['status'], r['status_label'])
        if self.more:
            c.setFillColor(MUTED)
            c.setFont(FONT, T_LABEL)
            c.drawString(0, y - 10, self.more)


def _nice(v):
    """A round number at or above v for the top of an axis: 1, 2, 2.5 or 5 times a power of ten."""
    if v <= 0:
        return 1
    p = 10 ** math.floor(math.log10(v))
    for f in (1, 2, 2.5, 5, 10):
        if f * p >= v:
            return f * p
    return 10 * p


class MonthChart(Flowable):
    """The year month by month: sales as columns from zero, each month's target as a mark across its column, and this
    month's forecast as a lighter cap."""
    LEGEND = [('swatch', ACCENT, 'Sales'), ('swatch', ACCENT_2, 'Forecast'), ('tick', NAVY, 'Target')]

    def __init__(self, chart, month_index, projected, width, height, title):
        super().__init__()
        self.chart, self.i, self.projected = chart, month_index, projected
        self.width, self.height, self.title = width, height, title

    def wrap(self, aw, ah):
        return self.width, self.height

    def draw(self):
        c, w, h = self.canv, self.width, self.height
        actual, target = self.chart['actual'], self.chart['target']
        c.setFillColor(INK)
        c.setFont(BOLD, T_SMALL)
        c.drawString(0, h - 8, self.title)
        legend(c, w - legend_width(self.LEGEND), h - 8, self.LEGEND)
        values = [v for v in actual + target if v] + ([self.projected] if self.projected else [])
        base, axis_w = 12, 26
        plot_h, plot_w = h - 24 - base, w - axis_w
        if not values:
            rule(c, axis_w, base, w)
            c.setFillColor(MUTED)
            c.setFont(FONT, T_SMALL)
            c.drawCentredString(axis_w + plot_w / 2, base + plot_h / 2, 'No sales or targets this year yet')
            return
        top = _nice(max(values))
        for k in range(3):   # three solid gridlines: zero, half, top
            gy = base + plot_h * k / 2
            rule(c, axis_w, gy, w, RULE if k == 0 else RULE_2, 0.6 if k == 0 else 0.5)
            c.setFillColor(MUTED)
            c.setFont(FONT, 5.8)
            c.drawRightString(axis_w - 4, gy - 2, money(top * k / 2) if k else '0')
        slot = plot_w / 12
        col_w = min(slot * 0.56, 12)
        for m in range(12):
            x = axis_w + m * slot + (slot - col_w) / 2
            a = actual[m] or 0
            if m == self.i and self.projected and self.projected > a:
                bar_v(c, x, base, col_w, plot_h * min(self.projected / top, 1), ACCENT_2)
            if a:
                bar_v(c, x, base, col_w, max(plot_h * a / top, 1), ACCENT)
            if target[m]:
                ty = base + plot_h * min(target[m] / top, 1)
                c.setStrokeColor(NAVY)
                c.setLineWidth(1.3)
                c.line(x - 2, ty, x + col_w + 2, ty)
            c.setFillColor(INK if m == self.i else MUTED)
            c.setFont(BOLD if m == self.i else FONT, 5.8)
            c.drawCentredString(x + col_w / 2, 2.5, MONTH_LABELS[m])


class Followers(Flowable):
    """Each company's followers as one bar from zero, Facebook then Instagram, the total at its end."""
    ROW = 18

    def __init__(self, section, width):
        super().__init__()
        self.s, self.width = section, width

    def wrap(self, aw, ah):
        return self.width, 14 + len(self.s['rows']) * self.ROW + 26

    def draw(self):
        c, w, s = self.canv, self.width, self.s
        top = self.wrap(0, 0)[1]
        name_w, end_w = w * 0.40, 66
        bar_x, bar_w = name_w, w - name_w - end_w
        legend(c, bar_x, top - 8, [('swatch', ACCENT, 'Facebook'), ('swatch', ACCENT_2, 'Instagram')])
        most = max([r['total'] or 0 for r in s['rows']] + [1])
        y = top - 14
        for r in s['rows']:
            y -= self.ROW
            rule(c, 0, y, w, RULE_2, 0.5)
            c.setFillColor(HEX(r['color']))   # the company's own colour, beside its name
            c.rect(0, y + 5, 2.4, 8, stroke=0, fill=1)
            c.setFillColor(INK)
            c.setFont(BOLD, T_BODY)
            c.drawString(7, y + 6, fit(r['name'], name_w - 12, BOLD, T_BODY))
            fb = r['platforms']['facebook']['value'] or 0
            ig = r['platforms']['instagram']['value'] or 0
            fb_w, ig_w = bar_w * fb / most, bar_w * ig / most
            if ig:   # the whole bar in Instagram's step, then Facebook's part over its start: one total from zero
                bar_h(c, bar_x, y + 5, max(fb_w + ig_w, 2), 7, ACCENT_2)
                if fb:
                    c.setFillColor(ACCENT)
                    c.rect(bar_x, y + 5, fb_w, 7, stroke=0, fill=1)
            elif fb:
                bar_h(c, bar_x, y + 5, max(fb_w, 2), 7, ACCENT)
            end = bar_x + max(fb_w + ig_w, 2) + 5
            label = count(r['total'])
            c.setFillColor(INK)
            c.setFont(BOLD, T_SMALL)
            c.drawString(end, y + 6, label)
            if r['change']:
                c.setFillColor(MUTED)
                c.setFont(FONT, T_LABEL)
                c.drawString(end + 4 + stringWidth(label, BOLD, T_SMALL), y + 6, signed(r['change']))
        rule(c, 0, 18, w, RULE, 0.6)
        total = f'{count(s["total"])} followers in all'
        c.setFillColor(INK)
        c.setFont(BOLD, T_SMALL)
        c.drawString(0, 6, total)
        c.setFillColor(MUTED)
        c.setFont(FONT, T_LABEL)
        c.drawRightString(w, 6, fit(f'{signed(s["change"])} since the last count, {_this_month(s["month_change"])}',
                                    w - stringWidth(total, BOLD, T_SMALL) - 10, FONT, T_LABEL))


class Line(Flowable):
    """One line of running text, with an optional bold lead-in."""
    def __init__(self, text, width=WIDTH, lead=''):
        super().__init__()
        self.text, self.width, self.lead = text, width, lead

    def wrap(self, aw, ah):
        return self.width, 13

    def draw(self):
        c, x = self.canv, 0
        if self.lead:
            c.setFillColor(INK)
            c.setFont(BOLD, T_SMALL)
            c.drawString(0, 3, self.lead)
            x = stringWidth(self.lead, BOLD, T_SMALL) + 6
        c.setFillColor(INK_2)
        c.setFont(FONT, T_SMALL)
        c.drawString(x, 3, fit(self.text, self.width - x, FONT, T_SMALL))


def columns(left, right, left_w):
    """Two lists of flowables side by side, tops level."""
    t = Table([[left, '', right]], colWidths=[left_w, GAP, WIDTH - left_w - GAP])
    t.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 0),
                           ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
    return t


# ── The report ──────────────────────────────────────────────────────────────────

def _covers(section, month_label):
    if not section['uploaded']:
        return f'No {month_label} figures uploaded yet'
    return f'Figures to {day_label(section["as_of"])}, {section["covered"]} of {section["days"]} trading days'


def _this_month(change):
    return 'no count yet this month' if change is None else f'{signed(change)} this month'


def _tile_sales(label, section):
    t = section['total']
    if not section['uploaded']:
        return {'label': label, 'value': 'None yet', 'sub': 'Nothing uploaded this month'}
    if not t['target']:
        return {'label': label, 'value': money(t['actual']), 'sub': f'Forecast {money(t["projected"])}',
                'note': 'No target set', 'status': 'none'}
    return {'label': label, 'value': money(t['actual']), 'of': f'of {money(t["target"])}',
            'sub': f'Forecast {money(t["projected"])} ({pct(t["pct_projected"])})',
            'note': t['status_label'], 'status': t['status']}


def tiles(report):
    """The four headline figures (also the lines of the email)."""
    soc, prod = report['social'], report['products']
    c = prod['counts']
    label = 'Product sales targets'
    if not c['targeted']:
        product = {'label': label, 'value': 'None set', 'sub': 'No quick link has a target',
                   'note': 'Set them on Product Sales'}
    elif not prod['uploaded']:
        product = {'label': label, 'value': 'None yet', 'sub': 'Nothing uploaded this month'}
    else:
        worst = 'on' if c['meeting'] == c['targeted'] else ('risk' if c['behind'] == 0 else 'off')
        product = {'label': label, 'value': f'{c["meeting"]} of {c["targeted"]}', 'of': 'on track',
                   'sub': f'{c["risk"]} almost there, {c["behind"]} behind',
                   'note': {'on': 'All on track', 'risk': 'Some almost there'}.get(worst, 'Some need a boost'),
                   'status': worst}
    return [
        _tile_sales('Corporate sales this month', report['corporate']),
        _tile_sales('Sites sales this month', report['sites']),
        {'label': 'Social followers', 'value': count(soc['total']) if soc['total'] else 'None yet',
         'sub': f'{signed(soc["change"])} since the last count', 'note': _this_month(soc['month_change'])},
        product,
    ]


def _sales_block(title, section, report):
    """A sales section: the target bars on the left, the year month by month on the right."""
    month = f'{report["month"]:%B}'
    left_w = WIDTH * 0.58
    bars = TargetBars(section['rows'], left_w, total=section['total'])
    chart = MonthChart(section['chart'], report['month'].month - 1,
                       section['total']['projected'] if section['uploaded'] else None,
                       WIDTH - left_w - GAP, max(bars.wrap(0, 0)[1], 112), f'{report["month"].year} by month')
    return [Heading(title, _covers(section, month)), Spacer(1, 8), columns([bars], [chart], left_w)]


def _more(rest, untargeted):
    """The line under the quick links for the ones not listed."""
    parts = []
    if rest:
        on = sum(1 for r in rest if r['status'] in ('on', 'reached'))
        parts.append(f'{len(rest)} more, all on track' if on == len(rest) else f'{len(rest)} more with a target ({on} on track)')
    if untargeted:
        parts.append(f'{untargeted} without a target')
    return (', '.join(parts) + ', on the Product Sales page') if parts else ''


def story(report):
    corp, site, soc, prod = report['corporate'], report['sites'], report['social'], report['products']
    month = f'{report["month"]:%B}'
    out = [Masthead(report), Spacer(1, 12), StatRow(tiles(report)), Spacer(1, 18)]

    out += _sales_block('Corporate sales against target', corp, report)
    if corp['uploaded'] and corp['top_clients']:
        out += [Spacer(1, 6), Line(',  '.join(f'{t["name"].title()} {short_money(t["value"])}'
                                              for t in corp['top_clients'][:4]), lead='Top clients this month')]
    out.append(Spacer(1, 14))

    if site['has_sites']:
        out += _sales_block('Sites sales against target', site, report)
    else:
        out += [Heading('Sites sales against target'), Spacer(1, 6), Line('No sites are set up yet.')]
    out.append(Spacer(1, 16))

    half = (WIDTH - GAP) / 2
    social = [Heading('Social followers', f'Counted {day_label(soc["latest"])}' if soc['latest'] else 'No counts yet', half),
              Spacer(1, 8), Followers(soc, half)]
    targeted = [r for r in prod['rows'] if r['target']]
    rows = targeted[:MAX_PRODUCTS]
    fact = (f'Figures to {day_label(prod["as_of"])}' if prod['uploaded'] else f'No {month} figures yet') if prod['rows'] else ''
    products = [Heading('Product sales quick links', fact, half), Spacer(1, 8)]
    if rows:
        products.append(TargetBars(rows, half, more=_more(targeted[MAX_PRODUCTS:], len(prod['rows']) - len(targeted))))
    elif prod['rows']:
        products.append(Line('None of the quick links has a target for this month.', half))
    else:
        products.append(Line('No pinned products or product groups on Product Sales yet.', half))
    out.append(columns(social, products, half))
    return out


def _footer(report, numbered):
    def draw(canv, doc):
        canv.saveState()
        x = MARGIN + 6
        rule(canv, x, MARGIN + 8, x + WIDTH, RULE, 0.5)
        canv.setFont(FONT, 6.2)
        canv.setFillColor(MUTED)
        canv.drawString(x, MARGIN - 1, 'Forecast: sales per trading day so far, carried over every trading day of the month. '
                                       'On track: the forecast reaches the target. Almost there: 90 to 99%. '
                                       'Needs a boost: under 90%.')
        canv.drawString(x, MARGIN - 10, 'Amounts in WST, k for thousands and M for millions. '
                                        'Targets are set on Corporate Targets and on Product Sales.')
        right = f'Page {doc.page}' if numbered and doc.page > 1 else f'{report["today"]:%d %B %Y}'
        canv.drawRightString(x + WIDTH, MARGIN - 10, right)
        canv.restoreState()
    return draw


class _Doc(SimpleDocTemplate):
    """Remembers how far down the page the report reached, to trim the image's page to fit."""
    lowest = None

    def afterFlowable(self, flowable):
        frame = getattr(self, 'frame', None)
        if frame is not None:
            self.lowest = frame._y if self.lowest is None else min(self.lowest, frame._y)


def _build(report, pagesize, numbered=True):
    buf = io.BytesIO()
    doc = _Doc(buf, pagesize=pagesize, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN - 4,
               bottomMargin=MARGIN + FOOTER - 12, title=f'Daily management report, {report["today"]:%d %B %Y}',
               author='Ah Liki Investment Corp', subject='Corporate, sites, social and product sales against target')
    footer = _footer(report, numbered)
    doc.build(story(report), onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue(), doc


def pdf_bytes(report):
    """The report on A4 (one page, unless a long list of quick links needs a second)."""
    return _build(report, A4)[0]


def one_page_pdf(report):
    """The whole report on one page exactly as long as it needs to be, for the image."""
    _, doc = _build(report, (A4[0], TALL), numbered=False)
    height = TALL - doc.lowest + doc.bottomMargin + 18   # + the frame's padding
    for _ in range(5):   # if anything still spills onto a second page, give the page a little more room
        pdf, doc = _build(report, (A4[0], height), numbered=False)
        if doc.page == 1:
            return pdf
        height += 60
    return pdf


def png_bytes(report, scale=2):
    """One PNG image of the whole report (1190 px wide at the default scale)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(one_page_pdf(report))
    try:
        image = pdf[0].render(scale=scale).to_pil().convert('RGB')
    finally:
        pdf.close()
    buf = io.BytesIO()
    image.save(buf, 'PNG', optimize=True)
    return buf.getvalue()

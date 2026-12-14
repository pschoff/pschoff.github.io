#!/usr/bin/env python3
"""Builds running.html from the Strava exports in this folder.

    python3 Data/running/build_running.py

Inputs:  runs.csv (one row per run), race_<year>_splits.csv (watch mile laps),
         race_<year>_course.csv (Strava time/distance/altitude stream, 134 points)
Output:  ../../running.html (charts are inline SVG, no JavaScript)
"""
import csv, datetime as dt, os, statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', '..', 'running.html')

RACE = {2025: dt.date(2025, 12, 14), 2026: dt.date(2026, 12, 13)}
FIRST_WEEK = -22          # the 2025 plan started 22 weeks before race day
INK, SOFT, FAINT, RULE, BLAZE, GREY = '#111', '#555', '#888', '#e8e2d6', '#b4462b', '#8a857a'

# ---------------------------------------------------------------- data
runs = []
for r in csv.DictReader(open(os.path.join(HERE, 'runs.csv'))):
    runs.append(dict(
        when=dt.datetime.fromisoformat(r['start_local']),
        date=dt.date.fromisoformat(r['start_local'][:10]),
        mi=float(r['miles']), t=int(r['moving_time_s']), pace=float(r['pace_s_per_mi']),
        el=float(r['elev_gain_ft']), temp=float(r['temp_f']) if r['temp_f'] else None, tm=r['treadmill'] == '1'))
SPLITS = {y: [(int(r['mile']), int(r['split_s']), float(r['avg_hr']))
              for r in csv.DictReader(open(os.path.join(HERE, 'race_%d_splits.csv' % y)))] for y in RACE}
COURSE = {y: [(int(r['time_s']), float(r['distance_m']) / 1609.34, float(r['altitude_m']) * 3.28084)
              for r in csv.DictReader(open(os.path.join(HERE, 'race_%d_course.csv' % y)))] for y in RACE}
# Strava best efforts by calendar year (seconds), from get_athlete_best_efforts
BEST = {2025: dict(mile=372, k5=1310, k10=2664, half=5888),
        2026: dict(mile=339, k5=1307, k10=2702, half=5735)}
TODAY = runs[-1]['date']
RACE_RUN = {y: [r for r in runs if r['date'] == RACE[y] and r['mi'] > 13][0] for y in RACE}


def mmss(s):
    s = round(s)
    return '%d:%02d' % (s // 60, s % 60)


def hmmss(s):
    s = round(s)
    return '%d:%02d:%02d' % (s // 3600, s % 3600 // 60, s % 60)


def week_of(d, race):                      # 0 = race week (Mon-Sun), -1 the week before...
    return -((race - d).days // 7)


def build(year):
    race = RACE[year]
    wk = {w: [] for w in range(FIRST_WEEK, 1)}
    for r in runs:
        w = week_of(r['date'], race)
        if w in wk:
            wk[w].append(r)
    return wk


B = {y: build(y) for y in RACE}
FIVE = -5                                  # "five weeks out", where the first version of this post was written
LAST = {y: min(0, week_of(TODAY, RACE[y]) - (TODAY < RACE[y])) for y in RACE}   # last complete week
miles = {y: {w: sum(r['mi'] for r in B[y][w]) for w in B[y]} for y in B}
longest = {y: {w: max([r['mi'] for r in B[y][w]] or [0]) for w in B[y]} for y in B}


def upto(y, w_end, w_start=FIRST_WEEK):
    rs = [r for w in range(w_start, w_end + 1) for r in B[y][w]]
    return dict(mi=sum(r['mi'] for r in rs), n=len(rs),
                pace=sum(r['t'] for r in rs) / sum(r['mi'] for r in rs),
                long=max(r['mi'] for r in rs),
                tens=sum(1 for r in rs if r['mi'] >= 9.95), twelves=sum(1 for r in rs if r['mi'] >= 11.95),
                temp=st.mean(r['temp'] for r in rs if r['temp'] is not None))


S25, S26 = upto(2025, FIVE), upto(2026, FIVE)                  # 22 weeks out to five weeks out
F25, F26 = upto(2025, 0), upto(2026, 0)                        # the whole build, race included
SPLIT = -10                                # early / late boundary used in the text
E25, E26 = upto(2025, SPLIT), upto(2026, SPLIT)
L25, L26 = upto(2025, FIVE, SPLIT + 1), upto(2026, FIVE, SPLIT + 1)
LATE = {y: [r for w in range(FIVE + 1, 0) for r in B[y][w] if r['mi'] >= 11.95] for y in RACE}
BIG = {y: sum(1 for w in range(FIRST_WEEK, 0) for r in B[y][w] if r['mi'] >= 11.95) for y in RACE}


def calendar(y):
    rs = [r for r in runs if r['date'].year == y]
    return dict(n=len(rs), mi=sum(r['mi'] for r in rs), h=sum(r['t'] for r in rs) / 3600,
                ft=sum(r['el'] for r in rs), pace=sum(r['t'] for r in rs) / sum(r['mi'] for r in rs))


CAL = {y: calendar(y) for y in RACE}
MONTHS = []
m = dt.date(2025, 7, 1)
while m <= TODAY:
    MONTHS.append((m, sum(r['mi'] for r in runs if (r['date'].year, r['date'].month) == (m.year, m.month))))
    m = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)

# heat: outdoor runs of 3+ miles, race excluded
heat = [r for r in runs if r['temp'] is not None and not r['tm'] and r['mi'] >= 3
        and r['pace'] < 620 and r['date'] not in RACE.values()]
hx, hy = [r['temp'] for r in heat], [r['pace'] for r in heat]
mx, my = st.mean(hx), st.mean(hy)
SLOPE = sum((x - mx) * (y - my) for x, y in zip(hx, hy)) / sum((x - mx) ** 2 for x in hx)
CORR = SLOPE * st.pstdev(hx) / st.pstdev(hy)
fit = lambda x: my + SLOPE * (x - mx)

# ---------------------------------------------------------------- svg helpers


def svg(w, h, body, label):
    return ('<svg class="chart" viewBox="0 0 %d %d" role="img" aria-label="%s" '
            'xmlns="http://www.w3.org/2000/svg">%s</svg>' % (w, h, label, ''.join(body)))


def text(x, y, s, anchor='start', cls='', fill=None, size=None):
    a = ' text-anchor="%s"' % anchor if anchor != 'start' else ''
    c = ' class="%s"' % cls if cls else ''
    f = ' fill="%s"' % fill if fill else ''
    z = ' font-size="%s"' % size if size else ''
    return '<text x="%.1f" y="%.1f"%s%s%s%s>%s</text>' % (x, y, a, c, f, z, s)


def line(x1, y1, x2, y2, stroke=FAINT, w=1, dash=None):
    d = ' stroke-dasharray="%s"' % dash if dash else ''
    return '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s"%s/>' % (
        x1, y1, x2, y2, stroke, w, d)


def path(pts, stroke, w=1.6):
    d = 'M' + ' L'.join('%.1f %.1f' % p for p in pts)
    return '<path d="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round" stroke-linecap="round"/>' % (d, stroke, w)


def dot(x, y, r, fill, title=None, stroke=None, op=None):
    s = ' stroke="%s" stroke-width="1.4"' % stroke if stroke else ''
    o = ' fill-opacity="%s"' % op if op else ''
    t = '<title>%s</title>' % title if title else ''
    return '<circle cx="%.1f" cy="%.1f" r="%s" fill="%s"%s%s>%s</circle>' % (x, y, r, fill, s, o, t)


def scale(d0, d1, r0, r1):
    return lambda v: r0 + (v - d0) / (d1 - d0) * (r1 - r0)


def week_axis(o, X, y, weeks=(-22, -18, -14, -10, -5, 0)):
    o.append(line(X(FIRST_WEEK), y, X(0), y))
    for w in weeks:
        o.append(line(X(w), y, X(w), y + 4))
        o.append(text(X(w), y + 18, 'race week' if w == 0 else '%d' % -w, 'middle'))
    o.append(text(X(FIRST_WEEK), y + 36, 'weeks before race day', cls='it'))


# ---------------------------------------------------------------- fig 1: every run


def fig_timeline():
    W, H, l, r, t, b = 1000, 330, 34, 14, 26, 44
    d0, d1 = dt.date(2025, 7, 1), dt.date(2026, 12, 31)
    X = scale(0, (d1 - d0).days, l, W - r)
    x = lambda d: X((d - d0).days)
    Y = scale(0, 14.5, H - b, t)
    o = []
    for v, lab in ((5, '5'), (10, '10'), (13.1, '13.1 mi')):
        o.append(line(l, Y(v), W - r, Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, lab if v != 13.1 else '13.1', 'end'))
    o.append(text(l - 6, Y(14.5) + 2, 'miles', 'end', 'it'))
    o.append(line(l, H - b, W - r, H - b))
    m = dt.date(2025, 7, 1)
    while m < d1:
        o.append(line(x(m), H - b, x(m), H - b + 4))
        o.append(text(x(m) + 2, H - b + 18, m.strftime('%b')))
        if m.month == 1 or m == d0:
            o.append(text(x(m) + 2, H - b + 34, str(m.year), fill=INK))
        m = dt.date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    for rr in runs:
        race = rr in RACE_RUN.values()
        tip = '%s · %.1f mi at %s/mi' % (rr['date'].strftime('%-d %b %Y'), rr['mi'], mmss(rr['pace']))
        o.append(dot(x(rr['date']), Y(rr['mi']), 4 if race else 2.6, BLAZE if race else INK, tip,
                     op=None if race else '0.55'))
    # annotations
    o.append(text(x(RACE[2025]) + 2, Y(13.27) - 22, 'Dallas Half, 14 Dec · %s' % hmmss(BEST[2025]['half']), 'end', fill=INK))
    o.append(text(x(RACE[2026]) + 2, Y(13.27) - 22, 'Dallas Half, 13 Dec · %s' % hmmss(BEST[2026]['half']), 'end', fill=INK))
    o.append(text(x(dt.date(2025, 7, 9)), Y(9.6), 'First run of the plan,'))
    o.append(text(x(dt.date(2025, 7, 9)), Y(9.6) + 15, '9 Jul, 87°F'))
    o.append(line(x(dt.date(2025, 7, 9)), Y(8.5), x(dt.date(2025, 7, 9)), Y(4.7), FAINT, 0.7))
    o.append(text(x(dt.date(2026, 1, 13)), Y(3.3), 'Mile trial, 5:39', 'middle'))
    o.append(line(x(dt.date(2026, 1, 13)), Y(2.9), x(dt.date(2026, 1, 13)), Y(1.5), FAINT, 0.7))
    g0, g1 = dt.date(2026, 2, 26), dt.date(2026, 3, 31)
    o.append(line(x(g0) + 4, Y(8.6), x(g1) - 4, Y(8.6), BLAZE, 1.4))
    o.append(text((x(g0) + x(g1)) / 2, Y(8.6) - 22, 'Broken leg:', 'middle', fill=INK))
    o.append(text((x(g0) + x(g1)) / 2, Y(8.6) - 7, '33 days off', 'middle', fill=INK))
    o.append(text(x(dt.date(2026, 9, 7)), Y(1.6), 'Paris', 'middle'))
    o.append(line(x(dt.date(2026, 9, 7)), Y(2.3), x(dt.date(2026, 9, 7)), Y(3.9), FAINT, 0.7))
    return svg(W, H, o, 'Every run from July 2025 to December 2026, plotted by date and distance')


# ---------------------------------------------------------------- fig 2: cumulative miles


def fig_cumulative():
    W, H, l, r, t, b = 720, 360, 40, 130, 24, 48
    X = scale(FIRST_WEEK - 1, 0, l, W - r)
    Y = scale(0, 480, H - b, t)
    o = []
    for v in (100, 200, 300, 400):
        o.append(line(l, Y(v), X(0), Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, str(v), 'end'))
    o.append(text(l - 6, Y(480) + 4, 'miles', 'end', 'it'))
    o.append(line(X(FIVE), Y(0), X(FIVE), Y(480), FAINT, 0.7, '2 3'))
    o.append(text(X(FIVE) - 6, Y(480) + 4, 'five weeks out', 'end', 'it'))
    X2 = scale(FIRST_WEEK, 0, X(FIRST_WEEK), X(0))
    week_axis(o, X2, H - b)
    for y, col in ((2025, GREY), (2026, BLAZE)):
        tot, pts = 0, [(X(FIRST_WEEK - 1), Y(0))]
        for w in range(FIRST_WEEK, LAST[y] + 1):
            tot += miles[y][w]
            pts.append((X(w), Y(tot)))
            if w == FIVE:
                at5 = (X(w), Y(tot), tot)
        o.append(path(pts, col, 2 if y == 2026 else 1.6))
        o.append(dot(pts[-1][0], pts[-1][1], 3, col))
        o.append(dot(at5[0], at5[1], 3, col))
        up = y == 2025
        o.append(text(pts[-1][0] + 9, pts[-1][1] + (-6 if up else 12), '%d' % y, fill=INK))
        o.append(text(pts[-1][0] + 9, pts[-1][1] + (10 if up else 28), '%.0f mi on race day' % tot))
        o.append(text(at5[0] + (-9 if up else 10), at5[1] + (-9 if up else 16),
                      '%d: %.0f mi' % (y, at5[2]), 'end' if up else 'start', fill=None if up else INK))
    return svg(W, H, o, 'Cumulative miles by week before race day, 2025 and 2026')


# ---------------------------------------------------------------- fig 3: weekly miles + long run


def fig_shape():
    W, l, r = 720, 40, 60
    ph, gap, t, b = 150, 46, 30, 48
    H = t + ph * 2 + gap + b
    X = scale(FIRST_WEEK, 0, l, W - r)
    o = []
    panels = (('Miles per week', miles, 36, (10, 20, 30), t),
              ('Longest run of the week', longest, 15, (5, 10, 13.1), t + ph + gap))
    for title, data, top, ticks, y0 in panels:
        Y = scale(0, top, y0 + ph, y0)
        o.append(text(l, y0 - 12, title, fill=INK, size=15))
        for v in ticks:
            o.append(line(l, Y(v), X(0), Y(v), RULE))
            o.append(text(l - 6, Y(v) + 4, ('%g' % v), 'end'))
        o.append(line(X(FIVE), y0, X(FIVE), y0 + ph, FAINT, 0.7, '2 3'))
        for y, col in ((2025, GREY), (2026, BLAZE)):
            pts = [(X(w), Y(data[y][w])) for w in range(FIRST_WEEK, LAST[y] + 1)]
            o.append(path(pts, col, 2 if y == 2026 else 1.4))
            for (px, py), w in zip(pts, range(FIRST_WEEK, LAST[y] + 1)):
                o.append(dot(px, py, 2.4, col, '%d, %d weeks out: %.1f mi' % (y, -w, data[y][w])))
        o.append(text(X(-21), Y(data[2026][-21]) - 9, '2026', 'middle', fill=INK))
        o.append(text(X(-21), Y(data[2025][-21]) + 17, '2025', 'middle', fill=INK))
        if data is miles:
            o.append(line(l, y0 + ph, X(0), y0 + ph))
        else:
            week_axis(o, X, y0 + ph)
    return svg(W, H, o, 'Weekly mileage and longest run per week, 2025 and 2026 builds')


# ---------------------------------------------------------------- fig 4: heat


def fig_heat():
    W, H, l, r, t, b = 720, 380, 46, 30, 20, 48
    X = scale(28, 108, l, W - r)
    Y = scale(400, 600, t, H - b)          # faster at the top
    o = []
    for v in (420, 480, 540, 600):
        o.append(line(l, Y(v), W - r, Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, mmss(v), 'end'))
    o.append(text(l - 6, Y(400) + 2, 'min/mi', 'end', 'it'))
    o.append(line(X(min(hx)), H - b, X(max(hx)), H - b))
    for v in (32, 50, 70, 90, 105):
        o.append(line(X(v), H - b, X(v), H - b + 4))
        o.append(text(X(v), H - b + 18, '%d°F' % v, 'middle'))
    o.append(text(l, H - b + 36, 'temperature at the start of the run', cls='it'))
    for rr in heat:
        col = BLAZE if rr['date'].year == 2026 else GREY
        tip = '%s · %.1f mi at %s/mi, %.0f°F' % (rr['date'].strftime('%-d %b %Y'), rr['mi'], mmss(rr['pace']), rr['temp'])
        o.append(dot(X(rr['temp']), Y(rr['pace']), 3, col, tip, op='0.7'))
    o.append(path([(X(32), Y(fit(32))), (X(105), Y(fit(105)))], INK, 1))
    o.append(text(X(30), Y(548), 'Each 10°F costs about', fill=INK))
    o.append(text(X(30), Y(548) + 15, '%.0f seconds a mile' % (SLOPE * 10), fill=INK))
    for y, dx, dy, anchor in ((2025, -6, 20, 'start'), (2026, 9, -6, 'start')):
        rr = RACE_RUN[y]
        o.append(dot(X(rr['temp']), Y(rr['pace']), 4, '#fffff8', stroke=INK))
        o.append(text(X(rr['temp']) + dx, Y(rr['pace']) + dy, '%d race: %.0f°F, %s/mi' % (y, rr['temp'], mmss(rr['pace'])), anchor, fill=INK))
    o.append(dot(X(80), Y(408), 3, GREY)); o.append(text(X(80) + 8, Y(408) + 4, '2025'))
    o.append(dot(X(90), Y(408), 3, BLAZE)); o.append(text(X(90) + 8, Y(408) + 4, '2026'))
    return svg(W, H, o, 'Average pace against temperature for every outdoor run of three miles or more')


# ---------------------------------------------------------------- fig 5: miles per month


def fig_months():
    W, H, l, r, t, b = 720, 250, 40, 40, 30, 50
    n = len(MONTHS)
    X = scale(0, n, l, W - r)
    bw = (X(1) - X(0)) - 6
    Y = scale(0, 140, H - b, t)
    o = []
    for v in (50, 100):
        o.append(line(l, Y(v), W - r, Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, str(v), 'end'))
    o.append(text(l - 6, Y(140) + 4, 'miles', 'end', 'it'))
    for i, (m, mi) in enumerate(MONTHS):
        x0 = X(i) + 3
        col = BLAZE if m.year == 2026 else GREY
        partial = m.year == TODAY.year and m.month == TODAY.month
        tip = '%s: %.0f mi%s' % (m.strftime('%B %Y'), mi, ' (to %s)' % TODAY.strftime('%-d %b') if partial else '')
        h = max(Y(0) - Y(mi), 1)
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="1.5" fill="%s"%s><title>%s</title></rect>'
                 % (x0, Y(mi), bw, h, col, ' fill-opacity="0.45"' if partial else '', tip))
        o.append(text(x0 + bw / 2, H - b + 16, m.strftime('%b')[0], 'middle'))
        if m.month in (7, 1) and (m.year == 2025 or m.month == 1):
            o.append(text(x0, H - b + 33, str(m.year), fill=INK))
        if (m.year, m.month) in ((2025, 11), (2026, 10), (2026, 3)) or partial:
            lab = '%.0f' % mi
            o.append(text(x0 + bw / 2, Y(mi) - 6, lab, 'middle', fill=INK))
        if (m.year, m.month) == (2026, 3):
            o.append(text(x0 + bw / 2, Y(84), 'broken leg', 'middle', 'it'))
            o.append(line(x0 + bw / 2, Y(84) + 5, x0 + bw / 2, Y(mi) - 19, FAINT, 0.7))
        if partial:
            o.append(text(x0 + bw / 2, Y(mi) - 21, 'to %s' % TODAY.strftime('%-d %b'), 'middle', 'it'))
    o.append(line(l, H - b, W - r, H - b))
    return svg(W, H, o, 'Miles run in each month from July 2025 to December 2026')


# ---------------------------------------------------------------- fig 6: both races, mile by mile


def fig_race():
    W, l, r = 720, 46, 60
    ph, gap, hh, t, b = 170, 50, 100, 30, 40
    H = t + ph + gap + hh + b
    X = scale(1, 13, l, W - r)
    o = []
    Y = scale(405, 525, t, t + ph)
    o.append(text(l, t - 12, 'Pace for each mile', fill=INK, size=15))
    for v in (420, 450, 480, 510):
        o.append(line(l, Y(v), X(13), Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, mmss(v), 'end'))
    for y, col in ((2025, GREY), (2026, BLAZE)):
        sp = SPLITS[y]
        pts = [(X(m), Y(s)) for m, s, _ in sp]
        o.append(path(pts, col, 2 if y == 2026 else 1.6))
        for (px, py), (m, s, hr) in zip(pts, sp):
            o.append(dot(px, py, 3, col, '%d, mile %d: %s, %.0f bpm' % (y, m, mmss(s), hr)))
        o.append(text(X(13) + 9, Y(sp[-1][1]) + 4, str(y), fill=INK))
    s25, s26 = SPLITS[2025], SPLITS[2026]
    o.append(text(X(1) + 9, Y(s25[0][1]) + 4, mmss(s25[0][1])))
    o.append(text(X(1) + 4, Y(s26[0][1]) + 18, mmss(s26[0][1]), fill=INK))
    f25 = min(s25, key=lambda s: s[1])
    o.append(text(X(f25[0]), Y(f25[1]) - 10, mmss(f25[1]), 'middle'))
    o.append(text(X(13), Y(s26[-1][1]) + 18, mmss(s26[-1][1]), 'middle', fill=INK))
    y0 = t + ph + gap
    Y = scale(130, 172, y0 + hh, y0)
    o.append(text(l, y0 - 12, 'Average heart rate', fill=INK, size=15))
    for v in (140, 160):
        o.append(line(l, Y(v), X(13), Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, str(v), 'end'))
    for y, col in ((2025, GREY), (2026, BLAZE)):
        pts = [(X(m), Y(hr)) for m, _, hr in SPLITS[y]]
        o.append(path(pts, col, 2 if y == 2026 else 1.6))
    o.append(text(X(13) + 9, Y(150) + 4, 'bpm', cls='it'))
    o.append(line(X(1), y0 + hh, X(13), y0 + hh))
    for m in range(1, 14):
        o.append(line(X(m), y0 + hh, X(m), y0 + hh + 4))
        o.append(text(X(m), y0 + hh + 18, str(m), 'middle'))
    o.append(text(l, y0 + hh + 36, 'mile', cls='it'))
    return svg(W, H, o, 'Mile splits and heart rate from the 2025 and 2026 Dallas Half Marathons')


# ---------------------------------------------------------------- fig 7: pace and elevation along the course
C = COURSE[2026]                      # same route both years; use the newer profile for the cut points
C_LOW1 = min(range(30), key=lambda i: C[i][2])                  # bottom of the early drop
C_HIGH = max(range(len(C)), key=lambda i: C[i][2])
C_LOW2 = min(range(C_HIGH, len(C)), key=lambda i: C[i][2])
CUTS = [C[i][1] for i in (C_LOW1, C_HIGH, C_LOW2)]


def time_at(course, mi):
    for (t0, d0, _), (t1, d1, _) in zip(course, course[1:]):
        if d0 <= mi <= d1:
            return t0 + (t1 - t0) * (mi - d0) / (d1 - d0)
    return course[-1][0]


def legs(y):
    c = COURSE[y]
    edges = CUTS + [c[-1][1]]
    out = []
    for a, z in zip(edges, edges[1:]):
        secs = time_at(c, z) - time_at(c, a)
        out.append(dict(pace=secs / (z - a), mi=z - a, secs=secs))
    return out


LEGS = {y: legs(y) for y in RACE}
LEG_FT = [C[C_HIGH][2] - C[C_LOW1][2], C[C_LOW2][2] - C[C_HIGH][2], C[-1][2] - C[C_LOW2][2]]


def fig_course():
    W, l, r = 720, 46, 48
    ph, gap, eh, t, b = 190, 64, 110, 62, 44
    H = t + ph + gap + eh + b
    X = scale(0, 13.3, l, W - r)
    o = []
    for c in CUTS:
        o.append(line(X(c), t - 4, X(c), t + ph + gap + eh, FAINT, 0.7, '2 3'))
    # pace, smoothed over roughly 0.3 mile
    Y = scale(390, 570, t, t + ph)
    o.append(text(l, t - 46, 'Pace', fill=INK, size=15))
    for v in (420, 450, 480, 510, 540):
        o.append(line(l, Y(v), X(13.3), Y(v), RULE))
        o.append(text(l - 6, Y(v) + 4, mmss(v), 'end'))
    for y, col in ((2025, GREY), (2026, BLAZE)):
        c = COURSE[y]
        pts = []
        for i in range(1, len(c)):
            a, z = max(0, i - 2), min(len(c) - 1, i + 1)
            pc = (c[z][0] - c[a][0]) / (c[z][1] - c[a][1])
            pts.append((X((c[a][1] + c[z][1]) / 2), Y(pc)))
        o.append(path(pts, col, 1.8 if y == 2026 else 1.3))
        o.append(text(pts[-1][0] + 6, pts[-1][1] + 4, str(y), fill=INK))
    names = ('the long climb', 'the descent', 'the last hill')
    spans = list(zip(CUTS, CUTS[1:] + [C[-1][1]]))
    for (a, z), nm, l25, l26 in zip(spans, names, LEGS[2025], LEGS[2026]):
        cx = (X(a) + X(z)) / 2
        o.append(text(cx, t - 45, nm, 'middle', 'it'))
        o.append(text(cx, t - 29, '2025 %s' % mmss(l25['pace']), 'middle'))
        o.append(text(cx, t - 14, '2026 %s' % mmss(l26['pace']), 'middle', fill=INK))
    # elevation
    y0 = t + ph + gap
    Y = scale(380, 600, y0 + eh, y0)
    o.append(text(l, y0 - 14, 'Elevation', fill=INK, size=15))
    o.append(path([(X(m), Y(f)) for _, m, f in C], GREY, 1.6))
    for i, anchor, dx, dy in ((C_HIGH, 'middle', 0, -9), (C_LOW2, 'end', -8, 12)):
        o.append(dot(X(C[i][1]), Y(C[i][2]), 3, GREY))
        o.append(text(X(C[i][1]) + dx, Y(C[i][2]) + dy, '%.0f ft' % C[i][2], anchor, fill=INK))
    o.append(text(X(0) + 4, Y(C[0][2]) - 9, '%.0f ft' % C[0][2]))
    for (a, z), ft in zip(spans, LEG_FT):
        o.append(text((X(a) + X(z)) / 2, y0 - 14, '%+.0f ft' % ft, 'middle', 'it'))
    o.append(line(X(0), y0 + eh, X(13.1), y0 + eh))
    for m in range(0, 14):
        o.append(line(X(m), y0 + eh, X(m), y0 + eh + 4))
        if m:
            o.append(text(X(m), y0 + eh + 18, str(m), 'middle'))
    o.append(text(l, y0 + eh + 36, 'miles from the start', cls='it'))
    return svg(W, H, o, 'Pace in 2025 and 2026 and elevation along the Dallas Half Marathon course')


# ---------------------------------------------------------------- page


def halves(y):
    c = COURSE[y]
    mid = time_at(c, 13.1 / 2)
    return mid, c[-1][0] - mid


def avg(xs):
    return sum(xs) / len(xs)


H25, H26 = halves(2025), halves(2026)
sp25, sp26 = [s for _, s, _ in SPLITS[2025]], [s for _, s, _ in SPLITS[2026]]
gain = [l25['secs'] - l26['secs'] for l25, l26 in zip(LEGS[2025], LEGS[2026])]
start_gain = time_at(COURSE[2025], CUTS[0]) - time_at(COURSE[2026], CUTS[0])
late = LATE[2026]

V = dict(
    f1=fig_timeline(), f2=fig_cumulative(), f3=fig_shape(), f4=fig_heat(), f5=fig_months(),
    f6=fig_race(), f7=fig_course(),
    n=len(runs), total=sum(r['mi'] for r in runs), updated=TODAY.strftime('%-d %B %Y'),
    # calendar years
    cn25=CAL[2025]['n'], cn26=CAL[2026]['n'], cm25=CAL[2025]['mi'], cm26=CAL[2026]['mi'],
    ch25=CAL[2025]['h'], ch26=CAL[2026]['h'], cf25=CAL[2025]['ft'], cf26=CAL[2026]['ft'],
    cp25=mmss(CAL[2025]['pace']), cp26=mmss(CAL[2026]['pace']),
    peak25=max(mi for m, mi in MONTHS if m.year == 2025), peak26=max(mi for m, mi in MONTHS if m.year == 2026),
    mar26=[mi for m, mi in MONTHS if (m.year, m.month) == (2026, 3)][0],
    # five weeks out
    m25=S25['mi'], m26=S26['mi'], r25=S25['n'], r26=S26['n'], diff=abs(S25['mi'] - S26['mi']),
    p25=mmss(S25['pace']), p26=mmss(S26['pace']), pd=round(S25['pace'] - S26['pace']),
    t25=S25['temp'], t26=S26['temp'], lg25=S25['long'], lg26=S26['long'],
    tw25=S25['twelves'], tw26=S26['twelves'],
    e25=E25['mi'], e26=E26['mi'], ed=E26['mi'] - E25['mi'], l25=L25['mi'], l26=L26['mi'], ld=L25['mi'] - L26['mi'],
    # whole build
    fm25=F25['mi'], fm26=F26['mi'], fr25=F25['n'], fr26=F26['n'], fp25=mmss(F25['pace']), fp26=mmss(F26['pace']),
    ft25=F25['temp'], ft26=F26['temp'], fdiff=F25['mi'] - F26['mi'],
    big25=BIG[2025], big26=BIG[2026],
    late1=late[0]['mi'], late2=late[-1]['mi'], late1d=late[0]['date'].strftime('%-d %B'), late2d=late[-1]['date'].strftime('%-d %B'),
    # heat
    slope=SLOPE * 10, corr=CORR, nheat=len(heat), f50=mmss(fit(50)), f95=mmss(fit(95)),
    rt25=RACE_RUN[2025]['temp'], rt26=RACE_RUN[2026]['temp'],
    # best efforts
    bm25=mmss(BEST[2025]['mile']), bm26=mmss(BEST[2026]['mile']), b5k25=mmss(BEST[2025]['k5']), b5k26=mmss(BEST[2026]['k5']),
    b10k25=mmss(BEST[2025]['k10']), b10k26=mmss(BEST[2026]['k10']),
    bh25=hmmss(BEST[2025]['half']), bh26=hmmss(BEST[2026]['half']), bhd=mmss(BEST[2025]['half'] - BEST[2026]['half']),
    # races
    h1_25=hmmss(H25[0]), h2_25=hmmss(H25[1]), h1_26=hmmss(H26[0]), h2_26=hmmss(H26[1]),
    neg25=mmss(H25[0] - H25[1]), pos26=mmss(H26[1] - H26[0]),
    first6_25=mmss(avg(sp25[:6])), last6_25=mmss(avg(sp25[7:])), first6_26=mmss(avg(sp26[:6])), last6_26=mmss(avg(sp26[7:])),
    s1_25=mmss(sp25[0]), s1_26=mmss(sp26[0]), s13_26=mmss(sp26[-1]), fast25=mmss(min(sp25)), fast26=mmss(min(sp26)),
    # course legs
    up=LEG_FT[0], down=-LEG_FT[1], lastft=LEG_FT[2], himi=C[C_HIGH][1],
    upmi=LEGS[2026][0]['mi'], downmi=LEGS[2026][1]['mi'], lastmi=LEGS[2026][2]['mi'],
    up25=mmss(LEGS[2025][0]['pace']), up26=mmss(LEGS[2026][0]['pace']),
    dn25=mmss(LEGS[2025][1]['pace']), dn26=mmss(LEGS[2026][1]['pace']),
    ls25=mmss(LEGS[2025][2]['pace']), ls26=mmss(LEGS[2026][2]['pace']),
    g_start=start_gain, g_up=gain[0], g_down=gain[1], g_last=-gain[2],
)

PAGE = open(os.path.join(HERE, 'running_template.html')).read()
for k, v in V.items():
    for spec in (',.0f', '.0f', '.1f', '.2f', ''):
        key = '{{%s%s}}' % (k, ':' + spec if spec else '')
        if key in PAGE:
            PAGE = PAGE.replace(key, format(v, spec) if spec else str(v))
assert '{{' not in PAGE, PAGE[PAGE.index('{{'):][:40]
open(OUT, 'w').write(PAGE)
print('wrote', os.path.normpath(OUT))
for k in sorted(V):
    if not (k.startswith('f') and k[1:].isdigit()):
        print(' ', k, V[k] if isinstance(V[k], str) else round(V[k], 2))

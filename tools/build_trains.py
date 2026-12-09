#!/usr/bin/env python3
"""Extrait du GTFS SNCF les trains directs entre chaque gare et Paris.
Usage : build_trains.py <dossier_gtfs> <dossier_sortie>
Sortie : index.json = {v, gen, start, end, st:[[uic, nom, lat, lon, nb_trains]]}
         <uic>.json = {v, gen, start, n, svc:[calendrier hex], out:[[dep,arr,train,gare_paris,svc]], back:[...]}
Calendrier : bit k = le train circule le jour start + k (jour de service).
dep/arr en minutes depuis minuit du jour de service (peuvent dépasser 1440)."""
import csv, json, sys, os, datetime as dt
from collections import defaultdict
src, out = sys.argv[1], sys.argv[2]
P = lambda f: open(os.path.join(src, f), encoding='utf-8-sig', newline='')
PARIS = {'87113001': 'Paris Est', '87271007': 'Paris Nord', '87384008': 'Paris St-Lazare', '87391003': 'Paris Montparnasse',
         '87391102': 'Paris Montparnasse', '87547000': 'Paris Austerlitz', '87686006': 'Paris Gare de Lyon', '87686667': 'Paris Bercy'}
uic = lambda sid: sid.rsplit('-', 1)[-1].replace('StopArea:OCE', '')
stops = {}
for r in csv.DictReader(P('stops.txt')):
    if r['location_type'] == '1': stops[uic(r['stop_id'])] = (r['stop_name'], round(float(r['stop_lat']), 5), round(float(r['stop_lon']), 5))
rtype = {r['route_id']: r['route_type'] for r in csv.DictReader(P('routes.txt'))}
trips = {}
for r in csv.DictReader(P('trips.txt')):
    if rtype.get(r['route_id']) == '2': trips[r['trip_id']] = (r['service_id'], r['trip_headsign'])
# mode commercial depuis le stop_id (OCETGV INOUI-…, OCEOUIGO-…)
def mode(sid):
    m = sid.split(':OCE', 1)[-1].rsplit('-', 1)[0]
    return {'Train TER': 'TER', 'TGV INOUI': 'TGV INOUI', 'INTERCITES': 'Intercités', 'INTERCITES de nuit': 'Intercités de nuit'}.get(m, m)
hm = lambda t: (lambda h, m, s: int(h) * 60 + int(m))(*t.split(':'))
seq = defaultdict(list)
for r in csv.DictReader(P('stop_times.txt')):
    t = r['trip_id']
    if t in trips: seq[t].append((int(r['stop_sequence']), uic(r['stop_id']), hm(r['arrival_time']), hm(r['departure_time']), r['pickup_type'], r['drop_off_type'], r['stop_id']))
dates = defaultdict(set)
for r in csv.DictReader(P('calendar_dates.txt')):
    if r['exception_type'] == '1': dates[r['service_id']].add(r['date'])
alld = sorted(d for s in dates.values() for d in s)
d0 = dt.datetime.strptime(alld[0], '%Y%m%d').date(); N = (dt.datetime.strptime(alld[-1], '%Y%m%d').date() - d0).days + 1
bits = {}
def svc(sid):
    if sid not in bits:
        b = 0
        for d in dates.get(sid, ()): b |= 1 << (dt.datetime.strptime(d, '%Y%m%d').date() - d0).days
        bits[sid] = b
    return bits[sid]
acc = {}
for t, L in seq.items():
    L.sort(); sid, head = trips[t]
    if not dates.get(sid): continue
    pi = [i for i, x in enumerate(L) if x[1] in PARIS]
    if not pi: continue
    for i, x in enumerate(L):
        if x[1] in PARIS or x[1] not in stops: continue
        for j in pi:
            p = L[j]
            if i < j and x[4] != '1' and p[5] != '1': dirn, dep, arr = 'out', x[3], p[2]
            elif j < i and p[4] != '1' and x[5] != '1': dirn, dep, arr = 'back', p[3], x[2]
            else: continue
            no = (mode(x[6]) + ' ' + head).strip()
            k = (x[1], dirn, dep, arr, no, PARIS[p[1]])
            acc[k] = acc.get(k, 0) | svc(sid)
# un même train sur plusieurs calendriers = une seule ligne ; un fichier par gare
os.makedirs(out, exist_ok=True)
for f in os.listdir(out):
    if f.endswith('.json'): os.remove(os.path.join(out, f))
gen = dt.date.today().isoformat()
st = defaultdict(lambda: {'out': [], 'back': []})
for (u, dirn, dep, arr, no, pa), b in sorted(acc.items()): st[u][dirn].append((dep, arr, no, pa, b))
idx = []
for u, e in sorted(st.items()):
    svcIdx, svcList = {}, []
    def S(b):
        h = format(b, 'x')
        if h not in svcIdx: svcIdx[h] = len(svcList); svcList.append(h)
        return svcIdx[h]
    rec = {'v': 1, 'gen': gen, 'start': d0.isoformat(), 'n': stops[u][0], 'svc': svcList,
           'out': [[a, b, c, d, S(x)] for a, b, c, d, x in e['out']], 'back': [[a, b, c, d, S(x)] for a, b, c, d, x in e['back']]}
    json.dump(rec, open(os.path.join(out, u + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    idx.append([u, stops[u][0], stops[u][1], stops[u][2], len(e['out']) + len(e['back'])])
end = (d0 + dt.timedelta(days=N - 1)).isoformat()
json.dump({'v': 1, 'gen': gen, 'start': d0.isoformat(), 'end': end, 'st': idx}, open(os.path.join(out, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
tot = sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out))
print(len(idx), 'gares,', sum(x[4] for x in idx), 'horaires, du', d0, 'au', end, ',', tot, 'octets')

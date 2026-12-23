#!/usr/bin/env python3
"""Crea l'archivio Navicamper (soste, acqua, scarichi, limiti, autovelox, Tutor) da un estratto OpenStreetMap.
Uso: crea_dati.py filtrato.osm.pbf paese.poly it Italia cartella_uscita
Dati © OpenStreetMap contributors, licenza ODbL."""
import gzip, json, os, sys, datetime
import osmium

CAR = {'motorway','trunk','primary','secondary','tertiary','unclassified','residential','service','living_street','road',
       'motorway_link','trunk_link','primary_link','secondary_link','tertiary_link'}
LIM = ['maxheight','maxheight:physical','maxwidth','maxwidth:physical','maxweight','maxlength']
COND = ['access:conditional','motor_vehicle:conditional','vehicle:conditional','motorcar:conditional']
ROADTAGS = LIM + COND + ['motorhome','seasonal','winter_service','highway','maxspeed','enforcement']
POITAGS = ['name','brand','operator','tourism','amenity','fee','charge','capacity','maxheight','maxlength','maxweight','opening_hours',
    'phone','drinking_water','water_point','sanitary_dump_station','sanitary_dump_station:grey_water','sanitary_dump_station:chemical_toilet',
    'chemical_toilet','power_supply','toilets','shower','internet_access','dog','pets','motorhome','caravans','hgv','fuel:lpg']

def is_poi(t):
    a, k = t.get('amenity'), t.get('tourism')
    return (k == 'caravan_site' or a in ('sanitary_dump_station', 'water_point')
        or (k == 'camp_site' and (t.get('caravans') == 'yes' or t.get('motorhome') == 'yes'))
        or (a == 'parking' and t.get('motorhome') in ('yes', 'designated', 'no'))
        or (a == 'fuel' and t.get('fuel:lpg') == 'yes')
        or (a == 'car_wash' and (t.get('motorhome') == 'yes' or t.get('hgv') == 'yes')))

def is_road(t):
    h = t.get('highway')
    if h not in CAR: return False
    return any(k in t for k in LIM + COND) or t.get('motorhome') == 'no' or t.get('seasonal') in ('yes', 'summer') or t.get('winter_service') == 'no'

def keep(t, ks): return {k: t[k] for k in ks if k in t}
def c(lat, lon): return f'{round(lat*1e5)},{round(lon*1e5)}'

class Rel(osmium.SimpleHandler):
    """Primo giro: i Tutor (relazioni) e i nodi che servono."""
    def __init__(s): super().__init__(); s.rels = []; s.need = set()
    def relation(s, r):
        if r.tags.get('enforcement') == 'average_speed':
            m = [(x.ref, x.role) for x in r.members if x.type == 'n']
            s.rels.append((r.id, keep(dict(r.tags), ROADTAGS), m)); s.need.update(x for x, _ in m)

class Main(osmium.SimpleHandler):
    def __init__(s, need): super().__init__(); s.need = need; s.loc = {}; s.out = []; s.n = {'P': 0, 'L': 0, 'T': 0}
    def add(s, k, i, coords, tags):
        s.out.append('\t'.join((k, i, coords, json.dumps(tags, ensure_ascii=False, separators=(',', ':'))))); s.n[k] += 1
    def node(s, n):
        if n.id in s.need: s.loc[n.id] = (n.location.lat, n.location.lon)
        if not n.tags: return
        t = dict(n.tags); p = c(n.location.lat, n.location.lon)
        if is_poi(t): s.add('P', f'node{n.id}', p, keep(t, POITAGS))
        if t.get('highway') == 'speed_camera' or any(k in t for k in ('maxheight', 'maxwidth', 'maxweight')) and not t.get('amenity'):
            s.add('L', f'node{n.id}', p, keep(t, ROADTAGS))
    def way(s, w):
        t = dict(w.tags); poi, road = is_poi(t), is_road(t)
        if not (poi or road): return
        pts = [(x.lat, x.lon) for x in w.nodes if x.location.valid()]
        if not pts: return
        if poi: s.add('P', f'way{w.id}', c(sum(a for a, _ in pts)/len(pts), sum(b for _, b in pts)/len(pts)), keep(t, POITAGS))
        if road and len(pts) > 1: s.add('L', f'way{w.id}', ';'.join(c(a, b) for a, b in pts), keep(t, ROADTAGS))

def poly(path):
    rings, cur = [], None
    for l in open(path).read().splitlines()[1:]:
        q = l.split()
        if not q: continue
        if q[0] == 'END': cur = None; continue
        if cur is None:
            cur = []
            if not q[0].startswith('!'): rings.append(cur)
        else: cur.append([round(float(q[1]), 4), round(float(q[0]), 4)])
    return rings

def main():
    src, pol, pid, name, out = sys.argv[1:6]
    r = Rel(); r.apply_file(src)
    m = Main(r.need); m.apply_file(src, locations=True)
    for i, tags, mem in r.rels:
        ok = [(m.loc[x], role) for x, role in mem if x in m.loc]
        if len(ok) >= 2: m.add('T', f'relation{i}', ';'.join(c(*p) for p, _ in ok), {**tags, '_r': ','.join(role for _, role in ok)})
    os.makedirs(out, exist_ok=True)
    f = os.path.join(out, pid + '.txt.gz')
    with gzip.GzipFile(f, 'wb', 9, mtime=0) as g: g.write('\n'.join(m.out).encode())
    ix = os.path.join(out, 'index.json')
    d = json.load(open(ix)) if os.path.exists(ix) else {'v': 1, 'packs': []}
    d['packs'] = [x for x in d['packs'] if x['id'] != pid] + [{'id': pid, 'name': name, 'date': datetime.date.today().isoformat(),
        'size': os.path.getsize(f), 'rings': poly(pol)}]
    json.dump(d, open(ix, 'w'), ensure_ascii=False, separators=(',', ':'))
    print(name, m.n, os.path.getsize(f)//1024, 'KB')
    # se manca quasi tutto è un errore a monte: meglio tenere l'archivio di prima
    if '--prova' not in sys.argv and m.n['P'] + m.n['L'] < 100: sys.exit('Troppo pochi dati: non pubblico')
if __name__ == '__main__': main()

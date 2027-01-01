#!/bin/sh
# Assemble the revaluation map page from its parts.
cd "$(dirname "$0")"
python3 -c "import json;d=json.load(open('reval_data.json'));json.dump(d,open('reval_data.min.json','w'),separators=(',',':'))"
# price growth since July 2019-June 2020 by neighborhood and ward, from price_index.py (homes only; actual sales)
python3 - <<'PY'
import json
R = json.load(open('price_index.json'))
def last(ser):
    x = ser[-1]
    return None if x.get('idx') is None else dict(g=round(x['idx'] / 100 - 1, 4), lo=round(x['lo'] / 100 - 1, 4), hi=round(x['hi'] / 100 - 1, 4))
def make(R):
    out = dict(city={}, hoods={}, wards={}, period=[R['labels'][str(R['years'][0])], R['labels'][str(R['years'][-1])]])
    for seg, S in R['segments'].items():
        out['city'][seg] = dict(last(S['city']), n=S['info']['n'])
        for kind in ('hoods', 'wards'):
            for h, v in S.get(kind, {}).items():
                e = last(v['series'])
                out[kind].setdefault(h, {})[seg] = dict(e, n=v['n']) if e else dict(n=v['n'])
                # Dec 8, 2026: mark a growth figure as less certain when a few sales drive it (price_index.py 'check')
                c = v.get('check')
                if e and c:
                    why = []
                    if c['one_sale'] >= 5: why.append(f"one sale moves it {c['one_sale']:.0f} points")
                    if c['width'] >= 35: why.append(f"wide 90% range ({e['lo']*100:+.0f}% to {e['hi']*100:+.0f}%)")
                    if c['one_building'] >= 0.5: why.append(f"{c['one_building']*100:.0f}% of its sales are in one building")
                    if why: out[kind][h][seg]['weak'] = why
    return out
out = make(R)
# Dec 8, 2026: the smoothed (random-walk) index from price_index_rw.py, behind the map's "Smoothed" toggle
_rw = make(json.load(open('price_index_rw.json'))); out['rw'] = dict(city=_rw['city'], hoods=_rw['hoods'], wards=_rw['wards'])
out['deflator'] = [c['factor'] for c in json.load(open('cpi_jul_jun.json')) if c['year'] == R['years'][-1]][0]   # CPI-U less shelter, last year / first
json.dump(out, open('price_growth.min.json', 'w'), separators=(',', ':'))
# Dec 8, 2026: street centerlines from OpenStreetMap (core/data/streets/jc_streets_osm_2026-11-25.json, major and minor), in parcel units
# ((lon - origin) * 1e5, (lat - origin) * 1e5)
_o = json.load(open('parcels.json'))['origin']
_s = json.load(open('../core/data/streets/jc_streets_osm_2026-11-25.json'))
st = {k: [[round((l[i] - _o[0]) * 1e5) if i % 2 == 0 else round((l[i] - _o[1]) * 1e5) for i in range(len(l))] for l in v] for k, v in _s.items()}
json.dump(st, open('streets.min.json', 'w'), separators=(',', ':'))
PY
{ cat page_top.html page_body.html
  printf '<script type="application/json" id="d">'; cat reval_data.min.json; printf '</script>\n'
  printf '<script type="application/json" id="p">'; cat parcels.json; printf '</script>\n'
  printf '<script type="application/json" id="g">'; cat shapes.json; printf '</script>\n'
  printf '<script type="application/json" id="pg">'; cat price_growth.min.json; printf '</script>\n'
  printf '<script type="application/json" id="st">'; cat streets.min.json; printf '</script>\n'
  printf '<script>\n'; cat page_script.js; printf '</script>\n'; } > jc-revaluation-map.html

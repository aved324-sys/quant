"""Build D_snap.json from get_option_quotes results found in Claude session transcripts.

Usage: spxw_snap_parse.py --date D --ids IDS_FILE --spx S --spx-ts TS --vix V --captured-at TS --out OUT [--note TEXT]
IDS_FILE lines: "strike type instrument_id". Checks: every id quoted on D, bid<=mark<=ask,
deltas strictly decreasing by strike per type (skipping null and |delta|>=0.95).
"""
import argparse, glob, json, os

ap = argparse.ArgumentParser()
for a in ('date', 'ids', 'spx', 'spx-ts', 'vix', 'captured-at', 'out'):
    ap.add_argument('--' + a, required=True)
ap.add_argument('--note', default='')
ap.add_argument('--transcripts', default=os.path.expanduser('~/.claude/projects/*/*.jsonl'))
A = ap.parse_args()

ids = {}
for l in open(A.ids):
    k, t, i = l.split(); ids[i] = (int(k), t)
quotes = {}
tag = A.date + 'T'

def walk(o):
    if isinstance(o, str):
        if '"implied_volatility"' in o and tag in o:
            try: d = json.loads(o)
            except Exception: return
            for r in d.get('data', {}).get('results', []):
                q = r.get('quote', {})
                if q.get('instrument_id') in ids and q.get('updated_at', '').startswith(A.date):
                    quotes[q['instrument_id']] = q
    elif isinstance(o, dict):
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        for v in o: walk(v)

for p in glob.glob(A.transcripts):
    for l in open(p):
        if tag in l and 'implied_volatility' in l:
            try: walk(json.loads(l))
            except Exception: pass

missing = set(ids) - set(quotes)
assert not missing, ('missing quotes', [ids[m] for m in missing])
f = lambda x: None if x is None else float(x)
rows = []
for i, q in quotes.items():
    k, t = ids[i]
    rows.append(dict(strike=k, type=t, id=i, bid=f(q['bid_price']), ask=f(q['ask_price']), mark=f(q['mark_price']),
                     iv=f(q['implied_volatility']), delta=f(q['delta']), gamma=f(q['gamma']), theta=f(q['theta']),
                     vega=f(q['vega']), oi=q['open_interest'], volume=q['volume'], updated_at=q['updated_at']))
rows.sort(key=lambda r: (r['strike'], r['type']))
for r in rows: assert r['bid'] <= r['mark'] <= r['ask'], r
for t in ('call', 'put'):
    ds = [r['delta'] for r in rows if r['type'] == t and r['delta'] is not None and abs(r['delta']) < 0.95]
    assert all(a > b for a, b in zip(ds, ds[1:])), (t, ds)
nulls = ['%d%s' % (r['strike'], r['type'][0].upper()) for r in rows if r['delta'] is None]
note = (A.note + ' ' if A.note else '') + ('Null greeks/iv (deep ITM): %s. ' % ', '.join(nulls) if nulls else 'All contracts have greeks. ') \
    + 'Monotonic delta check skips |delta|>=0.95. Parsed programmatically from tool output.'
snap = dict(date=A.date, kind='snap', captured_at=A.captured_at, spx=float(A.spx), spx_ts=A.spx_ts, vix=float(A.vix),
            expiry=A.date, note=note, contracts=rows)
json.dump(snap, open(A.out, 'w'), indent=1)
print(len(rows), 'ok;', note)
for r in rows:
    if r['delta'] is not None and 0.1 < abs(r['delta']) < 0.2: print(r['strike'], r['type'], r['delta'], r['mark'])

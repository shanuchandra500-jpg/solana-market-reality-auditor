"""v0.4.0 evidence audit. Offline replay or bounded live discovery; never trades."""
import argparse, csv, datetime as dt, getpass, html, json, math, os, webbrowser
from pathlib import Path
from collections import Counter
import diverse as v3
from audit import USDC, MINT, num, ROOT, metrics

VERSION='0.4.0'
THRESHOLDS=(0,1000,10000,100000)
# Diagnostic heuristics, not calibrated risk or execution thresholds.
SPIKE_RATIO=5.0

def positive(x):
    n=num(x)
    return n if n is not None and n>0 else None

def eligible_pools(rows):
    # Ignore duplicate addresses. A conflicting duplicate is not reliable evidence.
    grouped={}; conflict=set()
    for r in rows:
        a=r.get('address')
        if not isinstance(a,str) or not a:continue
        if a in grouped and grouped[a]!=r:conflict.add(a)
        grouped[a]=r
    return [r for a,r in grouped.items() if a not in conflict and positive(r.get('price')) and positive(r.get('reserve'))]

def comparison(rows,threshold=0,counter=None):
    all_rows=eligible_pools(rows)
    subset=[r for r in all_rows if float(r['reserve'])>=threshold and (counter is None or r.get('counter_mint')==counter)]
    total=sum(float(r['reserve']) for r in all_rows)
    included=sum(float(r['reserve']) for r in subset)
    lo=min(subset,key=lambda r:float(r['price'])) if subset else None
    hi=max(subset,key=lambda r:float(r['price'])) if subset else None
    spread=(float(hi['price'])/float(lo['price'])-1)*100 if len(subset)>=2 else None
    return dict(min_reserve_usd=threshold,counter_mint=counter,pools=len(subset),excluded_pools=len(all_rows)-len(subset),included_reserve_usd=included if subset else None,retained_reserve_pct=included/total*100 if total else None,spread_pct=spread,low_pool=lo,high_pool=hi)

def anomaly_rows(history):
    result=[]
    for c in history.get('candles',[]):
        o,h,l,cl=[positive(c.get(k)) for k in ('open','high','low','close')]
        if None in (o,h,l,cl) or not l<=min(o,cl)<=max(o,cl)<=h:continue
        # Use the candle body endpoints as anchors, not an assumed true price.
        high_ratio=h/max(o,cl); low_ratio=min(o,cl)/l
        flags=[]
        if high_ratio>=SPIKE_RATIO:flags.append('High / upper body ≥ 5×')
        if low_ratio>=SPIKE_RATIO:flags.append('Lower body / low ≥ 5×')
        if flags:result.append(dict(date=c.get('date'),timestamp=c.get('timestamp'),open=o,high=h,low=l,close=cl,volume=c.get('volume'),high_ratio=high_ratio,low_ratio=low_ratio,flags='; '.join(flags)))
    return result

def assess(d):
    rows=d.get('pools',[])
    full=comparison(rows); min1=comparison(rows,1000); direct=comparison(rows,1000,USDC)
    all_thresholds=[comparison(rows,t) for t in THRESHOLDS]
    direct_thresholds=[comparison(rows,t,USDC) for t in THRESHOLDS]
    daily=anomaly_rows(d.get('daily',{}));hourly=anomaly_rows(d.get('hourly',{}))
    notes=[]
    a,b=full['spread_pct'],min1['spread_pct']
    if a is None:notes.append('Insufficient priced pools for cross-pool dispersion.')
    elif b is None:notes.append('Fewer than two pools meet the $1,000 reserve filter; filtered spread unknown.')
    elif a>0 and b<=a*.5:notes.append('Spread contracts by at least half after the $1,000 reserve filter; investigate excluded extremes.')
    else:notes.append('Reserve filtering does not reduce the measured spread by at least half.')
    if direct['spread_pct'] is None:notes.append('Fewer than two eligible pools paired with the exact canonical Solana USDC mint; same-counterasset comparison unknown.')
    else:notes.append('Canonical USDC-paired comparison available; reported USD prices are still indexed observations, not executable quotes.')
    if daily or hourly:notes.append('Extreme OHLCV wick(s) flagged for investigation; no cause or data error is established.')
    else:notes.append('No extreme wicks flagged in available validated candles; absent history cannot establish reliability.')
    return dict(method_version=VERSION,raw=full,filtered=min1,usdc=direct,thresholds=all_thresholds,usdc_thresholds=direct_thresholds,daily_anomalies=daily,hourly_anomalies=hourly,notes=notes)

def money(n):
    if n is None:return 'Unknown'
    if 0<abs(n)<.01:return f'${n:.8g}'
    return f'${n:,.2f}'
def pct(n):return 'Unknown' if n is None else f'{n:,.2f}%'
def esc(v):return html.escape(str(v),quote=True)

def evidence_section(d):
    r=d['reliability']; rows=[]
    for label,c in [('All priced pools',r['raw']),('Reserves ≥ $1,000',r['filtered']),('Exact USDC mint · reserves ≥ $1,000',r['usdc'])]:
        rows.append(f'<tr><td>{esc(label)}</td><td>{c["pools"]}</td><td>{esc(pct(c["spread_pct"]))}</td><td>{esc(pct(c["retained_reserve_pct"]))}</td></tr>')
    variants=[]
    for a,b in zip(r['thresholds'],r['usdc_thresholds']):
        variants.append(f'<tr><td>{esc(money(a["min_reserve_usd"]))}</td><td>{a["pools"]}</td><td>{esc(pct(a["spread_pct"]))}</td><td>{b["pools"]}</td><td>{esc(pct(b["spread_pct"]))}</td></tr>')
    extremes=[]
    for label,c in [('All priced pools',r['raw']),('Reserves ≥ $1,000',r['filtered']),('Exact USDC mint',r['usdc'])]:
        for edge in ('low_pool','high_pool'):
            p=c[edge]
            if p:extremes.append(dict(scope=label,edge=edge.replace('_pool',''),pool=p.get('name'),address=p.get('address'),price=p.get('price'),reserve=p.get('reserve'),volume=p.get('volume'),counter_mint=p.get('counter_mint')))
    anomalies=[]
    for unit,key in [('Daily','daily_anomalies'),('Hourly','hourly_anomalies')]:
        for a in r[key]:anomalies.append(dict(resolution=unit,**a))
    return '<h2>Evidence reliability · v0.4.0</h2><section><h3>Does the spread survive comparable-pool filters?</h3><table><thead><tr><th>Comparison</th><th>Pools</th><th>Price spread</th><th>Sampled reserves retained</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table><p>Spread = (highest / lowest − 1) × 100. The reserve filter uses reported total pool reserves, not available sale depth. USDC filtering matches the exact mint, not a ticker. Two or more distinct priced pools are required. Retained reserve share uses the original eligible pool sample as denominator.</p><h3>Reserve-threshold sensitivity</h3><table><thead><tr><th>Minimum reserve</th><th>All pairs: pools</th><th>All pairs: spread</th><th>USDC pairs: pools</th><th>USDC pairs: spread</th></tr></thead><tbody>'+''.join(variants)+'</tbody></table><h3>Evidence-based conclusions</h3><ul>'+''.join('<li>'+esc(n)+'</li>' for n in r['notes'])+'</ul><details><summary>Inspect extreme-price pool evidence</summary>'+v3.table(extremes,[('scope','Scope'),('edge','Extreme'),('pool','Pool'),('price','USD price'),('reserve','USD reserves'),('volume','24h volume'),('counter_mint','Counter mint'),('address','Pool address')])+'</details></section><h2>Historical price anomaly screen</h2><section><p>Flags a high at least 5× the upper open/close body, or a low at most one-fifth the lower body. A heuristic flag is not proof of manipulation, a bad trade, or an API error. Hourly and daily flags can overlap; they are not independent events.</p>'+v3.table(anomalies,[('resolution','Resolution'),('date','UTC'),('open','Open'),('high','High'),('low','Low'),('close','Close'),('high_ratio','High/body ×'),('low_ratio','Body/low ×'),('flags','Flag')])+ '<p>Daily coverage: '+esc(d['daily']['covered'])+'/'+esc(d['daily']['expected'])+'; hourly coverage: '+esc(d['hourly']['covered'])+'/'+esc(d['hourly']['expected'])+'. Original candles remain unchanged below.</p></section>'

def decorate(audits):
    for d in audits:d['reliability']=assess(d)
    return audits

def render_dashboard(audits,mode,notes):
    rows=[]
    for i,d in enumerate(audits,1):
        a=d['candidate']; r=d['reliability']; m=d['metrics']; group=a.get('sample_group','Unknown')
        label=a.get('symbol') or a.get('label') or d['mint']; n=len(r['daily_anomalies'])+len(r['hourly_anomalies'])
        cells=[f'<strong>{esc(label)}</strong><small>{esc(group)}</small>',esc(money(m['priced_reserve_usd'])),esc(pct(r['raw']['spread_pct']))+f'<small>{r["raw"]["pools"]} pools</small>',esc(pct(r['filtered']['spread_pct']))+f'<small>{r["filtered"]["pools"]} pools</small>',esc(pct(r['usdc']['spread_pct']))+f'<small>{r["usdc"]["pools"]} pools</small>',f'{n} flags<small>{d["daily"]["covered"]}/7 d · {d["hourly"]["covered"]}/24 h</small>',f'<a class="action" href="token_{i}.html">Open audit</a>']
        attrs={'search':(str(label)+' '+str(a.get('label',''))+' '+d['mint']).casefold(),'group':group,'reserve':m['priced_reserve_usd'],'raw':r['raw']['spread_pct'],'filtered':r['filtered']['spread_pct'],'usdc':r['usdc']['spread_pct'],'flags':n}
        heads=['Market','Sampled reserves','Raw spread','≥ $1k spread','USDC ≥ $1k','OHLCV evidence','Audit']
        rows.append('<tr '+' '.join(f'data-{k}="{esc(v if v is not None else "")}"' for k,v in attrs.items())+'>'+''.join(f'<td data-label="{esc(h)}">{c}</td>' for h,c in zip(heads,cells))+'</tr>')
    stats=[('Tokens audited',len(audits)),('Raw comparisons',sum(d['reliability']['raw']['spread_pct'] is not None for d in audits)),('USDC filtered comparisons',sum(d['reliability']['usdc']['spread_pct'] is not None for d in audits)),('Tokens with wick flags',sum(bool(d['reliability']['daily_anomalies'] or d['reliability']['hourly_anomalies']) for d in audits)),('RPC matches',sum(t.get('rpc_check')=='successful transaction; mint observed' for d in audits for t in d['trades']))]
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Market Reality Auditor | Evidence reliability</title><style>'+v3.CSS+'</style><main><header><div class="mode">'+esc(mode)+'</div><h1>Solana Market Reality Auditor</h1><p class="muted">Market evidence, not trading signals · v0.4.0</p></header><div class="grid">'+''.join(f'<div class="metric"><small>{esc(k)}</small><strong>{n}</strong></div>' for k,n in stats)+'</div><section><h2>Price evidence under progressively stricter filters</h2><p>Compare the raw spread with reserve-filtered and exact USDC-paired observations. Investigate historical candle flags in the individual audits.</p><div class="controls"><label>Search<input id="search" type="search" placeholder="Symbol, name or mint"></label><label>Discovery group<select id="group"><option value="">All groups</option>'+''.join(f'<option>{esc(g)}</option>' for g,_ in v3.GROUPS)+'</select></label><label>Sort by<select id="sort"><option value="reserve">Sampled reserves</option><option value="raw">Raw spread</option><option value="filtered">Reserve-filtered spread</option><option value="usdc">USDC-filtered spread</option><option value="flags">Wick flags</option></select></label><span id="count" aria-live="polite"></span></div><table><thead><tr>'+''.join('<th>'+esc(h)+'</th>' for h in ['Market','Sampled reserves','Raw spread','≥ $1k spread','USDC ≥ $1k','OHLCV evidence','Audit'])+'</tr></thead><tbody id="rows">'+''.join(rows)+'</tbody></table><p class="foot">Thresholds are diagnostic choices, not verified executable depth. Missing evidence is unknown. Same-counterasset filtering uses the exact USDC mint. Daily and hourly flags may overlap.</p><p><a href="reliability_summary.csv" download>Reliability CSV</a> · <a href="summary.csv" download>Original comparison CSV</a> · <a href="audits.json" download>Private audit JSON</a></p></section><section><h2>Collection and limitations</h2>'+''.join('<p>'+esc(n)+'</p>' for n in notes)+'<p>Data: <a href="https://www.coingecko.com/en/api">CoinGecko API</a> · optional Solana RPC. Keep live data private unless redistribution permitted. No wallet or transaction submission.</p></section></main><script>const q=document.querySelector("#search"),g=document.querySelector("#group"),s=document.querySelector("#sort"),b=document.querySelector("#rows");function update(){let n=0;let rows=[...b.rows];rows.sort((a,c)=>{let x=a.dataset[s.value],y=c.dataset[s.value];return x===""||y===""?(x===y?0:x===""?1:-1):Number(y)-Number(x)});for(let r of rows){b.appendChild(r);r.hidden=!(r.dataset.search.includes(q.value.toLowerCase())&&(!g.value||r.dataset.group===g.value));if(!r.hidden)n++}document.querySelector("#count").textContent=n+" shown"}q.oninput=update;g.onchange=update;s.onchange=update;update();</script></html>'

def write_results(folder,audits,mode,notes,evidence=None):
    decorate(audits);v3.write_results(folder,audits,mode,notes,evidence)
    for i,d in enumerate(audits,1):
        p=folder/f'token_{i}.html';s=p.read_text(encoding='utf-8');s=s.replace('<h2>01 · Price and liquidity evidence</h2>',evidence_section(d)+'<h2>01 · Price and liquidity evidence</h2>',1);p.write_text(s,encoding='utf-8')
    (folder/'report.html').write_text(render_dashboard(audits,mode,notes),encoding='utf-8')
    fields=['mint','symbol','raw_spread_pct','raw_pools','filtered_spread_pct','filtered_pools','retained_reserve_pct','usdc_spread_pct','usdc_pools','daily_flags','hourly_flags']
    with (folder/'reliability_summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for d in audits:
            r=d['reliability'];row=dict(mint=d['mint'],symbol=d['candidate'].get('symbol'),raw_spread_pct=r['raw']['spread_pct'],raw_pools=r['raw']['pools'],filtered_spread_pct=r['filtered']['spread_pct'],filtered_pools=r['filtered']['pools'],retained_reserve_pct=r['filtered']['retained_reserve_pct'],usdc_spread_pct=r['usdc']['spread_pct'],usdc_pools=r['usdc']['pools'],daily_flags=len(r['daily_anomalies']),hourly_flags=len(r['hourly_anomalies']));w.writerow({k:v3.safe_csv(v) for k,v in row.items()})
    diagfile=folder/'diagnostic_counts.json';diag=json.loads(diagfile.read_text(encoding='utf-8'));diag.update(version=VERSION,raw_comparisons=sum(d['reliability']['raw']['spread_pct'] is not None for d in audits),reserve_filtered_comparisons=sum(d['reliability']['filtered']['spread_pct'] is not None for d in audits),usdc_filtered_comparisons=sum(d['reliability']['usdc']['spread_pct'] is not None for d in audits),daily_wick_flags=sum(len(d['reliability']['daily_anomalies']) for d in audits),hourly_wick_flags=sum(len(d['reliability']['hourly_anomalies']) for d in audits));diagfile.write_text(json.dumps(diag,indent=2),encoding='utf-8')

def demo():
    ds=v3.demo_diverse();d=ds[0]
    # Invented example, not copied market data. Thin pool exaggerates the raw spread.
    for i,p in enumerate(d['pools']):p['counter_mint']=USDC if i<2 else 'fictional-other';p['price']=[100,101,70][i];p['reserve']=[80000,20000,4][i]
    d['metrics']=metrics(d['pools']);end=d['daily']['end_utc'];d['daily']=v3.parse_history({'meta':{'base':{'address':d['mint']}},'data':{'attributes':{'ohlcv_list':[[end-86400,100,800,99,101,500]]}}},d['mint'],'base','day',end)
    d['history'].update(candles=d['daily']['candles'],covered_days=d['daily']['covered'],positive_volume_days=d['daily']['positive_volume'],volume_sum=d['daily']['volume_sum'],missing_days=7-d['daily']['covered']);return ds

def load_replay(path):
    path=Path(path)
    if path.is_dir():path=path/'audits.json'
    if path.name!='audits.json':raise ValueError('Select the v0.3.0 audits.json or its containing folder.')
    if path.stat().st_size>50_000_000:raise ValueError('Audit JSON exceeds local replay limit.')
    payload=json.loads(path.read_text(encoding='utf-8'));mode=payload.get('mode','');audits=payload.get('audits')
    if not mode.startswith('LIVE') or not isinstance(audits,list) or not 1<=len(audits)<=20:raise ValueError('Replay requires a nonempty LIVE v0.3.0 audit, not the synthetic demo.')
    for d in audits:
        if not d.get('mode','').startswith('LIVE') or not MINT.fullmatch(d.get('mint','')) or not all(k in d for k in ('candidate','metrics','pools','trades','quotes','notes','daily','hourly','history','generated_at','history_pool')):raise ValueError('Unrecognized v0.3.0 live audit schema.')
    return audits,mode+' · OFFLINE REPLAY (original observation times)',list(payload.get('notes',[]))+['Reanalysed previously collected local evidence; no new API requests. Original per-token timestamps preserved.']

def is_live_replay(path):
    try:load_replay(path);return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return False

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--demo',action='store_true');g.add_argument('--replay',nargs='?',const='');g.add_argument('--live',action='store_true');p.add_argument('--limit',type=int,default=8,choices=range(1,21));p.add_argument('--no-browser',action='store_true');a=p.parse_args();c=None
    if a.demo:audits=demo();mode='SYNTHETIC DEMO — NOT LIVE DATA';notes=['Invented fixtures. No requests made.']
    elif a.replay is not None:
        previous=ROOT.parent/'Solana_Market_Reality_Auditor_v0.3.0'/'private_results'
        candidates=sorted(previous.glob('diverse_*/audits.json'),reverse=True)
        default=next((p for p in candidates if is_live_replay(p)),None)
        path=a.replay or input(f'Path to earlier LIVE audits.json'+(f' (Enter for {default})' if default else '')+': ').strip().strip('"') or (str(default) if default else '')
        if not path:raise SystemExit('No previous live file selected. Paste the path to audits.json or its folder.')
        try:audits,mode,notes=load_replay(path)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:raise SystemExit('Replay stopped: '+str(e))
    else:
        key=(os.environ.get('COINGECKO_API_KEY') or getpass.getpass('CoinGecko Pro API key (hidden): ')).strip()
        if not key:raise SystemExit('No key supplied.')
        c=v3.BatchClient(key);audits=[];mode='LIVE — bounded stratified sample';epoch=int(dt.datetime.now(dt.timezone.utc).timestamp());candidates,notes=v3.discover_live(c,a.limit)
        for i,d in enumerate(candidates,1):
            if c.cg_blocked:notes.append('Stopped on access/rate limit response.');break
            print(f'Auditing {i}/{len(candidates)} · {d["sample_group"]}',flush=True);audits.append(v3.audit_diverse(c,d,epoch))
        if not audits:mode='LIVE — incomplete'
    folder=ROOT/'private_results'/('reliability_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));write_results(folder,audits,mode,notes,c.evidence if c else None);print('Report:',folder/'report.html');print('Diagnostic counts:',folder/'diagnostic_counts.json');print('Share only permitted data; never share keys.')
    if not a.no_browser:webbrowser.open((folder/'report.html').as_uri())
if __name__=='__main__':main()

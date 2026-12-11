"""v0.3.0: bounded, stratified discovery and transparent activity coverage."""
import argparse, datetime as dt, getpass, html, json, os, webbrowser, csv
from collections import Counter, defaultdict
from batch import (BatchClient, ROOT, SOL, USDC, MINT, addr, pool_rows, metrics,
                   sample_trade, check_tx, now, num, fmt, table, summaries,
                   demo_batch, safe_csv, report)

GROUPS = [
 ('New pools', dict(pool_created_hour_max=24, sort='pool_created_at_desc')),
 ('Established pools', dict(pool_created_hour_min=168, sort='h24_volume_usd_desc')),
 ('Thin-reserve pools', dict(pool_created_hour_min=24, reserve_in_usd_max=5000, sort='reserve_in_usd_asc')),
]
BASE = dict(networks='solana', reserve_in_usd_min=1000, fdv_usd_max=10000000,
            include='base_token,quote_token,dex', page=1)
EXPECTED_ERRORS=(RuntimeError,ValueError,TypeError,KeyError,AttributeError)

def discovery_candidates(pages, limit):
    """Deduplicate across strata. Prioritize repeated pool evidence in established stratum."""
    groups={g:[] for g,_ in GROUPS}; bymint={}; pools=defaultdict(set)
    for group, payload in pages:
        meta={x.get('id'):x.get('attributes',{}) for x in payload.get('included',[]) if x.get('type')=='token'}
        for p in payload.get('data',[]):
            mint=addr(p,'base_token'); a=p.get('attributes',{}); pool=a.get('address')
            if not MINT.fullmatch(mint) or mint in (SOL,USDC) or not isinstance(pool,str) or not MINT.fullmatch(pool):continue
            pools[mint].add(pool)
            if mint not in groups[group]:groups[group].append(mint)
            info=meta.get('solana_'+mint,{})
            if mint not in bymint:
                bymint[mint]=dict(mint=mint,label=str(a.get('name') or mint),symbol=str(info.get('symbol') or ''),name=str(info.get('name') or ''),discovery_pool=pool,discovery_created=a.get('pool_created_at'),strata=[])
            if group not in bymint[mint]['strata']:bymint[mint]['strata'].append(group)
    # An established candidate appearing in several distinct pools is a useful comparison candidate.
    groups['Established pools'].sort(key=lambda m: -len(pools[m]))
    order=['Established pools','New pools','Thin-reserve pools','Established pools']
    seen=set(); out=[]
    while len(out)<limit:
        previous=len(out)
        for group in order:
            while groups[group] and groups[group][0] in seen: groups[group].pop(0)
            if not groups[group]:continue
            mint=groups[group].pop(0);seen.add(mint);d=bymint[mint].copy();d.update(sample_group=group,discovery_pool_count=len(pools[mint]));out.append(d)
            if len(out)==limit:break
        if len(out)==previous:break
    return out

def discover_live(c,limit):
    pages=[]; notes=[]
    for group,params in GROUPS:
        if c.cg_blocked:notes.append(group+': skipped after access/rate limit stop');continue
        try:
            p=c.gecko('/onchain/pools/megafilter',{**BASE,**params});n=len(p['data']);pages.append((group,p));notes.append(f'{group}: {n} discovery pool rows returned.')
        except EXPECTED_ERRORS as e:notes.append(f'{group}: unavailable ({str(e) if isinstance(e,RuntimeError) else type(e).__name__}).')
    candidates=discovery_candidates(pages,limit)
    notes.append('Selected candidates by group: '+', '.join(f'{g}: {sum(d["sample_group"]==g for d in candidates)}' for g,_ in GROUPS)+'. Groups describe discovery filters, not token age or safety.')
    return candidates,notes

def empty_history(unit,end,status='not attempted',returned=None):
    n,step=(7,86400) if unit=='day' else (24,3600)
    return dict(unit=unit,end_utc=end,window_start_utc=end-n*step,expected=n,covered=0,positive_volume=None,volume_sum=None,returned_rows=returned,status=status,candles=[])

def parse_history(payload,mint,side,unit,end):
    meta=payload.get('meta',{}); counterpart=(meta.get(side) or {}).get('address')
    if counterpart!=mint:raise ValueError('OHLCV side/mint identity mismatch')
    result=empty_history(unit,end); n=result['expected']; step=86400 if unit=='day' else 3600
    raw=payload['data']['attributes']['ohlcv_list']
    if not isinstance(raw,list):raise ValueError('OHLCV list malformed')
    result['returned_rows']=len(raw); bytime={};conflicts=set()
    for row in raw:
        if not isinstance(row,list) or len(row)!=6 or type(row[0])!=int:continue
        t=row[0]; vals=[num(v) for v in row[1:]]
        if t%step or not end-step*n<=t<end or any(v is None for v in vals):continue
        o,h,l,c,v=vals
        if min(o,h,l,c)<=0 or not l<=min(o,c)<=max(o,c)<=h:continue
        entry=dict(timestamp=t,date=dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat(),open=o,high=h,low=l,close=c,volume=v)
        if t in bytime and bytime[t]!=entry:conflicts.add(t)
        bytime[t]=entry
    for t in conflicts:bytime.pop(t,None)
    rows=[bytime[t] for t in sorted(bytime)]
    result.update(candles=rows,covered=len(rows),positive_volume=sum(r['volume']>0 for r in rows) if rows else None,volume_sum=sum(r['volume'] for r in rows) if rows else None,status='observed' if rows else ('empty response' if not raw else 'no valid candles in window'))
    return result

def fetch_history(c,mint,p,unit,end):
    n=7 if unit=='day' else 24
    try:
        raw=c.gecko(f'/onchain/networks/solana/pools/{p["address"]}/ohlcv/{unit}',dict(aggregate=1,limit=n,before_timestamp=end,currency='usd',token=p['side'],include_empty_intervals='false'))
        return parse_history(raw,mint,p['side'],unit,end)
    except EXPECTED_ERRORS as e:return empty_history(unit,end,'unavailable: '+(str(e) if isinstance(e,(RuntimeError,ValueError)) else type(e).__name__))

def audit_diverse(c,candidate,epoch):
    mint=candidate['mint']; notes=[];rows=[];trades=[];histpool=None
    dayend=epoch//86400*86400; hourend=epoch//3600*3600
    daily=empty_history('day',dayend); hourly=empty_history('hour',hourend)
    try:
        rows=pool_rows(c.gecko(f'/onchain/networks/solana/tokens/{mint}/pools',dict(include='base_token,quote_token,dex',page=1)),mint)
    except EXPECTED_ERRORS as e:notes.append('Pool request unavailable: '+(str(e) if isinstance(e,RuntimeError) else type(e).__name__))
    m=metrics(rows)
    eligible=[p for p in rows if p['reserve'] and p['price'] and isinstance(p['address'],str) and MINT.fullmatch(p['address'])]
    if eligible:
        p=max(eligible,key=lambda p:p['reserve']);histpool=p['address']
        # Separate two historical resolutions. Explicit side selection; completed UTC intervals only.
        daily=fetch_history(c,mint,p,'day',dayend);hourly=fetch_history(c,mint,p,'hour',hourend)
        try:
            for t in sample_trade(c.gecko(f'/onchain/networks/solana/pools/{histpool}/trades'),mint)[:2]:
                t['pool']=histpool
                try:t['rpc_check']=check_tx(c.rpc('getTransaction',[t['signature'],dict(encoding='jsonParsed',commitment='finalized',maxSupportedTransactionVersion=0)]),mint)
                except EXPECTED_ERRORS:t['rpc_check']='unavailable'
                trades.append(t)
        except EXPECTED_ERRORS as e:notes.append('Trade request unavailable: '+(str(e) if isinstance(e,RuntimeError) else type(e).__name__))
    if m['eligible_pools']<2:notes.append('Fewer than two priced pools: price spread unknown.')
    notes.extend(['Daily history: '+daily['status'],'Hourly history: '+hourly['status'],'Missing candles are unknown, not evidence of zero trading or token failure. Issuer unverified. No batch exit quotes.'])
    legacy=dict(candles=daily['candles'],covered_days=daily['covered'],positive_volume_days=daily['positive_volume'],volume_sum=daily['volume_sum'],window_days=7,missing_days=7-daily['covered'])
    return dict(mode='LIVE — bounded stratified sample',mint=mint,generated_at=now(),candidate=candidate,pools=rows,metrics=m,trades=trades,quotes=[],notes=notes,history=legacy,history_pool=histpool,hourly=hourly,daily=daily)

def summary_rows(audits):
    out=summaries(audits)
    for r,d in zip(out,audits):
        r.update(group=d['candidate'].get('sample_group','Synthetic'),hourly_candles=d['hourly']['covered'],daily_status=d['daily']['status'],hourly_status=d['hourly']['status'],discovery_pool_count=d['candidate'].get('discovery_pool_count'),dex_count=len({p['dex'] for p in d['pools'] if p.get('dex') and p.get('price') and p.get('reserve')}))
    return out

def demo_diverse():
    ds=demo_batch();end=1764547200
    for i,d in enumerate(ds):
        d['candidate']['sample_group']=GROUPS[i%3][0];d['daily']=empty_history('day',end);d['hourly']=empty_history('hour',end)
        if i<3:
            # Deliberately invented candle fixtures, clearly labelled on every report.
            for unit,n,step in [('day',min(7,i*3),86400),('hour',24-i*5,3600)]:
                raw=[[end-step*(j+1),1,1.2,.9,1.1,100+j*5] for j in range(n)]
                d['daily' if unit=='day' else 'hourly']=parse_history(dict(meta={'base':{'address':d['mint']}},data={'attributes':{'ohlcv_list':raw}}),d['mint'],'base',unit,end)
        h=d['daily'];d['history'].update(candles=h['candles'],covered_days=h['covered'],positive_volume_days=h['positive_volume'],volume_sum=h['volume_sum'],missing_days=7-h['covered'])
    return ds

CSS='''*{box-sizing:border-box}body{font:15px system-ui,sans-serif;background:#f3f6f8;color:#183246;margin:0}main{max-width:1180px;margin:auto;padding:28px}header{border-bottom:1px solid #dae2e9;padding-bottom:20px}h1{font-size:clamp(25px,4vw,36px);margin:8px 0}h2{font-size:21px;margin:0 0 15px}p{line-height:1.5}small,.muted{color:#516777}.mode{font-size:13px;font-weight:700;letter-spacing:.06em;color:#17645d}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:20px 0}.metric,section{background:white;border:1px solid #d7e2e8;border-radius:12px;padding:18px}.metric strong{display:block;font-size:27px;margin-top:8px;font-variant-numeric:tabular-nums}section{margin:18px 0}.controls{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin-bottom:16px}label{display:grid;gap:5px;color:#516777;font-size:13px}input,select{font:inherit;padding:10px;border:1px solid #b6c8d4;border-radius:7px;background:white;color:#183246;max-width:100%}table{width:100%;border-collapse:collapse;table-layout:fixed}th,td{padding:12px 7px;text-align:left;border-bottom:1px solid #e3e9ed;overflow-wrap:anywhere;vertical-align:middle}th{font-size:12px;color:#516777}td strong{display:block}td small{display:block;margin-top:4px}.bar{background:#e9eff2;border-radius:4px;height:7px;margin-top:6px}.bar i{background:#277e79;height:100%;display:block;border-radius:4px}a{color:#146660}a.action{display:inline-block;border:1px solid #aacdc8;padding:7px 9px;border-radius:6px;text-decoration:none}tr[hidden]{display:none}.tag{font-size:11px;font-weight:600;color:#516777}.foot{font-size:13px;color:#516777} @media(max-width:780px){main{padding:14px}table,tbody,tr,td{display:block}thead{display:none}tr{padding:12px 0;border-bottom:1px solid #dce5ea}td{border:0;display:flex;justify-content:space-between;gap:12px;text-align:right;padding:7px 2px}td:before{content:attr(data-label);font-size:12px;color:#516777;text-align:left}td:first-child{display:block;text-align:left}td:first-child:before{display:none}.bar{min-width:60px}.controls label{flex:1 1 140px}}'''

def dashboard(audits,mode,notes):
    h=lambda v:html.escape(str(v),quote=True); rows=summary_rows(audits)
    stats=[('Tokens audited',len(rows)),('Tokens with priced pools',sum(r['eligible_pools']>0 for r in rows)),('Multi-pool tokens',sum(r['eligible_pools']>1 for r in rows)),('With hourly history',sum(r['hourly_candles']>0 for r in rows)),('RPC matches',sum(r['rpc_corroborated'] for r in rows))]
    def cell(label,body):return f'<td data-label="{h(label)}">{body}</td>'
    body=[]
    for r in rows:
        reserve=r['priced_reserve_usd']; spread=r['price_spread_pct']; share=r['largest_pool_share_pct']; status='Issuer unverified'+(' · same symbol / distinct mint' if r['symbol_collision'] else '')
        cells=[cell('Market',f'<strong>{h(r["symbol"] or r["label"])}</strong><small>{h(r["label"])}</small><small>{h(r["group"])}</small>'),cell('Sampled reserve',h('$'+fmt(reserve) if reserve is not None else 'Unknown')),cell('Price evidence',f'{r["eligible_pools"]} pools · {r["dex_count"]} DEXs<small>Spread: {h(fmt(spread))}{"%" if spread is not None else ""}</small>'),cell('Largest pool',h(fmt(share))+('%' if share is not None else '')+(f'<div class="bar"><i style="width:{share:.2f}%"></i></div>' if share is not None else '')),cell('Activity evidence',f'{r["history_days"]}/7 days · {r["hourly_candles"]}/24 h<small>Day: {h(r["daily_status"])}</small><small>Hour: {h(r["hourly_status"])}</small>'),cell('Trade evidence',f'{r["rpc_corroborated"]}/{r["trade_samples"]} matches<small>{h(status)}</small>'),cell('Audit',f'<a class="action" href="token_{r["index"]}.html">Open audit</a>')]
        attrs={'search':(r['label']+' '+r['symbol']+' '+r['mint']).casefold(),'group':r['group'],'status':r['status'],'reserve':reserve,'spread':spread,'share':share,'pools':r['eligible_pools'],'hourly':r['hourly_candles']}
        body.append('<tr '+ ' '.join(f'data-{k}="{h(v if v is not None else "")}"' for k,v in attrs.items())+'>'+''.join(cells)+'</tr>')
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Solana Market Reality Auditor</title><style>'+CSS+'</style><main><header><div class="mode">'+h(mode)+'</div><h1>Solana Market Reality Auditor</h1><p class="muted">Market evidence, not trading signals · v0.3.0</p></header><div class="grid">'+''.join(f'<div class="metric"><small>{h(k)}</small><strong>{v}</strong></div>' for k,v in stats)+'</div><section><h2>Compare markets</h2><div class="controls"><label>Search<input id="search" type="search" placeholder="Symbol, name or mint"></label><label>Discovery group<select id="group"><option value="">All groups</option>'+''.join(f'<option>{h(g)}</option>' for g,_ in GROUPS)+'</select></label><label>Sort by<select id="sort"><option value="reserve">Sampled reserves</option><option value="spread">Price spread</option><option value="share">Concentration</option><option value="pools">Priced pools</option><option value="hourly">Hourly history</option></select></label><span id="count" aria-live="polite"></span></div><table><thead><tr><th style="width:16%">Market</th><th style="width:14%">Sampled reserves</th><th style="width:15%">Price evidence</th><th style="width:11%">Largest pool</th><th style="width:23%">Activity evidence</th><th style="width:12%">Trade evidence</th><th style="width:9%">Report</th></tr></thead><tbody id="rows">'+''.join(body)+'</tbody></table><p class="foot">Pools are sampled, not market-wide. Reserves are not executable depth. One pool does not support price dispersion. Missing candles are unknown. RPC matches confirm successful transaction and mint presence only.</p><p><a href="summary.csv" download>Comparison CSV</a> · <a href="audits.json" download>Audit JSON</a></p></section><section><h2>Collection and limitations</h2>'+''.join('<p>'+h(n)+'</p>' for n in notes)+'<p class="foot">Data: <a href="https://www.coingecko.com/en/api">CoinGecko API</a> · optional Solana RPC. Keep live data private unless redistribution permitted. No wallet or transaction submission.</p></section></main><script>const q=document.querySelector("#search"),g=document.querySelector("#group"),s=document.querySelector("#sort"),b=document.querySelector("#rows");function update(){let n=0;let rows=[...b.rows];rows.sort((a,c)=>{let x=a.dataset[s.value],y=c.dataset[s.value];return x===""||y===""?(x===y?0:x===""?1:-1):Number(y)-Number(x)});for(let r of rows){b.appendChild(r);r.hidden=!(r.dataset.search.includes(q.value.toLowerCase())&&(!g.value||r.dataset.group===g.value));if(!r.hidden)n++}document.querySelector("#count").textContent=n+" shown"}q.oninput=update;g.onchange=update;s.onchange=update;update();</script></html>'

def write_results(folder,audits,mode,notes,evidence=None):
    folder.mkdir(parents=True,exist_ok=True);rows=summary_rows(audits)
    (folder/'audits.json').write_text(json.dumps(dict(mode=mode,notes=notes,audits=audits),indent=2,allow_nan=False),encoding='utf-8')
    with (folder/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows({k:safe_csv(v) for k,v in r.items()} for r in rows)
        else:f.write('status\nno candidates\n')
    for i,d in enumerate(audits,1):
        sections=[]
        for key,label in [('daily','Daily activity'),('hourly','Hourly activity')]:
            v=d[key];sections.append(f'<h2>{label}</h2><section><p>{v["covered"]}/{v["expected"]} completed UTC intervals · {html.escape(v["status"])} · API rows: {html.escape(str(v["returned_rows"]))}</p><p>Largest priced sampled pool: {html.escape(str(d["history_pool"]))}</p>'+table(v['candles'],[('date','UTC interval'),('open','Open'),('high','High'),('low','Low'),('close','Close'),('volume','Volume USD')])+'<p>Price/volume history, not historical liquidity. Missing intervals not imputed.</p></section>')
        (folder/f'token_{i}.html').write_text(report(d).replace('</html>',''.join(sections)+'<p><a href="report.html">Back to comparison</a></p></html>'),encoding='utf-8')
    (folder/'report.html').write_text(dashboard(audits,mode,notes),encoding='utf-8')
    if evidence is not None:(folder/'private_evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    # Counts and error labels only, for troubleshooting without exporting raw provider data.
    diagnostic={'mode':mode,'attempted':len(rows),'group_counts':dict(Counter(r['group'] for r in rows)), 'priced':sum(r['eligible_pools']>0 for r in rows),'multi_pool':sum(r['eligible_pools']>1 for r in rows),'daily_status_counts':dict(Counter(r['daily_status'] for r in rows)),'hourly_status_counts':dict(Counter(r['hourly_status'] for r in rows)),'rpc_matches':sum(r['rpc_corroborated'] for r in rows),'trade_samples':sum(r['trade_samples'] for r in rows)}
    (folder/'diagnostic_counts.json').write_text(json.dumps(diagnostic,indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');p.add_argument('--limit',type=int,default=8,choices=range(1,21));p.add_argument('--no-browser',action='store_true');a=p.parse_args();c=None
    if a.demo:audits=demo_diverse();mode='SYNTHETIC DEMO — NOT LIVE DATA';notes=['Invented fixtures only. No requests made.']
    else:
        key=(os.environ.get('COINGECKO_API_KEY') or getpass.getpass('CoinGecko Pro API key (hidden): ')).strip()
        if not key:raise SystemExit('No key supplied.')
        c=BatchClient(key);audits=[];mode='LIVE — bounded stratified sample';epoch=int(dt.datetime.now(dt.timezone.utc).timestamp());candidates,notes=discover_live(c,a.limit)
        for i,d in enumerate(candidates,1):
            if c.cg_blocked:notes.append('Stopped after authentication/access or rate limit response. Remaining candidates not attempted.');break
            print(f'Auditing {i}/{len(candidates)} · {d["sample_group"]}',flush=True);audits.append(audit_diverse(c,d,epoch))
        notes.append(f'{len(candidates)} selected; {len(audits)} attempted. Up to one pool page and two trades per mint; daily and hourly history from largest priced sampled pool. No guarantee of multi-pool or same-symbol matches.')
        if not audits:mode='LIVE — incomplete'
    folder=ROOT/'private_results'/('diverse_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));write_results(folder,audits,mode,notes,c.evidence if c else None);print('Report:',folder/'report.html');print('Diagnostic counts:',folder/'diagnostic_counts.json');print('Keep live data and keys private.')
    if not a.no_browser:webbrowser.open((folder/'report.html').as_uri())
if __name__=='__main__':main()

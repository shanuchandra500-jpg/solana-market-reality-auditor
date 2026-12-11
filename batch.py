"""v0.2.0 bounded comparative audit; no transaction construction or submission."""
import argparse, csv, datetime as dt, getpass, html, json, os, re, time, webbrowser
from pathlib import Path
from audit import Client, ROOT, MINT, USDC, addr, pool_rows, metrics, sample_trade, check_tx, demo, now, num, fmt, report, table
SOL='So11111111111111111111111111111111111111112'
FALLBACK='https://solana-rpc.publicnode.com'
PRIMARY='https://api.mainnet-beta.solana.com'
class BatchClient(Client):
    def __init__(self,key):
        super().__init__(key.strip()); self.cg_blocked=False; self.rpc_blocked=set(); self.rpc_cache={}
    def gecko(self,path,params=None):
        if self.cg_blocked: raise RuntimeError('CoinGecko collection stopped after authentication or rate limit response')
        try: return super().gecko(path,params)
        except RuntimeError as e:
            if str(e) in ('HTTP 401','HTTP 403','HTTP 429'): self.cg_blocked=True
            raise
    def rpc(self,method,params):
        if method!='getTransaction': raise ValueError('read-only allowlist')
        sig=params[0]
        if sig in self.rpc_cache: return self.rpc_cache[sig]
        for endpoint in (PRIMARY,FALLBACK):
            if endpoint in self.rpc_blocked: continue
            try:
                data=self.request(endpoint,{'Content-Type':'application/json'},dict(jsonrpc='2.0',id=1,method=method,params=params))
                result=data.get('result')
                if result is not None:
                    self.rpc_cache[sig]=result; return result
            except RuntimeError as e:
                if str(e) in ('HTTP 403','HTTP 429'): self.rpc_blocked.add(endpoint)
        return None

def discover(payload,limit):
    metadata={x.get('id'):x.get('attributes',{}) for x in payload.get('included',[]) if x.get('type')=='token'}
    out=[]; seen=set()
    for p in payload.get('data',[]):
        mint=addr(p,'base_token'); a=p.get('attributes',{})
        if not MINT.fullmatch(mint) or mint in seen or mint in (SOL,USDC): continue
        seen.add(mint); meta=metadata.get('solana_'+mint,{})
        out.append(dict(mint=mint,label=str(a.get('name') or mint),symbol=str(meta.get('symbol') or ''),name=str(meta.get('name') or ''),discovery_pool=a.get('address')))
        if len(out)>=limit: break
    return out

def historical(payload,mint,end):
    # end is UTC midnight; only seven completed UTC days, never the current partial day.
    meta=payload.get('meta',{}); addresses=[(meta.get(s) or {}).get('address') for s in ('base','quote')]
    if mint not in addresses: raise ValueError('OHLCV token identity not confirmed')
    start=end-7*86400; byday={}; conflicts=set()
    for row in payload['data']['attributes']['ohlcv_list']:
        if not isinstance(row,list) or len(row)!=6: continue
        t=row[0]
        if type(t)!=int or t%86400 or not start<=t<end:continue
        vals=[num(v) for v in row[1:]]
        if any(v is None for v in vals):continue
        o,h,l,c,v=vals
        if min(o,h,l,c)<=0 or not l<=min(o,c)<=max(o,c)<=h:continue
        entry=dict(date=dt.datetime.fromtimestamp(t,dt.timezone.utc).date().isoformat(),timestamp=t,open=o,high=h,low=l,close=c,volume=v)
        if t in byday and byday[t]!=entry:conflicts.add(t)
        byday[t]=entry
    for t in conflicts:byday.pop(t,None)
    rows=[byday[t] for t in sorted(byday)]
    return dict(candles=rows,covered_days=len(rows),positive_volume_days=sum(r['volume']>0 for r in rows),volume_sum=sum(r['volume'] for r in rows) if rows else None,window_days=7,missing_days=7-len(rows))

def unknown_history():return dict(candles=[],covered_days=0,positive_volume_days=None,volume_sum=None,window_days=7,missing_days=7)
def audit_one(c,candidate,end):
    mint=candidate['mint']; notes=[]; rows=[]; trades=[]; hist=unknown_history(); histpool=None
    try: rows=pool_rows(c.gecko(f'/onchain/networks/solana/tokens/{mint}/pools',{'include':'base_token,quote_token,dex','page':1}),mint)
    except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as e:notes.append('Pool sample unavailable: '+type(e).__name__+' '+str(e)[:100] if isinstance(e,RuntimeError) else 'Pool response malformed')
    m=metrics(rows)
    if not rows: notes.append('No matching pool observations; not evidence of zero liquidity')
    if rows:
        p=max(rows,key=lambda p:p['reserve'] or 0); histpool=p['address']
        if MINT.fullmatch(histpool):
            try:
                for t in sample_trade(c.gecko(f'/onchain/networks/solana/pools/{histpool}/trades'),mint)[:2]:
                    t['pool']=histpool
                    t['rpc_check']=check_tx(c.rpc('getTransaction',[t['signature'],{'encoding':'jsonParsed','commitment':'finalized','maxSupportedTransactionVersion':0}]),mint)
                    trades.append(t)
            except (RuntimeError,ValueError,TypeError,KeyError,AttributeError):notes.append('Trade sample unavailable or incomplete')
            try:hist=historical(c.gecko(f'/onchain/networks/solana/pools/{histpool}/ohlcv/day',{'aggregate':1,'limit':7,'before_timestamp':end,'currency':'usd','token':mint,'include_empty_intervals':'false'}),mint,end)
            except (RuntimeError,ValueError,TypeError,KeyError,AttributeError):notes.append('Historical candle sample unavailable or identity unresolved')
        else:notes.append('Invalid pool address; skipped further requests')
    if len(rows)<2: notes.append('Cross-pool price dispersion cannot be established from fewer than two pools')
    if hist['missing_days']:notes.append('Missing daily candles are unknown, not zero activity or evidence of token failure')
    notes.append('Issuer affiliation and token authenticity are not verified; label is not identity. No exit quotes in batch mode; use single-token workflow.')
    return dict(mode='LIVE — bounded sample',mint=mint,generated_at=now(),candidate=candidate,pools=rows,metrics=m,trades=trades,quotes=[],notes=notes,history=hist,history_pool=histpool)

def collisions(audits):
    groups={}
    for d in audits:
        s=d['candidate'].get('symbol','').strip().casefold()
        if s:groups.setdefault(s,set()).add(d['mint'])
    return {s for s,ms in groups.items() if len(ms)>1}

def summaries(audits):
    dup=collisions(audits); out=[]
    for i,d in enumerate(audits,1):
        a=d['candidate'];m=d['metrics'];h=d['history'];t=d['trades'];s=a.get('symbol','')
        out.append(dict(index=i,label=a['label'],symbol=s,mint=d['mint'],symbol_collision=bool(s and s.strip().casefold() in dup),**m,trade_samples=len(t),rpc_corroborated=sum(x.get('rpc_check')=='successful transaction; mint observed' for x in t),history_days=h['covered_days'],positive_volume_days=h['positive_volume_days'],history_volume=h['volume_sum'],status='sampled' if m['eligible_pools'] else 'incomplete'))
    return out

def demo_batch():
    out=[]
    for i in range(5):
        d=demo();d['mint']='synthetic-mint-'+str(i+1);d['candidate']=dict(label=['Example A','Example B','Example C','Example D','Example E'][i],symbol=['ABC','ABC','DEF','GHI','JKL'][i],mint=d['mint']);d['pools']=d['pools'][:max(0,3-i)]
        for p in d['pools']:p['reserve']/=i+1
        d['metrics']=metrics(d['pools']);d['history']=unknown_history();d['history_pool']=None;d['quotes']=[]
        out.append(d)
    return out

def safe_csv(v):
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')):return "'"+v
    return v

def dashboard(audits,mode,notes):
    h=html.escape; rows=summaries(audits); fields=[('label','Market'),('symbol','Symbol'),('priced_reserve_usd','Sampled reserve USD'),('eligible_pools','Priced pools'),('price_spread_pct','Spread %'),('largest_pool_share_pct','Largest pool %'),('history_days','Daily candles / 7'),('rpc_corroborated','RPC matches'),('trade_samples','Trade samples'),('status','Status')]
    def cell(r,k):
        v=r[k]; val='' if v is None else str(v)
        return '<td data-sort="'+h(val,quote=True)+'">'+h(fmt(v))+'</td>'
    body=''.join('<tr data-search="'+h((r['label']+' '+r['symbol']+' '+r['mint']).casefold(),quote=True)+'" data-status="'+r['status']+'">'+''.join(cell(r,k) for k,_ in fields)+'<td>'+('Same symbol, distinct mint' if r['symbol_collision'] else 'Issuer unverified')+'</td><td><a href="token_'+str(r['index'])+'.html">Audit</a></td></tr>' for r in rows)
    return '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Solana Market Reality Auditor | Comparative audit</title><style>body{font:15px system-ui;color:#152b3a;background:#eff4f6;margin:auto;max-width:1300px;padding:28px}h1{font-size:32px;margin-bottom:8px}small{color:#516674}section{background:white;border:1px solid #d8e3e9;padding:20px;border-radius:12px;margin:18px 0;overflow:auto}.mode{background:#dcebe9;padding:12px;font-weight:700}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.cards div{padding:15px;background:#f0f5f7;border-radius:8px}.cards b{display:block;font-size:28px}table{border-collapse:collapse;width:100%}th,td{padding:10px;text-align:left;border-bottom:1px solid #d8e3e9}th{background:#e8f0f3;white-space:nowrap}button,input,select{font:inherit;padding:9px;border:1px solid #b8cbd3;border-radius:6px;background:white}th button{border:0;background:transparent;padding:0;cursor:pointer;color:#163e52;font-weight:bold}a{color:#13646b}label{display:inline-block;margin:5px 14px 5px 0}td{overflow-wrap:anywhere}.muted{color:#516674}</style><h1>Solana Market Reality Auditor</h1><p>Comparative evidence · v0.2.0</p><div class="mode">'''+h(mode)+'''</div><section><div class="cards">'''+''.join('<div>'+h(k)+'<b>'+str(v)+'</b></div>' for k,v in [('Tokens attempted',len(rows)),('With priced pools',sum(r['eligible_pools']>0 for r in rows)),('With multiple priced pools',sum(r['eligible_pools']>1 for r in rows)),('RPC corroborated trades',sum(r['rpc_corroborated'] for r in rows))])+'''</div><p>Samples are bounded, sequential and not representative of the whole market. Pool reserves are not executable depth. No issuer verification, trading recommendation or survival prediction.</p></section><section><h2>Compare sampled markets</h2><label>Search <input id="search" type="search" placeholder="Market, symbol or mint"></label><label>Status <select id="status"><option value="">All</option><option>sampled</option><option>incomplete</option></select></label><span id="count" aria-live="polite"></span><table><thead><tr>'''+''.join('<th><button data-column="'+str(i)+'" data-numeric="'+str(i>=2 and i<=8).lower()+'">'+h(label)+' ↕</button></th>' for i,(_,label) in enumerate(fields))+'''<th>Identity note</th><th>Evidence</th></tr></thead><tbody id="rows">'''+body+'''</tbody></table><p class="muted">Click a column heading to sort. Unknowns stay last. Same-symbol flags are confined to this discovery sample. Daily candles refer to the largest sampled pool, not historical reserve balances.</p><p><a href="summary.csv" download>Download comparison CSV</a> · <a href="audits.json" download>Download audit JSON</a></p></section><section><h2>Collection notes</h2>'''+''.join('<p>'+h(n)+'</p>' for n in notes)+'''<p>Data: <a href="https://www.coingecko.com/en/api">CoinGecko API</a>. Optional Solana RPC corroboration. Keep live data private unless redistribution is permitted.</p></section><script>const tb=document.querySelector('#rows'),s=document.querySelector('#search'),st=document.querySelector('#status');function filter(){let n=0;for(const r of tb.rows){r.hidden=!(r.dataset.search.includes(s.value.toLowerCase())&&(!st.value||r.dataset.status===st.value));if(!r.hidden)n++;}document.querySelector('#count').textContent=n+' shown';}s.addEventListener('input',filter);st.addEventListener('change',filter);let prev=-1,dir=1;for(const b of document.querySelectorAll('th button'))b.addEventListener('click',()=>{let i=Number(b.dataset.column);dir=prev===i?-dir:1;prev=i;let numeric=b.dataset.numeric==='true';let rows=Array.from(tb.rows);rows.sort((a,c)=>{let x=a.cells[i].dataset.sort,y=c.cells[i].dataset.sort;if(x===''||y==='')return x===y?0:x===''?1:-1;return dir*(numeric?Number(x)-Number(y):x.localeCompare(y));});for(const r of rows)tb.appendChild(r);filter();});filter();</script></html>'''

def write_results(folder,audits,mode,notes,evidence=None):
    folder.mkdir(parents=True,exist_ok=True); rows=summaries(audits)
    (folder/'audits.json').write_text(json.dumps(dict(mode=mode,notes=notes,audits=audits),indent=2,allow_nan=False),encoding='utf-8')
    with (folder/'summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
        if rows:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows({k:safe_csv(v) for k,v in r.items()} for r in rows)
        else:f.write('status\nno candidates\n')
    for i,d in enumerate(audits,1):
        extra='<h2>05 · Historical trading activity</h2><section><p>Largest sampled pool: '+html.escape(str(d['history_pool']))+' · '+str(d['history']['covered_days'])+'/7 completed UTC days observed</p>'+table(d['history']['candles'],[('date','UTC day'),('open','Open'),('high','High'),('low','Low'),('close','Close'),('volume','Volume (USD)')])+'<p>Missing days are not zero. Historical prices/volume are not historical liquidity.</p><p><a href="report.html">Back to comparison</a></p></section>'
        (folder/f'token_{i}.html').write_text(report(d).replace('</html>',extra+'</html>'),encoding='utf-8')
    (folder/'report.html').write_text(dashboard(audits,mode,notes),encoding='utf-8')
    if evidence is not None:(folder/'private_evidence.json').write_text(json.dumps(evidence,indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');p.add_argument('--limit',type=int,default=5,choices=range(1,21));p.add_argument('--no-browser',action='store_true');a=p.parse_args();c=None;notes=[]
    if a.demo: audits=demo_batch();mode='SYNTHETIC DEMO — NOT LIVE DATA';notes=['All data are invented fixtures. No API requests.']
    else:
        key=(os.environ.get('COINGECKO_API_KEY') or getpass.getpass('CoinGecko Pro API key (hidden): ')).strip()
        if not key:raise SystemExit('No key supplied.')
        c=BatchClient(key);audits=[];mode='LIVE — bounded discovery sample';end=int(dt.datetime.now(dt.timezone.utc).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
        try:
            payload=c.gecko('/onchain/pools/megafilter',{'networks':'solana','reserve_in_usd_min':1000,'fdv_usd_max':10000000,'sort':'pool_created_at_desc','include':'base_token,quote_token,dex','page':1}); candidates=discover(payload,a.limit)
        except (RuntimeError,ValueError,TypeError,KeyError,AttributeError) as e:candidates=[];notes.append('Discovery failed: '+(str(e) if isinstance(e,RuntimeError) else 'unexpected response structure'))
        for i,candidate in enumerate(candidates,1):
            if c.cg_blocked:notes.append('Stopped after authentication/access or rate-limit response. Remaining candidates not attempted.');break
            print(f'Auditing token {i}/{len(candidates)}',flush=True);audits.append(audit_one(c,candidate,end))
        notes.append(f'{len(candidates)} unique candidates from one discovery page; {len(audits)} attempted. Limit {a.limit}. Up to one pool page, two recent trades and seven completed daily candles from one pool per token.')
        if not audits:mode='LIVE — incomplete'
    folder=ROOT/'private_results'/('batch_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'));write_results(folder,audits,mode,notes,c.evidence if c else None);print('Report:',folder/'report.html');print('Keep live data private. Never share your key.')
    if not a.no_browser:webbrowser.open((folder/'report.html').as_uri())
if __name__=='__main__':main()

"""Solana Market Reality Auditor — local, read-only prototype."""
import argparse, datetime as dt, getpass, hashlib, html, json, math, os, re, statistics, time, urllib.request, urllib.parse, urllib.error, webbrowser
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parent
CG='https://pro-api.coingecko.com/api/v3'
RPC='https://api.mainnet-beta.solana.com'
JUP='https://api.jup.ag/swap/v2/order'
USDC='EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
MINT=re.compile(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$')
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def num(x):
    try:
        n=float(x); return n if math.isfinite(n) and n>=0 else None
    except (TypeError,ValueError,OverflowError): return None
def rel(row,key): return ((row.get('relationships',{}).get(key,{}).get('data') or {}).get('id') or '')
def addr(row,key): return rel(row,key).removeprefix('solana_')
def pool_rows(payload,mint):
    rows=[]; seen=set()
    for p in payload.get('data',[]):
        a=p.get('attributes',{}); address=a.get('address'); b,q=addr(p,'base_token'),addr(p,'quote_token')
        if not address or address in seen or mint not in (b,q) or b==q: continue
        seen.add(address); side='base' if b==mint else 'quote'
        rows.append(dict(address=address,name=a.get('name',address),dex=rel(p,'dex'),price=num(a.get(side+'_token_price_usd')),reserve=num(a.get('reserve_in_usd')),volume=num((a.get('volume_usd') or {}).get('h24')),created=a.get('pool_created_at'),side=side,counter_mint=q if side=='base' else b))
    return rows

def metrics(rows):
    eligible=[p for p in rows if p['reserve'] is not None and p['reserve']>0 and p['price'] is not None and p['price']>0]
    eligible.sort(key=lambda p:p['price']); total=sum(p['reserve'] for p in eligible); ref=None
    if total:
        accum=0
        for p in eligible:
            accum+=p['reserve']
            if accum>=total/2: ref=p['price']; break
    spread=(eligible[-1]['price']/eligible[0]['price']-1)*100 if len(eligible)>1 else None
    concentration=max(p['reserve'] for p in eligible)/total*100 if total else None
    return dict(reference_price=ref,price_spread_pct=spread,priced_reserve_usd=total if eligible else None,largest_pool_share_pct=concentration,eligible_pools=len(eligible),observed_pools=len(rows))

def sample_trade(payload,mint):
    out=[];seen=set()
    for t in payload.get('data',[]):
        a=t.get('attributes',{}); tid=t.get('id'); sig=a.get('tx_hash')
        if not tid or tid in seen or not sig: continue
        seen.add(tid)
        side='sell' if a.get('from_token_address')==mint else 'buy' if a.get('to_token_address')==mint else None
        if not side: continue
        out.append(dict(signature=sig,side=side,volume_usd=num(a.get('volume_in_usd')),timestamp=a.get('block_timestamp')))
    return out

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
class Client:
    def __init__(self,cg,jup=''):
        self.cg=cg; self.jup=jup; self.evidence=[]; self.opener=urllib.request.build_opener(NoRedirect())
    def request(self,url,headers=None,payload=None):
        record={'url':url,'requested_at':now()}
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'MarketRealityAuditor/0.1','Accept':'application/json',**(headers or {})},data=json.dumps(payload).encode() if payload is not None else None)
            with self.opener.open(req,timeout=20) as resp:
                raw=resp.read(8_000_001)
                if len(raw)>8_000_000: raise ValueError('response too large')
                data=json.loads(raw);record.update(status=resp.status,sha256=hashlib.sha256(raw).hexdigest(),response=data)
            if isinstance(data,dict) and data.get('error'): raise ValueError('provider returned an error')
            return data
        except (urllib.error.URLError,TimeoutError,ValueError,OSError) as e:
            record['error']=f'HTTP {e.code}' if isinstance(e,urllib.error.HTTPError) else type(e).__name__
            raise RuntimeError(record['error']) from None
        finally:
            record['completed_at']=now();self.evidence.append(record);time.sleep(.35)
    def gecko(self,path,params=None):
        return self.request(CG+path+('?' + urllib.parse.urlencode(params) if params else ''),{'x-cg-pro-api-key':self.cg})
    def rpc(self,method,params):
        if method not in ('getTokenSupply','getTransaction'): raise ValueError('read-only allowlist')
        return self.request(RPC,{'Content-Type':'application/json'},dict(jsonrpc='2.0',id=1,method=method,params=params)).get('result')
    def quote(self,mint,units):
        return self.request(JUP+'?'+urllib.parse.urlencode(dict(inputMint=mint,outputMint=USDC,amount=str(units))),{'x-api-key':self.jup})

def check_tx(tx,mint):
    if not isinstance(tx,dict) or not isinstance(tx.get('meta'),dict): return 'unavailable'
    m=tx['meta']; balances=(m.get('preTokenBalances') or [])+(m.get('postTokenBalances') or [])
    return 'successful transaction; mint observed' if m.get('err') is None and any(b.get('mint')==mint for b in balances) else 'not corroborated'
def quote_row(q,mint,units,nominal):
    if q.get('inputMint')!=mint or q.get('outputMint')!=USDC or str(q.get('inAmount'))!=str(units) or q.get('transaction') or q.get('errorCode'):
        raise ValueError('quote identity or mode mismatch')
    raw=q.get('outAmount');
    if not isinstance(raw,str) or not raw.isdigit() or int(raw)<=0: raise ValueError('invalid output')
    out=int(raw)/1e6
    return dict(reference_usd=nominal,quoted_usdc=out,gap_pct=(1-out/nominal)*100,status='quote only; no settlement or all-in fees verified')
def live(c,mint):
    if not mint:
        p=c.gecko('/onchain/pools/megafilter',{'networks':'solana','reserve_in_usd_min':1000,'fdv_usd_max':10000000,'sort':'pool_created_at_desc','include':'base_token,quote_token,dex','page':1})
        candidates=[]
        for x in p.get('data',[]):
            m=addr(x,'base_token'); a=x.get('attributes',{})
            if MINT.fullmatch(m) and m!=USDC and m not in [i[0] for i in candidates]: candidates.append((m,a.get('name','Unknown')))
            if len(candidates)>=8:break
        if not candidates: raise RuntimeError('no discovery candidates')
        for i,(m,n) in enumerate(candidates,1): print(i,n,m)
        i=int(input('Choose candidate number: '));
        if not 1<=i<=len(candidates): raise ValueError('invalid selection')
        mint=candidates[i-1][0]
    if not MINT.fullmatch(mint) or mint==USDC: raise ValueError('invalid or USDC mint')
    rows=pool_rows(c.gecko(f'/onchain/networks/solana/tokens/{mint}/pools',{'include':'base_token,quote_token,dex','page':1}),mint)
    m=metrics(rows); trades=[]; errors=[]; quotes=[]
    for p in sorted(rows,key=lambda p:p['reserve'] or 0,reverse=True)[:3]:
        try:
            samples=sample_trade(c.gecko(f'/onchain/networks/solana/pools/{p["address"]}/trades'),mint)[:3]
            for t in samples:
                t['pool']=p['address']
                try:t['rpc_check']=check_tx(c.rpc('getTransaction',[t['signature'],{'encoding':'jsonParsed','commitment':'finalized','maxSupportedTransactionVersion':0}]),mint)
                except RuntimeError:t['rpc_check']='unavailable'
                trades.append(t)
        except RuntimeError as e:errors.append('Trade sample unavailable: '+p['address']+' '+str(e))
    if c.jup and m['reference_price']:
        try:
            supply=c.rpc('getTokenSupply',[mint,{'commitment':'finalized'}]); decimals=supply['value']['decimals']
            if not isinstance(decimals,int) or not 0<=decimals<=18: raise ValueError('invalid decimals')
            for size in (10,100,1000):
                try:
                    units=int(Decimal(size)/Decimal(str(m['reference_price']))*10**decimals)
                    if not 0<units<=2**64-1: raise ValueError('amount out of range')
                    nominal=float(Decimal(units)/10**decimals*Decimal(str(m['reference_price'])))
                    quotes.append(quote_row(c.quote(mint,units),mint,units,nominal))
                except (RuntimeError,ValueError) as e:quotes.append(dict(reference_usd=size,quoted_usdc=None,gap_pct=None,status='unavailable: '+str(e)))
        except (RuntimeError,ValueError,TypeError,KeyError) as e:errors.append('Quote prerequisites unavailable')
    else:errors.append('Optional Jupiter quote check not run (key or reference price unavailable)')
    return dict(mode='LIVE — bounded sample',mint=mint,generated_at=now(),pools=rows,metrics=m,trades=trades,quotes=quotes,notes=errors)
def demo():
    rows=[dict(address='fixture-'+str(i),name=n,dex=d,price=p,reserve=r,volume=v,created=None,side='base',counter_mint='fixture-usdc') for i,(n,d,p,r,v) in enumerate([('Sample A','DEX A',1,80000,12000),('Sample B','DEX B',1.02,18000,800),('Sample C','DEX C',1.3,2000,30)])]
    return dict(mode='SYNTHETIC DEMO — NOT LIVE DATA',mint='fictional token',generated_at=now(),pools=rows,metrics=metrics(rows),trades=[],quotes=[dict(reference_usd=s,quoted_usdc=o,gap_pct=(1-o/s)*100,status='synthetic example') for s,o in [(10,9.9),(100,97),(1000,810)]],notes=['No API or RPC requests were made. All numbers are invented test fixtures.'])
def fmt(v): return 'Unknown' if v is None else f'{v:,.6g}' if isinstance(v,(int,float)) else str(v)
def table(rows,fields):
    h=html.escape;return '<table><thead><tr>'+''.join('<th>'+h(label)+'</th>' for _,label in fields)+'</tr></thead><tbody>'+(''.join('<tr>'+''.join('<td>'+h(fmt(r.get(k)))+'</td>' for k,_ in fields)+'</tr>' for r in rows) or '<tr><td colspan="'+str(len(fields))+'">No observations</td></tr>')+'</tbody></table>'
def report(d):
    h=html.escape;m=d['metrics']; cards=[('Reference price (USD)',m['reference_price']),('Price spread (%)',m['price_spread_pct']),('Sampled priced reserves (USD)',m['priced_reserve_usd']),('Largest pool share (%)',m['largest_pool_share_pct'])]
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Market Reality Auditor</title><style>body{font:15px system-ui;background:#f2f5f8;color:#17283d;max-width:1100px;margin:auto;padding:24px}h1{font-size:34px;margin:12px 0}h2{margin-top:32px}.mode{padding:12px;background:#e4eff6;font-weight:700}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}.card,section{background:white;border:1px solid #dae2ea;border-radius:12px;padding:18px}.card strong{display:block;font-size:28px;margin-top:10px}table{width:100%;border-collapse:collapse;background:white}th,td{text-align:left;padding:10px;border-bottom:1px solid #dae2ea;overflow-wrap:anywhere}th{background:#e5edf3}section{overflow:auto}small{color:#50627a}a{color:#215b88}</style><h1>Solana Market Reality Auditor</h1><div class="mode">'+h(d['mode'])+'</div><p>Mint: '+h(d['mint'])+' · Generated '+h(d['generated_at'])+'</p><div class="grid">'+''.join('<div class="card">'+h(k)+'<strong>'+h(fmt(v))+'</strong></div>' for k,v in cards)+'</div><h2>01 · Price and liquidity evidence</h2><section>'+table(d['pools'],[('name','Pool'),('dex','DEX'),('side','Token side'),('price','Price USD'),('reserve','Reserve USD'),('volume','24h volume USD'),('address','Pool address')])+'<p><small>Reference is the reserve-weighted median of pools with positive price and reserve. Pool reserves are not executable depth; one page is not full-market coverage.</small></p></section><h2>02 · Trade corroboration</h2><section>'+table(d['trades'],[('signature','Signature'),('side','Direction'),('volume_usd','USD volume'),('timestamp','Time'),('rpc_check','RPC evidence')])+'<p><small>RPC corroboration confirms successful transaction and mint presence only, not the indexed trade amount or exact pool swap.</small></p></section><h2>03 · Hypothetical exit quotes</h2><section>'+table(d['quotes'],[('reference_usd','Reference USD'),('quoted_usdc','Quoted USDC'),('gap_pct','Reference-to-quote gap %'),('status','Evidence status')])+'<p><small>Assumes USDC approximates USD. Quote gap is not pure price impact or profit. No execution or all-in network costs verified.</small></p></section><h2>04 · Limitations</h2><section>'+''.join('<p>'+h(n)+'</p>' for n in d['notes'])+'<p>Sequential snapshots are not atomic; no safety, profitability, historical survival or future execution conclusion is implied.</p></section><p>Market data: <a href="https://www.coingecko.com/en/api">CoinGecko API</a> · Optional corroboration: Solana RPC and Jupiter. No wallet or transaction submission.</p></html>'
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--demo',action='store_true');ap.add_argument('--mint');ap.add_argument('--no-browser',action='store_true');args=ap.parse_args();c=None
    if args.demo:d=demo()
    else:
        cg=(os.environ.get('COINGECKO_API_KEY') or getpass.getpass('CoinGecko Pro API key (hidden): ')).strip()
        if not cg:raise SystemExit('No key supplied; run demo instead.')
        jup=os.environ.get('JUPITER_API_KEY') or getpass.getpass('Optional Jupiter API key (Enter to skip): ')
        c=Client(cg,jup)
        try:d=live(c,args.mint if args.mint is not None else input('Solana mint (Enter to discover): ').strip())
        except (RuntimeError,ValueError,KeyError,TypeError) as e:
            d=dict(mode='LIVE — incomplete',mint=args.mint or 'not resolved',generated_at=now(),pools=[],metrics=metrics([]),trades=[],quotes=[],notes=['Collection stopped: '+str(e)])
    folder=ROOT/'private_results'/dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f');folder.mkdir(parents=True)
    (folder/'audit.json').write_text(json.dumps(d,indent=2,allow_nan=False),encoding='utf-8');(folder/'report.html').write_text(report(d),encoding='utf-8')
    if c:(folder/'private_evidence.json').write_text(json.dumps(c.evidence,indent=2),encoding='utf-8')
    print('Report:',folder/'report.html'); print('Keep live results private unless redistribution is permitted.')
    if not args.no_browser:webbrowser.open((folder/'report.html').as_uri())
if __name__=='__main__':main()

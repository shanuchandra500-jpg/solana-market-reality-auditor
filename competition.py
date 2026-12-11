"""v0.5.1 competition interface. No key or private data in public demo."""
import argparse, datetime as dt, getpass, json, os, webbrowser
from pathlib import Path
import reliability as rel
import diverse as v3
from audit import ROOT, USDC
VERSION='0.5.1'
TEMPLATE=ROOT/'dashboard.html'

def normalize_presentation(mode,notes):
    # Deduplicate repeated replay annotations, without changing original observations.
    parts=mode.split(' · ')
    parts=list(dict.fromkeys(parts))
    return ' · '.join(parts),list(dict.fromkeys(notes))

def payload(audits,mode,notes):
    mode,notes=normalize_presentation(mode,notes)
    result=[]
    for d in audits:
        r=rel.assess(d)
        result.append(dict(mint=d['mint'],symbol=d['candidate'].get('symbol') or d['candidate'].get('label') or d['mint'],group=d['candidate'].get('sample_group','Unknown'),generated_at=d['generated_at'],raw=r['raw'],thresholds=r['thresholds'],usdc_thresholds=r['usdc_thresholds'],pools=d['pools'],daily=d['daily'],hourly=d['hourly'],daily_flags=r['daily_anomalies'],hourly_flags=r['hourly_anomalies'],trades=d['trades'],notes=d['notes']))
    return dict(version=VERSION,mode=mode,notes=notes,tokens=result,thresholds=list(rel.THRESHOLDS))

def render(audits,mode,notes):
    # Escape script-closing markup and JS line separators even in hostile token metadata.
    data=json.dumps(payload(audits,mode,notes),ensure_ascii=True,allow_nan=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    return TEMPLATE.read_text(encoding='utf-8').replace('__AUDIT_PAYLOAD__',data,1)

def demo():
    return render(rel.demo(),'SYNTHETIC DEMO — NOT LIVE DATA',['Invented fixtures only. No CoinGecko or Solana requests were made. Use the local live launcher to collect real market evidence.'])

def main():
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--demo',action='store_true');g.add_argument('--replay',nargs='?',const='');g.add_argument('--live',action='store_true');p.add_argument('--no-browser',action='store_true');p.add_argument('--limit',type=int,choices=range(1,21),default=8);a=p.parse_args();c=None
    if a.demo:
        target=ROOT/'index.html';target.write_text(demo(),encoding='utf-8')
    else:
        if a.replay is not None:
            candidates=[]
            for version,pattern in [('0.4.0','reliability_*/audits.json'),('0.3.0','diverse_*/audits.json')]:
                candidates.extend(sorted((ROOT.parent/f'Solana_Market_Reality_Auditor_v{version}'/'private_results').glob(pattern),reverse=True))
            default=next((q for q in candidates if rel.is_live_replay(q)),None)
            path=a.replay or input('Path to LIVE audits.json'+(f' (Enter for {default})' if default else '')+': ').strip().strip('"') or (str(default) if default else '')
            try:audits,mode,notes=rel.load_replay(path)
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:raise SystemExit('Replay stopped: '+str(e))
        else:
            key=(os.environ.get('COINGECKO_API_KEY') or getpass.getpass('CoinGecko Analyst API key (hidden): ')).strip()
            if not key:raise SystemExit('No key supplied.')
            c=v3.BatchClient(key);audits=[];mode='LIVE — bounded stratified sample';epoch=int(dt.datetime.now(dt.timezone.utc).timestamp());candidates,notes=v3.discover_live(c,a.limit)
            for i,d in enumerate(candidates,1):
                if c.cg_blocked:notes.append('Stopped on access/rate limit response.');break
                print(f'Auditing {i}/{len(candidates)} · {d["sample_group"]}',flush=True);audits.append(v3.audit_diverse(c,d,epoch))
            if not audits:mode='LIVE — incomplete'
        mode,notes=normalize_presentation(mode,notes)
        folder=ROOT/'private_results'/('competition_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        rel.write_results(folder,audits,mode,notes,c.evidence if c else None)
        target=folder/'competition.html';target.write_text(render(audits,mode,notes),encoding='utf-8')
        print('Private diagnostics:',folder/'diagnostic_counts.json');print('Keep private_results out of GitHub.')
    print('Dashboard:',target)
    if not a.no_browser:webbrowser.open(target.as_uri())
if __name__=='__main__':main()

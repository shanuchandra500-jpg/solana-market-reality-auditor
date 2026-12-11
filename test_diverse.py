import unittest, tempfile, json
from pathlib import Path
from unittest.mock import Mock
from diverse import *
from test_batch import fixture, M, P, END
M2='A'*44; M3='B'*44; P2='C'*44; P3='D'*44

def p(m,pool):
    x=fixture(m);x['attributes']['address']=pool;return x

def candles(rows,side='base',mint=M):
    return {'meta':{side:{'address':mint}},'data':{'attributes':{'ohlcv_list':rows}}}

class DiverseTests(unittest.TestCase):
    def test_strata_dedupe_and_multi_priority(self):
        pages=[('New pools',{'data':[p(M,P)]}),('Established pools',{'data':[p(M3,P3),p(M2,P),p(M2,P2)]}),('Thin-reserve pools',{'data':[p(M,P),p(M3,P3)]})]
        out=discovery_candidates(pages,8)
        self.assertEqual([x['mint'] for x in out],[M2,M,M3]);self.assertEqual(out[0]['discovery_pool_count'],2)
        self.assertEqual(out[1]['strata'],['New pools','Thin-reserve pools'])
    def test_exclude_sol_usdc_invalid_pool(self):
        self.assertEqual(discovery_candidates([('New pools',{'data':[p(SOL,P),p(USDC,P),p(M,'invalid')]})],8),[])
    def test_limit(self):
        self.assertEqual(len(discovery_candidates([('New pools',{'data':[p(M,P),p(M2,P2)]})],1)),1)
    def test_hourly_and_partial(self):
        r=parse_history(candles([[END-3600,1,2,1,2,12],[END,1,2,1,2,8],[END-25*3600,1,2,1,2,3]]),M,'base','hour',END)
        self.assertEqual((r['covered'],r['volume_sum'],r['returned_rows']),(1,12,3))
    def test_identity_side(self):
        with self.assertRaises(ValueError):parse_history(candles([],side='quote'),M,'base','day',END)
    def test_empty_not_zero(self):
        r=parse_history(candles([]),M,'base','day',END);self.assertEqual(r['status'],'empty response');self.assertIsNone(r['volume_sum'])
    def test_bad_and_conflict(self):
        t=END-3600;r=parse_history(candles([[t,1,2,1,2,1],[t,1,2,1,2,2],[t-3600,2,1,1,2,3]]),M,'base','hour',END);self.assertEqual(r['covered'],0);self.assertEqual(r['status'],'no valid candles in window')
    def test_fetch_error(self):
        c=Mock();c.gecko.side_effect=RuntimeError('HTTP 429');r=fetch_history(c,M,{'address':P,'side':'base'},'hour',END);self.assertEqual(r['status'],'unavailable: HTTP 429');self.assertIsNone(r['returned_rows'])
    def test_quote_side_query(self):
        c=Mock();c.gecko.return_value=candles([],side='quote');fetch_history(c,M,{'address':P,'side':'quote'},'hour',END);self.assertEqual(c.gecko.call_args.args[1]['token'],'quote')
    def test_live_fixture(self):
        class Fake:
            def gecko(self,path,params=None):
                if path.endswith('/ohlcv/day'):return candles([[END-86400,1,2,1,2,10]])
                if path.endswith('/ohlcv/hour'):return candles([[END-3600,1,2,1,2,5]])
                if path.endswith('/trades'):return {'data':[{'id':'x','attributes':{'tx_hash':'sig','from_token_address':M,'volume_in_usd':10}}]}
                return {'data':[p(M,P)]}
            def rpc(self,*a):return {'meta':{'err':None,'preTokenBalances':[{'mint':M}]}}
        d=audit_diverse(Fake(),{'mint':M,'label':'Test','symbol':'TEST','sample_group':'New pools'},END);r=summary_rows([d])[0]
        self.assertEqual((r['eligible_pools'],r['hourly_candles'],r['history_days'],r['rpc_corroborated']),(1,1,1,1))
    def test_dashboard_escape(self):
        ds=demo_diverse();ds[0]['candidate']['label']='<img onerror=alert(1)>';out=dashboard(ds,'demo',[]);self.assertNotIn('<img onerror=',out);self.assertIn('&lt;img',out)
    def test_export_counts_only(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t);write_results(f,demo_diverse(),'demo',[]);self.assertTrue((f/'token_5.html').exists());d=json.loads((f/'diagnostic_counts.json').read_text());self.assertEqual(d['attempted'],5);self.assertNotIn('synthetic-mint',json.dumps(d));self.assertFalse((f/'private_evidence.json').exists())
    def test_empty_discovery(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t);write_results(f,[],'incomplete',[]);self.assertEqual(json.loads((f/'diagnostic_counts.json').read_text())['attempted'],0)
if __name__=='__main__':unittest.main()

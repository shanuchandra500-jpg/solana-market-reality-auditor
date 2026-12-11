import unittest, tempfile, json
from pathlib import Path
from unittest.mock import patch
from batch import *
M='48KTJv1Nad6sSLMWkrsTXvamcPXpqvvh2DWgo5ntgkLY'
P='7H3PgvKXHDeSzPG4x7mXbxAZxn23ktrGgtkAFpCyrPcH'
END=86400*21000

def fixture(m=M):
    return {'attributes':{'address':P,'name':'Example / SOL','base_token_price_usd':'0.2','reserve_in_usd':'1000'},'relationships':{'base_token':{'data':{'id':'solana_'+m}},'quote_token':{'data':{'id':'solana_'+SOL}}}}
def candles(rows,m=M):return {'meta':{'base':{'address':m},'quote':{'address':SOL}},'data':{'attributes':{'ohlcv_list':rows}}}
class BatchTests(unittest.TestCase):
    def test_discovery(self):
        data={'data':[fixture(),fixture(),fixture(SOL)],'included':[{'type':'token','id':'solana_'+M,'attributes':{'symbol':'ABC'}}]}
        self.assertEqual(len(discover(data,20)),1);self.assertEqual(discover(data,5)[0]['symbol'],'ABC')
    def test_missing_metadata(self):self.assertEqual(discover({'data':[fixture()]},1)[0]['symbol'],'')
    def test_history(self):
        h=historical(candles([[END-86400,1,2,1,2,30],[END,1,2,1,2,50],[END-2*86400,1,2,1,2,0]]),M,END)
        self.assertEqual(h['covered_days'],2);self.assertEqual(h['positive_volume_days'],1);self.assertEqual(h['volume_sum'],30)
    def test_history_bad_identity(self):
        with self.assertRaises(ValueError): historical(candles([],USDC),M,END)
    def test_history_invalid_and_conflict(self):
        t=END-86400; self.assertEqual(historical(candles([[t,1,2,1,2,30],[t,1,2,1,2,20],[t-86400,2,1,1,2,3]]),M,END)['covered_days'],0)
    def test_symbol_collision(self):self.assertEqual(collisions(demo_batch()),{'abc'})
    def test_missing_values(self):self.assertIsNone(summaries(demo_batch())[-1]['priced_reserve_usd'])
    def test_csv_injection(self):self.assertEqual(safe_csv('=1+1'),"'=1+1")
    def test_dashboard_escape(self):
        ds=demo_batch();ds[0]['candidate']['label']='<img onerror=alert(1)>';out=dashboard(ds,'demo',[]);self.assertNotIn('<img onerror=',out);self.assertIn('&lt;img',out)
    def test_export(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t);write_results(f,demo_batch(),'demo',[]);self.assertEqual(len(json.loads((f/'audits.json').read_text())['audits']),5);self.assertTrue((f/'token_5.html').exists());self.assertFalse((f/'private_evidence.json').exists())
    def test_rpc_fallback(self):
        c=BatchClient('fake');c.request=lambda u,*a: {'result':None if u==PRIMARY else {'meta':{}}};self.assertEqual(c.rpc('getTransaction',['sig']),{'meta':{}})
    def test_rpc_allowlist(self):
        with self.assertRaises(ValueError):BatchClient('fake').rpc('sendTransaction',[])
    def test_cg_stop(self):
        c=BatchClient('fake');c.request=lambda *a: (_ for _ in ()).throw(RuntimeError('HTTP 429'))
        with self.assertRaises(RuntimeError):c.gecko('/ping')
        self.assertTrue(c.cg_blocked)
        with self.assertRaises(RuntimeError):c.gecko('/ping')
    def test_live_fixture(self):
        class Fake:
            def gecko(self,path,params=None):
                if '/ohlcv/' in path:return candles([[END-86400,1,2,1,2,10]])
                if path.endswith('/trades'):return {'data':[{'id':'x','attributes':{'tx_hash':'sig','from_token_address':M,'volume_in_usd':10}}]}
                return {'data':[fixture()]}
            def rpc(self,*a):return {'meta':{'err':None,'preTokenBalances':[{'mint':M}]}}
        d=audit_one(Fake(),discover({'data':[fixture()]},1)[0],END);self.assertEqual(d['metrics']['eligible_pools'],1);self.assertEqual(d['history']['covered_days'],1);self.assertEqual(summaries([d])[0]['rpc_corroborated'],1)
if __name__=='__main__':unittest.main()

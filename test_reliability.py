import copy,json,tempfile,unittest
from pathlib import Path
from reliability import *

class ReliabilityTests(unittest.TestCase):
    def setUp(self):self.d=demo()[0]
    def test_thin_extreme(self):
        r=assess(self.d);self.assertAlmostEqual(r['raw']['spread_pct'],(101/70-1)*100);self.assertAlmostEqual(r['filtered']['spread_pct'],1);self.assertEqual(r['filtered']['pools'],2)
        self.assertAlmostEqual(r['filtered']['retained_reserve_pct'],100000/100004*100)
    def test_exact_counter(self):
        self.d['pools'][1]['counter_mint']='fake-USDC';self.d['pools'][1]['name']='Token / USDC';r=assess(self.d);self.assertIsNone(r['usdc']['spread_pct']);self.assertEqual(r['usdc']['pools'],1)
    def test_thresholds(self):
        r=assess(self.d);self.assertEqual([x['pools'] for x in r['thresholds']],[3,2,2,0]);self.assertIsNone(r['thresholds'][-1]['included_reserve_usd'])
    def test_zero_and_missing(self):
        self.d['pools'][0]['price']=None;self.d['pools'][1]['reserve']=0;r=assess(self.d);self.assertEqual(r['raw']['pools'],1);self.assertIsNone(r['raw']['spread_pct']);self.assertIsNone(r['filtered']['spread_pct'])
    def test_duplicate(self):
        p=self.d['pools'][0];self.d['pools'].append(copy.deepcopy(p));self.assertEqual(comparison(self.d['pools'])['pools'],3)
        self.d['pools'][-1]['price']=999;self.assertEqual(comparison(self.d['pools'])['pools'],2)
    def test_anomaly_preserve(self):
        before=copy.deepcopy(self.d['daily']);r=assess(self.d);self.assertEqual(len(r['daily_anomalies']),1);self.assertEqual(self.d['daily'],before);self.assertAlmostEqual(r['daily_anomalies'][0]['high_ratio'],800/101)
    def test_downside_wick(self):
        self.d['daily']['candles'][0].update(high=101,low=10);r=assess(self.d);self.assertIn('Lower body',r['daily_anomalies'][0]['flags'])
    def test_missing_history(self):self.assertEqual(anomaly_rows({'candles':[]}),[])
    def test_body_not_close_only(self):
        self.d['daily']['candles'][0].update(open=700,high=800,low=99,close=101);self.assertEqual(anomaly_rows(self.d['daily']),[])
    def test_invalid_candle(self):self.d['daily']['candles'][0]['high']=1;self.assertEqual(anomaly_rows(self.d['daily']),[])
    def test_escapes(self):
        self.d['candidate']['symbol']='<script>alert(1)</script>';decorate([self.d]);self.assertNotIn('<script>alert(1)</script>',render_dashboard([self.d],'demo',[]))
    def test_export(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t);write_results(f,[self.d],'demo',[]);diag=json.loads((f/'diagnostic_counts.json').read_text());self.assertEqual(diag['daily_wick_flags'],1);self.assertNotIn('synthetic-mint',json.dumps(diag));self.assertIn('Evidence reliability', (f/'token_1.html').read_text());self.assertTrue((f/'reliability_summary.csv').exists())
    def test_replay(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'audits.json';f.write_text(json.dumps({'mode':'SYNTHETIC DEMO','audits':[self.d]}));self.assertFalse(is_live_replay(f))
            self.d['mode']='LIVE — fixture';self.d['mint']='A'*44;f.write_text(json.dumps({'mode':'LIVE — fixture','audits':[self.d]}));orig=f.read_bytes();a,m,n=load_replay(f);self.assertIn('OFFLINE REPLAY',m);self.assertEqual(a[0]['generated_at'],self.d['generated_at']);self.assertEqual(f.read_bytes(),orig)
    def test_empty(self):
        with tempfile.TemporaryDirectory() as t:write_results(Path(t),[],'LIVE — incomplete',[]);self.assertEqual(json.loads((Path(t)/'diagnostic_counts.json').read_text())['attempted'],0)
if __name__=='__main__':unittest.main()

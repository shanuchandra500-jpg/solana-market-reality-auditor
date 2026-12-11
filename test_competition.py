import json, re, unittest
import competition as c
import reliability as r
class TestCompetition(unittest.TestCase):
 def test_demo_marked(self):
  s=c.demo();self.assertIn('SYNTHETIC DEMO',s);self.assertNotIn('__AUDIT_PAYLOAD__',s)
 def test_payload_preserves_thresholds(self):
  a=r.demo();p=c.payload(a,'synthetic',[]);self.assertEqual(p['thresholds'],[0,1000,10000,100000]);self.assertAlmostEqual(p['tokens'][0]['thresholds'][1]['spread_pct'],1)
 def test_script_escape(self):
  a=r.demo();a[0]['candidate']['symbol']='</script><script>alert(1)</script>';s=c.render(a,'synthetic',[]);self.assertNotIn('</script><script>alert(1)',s);m=re.search(r'<script id="data" type="application/json">(.*?)</script>',s,re.S);self.assertEqual(json.loads(m.group(1))['tokens'][0]['symbol'],a[0]['candidate']['symbol'])
 def test_empty(self):
  self.assertEqual(c.payload([],'LIVE — incomplete',[])['tokens'],[])
 def test_source_preserved(self):
  a=r.demo();before=json.dumps(a,sort_keys=True);c.render(a,'synthetic',[]);self.assertEqual(before,json.dumps(a,sort_keys=True))

 def test_replay_presentation_dedup(self):
  mode='LIVE — bounded stratified sample · OFFLINE REPLAY (original observation times)'
  p=c.payload(r.demo(),mode+' · OFFLINE REPLAY (original observation times)',['same note','same note','other note'])
  self.assertEqual(p['mode'],mode);self.assertEqual(p['notes'],['same note','other note'])
 def test_payload_calculations_unchanged(self):
  a=r.demo();p=c.payload(a,'synthetic',[])
  for d,t in zip(a,p['tokens']):
   r0=r.assess(d);self.assertEqual(t['raw'],r0['raw']);self.assertEqual(t['thresholds'],r0['thresholds']);self.assertEqual(t['usdc_thresholds'],r0['usdc_thresholds']);self.assertEqual(t['daily_flags'],r0['daily_anomalies']);self.assertEqual(t['hourly_flags'],r0['hourly_anomalies'])

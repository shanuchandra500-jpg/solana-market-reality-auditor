import unittest
from audit import *
class Tests(unittest.TestCase):
    def test_demo(self): self.assertIn('SYNTHETIC',demo()['mode'])
    def test_weighted(self): self.assertEqual(metrics(demo()['pools'])['reference_price'],1)
    def test_spread(self): self.assertAlmostEqual(metrics(demo()['pools'])['price_spread_pct'],30)
    def test_concentration(self): self.assertEqual(metrics(demo()['pools'])['largest_pool_share_pct'],80)
    def test_empty(self): self.assertIsNone(metrics([])['reference_price'])
    def test_nonfinite(self): self.assertIsNone(num('NaN'))
    def test_negative(self): self.assertIsNone(num(-1))
    def test_pool_identity_and_side(self):
        p={'attributes':{'address':'p','base_token_price_usd':'2','quote_token_price_usd':'3'},'relationships':{'base_token':{'data':{'id':'solana_A'}},'quote_token':{'data':{'id':'solana_B'}}}}
        self.assertEqual(pool_rows({'data':[p,p]},'B')[0]['price'],3); self.assertEqual(len(pool_rows({'data':[p,p]},'B')),1);self.assertEqual(pool_rows({'data':[p]},'C'),[])
    def test_quote(self): self.assertAlmostEqual(quote_row({'inputMint':'a','outputMint':USDC,'inAmount':'100','outAmount':'9500000'},'a',100,10)['gap_pct'],5)
    def test_wrong_quote(self):
        with self.assertRaises(ValueError):quote_row({'inputMint':'b'},'a',1,1)
    def test_rpc(self): self.assertEqual(check_tx({'meta':{'err':None,'preTokenBalances':[{'mint':'a'}]}},'a'),'successful transaction; mint observed')
    def test_rpc_missing(self): self.assertEqual(check_tx(None,'a'),'unavailable')
    def test_html_escape(self):
        d=demo();d['mint']='<script>';self.assertIn('&lt;script&gt;',report(d))
if __name__=='__main__':unittest.main()

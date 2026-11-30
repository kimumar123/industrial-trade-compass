import unittest, datetime as dt, sys
sys.path.insert(0,'.')
from engines.refresh import procurement_release,merge,category,trade_rows,months,UTC,fetch
NOW=dt.datetime(2026,11,30,tzinfo=UTC)
def notice(): return {'ocid':'test','id':'r1','date':'2026-11-29T00:00:00Z','tender':{'title':'Industrial pumps','status':'active','tenderPeriod':{'endDate':'2026-12-10T00:00:00Z'},'value':{'amount':100,'currency':'GBP'}},'buyer':{'name':'Fixture buyer'}}
class EngineTests(unittest.TestCase):
 def test_normalize(self):
  r=procurement_release(notice(),NOW); self.assertTrue(r['active']); self.assertEqual(r['category'],'Pumps and valves'); self.assertEqual(r['amount'],100)
 def test_expiry(self): self.assertFalse(procurement_release(notice(),NOW+dt.timedelta(days=20))['active'])
 def test_cancellation(self):
  n=notice(); first=procurement_release(n,NOW); n['date']='2026-11-30T00:00:00Z'; n['tag']=['tenderCancellation']; self.assertFalse(merge([first],[procurement_release(n,NOW)],NOW)[0]['active'])
 def test_missing_value(self):
  n=notice(); del n['tender']['value']; self.assertIsNone(procurement_release(n,NOW)['amount'])
 def test_nonindustrial(self): self.assertIsNone(category('Office stationery'))
 def test_duplicate(self):
  r=procurement_release(notice(),NOW); self.assertEqual(len(merge([r],[r],NOW)),1)
 def test_trade(self):
  rows=trade_rows([['CTY_NAME','CTY_CODE','GEN_VAL_MO'],['CANADA','1220','12'],['WORLD','0000','99']], 'imports','2026-08','8413'); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['value_usd'],12)
 def test_months(self): self.assertEqual(list(months(NOW)),['2026-06','2026-07','2026-08'])
 def test_ssrf(self):
  with self.assertRaises(ValueError): fetch('http://127.0.0.1/','api.census.gov')
 def test_no_deadline(self):
  n=notice(); del n['tender']['tenderPeriod']; self.assertFalse(procurement_release(n,NOW)['active'])
 def test_no_fake_currency(self):
  n=notice(); n['tender']['value']['currency']='?'; self.assertIsNone(procurement_release(n,NOW)['amount'])
if __name__=='__main__': unittest.main()

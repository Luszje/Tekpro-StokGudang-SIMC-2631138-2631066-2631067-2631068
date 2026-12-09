"""Regression tests: multi-item requests are atomic and cannot double-submit."""
import os,tempfile,unittest,json,secrets
os.environ['GUDANG_DATA']=tempfile.mkdtemp()
from app import app,db,generate_password_hash
class ScanTests(unittest.TestCase):
 def setUp(self):
  with db() as c:
   c.execute('DELETE FROM requests');c.execute('DELETE FROM movements');c.execute('DELETE FROM transfers');c.execute('DELETE FROM stock');c.execute('DELETE FROM products');c.execute('DELETE FROM locations');c.execute('DELETE FROM users')
   c.execute("INSERT INTO users VALUES(1,'test',?,'admin')",(generate_password_hash('test-pass-123'),))
   c.executemany('INSERT INTO locations VALUES(?,?)',[(1,'A'),(2,'B')]);c.executemany('INSERT INTO products VALUES(?,?,?,?,?)',[(1,'001','Aqua','pcs',10),(2,'002','Indomie','pcs',10)])
   c.executemany('INSERT INTO stock VALUES(?,?,?)',[(1,1,10),(2,1,2)])
  self.client=app.test_client()
  with self.client.session_transaction() as s:s.update(user=1,role='admin',name='test',csrf='safe-test')
 def post(self,items,action='in',token=None,**kw):
  return self.client.post('/action/'+action,data=dict(csrf='safe-test',token=token or secrets.token_hex(24),location=1,destination=2,items=json.dumps(items),**kw),headers={'Accept':'application/json'})
 def test_mixed_scan_and_retry(self):
  items=[dict(barcode='001',name='Aqua Baru',qty=3),dict(barcode='002',name='Indomie',qty=2)];token='x'*32
  self.assertEqual(self.post(items,token=token).status_code,200)
  self.assertEqual(self.post(items,token=token).status_code,400)
  with db() as c:
   self.assertEqual([r[0] for r in c.execute('SELECT qty FROM stock ORDER BY product')],[13,4]);self.assertEqual(c.execute('SELECT name FROM products WHERE id=1').fetchone()[0],'Aqua Baru')
 def test_atomic_failure_keeps_names_and_stock(self):
  r=self.post([dict(barcode='001',name='Changed',qty=1),dict(barcode='002',qty=99)],'out')
  self.assertEqual(r.status_code,400)
  with db() as c:
   self.assertEqual(c.execute('SELECT qty FROM stock WHERE product=1').fetchone()[0],10);self.assertEqual(c.execute('SELECT name FROM products WHERE id=1').fetchone()[0],'Aqua');self.assertEqual(c.execute('SELECT count(*) FROM movements').fetchone()[0],0)
 def test_invalid_and_staff(self):
  for items in [[],{},[{'barcode':'001','qty':0}],[{'barcode':'001','qty':1.5}],[{'barcode':'missing','qty':1}],[{'barcode':'001','qty':1},{'barcode':'001','qty':2}]]: self.assertEqual(self.post(items).status_code,400)
  with self.client.session_transaction() as s:s['role']='staf'
  self.assertEqual(self.post([dict(barcode='001',name='Changed',qty=1)]).status_code,400)
  self.assertEqual(self.post([dict(barcode='001',name='Aqua',qty=1)]).status_code,200)
 def test_multi_transfer(self):
  self.assertEqual(self.post([dict(barcode='001',qty=2),dict(barcode='002',qty=1)],'transfer').status_code,200)
  with db() as c:self.assertEqual(c.execute('SELECT count(*) FROM transfers').fetchone()[0],2)
 def test_scan_pages(self):
  for path in ['/catalog','/in','/out','/transfer','/damage']:
   r=self.client.get(path);self.assertEqual(r.status_code,200);self.assertIn(b'zxing-browser-0.1.5.min.js',r.data)
if __name__=='__main__':unittest.main()

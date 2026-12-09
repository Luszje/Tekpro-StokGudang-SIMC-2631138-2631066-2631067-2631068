import os,tempfile,unittest
os.environ['GUDANG_DATA']=tempfile.mkdtemp()
from app import app,db,stock_in,stock_out,transfer_item,receive_transfer,damaged_item,generate_password_hash
class Tests(unittest.TestCase):
 def test_workflow(self):
  with db() as c:
   c.execute("INSERT INTO users VALUES(1,'admin',?,'admin')",(generate_password_hash('password123'),))
   c.execute("INSERT INTO users VALUES(2,'staf',?,'staf')",(generate_password_hash('password123'),))
   c.executemany('INSERT INTO locations VALUES(?,?)',[(1,'Gudang A'),(2,'Toko')])
   c.execute("INSERT INTO products VALUES(1,'123','Indomie','pcs',10)")
   stock_in(c,1,1,50,'supplier',1);stock_out(c,1,1,5,'penjualan',1);damaged_item(c,1,1,2,'rusak',1)
   transfer_item(c,1,1,2,30,'',1);receive_transfer(c,1,28,1)
   self.assertEqual(c.execute('SELECT qty FROM stock WHERE location=1').fetchone()[0],13)
   self.assertEqual(c.execute('SELECT qty FROM stock WHERE location=2').fetchone()[0],28)
   with self.assertRaises(ValueError):stock_out(c,1,1,14,'',1)
   with self.assertRaises(ValueError):receive_transfer(c,1,28,1)
  client=app.test_client()
  self.assertEqual(client.get('/').status_code,302)
  client.get('/login')
  with client.session_transaction() as s:csrf=s['csrf']
  self.assertEqual(client.post('/login',data={'csrf':csrf,'username':'admin','password':'password123'}).status_code,302)
  for path in ['/','/catalog','/in','/out','/transfer','/history','/damage','/report','/admin','/export/consolidation.csv']:
   self.assertEqual(client.get(path).status_code,200,path)
  with client.session_transaction() as s:csrf=s['csrf']
  data={'csrf':csrf,'token':'a'*32,'barcode':'123','location':1,'qty':1,'back':'in'}
  client.post('/action/in',data=data);client.post('/action/in',data=data)
  with db() as c:self.assertEqual(c.execute('SELECT qty FROM stock WHERE location=1').fetchone()[0],14)
  self.assertEqual(client.post('/action/in',data={}).status_code,400)
  with client.session_transaction() as s:s['user']=2;s['role']='staf'
  self.assertEqual(client.get('/admin').status_code,403)
  self.assertEqual(client.post('/action/product',data={'csrf':csrf,'token':'b'*32}).status_code,403)
if __name__=='__main__':unittest.main()

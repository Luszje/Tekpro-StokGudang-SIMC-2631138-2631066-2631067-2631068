import os,tempfile,unittest,secrets,json
os.environ['GUDANG_DATA']=tempfile.mkdtemp()
from app import app,db,archive_product,stock_in,stock_out,transfer_item,receive_transfer,show_stock
class CatalogTests(unittest.TestCase):
 def setUp(self):
  with db() as c:
   for table in ['product_archives','requests','movements','transfers','stock','products','locations','users']:c.execute('DELETE FROM '+table)
   c.execute("INSERT INTO users VALUES(1,'Admin','unused','admin')")
   c.executemany('INSERT INTO locations VALUES(?,?)',[(1,'A'),(2,'B')]);c.execute("INSERT INTO products VALUES(1,'123','Produk','pcs',10)")
  self.client=app.test_client()
  with self.client.session_transaction() as s:s.update(user=1,role='admin',name='Admin',csrf='test')
 def post(self,action,**kwargs):
  return self.client.post('/action/'+action,data=dict(csrf='test',token=secrets.token_hex(24),product=1,back='catalog',**kwargs),headers={'Accept':'application/json'})
 def test_archive_restore_history(self):
  with db() as c:stock_in(c,1,1,5,'',1);stock_out(c,1,1,5,'',1)
  before=self.client.get('/api/revision').json['revision'];self.assertEqual(self.post('archive').status_code,200)
  self.assertNotEqual(before,self.client.get('/api/revision').json['revision'])
  with db() as c:self.assertEqual(len(show_stock(c,1)),0);self.assertEqual(c.execute('SELECT count(*) FROM movements').fetchone()[0],2)
  self.assertIn(b'Produk',self.client.get('/history').data)
  self.assertEqual(self.post('in',location=1,barcode='123',qty=1).status_code,400)
  self.assertEqual(self.post('product',barcode='123',name='Dup',unit='pcs',minimum=10).status_code,400)
  self.assertEqual(self.post('restore').status_code,200)
  with db() as c:self.assertEqual(show_stock(c,1)[0]['id'],1)
 def test_all_locations_and_in_transit(self):
  with db() as c:stock_in(c,1,2,4,'',1)
  self.assertEqual(self.post('archive').status_code,400)
  with db() as c:transfer_item(c,1,2,1,4,'',1)
  self.assertEqual(self.post('archive').status_code,400)
  with db() as c:receive_transfer(c,1,0,1)
  self.assertEqual(self.post('archive').status_code,200)
  self.assertIn(b'Produk',self.client.get('/export/consolidation.csv').data)
 def test_staff_and_csrf(self):
  with self.client.session_transaction() as s:s['role']='staf'
  self.assertEqual(self.post('archive').status_code,403);self.assertEqual(self.post('restore').status_code,403)
  self.assertEqual(self.client.post('/action/archive',data={'product':1}).status_code,400)
 def test_name_concurrency_and_shared_data(self):
  self.assertEqual(self.post('in',location=1,items=json.dumps([dict(barcode='123',original_name='Produk',name='Baru',qty=2)])).status_code,200)
  self.assertEqual(self.post('in',location=1,items=json.dumps([dict(barcode='123',original_name='Produk',name='Lama',qty=2)])).status_code,400)
  self.assertEqual(self.post('in',location=1,items=json.dumps([dict(barcode='123',original_name='Produk',name='Produk',qty=1)])).status_code,200)
  for route in ['/catalog','/history','/in','/out','/damage','/transfer']:self.assertIn(b'Baru',self.client.get(route).data)
  with db() as c:self.assertEqual(show_stock(c,1)[0]['qty'],3)
if __name__=='__main__':unittest.main()

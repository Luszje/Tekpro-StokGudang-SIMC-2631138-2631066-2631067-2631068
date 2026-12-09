/* ScanGate separates one physical presentation from repeated video frames. */
class ScanGate {
  constructor(){this.held='';this.lastSeen=0;}
  observe(code,now){
    if(!code){if(now-this.lastSeen>=450)this.held='';return false;}
    this.lastSeen=now;
    if(code===this.held)return false;
    this.held=code;return true;
  }
}
if(typeof module!=='undefined')module.exports={ScanGate};
if(typeof document!=='undefined')(()=>{
  const $=s=>document.querySelector(s), products=new Map(JSON.parse($('#product-data').textContent).map(p=>[p.barcode,p]));
  const admin=JSON.parse($('#user-role').textContent)==='admin',cart=new Map();
  const scanner=$('#scanner'),video=$('#video'),gate=new ScanGate();
  let mode='cart',receiveButton=null,controls=null,sessionId=0,facing='environment',audio=null,unknownCode='',unknownMode='',saving=false,dirty=false;
  const set=(s,text)=>{const e=$(s);if(e)e.textContent=text;};
  function initAudio(){try{audio??=new(window.AudioContext||window.webkitAudioContext)();audio.resume();}catch(e){}}
  function feedback(){if(navigator.vibrate)navigator.vibrate(50);try{if(!audio)return;const o=audio.createOscillator(),g=audio.createGain();o.connect(g);g.connect(audio.destination);g.gain.value=.06;o.frequency.value=1000;o.start();o.stop(audio.currentTime+.08);}catch(e){}}
  function totals(){const items=[...cart.values()];return `${items.length} produk · ${items.reduce((n,p)=>n+Number(p.qty||0),0)} unit`;}
  function serialize(){if($('#cart-json'))$('#cart-json').value=JSON.stringify([...cart.values()]);set('#cart-total',totals());dirty=cart.size>0;}
  function render(){
    const root=$('#cart-items');if(!root)return;root.replaceChildren();
    if(!cart.size){const p=document.createElement('p');p.className='empty-cart';p.textContent='Hasil scan akan muncul di sini.';root.append(p);}
    for(const item of cart.values()){
      const row=document.createElement('article');row.className='scan-item';
      const label=document.createElement('label');label.textContent='Nama produk';
      const name=document.createElement('input');name.value=item.name;name.maxLength=120;name.required=true;name.readOnly=!admin;name.setAttribute('aria-label','Nama produk '+item.barcode);
      name.addEventListener('input',()=>{item.name=name.value;serialize();});label.append(name);
      const code=document.createElement('small');code.textContent=item.barcode;label.append(code);
      const stepper=document.createElement('div');stepper.className='stepper';
      const minus=document.createElement('button');minus.type='button';minus.className='secondary';minus.textContent='−';minus.setAttribute('aria-label','Kurangi '+item.name);
      const qty=document.createElement('input');qty.type='number';qty.min=1;qty.max=1000000;qty.value=item.qty;qty.required=true;qty.setAttribute('aria-label','Jumlah '+item.name);
      const plus=document.createElement('button');plus.type='button';plus.className='secondary';plus.textContent='+';plus.setAttribute('aria-label','Tambah '+item.name);
      const badge=document.createElement('strong');badge.className='qty-badge';badge.textContent='×'+item.qty;
      qty.addEventListener('input',()=>{item.qty=qty.value;badge.textContent='×'+qty.value;serialize();});
      minus.onclick=()=>{item.qty=Math.max(1,Number(item.qty)-1);render();};plus.onclick=()=>{item.qty=Math.min(1000000,Number(item.qty)+1);render();};
      const remove=document.createElement('button');remove.type='button';remove.className='remove-item';remove.textContent='Hapus';remove.onclick=()=>{cart.delete(item.barcode);render();};
      stepper.append(minus,qty,plus,badge);row.append(label,stepper,remove);root.append(row);
    }serialize();
  }
  function add(code,amount=1){
    const p=products.get(code);if(!p){unknown(code);return false;}
    const old=cart.get(code),qty=Number(old?.qty||0)+amount;
    if(!Number.isInteger(qty)||qty<1||qty>1000000){set('#scan-status','Jumlah harus 1–1.000.000.');return false;}
    cart.set(code,{barcode:code,name:old?.name||p.name,original_name:old?.original_name||p.name,qty});render();
    const text=`✓ ${old?.name||p.name} · ×${qty}`;set('#scan-status',text);set('#camera-last',text);feedback();return true;
  }
  function unknown(code){unknownCode=code;unknownMode=mode;stopCamera();set('#unknown-message',`Tidak ada produk dengan barcode ini: ${code}. Silakan masukkan data barang.`);$('#unknown').showModal();}
  function onCode(raw){
    const code=String(raw).trim();if(!code||code.length>100)return;
    if(mode==='product'){ $('#new-barcode').value=code;feedback();stopCamera();return; }
    if(mode==='receive'){
      if(code!==receiveButton.dataset.code){set('#camera-last','Kode berbeda dari produk kiriman. Tidak ditambahkan.');return;}
      const q=$('#receive-'+receiveButton.dataset.transfer);q.value=Math.min(1000000,Number(q.value||0)+1);set('#camera-last',`✓ ${receiveButton.dataset.name} · ×${q.value}`);feedback();return;
    }
    if(mode==='catalog'){
      const p=products.get(code);if(!p){unknown(code);return;}
      feedback();stopCamera();const result=$('#catalog-result');result.replaceChildren();const text=document.createElement('p');text.className='flash success';text.textContent=`✓ ${p.name} · Stok ${p.qty} ${p.unit} · Barcode ${code}`;result.append(text);
      $('#catalog-search input[name=q]').value=code;
      // Keep the result local so scanning does not discard the active page.
      for(const row of document.querySelectorAll('.card table tr')){if(row.querySelector('td'))row.hidden=row.children[1]?.textContent.trim()!==code;}
      return;
    }
    add(code);
  }
  function stopCamera(){sessionId++;if(controls){controls.stop();controls=null;}if(video.srcObject)video.srcObject.getTracks().forEach(t=>t.stop());video.srcObject=null;if(scanner.open)scanner.close();}
  async function startCamera(){
    stopCamera();const id=++sessionId;gate.held='';gate.lastSeen=0;scanner.showModal();set('#camera-status','Menyiapkan kamera…');set('#camera-last','Arahkan satu barcode atau QR ke bingkai.');
    if(!window.isSecureContext||!navigator.mediaDevices?.getUserMedia){set('#camera-status','Kamera memerlukan HTTPS. Buka website ini langsung di Safari atau Chrome.');return;}
    if(!window.ZXingBrowser){set('#camera-status','Pembaca belum termuat. Muat ulang halaman, atau masukkan kode manual.');return;}
    try{
      const reader=new ZXingBrowser.BrowserMultiFormatReader(undefined,{delayBetweenScanAttempts:100,delayBetweenScanSuccess:100});
      const active=await reader.decodeFromConstraints({video:{facingMode:{ideal:facing},width:{ideal:1280},height:{ideal:720}},audio:false},video,(result,error,c)=>{
        if(id!==sessionId){c?.stop();return;}
        const code=result?.getText()||'';
        if(gate.observe(code,Date.now()))onCode(code);
      });
      if(id!==sessionId){active.stop();return;}controls=active;set('#camera-status','Kamera aktif · 1 scan = 1 unit');
    }catch(e){if(id!==sessionId)return;set('#camera-status',e.name==='NotAllowedError'?'Izin kamera ditolak. Izinkan kamera pada pengaturan situs Safari/Chrome lalu coba lagi.':e.name==='NotFoundError'?'Kamera tidak ditemukan. Gunakan input manual atau scanner USB.':'Kamera gagal dibuka. Tutup aplikasi lain yang memakai kamera lalu coba lagi.');}
  }
  document.querySelectorAll('[data-scan]').forEach(b=>b.onclick=()=>{mode=b.dataset.scan;receiveButton=b;initAudio();startCamera();});
  $('#stop-camera').onclick=$('#finish-camera').onclick=stopCamera;
  $('#restart-camera').onclick=()=>{facing=facing==='environment'?'user':'environment';startCamera();};
  scanner.addEventListener('cancel',stopCamera);document.addEventListener('visibilitychange',()=>{if(document.hidden)stopCamera();});window.addEventListener('pagehide',stopCamera);
  $('#close-unknown').onclick=()=>$('#unknown').close();
  if($('#create-unknown'))$('#create-unknown').onclick=()=>{$('#unknown').close();$('#new-barcode').value=unknownCode;$('#product-dialog').showModal();};
  const barcode=$('#barcode');
  function addInput(){initAudio();mode='cart';const code=barcode.value.trim();if(code){onCode(code);barcode.value='';barcode.focus();}}
  if(barcode){barcode.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();addInput();}});$('#add-code').onclick=addInput;$('#add-manual').onclick=()=>{mode='cart';const n=Number($('#manual-qty').value);if(!$('#manual-product').value||!Number.isInteger(n)||n<1||n>1000000){set('#scan-status','Pilih produk dan isi jumlah bulat yang valid.');return;}add($('#manual-product').value,n);};}
  // A USB scanner can search the catalogue by typing its code and Enter.
  $('#catalog-search')?.addEventListener('submit',e=>{const code=e.currentTarget.elements.q.value.trim();if(products.has(code)){e.preventDefault();mode='catalog';onCode(code);}});
  $('#product-form').addEventListener('submit',async e=>{
    e.preventDefault();const form=e.currentTarget,button=form.querySelector('button:not([type=button])');button.disabled=true;set('#product-error','');
    const data=new FormData(form);
    try{const r=await fetch(form.action,{method:'POST',body:data,headers:{Accept:'application/json'}});const body=await r.json();if(!r.ok||!body.ok)throw Error(body.error||'Produk belum disimpan.');
      const p={barcode:String(data.get('barcode')).trim(),name:String(data.get('name')).trim(),unit:data.get('unit'),minimum:Number(data.get('minimum')),qty:0};products.set(p.barcode,p);form.elements.token.value=body.token;
      $('#product-dialog').close();
      if(barcode){const opt=document.createElement('option');opt.value=p.barcode;opt.textContent=p.name;$('#barcodes').append(opt);const choice=opt.cloneNode(true);$('#manual-product').append(choice);mode='cart';add(p.barcode);}
      else{window.location.href='/catalog?q='+encodeURIComponent(p.barcode);}
    }catch(err){set('#product-error',err.message||'Koneksi terputus. Periksa katalog sebelum mencoba lagi.');}finally{button.disabled=false;}
  });
  function validCart(){if(!cart.size){set('#transaction-error','Scan atau tambahkan produk dahulu.');return false;}serialize();return $('#transaction').reportValidity();}
  $('#review-cart')?.addEventListener('click',()=>{if(!validCart())return;set('#transaction-error','');const f=$('#transaction');const loc=f.elements.location.selectedOptions[0].text;const dest=f.elements.destination?.selectedOptions[0].text;set('#confirm-summary',`${totals()} · ${loc}${dest?' → '+dest:''}. `+[...cart.values()].map(p=>`${p.name} ×${p.qty}`).join(', '));$('#confirm').showModal();});
  $('#transaction')?.addEventListener('submit',async e=>{
    e.preventDefault();if(saving||!validCart())return;saving=true;$('#save-cart').disabled=true;
    try{const f=e.currentTarget,r=await fetch(f.action,{method:'POST',body:new FormData(f),headers:{Accept:'application/json'}}),body=await r.json();
      if(!r.ok||!body.ok)throw Error(body.error||'Sesi berakhir atau data tidak valid. Muat ulang setelah mencatat daftar barang.');
      const summary=totals();for(const item of cart.values())products.get(item.barcode).name=item.name;
      cart.clear();render();dirty=false;f.elements.token.value=body.token;$('#confirm').close();set('#scan-status',`✓ Berhasil disimpan: ${summary}. Siap untuk transaksi berikutnya.`);set('#transaction-error','');feedback();
      // Refresh server-rendered stock / transfer lists without resubmitting.
      sessionStorage.setItem('stock-success',`✓ Berhasil disimpan: ${summary}. Stok, katalog dan laporan sudah diperbarui.`);window.location.reload();
    }catch(err){$('#confirm').close();set('#transaction-error',err.message||'Koneksi terputus. Daftar tetap tersimpan di layar. Cek Riwayat sebelum mengulangi.');}finally{saving=false;$('#save-cart').disabled=false;}
  });
  document.querySelectorAll('[data-archive-id]').forEach(button=>button.onclick=()=>{
    $('#archive-id').value=button.dataset.archiveId;set('#archive-name',button.dataset.archiveName);$('#archive-confirm').showModal();
  });
  const success=sessionStorage.getItem('stock-success');
  if(success){sessionStorage.removeItem('stock-success');const notice=document.createElement('div');notice.className='flash success';notice.setAttribute('role','status');notice.textContent=success;$('main').prepend(notice);}
  const revisionNode=$('#data-revision');let checking=false,editedForm=false;
  document.addEventListener('input',e=>{if(e.target.closest('form')&&!e.target.closest('#catalog-search,header')&&e.target.id!=='barcode')editedForm=true;});
  async function syncViews(){
    if(!revisionNode||checking||document.hidden||saving)return;checking=true;
    try{const response=await fetch('/api/revision',{cache:'no-store'});if(!response.ok)return;const data=await response.json();
      if(data.revision!==JSON.parse(revisionNode.textContent)){
        const editing=dirty||editedForm||document.querySelector('dialog[open]')||['INPUT','TEXTAREA','SELECT'].includes(document.activeElement?.tagName);
        if(editing){const notice=$('#sync-notice');notice.hidden=false;notice.textContent='Data diperbarui dari perangkat lain. Selesaikan atau batalkan isian lalu muat ulang untuk melihat data terbaru.';}
        else window.location.reload();
      }
    }catch(e){/* Offline: keep the user's form intact. */}finally{checking=false;}
  }
  setInterval(syncViews,15000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)syncViews();});
  window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
})();

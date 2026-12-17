'use strict';
const normalize=s=>s.trim().toLocaleLowerCase();
for(const form of document.querySelectorAll('form')){
  const lines=form.querySelector('[data-lines]');
  const template=form.querySelector('[data-line-template]');
  const scan=form.querySelector('[data-scan]');
  const verify=form.querySelector('[data-verify]');
  const status=form.querySelector('[data-scan-status]');
  const stock=form.querySelector('[data-stock-product]');
  const add=()=>{if(!lines||lines.children.length>=100)return null;lines.append(template.content.cloneNode(true));return lines.lastElementChild;};
  form.querySelector('[data-add-line]')?.addEventListener('click',()=>add()?.querySelector('select').focus());
  lines?.addEventListener('click',e=>{if(!e.target.matches('[data-remove-line]'))return;const row=e.target.closest('tr');if(lines.children.length>1)row.remove();else row.querySelectorAll('input,select').forEach(i=>i.value='');});
  const scanned=()=>{
    const term=normalize(scan.value);if(!term)return;
    if(stock){const matches=[...stock.options].filter(o=>o.dataset.sku&&(normalize(o.dataset.sku)===term||normalize(o.dataset.barcode||'')===term));if(matches.length!==1){status.textContent='No unambiguous SKU or barcode match.';return;}stock.value=matches[0].value;status.textContent=matches[0].textContent;scan.value='';return;}
    const matches=JSON.parse(document.getElementById('product-choices').textContent).filter(p=>normalize(p.sku)===term||normalize(p.barcode)===term);
    if(matches.length!==1){status.textContent='No unambiguous active SKU or barcode match.';return;}
    const product=matches[0];const rows=[...lines.children];
    const row=rows.find(r=>r.querySelector('select').value===String(product.id))||rows.find(r=>!r.querySelector('select').value)||add();
    if(!row){status.textContent='Maximum 100 lines.';return;}
    row.querySelector('select').value=product.id;const qty=row.querySelector('[name=quantity]');qty.value=Math.min(1000000,Number(qty.value||0)+1);status.textContent=`${product.sku} · ${qty.value} units`;scan.value='';
  };
  const verified=()=>{const term=normalize(verify.value);if(!term)return;const matches=[...form.querySelectorAll('[data-sku]')].filter(r=>normalize(r.dataset.sku)===term||normalize(r.dataset.barcode||'')===term);if(matches.length!==1){status.textContent='No unambiguous match on this document.';return;}form.querySelectorAll('.verified-row').forEach(r=>r.classList.remove('verified-row'));const row=matches[0];row.classList.add('verified-row');status.textContent=`Verified ${row.dataset.sku}`;verify.value='';row.querySelector('input').focus();};
  scan?.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();scanned();}});
  verify?.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();verified();}});
  form.querySelector('[data-scan-add]')?.addEventListener('click',scanned);
  form.querySelector('[data-verify-button]')?.addEventListener('click',verified);
  if(form.method==='post')form.addEventListener('submit',e=>{if(form.dataset.confirm&&!window.confirm(form.dataset.confirm)){e.preventDefault();return;}const button=e.submitter;if(button){button.disabled=true;button.dataset.label=button.textContent;button.textContent='Saving…';}});
}
window.addEventListener('pageshow',()=>document.querySelectorAll('button[data-label]').forEach(b=>{b.disabled=false;b.textContent=b.dataset.label;delete b.dataset.label;}));
document.querySelectorAll('[data-print]').forEach(b=>b.addEventListener('click',()=>window.print()));

/* ---------- H · MSF Times ---------- */
/* Every edition is the HTML the backend renders (tools/artifact-msf-times/build.py), loaded by
   month and shown as it is in an iframe: nothing of the front page is computed here. This tab is
   the only UI of MSF Times (the Astro app has no page for it), in plain JS. */
function initTimes(root){
  /* The PDFs of every day (tools/paper-pdfs/generate.mjs, uploaded by tools/paper-pdfs/upload.py):
     <PDF_BASE>sepia|blanco/msf-times-MM-DD.pdf. */
  const PDF_BASE='https://persualia-marketing-assets.s3.eu-west-1.amazonaws.com/msf/msf-times-pdf/';
  const pdfUrl=(k,paper)=>`${PDF_BASE}${paper==='white'?'blanco':'sepia'}/msf-times-${k}.pdf`;
  const YEAR=2026, LEAP='2024-02-29', BASE='msf-times/', MM=96/25.4, SHEET_W=297*MM, SHEET_H=420*MM;
  const madrid=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Madrid'}).format(new Date());
  /* Editions are keyed by day and month; the 29th of February is the one of 2024. */
  const key=d=>d.slice(5);
  const dateOf=k=>k==='02-29'?LEAP:`${YEAR}-${k}`;
  const utc=iso=>new Date(iso+'T00:00:00Z');
  const validKey=k=>/^\d{2}-\d{2}$/.test(k)&&utc('2024-'+k).toISOString().slice(5,10)===k; /* 2024: a leap year */
  const longDate=new Intl.DateTimeFormat('es-ES',{dateStyle:'long',timeZone:'UTC'});
  const monthName=new Intl.DateTimeFormat('es-ES',{month:'long',year:'numeric',timeZone:'UTC'});
  const icon=d=>`<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const I={
    left:icon('<path d="m15 18-6-6 6-6"/>'), right:icon('<path d="m9 18 6-6-6-6"/>'),
    cal:icon('<path d="M8 2v4M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18M8 14h.01M12 14h.01M16 14h.01M8 18h.01M12 18h.01M16 18h.01"/>'),
    open:icon('<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>'),
    download:icon('<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4M12 18v-6M9 15l3 3 3-3"/>'),
    print:icon('<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M6 9V3a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v6"/><rect x="6" y="14" width="12" height="8" rx="1"/>'),
    alert:icon('<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>'),
  };
  /* The edition lives in ?date= and ?paper=; the hash stays the tab's. */
  const query=new URLSearchParams(location.search), asked=key(query.get('date')||'');
  const st={key:validKey(asked)?asked:key(madrid()), paper:query.get('paper')==='white'?'white':'sepia', month:null};
  root.innerHTML=`<div class="mt-bar">
      <div class="mt-dates">
        <button type="button" class="mt-btn mt-icon" data-step="-1" aria-label="Día anterior">${I.left}</button>
        <div class="mt-pick">
          <button type="button" class="mt-btn mt-date" id="mt-pick" aria-haspopup="dialog" aria-expanded="false">${I.cal}<span class="mt-sr">Fecha de la edición: </span><span id="mt-label"></span></button>
          <div class="mt-cal" id="mt-cal" role="dialog" aria-label="Elegir fecha" hidden></div>
        </div>
        <button type="button" class="mt-btn mt-icon" data-step="1" aria-label="Día siguiente">${I.right}</button>
        <button type="button" class="mt-btn mt-ghost" data-step="0" id="mt-today">Hoy</button>
      </div>
      <div class="mt-seg" role="group" aria-label="Papel">
        <button type="button" class="mt-btn" data-paper="sepia">Papel sepia</button>
        <button type="button" class="mt-btn" data-paper="white" title="Sin fondo ni textura: ahorra tinta al imprimir">Papel blanco</button>
      </div>
    </div>
    <section class="mt-sum" id="mt-sum" aria-live="polite"></section>
    <div class="mt-actions" id="mt-actions">
      <a class="mt-btn mt-sm" id="mt-open" target="_blank" rel="noreferrer">${I.open}Abrir HTML</a>
      <a class="mt-btn mt-sm" id="mt-pdf" target="_blank" rel="noreferrer" download>${I.download}Descargar PDF</a>
      <!-- Desactivado: imprimir la portada desde el navegador; la descarga del PDF ya generado lo sustituye.
      <button type="button" class="mt-btn mt-sm" id="mt-print">${I.print}Imprimir / guardar PDF</button> -->
    </div>
    <div class="mt-preview" id="mt-preview">
      <iframe id="mt-frame"></iframe>
      <div class="mt-loading" id="mt-loading"><div class="mt-skel"></div><span class="mt-sr">Componiendo la portada…</span></div>
    </div>
    <details class="mt-stories" id="mt-stories" hidden><summary>Noticias de esta edición</summary><ol id="mt-list"></ol></details>`;
  const q=s=>root.querySelector(s);
  const label=q('#mt-label'), pick=q('#mt-pick'), cal=q('#mt-cal'), today=q('#mt-today'), sum=q('#mt-sum'),
        actions=q('#mt-actions'), open=q('#mt-open'), pdf=q('#mt-pdf'), /* printBtn=q('#mt-print'), (desactivado: imprimir) */ preview=q('#mt-preview'),
        frame=q('#mt-frame'), loading=q('#mt-loading'), stories=q('#mt-stories'), list=q('#mt-list');
  const months={};
  const month=k=>{ const f=`${BASE}editions/${k.slice(0,2)}.json`;
    return months[f]??=fetch(f).then(r=>{ if(!r.ok) throw new Error(f+' '+r.status); return r.json(); })
      .catch(e=>{ delete months[f]; throw e; }); };

  /* Preview: the sheets at their real size, scaled to the width; the box ends where the paper
     does. Until the document reports its height, the sheet count is the guess. */
  let docH=SHEET_H, isLoading=true;
  function fit(){ const s=Math.min(1,preview.clientWidth/SHEET_W), border=preview.offsetHeight-preview.clientHeight;
    frame.style.height=docH+'px'; frame.style.transform=`translateX(-50%) scale(${s})`; preview.style.height=docH*s+border+'px'; }
  function setLoading(on){ isLoading=on; loading.hidden=!on; preview.setAttribute('aria-busy',on); sum.setAttribute('aria-busy',on); /* printBtn.disabled=on; (desactivado: imprimir) */ }
  frame.addEventListener('load',()=>{ const doc=frame.contentDocument; if(!frame.srcdoc||!doc||!doc.documentElement) return;
    docH=doc.documentElement.scrollHeight||docH; fit(); setLoading(false); });
  new ResizeObserver(fit).observe(preview);

  /* The documents link their files relatively: a base makes them resolve in the frame and in the
     opened tab (a blob: URL has no path of its own). */
  const withBase=(html,extra='')=>html.replace(/<head>/i,`<head><base href="${document.baseURI}"${extra}>`);
  let blobUrl=null;
  function setDocument(html){
    if(blobUrl) URL.revokeObjectURL(blobUrl);
    blobUrl=URL.createObjectURL(new Blob([withBase(html)],{type:'text/html'}));
    open.href=blobUrl;
    /* In the frame every link of the paper opens msf.es in a new tab. */
    frame.srcdoc=withBase(html,' target="_blank"');
  }

  function summary(ed){
    if(!ed.total){ sum.textContent='msf.es no publicó ninguna noticia un día como este. La portada lo cuenta igualmente.'; return; }
    const [first,last,distinct]=ed.years;
    sum.innerHTML=`<strong>${ed.total} ${ed.total===1?'noticia':'noticias'}</strong> `
      +(first===last?`de ${first}`:`de ${distinct} años distintos, entre ${first} y ${last}`)
      +(ed.pages>1?` · ${ed.pages} páginas`:'');
  }
  function storyList(ed){
    list.replaceChildren(...ed.stories.map(([year,title,url,place])=>{
      const li=document.createElement('li'), y=document.createElement('span'), t=document.createElement('span'), a=document.createElement('a');
      y.textContent=year; a.href=url; a.target='_blank'; a.rel='noreferrer'; a.textContent=title; t.append(a);
      if(place){ const p=document.createElement('span'); p.className='mt-place'; p.textContent=' · '+place; t.append(p); }
      li.append(y,t); return li; }));
    stories.hidden=!ed.stories.length;
  }
  function fail(){
    sum.innerHTML=`<div class="mt-alert" role="alert">${I.alert}<b>No hay portada</b><p>No se ha podido cargar esta edición.</p><button type="button" class="mt-btn mt-sm" id="mt-retry">Reintentar</button></div>`;
    actions.hidden=preview.hidden=stories.hidden=true;
  }

  let shown=0;
  function draw(){
    const k=st.key, paper=st.paper, n=++shown, date=dateOf(k);
    label.textContent=longDate.format(utc(date));
    frame.title=`Portada de MSF Times del ${label.textContent}`;
    today.disabled=k===key(madrid());
    root.querySelectorAll('[data-paper]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.paper===paper));
    actions.hidden=preview.hidden=false;
    pdf.href=pdfUrl(k,paper);
    sum.innerHTML='<div class="mt-skel"></div>';
    setLoading(true); fit();
    month(k).then(m=>{ if(n!==shown) return; const ed=m[k]; if(!ed) throw new Error('no edition '+k);
      docH=ed.pages*SHEET_H; fit();
      summary(ed); storyList(ed);
      /* Both papers share the body: the document of a paper is its head plus the body. */
      setDocument(ed.head[paper]+ed.body);
    }).catch(()=>{ if(n===shown){ setLoading(false); fail(); } });
  }
  function remember(){ const u=new URL(location.href);
    u.searchParams.set('date',dateOf(st.key)); u.searchParams.set('paper',st.paper);
    history.replaceState(history.state,'',u); }
  function setKey(k){ if(!validKey(k)) return; st.key=k; remember(); draw(); }
  function step(d){ const x=utc('2024-'+st.key); x.setUTCDate(x.getUTCDate()+d); setKey(x.toISOString().slice(5,10)); }

  /* Calendar popover: the months of YEAR, Monday first. February also offers the 29th, whose
     edition is the one of 2024. */
  function drawCalendar(){
    const m=st.month, first=utc(`${YEAR}-${m}-01`), days=new Date(Date.UTC(YEAR,+m,0)).getUTCDate()+(m==='02'?1:0);
    const offset=(first.getUTCDay()+6)%7, todayKey=key(madrid());
    const weekdays=['lu','ma','mi','ju','vi','sá','do'].map(d=>`<abbr>${d}</abbr>`).join('');
    let cells='<span></span>'.repeat(offset);
    for(let d=1;d<=days;d++){ const k=`${m}-${String(d).padStart(2,'0')}`;
      cells+=`<button type="button" data-day="${k}" tabindex="${k===st.key?0:-1}" aria-selected="${k===st.key}"${k===todayKey?' class="mt-today"':''}${k==='02-29'?' class="mt-leap" title="Edición del 29 de febrero de 2024"':''} aria-label="${longDate.format(utc(dateOf(k)))}">${d}</button>`; }
    cal.innerHTML=`<header><button type="button" class="mt-btn" data-month="-1" aria-label="Mes anterior"${m==='01'?' disabled':''}>${I.left}</button>
      <span aria-live="polite">${monthName.format(first)}</span>
      <button type="button" class="mt-btn" data-month="1" aria-label="Mes siguiente"${m==='12'?' disabled':''}>${I.right}</button></header>
      <div role="grid" aria-label="${monthName.format(first)}">${weekdays}${cells}</div>`;
    if(!cal.querySelector('[tabindex="0"]')) cal.querySelector('[data-day]').tabIndex=0;
  }
  function toggleCalendar(show){
    cal.hidden=!show; pick.setAttribute('aria-expanded',show);
    if(show){ st.month=st.key.slice(0,2); drawCalendar(); cal.querySelector('[data-day][tabindex="0"]').focus(); }
  }
  cal.addEventListener('keydown',e=>{
    if(e.key==='Escape'){ toggleCalendar(false); pick.focus(); return; }
    const moves={ArrowLeft:-1,ArrowRight:1,ArrowUp:-7,ArrowDown:7}, b=e.target.closest('[data-day]');
    if(!b||!(e.key in moves)) return;
    const all=[...cal.querySelectorAll('[data-day]')], next=all[all.indexOf(b)+moves[e.key]];
    if(next){ e.preventDefault(); b.tabIndex=-1; next.tabIndex=0; next.focus(); }
  });
  document.addEventListener('pointerdown',e=>{ if(!cal.hidden&&!e.target.closest('.mt-pick')) toggleCalendar(false); });

  root.addEventListener('click',e=>{
    const b=e.target.closest('button'); if(!b) return;
    if(b===pick) toggleCalendar(cal.hidden);
    else if(b.dataset.day){ toggleCalendar(false); pick.focus(); setKey(b.dataset.day); }
    else if(b.dataset.month){ st.month=String(+st.month+ +b.dataset.month).padStart(2,'0'); drawCalendar(); }
    else if(b.dataset.step!=null){ const d=+b.dataset.step; d?step(d):setKey(key(madrid())); }
    else if(b.dataset.paper&&b.dataset.paper!==st.paper){ st.paper=b.dataset.paper; remember(); draw(); }
    /* Desactivado: imprimir la portada desde el navegador (sustituido por "Descargar PDF").
    else if(b===printBtn&&!isLoading) frame.contentWindow.print(); */
    else if(b.id==='mt-retry') draw();
  });
  draw();
}

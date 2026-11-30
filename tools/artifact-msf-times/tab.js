/* ---------- H · MSF Times ---------- */
/* Every edition is the HTML the backend renders (tools/artifact-msf-times/build.py), loaded by
   month and paper and shown as it is in an iframe: nothing of the front page is computed here. */
function initTimes(root){
  const YEAR=2026, LEAP='2024-02-29', BASE='msf-times/', SHEET_W=297*96/25.4;
  const madrid=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Madrid'}).format(new Date());
  /* Editions are keyed by day and month; the 29th of February is the one of 2024. */
  const key=d=>d.slice(5);
  const dateOf=k=>k==='02-29'?LEAP:`${YEAR}-${k}`;
  const st={key:key(madrid()),paper:'sepia',html:null};
  root.innerHTML=`<div class="bar mt-bar">
      <div class="mt-date"><input type="date" id="mt-date" aria-label="Fecha de la edición" aria-describedby="mt-year" min="${LEAP}" max="${YEAR}-12-31" required></div>
      <div class="mt-nav" role="group" aria-label="Cambiar de día"><button type="button" data-step="-1" aria-label="Día anterior">←</button><button type="button" data-step="0">Hoy</button><button type="button" data-step="1" aria-label="Día siguiente">→</button></div>
      <div class="seg" role="group" aria-label="Papel"><button type="button" data-paper="sepia" aria-pressed="true">Sepia</button><button type="button" data-paper="white" aria-pressed="false">Blanco</button></div>
      <span class="count" id="mt-n" aria-live="polite"></span>
    </div>
    <p class="mt-note" id="mt-year">Están generadas las 366 ediciones de ${YEAR}, una por día: cada una trae lo publicado ese día y mes hasta ${YEAR}. El 29 de febrero, que ${YEAR} no tiene, es la edición de 2024.</p>
    <div class="mt-stage" id="mt-stage"><p class="mt-msg" id="mt-msg">Cargando la edición…</p><div class="mt-host" id="mt-host" hidden><iframe id="mt-frame" title="Portada de MSF Times"></iframe></div></div>
    <div class="mt-out">
      <button type="button" class="btn" id="mt-copy" disabled>Copiar HTML</button>
      <output id="mt-status" aria-live="polite"></output>
      <p>El HTML copiado es el documento completo de esta edición, en A3, con fuentes y papel incluidos, listo para enviarlo a Gotenberg como <b>index.html</b>. Aquí las fotos no se cargan y su hueco muestra el mapa; en el PDF salen las de msf.es.</p>
    </div>
    <textarea class="mt-src" id="mt-src" readonly hidden aria-label="HTML de la edición"></textarea>`;
  const input=$('#mt-date'), host=$('#mt-host'), frame=$('#mt-frame'), stage=$('#mt-stage'), msg=$('#mt-msg'),
        status=$('#mt-status'), src=$('#mt-src'), copy=$('#mt-copy');
  const months={};
  const month=k=>{ const f=`${BASE}editions/${k.slice(0,2)}.json`;
    return months[f]??=fetch(f).then(r=>{ if(!r.ok) throw new Error(f+' '+r.status); return r.json(); })
      .catch(e=>{ delete months[f]; throw e; }); };
  function fit(){ const doc=frame.contentDocument; if(host.hidden||!doc||!doc.documentElement) return;
    const w=stage.clientWidth-28; if(w<=0) return; const s=Math.min(1,w/SHEET_W), h=doc.documentElement.scrollHeight;
    frame.style.height=h+'px'; frame.style.transform=`scale(${s})`; host.style.width=SHEET_W*s+'px'; host.style.height=h*s+'px'; }
  /* The desk around the sheets is the page's own background: in the tab the sheets sit on the
     stage, and every link opens msf.es in a new tab. */
  const forTab=html=>html.replace('</head>','<base target="_blank"><style>body{background:none!important;padding:0!important}.sheet{margin:0 auto 5mm!important;box-shadow:none!important}</style></head>');
  let shown=0;
  function draw(){
    const k=st.key, paper=st.paper, n=++shown;
    input.value=dateOf(k); copy.disabled=true; status.textContent=''; src.hidden=true;
    month(k).then(m=>{ if(n!==shown) return; const ed=m[k];
      /* Both papers share the body: the document of a paper is its head plus the body. */
      st.html=ed.head[paper]+ed.body;
      frame.srcdoc=forTab(st.html); msg.hidden=true; host.hidden=false; copy.disabled=false;
      const y=ed.years;
      $('#mt-n').textContent=ed.total?`${plural(ed.total)} · ${y[0]===y[1]?y[0]:y[0]+'–'+y[1]} · ${ed.pages===1?'1 página':ed.pages+' páginas'}`:'Ninguna noticia este día';
    }).catch(()=>{ if(n!==shown) return; host.hidden=true; msg.hidden=false;
      msg.innerHTML='<b>No se ha podido cargar esta edición.</b><br>Vuelve a elegir la fecha para intentarlo de nuevo.'; });
  }
  frame.addEventListener('load',()=>{ fit(); const doc=frame.contentDocument; if(doc&&doc.fonts) doc.fonts.ready.then(fit); });
  function setKey(k){ if(!/^\d{2}-\d{2}$/.test(k)) return; st.key=k; draw(); }
  function step(k){ const d=new Date(Date.UTC(2024,+st.key.slice(0,2)-1,+st.key.slice(3)+k)); /* 2024: a leap year */
    setKey(d.toISOString().slice(5,10)); }
  input.addEventListener('change',()=>{ if(input.value) setKey(key(input.value)); });
  /* Copies a self-contained document, as the backend serves it: the shared files go back inline
     (fonts and texture as data URIs), so it needs nothing but the photos of msf.es. */
  const asData=(f,type)=>fetch(BASE+'assets/'+f).then(r=>{ if(!r.ok) throw new Error(f); return r.blob(); })
    .then(b=>new Promise((ok,ko)=>{ const rd=new FileReader(); rd.onload=()=>ok(rd.result.replace(/^data:[^;,]*/,'data:'+type)); rd.onerror=ko; rd.readAsDataURL(b); }));
  const text=f=>fetch(BASE+'assets/'+f).then(r=>{ if(!r.ok) throw new Error(f); return r.text(); });
  const inlineUrls=(css,pattern,type)=>Promise.all([...new Set([...css.matchAll(pattern)].map(m=>m[1]))].map(f=>asData(f,type).then(u=>[f,u])))
    .then(urls=>urls.reduce((c,[f,u])=>c.split(f).join(u),css));
  let inline=null;
  const inlineAssets=()=>inline??=Promise.all([
    text('fonts.css').then(css=>inlineUrls(css,/url\((fonts\/[^)]+)\)/g,'font/woff2')),
    text('paper.css').then(css=>inlineUrls(css,/url\("(paper-grain\.png)"\)/g,'image/png')),
  ]).catch(e=>{ inline=null; throw e; });
  const selfContained=html=>inlineAssets().then(([fonts,css])=>html
    .replace(`<link rel="stylesheet" href="${BASE}assets/fonts.css">`,()=>`<style>${fonts}</style>`)
    .replace(`<link rel="stylesheet" href="${BASE}assets/paper.css">`,()=>`<style>\n${css}\n</style>`));
  root.addEventListener('click',e=>{
    const b=e.target.closest('button'); if(!b) return;
    if(b.dataset.step!=null){ const k=+b.dataset.step; k?step(k):setKey(key(madrid())); }
    else if(b.dataset.paper){ st.paper=b.dataset.paper; root.querySelectorAll('[data-paper]').forEach(x=>x.setAttribute('aria-pressed',x===b)); draw(); }
    else if(b===copy&&st.html){ status.textContent='Preparando…';
      selfContained(st.html).then(html=>{ const kb=Math.round(new Blob([html]).size/1024);
        const fallback=()=>{ src.value=html; src.hidden=false; src.focus(); src.select(); status.textContent=`No se pudo copiar solo: el HTML está seleccionado abajo, cópialo con Ctrl/Cmd+C · ${nf(kb)} KB`; };
        try{ navigator.clipboard.writeText(html).then(()=>{ status.textContent=`Copiado · ${nf(kb)} KB`; },fallback); }catch(err){ fallback(); }
      },()=>{ status.textContent='No se han podido cargar las fuentes para copiar; inténtalo de nuevo.'; }); }
  });
  new ResizeObserver(fit).observe(stage);
  draw();
}

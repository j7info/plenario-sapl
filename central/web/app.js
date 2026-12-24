'use strict';
const $=s=>document.querySelector(s);
const view=$('#view'),nav=$('nav'),dlg=$('dialog'),cmd=$('#command'),msg=$('#notice');
const e=x=>String(x??'').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const icons={
 home:'M3 10 12 3l9 7M5 9v12h5v-7h4v7h5V9',
 monitor:'M4 3h16a2 2 0 0 1 2 2v11H2V5a2 2 0 0 1 2-2Zm8 13v5m-4 0h8',
 layers:'M2 7 12 2l10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 users:'M15 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0Zm4-3a3.5 3.5 0 0 1 0 7m2 4a4 4 0 0 1 4 4v2',
 history:'M3 12a9 9 0 1 0 2-6l-2 3M3 3v6h6M12 7v5l3 2',
 user:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
 exit:'M10 4H4v16h6m-1-8h13m-5-5 5 5-5 5',
 refresh:'M3 10a9 9 0 0 1 15-5l3 3m0-6v6h-6m6 6a9 9 0 0 1-15 5l-3-3m0 6v-6h6',
 link:'M10 13a5 5 0 0 0 7 .5l4-4a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7-.5l-4 4a5 5 0 0 0 7 7l2-2',
 arrow:'M4 12h16m-6-6 6 6-6 6',
 power:'M12 2v10M6 5a9 9 0 1 0 12 0'
};
const icon=n=>n?'<svg aria-hidden="true" viewBox="0 0 24 24"><path d="'+icons[n]+'"/></svg>':'';
const btn=(label,action,style='',ic='',id='',off=false)=>'<button type="button" data-action="'+action+'" data-id="'+e(id)+'" class="'+style+'" '+(off?'disabled':'')+'>'+icon(ic)+e(label)+'</button>';
const tabs=['Visão geral','Terminais','Integração SAPL','Acessos','Histórico'],syms=['home','monitor','layers','users','history'];
const data=(a,b)=>'<div class="stat"><span>'+e(a)+'</span><span>'+e(b)+'</span></div>';
const heading=(ic,t)=>'<h2>'+icon(ic)+e(t)+'</h2>';
const date=t=>t?new Date(t*1000).toLocaleString('pt-BR',{timeZone:'America/Belem',dateStyle:'short',timeStyle:'medium'}).replace(',',''):'Ainda não recebido';
const input=(label,name,type='text',value='',auto='off',extra='')=>'<label>'+label+'<input required name="'+name+'" type="'+type+'" value="'+e(value)+'" autocomplete="'+auto+'" '+extra+'></label>';
const submit=t=>'<button class="primary" type="submit">'+e(t)+'</button>';
const jobText={restart:'Reabrir aplicativo',poweroff:'Desligar',update:'Atualizar aplicativo',revoke:'Revogar',rename:'Renomear',toggle:'Alterar acesso'};
let state=null,tab=0,working=false,timer;
function notice(text='',bad=false){
 msg.hidden=!text;msg.className=bad?'error':'';msg.textContent=text;
 clearTimeout(timer);if(text&&!bad)timer=setTimeout(()=>notice(),7500);
}
async function api(path,body){
 const r=await fetch('/'+path,{method:body?'POST':'GET',headers:{'Content-Type':'application/json','X-Plenario':'central'},body:body?JSON.stringify(body):null,cache:'no-store'});
 const d=await r.json();
 if(!r.ok){const err=new Error(d.erro);err.status=r.status;throw err}
 return d;
}
async function login(){
 state=null;nav.hidden=true;$('#account').innerHTML='';dlg.close();view.innerHTML='';
 const {setup}=await api('inicio');
 view.innerHTML='<form id="login" class="panel login"><h1>'+(setup?'Ativar a Central':'Entrar na Central')+'</h1><p>'+(setup?'Use o código gerado no servidor da Central.':'Use sua conta de administração ou consulta.')+'</p>'+
 input('Usuário','name','text',setup?'admin':'','username',setup?'readonly':'')+
 input(setup?'Código de primeiro acesso':'Senha','password','password','',setup?'one-time-code':'current-password')+
 (setup?newPassword():'')+submit(setup?'Definir senha e entrar':'Entrar')+'</form>';
}
function newPassword(){return input('Nova senha · mínimo de 14 caracteres','nova','password','','new-password','minlength="14" maxlength="128"')+input('Confirmar nova senha','confirm','password','','new-password')}
function eventList(n){
 return '<section class="panel">'+heading('history',n===2?'Atividade recente':'Registro de atividades')+
 state.events.slice(0,n).map(v=>'<div class="event"><time>'+date(v.ts)+'</time>'+icon(v.text.includes('SAPL')?'layers':v.text.includes('cesso')?'users':'monitor')+'<span>'+e(v.text)+'</span>'+(n===2?'':'<small>'+e(v.actor)+'</small>')+'</div>').join('')+'</section>';
}
function device(d,detail){
 const livre=d.online&&d.state==='livre',job=d.job;
 const name=d.online?(d.person||({livre:'Livre',ocupado:'Em uso',manutencao:'Em manutenção',autenticado:'Identificado'}[d.state]||'')):'Ocupação desconhecida';
 const status=d.online?'Online':'Sem comunicação';
 const block=!livre||!!(job&&['pendente','enviado'].includes(job.state));
 const row='<div class="person">'+icon('monitor')+'<div><h3>'+e(d.seat)+'</h3><p>'+e(name)+'</p></div><span class="signal '+(d.online?'':'idle')+'">'+status+'</span></div>';
 if(!detail)return row;
 return '<article class="panel">'+row+data('IP do último contato',d.ip||'Aguardando')+data('Último contato',date(d.seen))+data('Versão em uso',d.version||'Aguardando')+
 data('Versões preparadas',d.available.join(', ')||'Nenhuma outra versão')+
 (d.synced!==d.seat?data('Configuração','Aguardando confirmação do terminal'):'')+
 (job?data(jobText[job.action]+' '+job.version,job.state+' · '+date(job.issued)):'')+
 (isAdmin()?'<div class="tools">'+btn('Renomear','rename','','',d.id,block)+btn('Reabrir aplicativo','restart','','refresh',d.id,block)+
 btn('Atualizar aplicativo','update','','layers',d.id,block||!d.available.length)+btn('Desligar','poweroff','danger','power',d.id,block)+btn('Revogar','revoke','danger','',d.id)+'</div>':'')+'</article>';
}
const isAdmin=()=>state.role==='admin';
const testButton=()=>isAdmin()?btn('Testar integração','test','primary','link'):'';
function overview(){
 const s=state.sapl,p=state.profile;
 return '<div class="panel identity"><div class="logo">'+(s.logo?'<img src="/brasao.png" alt="Brasão">':icon('home'))+'</div><div><h3>'+e(p.nome||s.nome||'Casa ainda não confirmada')+'</h3><p>'+e([s.sigla,[p.municipio||s.municipio,s.uf].filter(Boolean).join(', ')].filter(Boolean).join('  ·  '))+'</p></div><span class="tag">Treinamento</span></div>'+
 '<div class="cols"><section class="panel">'+heading('layers','Integração SAPL')+
 (s.ok?'<div class="read"><span class="signal">Leitura disponível</span></div>':'<p class="signal bad">Leitura não confirmada</p>')+
 data('Versão',s.version||'—')+data('Sessões disponíveis',s.sessions??'—')+
 '<div class="links">'+testButton()+'<small>'+date(s.time)+'</small></div></section>'+
 '<section class="panel">'+heading('monitor','Terminais')+(state.devices.slice(0,3).map(d=>device(d,false)).join('')||'<p>Nenhum terminal autorizado.</p>')+
 '<div class="links"><button type="button" class="link" data-action="tab1">Gerenciar terminais '+icon('arrow')+'</button></div></section></div>'+eventList(2);
}
function terminals(){
 const pend=isAdmin()&&(state.pending||[]).length?'<section class="panel">'+heading('monitor','Aguardando autorização')+
 '<p class="muted">Confira o código na tela do terminal antes de autorizar.</p>'+
 state.pending.map(d=>data(d.name,d.ip||'IP indisponível')).join('')+'</section>':'';
 return '<div class="stack">'+pend+(state.devices.map(d=>device(d,true)).join('')||'<div class="panel">Nenhum terminal autorizado.</div>')+
 '<p class="muted">Somente terminais livres aceitam manutenção. Após 35 segundos sem contato, o nome é ocultado. Um comando aceito confirma o recebimento, sem comprovar o desligamento físico.</p></div>';
}
function presenca(){
 if(!state.integrado)return '';
 const p=state.presenca;
 return '<section class="panel">'+heading('users','Presença pelo login')+
 (p?data('Sessão #'+p.sessao,p.titulo)+data('Lista selecionada','Sessão plenária'):'<p>Nenhuma chamada de presença selecionada.</p>')+
 '<p class="muted">Cada novo login individual registra presença na sessão selecionada, se ela estiver aberta hoje. A saída preserva o registro.</p>'+
 (p&&p.pdf?'<p><a href="'+e(p.pdf)+'" target="_blank" rel="noopener noreferrer">Abrir resumo com a lista de presença no SAPL (PDF)</a></p>':'')+
 (isAdmin()?'<div class="tools">'+btn(p?'Alterar chamada':'Abrir chamada','presenca','primary')+(p?btn('Encerrar chamada','fecharLista','outline'):'')+'</div>':'')+'</section>';
}
function sapl(){
 const s=state.sapl;
 return presenca()+'<div class="cols"><div class="panel">'+heading('layers','Diagnóstico de leitura')+
 data('SAPL de treinamento',s.url||'—')+data('Última verificação',date(s.time))+data('Versão',s.version||'—')+
 data('Sessões',s.sessions??'—')+data('Logotipo',s.logo?'Recebido':'Indisponível')+
 data('Consulta privada',s.private?'Exigiu login':'Não confirmada')+
 '<p>'+(s.error?e(s.error):'O teste não envia votos. O canal HTTP do laboratório é exclusivo para dados fictícios.')+'</p>'+testButton()+'</div>'+
 '<form class="panel" id="profile">'+heading('home','Identificação da Câmara')+data('Nome',s.nome)+data('Sigla',s.sigla)+data('Código',s.codigo||'Não informado')+data('Município no SAPL',s.municipio)+
 (isAdmin()&&s.ok?input('Município exibido na Central','municipio','text',state.profile.municipio||s.municipio)+'<p class="muted">Este ajuste não altera o cadastro do SAPL.</p>'+submit('Confirmar identificação'):data('Município local',state.profile.municipio))+'</form></div>';
}
function members(){
 if(!isAdmin())return '';
 const count=state.members.filter(m=>m.enabled).length;
 return '<section class="panel roster">'+heading('users','Parlamentares do SAPL')+
 '<div class="flex"><p>'+state.members.length+' ativos · '+count+' com PIN<br><small>Última sincronização · '+date(state.roster)+'</small></p>'+
 btn('Sincronizar com o SAPL','sync','outline','refresh')+'</div>'+
 '<p class="muted">Ao entrar em outro terminal, o parlamentar sai do anterior. Alterar ou desativar o PIN encerra a sessão atual.</p>'+
 state.members.map(m=>'<div class="stat"><div><strong>'+e(m.name)+'</strong><br><small>SAPL #'+m.id+(state.integrado?' · Votação sujeita à liberação do SAPL':m.native?' · Ensaio de votação':' · Leitura da pauta')+'</small></div>'+
 '<div class="flex"><small>'+(m.enabled?'PIN ativo':'Sem PIN')+'</small>'+
 btn(m.enabled?'Alterar PIN':'Definir PIN','pin','outline','',m.id)+(m.enabled?btn('Desativar','disablepin','danger','',m.id):'')+
 (state.integrado&&m.enabled&&!m.native?btn(m.card?'Revogar cartão':'Vincular cartão',m.card?'removeCard':'card','outline','',m.id):'')+'</div></div>').join('')+'</section>';
}
function credentials(){
 if(!isAdmin()||!state.members.some(m=>m.native))return '';
 return '<section class="panel">'+heading('user','Outros métodos de ensaio')+
 '<p>Perfil fictício de treinamento · use dados exclusivos de treinamento.</p>'+
 ['senha','cartao'].map(m=>'<div class="stat"><span>'+({pin:'PIN de 6 dígitos',senha:'Senha de ensaio',cartao:'Simulação de cartão'})[m]+' · '+(state.methods[m]?'ativo':'inativo')+'</span>'+
 '<div class="flex">'+(m==='cartao'?'':btn('Definir','credential','','',m))+
 (state.methods[m]||m==='cartao'?btn(state.methods[m]?'Desativar':'Ativar','method','','',m):'')+'</div></div>').join('')+
 '<p class="muted">'+(state.integrado?'Senha e cartão permitem leitura. Para votar use o PIN.':'Os métodos alternativos liberam o login da conta de treinamento.')+' Nunca use a senha do SAPL oficial.</p></section>';
}
function access(){
 return members()+credentials()+'<div class="cols"><form id="senha" class="panel">'+heading('user','Minha conta')+data('Usuário',state.user)+
 input('Senha atual','atual','password','','current-password')+newPassword()+'<div class="tools">'+submit('Alterar senha')+'</div></form>'+
 (isAdmin()?'<div class="panel">'+heading('users','Contas da Central')+state.admins.map(a=>'<div class="stat"><span>'+e(a.name)+' · '+(a.role==='admin'?'Administrador':'Consulta')+'</span>'+(a.name===state.user?'Minha conta':btn(a.active?'Desativar':'Ativar','toggle','','',a.name))+'</div>').join('')+
 '<div class="tools">'+btn('Criar conta','create','outline','user')+'</div></div>':'')+'</div>';
}
function render(){
 nav.hidden=false;
 $('#account').innerHTML=icon('user')+e(state.user)+btn('Sair','logout','','exit');
 nav.innerHTML=tabs.map((t,i)=>'<button data-action="tab'+i+'" '+(i===tab?'aria-current="page"':'')+'>'+icon(syms[i])+t+'</button>').join('');
 view.innerHTML='<div class="title"><h1>'+tabs[tab]+'</h1>'+(tab===1&&isAdmin()?btn('Autorizar terminal','approve','primary','monitor'):btn('Atualizar','refresh','outline','refresh'))+'</div>'+[overview,terminals,sapl,access,()=>eventList(100)][tab]();
}
async function refresh(){
 try{state=await api('estado');render()}
 catch(err){
  if(err.status===401){await login();return}
  if(state){state.devices.forEach(d=>{d.person='';d.online=false});render()}
  throw new Error('Conexão com a Central interrompida. Confira o túnel local.')
 }
}
function modal(a,id,sessoes=[]){
 let content='',t=jobText[a],danger=['poweroff','revoke','toggle'].includes(a);
 const d=state.devices.find(v=>v.id===id);
 if(a==='pin'||a==='disablepin'){
  const person=state.members.find(m=>String(m.id)===id);
  t=a==='pin'?(person.enabled?'Alterar PIN':'Definir PIN'):'Desativar PIN';
  content='<p>'+e(person.name)+' · SAPL #'+person.id+'</p>';
  if(a==='pin'){
   const opts='inputmode="numeric" pattern="[0-9]{6}" maxlength="6"';
   content+='<p class="muted">Escolha seis dígitos. Evite sequências simples e use pelo menos três números diferentes.</p>'+
    input('Novo PIN','nova','password','','new-password',opts)+input('Confirme o PIN','confirm','password','','new-password',opts);
  }else content+='<p>O cartão vinculado também será revogado. O parlamentar perderá o acesso por PIN e a sessão atual será encerrada.</p>';
 }else if(a==='card'||a==='removeCard'){
  const person=state.members.find(m=>String(m.id)===id);
  t=a==='card'?'Vincular cartão':'Revogar cartão';
  content='<p>'+e(person.name)+' · SAPL #'+person.id+'</p><p>A operação encerra a sessão do titular.</p>';
  if(a==='card'){
   const opts='pattern="[A-Za-z0-9]{8,64}" maxlength="64"';
   content+='<p>Use um cartão exclusivo de treinamento no leitor USB. Faça duas leituras.</p>'+
    input('Primeira leitura','nova','password','','new-password',opts)+input('Segunda leitura','confirm','password','','new-password',opts);
  }
 }else if(a==='credential'){
  const pin=id==='pin';t=pin?'Definir PIN de ensaio':'Definir senha de ensaio';
  const opts=pin?'inputmode="numeric" pattern="[0-9]{6}" maxlength="6"':'minlength="12" maxlength="96"';
  content='<p>Perfil fictício de treinamento</p>'+input(pin?'PIN de seis números':'Senha de pelo menos 12 caracteres','nova','password','','new-password',opts)+input('Confirme o valor','confirm','password','','new-password',opts);
 }else if(a==='method'){
  t=state.methods[id]?'Desativar método':'Habilitar cartão simulado';
  content='<p>O ajuste afeta o próximo login de ensaio. '+(id==='cartao'&&!state.methods[id]?'Qualquer pessoa com acesso ao console poderá simular o cartão.':'')+'</p>';
 }else if(a==='presenca'){
  t='Registrar presença no SAPL';
  content='<label>Sessão iniciada hoje<select required name="sessao"><option value="">Selecione a sessão</option>'+
   sessoes.map(s=>'<option value="'+e(s.id)+'">#'+e(s.id)+' · '+e(s.titulo)+'</option>').join('')+'</select></label>'+
   '<p>O login registra apenas a presença na sessão. A Mesa confere a Ordem do Dia no SAPL. Quem já entrou deve sair e entrar novamente.</p>';
 }else if(a==='fecharLista'){
  t='Encerrar chamada de presença';
  content='<p>Os próximos acessos não registrarão presença. A sessão e os registros no SAPL serão preservados.</p>';
 }else if(a==='approve'){
  t='Autorizar terminal';
  content=input('Código exibido no terminal','code')+input('Terminal','seat','text',state.next,'off','maxlength="13"')
 }else if(a==='create'){
  t='Criar conta';
  content=input('Usuário','name')+'<label>Perfil<select name="role"><option value="leitura">Consulta</option><option value="admin">Administrador</option></select></label>'+newPassword();
 }else if(a==='toggle')content='<p>Alterar o acesso de '+e(id)+' e encerrar suas sessões?</p>';
 else{
  content='<p>'+e(d.seat)+'</p>';
  if(a==='rename')content+=input('Nova identificação','seat','text',d.seat);
  if(a==='poweroff')content+='<p>Para religar o terminal, será necessário usar o console da máquina virtual ou o botão físico.</p>';
  if(a==='revoke')content+='<p>O acesso pessoal será bloqueado na próxima comunicação. Um novo pareamento exige provisionar outra credencial.</p>';
  if(a==='update')content+='<label>Versão preparada pela TI<select name="version">'+d.available.map(v=>'<option>'+e(v)+'</option>').join('')+'</select></label>';
 }
 cmd.dataset.action=a;cmd.dataset.id=id||'';
 cmd.innerHTML='<h2 id="dlg">'+t+'</h2>'+content+'<div class="error" role="alert" hidden></div><div class="actions">'+btn('Cancelar','cancel')+'<button type="submit" class="'+(danger?'danger':'primary')+'">Confirmar</button></div>';
 dlg.showModal();
 if(a==='card'){
  const first=cmd.elements.nova;
  first.focus();
  first.onkeydown=ev=>{if(ev.key==='Enter'){ev.preventDefault();cmd.elements.confirm.focus()}};
  cmd.elements.confirm.onkeydown=ev=>{if(ev.key==='Enter'){ev.preventDefault();cmd.querySelector('[type=submit]').focus()}};
 }

}
async function run(fn){
 if(working)return;
 working=true;
 try{await fn()}catch(err){
  if(err.status===401)await login();
  if(dlg.open){const el=cmd.querySelector('.error');el.hidden=false;el.textContent=err.message}
  else notice(err.message,true)
 }finally{working=false}
}
document.addEventListener('click',ev=>{
 const b=ev.target.closest('button[data-action]');if(!b)return;
 const a=b.dataset.action;
 run(async()=>{
  notice();
  if(a==='cancel'){dlg.close();cmd.replaceChildren()}
  else if(a==='logout'){await api('logout',{});tab=0;await login()}
  else if(a.startsWith('tab')){tab=Number(a.slice(3));await refresh()}
  else if(a==='refresh'){await refresh();notice('Painel atualizado.')}
  else if(a==='presenca'){
   const {sessoes}=await api('presenca');
   if(!sessoes.length)throw new Error('Nenhuma sessão iniciada e aberta hoje no SAPL.');
   modal(a,'',sessoes)
  }
  else if(a==='sync'){
   b.disabled=true;notice('Consultando os parlamentares ativos…');
   try{await api('admin',{action:'sync'});await refresh();notice('Sincronização concluída. '+state.members.length+' parlamentares ativos.')}
   finally{b.disabled=false}
  }
  else if(a==='test'){
   b.disabled=true;notice('Consultando o SAPL…');
   try{await api('admin',{action:'test'});await refresh();notice(state.sapl.error||'Consulta concluída. Nenhum voto enviado.',!!state.sapl.error)}
   finally{b.disabled=false}
  }else modal(a,b.dataset.id)
 })
});
document.addEventListener('submit',ev=>{
 ev.preventDefault();
 const f=ev.target,d=Object.fromEntries(new FormData(f));
 run(async()=>{
  if('nova'in d&&d.nova!==d.confirm)throw new Error(f.dataset.action==='card'?'As leituras não coincidem.':f.dataset.action==='pin'?'Os PINs não coincidem.':'As senhas não coincidem.');
  if(f.id==='login'){await api('login',{name:d.name,password:d.password,new:d.nova||''});notice();await refresh();return}
  const action=f.dataset.action||f.id;
  if(action==='pin'||action==='disablepin'){
   await api('admin',{action:'pin',pid:Number(f.dataset.id),value:d.nova||''});
   dlg.close();cmd.replaceChildren();await refresh();notice(action==='pin'?'PIN cadastrado.':'PIN desativado.');return
  }
  if(action==='card'||action==='removeCard'){
   await api('admin',{action:'card',pid:Number(f.dataset.id),value:d.nova||''});
   dlg.close();cmd.replaceChildren();await refresh();notice(action==='card'?'Cartão vinculado.':'Cartão revogado.');return
  }
  if(action==='presenca'||action==='fecharLista'){
   await api('admin',{action:'presenca',sessao:action==='presenca'?Number(d.sessao):0,fase:d.fase||'sessao'});
   dlg.close();await refresh();notice(action==='presenca'?'Chamada configurada para os próximos acessos.':'Chamada encerrada.');return
  }
  if(action==='create')d.password=d.nova;
  if(action==='credential'||action==='method'){
   await api('admin',{action:'credential',method:f.dataset.id,value:d.nova||'',enabled:action==='method'&&!state.methods[f.dataset.id]});
   dlg.close();await refresh();notice('Método de acesso atualizado.');return;
  }
  if(action==='toggle')d.name=f.dataset.id;
  if(action==='profile')d.nome=state.sapl.nome;
  await api('admin',{action,...d,id:f.dataset.id});
  dlg.close();await refresh();notice(action==='senha'?'Senha alterada. Entre novamente.':'Solicitação registrada.')
 })
});
run(refresh);
setInterval(()=>{if(state&&!working&&!dlg.open&&[0,1,4].includes(tab)&&!document.hidden)run(refresh)},5000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&state&&!dlg.open&&[0,1,4].includes(tab))run(refresh)});

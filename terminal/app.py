"""Interface GTK do quiosque de laboratório."""
import math
from pathlib import Path
import subprocess
from threading import Thread
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk as G, GLib, Gdk, GdkPixbuf, Pango
from sapl import SAPL, VOTOS, Falha, original, NOME, resumo, CONFIG, ENSAIO, LOGIN

ROOT=Path(__file__).resolve().parent
SID,OID,MID=map(int,(CONFIG/'alvo').read_text().split())

def style(w,name):
    if name:
        w.get_style_context().add_class(name)
    return w

def box(vertical=False,space=14,css=''):
    return style(G.Box(orientation=G.Orientation.VERTICAL if vertical else G.Orientation.HORIZONTAL,spacing=space),css)

def add(b,w,grow=False):
    b.pack_start(w,grow,True,0)
    return w

def label(text,css='',wrap=False):
    w=G.Label(label=text,xalign=0)
    if wrap:
        w.set_line_wrap(True)
        w.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        w.set_max_width_chars(55)
    else:
        w.set_ellipsize(Pango.EllipsizeMode.END)
    return style(w,css)

def btn(text,fn,css=''):
    w=G.Button(label=text)
    w.connect('clicked',lambda *_:fn())
    return style(w,css)

def scroll(child):
    sw=G.ScrolledWindow()
    sw.set_policy(G.PolicyType.NEVER,G.PolicyType.AUTOMATIC)
    sw.add(child)
    return sw

def power_icon(w,c):
    c.translate(13,w.get_allocated_height()/2)
    c.set_source_rgb(.06,.18,.32)
    c.set_line_width(2.7)
    c.set_line_cap(1)
    c.arc(0,1,9,-.9,math.pi+.9)
    c.move_to(0,-10)
    c.line_to(0,0)
    c.stroke()

def badge(w,c):
    c.translate(w.get_allocated_width()/2,w.get_allocated_height()/2)
    c.set_source_rgb(.88,.93,1)
    c.arc(0,0,131,0,2*math.pi)
    c.fill()
    c.rotate(-.18)
    c.set_source_rgb(.054,.17,.30)
    c.set_line_width(24)
    c.set_line_join(1)
    c.rectangle(-86,-40,128,79)
    c.stroke_preserve()
    c.fill()
    c.set_source_rgb(.97,.80,.42)
    c.rectangle(-73,-18,30,26)
    c.fill()
    c.set_source_rgb(1,1,1)
    c.set_line_width(5)
    c.set_line_cap(1)
    c.move_to(-72,22)
    c.line_to(-16,22)
    c.stroke()
    for r in (12,23,34,45):
        c.set_source_rgb(*((1,1,1) if r<30 else (.054,.17,.30)))
        c.arc(17 if r<30 else 46,0,r,-.72,.72)
        c.stroke()

class App:
    def __init__(self):
        self.w=G.Window(title='Terminal de votação')
        self.w.set_decorated(False)
        self.w.connect('delete-event',lambda *_: True)
        self.frente=None
        self.pid_publico=None
        self.perfil_telas=(CONFIG/'telas')
        geo=Gdk.Display.get_default().get_monitor(0).get_geometry()
        if self.perfil_telas.is_file():
            from frontal import Frontal, saidas
            from perfil_sapl import PerfilSessao
            self.perfil_publico=PerfilSessao()
            self.perfil=self.perfil_telas.read_text().strip()
            self.dimensoes=saidas(self.perfil)
            if not self.dimensoes:
                raise RuntimeError('Saídas não confirmadas. Acesso privado bloqueado.')
            self.frente=Frontal(self.dimensoes,CONFIG/'brasao.png')
            Gdk.Screen.get_default().connect('monitors-changed',self.conferir_telas)
        if self.frente:
            self.w.set_default_size(*self.dimensoes[:2])
        else:
            self.w.set_default_size(geo.width,geo.height)
        self.w.move(0,0)
        if not self.frente:
            self.w.fullscreen()
        css=G.CssProvider()
        css.load_from_path(str(ROOT/'terminal.css'))
        G.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,600)
        self.busy=False
        self.client=SAPL(SID,OID,MID)
        self.page=''
        self.polling=False
        self.pending=None
        self.seat='Terminal 01'
        self.house='Casa Legislativa'
        self.link=None
        if (CONFIG/'central.crt').exists():
            from central_link import Vinculo
            self.link=Vinculo(self,NOME)
        self.home()
        from launcher import avisar_primeiro_quadro
        avisar_primeiro_quadro(self.w)
        GLib.timeout_add_seconds(6,self.poll)

    def conferir_telas(self,*_):
        from frontal import saidas
        if saidas(self.perfil)!=self.dimensoes:
            self.w.hide()
            self.frente.atualizar(self.house,self.seat,None)
            self.w.get_display().sync()
            G.main_quit()

    def publicar(self,pid=None):
        if self.frente:
            from frontal import identidade
            self.pid_publico=pid
            autorizada=bool(self.link and self.link.valid() and self.client.logado
                            and self.client.ticket and not self.interrompido)
            from sapl import URL
            if not autorizada or type(pid) is not int or pid <= 0:
                self.perfil_publico.limpar()
                pessoa=None
            elif URL:
                # Só a confirmação da Central reapresenta o resultado assíncrono.
                pessoa=self.perfil_publico.obter(
                    id(self.client),pid,self.client.nome,URL,
                    lambda fn:Thread(target=fn,daemon=True).start())
            else:
                pessoa=identidade(CONFIG/'frontal',pid,self.client.nome,True)
            self.frente.atualizar(self.house,self.seat,pessoa)

    def work(self,fn,done,fail=None,wait=''):
        if self.busy:
            return
        if self.polling:
            if not self.pending:
                self.pending=lambda:self.work(fn,done,fail,wait)
            return
        estava_logado=self.client.logado
        self.busy=True
        if wait:
            self.message.set_text(wait)
            self.main.set_sensitive(False)
        def finish(ok,result):
            self.busy=False
            if self.interrompido:
                self.finalizar_troca()
                return False
            self.main.set_sensitive(True)
            if estava_logado and not self.client.logado and not ok:
                self.home('Sessão expirada. Confira o voto com a Mesa.' if self.client.incerto
                          else 'Sessão expirada. Entre novamente.')
                return False
            if ok:
                if wait:
                    self.message.set_text('')
                done(result)
            elif fail:
                fail(result)
            else:
                self.message.set_text(result)
            return False
        def execute():
            try:
                result=fn()
            except Falha as e:
                GLib.idle_add(finish,False,str(e))
            except Exception:
                GLib.idle_add(finish,False,'Falha de comunicação com o SAPL. Tente novamente.')
            else:
                GLib.idle_add(finish,True,result)
        Thread(target=execute,daemon=True).start()

    def frame(self,page):
        self.page=page
        self.pending=None
        if self.w.get_child():
            self.w.remove(self.w.get_child())
        self.w.set_title('Plenário • '+page)
        root=box(True,0)
        self.w.add(root)
        top=add(root,box(False,15,'top'))
        add(top,label('LABORATÓRIO     /     SAPL de treinamento'),True)
        self.linklabel=add(top,label(self.link.text() if self.link else 'Terminal de votação'))
        head=add(root,box(False,18,'head'))
        if (CONFIG/'brasao.png').is_file():
            add(head,G.Image.new_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(str(CONFIG/'brasao.png'),62,62,True)))
        logo=add(head,label('SAPL','brand'))
        logo.set_markup('SAPL<span foreground="#d9a230">.</span>')
        add(head,G.Separator(orientation=G.Orientation.VERTICAL))
        name=add(head,box(True,3),True)
        self.house_label=add(name,label(self.house,'title'))
        add(name,label(self.client.nome if self.client.logado else 'Terminal de votação','dim'))
        if page=='Início':
            switch=add(head,btn('Desligar terminal',self.power))
            icon=G.DrawingArea()
            icon.set_size_request(30,26)
            icon.connect('draw',power_icon)
            switch.set_image(icon)
            switch.set_always_show_image(True)
        elif page!='Desligar':
            add(head,btn('Encerrar sessão' if self.client.logado else 'Voltar ao início',self.exit))
        self.main=add(root,box(True,18),True)
        self.main.set_margin_top(26)
        self.main.set_margin_start(40)
        self.main.set_margin_end(40)
        self.message=add(root,label('','warn'))
        self.message.set_margin_start(40)
        self.message.set_margin_top(9)
        self.message.set_margin_bottom(10)
        return self.main

    def show(self):
        self.w.show_all()

    def home(self,msg=''):
        self.interrompido=False
        self.publicar()
        self.w.set_sensitive(True)
        self.client=SAPL(SID,OID,MID)
        self.data=None
        self.items=[]
        self.sessions=[]
        self.m=self.questao=self.current=None
        b=self.frame('Início')
        hero=add(b,box(False,24,'hero'),True)
        link=add(hero,box(True,17),True)
        link.set_valign(G.Align.CENTER)
        add(link,label('IDENTIFICAÇÃO PARLAMENTAR','gold'))
        add(link,label('Acesse o terminal','headline'))
        add(link,label('Escolha uma forma de identificação para acessar\na sessão de treinamento.','sub'))
        actions=add(link,box())
        self.loginbutton=add(actions,btn('Entrar com PIN',self.escolher,'yellow'))
        self.otherbuttons=[
            add(actions,btn('Usar senha',lambda:self.credencial('senha'))),
            add(actions,btn('Simular cartão',self.login))]
        self.acessos=dict(zip(('pin','senha','cartao'),[self.loginbutton]+self.otherbuttons))
        art=add(hero,G.DrawingArea())
        art.set_size_request(320,282)
        art.connect('draw',badge)
        card=add(b,box(False,14,'card'))
        area=add(card,box(True,6),True)
        add(area,label('Acesso individual','title'))
        self.dica=add(area,label('Aguarde a conexão com a Central.','dim'))
        self.message.set_text(msg)
        self.show()
        self.metodos()

    def metodos(self):
        ativo=self.link and self.link.valid()
        self.loginbutton.set_label('PIN ou cartão' if ativo and any(m.get('card') for m in self.link.members) else 'Entrar com PIN')
        for metodo,w in self.acessos.items():
            permitido=bool(ativo and metodo in self.link.methods)
            w.set_sensitive(permitido)
            w.set_visible(permitido or metodo!='cartao')
        if ativo and not self.link.methods:
            self.dica.set_text('A TI precisa habilitar o acesso na Central, na seção Acessos.')
        elif ativo:
            self.dica.set_text('A pauta e os documentos ficam disponíveis após o login.')
        else:
            self.dica.set_text('Aguarde a conexão com a Central.')

    def power(self):
        if self.busy or self.client.logado:return
        b=self.frame('Desligar')
        a=add(b,box(True,22,'card'),True)
        a.set_valign(G.Align.CENTER)
        add(a,label('Desligar este terminal?','big'))
        add(a,label('Apenas este terminal será desligado. A sessão no SAPL continuará disponível.','dim'))
        row=add(a,box())
        add(row,btn('Cancelar',self.home))
        add(row,btn('Confirmar desligamento',self.off,'danger'))
        self.show()

    def preparar_desligamento(self):
        # No framebuffer compartilhado, a última imagem pode ficar visível
        # enquanto o sistema assume a saída de vídeo.
        if not Path('/run/plenario-video-iniciado').exists():
            return None
        tema=Path('/usr/share/plymouth/themes/plenario')
        w,h=self.w.get_size()
        escala=min(w/1350,h/790,1.35)
        fundo=GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB,False,8,w,h)
        fundo.fill(0x0b233dff)
        try:
            for nome,largura,altura,y in (
                ('marca',166,166,h/2-248*escala),
                ('desligar',1200,190,h/2-44*escala),
                ('rodape',1200,60,h-95*escala)):
                imagem=GdkPixbuf.Pixbuf.new_from_file(str(tema/(nome+'.png')))
                a,b=int(largura*escala),int(altura*escala)
                x=(w-a)//2
                imagem.composite(fundo,x,int(y),a,b,x,int(y),
                    a/imagem.get_width(),b/imagem.get_height(),GdkPixbuf.InterpType.BILINEAR,255)
        except GLib.Error:
            return None
        aviso=G.Window(type=G.WindowType.POPUP)
        aviso.move(0,0)
        aviso.add(G.Image.new_from_pixbuf(fundo))
        aviso.show_all()
        # Pinte antes do comando, pois o systemd pode encerrar o GTK imediatamente.
        tela=aviso.get_window()
        desenho=tela.begin_draw_frame(tela.get_visible_region())
        try:
            Gdk.cairo_set_source_pixbuf(desenho.get_cairo_context(),fundo,0,0)
            desenho.get_cairo_context().paint()
        finally:
            tela.end_draw_frame(desenho)
        aviso.get_display().sync()
        self.aviso_saida=aviso
        return aviso

    def off(self):
        if self.page!='Desligar' or self.client.logado or self.busy:return
        self.main.set_sensitive(False)
        self.message.set_text('Desligando o terminal…')
        aviso=self.preparar_desligamento()
        if subprocess.call(['/usr/bin/sudo','-n','/usr/bin/systemctl','poweroff']):
            if aviso is not None:
                aviso.destroy()
            self.message.set_text('Não foi possível desligar. Consulte o suporte.')
            self.main.set_sensitive(True)

    def exit(self):
        if self.busy:
            self.message.set_text('Aguarde a conclusão da consulta para sair.')
            return
        if self.polling:
            self.pending=self.exit
            return
        if not self.client.logado:
            self.home()
            return
        b=self.frame('Saída')
        a=add(b,box(True,22,'card'),True)
        a.set_valign(G.Align.CENTER)
        add(a,label('Encerrar sua sessão?','big'))
        add(a,label('Este terminal voltará à identificação parlamentar. Os votos registrados serão preservados.','dim'))
        row=add(a,box())
        add(row,btn('Continuar no terminal',self.agenda))
        add(row,btn('Confirmar saída',self.logout,'primary'))
        self.show()

    def interromper(self):
        if self.interrompido:
            return
        self.interrompido=True
        self.publicar()
        self.pending=None
        self.main.hide()
        self.w.set_sensitive(False)
        self.message.set_text('Encerrando a sessão deste terminal…')
        if not (self.busy or self.polling):
            self.finalizar_troca()

    def finalizar_troca(self):
        anterior=self.client
        Thread(target=anterior.sair,daemon=True).start()
        self.home('Sessão encerrada neste terminal. Para acessar, identifique-se novamente.')

    def logout(self):
        self.publicar()
        self.work(self.client.sair,lambda ok:self.home('' if ok else 'Sessão local limpa. Saída remota sem confirmação.'),wait='Encerrando a sessão…')

    def escolher(self):
        if not self.link or not self.link.valid() or self.busy:return
        b=self.frame('Parlamentares')
        add(b,label('Selecione seu nome','big'))
        grid=G.Grid(column_spacing=14,row_spacing=12,column_homogeneous=True)
        add(b,scroll(grid),True)
        for i,m in enumerate(self.link.members):
            w=btn(m['name']+'  ·  #'+str(m['id']),lambda m=m:self.credencial('pin',m),'row')
            w.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            grid.attach(w,i%2,i//2,1,1)
        self.show()

    def credencial(self,method,membro=None,escolha=None):
        if self.busy or not self.link or not self.link.valid():
            return
        pin=method=='pin'
        leitor=method=='leitor'
        b=self.frame('Identificação')
        a=add(b,box(True,9,'card'),True)
        a.set_halign(G.Align.CENTER)
        a.set_valign(G.Align.CENTER)
        a.set_size_request(550,-1)
        titulo='Aproxime o cartão' if leitor else ('Informe o PIN' if pin else 'Senha de ensaio')
        add(a,label('Confirme o voto com seu PIN' if escolha and pin else titulo,'big'))
        if escolha:
            add(a,label('Voto selecionado   ·   '+escolha,'meta'))
        add(a,label((membro['name'] if membro else NOME)+'   ·   '+self.seat,'dim'))
        entry=add(a,G.Entry())
        entry.set_visibility(False)
        entry.set_max_length(6 if pin else 96)
        entry.set_input_purpose(G.InputPurpose.PIN if pin else G.InputPurpose.PASSWORD)
        entry.set_size_request(-1,52)
        entry.set_placeholder_text('Aguardando o leitor' if leitor else ('6 dígitos' if pin else 'Use o teclado do terminal'))
        def confirmar(*_):
            if self.page!='Identificação' or self.busy:
                return
            value=entry.get_text()
            if not value or (pin and (not value.isascii() or not value.isdigit() or len(value)!=6)):
                self.message.set_text('Confira os dados de acesso.')
                return
            entry.set_text('')
            if escolha:
                self.send(escolha,method,value)
            else:
                self.login(method,value,membro)
        if pin:
            grid=add(a,G.Grid(column_spacing=10,row_spacing=6,column_homogeneous=True))
            def tecla(t):
                current=entry.get_text()
                entry.set_text('' if t=='Limpar' else current[:-1] if t=='Apagar' else (current+t)[:6])
            for i,k in enumerate(['1','2','3','4','5','6','7','8','9','Limpar','0','Apagar']):
                grid.attach(btn(k,lambda k=k:tecla(k)),i%3,i//3,1,1)
        entry.connect('activate',confirmar)
        acoes=add(a,box(False,10))
        if escolha:
            add(acoes,btn('Cancelar',self.agenda))
        if membro and membro.get('card'):
            add(acoes,btn('Usar PIN' if leitor else 'Usar cartão',
                          lambda:self.credencial('pin' if leitor else 'leitor',membro,escolha)))
        add(acoes,btn('Registrar voto' if escolha else 'Entrar',confirmar,'primary'),True)
        self.show()
        entry.grab_focus()
        def expirar():
            if self.page=='Identificação' and self.main==b and not self.busy:
                entry.set_text('')
                if escolha:
                    self.logout()
                else:
                    self.home()
            return False
        GLib.timeout_add_seconds(60,expirar)

    def login(self,method='cartao',value='',membro=None):
        if not self.link or not self.link.valid():
            self.message.set_text('Aguarde a autorização da Central.')
            return
        def autenticar():
            from central_link import consulta
            pid=membro['id'] if membro else ENSAIO
            res=consulta(dict(method=method,value=value,pid=pid,
                              boot=self.link.boot),'/identificar')
            if not res.get('ok'):
                raise Falha(res.get('msg','Acesso negado.'))
            self.client.vincular(res,consulta)
            self.titular=membro
            if res['native']:
                self.client.leitura=True
                self.client.logado=True
                return self.client.sessoes()
            if self.client.presenca:
                self.client.sid=self.client.presenca['sessao']
            elif self.client.integrado:
                try:
                    self.client.sid=(self.client.estado().get('alvo') or {}).get('sessao',SID)
                except (ValueError,OSError,Falha):
                    self.client.sid=SID
            return self.client.sessoes()
        def failed(msg):
            self.work(self.client.sair,lambda _:self.home(msg))
        def confirmado(rows):
            self.publicar(membro['id'] if membro else ENSAIO)
            self.select(rows,self.client.sid)
        self.work(autenticar,confirmado,failed,'Identificando o parlamentar no SAPL…')

    def select(self,rows,sid):
        if not self.client.logado:
            return self.home()
        self.sessions=rows
        if sid is None:
            sid=next((s['id'] for s in rows if s['id']!=SID and s['iniciada'] and not s['finalizada']),None)
        self.list_sessions()
        if sid:
            for s in rows:
                if s['id']==sid:
                    self.open_session(s)
                    break

    def list_sessions(self):
        if not self.client.logado:
            return self.home()
        b=self.frame('Sessões')
        add(b,label('Sessões plenárias','big'))
        if self.client.aviso_presenca():
            add(b,label(self.client.aviso_presenca(),'meta'))
        rows=box(True)
        add(b,scroll(rows),True)
        for s in self.sessions:
            add(rows,btn('/'.join(reversed(s['data_inicio'].split('-')))+'    ·    '+s['__str__'],lambda s=s:self.open_session(s),'row'))
        if not self.sessions:add(rows,label('Nenhuma sessão disponível.'))
        self.show()

    def open_session(self,s):
        if not self.client.logado:
            return self.home()
        def done(data):
            self.current=s
            self.items=data
            self.agenda()
        self.work(lambda:self.client.pauta(s['id']),done,wait='Carregando Expediente e Ordem do Dia…')

    def agenda(self):
        if not self.client.logado:
            return self.home()
        self.data=None
        self.client.alvo=None
        b=self.frame('Pauta')
        row=add(b,box())
        col=add(row,box(True,4),True)
        add(col,label('Pauta da sessão','big'))
        add(col,label(self.current['__str__'],'dim'))
        if self.client.aviso_presenca():
            add(col,label(self.client.aviso_presenca(),'meta'))
        add(row,btn('Outras sessões',self.list_sessions))
        add(row,btn('Atualizar',lambda:self.open_session(self.current)))
        self.votebar(b)
        items=box(True,10)
        add(b,scroll(items),True)
        fase=''
        for i in self.items:
            if fase!=i['fase']:
                fase=i['fase']
                add(items,label(fase,'meta'))
            w=add(items,btn('',lambda i=i:self.ler(i),'row'))
            w.remove(w.get_child())
            line=box(False,16)
            w.add(line)
            add(line,label(str(i['numero_ordem']).zfill(2),'meta'))
            add(line,label(resumo(i),'title'),True)
            add(line,label('Ler matéria   →','meta'))
        if not self.items:add(items,label('A Mesa ainda não incluiu matérias nesta sessão.'))
        self.show()
        self.poll()

    def votebar(self,b):
        if self.client.leitura:
            add(b,label('Pauta em modo de leitura. A votação exige uma sessão individual do SAPL.','bar'))
        elif self.client.logado:
            bar=add(b,box(False,12,'bar'))
            self.aviso=add(bar,label('Consultando a situação da votação…','meta'),True)
            self.votar_btn=add(bar,btn('Abrir votação',self.vote,'primary'))
            self.votar_btn.set_sensitive(False)

    def poll(self):
        if self.client.leitura or self.busy or self.polling or not self.client.logado or self.page not in ('Pauta','Matéria','Original','Votação'):
            return True
        old=self.aviso
        def check():
            e=self.client.estado()
            return e,self.client.disponivel(e)
        def render(r):
            if old!=self.aviso:return
            e,liberado=r
            if self.client.incerto:
                msg='Sem confirmação. Confira o voto com a Mesa.'
            elif (self.client.integrado or e.get('materia_id')==MID) and e.get('voto_parlamentar'):
                msg='Voto registrado no SAPL. Aguarde a Mesa.'
                self.message.set_text('')
            elif liberado:
                msg='Votação nominal aberta'
            elif self.client.integrado and self.client.alvo and self.client.alvo!=e.get('alvo'):
                msg='A chamada mudou. Volte à pauta antes de votar.'
            elif not self.client.integrado and e.get('materia_id') and e['materia_id']!=MID:
                msg='Chamada fora do ensaio. Voto desabilitado.'
            else:
                msg=e.get('error_message') or 'Aguardando a abertura da votação pela Mesa.'
            old.set_text(msg)
            self.votar_btn.set_sensitive(liberado)
        def fail(msg):
            old.set_text(msg)
            self.votar_btn.set_sensitive(False)
        self.polling=True
        def finish(ok,result):
            self.polling=False
            if self.interrompido:
                self.finalizar_troca()
                return False
            if not self.client.logado:
                self.home('Sessão expirada. Entre novamente.')
                return False
            if ok:
                render(result)
            else:
                fail(result)
            pending,self.pending=self.pending,None
            if pending:
                pending()
            return False
        def run():
            try:
                result=check()
            except Exception:
                GLib.idle_add(finish,False,'SAPL indisponível. Voto bloqueado até a reconexão.')
            else:
                GLib.idle_add(finish,True,result)
        Thread(target=run,daemon=True).start()
        return True

    def ler(self,i):
        if not self.client.logado:
            return self.home()
        def done(m):
            self.m=m
            self.read()
        self.work(lambda:self.client.materia(i['materia']),done,wait='Consultando a matéria…')

    def read(self):
        if not self.client.logado:
            return self.home()
        b=self.frame('Matéria')
        row=add(b,box())
        add(row,btn('←   Pauta',self.agenda))
        add(row,label('Leitura da matéria','big'),True)
        path=original(self.m.get('texto_original'))
        if path:
            add(row,btn('Abrir PDF',lambda:self.pdf(path),'primary'))
        self.votebar(b)
        area=box(True,20,'card')
        add(b,scroll(area),True)
        add(area,label(self.m['__str__'],'title',True))
        add(area,label('EMENTA','meta'))
        add(area,label(self.m.get('ementa') or 'Ementa indisponível.','read',True))
        if not path:
            add(area,label('Original em PDF indisponível nesta matéria.','dim'))
        self.show()
        self.poll()

    def pdf(self,path):
        if not self.client.logado:
            return self.home()
        def load():
            data=self.client.req(path,pdf=True)
            info=subprocess.run(['pdfinfo','-'],input=data,capture_output=True,timeout=10,check=True).stdout
            n=next(int(x.split()[1]) for x in info.splitlines() if x.startswith(b'Pages:'))
            return data,n
        def done(res):
            self.data,self.total=res
            self.pdf_page(1)
        self.work(load,done,wait='Abrindo o original do SAPL…')

    def pdf_page(self,n):
        if not self.client.logado:
            return self.home()
        def render():
            return subprocess.run(['pdftoppm','-f',str(n),'-l',str(n),'-scale-to','1540','-singlefile','-png','-'],
                input=self.data,capture_output=True,timeout=15,check=True).stdout
        def done(raw):
            pix=GdkPixbuf.PixbufLoader.new_with_type('png')
            pix.write(raw)
            pix.close()
            b=self.frame('Original')
            row=add(b,box())
            add(row,btn('←   Ementa',self.read))
            add(row,label(f'Página {n} de {self.total}','title'),True)
            add(row,btn('Anterior',lambda:self.pdf_page(n-1))).set_sensitive(n>1)
            add(row,btn('Próxima',lambda:self.pdf_page(n+1),'primary')).set_sensitive(n<self.total)
            self.votebar(b)
            img=pix.get_pixbuf()
            if img.get_width()>1140:
                img=img.scale_simple(1140,round(img.get_height()*1140/img.get_width()),GdkPixbuf.InterpType.BILINEAR)
            add(b,scroll(G.Image.new_from_pixbuf(img)),True)
            self.show()
            self.poll()
        self.work(render,done,wait='Carregando a página…')

    def vote(self):
        if not self.client.logado:
            return self.home()
        def check():
            return self.client.materia(self.client.preparar())
        def done(m):
            self.questao=m
            self.choices()
        self.work(check,done,wait='Verificando a chamada no SAPL…')

    def choices(self,choice=None):
        if not self.client.logado:
            return self.home()
        b=self.frame('Votação')
        row=add(b,box())
        add(row,btn('←   Pauta',self.agenda))
        add(row,label('Revise seu voto' if choice else 'Votação nominal','big'),True)
        panel=add(b,box(True,18,'card'),True)
        add(panel,label(self.questao['__str__'],'title',True))
        add(panel,label(self.questao['ementa'],'read',True),True)
        buttons=add(panel,box())
        if choice:
            add(buttons,label('Sua escolha     '+choice,'big'),True)
            add(buttons,btn('Alterar',self.choices))
            submit=add(buttons,btn('Identificar e confirmar',lambda:self.credencial('pin',self.titular,choice),'primary'))
        else:
            for opt,css in zip(VOTOS,['yes','danger','']):
                w=add(buttons,btn(opt,lambda opt=opt:self.choices(opt),css),True)
                w.set_size_request(-1,88)
            submit=buttons
        self.votar_btn=submit
        submit.set_sensitive(False)
        self.aviso=add(b,label('Conferindo a chamada…','meta'))
        self.show()
        self.poll()

    def send(self,choice,method,value):
        if not self.client.logado:
            return self.home()
        if self.link and not self.link.valid():
            self.message.set_text('Aguarde a autorização da Central.')
            return
        def result(msg):
            self.agenda()
            self.message.set_text(msg)
        self.work(lambda:self.client.votar(choice,method,value),lambda _:self.agenda(),result,'Registrando no SAPL…')

if __name__=='__main__':
    app=App()
    G.main()

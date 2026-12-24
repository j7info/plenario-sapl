"""Segunda saída do PDV. Só a identidade pública chega ao desenho."""
import json
import re
import subprocess


def conferir_saidas(perfil, consulta):
    campos = perfil.split()
    if len(campos) != 4:
        return None
    principal, modo, frente, hd = campos
    if principal == frente or not all(re.fullmatch(r'[0-9]{3,4}x[0-9]{3,4}', m) for m in (modo,hd)):
        return None
    w,h = map(int,modo.split('x'))
    a,b = map(int,hd.split('x'))
    linhas = [l.split() for l in consulta.splitlines() if ' connected ' in l]
    portas = {l[0]:l[2:] for l in linhas}
    if (len(linhas) == 2 and portas.get(principal,[])[:2] == ['primary',modo+'+0+0']
            and portas.get(frente,[])[:1] == [hd+'+'+str(w)+'+0']):
        return w,h,a,b
    return None


def identidade(pasta, pid, nome, confirmado):
    if not confirmado or type(pid) is not int or pid <= 0 or not nome:
        return None
    try:
        dados = json.loads((pasta/f'{pid}.json').read_text(encoding='utf-8'))
        if isinstance(dados,dict) and dados.get('nome') == nome:
            foto = pasta/f'{pid}.png'
            sigla = dados.get('partido')
            return (nome, sigla[:24] if isinstance(sigla,str) else '', foto if foto.is_file() else None)
    except (OSError, ValueError):
        pass
    return nome,'',None


def saidas(perfil):
    try:
        return conferir_saidas(perfil, subprocess.check_output(
            ['xrandr','--current'], timeout=2, text=True))
    except (OSError,subprocess.SubprocessError):
        return None


class Frontal:
    def __init__(self, dimensoes, brasao):
        import gi
        gi.require_version('PangoCairo','1.0')
        from gi.repository import Gtk, Gdk, PangoCairo, Pango, GdkPixbuf
        self.gdk,self.pc,self.pango,self.pb = Gdk,PangoCairo,Pango,GdkPixbuf
        self.marca = self.imagem(brasao)
        self.pessoa = self.retrato = None
        self.casa = self.terminal = ''
        w,_,a,b = dimensoes
        self.janela = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.janela.set_title('Identificação pública')
        self.janela.set_accept_focus(False)
        self.janela.set_decorated(False)
        self.janela.set_default_size(a,b)
        self.janela.move(w,0)
        area = Gtk.DrawingArea()
        area.connect('draw',self.desenhar)
        self.janela.add(area)
        self.janela.show_all()
        self.janela.get_window().set_cursor(Gdk.Cursor.new_for_display(
            self.janela.get_display(),Gdk.CursorType.BLANK_CURSOR))

    def imagem(self, path):
        from gi.repository import GLib
        if path:
            try:
                if isinstance(path,bytes):
                    formato = 'png' if path.startswith(b'\x89PNG') else 'jpeg'
                    loader = self.pb.PixbufLoader.new_with_type(formato)
                    def ajustar(leitor, largura, altura):
                        escala = min(720/max(largura,altura),1)
                        leitor.set_size(max(1,int(largura*escala)),max(1,int(altura*escala)))
                    loader.connect('size-prepared',ajustar)
                    loader.write(path)
                    loader.close()
                    return loader.get_pixbuf()
                return self.pb.Pixbuf.new_from_file_at_scale(str(path),720,720,True)
            except GLib.Error:
                pass
        return None

    def atualizar(self, casa, terminal, pessoa):
        if (casa,terminal,pessoa) == (self.casa,self.terminal,self.pessoa):
            return
        self.casa,self.terminal,self.pessoa = casa,terminal,pessoa
        self.retrato = self.imagem(pessoa[2]) if pessoa else None
        self.janela.queue_draw()

    def desenhar(self, area, c):
        import cairo
        w,h = area.get_allocated_width(), area.get_allocated_height()
        azul = (0.035,0.116,0.21)
        ouro = (0.98,0.78,0.36)
        claro = (0.76,0.86,0.96)
        branco = (1,1,1)
        c.set_source_rgb(*azul)
        c.paint()
        escala = min(w/1280,h/720)
        c.translate((w-1280*escala)/2,(h-720*escala)/2)
        c.scale(escala,escala)
        grad = cairo.LinearGradient(0,0,1280,720)
        grad.add_color_stop_rgb(0,*azul)
        grad.add_color_stop_rgb(1,0.06,0.24,0.41)
        c.set_source(grad)
        c.paint()

        def texto(valor, x, y, largura, tamanho, cor, centro=False, linhas=1):
            layout = self.pc.create_layout(c)
            layout.set_text(valor,-1)
            layout.set_width(largura*self.pango.SCALE)
            layout.set_wrap(self.pango.WrapMode.WORD_CHAR)
            layout.set_ellipsize(self.pango.EllipsizeMode.END)
            layout.set_height(-linhas)
            if centro:
                layout.set_alignment(self.pango.Alignment.CENTER)
            for px in range(tamanho,23,-2):
                fonte = self.pango.FontDescription('Lato Heavy')
                fonte.set_absolute_size(px*self.pango.SCALE)
                layout.set_font_description(fonte)
                if not layout.is_ellipsized():
                    break
            c.move_to(x,y-layout.get_pixel_size()[1]/2)
            c.set_source_rgb(*cor)
            self.pc.show_layout(c,layout)
            c.new_path()

        def figura(imagem,x,y,lado,circular=False):
            if not imagem:
                return
            c.save()
            if circular:
                c.arc(x,y,lado/2,0,6.284)
                c.clip()
            iw,ih = imagem.get_width(),imagem.get_height()
            fator = (max if circular else min)(lado/iw,lado/ih)
            c.translate(x-iw*fator/2,y-ih*fator/2)
            c.scale(fator,fator)
            self.gdk.cairo_set_source_pixbuf(c,imagem,0,0)
            c.paint()
            c.restore()

        c.set_source_rgb(*ouro)
        c.rectangle(0,0,1280,8)
        c.fill()
        if self.pessoa:
            nome,partido,_ = self.pessoa
            figura(self.marca,108,85,80)
            texto(self.casa,175,85,1030,35,branco)
            c.set_source_rgb(*ouro)
            c.arc(282,385,198,0,6.284)
            c.set_line_width(5)
            c.stroke()
            if self.retrato:
                figura(self.retrato,282,385,380,True)
            else:
                iniciais = ''.join(p[0] for p in nome.split()[:2])
                texto(iniciais,100,385,364,130,claro,True)
            texto('PARLAMENTAR',550,238,670,29,ouro)
            texto(nome,546,371,676,78,branco,linhas=2)
            texto(partido or 'Partido não informado',550,511,665,48,claro)
        else:
            figura(self.marca,640,216,258)
            casa = self.casa
            if casa.startswith('Câmara Municipal de '):
                casa = casa.replace('Câmara Municipal de ', 'Câmara Municipal de\n',1)
            texto(casa,75,454,1130,63,branco,True,2)
        c.set_source_rgba(1,1,1,0.24)
        c.rectangle(72,627,1136,2)
        c.fill()
        texto('PLENÁRIO',72,671,630,26,ouro)
        texto(self.terminal,954,671,256,30,claro,True)

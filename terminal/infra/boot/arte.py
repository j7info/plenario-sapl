#!/usr/bin/python3
"""Renderiza a identidade do boot na instalação. Não depende da rede no initramfs."""
from pathlib import Path
import sys
import cairo

def montar(destino,casa,credito):
    def tela(nome,largura,altura,cor=None):
        img=cairo.ImageSurface(cairo.FORMAT_ARGB32,largura,altura)
        ctx=cairo.Context(img)
        if cor:
            ctx.set_source_rgb(*cor)
            ctx.paint()
        def salvar():
            img.write_to_png(str(destino/(nome+'.png')))
        return ctx,salvar
    def linha(ctx,texto,y,size,cor,forte=False):
        ctx.select_font_face("DejaVu Sans",cairo.FONT_SLANT_NORMAL,
                             cairo.FONT_WEIGHT_BOLD if forte else cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(size)
        if ctx.text_extents(texto).width>1120:
            ctx.set_font_size(size*1120/ctx.text_extents(texto).width)
        ctx.set_source_rgb(*cor)
        ctx.move_to((1200-ctx.text_extents(texto).x_advance)/2,y)
        ctx.show_text(texto)
    verde=(0.35,0.89,0.75)
    cinza=(0.76,0.84,0.91)
    for arquivo,titulo,subtitulo in (
        ("mensagem","Iniciando o terminal de votação","Aguarde um instante."),
        ("desligar","Desligando o terminal de votação","Aguarde até a tela se apagar."),
        ("reiniciar","Reiniciando o terminal de votação","Aguarde um instante."),
    ):
        ctx,save=tela(arquivo,1200,190)
        linha(ctx,casa.upper(),28,21,verde,True)
        linha(ctx,titulo,108,48,(1,1,1),True)
        linha(ctx,subtitulo,164,29,cinza)
        save()
    ctx,save=tela("rodape",1200,60)
    linha(ctx,credito,38,20,cinza)
    save()
    for nome,cor in [("trilho",(0.17,0.29,0.4)),("progresso",verde)]:
        ctx,save=tela(nome,16,8,cor)
        save()

if __name__=="__main__":
    montar(Path(sys.argv[1]),sys.argv[2],sys.argv[3])

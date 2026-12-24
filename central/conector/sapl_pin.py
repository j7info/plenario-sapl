"""Adaptador de laboratório para presença e voto nominal. Executar no ambiente Django do SAPL."""
import hmac
import json
import logging
import os
from pathlib import Path
import socketserver
import ssl
import sys
from http.server import BaseHTTPRequestHandler

BASE = Path(__file__).resolve().parent
SOCKET = Path('data/plenario-pin.sock')
PROPOSTAS = ('Sim', 'Não', 'Abstenção')


def processar(d, vinculos):
    from django.contrib.messages.storage.cookie import CookieStorage
    from django.db import transaction
    from django.http import HttpRequest
    from sapl.parlamentares.models import Votante, Mandato
    from sapl.sessao.models import (OrdemDia, ExpedienteMateria, SessaoPlenaria,
        PresencaOrdemDia, SessaoPlenariaPresenca, VotoParlamentar, RegistroVotacao)
    from sapl.painel.views import votante_status, votante_view

    from django.db.models import Q
    from django.utils import timezone

    hoje = timezone.localdate()
    abertas = SessaoPlenaria.objects.filter(data_inicio=hoje, iniciada=True, finalizada=False)
    if d == {'listar_presenca': True}:
        return dict(sessoes=[dict(id=s.pk, titulo=str(s)) for s in abertas.order_by('pk')[:20]])

    pid = d['pid']
    envio = 'voto' in d
    entrada = 'presenca' in d
    def recusar(motivo):
        return dict(pid=pid, ok=False, error_message=motivo, alvo=None,
                    voto_parlamentar=None, materia_id=None)

    campos = {'pid','nome'}
    if entrada:
        if (type(d['presenca']) is not int or d['presenca'] <= 0 or
                d.get('fase') != 'sessao'):
            return recusar('Lista inválida.')
        campos.update(('presenca','fase'))
    elif envio:
        campos.update(('alvo','voto'))
    elif 'sessao_consulta' in d:
        if type(d['sessao_consulta']) is not int or d['sessao_consulta']<=0:
            return recusar('Sessão inválida.')
        campos.add('sessao_consulta')
    if (type(pid) is not int or pid <= 0 or not vinculos.get(str(pid)) or
            set(d) != campos or
            (envio and d['voto'] not in PROPOSTAS)):
        return recusar('Solicitação não autorizada.')

    def consultar(model, **kw):
        qs = model.objects.filter(**kw)
        return qs.select_for_update() if envio or entrada else qs

    with transaction.atomic():
        if entrada:
            sessao = abertas.select_for_update().filter(pk=d['presenca']).first()
            if not sessao:
                return recusar('A lista não pertence a uma sessão iniciada e aberta hoje.')
        else:
            itens = []
            for fase, model, presenca in [('ordem', OrdemDia, PresencaOrdemDia),
                                         ('expediente', ExpedienteMateria, SessaoPlenariaPresenca)]:
                qs = consultar(model, votacao_aberta=True).extra(select={'revisao':'xmin::text'})
                itens.extend((fase, x, presenca) for x in qs.order_by('pk')[:2])
            if len(itens) != 1:
                return recusar('Aguardando uma única votação nominal aberta pela Mesa.')
            fase, item, presenca = itens[0]
            if 'sessao_consulta' in d and d['sessao_consulta']!=item.sessao_plenaria_id:
                return recusar('Aguardando votação nesta sessão.')
            alvo = dict(fase=fase, item=item.pk, materia=item.materia_id,
                        sessao=item.sessao_plenaria_id, revisao=item.revisao)
            chave = {fase: item}
            if envio and d['alvo'] != alvo:
                return recusar('A chamada mudou. Volte à pauta.')
            sessao = consultar(SessaoPlenaria, pk=alvo['sessao']).get()
            if (not sessao.iniciada or sessao.finalizada or item.tipo_votacao != 2 or
                    item.registro_aberto or RegistroVotacao.objects.filter(**chave).exists()):
                return recusar('Votação nominal indisponível.')
        vs = list(consultar(Votante, parlamentar_id=pid).select_related('user','parlamentar')[:2])
        if len(vs) != 1:
            return recusar('Verifique o vínculo de votação no SAPL.')
        v = vs[0]
        u = v.user
        if (vinculos[str(pid)] != [v.pk, u.pk, d['nome']] or
                not v.parlamentar.ativo or v.parlamentar.nome_parlamentar.strip() != d['nome'] or
                not u.is_active or u.is_superuser or u.is_staff or
                not u.has_perm('parlamentares.can_vote') or
                Votante.objects.filter(user=u).count() != 1 or
                not Mandato.objects.filter(parlamentar_id=pid, legislatura=sessao.legislatura).exists()):
            return recusar('Verifique a habilitação individual no SAPL.')
        if entrada:
            mandatos = consultar(Mandato, parlamentar_id=pid, legislatura=sessao.legislatura,
                                 data_inicio_mandato__lte=hoje)
            if not mandatos.filter(Q(data_fim_mandato__isnull=True) |
                                   Q(data_fim_mandato__gte=hoje)).exists():
                return recusar('Sem mandato vigente.')
            # Nunca reenviar a lista inteira da Mesa nem retirar presença no logout.
            _, nova = SessaoPlenariaPresenca.objects.get_or_create(
                sessao_plenaria=sessao, parlamentar_id=pid, defaults={'data_sessao': hoje})
            return dict(pid=pid, ok=True, sessao=sessao.pk, fase=d['fase'], nova=nova)
        if not consultar(presenca, parlamentar_id=pid, sessao_plenaria=sessao).exists():
            return recusar('Presença na Ordem do Dia pendente na Mesa.' if fase=='ordem' else 'Presença na sessão não registrada.')

        # Identidade delegada pela Central autenticada com certificado fixado.
        # Sem senha de usuário, cookie de navegador ou sessão web reutilizável.
        req = HttpRequest()
        req.user = u
        req.method = 'GET'
        req.path = req.path_info = '/voto-individual/'
        req.META.update(REMOTE_ADDR='127.0.0.1', SERVER_NAME='localhost', SERVER_PORT='443')
        req._messages = CookieStorage(req)
        estado = json.loads(votante_status(req).content)
        if estado.get('error_message') or estado.get('materia_id') != item.materia_id:
            return recusar('Chamada ainda indisponível no SAPL.')
        votos = consultar(VotoParlamentar, parlamentar_id=pid, **chave)
        anterior = votos.first()
        if anterior or estado.get('voto_parlamentar'):
            if envio or not anterior or anterior.user_id != u.pk:
                return recusar('Voto já registrado. Confira com a Mesa.')
        elif envio:
            req.method = 'POST'
            req.POST = {'voto': d['voto']}
            resp = votante_view(req)
            anterior = votos.get()
            if (resp.status_code != 302 or anterior.user_id != u.pk or
                    anterior.voto != d['voto'] or anterior.parlamentar_id != pid):
                raise RuntimeError('Falha na conferência da gravação')
        return dict(pid=pid, ok=True, alvo=alvo, materia_id=item.materia_id,
                    voto_parlamentar=anterior.voto if anterior else None, error_message=None)


class Individual(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        from django.db import connections
        try:
            if (not hmac.compare_digest(self.connection.getpeercert(True), self.server.central)
                    or self.path != '/individual' or self.headers.get_content_type() != 'application/json'):
                return self.send_error(403)
            n = int(self.headers.get('Content-Length','0'))
            if not 0 < n <= 4096:
                return self.send_error(400)
            data = json.loads(self.rfile.read(n))
            result = processar(data, self.server.vinculos)
            raw = json.dumps(result).encode()
        except Exception:
            return self.send_error(503)
        finally:
            connections.close_all()
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class Servidor(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def get_request(self):
        sock, _ = super().get_request()
        sock.settimeout(5)
        return self.ctx.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), ('local', 0)

    def handle_error(self, *args):
        pass


def iniciar():
    sys.path.insert(0, os.getcwd())
    os.environ.setdefault('DJANGO_SETTINGS_MODULE','sapl.settings')
    import django
    from django.conf import settings
    logging.disable(logging.CRITICAL)
    settings.LOGGING_CONFIG = None
    settings.USE_SOLR = False
    settings.EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
    settings.HAYSTACK_SIGNAL_PROCESSOR = "haystack.signals.BaseSignalProcessor"
    django.setup()
    from django.urls import reverse
    reverse("sapl.painel:voto_individual")
    if settings.SAPL_VERSION != '3.1.165-RC5':
        raise RuntimeError('Revalidar a versão do SAPL')
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(BASE/'server.crt', BASE/'server.key')
    ctx.load_verify_locations(cafile=str(BASE/'client.crt'))
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    os.umask(0o077)
    (BASE/'connector.pid').write_text(str(os.getpid()))
    SOCKET.unlink(missing_ok=True)
    with Servidor(str(SOCKET), Individual) as server:
        server.ctx = ctx
        server.central = ssl.PEM_cert_to_DER_cert((BASE/'client.crt').read_text())
        server.vinculos = json.loads((BASE/'vinculos.json').read_text())
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
        server.serve_forever()


if __name__ == '__main__':
    iniciar()

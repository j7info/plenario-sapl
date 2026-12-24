# Plenário SAPL

Projeto experimental de administração de terminais de votação para um **SAPL de treinamento**. Os dois componentes compartilham este repositório e rodam em máquinas distintas.

| Componente | Função |
| --- | --- |
| [Central](central/README.md) | Administração pelo navegador, sincronização de parlamentares ativos, PINs, autorização dos terminais e manutenção remota. |
| [Terminal](terminal/README.md) | Aplicativo GTK em tela cheia, identificação, consulta da pauta, leitura de matérias e PDFs e ensaio de voto nominal. |

O [PDV previsto tem duas telas independentes](terminal/README.md#pdv-com-duas-telas). A principal é privativa. A frontal pública, prevista em HD (1280 × 720), identifica a Câmara quando livre e mostra foto, nome e partido durante a sessão do parlamentar. O laboratório simula as duas saídas com identidades fictícias e [consulta foto e partido no SAPL](terminal/README.md#foto-e-partido-no-sapl) a cada login.

## Fluxo de uso

1. A TI instala a Central e ativa o administrador com um código temporário gerado no servidor.
2. Em **Acessos**, sincroniza os parlamentares e define um PIN de seis dígitos por pessoa.
3. Em **Terminais**, autoriza cada equipamento pelo código mostrado na tela. A Central sugere Terminal 01, Terminal 02 e assim por diante.
4. Em **Integração SAPL**, a administração abre a chamada de presença para uma sessão de hoje iniciada e ainda aberta.
5. O parlamentar seleciona seu nome e se identifica por PIN ou cartão individual vinculado. Confira a confirmação de presença na tela privada. Entrar em outro terminal invalida a sessão anterior. O novo terminal assume a identificação. O anterior volta ao início ao receber a atualização.
6. Após revisar cada escolha na votação nominal, o titular precisa se identificar novamente.
7. A Central mostra a ocupação e permite manutenção de terminais livres. A pauta e o registro de voto permanecem no SAPL.

## Escopo da versão

O PIN permite consultar documentos. Com o [conector de treinamento](central/conector/README.md) configurado, permite também votar na chamada nominal aberta pela Mesa. O SAPL mantém o voto e a auditoria. É necessário instalar o adaptador no ambiente Django do SAPL. Informar só a URL da API pública não habilita a escrita.

Sem o conector, o quiosque fica restrito à leitura. A senha alternativa e o cartão simulado de perfil único não registram presença ou voto. Consulte o [guia de presença e confirmação do voto](central/conector/README.md#presença-e-confirmação-do-voto) antes de atualizar. Atualize o conector, a Central e os terminais na mesma janela de manutenção. A Central recusa o envio do protocolo antigo sem nova credencial.

Use dados fictícios, controle de acesso à rede e uma origem HTTPS para o SAPL. A Central oferece administração local via SSH e, opcionalmente, HTTPS na LAN. O canal de terminais usa TLS e o conector exige TLS mútuo. A utilização oficial depende de homologação.

O script `instalar.sh` seleciona o perfil em um Debian preparado com systemd. Consulte os guias de cada componente antes de executá-lo. A instalação do sistema operacional e a geração de ISO não estão incluídas.

## Desenvolvimento e testes

Use Python 3.11 ou superior com SQLite, OpenSSL e suporte a `hashlib.scrypt`. O backend usa a biblioteca padrão. O navegador carrega HTML, CSS e JavaScript locais. Os testes automatizados utilizam dados descartáveis e dispensam um SAPL ativo.

```sh
(cd central && python3 -B -m unittest discover -s tests)
(cd terminal && python3 -B -m unittest discover -s tests)
node --check central/web/app.js
sh -n instalar.sh
```

Para visualizar a Central em desenvolvimento, entre em `central`, escolha um diretório de dados vazio fora do repositório e execute os dois comandos no mesmo ambiente.

```sh
export PLENARIO_DATA="$(mktemp -d)"
export PLENARIO_TEST=1
python3 -B server.py ativar
python3 -B server.py
```

Abra [a Central local](http://127.0.0.1:8080) e use o código gerado. Esse modo desativa o servidor de terminais. Ao terminar, encerre o processo e descarte apenas o diretório temporário criado para esse teste.

## Dados locais

Os exemplos usam domínios reservados e nenhum usuário de votação predefinido. Guarde fora do Git os arquivos preenchidos, o banco, as chaves, os certificados, os registros de operação e as imagens da instituição. Cada instalação deve gerar suas próprias credenciais.

# Plenário SAPL

Projeto experimental de administração de terminais de votação para um **SAPL de treinamento**. Os dois componentes compartilham este repositório e rodam em máquinas distintas.

| Componente | Função |
| --- | --- |
| [Central](central/README.md) | Administração pelo navegador, sincronização de parlamentares ativos, PINs, autorização dos terminais e manutenção remota. |
| [Terminal](terminal/README.md) | Aplicativo GTK em tela cheia, identificação, consulta da pauta, leitura de matérias e PDFs e ensaio de voto nominal. |

## Fluxo de uso

1. A TI instala a Central e ativa o administrador com um código temporário gerado no servidor.
2. Em **Acessos**, sincroniza os parlamentares e define um PIN de seis dígitos por pessoa.
3. Em **Terminais**, autoriza cada equipamento pelo código mostrado na tela. A Central sugere Terminal 01, Terminal 02 e assim por diante.
4. O parlamentar escolhe seu nome e digita o PIN. Entrar em outro terminal invalida a sessão anterior. O novo terminal assume a identificação. O anterior volta ao início ao receber a atualização.
5. A Central mostra a ocupação e permite manutenção de terminais livres. A pauta e o registro de voto permanecem no SAPL.

## Escopo da versão

O PIN libera a leitura. Apenas um perfil fictício explicitamente configurado pode usar a integração de votação nativa. O envio depende da chamada de teste, da conta individual e das permissões conferidas pelo SAPL. O modo de ensaio vem desativado. Cartão simulado, quando habilitado, permite entrar nesse perfil sem autenticação física.

Use rede isolada e dados fictícios. O trecho entre os serviços e o SAPL usa HTTP. O acesso administrativo é local, com encaminhamento SSH para uso remoto. O terminal se comunica com a Central por TLS. Faltam a autenticação individual de voto para todos os parlamentares, os leitores físicos e a homologação para sessões oficiais.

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

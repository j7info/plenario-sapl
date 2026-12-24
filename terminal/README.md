# Terminal de votação

O serviço inicia Xorg e o aplicativo Python com GTK 3 em tela cheia. Use um equipamento Debian de treinamento dedicado, com systemd, Python 3, PyGObject, GTK 3, Cairo, Xorg, xinit, xauth, utilitários X11, Poppler, sudo e util-linux. O aplicativo usa a conta restrita `plenario-kiosk`.

## Preparação

A TI deve instalar os fontes de `terminal` em `/opt/plenario-terminal` com proprietário root. Crie `/etc/plenario` e provisione os arquivos locais antes de executar o instalador.

| Arquivo | Conteúdo |
| --- | --- |
| `hostname` | Nome local autorizado, igual à saída de `hostname`. |
| `terminal` | Identificador técnico exclusivo do equipamento. |
| `terminal.ini` | Cópia de [terminal.ini.example](terminal.ini.example). Informe o DNS da Central que consta no certificado e o mesmo SAPL da Central. O destino HTTP alternativo é opcional. |
| `central.crt` | Certificado público da Central obtido por canal confiável. |
| `alvo` | Três inteiros separados por espaços, na ordem sessão, item da Ordem do Dia e matéria. Para leitura sem alvo use `0 0 0`. |
| `brasao.png` | Imagem institucional opcional. |
| `ensaio` | Apenas para votação de treinamento, contém a senha local da conta fictícia do SAPL. Não coloque essa senha no INI. |

Para o ensaio, configure a seção `[ensaio]` com o ID e nome iguais aos da Central e o usuário fictício do SAPL vinculado a esse parlamentar. A TI precisa conferir esse vínculo no SAPL. A conta deve possuir permissão de voto e presença na sessão de treinamento. Mantenha o ID zero para o modo de leitura.

Na raiz do projeto, como root no terminal preparado, execute `sh instalar.sh terminal`. Isso configura o serviço, o Xorg, uma permissão limitada de desligamento e a chave individual de pareamento. Não copie `device.key` entre equipamentos. Em um terminal livre, inicie o serviço com `systemctl start plenario-terminal` e confira `systemctl status plenario-terminal`.

## Uso e manutenção

Autorize o equipamento em **Terminais** na Central. Selecione **Entrar com PIN**, o nome e o PIN de seis dígitos. A tela mostra somente perfis com PIN habilitado. O terminal consulta a Central a cada dois segundos. Após a transferência, a tela anterior se fecha no próximo contato. Em perda de comunicação, a autorização expira em 20 segundos.

As versões para atualização devem estar instaladas em `/opt/plenario-versoes/X.Y.Z`, sob controle de root e sem gravação para grupo ou outros. Inclua os módulos Python e `terminal.css`. A seleção fica disponível após reiniciar o aplicativo. O inicializador tenta voltar à versão anterior se o novo aplicativo não informar prontidão.

Se um voto ficar sem confirmação, consulte a Mesa antes de qualquer tentativa adicional. A aplicação não reenvia o voto automaticamente.

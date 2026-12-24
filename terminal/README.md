# Terminal de votação

O serviço inicia Xorg e o aplicativo Python com GTK 3 em tela cheia. Use um equipamento Debian de treinamento dedicado, com systemd, Python 3, PyGObject, GTK 3, Cairo, Xorg, xinit, xauth, utilitários X11, Poppler, sudo e util-linux. O aplicativo usa a conta restrita `plenario-kiosk`.

## PDV com duas telas

**Simulação implementada no Terminal 02.** O teste usa uma tela privativa em 1280 × 800 e uma frontal pública em 1280 × 720. O perfil de uma única tela permanece disponível para o Terminal 01. O PDV físico ainda não foi homologado.

| Estado | Tela principal touch, referência de 15,6″ | Tela frontal pública, referência de 11,6″ e HD 1280 × 720 |
| --- | --- | --- |
| Ligado e livre ou aguardando autenticação | Identificação no terminal | Brasão e nome da Câmara |
| Sessão confirmada | Pauta, leitura e voto | Foto, nome parlamentar e partido, inclusive enquanto vota |
| Saída, transferência ou perda da confirmação da sessão | Encerrar o acesso anterior | Remover a identidade anterior e voltar à Câmara |

A identificação acompanha a sessão confirmada pela Central. Ao trocar de lugar, a frente do terminal anterior volta à Câmara e a do destino identifica quem entrou. Não reutilizar a última foto depois de reiniciar. A tela frontal recebe só os dados públicos necessários. Nunca exibir nela PIN, cédula ou voto.

Confirmar a resolução nativa e as saídas no modelo adquirido. Vincular o toque somente à principal. No perfil de duas telas, se houver espelhamento ou dúvida sobre qual é a tela privada, manter a identificação institucional e bloquear o acesso privado até corrigir a configuração. Testar também reconexão do monitor, troca de lugar e falha de rede antes da homologação.

### Ativar a segunda saída

Em uma instalação atualizada, inclua os módulos `frontal.py` e `perfil_sapl.py`, os scripts `infra/cliente` e `infra/boot/preparar` e o canal da Central. Reaplique o instalador do tema. O perfil duplo usa o driver modesetting do Xorg. A transferência de vídeo via fbdev é exclusiva do perfil simples. Não extrapole o resultado da transição do perfil simples para duas telas.

Crie `/etc/plenario/telas` com uma linha, legível pela conta do quiosque e editável somente por root. Informe conector privado, resolução, conector frontal e resolução, conforme `xrandr --query`. Esta é a configuração do ensaio.

```text
Virtual-1 1280x800 Virtual-2 1280x720
```

A segunda saída fica à direita da primeira na área de trabalho. A janela frontal não aceita foco. A inicialização confere conectores e posições antes de abrir o login. Configuração incompatível bloqueia a abertura. Mudança de monitores que invalide o perfil encerra a interface. Se houver falha, corrija o modo de vídeo antes de reiniciar o serviço. Em um terminal de tela única, não instale o arquivo `telas`.

### Foto e partido no SAPL

Com a origem HTTPS configurada em `[sapl] url`, o Terminal consulta a API pública após a autenticação na Central. Não é preciso cadastrar arquivos por parlamentar. O ID e o nome parlamentar devem corresponder ao cadastro ativo do SAPL.

1. Consulte `/api/parlamentares/parlamentar/{id}/` para obter a fotografia.
2. Confira as filiações em `/api/parlamentares/filiacao/?parlamentar={id}`. Uma única filiação deve estar vigente na data local do terminal, incluindo as datas inicial e final. A consulta aceita até dez páginas completas.
3. Busque a sigla em `/api/parlamentares/partido/{id_partido}/`. Ambiguidade ou ausência de filiação deixa a sigla indisponível.
4. Carregue PNG ou JPEG de até 4 MiB sob `/media/sapl/public/parlamentar/{id}/` no mesmo servidor. A conexão usa sempre o HTTPS configurado, mesmo se o proxy informar a URL da imagem com o esquema HTTP. Não são enviados cookies, PIN, token ou credenciais de votação.

A busca ocorre em segundo plano uma vez por login. A tela mostra o nome confirmado com iniciais enquanto aguarda. A resposta é aplicada no próximo contato válido da sessão correspondente. Se um recurso falhar, mantém-se apenas o que foi confirmado. A saída ou transferência descarta os dados e impede que uma resposta atrasada reapresente o ocupante anterior. Uma falha de comunicação com a Central volta a exibir a Câmara até nova confirmação.

No modo legado sem URL HTTPS, permanece disponível o cadastro manual em `/etc/plenario/frontal/` com `<id>.png` e `<id>.json` contendo `nome` e `partido`. No modo HTTPS uma falha da API não restaura arquivos locais antigos.

As duas janelas compartilham o processo GTK e o servidor X. A classe da frontal recebe apenas dados de exibição. Isso não oferece isolamento de processos. Ainda é necessário ensaiar no equipamento físico o toque, a troca de conectores, o modo espelhado, o acesso a documentos e o desligamento.

## Preparação

A TI deve instalar os fontes de `terminal` em `/opt/plenario-terminal` com proprietário root. Crie `/etc/plenario` e provisione os arquivos locais antes de executar o instalador.

| Arquivo | Conteúdo |
| --- | --- |
| `hostname` | Nome local autorizado, igual à saída de `hostname`. |
| `terminal` | Identificador técnico exclusivo do equipamento. |
| `terminal.ini` | Cópia de [terminal.ini.example](terminal.ini.example). Use a mesma origem HTTPS da Central para o SAPL e um nome válido para a Central ou o modo auto descrito abaixo. |
| `central.crt` | Certificado público da Central obtido por canal confiável. |
| `alvo` | Três inteiros separados por espaços, na ordem sessão, item da Ordem do Dia e matéria. Para leitura sem alvo use `0 0 0`. |
| `brasao.png` | Imagem institucional opcional. |

Com o [conector de treinamento](../central/conector/README.md), use ID de ensaio zero e alvo `0 0 0`. Dispense a senha SAPL no quiosque. Sem o conector, mantenha o modo de leitura.

Selecione o titular. Digite o PIN ou use **Usar cartão** para ler a credencial vinculada. A confirmação de presença identifica a sessão no SAPL. Sem chamada aberta ou sem confirmação, confira a lista com a Mesa. O login não atesta permanência nem altera a chamada da Ordem do Dia.

Em **Abrir votação**, confira a matéria e revise sua escolha. Toque em **Identificar e confirmar**. Digite o PIN e toque em **Registrar voto**, ou use o cartão individual. Um leitor que envia Enter ao fim da leitura confirma o envio. A identificação expira após um minuto de espera e o terminal encerra o acesso. Em caso de dúvida sobre o retorno, consulte a Mesa antes de tentar outra vez.

Na raiz do projeto, como root no terminal preparado, execute `sh instalar.sh terminal`. Isso configura o serviço, o Xorg, uma permissão limitada de desligamento e a chave individual de pareamento. Não copie `device.key` entre equipamentos. Em um terminal livre, inicie o serviço com `systemctl start plenario-terminal` e confira `systemctl status plenario-terminal`.

## Rede e tela de inicialização

Em `[sapl]`, defina `url` com a origem HTTPS da Casa, sem caminho. Em `[central]`, use o nome configurado pela TI ou `host=auto` na mesma rede da [Central](../central/README.md). Nesse modo, habilite a resolução mDNS e confirme `getent ahostsv4 plenario-central.local`. O certificado ainda precisa identificar `plenario-central`. A descoberta indica um equipamento pendente. A TI confere o código e autoriza o terminal.

Em um terminal Debian 13 com GRUB, mantenha uma cópia da configuração de boot e acesso de manutenção. Instale `plymouth`, `plymouth-themes`, `python3-cairo`, `fonts-dejavu-core`, `initramfs-tools` e `x11-xserver-utils`. Depois de instalar o quiosque, execute como root em `/opt/plenario-terminal` com a marca e os créditos locais.

```sh
sh infra/boot/instalar /etc/plenario/brasao.png 'Nome da Casa' 'Crédito de desenvolvimento'
```

O instalador atualiza o initramfs do kernel em execução e regenera o GRUB. Confira uma partida e um desligamento pelo botão do aplicativo. O Plymouth e o Xorg usam o mesmo console no boot gráfico. Para diagnóstico, remova `quiet splash` e `vt.global_cursor_default=0` no editor do GRUB naquela partida. O login de manutenção volta ao tty1 e o Xorg usa o tty7. Consulte `journalctl -b -u plenario-terminal`.

### Troca direta no QEMU

Para o laboratório, prefira VirtIO GPU 2D no Proxmox (PCI `1af4:1050`). A VGA padrão (`1234:1111`) também aceita a troca direta, mas apresentou quadros escuros intermitentes nos testes. Com uma dessas placas, uma tela conectada em 1280 × 800 e framebuffer Linux, instale também `xserver-xorg-video-fbdev`. Ao atualizar uma instalação existente, copie em conjunto os arquivos de aplicação, launcher, serviço e tema. Reaplique o instalador do terminal e o do tema. O pacote é opcional para os demais equipamentos. Em uma instalação que já usava a troca direta com VGA padrão, atualize juntos `infra/iniciar` e `infra/boot/preparar` antes de trocar a placa com a VM desligada.

O Plymouth mantém o carregamento na saída de vídeo. O Xorg prepara o login em segundo plano. O GTK confirma uma pintura completa após o desenho inicial, sincroniza o servidor gráfico e sinaliza a entrega pelo arquivo temporário `/run/plenario-quadro`. Esse sinal não depende do SAPL ou da Central e não altera o monitoramento de versões. O instalador cria o serviço com os arquivos pertencentes a root. A conta do aplicativo só precisa escrever no sinal já criado.

Sem confirmação, a espera termina após cerca de 45 s. Se o Xorg falhar na primeira tentativa, a próxima usa o driver padrão. Sem o driver opcional, com outra GPU ou com múltiplas saídas conectadas, mantém-se a inicialização convencional. Para conferir o resultado, consulte `journalctl -b -u plymouth-quit -u plenario-terminal -o short-monotonic` e capture a saída real de vídeo. O registro do aplicativo sozinho não comprova a continuidade da imagem.

## Uso e manutenção

Autorize o equipamento em **Terminais** na Central. Selecione **Entrar com PIN**, o nome e o PIN de seis dígitos. A tela mostra somente perfis com PIN habilitado. O terminal consulta a Central a cada dois segundos. Após a transferência, a tela anterior se fecha no próximo contato. Em perda de comunicação, a autorização expira em 20 segundos.

As versões para atualização devem estar instaladas em `/opt/plenario-versoes/X.Y.Z`, sob controle de root e sem gravação para grupo ou outros. Inclua os módulos Python e `terminal.css`. A seleção fica disponível após reiniciar o aplicativo. O inicializador tenta voltar à versão anterior se o novo aplicativo não informar prontidão.

Se um voto ficar sem confirmação, consulte a Mesa antes de qualquer tentativa adicional. A aplicação não reenvia o voto automaticamente.

# Central de administração

Use uma conta de serviço sem privilégios administrativos no Debian, com Python 3, OpenSSL e systemd de usuário. Para iniciar sem login interativo, a TI deve habilitar o serviço de usuário persistente para essa conta.

## Instalação de laboratório

1. Copie a pasta `central` para `$HOME/central` e o seletor `instalar.sh` para `$HOME`. Crie `$HOME/.config/plenario` com permissão 0700.
2. Nesse diretório, grave em `hostname` o nome local da máquina autorizada, conforme a saída de `hostname`. Em `dns`, informe o nome DNS da Central que os terminais resolvem. O instalador usa esse nome no certificado TLS.
3. Copie [central.env.example](central.env.example) para `$HOME/.config/plenario/central.env`, com permissão 0600. Prefira `SAPL_URL=https://sapl.invalid` com a origem correta da Casa, sem caminho. O formato anterior por SAPL_HOST mantém a consulta HTTP apenas para compatibilidade de laboratório.
4. Execute `sh "$HOME/instalar.sh" central`. Confira `systemctl --user status plenario`. Restrinja o acesso à porta TCP 8443 à rede dos terminais. O serviço web administrativo escuta em loopback.
5. Distribua apenas o certificado público `~/.local/share/plenario/central.crt` aos terminais por canal confiável. Preserve a chave privada local. Planeje a renovação antes do vencimento do certificado de um ano.
6. Na conta do serviço, execute `cd ~/central && python3 -B server.py ativar`. O código temporário de primeiro acesso vale por 15 minutos. Gerar outro código invalida o anterior. Use **admin**, o código e uma nova senha de 14 a 128 caracteres.

O navegador deve acessar a origem exata definida em `PLENARIO_ORIGIN`. Para acesso remoto com as portas do exemplo, encaminhe a porta no computador da TI com `ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 usuario@central.invalid`, substituindo o usuário e o domínio. Abra [o endereço local](http://127.0.0.1:8080).

## Rede e descoberta opcional

Por padrão, a administração funciona no loopback. Para habilitar também o HTTPS na rede de gestão, reserve o IP por DHCP e defina `PLENARIO_LAN_IP`. Instale `web.crt` e `web.key` em `~/.local/share/plenario`, com chave privada legível somente pela conta do serviço e certificado confiável com o IP no SAN. Reinicie a Central. Acesse `https://IP:8080/` se mantiver a porta do exemplo. Restrinja essa porta à rede de gestão. O túnel local continua disponível. Ao trocar o IP, ajuste o certificado e o ambiente.

Para usar `host=auto` nos terminais, configure a Central com o nome local e o campo `dns` iguais a `plenario-central`. Habilite a publicação de `plenario-central.local` por mDNS na rede dos terminais. Com systemd-resolved, habilite `MulticastDNS=yes` globalmente e no enlace da Central. Confira o nome do certificado dos terminais antes do pareamento. Use um nome DNS explícito entre redes distintas ou se houver várias centrais.

## Operação

- Em **Integração SAPL**, teste a comunicação e confirme a identificação da Casa. O diagnóstico não registra votos.
- Em **Acessos**, sincronize os parlamentares. A sincronização manual usa o ID do SAPL, mantém PINs dos ativos e desativa o acesso de quem deixou de constar na lista de ativos. Listas vazias ou incompletas são recusadas. Não reutilize o banco para outra Casa.
- Defina o PIN de cada perfil. Cinco erros consecutivos bloqueiam as tentativas por cinco minutos. Alterar ou desativar o PIN encerra a sessão correspondente.
- Para testar cartão, habilite o PIN de contingência, selecione **Vincular cartão** e faça duas leituras. A revogação encerra o acesso. Desativar o PIN também revoga o cartão.
- Em **Integração SAPL**, use **Abrir chamada** e selecione a sessão. O administrador pode alterar ou encerrar a coleta. Com `SAPL_URL` em HTTPS, o link do PDF aparece durante a chamada. Consulte as [regras de presença](conector/README.md#presença-e-confirmação-do-voto).
- Autorize cada terminal pelo código exibido na tela. Após 35 segundos sem contato, a Central oculta a identificação. A perda de contato também pode indicar falha de rede.
- Para manutenção, escolha um terminal livre. É possível reabrir o aplicativo, selecionar versões preparadas pela TI ou desligar a máquina. A partida posterior depende do equipamento.
- Para votação por PIN em vários perfis, configure o [conector junto ao SAPL](conector/README.md). A indicação em Acessos mostra a configuração local. A liberação é conferida em cada chamada.
- Somente para o ensaio anterior de perfil único e sem conector, configure o ID positivo e o nome exato de um único perfil fictício em `PLENARIO_ENSAIO_ID` e `PLENARIO_ENSAIO_NOME`. Confira o vínculo com a conta nativa no SAPL antes de configurar os [terminais](../terminal/README.md). Reinicie o serviço após alterar o arquivo de ambiente.

Mantenha o diretório `~/.local/share/plenario` e seus backups protegidos. O banco contém o cadastro sincronizado, os verificadores de acesso e o histórico de operação.

# Central de administração

Use uma conta de serviço sem privilégios administrativos no Debian, com Python 3, OpenSSL e systemd de usuário. Para iniciar sem login interativo, a TI deve habilitar o serviço de usuário persistente para essa conta.

## Instalação de laboratório

1. Copie a pasta `central` para `$HOME/central` e o seletor `instalar.sh` para `$HOME`. Crie `$HOME/.config/plenario` com permissão 0700.
2. Nesse diretório, grave em `hostname` o nome local da máquina autorizada, conforme a saída de `hostname`. Em `dns`, informe o nome DNS da Central que os terminais resolvem. O instalador usa esse nome no certificado TLS.
3. Copie [central.env.example](central.env.example) para `$HOME/.config/plenario/central.env`, com permissão 0600. Em `SAPL_HOST`, informe o nome do SAPL de treinamento sem protocolo nem caminho. Se a rede usar outro destino para a conexão HTTP, preencha `SAPL_DESTINO`. Use a mesma instância em todos os equipamentos.
4. Execute `sh "$HOME/instalar.sh" central`. Confira `systemctl --user status plenario`. Restrinja o acesso à porta TCP 8443 à rede dos terminais. O serviço web administrativo escuta em loopback.
5. Distribua apenas o certificado público `~/.local/share/plenario/central.crt` aos terminais por canal confiável. Preserve a chave privada local. Planeje a renovação antes do vencimento do certificado de um ano.
6. Na conta do serviço, execute `cd ~/central && python3 -B server.py ativar`. O código temporário de primeiro acesso vale por 15 minutos. Gerar outro código invalida o anterior. Use **admin**, o código e uma nova senha de 14 a 128 caracteres.

O navegador deve acessar a origem exata definida em `PLENARIO_ORIGIN`. Para acesso remoto com as portas do exemplo, encaminhe a porta no computador da TI com `ssh -N -L 127.0.0.1:8080:127.0.0.1:8080 usuario@central.invalid`, substituindo o usuário e o domínio. Abra [o endereço local](http://127.0.0.1:8080).

## Operação

- Em **Integração SAPL**, teste a comunicação e confirme a identificação da Casa. O diagnóstico não registra votos.
- Em **Acessos**, sincronize os parlamentares. A sincronização manual usa o ID do SAPL, mantém PINs dos ativos e desativa o acesso de quem deixou de constar na lista de ativos. Listas vazias ou incompletas são recusadas. Não reutilize o banco para outra Casa.
- Defina o PIN de cada perfil. Cinco erros consecutivos bloqueiam as tentativas por cinco minutos. Alterar ou desativar o PIN encerra a sessão correspondente.
- Autorize cada terminal pelo código exibido na tela. Após 35 segundos sem contato, a Central oculta a identificação. A perda de contato também pode indicar falha de rede.
- Para manutenção, escolha um terminal livre. É possível reabrir o aplicativo, selecionar versões preparadas pela TI ou desligar a máquina. A partida posterior depende do equipamento.
- Para voto de ensaio, configure o ID positivo e o nome exato de um único perfil fictício em `PLENARIO_ENSAIO_ID` e `PLENARIO_ENSAIO_NOME`. Confira o vínculo com a conta nativa no SAPL antes de configurar os [terminais](../terminal/README.md). Reinicie o serviço após alterar o arquivo de ambiente.

Mantenha o diretório `~/.local/share/plenario` e seus backups protegidos. O banco contém o cadastro sincronizado, os verificadores de acesso e o histórico de operação.

# Plenário SAPL

Terminais de votação em tela cheia para câmaras municipais que usam o **Sistema de Apoio ao Processo Legislativo (SAPL)**. O parlamentar consulta a pauta, lê o texto da matéria e confirma cada voto no terminal. O SAPL registra a presença e o voto e exibe o resultado no próprio painel.

**[Ver o guia ilustrado](guia/README.md)** · [Experimentar a Central](#experimentar-a-central) · [Instalação](#instalação) · [Como contribuir](CONTRIBUTING.md)

| Tela principal do parlamentar | Tela frontal voltada para o público |
| --- | --- |
| [![Pauta com presença confirmada e votação aberta](guia/telas/pauta.png)](guia/telas/pauta.png) | [![Identificação pública do perfil fictício Teste PIN B](guia/telas/frontal-parlamentar.png)](guia/telas/frontal-parlamentar.png) |
| Leitura e votação na tela de toque de 1280 × 800. | Foto, nome e partido em 1280 × 720. Sem credenciais ou voto. |

> **Projeto experimental para treinamento.** Telas de demonstração com perfis, retratos e matérias fictícios. O uso em sessão oficial depende de homologação técnica, de segurança e regimental. Não há suporte a escrutínio secreto.

## Uma sessão do início ao fim

1. **Preparar o plenário.** Na Central, a administração sincroniza os parlamentares do SAPL, autoriza os terminais e seleciona a sessão para a chamada de presença.
2. **Identificar o parlamentar.** O login individual por PIN ou cartão vinculado solicita o registro de presença na sessão selecionada. O parlamentar confere a resposta na tela. A Mesa continua responsável pela lista da Ordem do Dia e pela verificação do quórum.
3. **Consultar a pauta.** O parlamentar abre o Expediente ou a Ordem do Dia, lê a ementa e consulta o PDF quando disponível.
4. **Votar.** Quando a Mesa abre uma votação nominal, o titular escolhe uma opção, revisa o voto e se identifica novamente. O terminal aguarda o retorno do SAPL. Se faltar confirmação, a orientação é conferir o registro com a Mesa antes de tentar outra vez.
5. **Mudar de lugar.** Um novo acesso transfere a sessão do parlamentar. O terminal anterior volta ao início ao receber a atualização e a frente volta a exibir a Câmara. A transferência preserva o comparecimento já registrado.

| Inicialização | Identificação |
| --- | --- |
| [![Carregamento gráfico do terminal](guia/telas/inicializacao.png)](guia/telas/inicializacao.png) | [![Tela de entrada do terminal](guia/telas/inicio.png)](guia/telas/inicio.png) |
| **Leitura da matéria** | **Cédula nominal** |
| [![Ementa e acesso ao documento original](guia/telas/materia.png)](guia/telas/materia.png) | [![Opções Sim, Não e Abstenção](guia/telas/cedula.png)](guia/telas/cedula.png) |
| **Confirmação individual** | **Desligamento** |
| [![Nova identificação para registrar o voto](guia/telas/confirmacao.png)](guia/telas/confirmacao.png) | [![Desligamento gráfico do terminal](guia/telas/desligamento.png)](guia/telas/desligamento.png) |

[Percorra as 21 capturas com explicações de cada etapa →](guia/README.md)

## O que a Central controla

A equipe acompanha os terminais conectados, identifica quem está em cada lugar, administra credenciais e autoriza novos equipamentos. Com o terminal livre, pode reabrir o aplicativo, selecionar uma versão já preparada ou solicitar o desligamento.

[![Visão geral da Central com dois terminais em uso](guia/telas/central.png)](guia/telas/central.png)

## Como os componentes se comunicam

```mermaid
flowchart LR
    A["Administração no navegador"] --> C["Central"]
    T["Terminal de votação"] -->|"Login, presença e voto via TLS"| C
    T -->|"Pauta, documentos e perfil via HTTPS"| S["SAPL de treinamento"]
    C -->|"Sincronização pela API"| S
    C -->|"TLS mútuo"| D["Conector no Django do SAPL"]
    D -->|"Registro e conferência"| S
    S --> P["Painel e relatório nativos"]
```

A URL da API permite consultar dados públicos. Para escrever no SAPL, é preciso instalar o conector no ambiente Django da Casa, configurar os certificados e aprovar os vínculos individuais. O conector foi ensaiado com **SAPL 3.1.165-RC5 e PostgreSQL**. Valide a compatibilidade antes de usar outra versão.

Sem o conector, o quiosque fica restrito à leitura. O cartão simulado e a senha do perfil de demonstração também dão acesso apenas à leitura. O leitor USB em modo teclado foi simulado. A biometria e a homologação do equipamento físico permanecem pendentes.

## Experimentar a Central

Para conhecer a interface administrativa em uma máquina de desenvolvimento, use Linux, Python 3.11 ou superior, SQLite, OpenSSL e suporte a `hashlib.scrypt`. O servidor usa a biblioteca padrão do Python. Execute no mesmo terminal a partir da raiz do repositório.

```sh
cd central
export PLENARIO_DATA="$(mktemp -d)"
export PLENARIO_TEST=1
python3 -B server.py ativar
python3 -B server.py
```

Abra [a Central local](http://127.0.0.1:8080), informe o código temporário exibido no console e defina a senha inicial de `admin`. O código vale por 15 minutos. Não existe uma senha padrão compartilhada.

Esse modo usa um banco vazio e desativa o servidor de terminais. As telas de exemplo do guia não são carregadas automaticamente. Para encerrar, pressione **Ctrl+C**. Guarde ou descarte apenas o diretório temporário criado para o teste.

## Instalação

O mesmo repositório contém os dois perfis de instalação. O seletor `instalar.sh` pressupõe Debian com systemd e a configuração prévia descrita nos guias. Não instala o sistema operacional nem gera uma ISO.

| Componente | Onde executar | Guia |
| --- | --- | --- |
| Central | Servidor administrado pelo navegador | [Preparar o serviço, a rede e os acessos](central/README.md) |
| Terminal | Equipamento dedicado com GTK 3 e Xorg | [Configurar o quiosque, o toque e as saídas de vídeo](terminal/README.md) |
| Conector | Ambiente Django do SAPL de treinamento | [Autorizar os vínculos e configurar presença e votação](central/conector/README.md) |

Atualize Central, conector e terminais na mesma janela de manutenção. A Central recusa envios do protocolo antigo sem nova identificação. Mantenha bancos, chaves, certificados, arquivos preenchidos e registros de operação fora do Git.

## Participar do projeto

Encontrou um problema ou tem uma ideia para sua Câmara? [Abra uma discussão em uma issue](https://github.com/j7info/plenario-sapl/issues/new) com o cenário e o resultado esperado. O [guia de contribuição](CONTRIBUTING.md) explica como executar os testes, propor uma alteração e proteger os dados dos ensaios.

## Créditos e licença

Uma contribuição do **Departamento de Tecnologia da Informação da Câmara Municipal de Ourilândia do Norte, Pará**. O projeto integra-se ao [SAPL do Interlegis](https://github.com/interlegis/sapl).

O código próprio é disponibilizado sob a [Apache License 2.0](LICENSE). Consulte os [avisos de autoria e atribuição](NOTICE).

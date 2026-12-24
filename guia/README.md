# Do primeiro acesso ao resultado da votação

[Visão geral](../README.md) · [Central](#1-preparar-a-sessão) · [Terminal](#2-ligar-e-identificar) · [Leitura](#4-ler-a-pauta) · [Votação](#5-votar-e-conferir) · [Saída](#6-trocar-de-lugar-ou-encerrar)

As capturas mostram o projeto em treinamento. Os perfis, os retratos e as proposições são fictícios. As telas da Central, da leitura e do voto foram reproduzidas com dados simulados na interface do aplicativo. As imagens das duas saídas, da presença, da troca de lugar e do painel vêm de ensaios em máquinas virtuais. Os exemplos são de rodadas diferentes.

## 1. Preparar a sessão

Em **Acessos**, a equipe sincroniza os parlamentares e habilita o PIN individual. Se houver um leitor USB em modo teclado, o administrador também pode vincular um cartão de teste. Em **Terminais**, a equipe confere o código de cada aparelho e atribui seu nome.

A **Visão geral** mostra quais terminais estão conectados e quem está usando cada um. Um terminal conectado pode estar livre. A ocupação não determina o quórum.

![Visão geral da Central com os perfis fictícios A e B em terminais diferentes](telas/central.png)

Em **Integração SAPL → Abrir chamada**, o administrador escolhe uma sessão de hoje iniciada e ainda aberta. A partir daí, cada novo login individual solicita a presença. Quem já estava conectado precisa sair e entrar de novo. O link **Abrir resumo com a lista de presença no SAPL (PDF)** fica disponível durante a coleta quando a origem HTTPS está configurada.

![Seleção de sessão na Central e acesso ao resumo em PDF](telas/chamada.png)

**Encerrar chamada** interrompe a coleta de presenças pela Central. A Mesa encerra a sessão legislativa no SAPL.

## 2. Ligar e identificar

Com o tema gráfico e o quiosque instalados, o equipamento inicia em tela cheia. O acesso à pauta exige identificação.

| Carregamento do sistema | Terminal pronto para receber o parlamentar |
| --- | --- |
| ![Inicialização com indicador de progresso](telas/inicializacao.png) | ![Tela inicial com acesso por PIN](telas/inicio.png) |

Escolha seu nome. Digite o PIN de seis dígitos ou, quando houver cartão vinculado, toque em **Usar cartão** e apresente a credencial ao leitor.

![Teclado de identificação com o campo de PIN vazio e a alternativa de cartão](telas/identificacao.png)

## 3. Conferir a presença e a tela frontal

A tela do parlamentar informa **Presença confirmada no SAPL** e identifica a sessão. Se houver aviso de falta de confirmação, a Mesa deve conferir o registro antes de considerar o parlamentar presente. O login registra o comparecimento inicial. A lista da Ordem do Dia e a verificação de permanência continuam sob controle da Mesa.

![Confirmação da presença em sessão de treinamento ainda sem matérias](telas/presenca.png)

A tela menor fica voltada para a plateia. A versão apresentada consulta a foto e a filiação vigente no SAPL após o login. Se a foto faltar, usa as iniciais. Se o partido não puder ser determinado, omite a sigla. Uma perda de confirmação da sessão volta a exibir a Câmara.

| Terminal livre | Parlamentar identificado |
| --- | --- |
| ![Frente com brasão e nome da Câmara](telas/frontal-livre.png) | ![Frente com foto sintética, nome de teste e sigla fictícia](telas/frontal-parlamentar.png) |

A frontal permanece na identificação pública enquanto o parlamentar lê ou vota. A opção escolhida, a cédula e o teclado ficam na tela privada. O painel geral de resultados é outra saída, operada pelo SAPL.

## 4. Ler a pauta

A pauta separa **Expediente** e **Ordem do Dia**. Selecione **Ler matéria** para abrir a ementa. **Outras sessões** permite consultar outra pauta sem transferir a presença para ela.

![Pauta de demonstração com quatro matérias, presença confirmada e chamada nominal aberta](telas/pauta.png)

No exemplo, o parlamentar abriu o Projeto de Lei nº 15 de 2026. Quando o SAPL fornece o texto original em PDF, aparece a opção **Abrir PDF**. O leitor oferece navegação pelas páginas e retorno à ementa.

| Resumo da proposição | Documento no leitor do terminal |
| --- | --- |
| ![Ementa fictícia sobre incentivo à leitura](telas/materia.png) | ![Primeira página do texto de demonstração no leitor de PDF](telas/documento.png) |

## 5. Votar e conferir

A Mesa abre a votação no SAPL. O botão **Abrir votação** é liberado quando a chamada nominal está disponível para aquele titular. Confira a identificação da matéria e escolha uma das opções permitidas no ensaio.

| Escolha individual | Revisão antes de enviar |
| --- | --- |
| ![Cédula nominal com Sim, Não e Abstenção](telas/cedula.png) | ![Revisão da opção Sim e botões Alterar e Identificar e confirmar](telas/revisao.png) |

Use **Alterar** para corrigir a escolha. Em **Identificar e confirmar**, o titular precisa apresentar novamente uma credencial individual. A Central verifica se ela pertence à pessoa conectada naquele terminal. Esse passo é repetido para cada voto.

| PIN individual | Cartão vinculado |
| --- | --- |
| ![Confirmação do voto por PIN sem valor digitado](telas/confirmacao.png) | ![Confirmação do voto com o leitor aguardando o cartão](telas/cartao.png) |

**Atenção ao leitor.** Um dispositivo configurado para enviar Enter ao fim da leitura pode acionar a confirmação assim que o cartão for lido. Confira a escolha antes de apresentá-lo.

Quando o sistema confirma o registro, o terminal volta à pauta e informa **Voto registrado no SAPL**. Se a conexão cair durante o envio, aguarde a conferência da Mesa. O aplicativo não repete o envio automaticamente.

![Mensagem de confirmação reproduzida com resposta simulada do conector](telas/registro.png)

### Resultado no painel do SAPL

A Mesa conduz a apuração e a publicação do resultado pelo próprio SAPL. Esta captura é de outro ensaio nominal, com dois perfis de treinamento. Ela mostra o painel coletivo que pode ser exibido no telão.

![Painel do SAPL com o resultado de uma votação de treinamento entre dois perfis fictícios](telas/painel.png)

## 6. Trocar de lugar ou encerrar

Se o parlamentar mudar de lugar, basta se identificar no novo terminal. A Central invalida o acesso anterior. No próximo contato, o terminal de origem encerra o acesso e retira a identificação da frontal. A presença na mesma sessão é preservada sem duplicação.

| Acesso transferido a outro terminal | Saída voluntária |
| --- | --- |
| ![Terminal anterior após a transferência, de volta à identificação](telas/transferencia.png) | ![Confirmação de encerramento da sessão individual](telas/saida.png) |

**Encerrar sessão** encerra apenas o acesso pessoal. Para desligar o equipamento, volte à tela de entrada e escolha **Desligar terminal**. A Central também pode solicitar o desligamento de um terminal livre.

| Confirmação do desligamento | Encerramento gráfico |
| --- | --- |
| ![Pergunta de confirmação antes de desligar o terminal](telas/desligar.png) | ![Tela de desligamento com orientação para aguardar](telas/desligamento.png) |

## Próximos passos para quem quer testar

- [Abrir a Central localmente](../README.md#experimentar-a-central)
- [Configurar o terminal com duas telas](../terminal/README.md#pdv-com-duas-telas)
- [Entender a integração de presença e voto](../central/conector/README.md)
- [Relatar problemas ou sugerir melhorias](../CONTRIBUTING.md)

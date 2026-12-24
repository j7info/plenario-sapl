# Contribuir com o Plenário SAPL

Contribuições podem começar com um relato de uso, uma sugestão de acessibilidade, uma revisão de texto ou uma correção de código.

## Propor uma ideia ou relatar um problema

Abra uma [issue](https://github.com/j7info/plenario-sapl/issues/new). Conte qual tarefa você tentou realizar, em qual componente, o que aconteceu e o que esperava. Se a sugestão depender de uma regra local, explique o que varia entre as Casas. Para incidentes de tela, informe resolução, quantidade de monitores e versão do sistema.

Use exemplos fictícios. Oculte dados de parlamentares, credenciais, IPs, endereços internos, números de cartões e escolhas individuais. Não publique uma falha de segurança explorável em uma issue. Solicite um canal privado à manutenção antes de compartilhar detalhes sensíveis.

## Enviar uma alteração

1. Crie um fork e um branch a partir de `main`. Restrinja a mudança ao problema descrito.
2. Teste em ambiente isolado com dados descartáveis. Para a interface administrativa, use o [modo de desenvolvimento](README.md#experimentar-a-central).
3. Inclua um teste do comportamento alterado e do caso de falha. Em mudanças de presença ou voto, confira também a troca de terminal, as credenciais inválidas, a mudança de chamada e a ausência de confirmação.
4. Abra um pull request descrevendo o resultado, como reproduzir o ensaio e o que ainda precisa ser validado. Para alterações visuais, inclua capturas com dados fictícios.

## Validação local

Na raiz do projeto, com Python 3.11 ou superior e Node.js disponível para a verificação de sintaxe, execute os comandos abaixo. Os testes HTTP usam uma porta temporária em loopback.

```sh
(cd central && python3 -B -m unittest discover -s tests)
(cd terminal && python3 -B -m unittest discover -s tests)
node --check central/web/app.js
sh -n instalar.sh
git diff --check
```

A suíte usa dados descartáveis. A integração de escrita exige uma instância separada do SAPL de treinamento, com o [conector](central/conector/README.md) e certificados próprios. Não aponte ensaios para produção. A validação em máquina virtual não substitui a conferência de toque, vídeo e leitor no equipamento físico.

## Antes de enviar

Confira `git diff --cached`. Mantenha fora do projeto documentos administrativos, bancos, relatórios de sessão, inventários, exportações de rede, imagens de máquinas e arquivos de acesso. As contribuições devem ser compatíveis com a [licença do projeto](LICENSE).

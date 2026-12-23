# SAME digital

O **SAME digital** lê PDFs digitalizados, confere os números de prontuário e registro no sistema do hospital e organiza os documentos em pastas. Também mostra o que precisa de revisão e gera relatórios de produtividade.

> **Aplicativo em homologação. Use apenas dados fictícios.** A equipe ainda precisa validar o programa no Windows e na rede do hospital. Não use prontuários reais.

| O que você quer fazer? | Onde começar |
| --- | --- |
| Instalar e usar o programa | [Guia do usuário](#guia-do-usuário) |
| Preparar o trabalho de hoje | [Ao abrir o programa](#ao-abrir-o-programa) |
| Arquivar documentos | [Processar um lote](#processar-um-lote) |
| Corrigir uma leitura ou resolver uma falha | [Revisar pendências](#revisar-pendências) · [Problemas comuns](#problemas-comuns) |
| Conferir atendimentos e exportar pendentes | [Atendimentos](#atendimentos) |
| Consultar totais e gerar um PDF | [Relatórios de produtividade](#relatórios-de-produtividade) |
| Proteger ou recuperar o histórico | [Backup e restauração](#backup-e-restauração) |
| Conferir as mudanças de cada versão | [Histórico de versões](CHANGELOG.md) |
| Desenvolver, testar ou gerar o instalador | [Guia técnico para programadores](#guia-técnico-para-programadores) |

## Guia do usuário

### Primeiro acesso

1. Peça à equipe de informática as pastas e os dados de acesso ao banco de testes do hospital. Se precisar instalar o programa, solicite também o instalador aprovado para Windows 64 bits.
2. Abra **SAME digital** pelo atalho criado automaticamente na área de trabalho ou pelo menu **Iniciar**. Se o programa ainda não estiver instalado, execute `SAME-digital-<versão>-windows-x64.exe` e escolha a pasta de instalação. Aceite a sugestão ou use **Procurar** para selecionar uma pasta exclusiva do aplicativo com permissão de escrita. Se o Windows bloquear a instalação, fale com a equipe de informática.
3. Abra **Configurações → Geral**. Em **Pasta de destino**, clique em **Procurar**, escolha onde os documentos arquivados ficarão e clique em **Salvar configurações**. A pasta de origem é onde estão os PDFs que você vai selecionar para leitura. Mantenha as duas pastas separadas.

Para atualizar, crie e verifique um [backup](#backup-e-restauração) e feche o programa antes de executar o novo instalador. Para desinstalar, feche o programa e use **Aplicativos instalados** do Windows. O histórico e os arquivos do usuário permanecem no computador.

### Ao abrir o programa

Confira se a pasta de destino está acessível. Na primeira utilização, configure a conexão e os backups.

**Conectar ao banco do hospital**

1. Em **Configurações → Geral**, role até **Conexão com o Firebird**. Para o servidor 2.0.5 do hospital, mantenha **Firebird 2.x (a partir do 2.0.5)**. Se a equipe informar uma versão mais recente, a partir da 3, escolha **Firebird 3 ou superior**.
2. Preencha **Banco**, **Usuário** e **Senha** com os dados fornecidos pela equipe de informática. Preencha **Codificação** somente se a equipe indicar um valor.
3. Clique em **Testar conexão** e aguarde **Conexão de leitura confirmada**. É normal que o campo de senha fique vazio após o teste. No Windows, o programa salva a conexão após o teste bem-sucedido. Na próxima abertura com a mesma conta do Windows, você pode processar os documentos sem digitar a senha ou repetir o teste.

Para trocar a conexão, informe os novos dados e a senha e clique em **Testar conexão**. Se o teste falhar, a conexão salva anteriormente permanece disponível na próxima abertura. Para removê-la, clique em **Apagar conexão salva**. Quem usa a mesma conta do Windows pode usar a conexão salva.

Se o teste falhar, leia a mensagem abaixo do botão. Em caso de falha de autenticação, confira o usuário e a senha juntos. Se houver falha de comunicação, confira a rede, a porta e o serviço Firebird. Quando a causa não puder ser identificada, procure a equipe de informática.

**Proteger o histórico**

Configure o [backup e a recuperação da chave](#backup-e-restauração) antes de iniciar os lotes. O botão **Instruções de backup** também está disponível em **Configurações → Backups**.

### Processar um lote

Um lote é o conjunto de PDFs que você seleciona de uma vez. Para o primeiro teste, comece com uma cópia de um PDF fictício.

1. Abra **Processamento**. Em **Modelo da primeira página**, deixe **Identificação automática** para arquivos de modelos diferentes. Se todos seguirem o mesmo modelo, você também pode escolhê-lo na lista.
2. Clique em **Selecionar PDFs** para escolher um ou vários arquivos de uma vez (Ctrl ou Shift) ou em **Selecionar pasta** para incluir também os PDFs das subpastas.
3. Aguarde a prévia e confira os arquivos e os números lidos. Até aqui, os PDFs permanecem na origem.
4. Se quiser desligar o computador ao final, marque **Desligar o computador ao terminar o lote** no Windows. Salve o trabalho dos outros programas. Clique em **Processar lote**. Na janela **Confirmar movimentação**, confira a quantidade de documentos e a pasta de destino antes de confirmar.

   > **Ao confirmar, você autoriza a movimentação.** Para cada documento aprovado, o programa confere a cópia no destino antes de remover o PDF da origem. Se a pasta estiver errada, escolha **Não** e corrija a configuração.

5. Acompanhe o resultado na tabela. Em **Histórico**, confira cada tentativa. A coluna **Paciente** mostra o nome confirmado ou um travessão quando indisponível. **Movido** indica arquivamento e **Registro atualizado** indica substituição da conclusão local. Consulte **Pendências** para revisar falhas.

O desligamento é opcional e vale para um lote. Após o processamento de todos os arquivos, mesmo se houver pendências, o programa aguarda as demais operações e permite **Cancelar desligamento** durante 30 segundos. A prévia, as revisões individuais, os lotes encerrados antes do fim e as falhas gerais do lote não iniciam a contagem.

O programa consulta o atendimento para definir se o documento é interno ou externo. Ele organiza as pastas por tipo, ano e mês da internação ou do atendimento. Por exemplo, um atendimento externo de 9 de abril de 2025 fica em `externo\2025\4` dentro da pasta de destino.

Em **Pendências**, a lista mostra **Arquivo** e **Motivo**. Arraste a divisória abaixo da lista para ajustar o espaço do PDF. Acompanhe o progresso ao lado da lista. Ao usar **Revalidar e mover**, o resultado aparece nessa mesma tela.

Durante a prévia e o processamento, você pode usar o menu lateral sem interromper o lote. Para editar pendências, conferir transferências ou restaurar o banco, aguarde o término da operação. Mudanças na conexão ou na pasta de destino não afetam o lote em execução.

Na prévia ou no processamento, clique em **Interromper** e aguarde o fim do documento atual. Clique em **Continuar** para retomar do ponto em que parou ou em **Encerrar** para finalizar a operação. A pausa vale apenas enquanto o aplicativo estiver aberto.

Se o PDF for idêntico ao arquivado e o par de identificadores coincidir, confirme a substituição do registro apenas se quiser usar os dados da nova leitura na produtividade. **Sim** mantém os arquivos na origem e no destino e substitui a conclusão no banco local. **Não** mantém a conclusão anterior e encaminha a nova tentativa para revisão.

### Revisar pendências

1. Em **Pendências**, selecione uma ocorrência e aguarde a abertura do documento original.
2. Confira primeiro o **Modelo**. Se você trocar o modelo, o programa limpa os campos **Prontuário** e **Registro** para uma nova leitura.
3. Compare os dois números com o PDF. Digite somente algarismos, incluindo os zeros iniciais, ou deixe o campo vazio para o programa tentar ler novamente.
4. Confira o **Digitalizador**, a pessoa que digitalizou o documento. Se faltar um nome, abra **Digitalizadores**, digite o nome e clique em **Cadastrar**. Volte à pendência e selecione o nome correto. Quando disponível, **Salvar digitalizador** corrige apenas o nome associado ao registro e preserva o texto lido originalmente.
5. Quando tiver certeza dos dados, clique em **Revalidar e mover** e confira o destino. O programa verifica o arquivo original e consulta o atendimento novamente antes de arquivar.

### Separar prontuários misturados

A tela **Verificação** funciona sem conexão com o Firebird ou destino de arquivamento. **Processamento** não verifica mudanças de paciente. Para fazer essa conferência, use **Verificação** antes de selecionar o lote.

No Windows, marque **Desligar o computador ao terminar a verificação** antes de selecionar os PDFs ou durante a análise. Salve o trabalho dos outros programas. Se todos os PDFs forem verificados, mesmo com alertas, o aplicativo aguarda as outras operações e oferece 30 segundos para cancelar. Uma interrupção, uma seleção vazia ou uma falha de leitura cancela o desligamento. A opção vale para uma verificação e é independente da opção de Processamento.

Em cada página, o programa procura no terço superior os modelos de Internação, Radiologia, Hemodinâmica e Ambulatorial. Lê prontuário e registro nas posições do modelo identificado. Se faltar algum número ou o modelo não for reconhecido, tenta ler os campos pelos rótulos. Um campo ilegível ou ausente não indica, sozinho, mudança de paciente. O OCR pode falhar, especialmente em cabeçalhos sem rótulos ou girados.

1. Em **Verificação**, escolha **Selecionar PDFs** ou **Selecionar pasta**. Após a análise, dê dois cliques na linha com alerta para abrir o PDF. Use **Alertas salvos** para retomar a conferência após reiniciar. A primeira página suspeita abre no visualizador. Use **Ir para** para ver os outros avisos e confira também as páginas anteriores.
2. Se o PDF for de um só paciente, escolha **Descartar alerta**. O PDF fica na origem.
3. Para separar, ajuste **Inícios dos novos prontuários**. Informe a primeira página de cada novo prontuário, em ordem crescente, separando os números por vírgula. Por exemplo, em um PDF de 10 páginas, `3, 7` separa as páginas 1–2, 3–6 e 7–9. Cada parte recebe a página 10 uma única vez.
4. Confira se a última folha identifica apenas o digitalizador. Se houver dados clínicos nela, não confirme a divisão. Clique em **Confirmar cortes e dividir**, confira os números e confirme. Repita para cada PDF sinalizado.

As partes ficam na pasta de origem e herdam a data de digitalização. Por exemplo, ao dividir `arquivo.pdf`, o programa salva `arquivo-parte-001.pdf`, `arquivo-parte-002.pdf` e assim por diante. Ele move o original, sem alterar seu conteúdo, para a subpasta `Originais SAME`, criada se necessário. Se algum nome já existir, confira os arquivos antes de tentar novamente. Nenhum arquivo é sobrescrito.

Ao selecionar a pasta de origem em **Processamento** ou **Verificação**, a busca ignora a subpasta `Originais SAME`. Reserve esse nome para os originais. A verificação e a divisão não criam lotes ou pendências. Se houver interrupção, preserve as cópias e confira as partes antes de repetir. Não selecione arquivos de uma pasta `incompleto`.

### Excluir um digitalizador

Em **Digitalizadores**, selecione o nome na lista e clique em **Excluir digitalizador**. Confira o nome e confirme. A exclusão vale apenas para a linha selecionada. O nome sai do cadastro e das opções de novas correções. O histórico e os relatórios preservam os vínculos anteriores.

### Problemas comuns

| O que aconteceu | Como proceder |
| --- | --- |
| A conexão falhou | Confira a rede, a versão e os dados fornecidos pela equipe. Digite a senha de novo e clique em **Testar conexão**. Se a falha persistir, procure a equipe de informática. |
| O PDF está ausente ou alterado | Confira a pasta de origem. Se o arquivo mudou, selecione-o novamente em **Processamento** para uma nova leitura. |
| Dois PDFs têm o mesmo prontuário e registro | Para PDFs diferentes e validados, o primeiro mantém o nome padrão e os seguintes recebem `_02.pdf`, `_03.pdf` e assim por diante, inclusive em lotes posteriores. O programa pula sufixos ocupados. Cópias idênticas continuam sujeitas a revisão. |
| Já existe um arquivo com o mesmo nome no destino | Não apague nem substitua o arquivo existente. Peça ajuda para conferir as duas versões. |
| A rede caiu durante a movimentação | Restabeleça o acesso e use **Pendências → Conferir transferências**. O programa também faz essa conferência ao abrir. Se houver duas cópias, preserve ambas e peça ajuda antes de repetir a operação. |
| Não há resultados para exportar | Confira o período e o tipo em **Relatórios**. Em **Histórico**, veja se os documentos foram movidos. |

### Relatórios de produtividade

1. Abra **Relatórios** e escolha **Todo o período** ou **Personalizado**. No período personalizado, informe as datas inicial e final. As duas entram na contagem.
2. Em **Tipo**, escolha **Todos**, **Interno** ou **Externo**. Confira os totais de prontuários e páginas por digitalizador.
3. Com resultados na tela, clique em **Exportar PDF**. Escolha uma pasta protegida e um nome de arquivo novo. O relatório contém os nomes dos digitalizadores e os totais, sem identificação dos pacientes.

**Por que o total pode ser diferente do histórico?** O histórico registra cada tentativa. O relatório conta cada documento concluído uma única vez, com o nome corrigido quando houver. O período usa a data de criação do PDF de origem. Se ela faltar, o programa usa a data de processamento e indica quantos documentos precisaram dessa substituição.

### Atendimentos

1. Com o Firebird configurado, abra **Atendimentos**. Informe as datas inicial e final, escolha **Interno**, **Externo** ou **Todos** e clique em **Consultar**. O período inclui os dois dias e usa a data de internação para internos e de atendimento para externos.
2. Confira o total e o percentual de atendimentos digitalizados. Cada atendimento conta uma vez. **Digitalizado** indica arquivamento confirmado pelo aplicativo. **Em revisão** indica uma ocorrência aberta ou transferência incerta vinculada ao atendimento, sem arquivamento confirmado. **Pendente** indica que nenhuma dessas condições foi encontrada. Um documento sem atendimento confirmado no Firebird continua na tela **Pendências** sem alterar a contagem de revisões.
3. Busque pelo nome, registro ou prontuário e filtre pelo status. Esses filtros alteram apenas as linhas visíveis. **Exportar pendentes em PDF** inclui todos os pendentes do período e tipo consultados. **O PDF identifica pacientes.** Salve-o em pasta protegida com um nome novo.

O tipo começa sem seleção. Para pesquisar os dois tipos, escolha **Todos** explicitamente. Durante a consulta, você pode navegar pelas outras telas ou clicar em **Cancelar**. Mudar as datas ou o tipo também cancela a pesquisa. Clique em **Consultar** para buscar os novos resultados.

Use **Consultar** para atualizar os resultados. Se a consulta falhar, a tela limpa os totais e bloqueia a exportação. Confira a conexão e tente novamente. O acompanhamento considera apenas os arquivamentos registrados nesta base pelo aplicativo desde o início do uso da funcionalidade. Arquivos antigos em pastas não entram na comparação.

### Backup e restauração

#### 1. Como funcionam os backups

Cada arquivo `.bak` guarda o histórico local, os cadastros, as pendências e as configurações do banco no momento da cópia. **Os PDFs, a chave de recuperação e as credenciais do Firebird ficam fora do backup.** Combine com a equipe de informática como proteger a pasta dos documentos.

Em **Configurações → Backups**, clique em **Procurar** e escolha uma pasta protegida, de preferência em outro disco. Marque **Backup diário** se quiser cópias automáticas e clique em **Salvar configurações**.

- **Backup diário** cria uma cópia por dia com o programa aberto. Ao abrir o programa ou salvar as configurações, ele verifica se já fez a cópia do dia. Para cada pasta, o programa mantém os 30 backups automáticos mais recentes registrados neste computador.
- **Backup manual** cria uma cópia extra quando você clicar no botão, mesmo com o diário desativado. O programa preserva todas as cópias manuais e as que cria antes de uma restauração.

**Guarde a chave de recuperação.** Quem tem a chave e o backup pode ler o histórico. O programa criptografa os novos backups sem pedir senha. Após a primeira cópia, peça à equipe de informática que guarde uma cópia de `%LOCALAPPDATA%\Prontuarios\same-backup.key` em local protegido, separado dos backups e do computador. Sem a chave original, não é possível recuperar esses backups.

#### 2. Como restaurar um backup

A restauração faz o histórico voltar à data da cópia. Os PDFs permanecem onde estão. Documentos arquivados depois dessa data podem deixar de aparecer no histórico e no controle de duplicidade.

**Em outro computador**, peça à equipe de informática que coloque a chave original em `%LOCALAPPDATA%\Prontuarios` com o programa fechado. Não substitua uma chave existente. Backups antigos protegidos por senha exigem a senha original.

1. Aguarde o fim das operações e abra **Configurações → Backups**.
2. Clique em **Verificar cópia** e selecione o arquivo `.bak`. A verificação preserva o histórico atual. Se falhar, confira a chave ou a senha antiga, o acesso à pasta e o espaço disponível.
3. Quando aparecer **Cópia íntegra e compatível**, clique em **Restaurar**, selecione o mesmo arquivo e confirme. Antes da troca, o programa cria e verifica uma cópia do histórico atual na pasta do banco.
4. Após a reabertura, confira o histórico, as pendências, a pasta de destino e os PDFs arquivados desde a data da cópia. Resolva as diferenças antes de processar novos lotes. Confira a conexão e o agendamento diário.

---

## Guia técnico para programadores

| Tarefa | Referência |
| --- | --- |
| Alterar uma regra de negócio ou tratar uma exceção | [Requisitos e decisões](docs/REQUIREMENTS.md) |
| Localizar módulos e entender o fluxo de dados | [Arquitetura](docs/ARCHITECTURE.md) |
| Preparar uma alteração com o Codex | [Instruções do repositório](AGENTS.md) |
| Gerar, verificar ou homologar o instalador | [Distribuição e homologação no Windows](docs/HOMOLOGACAO.md) |

### Ambiente de desenvolvimento

Use Python 3.13 ou 3.14 e Git. Na raiz do repositório, crie o ambiente virtual.

```shell
python -m venv .venv
```

Ative-o com `.\.venv\Scripts\Activate.ps1` no PowerShell ou `source .venv/bin/activate` no Bash. Instale as dependências declaradas em [pyproject.toml](pyproject.toml) e configure os hooks locais.

```shell
python -m pip install --upgrade pip
python -m pip install -e ".[desktop]" --group dev
python -m pre_commit install
```

- **OCR** — Instale o Tesseract no PATH e confirme que `tesseract --list-langs` inclui `por`. No Ubuntu, os pacotes são `tesseract-ocr` e `tesseract-ocr-por`.
- **Firebird** — Para uma consulta manual, disponibilize uma biblioteca cliente compatível e use uma conta somente leitura na base de homologação. Informe `servidor:alias` ou `servidor/porta:alias` e a codificação indicada pela infraestrutura. Os testes automatizados simulam o servidor.
- **Privacidade** — Desenvolva com dados fictícios ou anonimizados. Nunca envie documentos, credenciais ou dados pessoais a agentes de IA ou serviços externos. Mantenha o banco, os temporários e a chave em volume protegido. O aplicativo não configura nem verifica a criptografia do volume.

### Executar e testar

Inicie a interface com `python -m prontuarios.main` ou `prontuarios`. O aplicativo usa a pasta de dados locais do Qt com o identificador `Prontuarios`. Para testes manuais, use uma conta de homologação separada da instalação operacional.

```shell
python -m pre_commit run --all-files
git diff --check
```

Os [hooks locais](.pre-commit-config.yaml) executam Ruff, verificação de formatação, Mypy e Pytest. Use `python -m pytest -rs` para consultar os motivos dos testes ignorados. O [fluxo de qualidade](.github/workflows/ci.yml) verifica o projeto no Windows e executa testes de OCR no Ubuntu. A CI não acessa a rede hospitalar.

### Diagnóstico e recuperação

- O histórico fica em `historico.sqlite`. O catálogo `historico.backups.sqlite` mantém o agendamento e a rotação independentemente da restauração. O prazo de retenção permite apenas a prévia de expiração em `LocalStore.expired_attempts`.
- Se o banco impedir a abertura, feche o programa e preserve o SQLite, seus arquivos auxiliares, o catálogo e a chave em local protegido. Em uma instalação limpa, reponha a chave original ao lado do banco antes de abrir o programa, sem sobrescrever outra chave. Siga o procedimento de [restauração](#backup-e-restauração).
- Para conferir a instalação ou investigar divergência entre versões, consulte a [autoverificação no Windows](docs/HOMOLOGACAO.md#verificar-o-instalador).

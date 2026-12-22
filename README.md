# SAME digital

O **SAME digital** lê PDFs digitalizados, confere os números de prontuário e registro no sistema do hospital e organiza os documentos em pastas. Também mostra o que precisa de revisão e gera relatórios de produtividade.

> **Versão 0.1.1 para testes. Use apenas dados fictícios.** A equipe ainda precisa validar o programa no Windows e na rede do hospital. Não use prontuários reais.

| O que você quer fazer? | Onde começar |
| --- | --- |
| Instalar e usar o programa | [Guia do usuário](#guia-do-usuário) |
| Preparar o trabalho de hoje | [Ao abrir o programa](#ao-abrir-o-programa) |
| Arquivar documentos | [Processar um lote](#processar-um-lote) |
| Corrigir uma leitura ou resolver uma falha | [Revisar pendências](#revisar-pendências) · [Problemas comuns](#problemas-comuns) |
| Consultar totais e gerar um PDF | [Relatórios de produtividade](#relatórios-de-produtividade) |
| Proteger ou recuperar o histórico | [Backup e restauração](#backup-e-restauração) |
| Desenvolver, testar ou gerar o instalador | [Guia técnico para programadores](#guia-técnico-para-programadores) |

## Guia do usuário

### Primeiro acesso

1. Peça à equipe de informática as pastas e os dados de acesso ao banco de testes do hospital. Se precisar instalar o programa, solicite também o instalador aprovado para Windows 64 bits.
2. Abra **SAME digital** pelo atalho criado automaticamente na área de trabalho ou pelo menu **Iniciar**. Se o programa ainda não estiver instalado, execute `SAME-digital-0.1.1-windows-x64.exe` e escolha a pasta de instalação. Aceite a sugestão ou use **Procurar** para selecionar uma pasta exclusiva do aplicativo com permissão de escrita. Se o Windows bloquear a instalação, fale com a equipe de informática.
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

**Ativar o backup diário**

Em **Configurações → Backups**, escolha a pasta protegida indicada pela equipe, mantenha **Backup diário** marcado e clique em **Salvar configurações**. Confira a data do último automático. Para criar uma cópia avulsa, use **Backup manual**. O botão **Instruções de backup** explica como guardar a chave, verificar uma cópia e restaurar o histórico.

**Guarde a chave de recuperação.** Após a primeira cópia, peça à informática que copie `%LOCALAPPDATA%\Prontuarios\same-backup.key` para um local protegido, separado dos backups e do computador. Quem tiver a chave e a cópia poderá ler o histórico. Sem a chave original, as novas cópias não poderão ser recuperadas. Para cópias antigas protegidas por senha, guarde a senha original.

### Processar um lote

Um lote é o conjunto de PDFs que você seleciona de uma vez. Para o primeiro teste, comece com uma cópia de um PDF fictício.

1. Abra **Processamento**. Em **Modelo da primeira página**, deixe **Identificação automática** para arquivos de modelos diferentes. Se todos seguirem o mesmo modelo, você também pode escolhê-lo na lista.
2. Clique em **Selecionar PDFs** para escolher arquivos individuais ou em **Selecionar pasta** para incluir também os PDFs das subpastas.
3. Aguarde a prévia e confira os arquivos e os números lidos. Até aqui, os PDFs permanecem na origem.
4. Clique em **Processar lote**. Na janela **Confirmar movimentação**, confira a quantidade de documentos e a pasta de destino antes de confirmar.

   > **Ao confirmar, você autoriza a movimentação.** Para cada documento aprovado, o programa confere a cópia no destino antes de remover o PDF da origem. Se a pasta estiver errada, escolha **Não** e corrija a configuração.

5. Acompanhe o resultado na tabela. Em **Histórico**, confira cada tentativa. O resultado **Movido** indica que o documento foi arquivado. Abra **Pendências** para revisar os demais casos.

O programa consulta o atendimento para definir se o documento é interno ou externo. Ele organiza as pastas por tipo, ano e mês da internação ou do atendimento. Por exemplo, um atendimento externo de 9 de abril de 2025 fica em `externo\2025\4` dentro da pasta de destino.

Em **Pendências**, a lista mostra **Arquivo** e **Motivo**. Arraste a divisória abaixo da lista para ajustar o espaço do PDF. Acompanhe o progresso ao lado da lista. Ao usar **Revalidar e mover**, o resultado aparece nessa mesma tela.

Durante a prévia e o processamento, você pode usar o menu lateral sem interromper o lote. Para editar pendências, conferir transferências ou restaurar o banco, aguarde o término da operação. Mudanças na conexão ou na pasta de destino não afetam o lote em execução.

Na prévia ou no processamento, clique em **Interromper** e aguarde o fim do documento atual. Clique em **Continuar** para retomar do ponto em que parou ou em **Encerrar** para finalizar a operação. A pausa vale apenas enquanto o aplicativo estiver aberto.

Se o PDF já estiver arquivado, confirme a substituição do registro apenas se quiser usar os dados da nova leitura na produtividade. **Sim** mantém os arquivos na origem e no destino e substitui a conclusão no banco local. **Não** mantém a conclusão anterior e encaminha a nova tentativa para revisão.

### Revisar pendências

1. Em **Pendências**, selecione uma ocorrência e aguarde a abertura do documento original.
2. Confira primeiro o **Modelo**. Se você trocar o modelo, o programa limpa os campos **Prontuário** e **Registro** para uma nova leitura.
3. Compare os dois números com o PDF. Digite somente algarismos, incluindo os zeros iniciais, ou deixe o campo vazio para o programa tentar ler novamente.
4. Confira o **Digitalizador**, a pessoa que digitalizou o documento. Se faltar um nome, abra **Digitalizadores**, digite o nome e clique em **Cadastrar**. Volte à pendência e selecione o nome correto. Quando disponível, **Salvar digitalizador** corrige apenas o nome associado ao registro e preserva o texto lido originalmente.
5. Quando tiver certeza dos dados, clique em **Revalidar e mover** e confira o destino. O programa verifica o arquivo original e consulta o atendimento novamente antes de arquivar.

### Excluir um digitalizador

Em **Digitalizadores**, selecione o nome na lista e clique em **Excluir digitalizador**. Confira o nome e confirme. A exclusão vale apenas para a linha selecionada. O nome sai do cadastro e das opções de novas correções. O histórico e os relatórios preservam os vínculos anteriores.

### Problemas comuns

| O que aconteceu | Como proceder |
| --- | --- |
| A conexão falhou | Confira a rede, a versão e os dados fornecidos pela equipe. Digite a senha de novo e clique em **Testar conexão**. Se a falha persistir, procure a equipe de informática. |
| O PDF está ausente ou alterado | Confira a pasta de origem. Se o arquivo mudou, selecione-o novamente em **Processamento** para uma nova leitura. |
| Dois PDFs têm o mesmo prontuário e registro | Compare os documentos antes de decidir qual revalidar. Se um já estiver arquivado, preserve-o e revise o novo. Cópias idênticas também são preservadas. |
| Já existe um arquivo com o mesmo nome no destino | Não apague nem substitua o arquivo existente. Peça ajuda para conferir as duas versões. |
| A rede caiu durante a movimentação | Restabeleça o acesso e use **Pendências → Conferir transferências**. O programa também faz essa conferência ao abrir. Se houver duas cópias, preserve ambas e peça ajuda antes de repetir a operação. |
| Não há resultados para exportar | Confira o período e o tipo em **Relatórios**. Em **Histórico**, veja se os documentos foram movidos. |

### Relatórios de produtividade

1. Abra **Relatórios** e escolha **Todo o período** ou **Personalizado**. No período personalizado, informe as datas inicial e final. As duas entram na contagem.
2. Em **Tipo**, escolha **Todos**, **Interno** ou **Externo**. Confira os totais de prontuários e páginas por digitalizador.
3. Com resultados na tela, clique em **Exportar PDF**. Escolha uma pasta protegida e um nome de arquivo novo. O relatório contém os nomes dos digitalizadores e os totais, sem identificação dos pacientes.

**Por que o total pode ser diferente do histórico?** O histórico registra cada tentativa. O relatório conta cada documento concluído uma única vez, com o nome corrigido quando houver. O período usa a data de criação do PDF de origem. Se ela faltar, o programa usa a data de processamento e indica quantos documentos precisaram dessa substituição.

### Backup e restauração

#### 1. Como funcionam os backups

Cada arquivo `.bak` guarda o histórico local, os cadastros, as pendências e as configurações do banco no momento da cópia. **Os PDFs ficam fora do backup.** Combine com a equipe de informática como proteger a pasta dos documentos.

Em **Configurações → Backups**, clique em **Procurar** e escolha uma pasta protegida, de preferência em outro disco. Marque **Backup diário** se quiser cópias automáticas e clique em **Salvar configurações**.

- **Backup diário** cria uma cópia por dia com o programa aberto. Ao abrir o programa ou salvar as configurações, ele verifica se já fez a cópia do dia. Para cada pasta, o programa mantém os 30 backups automáticos mais recentes registrados neste computador.
- **Backup manual** cria uma cópia extra quando você clicar no botão, mesmo com o diário desativado. O programa preserva todas as cópias manuais e as que cria antes de uma restauração.

**Guarde a chave de recuperação.** O programa criptografa os novos backups sem pedir senha. Após a primeira cópia, peça à equipe de informática que guarde uma cópia de `%LOCALAPPDATA%\Prontuarios\same-backup.key` em local protegido, separado dos backups e do computador. Sem a chave original, não é possível recuperar esses backups.

#### 2. Como restaurar um backup

A restauração faz o histórico voltar à data da cópia. Os PDFs permanecem onde estão. Documentos arquivados depois dessa data podem deixar de aparecer no histórico e no controle de duplicidade.

**Em outro computador**, peça à equipe de informática que coloque a chave original em `%LOCALAPPDATA%\Prontuarios` com o programa fechado. Não substitua uma chave existente. Backups antigos protegidos por senha exigem a senha original.

1. Aguarde o fim das operações e abra **Configurações → Backups**.
2. Clique em **Verificar cópia** e selecione o arquivo `.bak`. A verificação preserva o histórico atual. Se falhar, confira a chave ou a senha antiga, o acesso à pasta e o espaço disponível.
3. Quando aparecer **Cópia íntegra e compatível**, clique em **Restaurar**, selecione o mesmo arquivo e confirme. Antes da troca, o programa cria e verifica uma cópia do histórico atual na pasta do banco.
4. Após a reabertura, confira o histórico, as pendências, a pasta de destino e os PDFs arquivados desde a data da cópia. Resolva as diferenças antes de processar novos lotes. Confira a conexão e o agendamento diário.

---

## Guia técnico para programadores

A aplicação é um monólito modular em Python e PySide6. O processamento é local. A rede interna atende às consultas ao Firebird e ao acesso às pastas do hospital.

| Diretório | Responsabilidade |
| --- | --- |
| [domain](src/prontuarios/domain/) | Modelos de leitura, classificação e datas |
| [application](src/prontuarios/application/) | Casos de uso, lotes, validação, arquivamento e relatórios |
| [infrastructure](src/prontuarios/infrastructure/) | PDF, OCR, Firebird, SQLite, transferência e backup |
| [presentation](src/prontuarios/presentation/) | Telas e tarefas em segundo plano com Qt |
| [main.py](src/prontuarios/main.py) | Inicialização, bloqueio da instância e reabertura após restauração |
| [installer](installer/) | Montagem do pacote Windows, dependências e verificação offline |

### Ambiente de desenvolvimento

Use Git e Python 3.13 ou 3.14. As dependências estão em [pyproject.toml](pyproject.toml). O núcleo usa apenas a biblioteca padrão. No PowerShell, na raiz do repositório, prepare o ambiente e execute as verificações com os comandos abaixo.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[desktop]" --group dev
python -m pre_commit install
python -m pre_commit run --all-files
```

Mantenha o ambiente virtual ativo ao criar commits. Os hooks locais executam Ruff, conferência de formatação, Mypy e Pytest. Para rodar apenas os testes, use `python -m pytest`. O GitHub Actions foi configurado para executar as mesmas verificações no Windows em pushes e pull requests.

### Executar a aplicação

Com o ambiente virtual ativo, inicie a interface pelo terminal.

```powershell
prontuarios
```

Também é possível executar `python -m prontuarios.main`. O aplicativo cria `historico.sqlite` na pasta de dados locais do aplicativo indicada pelo Qt.

### Leitura de PDFs em Python

Após a instalação, use `read_selection` com uma lista de caminhos para PDFs ou pastas. O exemplo percorre uma pasta de testes sintéticos.

```python
from pathlib import Path
from prontuarios.infrastructure.pdf import PdfError, read_selection

for result in read_selection([Path("amostras")]):
    if isinstance(result, PdfError):
        print(result.reason)
    else:
        print(result.page_count, result.first_page.width, result.last_page.height)
```

A busca percorre subpastas sem seguir links simbólicos ou junções encontrados na árvore. Cada resultado identifica o arquivo em `path`. Consuma um resultado por vez para evitar acumular imagens na memória.

### OCR local

Instale localmente Tesseract com os dados de português e disponibilize o executável no PATH. Confira se `tesseract --list-langs` inclui `por`. Execute `python -m pytest tests/integration/test_tesseract.py -v` para testar o mecanismo com modelos sintéticos. Sem o executável, esses testes são pulados. A CI inclui uma execução dedicada no Ubuntu.

A função `prontuarios.infrastructure.ocr.extract` recebe um `PdfReading` e usa por padrão os quatro modelos preliminares de `domain.templates`. Uma sequência de modelos pode ser fornecida explicitamente. Para correção manual, informe `manual_template` e, se necessário, `manual_turns` em quartos de volta anti-horários. Não há modelos hospitalares homologados. Os exemplos de coordenadas em testes são exclusivamente fictícios.

### Consulta ao Firebird

Em **Configurações → Geral → Conexão com o Firebird**, escolha a versão do **servidor**. O instalador 0.1.1 inclui os dois drivers e o cliente nativo 5.0.4 x64. Quem executa pelo código-fonte deve atualizar o ambiente com `python -m pip install -e ".[desktop]" --group dev` e disponibilizar uma biblioteca cliente compatível.

| Servidor | Opção na tela | Driver Python |
| --- | --- | --- |
| Hospital, 2.0.5, e demais 2.x a partir dessa versão | Firebird 2.x (a partir do 2.0.5), padrão inicial | FDB 2.0.4 |
| 3, 4 e 5 | Firebird 3 ou superior | firebird-driver 2.1.2 |

Informe o banco no formato `servidor:alias` ou `servidor/porta:alias`. A codificação é opcional. Se o administrador indicar uma, informe o nome Firebird, como `WIN1252` ou `UTF8`. Confira acentos na homologação. Editar a conexão exige novo teste. Fora do Windows, os parâmetros ficam na memória da sessão. O aplicativo não repete o login com outro driver.

Use somente uma conta de leitura e uma base de homologação com dados fictícios. **O Firebird 2.x usa autenticação legada sem criptografia nativa do tráfego.** Restrinja o acesso a uma conexão protegida e aprovada pela equipe de infraestrutura. Consulte a [referência de autenticação do Firebird](https://firebirdsql.org/docs/html/en/refdocs/fbconf/firebird-configuration-reference.html). Os testes automatizados simulam a conexão.

O exemplo abaixo usa a seleção padrão do hospital. Para Firebird 3 ou superior, passe também `legacy=False` a `FirebirdSource`. A função recebe a extração de OCR e os parâmetros de conexão em memória. Não grave credenciais no repositório. O retorno é um atendimento validado ou um motivo de falha. As pendências de OCR, como ausência de digitalizador, continuam válidas mesmo quando a consulta encontra um atendimento.

```python
from prontuarios.application.lookup import Encounter, LookupIssue, lookup_encounter
from prontuarios.domain.ocr import Extraction
from prontuarios.infrastructure.firebird import FirebirdSource


def consultar(
    extracao: Extraction, banco: str, usuario: str, senha: str, charset: str
) -> Encounter | LookupIssue:
    origem = FirebirdSource(banco, usuario, senha, charset)
    return lookup_encounter(extracao, origem)
```

### Renomeação e movimentação

Use `prontuarios.application.filing.destination_path(atendimento, raiz)` para calcular o caminho sem alterar arquivos. Para um atendimento externo fictício sem CPF, o caminho relativo pode ser o seguinte.

```text
externo/2025/4/PACIENTE TESTE_SEM-CPF_2025-04-09_123_456_PLANO TESTE.pdf
```

A operação `prontuarios.infrastructure.transfer.move_pdf(leitura, atendimento, raiz)` recebe um `PdfReading`, um `Encounter` já validado para o documento e um `Path`. **No sucesso, a operação remove o arquivo da origem** após verificar os hashes. Use apenas cópias sintéticas para testes. Rode `python -m pytest tests/integration/test_transfer.py` para testar em pastas temporárias.

Somente `MOVED` indica movimentação concluída. `SAME_FILE` e `CONFLICT` preservam os arquivos existentes. Em `CHECK_DESTINATION`, confira as duas localizações antes de repetir a operação. Para registrar a operação no banco local, use o método `LocalStore.transfer` descrito abaixo.

### Persistência local

A persistência usa SQLite da biblioteca padrão. O banco e os arquivos temporários locais exigem um volume protegido com acesso restrito. A aplicação não configura nem verifica a criptografia desse volume. Os testes de persistência rodam com `python -m pytest tests/integration/test_storage.py`.

O exemplo cria e reabre um banco temporário de teste.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from prontuarios.infrastructure.storage import open_store

with TemporaryDirectory() as folder:
    db = Path(folder) / "teste.sqlite"
    with open_store(db) as store:
        batch = store.start_batch()
        store.add_operator("ANA TESTE")
        store.finish_batch(batch)
    with open_store(db) as store:
        assert len(store.batches()) == 1
        assert store.settings()["retention_days"] is None
```

Use `save_attempt` para registrar uma tentativa e `transfer` para mover um documento validado com registro da operação. Ao reabrir o banco, `issues()` recupera pendências e erros abertos. Consulte também `transfers_to_check()` antes de repetir transferências. O método `reconcile()` verifica as operações interrompidas. A orquestração fica em `application.batch.BatchProcessor`.

A limpeza está desativada. Configurar um prazo em dias permite consultar `expired_attempts` sem remover registros, identificadores ou PDFs.

### Recuperação e retenção

O arquivo `historico.sqlite` contém o histórico. O catálogo `historico.backups.sqlite` controla o agendamento e a rotação por pasta. O temporizador verifica o dia local a cada minuto enquanto o programa está aberto. Use uma pasta protegida em outro disco para os backups.

Antes da restauração, encerre as operações e feche outros programas que acessem o banco. O aplicativo valida a cópia em área separada, cria e verifica `prontuarios-anterior-*.bak` junto ao banco com a chave local e só então substitui o histórico. Uma falha de validação impede a troca. O catálogo permanece separado.

Se o banco estiver ilegível e impedir a abertura, preserve o SQLite, seus arquivos auxiliares e o catálogo em local protegido, com o aplicativo fechado. Em uma instalação com banco novo, reponha a chave original ao lado do banco antes de abrir o aplicativo, sem sobrescrever outra chave. Depois, siga o procedimento de [restauração](#backup-e-restauração). Confira as movimentações posteriores à cópia antes de liberar novos lotes.

### Distribuição e verificação no Windows

O instalador fica em `dist/` após a compilação local ou no artefato do fluxo de distribuição. O [roteiro de homologação](docs/HOMOLOGACAO.md) detalha a compilação com NSIS, o fluxo manual **Instalador de homologação** no GitHub Actions e os ensaios de rede. A instalação é por usuário e sugere a última pasta registrada ou, no primeiro uso, `%LOCALAPPDATA%\Programs\Prontuarios`. A versão de teste não tem assinatura digital.

Antes da instalação, compare o SHA-256 do executável com o valor da versão obtido por um canal confiável. Execute o comando na pasta que contém o instalador.

```powershell
Get-FileHash .\SAME-digital-0.1.1-windows-x64.exe -Algorithm SHA256
```

Após instalar, execute a autoverificação no PowerShell. Ela usa arquivos sintéticos temporários e carrega as duas APIs do cliente Firebird sem consultar o servidor. Confira a mensagem de sucesso e o código de saída zero.

```powershell
$chave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Prontuarios'
$pasta = Get-ItemPropertyValue -Path $chave -Name InstallLocation
& "$pasta\app\python.exe" -B -m iniciar --verificar
$LASTEXITCODE
```

Ainda é necessário homologar a instalação em Windows limpo, a proteção do volume, o acesso ao servidor de testes e a movimentação na unidade mapeada, inclusive após desconexão.

### Como revisar o projeto

1. Consulte o [contexto original](PROJECT_CONTEXT.md) e as [instruções de desenvolvimento](AGENTS.md).
2. Confira os [requisitos e as decisões pendentes](docs/REQUIREMENTS.md), em especial o tratamento de duplicidades e a retenção de identificadores.
3. Avalie a [arquitetura proposta](docs/ARCHITECTURE.md) e os mecanismos de recuperação de falhas.
4. Revise o [plano incremental](docs/ROADMAP.md) e os critérios de aceitação das próximas etapas.

### Privacidade

Use dados fictícios ou anonimizados no desenvolvimento e apenas dados sintéticos nos testes automatizados. Não envie dados reais, credenciais ou documentos médicos a agentes de IA ou serviços externos. Mantenha prontuários, bancos locais, backups e segredos fora do repositório.

# Arquitetura proposta

O [contexto](../PROJECT_CONTEXT.md) define um monólito modular em Python. Uma estação e um processo local permitem coordenar o lote sem servidor web, API REST ou microsserviços. A estrutura abaixo é uma proposta para criação gradual conforme o [plano](ROADMAP.md).

## Estrutura e dependências

```text
pyproject.toml
.pre-commit-config.yaml
.github/workflows/
installer/
src/prontuarios/
    domain/
    application/
    infrastructure/
    presentation/
    main.py
tests/
    unit/
    integration/
    fixtures/
docs/
```

| Módulo | Responsabilidade | Dependências internas |
| --- | --- | --- |
| domain | Identificadores, dados de atendimento, validações, escolha de datas, nomes, conflitos e decisões de revisão | Nenhuma |
| application | Coordenar documento, lote, revisão, histórico, relatórios e recuperação. Definir contratos mínimos para operações externas à medida que surgirem | domain |
| infrastructure | Implementar leitura de PDF, OCR, consulta Firebird, arquivos, SQLite, exportação e backup | application e domain |
| presentation | Apresentar dados no PySide6, receber comandos e exibir progresso | application e tipos do domain quando necessários |
| main.py | Instanciar adaptadores e iniciar a interface | Demais módulos |

O núcleo reúne domain e application. Testes devem poder acioná-lo com dados em memória sem importar Qt, abrir conexões ou instalar Tesseract. A interface não executa SQL nem decide a classificação. Criar módulos apenas na etapa em que forem usados.

## Fluxo de processamento

1. Enumerar entradas, calcular SHA-256 e contar páginas. Renderizar primeira e última páginas para OCR. Aplicar correções somente às imagens de trabalho. Se houver uma página, reutilizar a imagem para as duas leituras.
2. Selecionar o template, extrair campos e preservar o nome lido independentemente da pontuação. Separar a data de processamento da data lida e registrar a origem da data efetiva do relatório.
3. Consultar o Firebird com o par de identificadores. Validar o retorno antes de construir o caminho com a data clínica correta. Tratar falha de conexão separadamente de consulta sem resultado.
4. Comparar hash, par de identificadores e caminho com o lote e os registros disponíveis. Preparar o lote antes de mover arquivos permite detectar conflitos entre itens ainda na origem.
5. Registrar pendência, erro ou resultado da movimentação por tentativa. Para correções, conferir se o arquivo continua igual e repetir as validações afetadas, inclusive nova consulta se os identificadores mudarem.
6. Executar o lote sequencialmente em um trabalhador separado da interface. Comunicar progresso por sinais do Qt e consultar o pedido de parada entre documentos, inclusive na preparação. Evitar compartilhar conexões SQLite entre threads.

## Integridade e recuperação propostas

SQLite e o compartilhamento de rede não participam de uma transação única. Para D8, o método LocalStore.transfer registra no SQLite a intenção com origem, hash e destino antes da cópia. Não manter uma transação aberta durante a operação de rede.

- Copiar para um arquivo temporário exclusivo na pasta de destino. Fechar, reler e comparar SHA-256. Publicar com operação que falhe se o nome já existir, inclusive se a colisão surgir durante a cópia. Validar essa garantia na unidade mapeada.
- Conferir o destino final, registrar a confirmação local e verificar a identidade da origem antes de removê-la. Registrar a conclusão. Se a origem tiver mudado, preservar o arquivo e sinalizar a divergência.
- Em falha ou reinício, comparar o registro da operação com os arquivos existentes. Preservar a origem em caso de dúvida. Uma cópia publicada sem confirmação ou uma remoção malsucedida exige reconciliação antes de repetir a operação ou contabilizá-la. Não deduzir autorização para excluir uma cópia apenas pela igualdade de hash.

## Dados e proteção

Separar conceitualmente lotes, tentativas de processamento, documentos, pendências, digitalizadores e configurações. Isso permite guardar falhas e repetições sem somar cada tentativa aos indicadores. Manter a política dos identificadores independente da limpeza do histórico até decidir D5. Não armazenar PDFs no histórico proposto.

Guardar apenas referências a segredos nas configurações. Avaliar proteção de credenciais pelo Windows e validar separadamente a criptografia do banco e das cópias com o hospital. Restringir arquivos temporários e evitar registrar imagens, texto de OCR, parâmetros SQL ou caminhos pessoais em logs. Para restauração, validar a cópia em área separada e preservar o banco anterior até conferir a recuperação.

## Tecnologias por etapa

Na etapa 1, o núcleo usa a biblioteca padrão e requer Python 3.13 ou superior. O grupo dev do pyproject.toml fixa as versões de Ruff, Mypy, Pytest e pre-commit. O GitHub Actions está configurado para Windows com Python 3.13 e 3.14. Reavaliar a compatibilidade ao incluir dependências nativas.

O caso de uso `resolve_processing_dates` recebe um `ClinicalRecord` e as datas de digitalização e processamento. A ausência da data clínica exigida pelo tipo gera `ValueError`, sem recorrer à outra data. O resultado imutável preserva a leitura original, inclusive quando ausente. O indicador `used_processing_date` deriva dessa ausência e permanece em memória nesta etapa.

Na etapa 2, o adaptador `infrastructure.pdf` usa pypdfium2 5.15.2 para renderização local. A versão 2.2 do PyMuPDF avaliada inclui dependências de análise de layout desnecessárias nesta etapa. Os metadados do pypdfium2 indicam BSD-3-Clause, Apache-2.0 e licenças de componentes incluídos. Conferir os avisos de redistribuição do PDFium e de terceiros antes de empacotar.

A leitura usa os mesmos bytes em memória para SHA-256 e renderização. Cada imagem contém largura, altura e bytes RGB em escala 2 (144 dpi para unidades padrão). Em PDFs de uma página, os dois campos referenciam a mesma imagem. A escala é uma escolha técnica para leitura e poderá ser reavaliada na etapa de OCR. O leitor não interpreta o conteúdo nem elimina arquivos de hash igual.

A interface usa PySide6 com os módulos Essentials e PDF. A distribuição usa o Python incorporável e NSIS conforme a etapa 11. Antes de adotar cada dependência, verificar compatibilidade, manutenção, licença e condições de redistribuição, inclusive dos componentes nativos.

## OCR local em desenvolvimento

O adaptador usa NumPy e OpenCV sem interface para filtrar ruído, binarizar por Otsu e estimar inclinações de até cinco graus pela concentração de pixels nas linhas. Testa as quatro orientações de cada página e duas escalas para localizar o título configurado. A página final tem título próprio configurável. Essa estratégia precisa ser conferida nos modelos aprovados.

Cada template contém regiões relativas às dimensões da página alinhada. O Tesseract recebe PNG pela entrada padrão e devolve TSV em português sem salvar recortes. A leitura conserva texto e menor pontuação das palavras por campo. As pontuações são informativas.

A lista `review_fields` indica ausência ou ambiguidade do modelo, identificadores ausentes ou não numéricos e digitalizador ausente. Lista vazia não autoriza processamento automático. A validação dos números exige que o Firebird confirme o par para o mesmo atendimento, inclusive com baixa confiança. Uma falha do executável gera `OcrError` sem expor a saída do processo.

Os quatro modelos de `domain.templates` usam o mesmo recorte de cabeçalho. A variação de Radiologia exige o título do centro de diagnóstico e os rótulos de prontuário e registro na posição alternativa. A seleção manual permite verificar os rótulos diretamente. Os modelos com identificadores compactos preservam os tons de cinza, isolam a linha, separam o rótulo do número e ampliam o recorte. Quando a primeira leitura não é numérica, o leitor tenta outra vez com os tons originais do recorte.

Na folha final compartilhada, o leitor remove pequenas manchas e procura uma única linha com o prefixo esperado na região do digitalizador. A identificação por linha no TSV evita incluir o setor no nome. O leitor valida e remove o prefixo “DOCUMENTO DIGITALIZADO POR” antes de calcular a menor pontuação das palavras do nome. A data de digitalização vem do arquivo aberto na origem, no fuso local da estação. No Windows o leitor usa `st_birthtime`. Em Linux, quando necessário, consulta o GNU stat no mesmo descritor. Se a criação estiver indisponível, RF07 mantém a substituição registrada pela data de processamento. Uma cópia anterior à entrada pode alterar a data de criação.

### Correção do nome por SQL local

O método `operator_candidates("MAR%")` localiza candidatos por LIKE parametrizado. O prefixo pode incluir outros nomes. O método `correct_operator` recebe os identificadores das tentativas conferidas e o identificador do digitalizador cadastrado. Uma única transação atualiza os vínculos selecionados. A visão `history` apresenta o nome corrigido em `operator_name` e mantém o texto lido em `ocr_operator`. O Firebird permanece somente leitura.

## Consulta de atendimento

O caso de uso `application.lookup.lookup_encounter` recebe a extração e uma fonte que implementa `EncounterSource`. Pares incompletos ou não numéricos não chegam ao banco. A confiança do OCR não impede consultar um par numérico. A aplicação compara os dois valores retornados com os lidos, preservando zeros à esquerda e retirando espaços externos do retorno. Divergências exigem revisão até confirmar os tipos das colunas.

O adaptador `infrastructure.firebird.FirebirdSource` seleciona uma única API conforme a versão informada na sessão. Os extras `firebird` e `desktop` incluem os dois drivers.

- Para 2.x a partir do 2.0.5, o padrão `legacy=True` usa [FDB 2.0.4](https://pypi.org/project/fdb/2.0.4/) (MIT). A manutenção é limitada e a descrição da distribuição enfatiza o Firebird 2.5. A compatibilidade com 2.0.5 foi exercitada com o cliente 5.0.4 e um servidor temporário dessa versão antiga. O TPB combina leitura, espera e concorrência para isolamento SNAPSHOT.
- Para 3 ou superior, `legacy=False` usa [firebird-driver 2.1.2](https://pypi.org/project/firebird-driver/2.1.2/) (MIT). A API configura SNAPSHOT com acesso READ. Não há tentativa automática de outro driver em caso de falha.

O cliente nativo é uma dependência separada. Os parâmetros da conexão são recebidos em memória. O adaptador abre uma transação SNAPSHOT somente leitura, usa as duas consultas na mesma visão do banco e encerra com rollback. A conta também deve possuir somente permissões de leitura.

- As consultas em RICADINT e RECADATE mantêm as junções fornecidas e recebem prontuário e registro por parâmetros posicionais. Ambas verificam o prontuário do atendimento e retornam o prontuário do paciente para conferência.
- A projeção elimina o alias duplicado e omite filiação, nascimento, identidade e remessa. Preserva nome, CPF opcional, identificadores, código e nome do convênio. O nome do arquivo usa CONV.nome.
- Apenas `CA.tp_atendimento` define o tipo. I usa `CA.data_hora_entrada` como internação e E como atendimento. Um tipo desconhecido ou data ausente gera inconsistência.
- Duas linhas já bastam para detectar ambiguidade. Cada consulta lê até duas. Múltiplas linhas, inclusive repetidas pela junção com FCCTAEXT, exigem revisão. Essa junção também pode excluir atendimentos sem matrícula correspondente. Confirmar sua cardinalidade na homologação.
- Falha de conexão ou execução invalida o resultado parcial. A aplicação distingue indisponibilidade, ausência de resultado, ambiguidade, inconsistência e entrada inválida. Não registra credenciais ou resultados em logs.
- O adaptador interpreta o código GDS primário do FDB e os códigos GDS do firebird-driver. O teste de conexão mostra uma mensagem fixa por categoria e omite o texto da exceção. Os lotes continuam tratando a falha como indisponibilidade.

## Transferência individual da etapa 5

`application.filing.destination_path` calcula o destino sem acessar o disco. Usa a data clínica definida no domínio, inclusive para ano e mês. Nomes longos demais e campos obrigatórios vazios interrompem a operação. CPF informado sem qualquer dígito é inválido. Nenhum campo sofre truncamento.

`infrastructure.transfer.move_pdf` recebe uma leitura de PDF, o atendimento correspondente e a pasta raiz. A validação de pendências e duplicidades entre documentos cabe ao processador de lotes. Este componente opera sobre um único arquivo previamente validado.

1. Conferir a origem, detectar conflito ou mesmo arquivo e criar os diretórios faltantes.
2. Copiar em blocos para um temporário exclusivo na pasta final. Descarregar os buffers com flush e fsync, fechar e comparar o SHA-256 do temporário com o da leitura original.
3. Publicar sem substituição. No Windows usar rename no mesmo diretório. No Linux criar um link físico para o temporário e remover o nome temporário. Se o sistema de arquivos não suportar a operação, interromper sem tentar sobrescrever.
4. Reler destino e origem, conferir hashes, identidade, tamanho e data de modificação antes de remover a origem. O código não bloqueia outros processos. Evitar alterações concorrentes durante a transferência. A verificação e a remoção não constituem uma transação entre volumes.
5. Se a publicação ficar incerta, uma verificação final falhar ou a remoção for recusada, devolver CHECK_DESTINATION e não desfazer a publicação. Uma interrupção pode deixar temporários ou duas cópias. O registro persistente e a reconciliação pertencem às etapas 6 e 7.

## Persistência SQLite da etapa 6

`open_store` abre uma conexão por contexto, habilita chaves estrangeiras e sincronização FULL e inicializa o esquema versão 1 em banco vazio. Cada método de escrita possui sua transação. O arquivo deve ficar em pasta local restrita. Novos bancos em POSIX são criados com permissão 0600. D7 exige volume protegido e validação das permissões no Windows. Não usar dados reais.

| Tabela | Conteúdo |
| --- | --- |
| batches | Início e encerramento em UTC |
| attempts | Histórico por tentativa, origem, SHA-256, páginas, datas, OCR, confiança e dados do atendimento |
| operators | Cadastro manual para correção do nome |
| issues | Pendências, erros e instante de resolução |
| transfers | Intenção, destino, verificação e resultado da movimentação |
| completed | Hash único por conclusão e par prontuário/registro para detectar repetições |
| settings | Somente raiz de destino e prazo de retenção em dias |

Os bytes do PDF, imagens e credenciais não fazem parte do esquema. A data usada para os indicadores e a marca de substituição derivam da presença da data de criação na tentativa.

`LocalStore.transfer` grava a intenção antes de chamar o componente da etapa 5. Após verificar o arquivo publicado, o componente chama a confirmação local antes de remover a origem. Um erro do SQLite nessa confirmação interrompe a remoção. A conclusão e a inserção do hash são atômicas no SQLite. Uma falha após remover a origem deixa a confirmação pendente de reconciliação. Operações incompletas e resultados CHECK_DESTINATION ficam disponíveis em `transfers_to_check`. A chamada direta de `move_pdf` continua isolada e não grava histórico.

A prévia de retenção considera tentativas anteriores à data de referência menos o prazo em dias. Exclui lotes abertos, ocorrências não resolvidas e transferências incertas. Nenhuma rotina de exclusão foi habilitada.

## Interface da etapa 8

`main.py` inicializa Qt e abre o SQLite em AppLocalDataLocation. A janela recebe o armazenamento local e mantém a conexão na thread da interface. Os componentes gráficos ficam em `presentation`. O extra `desktop` inclui os pacotes PySide6 Essentials e PDF e ambos os drivers Firebird.

A prévia usa QThread para descoberta, leitura e OCR sem movimentação, consulta hospitalar ou gravação de lotes. Os sinais atualizam a tabela e o progresso. A interrupção é consultada entre documentos. O teste do Firebird usa uma conexão própria em segundo plano e consulta apenas uma constante em transação de leitura. A senha é apagada do campo ao iniciar o teste. Após sucesso, os parâmetros de conexão são mantidos somente na memória da sessão.

A tela de pendências lê o arquivo em segundo plano e compara seu hash com o histórico. O visualizador Qt PDF recebe os mesmos bytes verificados. A alteração de digitalizador e a resolução da pendência correspondente são atômicas no SQLite. Outras pendências seguem abertas. Revalidar e mover cria outra tentativa e consulta o Firebird novamente.

## Orquestração e recuperação

O núcleo `BatchProcessor` em `application.batch` recebe as operações de leitura, OCR, consulta e persistência por parâmetros. Não depende do Qt, de drivers ou de conexões reais. A interface usa `BatchJob` com uma conexão SQLite própria. O processamento não mantém uma transação aberta durante OCR, consultas ou operações na rede.

1. Na preparação, conferir o hash da prévia e registrar cada tentativa. A prévia guarda os campos lidos em memória e descarta as imagens. Uma alteração de modelo invalida esses campos. Um erro individual não impede o próximo item. A espera por movimentação é persistida para permitir revisão após interrupção.
2. Agrupar hashes e pares antes da primeira transferência. Conservar os dois arquivos em caso de conflito e manter qualquer cópia concluída em lote anterior. Ao revisar um único item, o operador pode escolher qual tentar arquivar. O índice de conclusões continua bloqueando hashes e pares já arquivados.
3. Reler os PDFs elegíveis individualmente e conferir o hash antes de transferir. O pedido de parada é observado entre itens de cada fase. Documentos não iniciados permanecem na origem. A confirmação do Firebird determina a pasta individual, mesmo em lote misto.
4. Na revisão, conferir a origem contra a tentativa anterior, aplicar modelo e números corrigidos e repetir a consulta. A nova tentativa e a baixa das pendências anteriores são gravadas na mesma transação. O resultado anterior permanece no histórico. Uma nova falha produz outra pendência.

### Conferência de transferências interrompidas

Na abertura da aplicação, antes de um lote e pelo comando de conferência, o sistema verifica os registros sem conclusão e os marcados para conferência. A rotina não exclui arquivos.

| Constatação | Ação |
| --- | --- |
| Destino previamente verificado e íntegro, origem ausente e pasta da origem acessível | Concluir no SQLite e registrar o hash uma única vez. |
| Origem íntegra e destino ausente | Registrar falha de transferência para revalidação manual. |
| Duas cópias, divergência, falta de confirmação ou acesso incerto | Manter para conferência sem concluir nem repetir a movimentação. |

## Relatórios da etapa 9

O módulo `application.reports` valida o intervalo inclusivo e reúne os totais em um resultado imutável. A consulta parametrizada `LocalStore.productivity` usa `history.reporting_date` e agrupa pelo valor exato de `operator_name`, incluindo correções. O filtro `MOVED` seleciona a tentativa concluída. A transação que registra esse estado também insere o SHA-256 único em `completed`, inclusive na reconciliação. Outras tentativas com o mesmo hash ficam fora dos totais.

Ao abrir a tela, mudar filtros ou recarregar o histórico visível, a consulta usa uma thread com conexão SQLite própria. Apenas a solicitação mais recente pode atualizar a tabela. A exportação recebe o resultado exibido e usa uma thread própria, sem conexão ao SQLite. O adaptador `infrastructure.report_pdf` usa QTextDocument e QPdfWriter do Qt já instalado para paginar a tabela A4 e gerar o conteúdo em memória. A gravação usa criação exclusiva. O relatório contém nomes de digitalizadores e deve ser armazenado em local protegido.

## Backup e recuperação da etapa 10

A política em `application.backups` usa o dia local. O painel ativa o temporizador após confirmação da senha e não inicia operações sobrepostas. Os trabalhos de cópia, verificação e restauração usam QThread. O adaptador usa a API de backup do sqlite3 com conexão própria. O instantâneo local é fechado antes da gravação na pasta escolhida. O histórico inclui o cadastro, as configurações do banco, os hashes e as transferências. Não inclui PDFs ou senhas.

O arquivo de formato versionado contém cabeçalho, sal aleatório de 16 bytes, nonce aleatório de 12 bytes, dados cifrados e etiqueta de autenticação de 16 bytes. O cabeçalho completo é autenticado. O adaptador usa AES-256-GCM em blocos e Argon2id com 64 MiB, três iterações e quatro vias para derivar a chave. A dependência [cryptography 51.0.1](https://pypi.org/project/cryptography/51.0.1/) da PyCA tem licença Apache-2.0 ou BSD-3-Clause e distribuições para Windows e Linux compatíveis com as versões de Python do projeto. Conferir as licenças dos componentes nativos ao empacotar.

O arquivo é criado sem sobrescrita, sincronizado, relido e decifrado em pasta temporária restrita junto ao banco. Somente após autenticar o conteúdo o adaptador confere versão, objetos do esquema, configurações, integridade SQLite e chaves estrangeiras. Na criação compara também o SHA-256 com o instantâneo. Os temporários contêm dados em claro e exigem volume protegido. Falhas ou interrupções podem deixar arquivos incompletos. Não utilizar uma cópia sem verificação.

O catálogo separado `historico.backups.sqlite` guarda a pasta e o agendamento da estação, além de data, nome e SHA-256 das cópias automáticas verificadas por pasta. Restaurar o histórico não reverte o catálogo. A rotação só remove excedentes registrados com nome automático e hash correspondente. Uma divergência interrompe a limpeza. Perder o catálogo impede a rotação das cópias antigas. Não há limpeza do histórico.

QLockFile limita a execução a uma instância por pasta local. A restauração requer operações encerradas e conexões fechadas. O candidato é validado no volume do banco. Arquivos auxiliares SQLite pendentes impedem a troca. Antes da substituição atômica por `os.replace`, o sistema cria e verifica uma cópia criptografada da versão anterior. A aplicação reabre o banco e executa a conferência normal da etapa 7. A restauração não move nem exclui PDFs. A estação precisa de espaço para o candidato, os instantâneos de verificação e a cópia anterior.

## Distribuição da etapa 11

O [Python incorporável](https://docs.python.org/3.14/using/windows.html#the-embeddable-package) permite gerar no Linux uma instalação privada para Windows x64, com busca de módulos limitada por `python314._pth`. O [NSIS](https://nsis.sourceforge.io/License) gera o instalador por usuário e a remoção explícita dos arquivos do programa. A escolha permite conferir separadamente as DLLs e os módulos distribuídos. A pasta de dados da aplicação é independente da instalação em `%LOCALAPPDATA%\Programs\Prontuarios`.

O script `installer/build.py` usa a seleção de módulos em `modules.txt`, as versões de `pyproject.toml` e os hashes em `windows.lock.json`. A montagem ocorre em pasta temporária nova. O script impede a inclusão de extensões de dados locais, preserva os avisos de licença dos pacotes e produz inventário dos arquivos instalados e SHA-256 do executável. Nenhuma dependência é baixada durante a instalação. O programa não instala serviços nem altera o PATH do sistema.

O ponto de entrada `iniciar.py` define caminhos locais para o [Tesseract](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.0), o [modelo em português](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) e o [cliente Firebird](https://github.com/FirebirdSQL/firebird/releases/tag/v5.0.4). Os dois drivers recebem o mesmo caminho de `fbclient.dll`. O pacote inclui o plugin de autenticação legada para a série 2.x. O cliente mantém sua configuração padrão de autenticação. Nenhuma configuração do servidor é alterada. O servidor, o motor embarcado e os bancos de exemplo não são distribuídos. A verificação offline carrega a biblioteca do cliente pelas duas APIs sem abrir conexão. Conferir as [obrigações do Qt](https://www.qt.io/licensing/open-source-lgpl-obligations), os componentes nativos, os avisos e a disponibilidade dos códigos-fonte correspondentes antes de liberar a distribuição.

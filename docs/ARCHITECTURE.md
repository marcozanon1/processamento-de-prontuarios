# Arquitetura do SAME digital

O código fica em [src/prontuarios](../src/prontuarios/). [main.py](../src/prontuarios/main.py) inicia o Qt, bloqueia uma segunda instância com `QLockFile` e abre o SQLite em `AppLocalDataLocation`. Preserve o nome interno `Prontuarios` para manter o acesso aos dados existentes.

## Onde alterar

| Módulo | Responsabilidade | Testes principais |
| --- | --- | --- |
| [domain](../src/prontuarios/domain/) | Datas clínicas, campos de OCR e regiões em `templates.py` | [Datas](../tests/unit/test_processing.py) e [OCR](../tests/unit/test_ocr.py) |
| [application](../src/prontuarios/application/) | Lotes, contratos, validação de atendimento, nomes e caminhos | [Lote e revisão](../tests/integration/test_batch.py) |
| [infrastructure](../src/prontuarios/infrastructure/) | PDFium, Tesseract, Firebird, SQLite, arquivos, exportação e backups | [Integração](../tests/integration/) e [PDF](../tests/unit/test_pdf.py) |
| [presentation](../src/prontuarios/presentation/) | Telas e tarefas Qt. Usa casos de uso e adaptadores, sem SQL ou classificação clínica na interface | [Interface](../tests/integration/test_desktop.py) |
| [installer](../installer/) | Distribuição Windows, manifesto, inicialização e instalação | [Instalador](../tests/unit/test_installer.py) |

O domínio usa a biblioteca padrão. A aplicação depende do domínio. Mantenha ambos independentes de Qt, drivers e executáveis externos. As tarefas em segundo plano usam sinais para comunicar progresso, uma conexão SQLite por thread e transações curtas sem OCR ou rede.

## Lote e revisão

1. **Prévia** — Descubra entradas, leia PDFs e execute OCR em QThread sem consultar o hospital, gravar lote ou mover arquivos. Retenha campos e hash, descarte imagens. Trocar modelo invalida a leitura.
2. **Preparação** — `BatchProcessor` confere o hash, consulta o atendimento e registra cada tentativa, inclusive a espera por transferência. Compare hashes no lote e com o histórico antes de mover. Para cada par validado, numere os PDFs distintos a partir da quantidade de conclusões em `completed` mais um. Confira colisões no destino ao publicar. Aplique [D4](REQUIREMENTS.md).
3. **Transferência** — Releia cada PDF elegível e confira o hash. Processe sequencialmente, isolando erros e atendendo à parada entre itens de cada fase. Itens não iniciados permanecem na origem.
4. **Revisão** — Qt PDF exibe os mesmos bytes conferidos contra a tentativa anterior. Reprocessar aplica correções e repete a consulta. Grave nova tentativa e baixa das pendências anteriores na mesma transação. Preserve o histórico e registre novas falhas. A única substituição de conclusão permitida segue D9.

A prévia e o lote usam `PausableJob` em [jobs.py](../src/prontuarios/presentation/jobs.py). A pausa aguarda o fim do item e preserva o estado em memória até continuar ou encerrar. A navegação permanece disponível. A revisão na tela de Pendências acompanha o progresso sem mudar de tela.

## PDF e OCR

- A busca recursiva ignora links simbólicos e junções encontrados nas subpastas. Use os mesmos bytes para SHA-256 e renderização RGB pelo PDFium (escala 2). Reutilize a imagem se houver só uma página. Corrija apenas imagens de trabalho.
- NumPy e OpenCV filtram ruído, binarizam por Otsu e estimam inclinação até 5°. Teste quatro orientações e duas escalas pelo título. A última página tem título próprio. Recortes relativos à página alinhada.
- Tesseract recebe PNG pela entrada padrão e devolve TSV em português sem gravar recortes. Preserve texto e menor confiança por campo. Não exponha a saída em erros. `review_fields` vazio ainda exige validação no Firebird.
- Os quatro modelos compartilham o cabeçalho. Radiologia alternativa exige título do centro de diagnóstico e rótulos nas posições alternativas. Na seleção manual, confira os rótulos diretamente. Para números compactos, isole a linha, separe o rótulo e amplie. Se a leitura falhar, repita em tons originais.
- Em Internação e Hemodinâmica, centralize os dois recortes pela linha de registro quando houver uma única linha completa de altura compatível. Preserve as regiões originais em caso de dúvida. Para confiança inferior a 85, teste também ampliação de 2× com filtro de mediana ou remoção de traço à direita que atravesse toda a linha. Entre duas leituras numéricas, a segunda só prevalece com confiança maior. Preserve zeros iniciais e valide o par no Firebird.
- Em Internação, se o cabeçalho não identificar o modelo, releia a faixa do título. Exija “Ficha”, uma palavra intermediária, “autorização” com similaridade de pelo menos 90% e “de internação”, nessa ordem. Em Internação e Hemodinâmica, se a linha do digitalizador não for localizada, tente também uma faixa mais ampla.
- Na folha final, remova manchas e localize uma única linha com “DOCUMENTO DIGITALIZADO POR”. Exclua prefixo e setor do nome. Leia a criação pelo arquivo aberto, no fuso local (`st_birthtime` no Windows ou GNU stat no mesmo descritor em Linux). Cópias anteriores podem alterar essa data.

### Mudança de paciente e divisão

- Apenas [Verificação](../src/prontuarios/presentation/mixed.py) chama `check_patients` em QThread. A prévia, o lote e a revalidação usam `extract` sem ler páginas intermediárias. A verificação identifica o modelo de cada cabeçalho sem ler o digitalizador. PDFium renderiza só o terço superior das páginas intermediárias a partir dos bytes conferidos. Recorte a imagem final já disponível. Complete os dois terços inferiores com branco para conservar as coordenadas relativas. Identifique o título na orientação do cabeçalho e aplique as regiões do modelo, inclusive a variante de Radiologia. Se o modelo ou algum número faltar, recupere apenas os campos ausentes com rótulos inequívocos no terço superior. Compare com os últimos identificadores válidos do paciente atual. Um mesmo prontuário admite vários atendimentos.
- Guarde os números das páginas (base 1) em `mixed_alerts`, separados das tentativas e pendências. O duplo clique abre o original após conferir o hash. Mudar de linha limpa a visualização e os cortes. Descartar remove apenas o alerta. A divisão aceita apenas inícios crescentes entre a segunda e a penúltima páginas.
- Na tarefa de divisão, confira o hash antes e depois de importar as páginas com PDFium, sem rasterizar. Prepare as partes em arquivos temporários, sincronize e confira SHA-256 e contagem. Recuse nomes ocupados. A busca recursiva ignora as subpastas `Originais SAME` e `partes-*/incompleto` de divisões anteriores.
- Use a transferência verificada para criar ou reutilizar `Originais SAME` na origem e copiar o original com o mesmo nome. Após conferir a cópia, publique as partes uma a uma na pasta de origem sem sobrescrever. Resolva o alerta e registre em `split_parts` o caminho, hash e data de digitalização original de cada parte na mesma transação. Reconfira os arquivos antes de remover a origem. Uma falha na publicação ou no registro pode deixar ambas as cópias e partes para revisão manual. Só a seleção explícita em Processamento inicia a leitura das partes. Recupere a data pelo caminho e hash conferidos.
- Processamento e Verificação têm opções independentes de desligamento e compartilham um temporizador Qt cancelável. Apenas o término de HeaderCheck com todos os PDFs analisados e sem erros emite o pedido da Verificação. Alertas salvos não impedem o desligamento. Aguarde as demais tarefas antes de solicitar o desligamento normal ao Windows, sem forçar o fechamento de programas.

## Firebird

`lookup_encounter` aceita apenas pares numéricos completos. Compare ambos os valores retornados, aparando espaços externos e preservando zeros. `FirebirdSource` usa o driver escolhido em D2, conta de leitura e uma transação SNAPSHOT somente leitura para ambas as consultas, encerrada com rollback.

- Preserve junções de RICADINT e RECADATE e parâmetros posicionais. Filtre pelo prontuário do atendimento e confira o do paciente. Mantenha os campos de RF03, inclusive código e nome do convênio. Use `CONV.nome` no arquivo.
- Só `CA.tp_atendimento` define o tipo. Para I, `CA.data_hora_entrada` indica internação. Para E, atendimento. Tipo desconhecido ou data ausente invalida o resultado, sem data alternativa.
- Na validação individual, leia até duas linhas por consulta e guarde também `CA.ID`. Na consulta externa, exija matrícula correspondente em FCCTAEXT com `EXISTS` para que várias contas não multipliquem o atendimento. Múltiplas linhas de atendimento exigem revisão, mesmo com campos idênticos. Falhas descartam resultados parciais. Diferencie entrada inválida, indisponibilidade, ausência, ambiguidade e inconsistência.
- Teste em conexão própria com uma constante. Limpe o campo de senha ao iniciar. Traduza códigos GDS em mensagens fixas. Nunca registre exceção bruta, credenciais, parâmetros SQL, resultados, imagens, OCR ou caminhos pessoais.
- Após sucesso no Windows, proteja os parâmetros com [DPAPI por usuário](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) e substitua atomicamente `firebird.dpapi` fora do SQLite e dos backups. Carregue sem rede. Reutilize a senha só se os demais campos coincidirem. Avise falhas sem detalhes técnicos. Fora do Windows, mantenha em memória.

### Acompanhamento de atendimentos

- [Atendimentos](../src/prontuarios/presentation/encounters.py) executa RF15 em uma QThread. `FirebirdSource.eligible` lê o período em um único snapshot, uma consulta por tipo selecionado, com as mesmas junções da validação, prontuários correspondentes e matrícula externa em FCCTAEXT. Filtre `CA.data_hora_entrada` do início do primeiro dia até antes do dia seguinte ao final. Retorne apenas ID, prontuário, registro, nome, tipo e data clínica.
- O campo Tipo começa sem seleção. Somente a escolha explícita de Todos consulta ambos os tipos. Cancelar ou alterar os filtros solicita interrupção entre linhas e consultas e libera a tela imediatamente. A interface ignora respostas antigas. Até duas tarefas de Atendimentos podem estar em execução enquanto o driver retorna. Se ambas estiverem ocupadas, apenas a solicitação mais recente aguarda uma vaga. Fechamento e restauração aguardam o término das tarefas.
- Após fechar o Firebird, abra o SQLite em modo de leitura em conexão própria. `LocalStore.encounter_status` recebe os IDs em um único parâmetro via `json_each`. Obtenha os dois conjuntos de IDs em um SELECT. Exija `completed` com hash e par correspondentes, verificação e resultado `MOVED` ou `REPLACED` para considerar o arquivamento. Considere ocorrências abertas e transferências em aberto ou `CHECK_DESTINATION` para revisão.
- [compare_encounters](../src/prontuarios/application/reports.py) aplica D10 em memória. Descarte o resultado inteiro se o mesmo ID tiver dados divergentes, alguma consulta falhar ou os filtros de origem mudarem. A busca e o status filtram a tabela localmente. O PDF usa os pendentes do resultado imutável por período e tipo, com a mesma exportação em segundo plano da produtividade.

## Publicação e recuperação

SQLite e compartilhamento não formam uma transação única. `destination_path` aplica [RF04 e D3](REQUIREMENTS.md) sem acessar disco. Rejeite campos obrigatórios vazios e CPF informado sem dígitos.

1. `LocalStore.transfer` usa o nome sem sufixo para o primeiro PDF e numera os seguintes a partir de `_02`, pula nomes ocupados por arquivos diferentes e registra origem, hash e destino antes de chamar `move_pdf` com o mesmo número. Uma cópia idêntica no destino sem histórico ou uma colisão durante a publicação exige revisão. A chamada isolada não grava histórico. Verifique origem e colisões. Crie diretórios ausentes.
2. Copie em blocos para temporário exclusivo na pasta final. Execute `flush` e `fsync`, feche e compare SHA-256 com o original.
3. Publique sem substituição, mesmo sob concorrência. Use rename no mesmo diretório no Windows ou link físico seguido da remoção do nome temporário em Linux. Se a operação não for suportada, pare.
4. Releia o destino e grave a verificação local. Antes de remover a origem, reconfira hash, identidade, tamanho e modificação. Falha na confirmação impede remoção. Não há bloqueio contra alterações externas.
5. Grave `MOVED` e hash único em `completed` atomicamente. Publicação incerta, falha de verificação final ou remoção recusada gera `CHECK_DESTINATION`. Não desfaça a publicação.

Para D9, após confirmação e nova conferência dos hashes de origem e destino, substitua a linha em `completed`, marque a tentativa anterior como `SUPERSEDED` e a atual como `REPLACED` na mesma transação. Preserve o destino verificado. Não execute transferência física.

Na abertura, antes do lote ou por comando, reconcilie operações incompletas e `CHECK_DESTINATION` sem excluir arquivos.

| Evidência | Ação |
| --- | --- |
| Verificação gravada, destino íntegro e origem ausente em pasta acessível | Concluir uma vez no SQLite |
| Origem íntegra e destino ausente | Registrar falha para revalidação manual |
| Duas cópias, divergência, confirmação ausente ou acesso incerto | Preservar e aguardar conferência sem repetir a transferência |

## SQLite e produtividade

- `open_store` habilita chaves estrangeiras e sincronização FULL. Banco novo com esquema 4 e permissão 0600 em POSIX. A versão 2 adicionou `operators.active` inicialmente ativo. A versão 3 acrescenta `attempts.encounter_id` e índice, sem preencher tentativas anteriores. A versão 4 inclui alertas de verificação e datas das partes em tabelas próprias. Aplicativos anteriores não abrem o esquema 4. Não armazene PDFs, imagens ou credenciais.
- Corrija pelo ID selecionado para distinguir homônimos. Atualize vínculo e resolva só a pendência de digitalizador na mesma transação. Preserve `ocr_operator`.
- Exclua pelo ID selecionado. Remova cadastros sem uso e desative os vinculados. Ofereça só ativos para novas correções. Permita manter vínculos anteriores em pendências. A visão `history` inclui inativos.
- Prévia D5 considera tentativas anteriores à referência menos o prazo em dias. Não execute limpeza.
- Produtividade filtra `MOVED` e `REPLACED` por `history.reporting_date` e agrupa pelo nome exato corrigido. Só a consulta mais recente atualiza a tela. Exporte o resultado imutável exibido em thread sem SQLite. Gere PDF A4 paginado em memória com Qt e grave exclusivamente em local protegido.

## Backup e restauração

- Verifique vencimento pelo dia local ao abrir, salvar configurações e a cada minuto. Evite operações sobrepostas. Use QThread e conexão própria para o instantâneo SQLite. Feche-o antes da gravação externa.
- O catálogo independente `historico.backups.sqlite` guarda agendamento, pasta, data, nome e SHA-256 das cópias automáticas verificadas. A restauração não o reverte. Remova apenas excedentes registrados conforme RF11 com nome automático e hash correspondente. Divergência interrompe a rotação. Sem catálogo não há rotação das cópias antigas.
- Arquivo AES-256-GCM em blocos, cabeçalho autenticado, sal aleatório de 16 bytes, nonce de 12 e etiqueta de 16. Formato 2 usa chave aleatória de 32 bytes em `same-backup.key` junto ao banco, gerada na primeira criação. Derive por cópia com HMAC-SHA-256 sobre o sal. Nunca gere chave substituta para leitura. Formato 1 usa senha original e Argon2id (64 MiB, três iterações, quatro vias).
- Crie sem sobrescrever, sincronize e releia. Decifre em temporário restrito no volume protegido. Autentique antes de validar esquema 1, 2, 3 ou 4 contra sua definição, configurações, integridade e chaves estrangeiras. Na criação, compare SHA-256 com o instantâneo. Interrupções podem deixar arquivos incompletos.
- Encerre operações e conexões. Reserve espaço para candidato, verificações e cópia anterior. Valide o candidato, bloqueie a troca se houver auxiliares SQLite pendentes, crie e verifique backup criptografado do banco atual. Substitua com `os.replace`, reabra e reconcilie. Não altere PDFs.

## Distribuição Windows x64

NSIS por usuário com pasta selecionável, sugerindo a última instalação registrada em `InstallLocation` ou o padrão `%LOCALAPPDATA%\Programs\Prontuarios`, separado dos dados. Python incorporado com busca limitada por `python314._pth`. Montagem limpa, sem arquivos locais, com avisos de licença, inventário e SHA-256. Instalação offline sem serviços ou alteração do PATH.

O pacote inclui o logotipo de `src/prontuarios/presentation/logo.png` e o ícone `installer/same.ico`. `iniciar.py` aponta para Tesseract, modelo português e a mesma `fbclient.dll` nos dois drivers. Inclua plugin legado 2.x sem alterar autenticação padrão ou servidor. Exclua servidor, motor embarcado e bases de exemplo. A autoverificação carrega ambas as APIs sem conexão. Para compilar e validar, siga [Homologação](HOMOLOGACAO.md).

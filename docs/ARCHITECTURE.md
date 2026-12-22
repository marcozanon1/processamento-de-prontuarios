# Arquitetura do SAME digital

Monólito modular em Python, uma estação e um processo local. `main.py` compõe os adaptadores, inicia Qt e abre o SQLite em `AppLocalDataLocation`. Preserve o identificador interno `Prontuarios` para manter histórico e atualização.

## Limites dos módulos

| Módulo | Responsabilidade | Dependências internas |
| --- | --- | --- |
| domain | Regras, validações, datas, nomes e conflitos | Nenhuma |
| application | Casos de uso e contratos externos | domain |
| infrastructure | PDF, OCR, Firebird, arquivos, SQLite, exportação e backup | application e domain |
| presentation | Interface PySide6, comandos e progresso, sem SQL ou classificação | application e tipos de domain |

Mantenha o núcleo testável em memória sem Qt, drivers ou Tesseract. Evite ciclos. Use tipos explícitos e identificadores em inglês. Execute OCR, consultas e transferências fora da thread gráfica. Uma conexão SQLite por thread, transações curtas sem OCR ou rede. Comunique progresso por sinais.

## Lote e revisão

1. **Prévia** — Descubra entradas, leia PDFs e execute OCR em QThread sem consultar o hospital, gravar lote ou mover arquivos. Retenha campos e hash, descarte imagens. Trocar modelo invalida a leitura.
2. **Preparação** — `BatchProcessor` confere o hash, consulta o atendimento e registra cada tentativa, inclusive a espera por transferência. Compare hashes, pares e caminhos com o lote e as conclusões anteriores antes de mover. Aplique [D4](REQUIREMENTS.md).
3. **Transferência** — Releia cada PDF elegível e confira o hash. Processe sequencialmente, isolando erros e atendendo à parada entre itens de cada fase. Itens não iniciados permanecem na origem.
4. **Revisão** — Qt PDF exibe os mesmos bytes conferidos contra a tentativa anterior. Reprocessar aplica correções e repete a consulta. Grave nova tentativa e baixa das pendências anteriores na mesma transação. Preserve o histórico e registre novas falhas. Revisar um item isolado não permite repetir hash ou par concluído.

## PDF e OCR

- Use os mesmos bytes para SHA-256 e renderização RGB pelo PDFium (escala 2). Reutilize a imagem se houver só uma página. Corrija apenas imagens de trabalho.
- NumPy e OpenCV filtram ruído, binarizam por Otsu e estimam inclinação até 5°. Teste quatro orientações e duas escalas pelo título. A última página tem título próprio. Recortes relativos à página alinhada.
- Tesseract recebe PNG pela entrada padrão e devolve TSV em português sem gravar recortes. Preserve texto e menor confiança por campo. Não exponha a saída em erros. `review_fields` vazio ainda exige validação no Firebird.
- Os quatro modelos compartilham o cabeçalho. Radiologia alternativa exige título do centro de diagnóstico e rótulos nas posições alternativas. Na seleção manual, confira os rótulos diretamente. Para números compactos, isole a linha, separe o rótulo e amplie. Se a leitura falhar, repita em tons originais.
- Na folha final, remova manchas e localize uma única linha com “DOCUMENTO DIGITALIZADO POR”. Exclua prefixo e setor do nome. Leia a criação pelo arquivo aberto, no fuso local (`st_birthtime` no Windows ou GNU stat no mesmo descritor em Linux). Cópias anteriores podem alterar essa data.

## Firebird

`lookup_encounter` aceita apenas pares numéricos completos. Compare ambos os valores retornados, aparando espaços externos e preservando zeros. `FirebirdSource` usa o driver escolhido em D2, conta de leitura e uma transação SNAPSHOT somente leitura para ambas as consultas, encerrada com rollback.

- Preserve junções de RICADINT e RECADATE e parâmetros posicionais. Filtre pelo prontuário do atendimento e confira o do paciente. Mantenha os campos de RF03, inclusive código e nome do convênio. Use `CONV.nome` no arquivo.
- Só `CA.tp_atendimento` define o tipo. Para I, `CA.data_hora_entrada` indica internação. Para E, atendimento. Tipo desconhecido ou data ausente invalida o resultado, sem data alternativa.
- Leia até duas linhas por consulta. Na consulta externa, exija matrícula correspondente em FCCTAEXT com `EXISTS` para que várias contas não multipliquem o atendimento. Múltiplas linhas de atendimento exigem revisão, mesmo com campos idênticos. Falhas descartam resultados parciais. Diferencie entrada inválida, indisponibilidade, ausência, ambiguidade e inconsistência.
- Teste em conexão própria com uma constante. Limpe o campo de senha ao iniciar. Traduza códigos GDS em mensagens fixas. Nunca registre exceção bruta, credenciais, parâmetros SQL, resultados, imagens, OCR ou caminhos pessoais.
- Após sucesso no Windows, proteja os parâmetros com [DPAPI por usuário](https://learn.microsoft.com/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) e substitua atomicamente `firebird.dpapi` fora do SQLite e dos backups. Carregue sem rede. Reutilize a senha só se os demais campos coincidirem. Avise falhas sem detalhes técnicos. Fora do Windows, mantenha em memória.

## Publicação e recuperação

SQLite e compartilhamento não formam uma transação única. `destination_path` aplica [RF04 e D3](REQUIREMENTS.md) sem acessar disco. Rejeite campos obrigatórios vazios e CPF informado sem dígitos.

1. `LocalStore.transfer` registra origem, hash e destino antes de chamar `move_pdf`. A chamada isolada não grava histórico. Verifique origem e colisões. Crie diretórios ausentes.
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

- `open_store` habilita chaves estrangeiras e sincronização FULL. Banco novo com esquema 2 e permissão 0600 em POSIX. Migração transacional de 1 para 2 adiciona `operators.active` inicialmente ativo. Aplicativos anteriores não abrem o esquema 2. Não armazene PDFs, imagens ou credenciais.
- Busque candidatos com LIKE parametrizado. Prefixos podem incluir homônimos ou outros nomes. Corrija apenas IDs conferidos. Atualize vínculo e resolva só a pendência de digitalizador na mesma transação. Preserve `ocr_operator`.
- Exclua pelo ID selecionado. Remova cadastros sem uso e desative os vinculados. Ofereça só ativos para novas correções. Permita manter vínculos anteriores em pendências. A visão `history` inclui inativos.
- Prévia D5 considera tentativas anteriores à referência menos o prazo em dias. Não execute limpeza.
- Produtividade filtra `MOVED` e `REPLACED` por `history.reporting_date` e agrupa pelo nome exato corrigido. Só a consulta mais recente atualiza a tela. Exporte o resultado imutável exibido em thread sem SQLite. Gere PDF A4 paginado em memória com Qt e grave exclusivamente em local protegido.

## Backup e restauração

- Verifique vencimento pelo dia local ao abrir, salvar configurações e a cada minuto. Evite operações sobrepostas. Use QThread e conexão própria para o instantâneo SQLite. Feche-o antes da gravação externa.
- O catálogo independente `historico.backups.sqlite` guarda agendamento, pasta, data, nome e SHA-256 das cópias automáticas verificadas. A restauração não o reverte. Remova apenas excedentes registrados conforme RF11 com nome automático e hash correspondente. Divergência interrompe a rotação. Sem catálogo não há rotação das cópias antigas.
- Arquivo AES-256-GCM em blocos, cabeçalho autenticado, sal aleatório de 16 bytes, nonce de 12 e etiqueta de 16. Formato 2 usa chave aleatória de 32 bytes em `same-backup.key` junto ao banco, gerada na primeira criação. Derive por cópia com HMAC-SHA-256 sobre o sal. Nunca gere chave substituta para leitura. Formato 1 usa senha original e Argon2id (64 MiB, três iterações, quatro vias).
- Crie sem sobrescrever, sincronize e releia. Decifre em temporário restrito no volume protegido. Autentique antes de validar esquema 1 ou 2 contra sua definição, configurações, integridade e chaves estrangeiras. Na criação, compare SHA-256 com o instantâneo. Interrupções podem deixar arquivos incompletos.
- `QLockFile` limita a uma instância por pasta. Encerre operações e conexões. Reserve espaço para candidato, verificações e cópia anterior. Valide o candidato, bloqueie a troca se houver auxiliares SQLite pendentes, crie e verifique backup criptografado do banco atual. Substitua com `os.replace`, reabra e reconcilie. Não altere PDFs.

## Distribuição Windows x64

NSIS por usuário com pasta selecionável, sugerindo a última instalação registrada em `InstallLocation` ou o padrão `%LOCALAPPDATA%\Programs\Prontuarios`, separado dos dados. Python incorporado com busca limitada por `python314._pth`. Montagem limpa, sem arquivos locais, com avisos de licença, inventário e SHA-256. Instalação offline sem serviços ou alteração do PATH.

`iniciar.py` aponta para Tesseract, modelo português e a mesma `fbclient.dll` nos dois drivers. Inclua plugin legado 2.x sem alterar autenticação padrão ou servidor. Exclua servidor, motor embarcado e bases de exemplo. A autoverificação carrega ambas as APIs sem conexão. Para compilar e validar, siga [Homologação](HOMOLOGACAO.md).

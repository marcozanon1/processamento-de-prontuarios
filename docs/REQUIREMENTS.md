# SAME digital — requisitos e decisões

Aplicativo local em Python e PySide6 para uma estação Windows, sem autenticação própria. Interface minimalista em português brasileiro e instalador autossuficiente. Uso operacional sujeito à [homologação do hospital](HOMOLOGACAO.md).

## Proteção e limites

- Sem nuvem ou APIs externas. Restrinja a rede ao Firebird e às pastas internas autorizadas. Não envie documentos, dados pessoais ou credenciais a agentes de IA. Omita segredos, dados pessoais e caminhos identificáveis dos logs.
- Mantenha banco, catálogo, chave e temporários em volume protegido. Restrinja acesso a PDFs, relatórios e nomes de arquivo com CPF. Não versione documentos, bases, backups ou credenciais.
- **D5 em aberto** — Falta decidir por quanto tempo reter hashes e pares após a expiração do histórico. Sem essas evidências, perde-se a deduplicação futura. Prazo inicial nulo. Mesmo com prazo configurado, permita apenas prévia, excluindo lotes abertos, pendências e transferências incertas. Nunca apague PDFs ao descartar histórico.

## Requisitos funcionais

| ID | Comportamento |
| --- | --- |
| RF01 | Selecionar PDFs ou pasta recursiva, inclusive nomes já padronizados. Aceitar lotes mistos de cerca de 1 a 100 PDFs A4 digitalizados sem texto pesquisável. |
| RF02 | Detectar layout, permitir seleção manual e aplicar Tesseract com modelos independentes com regiões relativas à página. Tratar rotação, inclinação, ruído e baixa qualidade. Ler prontuário e registro na primeira página, digitalizador na última e contar todas. |
| RF03 | Consultar Firebird somente leitura por prontuário e registro parametrizados. Obter nome, CPF, identificadores, convênio, tipo e data clínica. Só o banco determina tipo e data de cada documento. Aceitar baixa confiança se confirmar o par no mesmo atendimento. |
| RF04 | Persistir a raiz configurada, criar pastas na unidade mapeada e preservar os bytes originais. Nunca sobrescrever. Remover a origem só após verificação do destino, confirmação local e reconferência da origem. |
| RF05 | Automatizar itens válidos. Exibir extração, resultados, estado e progresso sem bloquear a navegação entre telas. Isolar erros e permitir pausar após o item atual, continuar na mesma sessão ou encerrar. |
| RF06 | Persistir pendências entre sessões e manter arquivos na origem. Agrupar motivos por tentativa. Exibir o PDF junto aos campos editáveis e mostrar o resultado da revalidação na mesma tela. |
| RF07 | Cadastrar digitalizadores manualmente. Preservar o nome lido com qualquer confiança e corrigir o vínculo no SQLite. Usar a criação do arquivo de origem como data de digitalização. Se indisponível, registrar a substituição pela data de processamento. |
| RF08 | Detectar igualdade binária por SHA-256. Não recontar, excluir ou substituir duplicados automaticamente. Aplicar D4 à numeração por par e D9 à substituição confirmada da conclusão. |
| RF09 | Persistir em SQLite o histórico por tentativa, dados necessários do paciente, lotes, digitalizadores, páginas, datas de digitalização e processamento, substituições, hashes, pendências, erros e configurações não sigilosas. Exibir o paciente ao lado do arquivo no Histórico e manter o lote apenas no banco. Retenção conforme D5. |
| RF10 | Contar cada conclusão uma vez. Totalizar prontuários e páginas por digitalizador e prontuários por tipo. Filtrar por tipo e período inclusivo usando RF07. Exportar em PDF. |
| RF11 | Backup manual e diário opcional com o aplicativo aberto. Reter os 30 últimos automáticos por pasta e preservar manuais e anteriores à restauração. Verificar integridade e salvar a versão atual antes da troca. |
| RF12 | Telas de Processamento, Pendências, Histórico, Relatórios, Atendimentos, Digitalizadores, Verificação e Configurações. Na exclusão confirmada de um digitalizador, desativar cadastros vinculados e remover os demais pelo ID selecionado. Preservar histórico e produtividade. Testar e salvar conexão validada por conta Windows. Configurar destino, retenção e backups com botão de instruções. |
| RF13 | Na tela independente de Verificação, identificar um dos quatro modelos de D1 por página e comparar prontuário e, na falta de pares de prontuários comparáveis, registro no terço superior de cada página. Ignorar ausência e leituras inválidas. Salvar alertas por PDF sem consultar o Firebird, criar pendências ou iniciar processamento. Abrir o PDF com duplo clique na linha do resultado. Permitir navegar, descartar ou ajustar e confirmar múltiplos cortes. Salvar as partes na pasta de origem e mover o original intacto para a subpasta `Originais SAME`, criada se necessário e ignorada na busca recursiva. Nunca sobrescrever arquivos. Preservar a ordem, a qualidade e a data de digitalização. Anexar uma vez a última página em cada parte. Processamento e revalidação não executam essa verificação. |
| RF14 | Oferecer opções independentes de desligamento do Windows após o processamento completo, inclusive com pendências, ou a verificação de todos os PDFs, inclusive com alertas. Aguardar tarefas ativas, oferecer cancelamento por 30 segundos e desmarcar a opção correspondente ao fim da operação. Excluir prévia, revisão, divisão, reconciliação, seleção vazia, interrupção, falha geral e verificação com PDFs não analisados. |
| RF15 | Consultar em lote os atendimentos elegíveis no Firebird por período clínico inclusivo e tipo. Exigir seleção explícita de Interno, Externo ou Todos antes de consultar. Permitir navegar e cancelar a consulta. Alterar o período ou tipo descarta a consulta anterior. Contar cada ID de atendimento uma vez. Exibir total, digitalizados, pendentes, em revisão, percentual digitalizado e tabela filtrável. Exportar somente os pendentes em PDF. Falhas invalidam a consulta e a exportação. |

## Decisões e revisão

- **D1** — Internação, Radiologia (duas posições dos campos), Hemodinâmica e Ambulatorial. O OCR de prontuário e registro aceita apenas dígitos de 0 a 9 e preserva zeros iniciais. Pontuações informativas. Revisar layout incerto, identificadores ausentes ou inválidos e digitalizador ausente.
- **D2** — Hospital com Firebird 2.0.5. FDB para 2.x desde 2.0.5, firebird-driver para 3+. Seleção explícita sem repetir login com outro driver. Revisar retorno ausente, múltiplo ou inconsistente.
- **D3** — Aplicar o [padrão de nome e destino](#nome-e-destino). Preservar a origem em colisão, origem igual ao destino ou nome acima de 255 unidades UTF-16. Nunca truncar.
- **D4** — Comparar o lote antes de mover. Arquivar PDFs distintos e validados do mesmo prontuário e registro na ordem do processamento. Manter o primeiro arquivo sem sufixo. Nos seguintes, acrescentar `_02`, `_03` e assim por diante antes de `.pdf`, considerando também os arquivamentos anteriores do par e pulando sufixos ocupados. Manter cópias idênticas do mesmo lote na origem para revisão. Para cópias já arquivadas, aplicar D9.
- **D6** — Permitir corrigir modelo, prontuário, registro e digitalizador. Para reprocessar, conferir o hash e revalidar o par no Firebird.
- **D7** — Pasta de backup configurável. Criptografar com chave local sem pedir senha. Cópias antigas exigem a senha original. Guardar cópia protegida da chave separadamente.
- **D8** — Conferir transferências interrompidas na abertura e antes do lote. Só concluir com verificação registrada, destino íntegro e origem ausente em pasta acessível. Em dúvida, preservar cópias para conferência.
- **D9** — Para PDF idêntico já arquivado com o mesmo par validado, pedir confirmação individual antes de substituir a conclusão no SQLite. Preservar o histórico de tentativas e ambos os arquivos. Contar só a nova conclusão. Recusa mantém a anterior e deixa a nova tentativa em revisão.
- **D10** — Use `ATCABECATEND.ID` para comparar os atendimentos com as tentativas locais validadas. Priorize conclusão verificada e vigente, depois ocorrência aberta ou transferência ainda não confirmada. Os demais atendimentos são pendentes. Calcule o percentual sobre o total elegível, incluindo as revisões. Sem atendimentos, use 0%. Não infira vínculos pelo OCR nem importe arquivos ou histórico anteriores.

### Nome e destino

```text
{nome_paciente}_{cpf}_{AAAA-MM-DD}_{registro}_{prontuario}_{convenio}.pdf
{pasta_raiz}\{tipo_prontuario}\{ano}\{mes}\{nome_arquivo}.pdf
```

Use a data de internação para `interno` e de atendimento para `externo`, inclusive nas pastas. Mês sem zero inicial. Use o nome do convênio e os dígitos do CPF com zeros iniciais ou `SEM-CPF` se ausente. Converta textos para maiúsculas sem acentos, apare espaços externos e substitua cada caractere inválido no Windows por hífen.

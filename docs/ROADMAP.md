# Plano incremental de desenvolvimento

Etapas 1 e 2 implementadas. Etapa 3 implementada localmente para os quatro layouts. Etapa 4 validada em ambiente local com dados fictícios. Etapa 5 validada em diretórios temporários locais. Etapa 6 iniciada. Etapas 7 a 10 implementadas e verificadas em Linux. Instalador da etapa 11 gerado para Windows x64, com homologação pendente. Ainda falta homologar a interface e a integração no Windows. As decisões D1 a D8 estão em [Requisitos](REQUIREMENTS.md). Uma dependência pendente limita a aceitação da parte afetada. Testes simulados não comprovam compatibilidade com o ambiente hospitalar.

## Critérios comuns a todas as etapas

Após cada implementação, executar Ruff para lint e conferência de formatação, Mypy e Pytest. Manter pre-commit e CI funcionais, registrar os resultados e atualizar a documentação das decisões aprovadas. Usar dados sintéticos, diretórios temporários e Firebird simulado nos testes automatizados. A CI nunca acessará a rede hospitalar. Conferir privacidade e integridade nos cenários da etapa.

## 1. Base do projeto e núcleo de processamento

- Configurar a [estrutura mínima e as dependências iniciais](ARCHITECTURE.md), pre-commit e GitHub Actions. Modelar em memória as datas e a classificação recebida do Firebird.
- **Aceite** — Em ambiente limpo, as verificações comuns passam sem GUI, OCR ou banco. Testes distinguem internação de atendimento e comprovam que substituir a data de digitalização registra a ocorrência sem alterar a data do nome (RF03, RF04, RF07).

**Verificação local** — Oito testes com dados sintéticos passaram em ambiente virtual Linux com Python 3.14, incluindo datas coincidentes sem substituição e ausência da data clínica obrigatória. Ruff, formatação e Mypy passaram. A execução no Windows está configurada na CI e aguarda verificação remota.

## 2. Entrada e leitura de PDFs

- Implementar descoberta e leitura independente da interface (RF01, RF02, RF08).
- **Aceite** — Testar seleção individual, subpastas, arquivos já padronizados, lotes de 1 e 100 itens, PDFs de uma e várias páginas e um arquivo inválido. Conferir contagem, imagens das páginas extremas e hash contra valores esperados. A leitura mantém os bytes originais e identifica o erro por arquivo.

**Verificação local** — Seis testes de leitura com arquivos sintéticos cobrem os critérios acima, incluindo PDFs vazios, inválidos e arquivo ausente. Os oito testes da etapa anterior continuam passando. Ruff, formatação e Mypy passaram em Linux com Python 3.14. Validação no Windows pendente.

## 3. OCR e layouts

**Ajuste local dos quatro layouts** — O OCR inclui Ambulatorial e a posição alternativa dos campos de Radiologia. A comparação local em Linux com o gabarito original de 34 PDFs distintos usou 13 exemplos de Internação, 13 de Ambulatorial, 5 de Radiologia e 3 de Hemodinâmica. A conferência foi literal, sem consulta ao Firebird ou movimentação dos documentos.

| Campo | Antes | Depois |
| --- | ---: | ---: |
| Layout | 15/34 | 34/34 |
| Prontuário | 2/34 | 34/34 |
| Registro | 2/34 | 33/34 |
| Par de identificadores | 1/34 | 33/34 |
| Digitalizador | 0/34 | 32/34 |
| Todos os campos | 0/34 | 31/34 |

As duas divergências de nome envolvem apenas espaços. Um registro de Ambulatorial exige conferência no original. A primeira rodada separou 24 documentos para ajuste e 10 para validação. Nesses 10, o primeiro ajuste acertou 7 pares e 6 documentos completos. A revisão seguinte usou as divergências desse grupo. Os números finais descrevem os exemplos conhecidos. Validar com novos PDFs e homologar no Windows. A ferramenta de calibração local fica para uma etapa posterior.

- Preparar imagens, reconhecer layouts, extrair os três campos impressos e consultar a data de criação do arquivo. Validar D1 com modelos sintéticos representativos.
- **Aceite** — Comparar resultados com campos conhecidos por layout, incluindo rotação, inclinação, ruído e baixa qualidade. Demonstrar seleção manual de template e revisão de layout ou identificadores incertos segundo os critérios aprovados. Registrar resultados por campo. Conferir se a data de criação prevalece sobre qualquer data impressa.

**Validação parcial** — Em Linux com Tesseract 5.3.4 e português, os três exemplos artificiais produziram os valores esperados em cada campo. Os testes comparam texto exato e disponibilidade da pontuação.

| Exemplo sintético | Prontuário | Registro | Digitalizador | Criação simulada |
| --- | --- | --- | --- | --- |
| Internação, sem rotação | 123456 | 789012 | ANA TESTE | 07/05/2025 |
| Radiologia, rotações opostas de 90° | 123456 | 789012 | ANA TESTE | 07/05/2025 |
| Hemodinâmica, 180°, inclinação de 3°, ruído e contraste reduzido | 123456 | 789012 | ANA TESTE | 07/05/2025 |

Também foram testados modelo ambíguo, seleção manual e identificadores duvidosos. Na verificação local dos exemplos autorizados, cada primeira página foi combinada em memória com a mesma folha final fictícia. As seis leituras numéricas e o nome coincidiram com a conferência visual. Os PDFs permanecem fora do repositório e da CI.

| Modelo preliminar | Pontuação do prontuário | Pontuação do registro | Pontuação do nome |
| --- | ---: | ---: | ---: |
| Internação | 96,07 | 96,35 | 91,00 |
| Radiologia | 95,96 | 96,35 | 91,00 |
| Hemodinâmica | 86,09 | 96,59 | 91,00 |

Uma amostra por modelo não permite estimar a taxa de erro. A pontuação é informativa. A data do teste vem do arquivo simulado, que difere da data impressa. Validação local em Linux com 26 testes aprovados, Ruff e Mypy sem erros. Conferir a criação em Windows e na rede de origem durante a homologação.

## 4. Consulta ao Firebird

- Definir o contrato de consulta e simular respostas. Selecionar o driver e integrar o SQL fornecido após D2.
- **Aceite** — Verificar parâmetros e todos os campos de RF03. Testar retornos válidos, vazios, ambíguos, divergentes e conexão indisponível. Testar baixa confiança com o par confirmado para o mesmo atendimento e com identificadores divergentes. Layout nunca altera o tipo retornado. Homologar separadamente a conexão somente leitura em ambiente autorizado com dados fictícios.

**Verificação local** — 45 testes automatizados passaram, incluindo 19 da etapa 4 com Firebird simulado. Ruff, formatação, Mypy e verificação das dependências passaram. Em verificação manual separada, o Firebird 3.0.11 embarcado no Linux com base temporária sintética retornou o interno, o externo e nenhum atendimento para o par ausente. A transação somente leitura recusou escrita. O servidor hospitalar não foi acessado.

**Compatibilidade a partir do instalador 0.1.1** — Os testes automatizados simulam as duas APIs. Em ensaios manuais separados no Linux com Python 3.14, cada combinação abaixo passou na consulta da constante, nas consultas de interno, externo e par ausente, na preservação dos zeros à esquerda e na recusa de alteração de um registro sintético. A validação usou UTF8.

| Firebird | Ensaio local | Driver |
| --- | --- | --- |
| 2.0.5.13206 | Servidor local em 127.0.0.1 com cliente 5.0.4 | FDB 2.0.4 |
| 2.5.9 | Embarcado | FDB 2.0.4 |
| 3.0.11, 4.0.7 e 5.0.4 | Embarcados, cada um com seu cliente | firebird-driver 2.1.2 |

**Homologação pendente** — Validar no Windows a conexão protegida com o servidor 2.0.5 de homologação, o charset, os privilégios da conta e os resultados das junções com dados fictícios. A versão 2.1 e outras revisões intermediárias não foram ensaiadas individualmente.

## 5. Nome e movimentação

- Implementar a composição do caminho e a cópia verificada de RF04, com D3 definida. Testar o componente isoladamente antes da integração ao lote.
- **Aceite** — Conferir internos, externos, SEM-CPF, mês sem zero, caracteres incompatíveis, diretórios ausentes e origem igual ao destino. Simular colisão durante a cópia, perda de rede e hash divergente. Nenhuma falha sobrescreve o destino ou elimina o original. No sucesso, comprovar igualdade binária antes da remoção.

**Verificação local** — 17 testes da etapa 5 e 62 no total passaram em Linux, com Ruff, Mypy e pre-commit. As simulações incluíram colisão na publicação, interrupção de rede, cópia inválida, alteração da origem e falha ao removê-la. Validar separadamente o rename sem substituição, o comportamento de fsync, permissões e limites de caminhos no Windows e na unidade de rede mapeada.

## 6. Persistência local

- Integrar a correção SQL dos nomes mantendo o texto OCR original. Persistir RF06 a RF09 e as operações de transferência. Resolver D5, D8 e a proteção do banco em D7 para homologação.
- **Aceite** — Reabrir o SQLite e recuperar histórico, lotes, pendências, erros, datas, hashes, páginas, cadastro e configurações. Testar reversão de transação e expiração segundo a política aprovada. Conferir que os PDFs permanecem intactos e que credenciais não aparecem nas configurações.

**Verificação local** — 73 testes passaram no Linux com Python 3.14, incluindo 11 testes de persistência. Ruff, Mypy e pre-commit passaram. Foram verificadas reabertura, reversão de correções em lote, isolamento de pendências, detecção de repetição, prévia de expiração e falhas antes e depois da confirmação do destino.

**Pendências** — O prazo inicial é nulo e a limpeza fica desativada por decisão do usuário. A política de descarte dos identificadores (D5) e a proteção do banco no Windows (D7) estão pendentes. A reconciliação após reinício (D8) foi integrada na etapa 7.

## 7. Processamento integrado sem interface

- Orquestrar RF01 a RF09 com revisão e retomada. Resolver D2 sobre lotes mistos, D4 e D6. Integrar a recuperação de D8.
- **Aceite** — Em lote sintético, um erro não impede o próximo item e a parada conclui o atual. Exercitar cada motivo de revisão, correção e revalidação. Confirmar permanência dos pendentes na origem. Repetir um PDF e testar hashes diferentes para o mesmo par no lote e entre sessões. Verificar ausência de dupla contagem e de exclusão automática de duplicados. Interromper a operação antes e depois da publicação e conferir recuperação sem perda.

**Verificação local** — O processamento em duas fases foi testado com lotes mistos, PDFs repetidos, conflitos de identificadores e nomes, indisponibilidade do banco, falhas de OCR, interrupções e correção após reinício. Uma conferência manual com cópias dos três exemplos autorizados, OCR real e fonte de dados simulada reteve os dois documentos com o mesmo par e moveu o terceiro para uma pasta temporária. Os arquivos originais permaneceram intactos.

## 8. Interface PySide6

- Disponibilizar processamento, pendências, histórico, cadastro e configurações em português brasileiro. Integrar relatórios e opções de backup nas etapas seguintes.
- **Aceite** — No Windows, selecionar entradas, testar conexão, salvar e reabrir destino e retenção, cadastrar digitalizador e acompanhar tabela e progresso sem congelamento. Solicitar parada, reiniciar e corrigir uma pendência com o PDF ao lado dos campos, inclusive o layout (RF05 a RF07, RF12).

**Implementação e verificação local** — A interface executa o lote confirmado em segundo plano, permite interrupção e apresenta o PDF ao lado dos campos de correção. A suíte Linux passou com 96 testes, incluindo 13 de lote e 9 gráficos. Ruff, Mypy e pre-commit passaram. Em verificação manual separada com Qt sem tela, Firebird 3 embarcado, dados fictícios e Tesseract, a aplicação movimentou uma cópia temporária, confirmou o SHA-256 e gravou a conclusão no SQLite.

**Aceite no Windows pendente** — Validar os controles, o cliente Firebird do hospital, os caminhos, as permissões e o comportamento da unidade mapeada. Usar somente dados fictícios. Os relatórios estão descritos na etapa 9 e os backups na etapa 10.

## 9. Relatórios

- Integrar a área de relatórios e a exportação de RF10.
- **Aceite** — Comparar tela e PDF com totais calculados previamente por digitalizador, páginas e tipo. Combinar filtros de período e classificação em dados com datas clínicas e de digitalização diferentes, substituição registrada e reprocessamento sem recontagem.

**Verificação local** — Em Linux com Python 3.14, quatro conclusões sintéticas somaram dez páginas. O intervalo inclusivo selecionou três prontuários e seis páginas. Com o filtro externo, a tela e o PDF mostraram dois prontuários e cinco páginas, um com data substituta. O teste cobre correção de nome, tentativas repetidas com erro, período inválido, resultado vazio e preservação de arquivo existente. A inspeção visual incluiu a janela mínima e um PDF de três páginas com 75 digitalizadores fictícios. Ruff, formatação, Mypy, os 97 testes (sem omissões) e `git diff --check` passaram. Homologação no Windows pendente.

**Revisão do teste de exportação** — Após a falha de leitura de texto no CI do Windows, os testes gráficos passaram a usar a plataforma padrão do Qt no Windows e a manter `offscreen` no Linux. O teste de RF10 lê os bytes exportados com `pypdfium2` e confere a página do relatório sintético, o texto, os filtros, os totais e a ausência do nome do paciente. Em Linux com Python 3.14.2, o Qt e o `pypdfium2` extraíram o mesmo texto e os 130 testes passaram sem omissões. O Wine não carregou o Qt por falta de `icuuc.dll`. A causa da falha original permanece incerta.

A execução seguinte no Windows com Python 3.13 passou no teste de RF10 e registrou falha apenas no teste de backup.

## 10. Backup e recuperação

- Concluir D7 e implementar RF11 e as configurações restantes de RF12.
- **Aceite** — Executar backup manual e automático segundo a configuração aprovada, verificar proteção e retenção, restaurar uma cópia íntegra e comparar registros. Recusar cópia corrompida sem perder o banco ativo. Confirmar que a restauração não modifica PDFs.

**Implementação** — Em Configurações, a aba Backups permite escolher pasta, ativar a senha da sessão e criar, verificar ou restaurar cópias criptografadas. A política aprovada prevê execução diária com o aplicativo aberto e retenção dos 30 últimos automáticos. O banco ativo exige volume protegido.

**Verificação local** — Em Linux com Python 3.14, Ruff, formatação, Mypy, verificação das dependências e 102 testes passaram sem omissões. A primeira execução completa foi interrompida pelo ambiente e a repetição terminou com sucesso. Dados sintéticos cobriram restauração do histórico e das pendências, recuperação da versão anterior, preservação de PDFs, senha incorreta, alteração de bytes, falha de substituição, esquema incompatível e rotação no 31º dia. A simulação de retenção usou derivação de chave simulada nos dias adicionais. Os testes de criptografia e interface usaram a derivação real. Conferidas visualmente as abas de Configurações e exercitada a reabertura após recuperação.

**Revisão do teste de backup** — Após o tempo excedido no Windows com Python 3.13, o teste gráfico passou a aguardar até 30 segundos para configurar e concluir o primeiro backup automático, mais até 30 segundos para cada operação manual de criação e verificação. Em caso de atraso, informa a operação e o estado da thread. Em Linux com Python 3.14.2, os 130 testes passaram sem omissões. Em execução isolada, o teste também passou com atraso artificial de seis segundos antes do backup automático. A causa do atraso e o resultado da revisão no Windows aguardam confirmação.

**Homologação pendente** — Confirmar no Windows a proteção do volume, permissões, custódia das senhas, disponibilidade da pasta de backup e recuperação no ambiente do hospital. A rotação de backups não autoriza descarte do histórico (D5).

## 11. Distribuição e homologação

**Teste no Windows** — O usuário confirmou o funcionamento geral do programa. A conexão ao Firebird e a validação das consultas do hospital permanecem pendentes.

**Identidade visual** — A janela e o instalador usam a marca SAME digital. O nome técnico da pasta e a chave de instalação foram mantidos para compatibilidade. Conferir a atualização e o ícone no Windows durante a homologação.

- Empacotar dependências aprovadas, preparar instalador autossuficiente e atualizar o README com instalação, uso e recuperação.
- **Aceite** — Instalar em Windows limpo sem ferramentas de desenvolvimento. Executar fluxo sintético completo, incluindo OCR, Firebird de homologação, unidade mapeada, revisão, relatório e restauração. Verificar ausência de serviços externos, dados reais e segredos no pacote. Confirmar as garantias de publicação sem sobrescrita e recuperação após desconexão na rede de homologação.

**Implementação** — Instalador por usuário para Windows x64, com Python incorporado, bibliotecas da aplicação, OCR em português, cliente Firebird 5.0.4 candidato, desinstalador e manifesto SHA-256. O fluxo manual do GitHub Actions prepara o artefato e testa a instalação em um executor Windows sem acessar a rede hospitalar. O [roteiro de homologação](HOMOLOGACAO.md) cobre o aceite.

**Verificação local** — No Linux com Python 3.14, Ruff, formatação, Mypy, 110 testes sem omissões e `git diff --check` passaram. O pacote foi compilado com NSIS e extraído novamente, com os 839 arquivos conferidos pelo manifesto. Em ensaio local com Wine 9 a instalação silenciosa criou o atalho. O cliente Firebird carregou sem conexão, o OCR reconheceu dígitos sintéticos com português e a cópia criptografada do SQLite foi restaurada. A desinstalação preservou o arquivo de controle. A compilação final foi novamente conferida por extração após ajuste do nome intermediário e comentário para o Mypy.

**Limitações e aceite pendente** — O Wine precisou de uma DLL de seu próprio ambiente e de ajuste nos fluxos de console. A autoverificação completa no Wine parou no carregamento do NumPy por falta da função `ucrtbase.dll.crealf` no emulador. A autoverificação em Linux passou com carregamento do cliente simulado. O fluxo remoto não foi executado. Validar a interface instalada em Windows limpo, permissões, licenças e assinatura, volume protegido, consultas ao servidor autorizado, lote misto, revisão, relatório, recuperação e testes de concorrência e desconexão na unidade mapeada. A aplicação não está liberada para produção.


**Atualização 0.1.1** — Instalador recompilado com FDB e plugin de autenticação legada. O SHA-256 do executável e os 855 arquivos do manifesto foram conferidos por extração. Os dois drivers carregaram o cliente Windows no Wine sem conexão. FDB também carregou a biblioteca local com Python 3.13.8. Em Linux com Python 3.14.2 passaram Ruff, formatação, Mypy, verificação de dependências e 130 testes sem omissões. A configuração foi inspecionada visualmente nos dois modos. A execução integrada do instalador em Windows limpo continua pendente.

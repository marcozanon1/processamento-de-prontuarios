# Plano e critérios de aceite

**Homologação parcial. Uso em produção ainda não liberado.** Etapas 1 a 10 implementadas com verificações locais em Linux. Instalador x64 gerado e conferido parcialmente. O usuário confirmou funcionamento geral no Windows, sem especificar versão ou ensaios. Conexão e consultas hospitalares ainda não foram validadas nessa estação.

## Pendências

- **D5** — Definir retenção de hashes e pares. Manter somente a prévia de expiração.
- **D1** — Validar OCR com novos documentos e criação de arquivos na rede. Calibração local fica para etapa posterior.
- **Windows** — Executar o [roteiro de homologação](HOMOLOGACAO.md), incluindo Firebird 2.0.5, DPAPI, volume protegido, unidade mapeada e recuperação. Testes locais e CI não substituem o aceite hospitalar.

## Critérios comuns

Após cada implementação, com ambiente virtual ativo, executar `python -m pre_commit run --all-files` (Ruff, formatação, Mypy e Pytest) e `git diff --check`. Manter a CI funcional. Registrar resultados, omissões, falhas e limitações. Atualizar decisões afetadas. Validar privacidade e integridade em cada etapa.

Testes automatizados com dados sintéticos, pastas temporárias e Firebird simulado. CI sem rede hospitalar. Para OCR, confirmar `por` em `tesseract --list-langs`. Para interface, executar testes gráficos e inspecionar as telas alteradas.

## Aceite por etapa

IDs e decisões em [Requisitos](REQUIREMENTS.md).

| Etapa | Evidência necessária |
| --- | --- |
| 1. Núcleo | Testar sem GUI, OCR ou banco. Distinguir internação e atendimento, recusar data clínica ausente e registrar substituição de data sem alterar o nome. |
| 2. PDFs | RF01, RF02 e RF08. Cobrir arquivo individual, subpastas, nomes padronizados, lotes de 1 e 100, uma ou várias páginas e itens inválidos. Conferir páginas extremas, contagem, bytes, hash e erro por item. |
| 3. OCR | Comparar cada campo por layout com gabarito sob rotação, inclinação, ruído e baixa qualidade. Exercitar seleção manual e revisão. Criação do arquivo prevalece sobre data impressa. |
| 4. Firebird | RF03. Conferir parâmetros, campos, ambos os drivers, baixa confiança, par divergente, ausência, ambiguidade e indisponibilidade. Layout não muda o tipo. Homologar leitura com dados fictícios. |
| 5. Movimentação | RF04 e D3. Cobrir ambos os tipos, CPF ausente, mês, caracteres inválidos, criação de pastas e mesmo arquivo. Simular colisão durante cópia, rede indisponível, hash divergente, origem alterada e falha de remoção. Sem perda ou sobrescrita. |
| 6. SQLite | Reabrir e conferir RF06 a RF09, migração, reversão de correções e prévia D5. Preservar PDFs e excluir credenciais das configurações. |
| 7. Lote | Testar lotes mistos, falha isolada, parada, revisão e revalidação de cada pendência. Repetir hashes e pares conflitantes no lote e entre sessões. Interromper antes e depois da publicação e recuperar conforme D8. |
| 8. Interface | RF05 a RF07 e RF12. No Windows, testar seleção, progresso, parada, reabertura, configurações, conexão salva, cadastro, exclusão e correção com PDF visível. |
| 9. Relatórios | Comparar tela e PDF com totais conhecidos por nome, páginas e tipo. Combinar filtros, datas clínicas distintas da digitalização, substituição, correção e reprocessamento. Cobrir intervalo inválido, resultado vazio e arquivo existente. |
| 10. Backup | RF11 e D7. Testar agendamento após reabertura, manual independente, rotação no 31º dia, formatos antigos, corrupção, chave incorreta, falha de troca e recuperação da versão anterior sem alterar PDFs. |
| 11. Distribuição | Atualizar README de instalação, uso e recuperação. Em Windows limpo, instalar offline e executar fluxo sintético completo com rede autorizada, concorrência e desconexão. Sem serviços externos, dados reais ou segredos no pacote. |

## Evidências e limites

- **Linux, Python 3.14** — Última suíte registrada com 170 testes aprovados. Inclui exclusão entre homônimos, cancelamento, preservação da produtividade e recuperação do esquema 1. Proteção DPAPI simulada. Inspeção visual de cadastro, conexão, backups e relatórios. Ensaio integrado com Qt, Tesseract e Firebird 3 embarcado confirmou transferência, hash e conclusão local.
- **OCR** — 34 PDFs conhecidos (13 Internação, 13 Ambulatorial, 5 Radiologia, 3 Hemodinâmica), sem consulta ou movimentação. Acertos literais em 34 layouts, 34 prontuários, 33 registros, 33 pares, 32 nomes e 31 documentos completos. Duas diferenças de espaços e um registro ambulatorial a conferir. Os 10 exemplos reservados após o ajuste inicial com 24 também orientaram correções posteriores. Não há validação independente.
- **PDF já arquivado** — Confirmação individual e substituição da conclusão local implementadas. Testes sintéticos de aceitação, recusa, reversão de falha no SQLite e divergência dos arquivos e inspeção visual em Linux. Homologação no Windows pendente.
- **Histórico** — Paciente ao lado de Arquivo, sem coluna de lote. Cores alternadas por coluna e datas no padrão de Processamento. Teste gráfico e inspeção visual com dados fictícios no Linux. Homologação no Windows pendente.
- **Pendências** — Lista ajustável com arquivo e motivos agrupados por tentativa. Progresso do lote e da revalidação na própria tela. Verificação gráfica local em Linux a 960 × 640 e 1160 × 740. Homologação no Windows pendente.
- **Navegação** — Menu lateral disponível durante a prévia, a pausa e o processamento. Testes gráficos e inspeção visual em Linux com Firebird simulado. Homologação no Windows pendente.
- **Processamento** — Pausa e retomada na mesma sessão implementadas na prévia e no lote. Testes gráficos locais com dados sintéticos e inspeção visual no Linux. Homologação no Windows pendente.
- **Consulta externa** — A consulta usa `EXISTS` para verificar a matrícula em FCCTAEXT. Teste sintético em SQLite em memória cobre ausência de conta, várias contas na mesma matrícula e dois atendimentos com campos idênticos. Homologação dessa alteração pendente no Firebird hospitalar.
- **Firebird** — Ensaios manuais sintéticos em Linux e UTF8 confirmaram constante, interno, externo, par ausente, zeros iniciais e recusa de escrita. FDB 2.0.4 com servidor 2.0.5.13206 e cliente 5.0.4, além de 2.5.9 embarcado. firebird-driver 2.1.2 com 3.0.11, 4.0.7 e 5.0.4 embarcados. Versões intermediárias como 2.1 não foram ensaiadas individualmente.
- **CI Windows 3.13** — RF10 passou após revisão. Teste de backup excedeu o tempo. Limite revisado de 30 segundos por operação passou em Linux e aguarda confirmação no Windows.
- **Instalador 0.1.1** — SHA-256 e 855 arquivos conferidos por extração. Ambos os drivers carregaram o cliente no Wine sem conexão. Autoverificação completa limitada por incompatibilidades de DLL no Wine. Em Linux, cliente simulado. Fluxo remoto do instalador e execução integrada em Windows limpo pendentes.

# SAME Digital — proposta de aprimoramento da leitura

**Situação em 23/12/2026 — proposta para avaliação futura.** O aprendizado adaptativo ainda não foi implementado. Este documento registra a conversa para orientar uma próxima etapa de desenvolvimento.

## Objetivo

Como aproveitar as correções feitas na tela **Pendências** para melhorar as próximas leituras? A prioridade é reduzir o trabalho manual sem aumentar o risco de arquivar um PDF no atendimento errado.

## Ponto de partida

O SAME Digital já usa Tesseract em português, regiões de leitura por modelo e técnicas de tratamento de imagem. Em **Processamento**, lê prontuário e registro na primeira página e digitalizador na última. O operador pode corrigir os campos em **Pendências**. O Firebird valida o par prontuário e registro, e o SQLite guarda o histórico das tentativas e os vínculos com digitalizadores.

A tela **Verificação** analisa possíveis misturas de pacientes em um fluxo independente. A proposta inicial trata das leituras de Processamento e das correções em Pendências.

## Abordagem recomendada

Começar com ajustes locais das estratégias de leitura, usando as bibliotecas existentes e o SQLite. Essa primeira etapa dispensa serviços externos, treinamento de um novo modelo e placa de vídeo dedicada.

1. **Identificar o erro.** Após uma correção manual de prontuário ou registro, conferir o hash do PDF e revalidar o par no Firebird. Se houver um único atendimento consistente, comparar em memória a leitura original com a correção. Contabilizar padrões como confusão entre 6 e 8, perda de zero inicial ou duplicação de dígito.
2. **Testar novas leituras.** No mesmo documento, experimentar recortes deslocados, ampliação, contraste, remoção de ruído, correção de inclinação, binarização e configurações do Tesseract. Registrar quais estratégias recuperaram exatamente o valor confirmado. Uma correção isolada não demonstra qual estratégia funciona melhor.
3. **Separar os resultados por modelo e campo.** Manter estatísticas próprias para Internação, Radiologia, Hemodinâmica e Ambulatorial. Distinguir as duas posições dos campos de Radiologia. Um ajuste que melhora o prontuário pode prejudicar a leitura do registro.
4. **Priorizar estratégias comprovadas.** Depois de validar o ganho em documentos independentes, usar os resultados para ordenar as tentativas de OCR. Limitar as tentativas adicionais e medir o impacto no tempo por PDF. Manter a possibilidade de voltar à configuração original.

Por exemplo, se o OCR lê `12345` e o operador confirma `012345`, um recorte mais largo à esquerda pode recuperar o dígito perdido. O programa poderá priorizar esse recorte em documentos semelhantes. Nunca deverá acrescentar um zero por suposição.

## Digitalizadores

Usar os vínculos corrigidos manualmente para sugerir um cadastro quando uma variação do nome voltar a aparecer. Preservar o texto original do OCR e identificar o cadastro pelo ID. Exigir confirmação em caso de homônimos ou associações conflitantes. A confirmação do digitalizador cabe ao operador.

## Segurança e limites

- Manter o aprendizado local. Gravar no SQLite apenas as estatísticas necessárias por modelo, campo, estratégia e tipo de erro. Evitar duplicar imagens, recortes ou identificadores de pacientes para aprendizado.
- Preservar os zeros iniciais. Nunca substituir dígitos automaticamente com base na frequência de erros nem experimentar combinações de números no Firebird até encontrar um atendimento.
- Manter o Firebird somente para leitura. Antes do arquivamento, exigir validação do par no mesmo atendimento. Se as leituras divergirem ou a consulta for ambígua, inconsistente ou indisponível, encaminhar para revisão. Uma falha de conexão não é evidência de erro do OCR.
- Executar OCR e consultas fora da thread gráfica. Preservar as regras de revisão, duplicidade e transferência.

## Acompanhamento e validação

Foi sugerida uma seção **Configurações → Aprendizado do OCR** para ativar, desativar ou redefinir os ajustes sem apagar o histórico operacional. Exibir por período, modelo e campo os documentos analisados, acertos na primeira tentativa, recuperações após nova leitura, correções manuais, padrões de erro e tempo de processamento.

Comparar a configuração original e a adaptativa com o mesmo conjunto de documentos fictícios ou anonimizados, separado dos exemplos usados para ajustar a leitura. Conferir os resultados com um gabarito, incluindo pares incorretos que correspondam a atendimentos existentes. Medir também os erros aceitos indevidamente. A redução de pendências, sozinha, não comprova maior precisão.

Os percentuais citados na conversa eram ilustrativos. Ainda falta definir a quantidade mínima de exemplos, os critérios de adoção e reversão dos ajustes e os limites de tempo aceitáveis. O ganho real depende dos testes e da homologação.

## Alternativa futura

Avaliar treinamento complementar do Tesseract ou um modelo próprio de OCR local se os ajustes de leitura forem insuficientes. Essa opção exige exemplos revisados, proteção dos dados, validação independente e manutenção adicional.

## Referências do projeto

- [Requisitos de leitura, validação e revisão](REQUIREMENTS.md)
- [Arquitetura do PDF e OCR](ARCHITECTURE.md#pdf-e-ocr)
- [Homologação no Windows](HOMOLOGACAO.md)

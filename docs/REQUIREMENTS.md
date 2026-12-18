# Requisitos e pontos de decisão

Síntese do [contexto do projeto](../PROJECT_CONTEXT.md). Os identificadores facilitam a revisão do [plano](ROADMAP.md). As questões no fim deste documento permanecem abertas.

## Requisitos funcionais

| ID | Comportamento esperado |
| --- | --- |
| RF01 | Selecionar PDFs ou uma pasta com busca recursiva. Processar inclusive arquivos já nomeados no padrão. O cenário previsto é de cerca de 1 a 100 PDFs A4 digitalizados, sem texto pesquisável. Lotes mistos são permitidos. |
| RF02 | Identificar automaticamente o layout, permitir correção manual e aplicar Tesseract com pré-processamento para rotação, inclinação, ruído e baixa qualidade. Usar templates independentes, preferencialmente com coordenadas relativas. Extrair prontuário e registro da primeira página, digitalizador da última e data de digitalização da criação do arquivo de origem. Contar todas as páginas. |
| RF03 | Consultar o Firebird por prontuário e registro, com parâmetros e acesso somente leitura. Obter nome, CPF, registro, prontuário, convênio, classificação e data correspondente. Mesmo com baixa confiança, aceitar o par se confirmado para o mesmo atendimento. Somente o Firebird determina se o prontuário é interno ou externo. |
| RF04 | Gerar o nome e o caminho conforme as regras abaixo. Configurar a raiz pela interface, persistir a escolha e criar diretórios ausentes na unidade mapeada. Preservar os bytes do PDF, nunca sobrescrever automaticamente e remover a origem apenas após confirmar a integridade no destino. Preservar o original em caso de falha. |
| RF05 | Processar automaticamente itens válidos. Exibir tabela com dados extraídos, resultados, status e barra de progresso. Manter a interface responsiva, isolar erros por item e atender à interrupção após concluir o documento atual. |
| RF06 | Persistir pendências entre sessões e manter os arquivos não resolvidos na origem. Exibir o original ao lado dos campos editáveis. Permitir revisão nos casos listados abaixo. |
| RF07 | Permitir cadastro manual. Preservar cada nome lido, mesmo com baixa confiança. Corrigir nomes por SQL local. Se não for possível identificar a data de digitalização, usar a data de processamento e registrar a substituição. |
| RF08 | Identificar igualdade binária inicialmente por SHA-256. Não contar o mesmo documento novamente nem excluir ou substituir duplicados automaticamente. Distinguir igualdade binária de PDFs diferentes com o mesmo par registro e prontuário. |
| RF09 | Persistir em SQLite via sqlite3 o histórico individual completo, dados necessários do paciente, lotes, digitalizadores, páginas, datas de digitalização e processamento, indicação de substituição, hashes, pendências, erros e configurações não sigilosas. Permitir configurar a retenção do histórico. Iniciar sem prazo e sem limpeza. Enquanto D5 estiver pendente, calcular apenas uma prévia. Seu descarte deve preservar os PDFs armazenados. |
| RF10 | Exibir totais de prontuários e páginas por digitalizador e totais de prontuários internos e externos. Filtrar por período personalizado e tipo. Usar a data de digitalização ou sua substituta registrada. Exportar em PDF. |
| RF11 | Oferecer backup manual e diário com o aplicativo aberto. Manter os 30 últimos automáticos e preservar as demais cópias. Criptografar com senha por sessão, verificar a integridade e restaurar com preservação da versão anterior. |
| RF12 | Organizar a interface em Processamento, Pendências, Histórico, Relatórios, Cadastro de digitalizadores e Configurações. Permitir configurar e testar a conexão Firebird e ajustar destino, retenção do histórico e backups. |

### Layouts e revisão

A primeira página tem quatro layouts com modelos preliminares de OCR. São eles Internação, Radiologia, Hemodinâmica e Ambulatorial. A posição alternativa dos campos em Radiologia pertence ao mesmo layout.

Exigem revisão a identificação de layout malsucedida, a falta de prontuário ou registro, o retorno ausente ou inconsistente do Firebird, o digitalizador ausente, a colisão de nomes e os PDFs distintos com o mesmo par de identificadores. A data de criação indisponível, por si só, tem a substituição prevista em RF07.

### Nome e destino

```text
{nome_paciente}_{cpf}_{AAAA-MM-DD}_{registro}_{prontuario}_{convenio}.pdf
{pasta_raiz}\{tipo_prontuario}\{ano}\{mes}\{nome_arquivo}.pdf
```

Usar o nome do convênio e somente dígitos do CPF, preservando zeros iniciais. Usar SEM-CPF quando ausente. Converter o texto para maiúsculas sem acentos, aparar espaços externos e substituir cada caractere inválido no Windows por hífen. A data do nome também determina o ano e o mês da pasta, com mês sem zero à esquerda. Para interno, usar a data de internação. Para externo, usar a data de atendimento. Exemplo fictício para atendimento em 9 de abril de 2025 na raiz configurada:

```text
externo\2025\4\PACIENTE TESTE_SEM-CPF_2025-04-09_123_456_TESTE.pdf
```

## Requisitos não funcionais

- **Ambiente.** Python em uma estação Windows, PySide6 em português brasileiro, interface moderna e minimalista, sem autenticação própria. Distribuição por instalador autossuficiente.
- **Privacidade.** Processamento local, sem APIs externas ou nuvem. A rede interna atende ao Firebird e aos diretórios hospitalares. Seguir as políticas do hospital, proteger credenciais preferencialmente pelo Windows e manter o banco em volume protegido e criptografar os backups. Minimizar dados pessoais em logs, inclusive caminhos que revelam nome e CPF.
- **Desenvolvimento.** Adotar dados sintéticos para atender às duas orientações do projeto. Nunca fornecer dados reais, documentos médicos ou credenciais a agentes de IA. Não versionar prontuários, bancos, backups ou credenciais. Simular Firebird nos testes e impedir acesso hospitalar pela CI.
- **Qualidade.** Núcleo independente da interface, responsabilidades separadas, sem ciclos, identificadores de código em inglês e tipos explícitos. Aplicar as verificações do [plano](ROADMAP.md) após cada implementação.

## Inconsistências, riscos e decisões em aberto

| ID | Questão a resolver | Impacto |
| --- | --- | --- |
| D1 | Quatro layouts de primeira página confirmados. As pontuações são informativas. O nome ausente requer revisão e os números dependem de confirmação conjunta no Firebird. | Validar os recortes com mais exemplos e a disponibilidade da data de criação no compartilhamento de origem. |
| D2 | Servidor Firebird 2.0.5 informado pelo usuário. Selecionar FDB para 2.x a partir de 2.0.5 e firebird-driver para 3 ou superior. Consultas verificadas em bases sintéticas nas séries 2, 3, 4 e 5. Homologar proteção do tráfego, cliente, charset, tipos dos identificadores, comportamento dos zeros iniciais e cardinalidade das junções no ambiente de homologação. Múltiplas linhas seguem para revisão. | Condiciona driver e validação. Encaminhar cada PDF à pasta do tipo retornado, inclusive em lotes mistos. |
| D3 | Normalização definida acima. A implementação preserva o original se o nome ultrapassar 255 unidades UTF-16 ou se os caminhos apontarem para o mesmo arquivo. | Sem truncamento automático. Validar limites do caminho completo e publicação exclusiva na unidade mapeada. |
| D4 | PDFs diferentes com o mesmo par no lote exigem revisão de ambos antes de mover. Se já existir um arquivado, preservar esse arquivo e revisar o novo. | O SHA-256 impede registrar a mesma conclusão duas vezes. Conflitos de nomes preservam a origem e o destino. |
| D5 | Por quanto tempo preservar hashes e pares de identificadores após expirar o histórico? Manter pendências abertas e operações em conferência fora da prévia de expiração. | Apagar todas as evidências impede garantir deduplicação futura. Retê-las exige política aprovada. |
| D6 | Permitir correção do modelo, prontuário, registro e digitalizador. Conferir o hash da origem e validar novamente o par no Firebird. | Classificação e data clínica continuam vindo do Firebird. |
| D7 | Decidido pelo usuário. Volume protegido para o SQLite, backups criptografados com senha por sessão, automáticos diários com o aplicativo aberto e retenção dos últimos 30. Pasta configurável. | Homologar volume, pastas, permissões sobre nomes com CPF, custódia das senhas e recuperação no Windows antes do uso operacional. |
| D8 | Conferir as transferências interrompidas na abertura e antes do lote. Somente confirmar uma movimentação se já havia verificação gravada, o destino confere e a origem está ausente com a pasta acessível. | Em caso de dúvida, preservar as cópias e encaminhar para conferência. |

# Instruções do projeto

## Antes de alterar o projeto

- Consulte [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md) para entender os requisitos e as regras de negócio. A seção “Primeira tarefa do agente” descreve o planejamento inicial, já aprovado.
- Confira o escopo e os critérios de aceite em [docs/ROADMAP.md](docs/ROADMAP.md), as decisões em [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md) e os limites dos módulos em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Consulte o [README.md](README.md) para preparar o ambiente e executar a aplicação.
- Trabalhe incrementalmente na etapa solicitada. Não antecipe funcionalidades nem invente regras de negócio. Preserve alterações existentes na área de trabalho.
- Ao concluir uma etapa ou receber uma decisão do usuário, atualize a documentação afetada e o estado abaixo. Diferencie implementação, verificação local e homologação.

## Estado atual

- O usuário confirmou o funcionamento geral no Windows. A conexão e as consultas ao Firebird 2.0.5 ainda não foram testadas nessa estação. A homologação segue parcial.
- O aplicativo se chama **SAME digital**. O PNG original está em `src/prontuarios/presentation/logo.png` e o ícone do Windows em `installer/same.ico`. Preserve o identificador interno `Prontuarios` para manter o histórico e a atualização das instalações existentes.
- O teste de conexão classifica falhas dos dois drivers e mostra mensagens fixas sem dados da conexão. A confirmação no Windows com o servidor do hospital segue pendente.
- O OCR inclui o layout Ambulatorial e uma variação de Radiologia. Os 34 exemplos e o gabarito em `examples/ocr/Gabarito.json` são locais. Validar com novos documentos antes da homologação. A ferramenta de calibração local fica para uma etapa posterior.
- A exportação de RF10 passou no CI do Windows com Python 3.13 após a revisão do teste. Nessa execução, o teste de backup excedeu o tempo de espera. O novo limite de 30 segundos por operação passou em Linux e aguarda confirmação no Windows.
- As etapas 1 a 5 e 7 a 10 estão implementadas e foram verificadas em Linux. O fluxo integrado inclui quatro modelos de OCR, consulta ao Firebird, processamento em lote, movimentação verificada, retomada de pendências e interface PySide6.
- A persistência SQLite da etapa 6 está integrada. Permanecem pendentes a política de retenção dos identificadores de duplicidade e a proteção do banco local. A limpeza está desativada, mesmo com prazo configurado. Permita apenas a prévia de expiração.
- A etapa 9 inclui relatórios de produtividade e exportação em PDF (RF10). A etapa 10 inclui backup e recuperação (RF11 e RF12). O instalador Windows x64 da etapa 11 foi gerado e conferido parcialmente em Linux e Wine. Consulte [o roteiro de homologação](docs/HOMOLOGACAO.md).
- A aplicação ainda está em desenvolvimento. O servidor do hospital é Firebird 2.0.5. O instalador 0.1.1 usa FDB para 2.x a partir de 2.0.5 e firebird-driver para 3 ou superior. Preserve a seleção explícita sem repetir login com outro driver. O cliente 5.0.4 foi testado localmente com servidor 2.0.5 em Linux. Falta homologar a combinação em Windows, a proteção do tráfego, a codificação, as consultas no hospital e a unidade mapeada.

## Arquitetura e desenvolvimento

- Mantenha o monólito modular em `src/prontuarios/`. Concentre regras em `domain`, casos de uso em `application`, adaptadores em `infrastructure` e interface em `presentation`. Componha a aplicação em `main.py`.
- Mantenha o núcleo independente do Qt e dos drivers. Use tipos explícitos e identificadores em inglês. Escreva a interface em português brasileiro.
- Execute OCR, consultas e transferências fora da thread da interface. Use uma conexão SQLite por thread e transações curtas, sem mantê-las abertas durante operações de rede.
- Centralize dependências em `pyproject.toml`. Verifique compatibilidade, manutenção e licença antes de adicionar pacotes. Mantenha os hashes de distribuição em installer/windows.lock.json e a lista de módulos em installer/modules.txt atualizados. Não versione build/ ou dist/.

## Regras que devem ser preservadas

- Somente o Firebird determina o tipo e a data clínica. Consulte por prontuário e registro com parâmetros e acesso somente leitura. Aceite baixa confiança do OCR se o banco confirmar o par para o mesmo atendimento. Processe lotes mistos conforme o tipo de cada documento.
- Use a data de internação ou atendimento no nome e no caminho. Para produtividade, use a criação do arquivo de origem. Quando indisponível, registre a substituição pela data de processamento.
- Preserve o nome original do digitalizador. Corrija o vínculo no SQLite e encaminhe nomes ausentes para revisão. Ao corrigir modelo ou identificadores, confira o hash e revalide o par no Firebird.
- Compare os documentos antes de mover. Se PDFs diferentes tiverem o mesmo par no lote, mantenha ambos na origem para revisão. Se um já estiver arquivado, preserve-o e revise o novo. Não exclua nem substitua duplicados automaticamente.
- Preserve os bytes originais. Nunca sobrescreva o destino. Verifique SHA-256, registre a confirmação local e confira a origem antes de removê-la. Em caso de dúvida após interrupção, preserve as cópias e encaminhe para conferência.
- Nos relatórios, conte cada documento concluído uma única vez. Exclua tentativas incompletas, erros e repetições da contagem. O descarte de histórico nunca deve remover PDFs.

## Privacidade e testes

- Use exclusivamente dados fictícios ou anonimizados no desenvolvimento. Nos testes automatizados, use dados sintéticos, diretórios temporários e Firebird simulado. Nunca conecte a CI à rede hospitalar.
- Não envie prontuários, dados pessoais ou credenciais a agentes de IA ou serviços externos. Não inclua dados pessoais, caminhos identificáveis ou segredos nos logs.
- Mantenha `examples/`, PDFs, consultas locais fornecidas, bancos, backups e credenciais fora do Git. Não grave senhas do Firebird no SQLite. O SQLite não possui criptografia própria. Manter banco, catálogo e temporários em volume protegido e validar a proteção no Windows.
- Criptografar cada backup com senha por sessão. Nunca salvar a senha. Executar o automático diariamente com o aplicativo aberto após ativação da senha. Manter os últimos 30 automáticos da pasta e preservar manuais e cópias anteriores à restauração. Restaurar com conexões fechadas, após verificação de integridade e cópia do banco atual. Não alterar PDFs.
- Após cada implementação, com o ambiente virtual ativo, execute `python -m pre_commit run --all-files` para verificar Ruff, formatação, Mypy e Pytest. Confira também `git diff --check`.
- Para testes de OCR, confirme que `tesseract --list-langs` inclui `por`. Registre testes ignorados, falhas e limitações do ambiente. Valide mudanças da interface com os testes gráficos e confira visualmente as telas alteradas.

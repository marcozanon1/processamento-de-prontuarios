# Contexto do projeto

## Objetivo

O nome do aplicativo é **SAME digital**. O logotipo é o arquivo original fornecido pelo usuário, incluído em `src/prontuarios/presentation/logo.png`.

Desenvolver uma aplicação desktop em Python para automatizar a identificação, renomeação, movimentação e gerenciamento de prontuários médicos digitalizados, além de produzir relatórios de produtividade dos digitalizadores.

## Ambiente de execução

- Windows.
- Apenas uma estação de trabalho.
- Interface gráfica moderna e minimalista utilizando PySide6.
- Interface em português brasileiro.
- Sem autenticação própria.
- Execução integralmente local, sem APIs externas ou serviços em nuvem.
- Comunicação com o banco Firebird e com os diretórios de armazenamento pela rede interna do hospital.
- Distribuição por instalador Windows autossuficiente, incluindo as dependências necessárias.

## Requisitos funcionais

### Entrada de documentos

- Permitir selecionar arquivos PDF individualmente ou selecionar uma pasta.
- Realizar busca recursiva nas subpastas.
- Processar lotes de aproximadamente 1 a 100 documentos.
- Os documentos são PDFs digitalizados, não pesquisáveis, com páginas A4.
- Lotes mistos são permitidos. Arquivar cada documento segundo o tipo confirmado pelo Firebird.
- PDFs que já possuam nomes no padrão esperado também devem ser processados normalmente.

### Reconhecimento de documentos

Utilizar Tesseract OCR para extrair informações de quatro layouts padronizados.

Na primeira página, extrair:

- Número do prontuário.
- Número do registro.

Na última página, extrair o nome do responsável pela digitalização. Obter a data de digitalização pela data de criação do arquivo de origem.

Os campos são impressos e possuem posições padronizadas de acordo com o layout.

Os documentos podem apresentar inclinação, rotação, ruídos e baixa qualidade de digitalização. Implementar mecanismos de pré-processamento para melhorar a precisão do OCR.

Identificar automaticamente o layout, permitindo correção manual.

Os quatro layouts conhecidos são:

1. Ficha de autorização de internação.
2. Radiologia — Centro de Diagnóstico de Imagens.
3. Serviço de Hemodinâmica.
4. Ambulatorial.

Utilizar templates de extração independentes para cada layout, preferencialmente com coordenadas relativas às dimensões da página.

### Integração com Firebird

Após extrair o número do prontuário e do registro, consultar o banco Firebird do hospital.

As consultas SQL foram fornecidas em dois arquivos de texto. Aceitar identificadores com baixa confiança quando o Firebird confirmar que o prontuário e o registro correspondem ao mesmo atendimento.

Obter os seguintes dados:

- Nome do paciente.
- CPF.
- Número do registro.
- Número do prontuário.
- Convênio.
- Classificação do prontuário: interno ou externo.
- Data de atendimento ou internação, conforme a classificação.

A classificação do prontuário deverá ser determinada exclusivamente pelo Firebird, e não pelo layout do PDF.

A conexão deverá possuir permissões somente de leitura.

Utilizar consultas parametrizadas.

O servidor do hospital utiliza Firebird 2.0.5, conforme informado pelo usuário. Suportar Firebird 2.0.5 e versões superiores. A interface inicia com a opção da série 2.x e permite selecionar Firebird 3 ou superior.

### Renomeação

Utilizar obrigatoriamente o seguinte padrão:

```text
{nome_paciente}_{cpf}_{AAAA-MM-DD}_{registro}_{prontuario}_{convenio}.pdf
```

Regras:

- Prontuários internos: utilizar a data de internação.
- Prontuários externos: utilizar a data de atendimento.
- Usar somente os dígitos do CPF, preservando zeros iniciais. Usar SEM-CPF quando ausente.
- Usar o nome do convênio (CONV.nome).
- Usar maiúsculas sem acentos, aparar espaços externos e substituir cada caractere incompatível com nomes de arquivos no Windows por hífen.
- Preservar o conteúdo binário original do PDF.
- Nunca sobrescrever arquivos automaticamente.

### Movimentação

A pasta raiz de destino deverá ser configurável pela interface e persistida localmente.

Estrutura de destino:

```text
{pasta_raiz}\{tipo_prontuario}\{ano}\{mes}\{nome_arquivo}.pdf
```

Exemplos:

```text
S:\DIGITALIZADOS COM OCR\prontuarios\interno\2020\12
S:\DIGITALIZADOS COM OCR\prontuarios\externo\2025\4
```

Regras:

- Criar automaticamente os diretórios inexistentes.
- Utilizar o mês sem zero à esquerda.
- Utilizar a mesma data empregada no nome do PDF para determinar o ano e o mês.
- A unidade de destino é uma unidade de rede mapeada.
- Remover o arquivo da origem somente após confirmar sua gravação íntegra no destino.
- Em caso de falha, preservar o arquivo original.

### Processamento em lote

- Exibir tabela detalhada com informações extraídas, resultados, status e barra de progresso.
- Processar automaticamente documentos cujas informações sejam consideradas válidas.
- Encaminhar resultados duvidosos para revisão manual.
- Continuar processando os demais documentos quando ocorrer um erro individual.
- Permitir interromper o lote após concluir o processamento do documento atual.
- Não bloquear a interface gráfica durante o processamento.

### Pendências e correção manual

Encaminhar para revisão manual documentos com:

- Falha na identificação do layout.
- Falha na extração do prontuário ou registro.
- Ausência ou inconsistência de resultados no Firebird.
- Digitalizador não identificado.
- Conflitos de nomes no destino.
- Dois PDFs diferentes associados ao mesmo registro e prontuário.

Exibir o PDF original ao lado dos campos editáveis. Permitir corrigir modelo, prontuário, registro e digitalizador. Revalidar o par no Firebird antes de mover.

Manter na origem os documentos cujas pendências não tenham sido resolvidas.

Persistir as pendências para que possam ser retomadas após o encerramento do aplicativo.

### Digitalizadores

- Permitir cadastrar digitalizadores e excluir o nome selecionado após confirmação, preservando os vínculos anteriores.
- Preservar o nome como lido pelo OCR independentemente da confiança. Corrigir nomes incorretos por SQL local.
- Encaminhar nomes ausentes para revisão manual.
- Utilizar a data de processamento quando a data de digitalização não puder ser identificada.
- Registrar quando a data de processamento tiver sido utilizada como substituição da data de digitalização.

### Duplicidades

Não contabilizar novamente o processamento de um mesmo documento nas estatísticas.

Utilizar SHA-256 como mecanismo inicial para identificar PDFs binariamente idênticos.

Se dois PDFs diferentes tiverem o mesmo registro e prontuário no lote, revisar ambos antes da movimentação. Se um já foi arquivado em lote anterior, preservá-lo e revisar apenas o novo.

Não realizar exclusões ou substituições automáticas de arquivos duplicados.

### Persistência local

Utilizar SQLite com a biblioteca nativa sqlite3.

Armazenar:

- Histórico individual completo dos documentos processados.
- Dados dos pacientes necessários ao histórico.
- Informações dos lotes.
- Cadastro de digitalizadores.
- Quantidade de páginas.
- Datas de digitalização e processamento.
- Hashes dos documentos.
- Pendências e erros.
- Configurações não sigilosas.

Permitir configurar o período de retenção do histórico. Iniciar sem prazo configurado e com limpeza desativada. Enquanto a política de identificadores estiver pendente, oferecer apenas a prévia de expiração, sem executar descarte.

O descarte do histórico não deverá excluir os prontuários armazenados.

### Relatórios

Disponibilizar os seguintes indicadores:

- Quantidade de prontuários por digitalizador.
- Quantidade de páginas por digitalizador.
- Quantidade de prontuários internos e externos.

Filtros:

- Período personalizado.
- Tipo de prontuário: interno ou externo.

Utilizar a data de digitalização como referência para os indicadores, exceto quando for necessário utilizar a data de processamento como substituição.

Permitir exportação dos relatórios em PDF.

### Backup

Implementar backup manual e automático do banco local. Executar o automático diariamente enquanto o aplicativo estiver aberto e manter as últimas 30 cópias automáticas. Preservar as manuais e as anteriores à restauração.

Criptografar os backups sem exigir senha, usando uma chave gerada localmente. Oferecer um botão com instruções para criação, verificação e recuperação. Preservar a leitura de cópias antigas com a senha original. Manter o banco e os arquivos temporários em volume protegido.

Prever mecanismos seguros de restauração e verificação de integridade dos backups.

### Interface gráfica

Organizar a aplicação nas seguintes áreas:

- Processamento.
- Pendências.
- Histórico.
- Relatórios.
- Cadastro de digitalizadores.
- Configurações.

Permitir configurar a conexão com Firebird, testar a conectividade, alterar a pasta de destino e configurar a retenção do histórico e os backups.

Salvar as credenciais do Firebird após teste bem-sucedido e reutilizá-las nas próximas sessões da mesma conta do Windows.

Ao testar a conexão, mostrar a categoria da falha quando identificável e orientar o usuário sem expor credenciais ou o texto bruto do driver.

## Arquitetura

Utilizar uma arquitetura monolítica modular com separação entre:

- Domain: entidades, validações e regras de negócio.
- Application: casos de uso e coordenação do processamento.
- Infrastructure: OCR, bancos de dados, arquivos, relatórios e backups.
- Presentation: interface gráfica PySide6.

O núcleo da aplicação não deverá depender da interface gráfica.

Evitar complexidade arquitetural desnecessária, abstrações prematuras e dependências que não contribuam diretamente para os requisitos.

Não utilizar microsserviços, API REST ou servidor web sem necessidade comprovada.

## Stack tecnológica

Tecnologias definidas:

- Python.
- PySide6.
- Tesseract OCR.
- SQLite.
- sqlite3.
- Firebird.
- Ruff.
- Mypy.
- Pytest.
- Pre-commit.
- GitHub Actions.

Tecnologias propostas, sujeitas à validação:

- Pytesseract.
- PyMuPDF.
- OpenCV.
- FDB para a série 2.x e firebird-driver para as séries mais recentes.
- ReportLab.
- PyInstaller.
- Inno Setup.

Verificar compatibilidade, manutenção e licenciamento antes de adicionar dependências.

## Segurança e privacidade

A aplicação manipulará dados pessoais sensíveis relacionados à saúde.

- Não transmitir documentos ou dados dos pacientes para serviços externos.
- Não utilizar prontuários reais em testes automatizados.
- Não disponibilizar dados reais, credenciais ou documentos médicos a agentes de IA.
- Não versionar bancos locais, backups, prontuários ou credenciais.
- Armazenar credenciais do Firebird de forma segura, preferencialmente utilizando mecanismos de proteção do Windows.
- Validar a proteção do volume local e a criptografia das cópias com o hospital.
- Evitar dados pessoais desnecessários em logs técnicos.
- Respeitar as políticas de segurança e privacidade do hospital.
- Preservar a integridade dos documentos durante todo o processamento.
- Utilizar dados fictícios ou sintéticos durante o desenvolvimento.

## Qualidade de código

- Utilizar type hints.
- Utilizar Ruff para lint e formatação.
- Utilizar Mypy para verificação estática de tipos.
- Utilizar Pytest para testes unitários e de integração.
- Configurar Pre-commit.
- Configurar CI com GitHub Actions.
- Manter dependências e configurações do projeto no pyproject.toml.
- Utilizar nomes de variáveis, classes, funções e módulos em inglês.
- Manter responsabilidades bem definidas.
- Evitar dependências circulares.
- Testar regras de negócio críticas.
- Simular o Firebird durante os testes automatizados.
- Não acessar o banco hospitalar a partir da CI.

## Estratégia de desenvolvimento

Desenvolver incrementalmente, começando pelo núcleo de processamento e deixando a interface gráfica para etapas posteriores.

Ordem sugerida:

1. Configuração inicial do projeto.
2. Manipulação e leitura de PDFs.
3. OCR e identificação dos layouts.
4. Integração com Firebird.
5. Renomeação e movimentação de arquivos.
6. Persistência SQLite.
7. Orquestração do processamento.
8. Interface gráfica.
9. Relatórios.
10. Backup e recuperação.
11. Empacotamento e distribuição.

Cada etapa deverá possuir critérios de aceitação e testes compatíveis com suas responsabilidades.

## Verificação e homologação

O usuário confirmou o funcionamento geral do SAME digital no Windows. A conexão ao Firebird e as consultas do hospital ainda precisam ser verificadas nessa estação. Consulte [o roteiro de homologação](docs/HOMOLOGACAO.md).

## Informações pendentes

Não inventar informações relacionadas aos seguintes pontos:

- Validação das regiões de OCR dos quatro layouts com novos documentos anonimizados.
- Homologação do cliente e da conexão ao Firebird 2.0.5 no Windows, incluindo proteção do tráfego e codificação.
- Consultas SQL existentes.
- Estrutura e nomes das tabelas do banco hospitalar.
- Política de retenção dos identificadores utilizados para evitar duplicidades.
- Homologação do volume protegido, permissões e custódia da chave de backup no hospital.

## Primeira tarefa do agente

Inicialmente, não implementar as funcionalidades da aplicação.

Analisar este contexto e:

1. Identificar inconsistências, riscos e requisitos ainda não definidos.
2. Propor a estrutura inicial do projeto.
3. Elaborar a documentação técnica e funcional.
4. Definir um plano incremental de implementação.
5. Propor as dependências necessárias para a primeira etapa.
6. Criar critérios de aceitação para cada etapa.

Organizar a documentação nos seguintes arquivos:

- AGENTS.md: instruções permanentes para os agentes.
- docs/REQUIREMENTS.md: requisitos funcionais e não funcionais.
- docs/ARCHITECTURE.md: arquitetura e decisões técnicas.
- docs/ROADMAP.md: etapas de implementação.
- README.md: apresentação e instruções de utilização do projeto.

Aguardar aprovação do plano antes de iniciar a implementação das funcionalidades.
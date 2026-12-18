# Processamento de prontuários

Aplicação desktop em Python e PySide6 para identificar, conferir e arquivar PDFs de prontuários. O processamento integra Tesseract, consultas de leitura ao Firebird, transferência verificada e histórico SQLite.

**Ambiente de desenvolvimento. Use apenas dados fictícios.** Ainda faltam homologação no Windows e na rede do hospital, proteção do banco local, relatórios, backup e instalador.

## Ambiente de desenvolvimento

Use Git e Python 3.13 ou 3.14. O núcleo usa apenas a biblioteca padrão. No PowerShell, na raiz do repositório, prepare o ambiente e execute as verificações com os comandos abaixo.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[desktop]" --group dev
python -m pre_commit install
python -m pre_commit run --all-files
```

Mantenha o ambiente virtual ativo ao criar commits. Os hooks locais executam Ruff, conferência de formatação, Mypy e Pytest. Para rodar apenas os testes, use `python -m pytest`. O GitHub Actions foi configurado para executar as mesmas verificações no Windows em pushes e pull requests.

## Abrir a interface

Com o ambiente virtual ativo e a instalação acima concluída, execute:

```powershell
prontuarios
```

Também é possível executar `python -m prontuarios.main`. O aplicativo cria `historico.sqlite` na pasta de dados locais do aplicativo indicada pelo Qt. **Use somente dados fictícios. O SQLite ainda não está criptografado.**

### Processar um lote

1. Em **Configurações**, salve uma pasta absoluta de destino. Informe o banco de homologação, usuário e senha e clique em **Testar conexão**. O teste não busca pacientes. Uma conexão validada fica disponível durante a sessão. As credenciais não são gravadas no SQLite.
2. Em **Processamento**, escolha identificação automática ou selecione um modelo. Selecione PDFs ou uma pasta para iniciar a prévia, incluindo subpastas. A prévia não movimenta arquivos.
3. Confira a tabela e clique em **Processar lote**. Confirme o destino. O aplicativo verifica os hashes e consulta o Firebird antes da transferência. **Cada PDF validado é removido da origem após a confirmação de integridade no destino.**
4. Acompanhe os resultados na tabela e em **Histórico**. **Interromper** conclui o item da fase atual antes de parar. Os documentos já preparados que ainda precisam de movimentação ficam em **Pendências**. Selecione novamente os que ainda não foram lidos.

### Retomar pendências

Em **Pendências**, selecione uma ocorrência para conferir o PDF original. Alterar o modelo limpa os números. Preencha prontuário e registro ou deixe em branco para nova leitura. Se necessário, escolha um nome cadastrado em **Digitalizadores**. Use **Revalidar e mover** para conferir o hash e consultar o Firebird novamente. Cada tentativa mantém seu próprio histórico.

Lotes mistos são aceitos. Dois PDFs distintos com o mesmo par ficam para revisão antes de qualquer movimentação. Se um já estava arquivado, somente o novo fica pendente. Cópias idênticas não são excluídas automaticamente. Conflitos de nome nunca sobrescrevem o arquivo existente.

Ao reabrir o aplicativo, transferências interrompidas são conferidas em segundo plano. **Conferir transferências** repete essa operação sem excluir arquivos. Se a origem e o destino existirem, confira as duas cópias antes de qualquer intervenção. A limpeza do histórico continua desativada.

Para OCR, instale o Tesseract com português conforme a seção abaixo. O teste de conexão requer cliente Firebird compatível. Os testes gráficos automatizados usam Qt em modo sem tela.

## Leitura de PDFs em Python

Após a instalação, use `read_selection` com uma lista de caminhos para PDFs ou pastas. Exemplo com uma pasta de testes sintéticos:

```python
from pathlib import Path
from prontuarios.infrastructure.pdf import PdfError, read_selection

for result in read_selection([Path("amostras")]):
    if isinstance(result, PdfError):
        print(result.reason)
    else:
        print(result.page_count, result.first_page.width, result.last_page.height)
```

A busca percorre subpastas sem seguir links simbólicos ou junções encontrados na árvore. Cada resultado identifica o arquivo em `path`. Consuma um resultado por vez para evitar acumular imagens na memória.

## OCR local

Instale localmente Tesseract com os dados de português e disponibilize o executável no PATH. Confira se `tesseract --list-langs` inclui `por`. Execute `python -m pytest tests/integration/test_tesseract.py -v` para testar o mecanismo com modelos sintéticos. Sem o executável, esses testes são pulados. A CI inclui uma execução dedicada no Ubuntu.

A função `prontuarios.infrastructure.ocr.extract` recebe um `PdfReading` e usa por padrão os três modelos preliminares de `domain.templates`. Uma sequência de modelos pode ser fornecida explicitamente. Para correção manual, informe `manual_template` e, se necessário, `manual_turns` em quartos de volta anti-horários. Não há modelos hospitalares homologados. Os exemplos de coordenadas em testes são exclusivamente fictícios.

## Consulta ao Firebird

A etapa 4 usa o extra opcional `firebird` instalado no comando de desenvolvimento acima. Os testes em `python -m pytest tests/integration/test_firebird.py` simulam a conexão. Para acessar uma base de homologação, é necessário um cliente nativo compatível com o servidor e com a arquitetura do Python, uma conta restrita à leitura e uma base autorizada com dados fictícios. A versão do servidor do hospital ainda precisa ser confirmada.

O exemplo abaixo recebe a extração de OCR e os parâmetros de conexão em memória. Não grave credenciais no repositório. O retorno é um atendimento validado ou um motivo de falha. As pendências de OCR, como ausência de digitalizador, continuam válidas mesmo quando a consulta encontra um atendimento.

```python
from prontuarios.application.lookup import Encounter, LookupIssue, lookup_encounter
from prontuarios.domain.ocr import Extraction
from prontuarios.infrastructure.firebird import FirebirdSource


def consultar(
    extracao: Extraction, banco: str, usuario: str, senha: str, charset: str
) -> Encounter | LookupIssue:
    origem = FirebirdSource(banco, usuario, senha, charset)
    return lookup_encounter(extracao, origem)
```

## Renomeação e movimentação

Use `prontuarios.application.filing.destination_path(atendimento, raiz)` para calcular o caminho sem alterar arquivos. Exemplo para um atendimento externo com CPF ausente:

```text
externo/2025/4/PACIENTE TESTE_SEM-CPF_2025-04-09_123_456_PLANO TESTE.pdf
```

A operação `prontuarios.infrastructure.transfer.move_pdf(leitura, atendimento, raiz)` recebe um `PdfReading`, um `Encounter` já validado para o documento e um `Path`. **No sucesso, a operação remove o arquivo da origem** após verificar os hashes. Use apenas cópias sintéticas para testes. Rode `python -m pytest tests/integration/test_transfer.py` para testar em pastas temporárias.

Somente `MOVED` indica movimentação concluída. `SAME_FILE` e `CONFLICT` preservam os arquivos existentes. Em `CHECK_DESTINATION`, confira as duas localizações antes de repetir a operação. Para registrar a operação no banco local, use o método `LocalStore.transfer` descrito abaixo.

## Persistência local

A etapa 6 usa SQLite da biblioteca padrão. **Use somente dados fictícios nesta versão.** O banco ainda não possui criptografia própria. Os testes de persistência rodam com `python -m pytest tests/integration/test_storage.py`.

Exemplo com um banco temporário de teste:

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from prontuarios.infrastructure.storage import open_store

with TemporaryDirectory() as folder:
    db = Path(folder) / "teste.sqlite"
    with open_store(db) as store:
        batch = store.start_batch()
        store.add_operator("ANA TESTE")
        store.finish_batch(batch)
    with open_store(db) as store:
        assert len(store.batches()) == 1
        assert store.settings()["retention_days"] is None
```

Use `save_attempt` para registrar uma tentativa e `transfer` para mover um documento validado com registro da operação. Ao reabrir o banco, `issues()` recupera pendências e erros abertos. Consulte também `transfers_to_check()` antes de repetir transferências. O método `reconcile()` verifica as operações interrompidas. A orquestração fica em `application.batch.BatchProcessor`.

A limpeza está desativada. Configurar um prazo em dias permite consultar `expired_attempts` sem remover registros, identificadores ou PDFs.

## Como revisar o projeto

1. Consulte o [contexto original](PROJECT_CONTEXT.md) e as [instruções de desenvolvimento](AGENTS.md).
2. Confira os [requisitos e as decisões pendentes](docs/REQUIREMENTS.md), em especial o tratamento de duplicidades e a retenção de identificadores.
3. Avalie a [arquitetura proposta](docs/ARCHITECTURE.md) e os mecanismos de recuperação de falhas.
4. Revise o [plano incremental](docs/ROADMAP.md) e os critérios de aceitação das próximas etapas.

## Privacidade

Use dados fictícios ou anonimizados no desenvolvimento e apenas dados sintéticos nos testes automatizados. Não envie dados reais, credenciais ou documentos médicos a agentes de IA ou serviços externos. Mantenha prontuários, bancos locais, backups e segredos fora do repositório.

# Processamento de prontuários

Aplicação desktop planejada para identificar, renomear e mover PDFs digitalizados de prontuários e gerar relatórios de produtividade. Será executada em uma estação Windows, com processamento local e acesso ao Firebird e ao armazenamento pela rede interna do hospital.

**Etapas 1 a 5 implementadas localmente. Etapa 6 em desenvolvimento.** O núcleo recebe em memória a classificação e as datas clínicas, determina a data para arquivamento e indica quando a data de processamento substitui a de digitalização nos relatórios. O leitor local de PDFs calcula o SHA-256, conta as páginas e renderiza a primeira e a última. O OCR reconhece três modelos preliminares. A data de digitalização é a de criação do arquivo na origem. O nome lido é preservado para correção SQL posterior. A ausência de nome exige revisão. A consulta ao Firebird foi validada em base fictícia local. A homologação hospitalar, a interface e o instalador estão pendentes.

## Ambiente de desenvolvimento

Use Git e Python 3.13 ou 3.14. O núcleo usa apenas a biblioteca padrão. No PowerShell, na raiz do repositório, prepare o ambiente e execute as verificações com os comandos abaixo.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install ".[firebird]" --group dev
python -m pre_commit install
python -m pre_commit run --all-files
```

Mantenha o ambiente virtual ativo ao criar commits. Os hooks locais executam Ruff, conferência de formatação, Mypy e Pytest. Para rodar apenas os testes, use `python -m pytest`. O GitHub Actions foi configurado para executar as mesmas verificações no Windows em pushes e pull requests.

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

Use `save_attempt` para registrar uma tentativa e `transfer` para mover um documento validado com registro da operação. Ao reabrir o banco, `issues()` recupera pendências e erros abertos. Consulte também `transfers_to_check()` antes de repetir transferências. A reconciliação automática e a orquestração do lote ficam para a etapa 7.

A limpeza está desativada. Configurar um prazo em dias permite consultar `expired_attempts` sem remover registros, identificadores ou PDFs.

## Como revisar o projeto

1. Consulte o [contexto original](PROJECT_CONTEXT.md) e as [instruções de desenvolvimento](AGENTS.md).
2. Confira os [requisitos e as decisões pendentes](docs/REQUIREMENTS.md), em especial o tratamento de duplicidades e a retenção de identificadores.
3. Avalie a [arquitetura proposta](docs/ARCHITECTURE.md) e os mecanismos de recuperação de falhas.
4. Revise o [plano incremental](docs/ROADMAP.md) e os critérios de aceitação das próximas etapas.

## Fluxo de uso previsto

O operador configurará o acesso ao Firebird e a pasta de destino, cadastrará os digitalizadores e selecionará PDFs ou uma pasta. A aplicação processará os itens válidos e apresentará os casos duvidosos para conferência com o PDF original. O operador poderá retomar pendências, consultar o histórico e exportar relatórios.

## Privacidade

Use dados fictícios ou anonimizados no desenvolvimento e apenas dados sintéticos nos testes automatizados. Não envie dados reais, credenciais ou documentos médicos a agentes de IA ou serviços externos. Mantenha prontuários, bancos locais, backups e segredos fora do repositório.

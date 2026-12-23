# Histórico de versões do SAME digital

As datas indicam quando cada versão apareceu no código. As tags históricas de 0.1.0 e 0.1.1 foram reconstruídas a partir da primeira ocorrência de cada número em `pyproject.toml`. Vários instaladores usaram 0.1.1 com conteúdos diferentes. Para identificar um desses pacotes, confira seu SHA-256.

Consulte o [roteiro de versionamento e homologação](docs/HOMOLOGACAO.md#versionamento) para preparar a próxima versão.

## Em desenvolvimento

## 0.2.0 — 23/12/2026

A tag `v0.2.0` reúne as mudanças posteriores ao marco de 0.1.1. A homologação no Windows permanece pendente.

### Processamento e revisão

- PDFs diferentes com o mesmo prontuário e registro validados recebem o nome padrão, seguido de `_2.pdf`, `_3.pdf` e assim por diante. A sequência considera lotes anteriores e preserva nomes ocupados. Cópias idênticas continuam sujeitas a revisão (`a1033b4`).
- A tela **Verificação** detecta possíveis mudanças de paciente, guarda alertas e permite confirmar cortes. As partes ficam na pasta de origem e o original vai para `Originais SAME` (`2784352`).
- A leitura pode ser pausada e retomada. A consulta de atendimentos externos evita repetições causadas por várias contas da mesma matrícula (`f015e4a`).
- A atualização da conclusão de um PDF idêntico já arquivado exige confirmação. O operador pode navegar durante o processamento, acompanhar o progresso em **Pendências** e consultar o paciente no **Histórico** (`f4ed8f4`, `a3bf1b9`).
- O reconhecimento dos quatro modelos foi ajustado. Prontuário e registro aceitam somente dígitos (`89f394c`, `4b55a44`).

### Atendimentos e instalação

- A tela **Atendimentos** compara os atendimentos do período com os documentos digitalizados e exporta pendentes. O Windows pode ser desligado ao término do lote ou da verificação, com opção de cancelamento (`2784352`).
- O aplicativo passou a usar a marca SAME digital. O instalador permite escolher a pasta e cria um atalho na área de trabalho. A prévia organiza os dados em colunas (`89f394c`, `515bf3e`, `1501f0d`).
- Os testes de exportação de PDF e backup foram ajustados para o Windows (`a4920ae`, `ca71f51`).

## 0.1.1 — 18/12/2026

Marco histórico de `v0.1.1` no commit `f9c481b`.

- Processamento em lote, revisão de pendências e interface desktop em PySide6 (`94ce30c`).
- Relatórios de produtividade, exportação em PDF, backups criptografados, instalador Windows e suporte ao Firebird 2.0.5 (`f9c481b`).

## 0.1.0 — 18/12/2026

Marco histórico de `v0.1.0` no commit `0dbea47`.

- Primeira implementação da leitura de PDFs, reconhecimento de campos, consulta ao Firebird, organização dos arquivos e histórico em SQLite.

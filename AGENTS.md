# SAME digital

Aplicativo desktop para Windows x64. Limite a mudança à correção ou funcionalidade solicitada e preserve alterações locais. Consulte as [regras de negócio](docs/REQUIREMENTS.md) e a [arquitetura](docs/ARCHITECTURE.md) da área afetada.

## Ambiente e comandos

Na raiz, use Python 3.13 ou 3.14. Para preparar a máquina, siga o [README](README.md#ambiente-de-desenvolvimento). Ative o ambiente com `source .venv/bin/activate` no Bash ou `.\.venv\Scripts\Activate.ps1` no PowerShell.

- Abra a interface com `python -m prontuarios.main`.
- Rode testes específicos com `python -m pytest` seguido do caminho em `tests/unit/` ou `tests/integration/`.
- Gere o instalador **somente quando o usuário pedir**. Para compilação local, use `python installer/build.py` conforme o [roteiro de distribuição](docs/HOMOLOGACAO.md#gerar-uma-versão).

## Proteção de dados e arquivos

- Desenvolva com dados fictícios ou anonimizados. Nos testes automatizados, use dados sintéticos, diretórios temporários e Firebird simulado. Mantenha a CI fora da rede hospitalar.
- Nunca envie prontuários, dados pessoais ou credenciais a IA ou serviços externos. Omita dados pessoais, caminhos identificáveis e segredos dos logs. Não versione `examples/`, PDFs, consultas locais, bancos, backups, credenciais, `build/` ou `dist/`.
- Mantenha banco, catálogo, temporários e chave de backup em volume protegido. Salve credenciais Firebird somente após teste bem-sucedido, com DPAPI por usuário e fora do SQLite. Use mensagens fixas para erros de conexão.
- Compare o lote antes de mover. Preserve os bytes e nunca sobrescreva o destino. Antes de remover a origem, verifique o SHA-256 do destino, registre a confirmação local e reconfira a origem. Preserve cópias incertas para revisão.
- Nunca exclua ou substitua duplicados automaticamente. PDFs distintos com o mesmo par exigem revisão. A confirmação de D9 substitui somente a conclusão local. A expiração do histórico admite apenas prévia. Nunca remova PDFs ao descartar histórico ou restaurar o banco.

## Implementação

- Em `src/prontuarios/`, mantenha regras em `domain` e casos de uso em `application`, ambos sem Qt ou drivers. Use `infrastructure` para adaptadores, `presentation` para a interface e `main.py` para composição.
- Use tipos explícitos, identificadores em inglês e interface em pt-BR. Preserve o ID interno `Prontuarios` para manter os dados das instalações existentes.
- Execute OCR, consultas ao Firebird e transferências fora da thread gráfica. Use uma conexão SQLite por thread e transações curtas sem operações de rede.
- Consulte o Firebird somente para leitura, com prontuário e registro parametrizados. Preserve a seleção explícita do driver sem repetir o login. Só o Firebird define tipo e data clínica por documento.
- Ao alterar dependências, confira compatibilidade, manutenção e licença em `pyproject.toml`. Atualize os hashes de distribuição em `installer/windows.lock.json` e a lista de módulos em `installer/modules.txt` quando afetados.

## Antes de concluir

1. Cubra a mudança com testes, incluindo regressão para o defeito corrigido. Atualize os documentos afetados por mudanças de comportamento ou decisões.
2. Com o ambiente virtual ativo, execute `python -m pre_commit run --all-files` (Ruff, formatação, Mypy e Pytest) e `git diff --check`. Revise o diff.
3. Para interface, faça testes gráficos e inspeção visual. Para OCR, confirme `por` em `tesseract --list-langs` e valide com novos documentos antes da homologação.
4. Informe falhas, testes ignorados e limitações. Distinga o que foi implementado, verificado localmente e [homologado no Windows](docs/HOMOLOGACAO.md).

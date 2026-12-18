# SAME digital

## Proteção de dados

- Desenvolvimento só com dados fictícios ou anonimizados. Testes automatizados com dados sintéticos, diretórios temporários e Firebird simulado. CI sem rede hospitalar.
- Nunca envie prontuários, dados pessoais ou credenciais a IA ou serviços externos. Omita dados pessoais, caminhos identificáveis e segredos dos logs. Exclua do Git `examples/`, PDFs, consultas locais, bancos, backups, credenciais, `build/` e `dist/`.
- Proteja banco, catálogo, temporários e chave de backup em volume protegido. Valide no Windows. Salve credenciais Firebird só após teste bem-sucedido, via DPAPI por usuário, fora do SQLite. Erros de conexão com mensagens fixas sem dados da conexão.
- Histórico só admite prévia de expiração, mesmo com prazo configurado. Nunca remova PDFs ao descartar histórico.
- Preserve bytes e destino sem sobrescrita. Antes de remover a origem, verifique SHA-256, registre confirmação local e reconfira a origem. Após interrupção duvidosa, preserve as cópias para revisão.
- Compare o lote antes de mover. PDFs distintos com mesmo par ficam na origem para revisão. Preserve o já arquivado e revise o novo. Nunca exclua ou substitua duplicados automaticamente.

## Implementação

- Limite-se à etapa solicitada e preserve alterações existentes. Para aceite, consulte `docs/ROADMAP.md`. Para decisões de negócio, `docs/REQUIREMENTS.md`. Ao concluir etapas ou receber decisões, atualize a documentação afetada distinguindo implementação, verificação local e homologação.
- Monólito modular em `src/prontuarios/`. Regras em `domain`, casos de uso em `application`, ambos sem Qt ou drivers. Adaptadores em `infrastructure`, interface em `presentation`, composição em `main.py`. Tipos explícitos, identificadores em inglês, interface pt-BR. Preserve o ID interno `Prontuarios`.
- OCR, consultas e transferências fora da thread gráfica. SQLite por thread, transações curtas sem operações de rede.
- Dependências em `pyproject.toml`. Avalie compatibilidade, manutenção e licença. Atualize hashes em `installer/windows.lock.json` e módulos em `installer/modules.txt`.

## Regras por tarefa

- Firebird somente leitura, parâmetros prontuário e registro. Selecione FDB para 2.x desde 2.0.5 ou firebird-driver para 3+, sem repetir login com outro driver. Aceite OCR de baixa confiança se o par confirmar o mesmo atendimento. Só o Firebird define tipo e data clínica por documento, inclusive em lotes mistos. Use internação ou atendimento no nome e caminho.
- Ao corrigir modelo ou identificadores, confira o hash e revalide o par no Firebird. Preserve o nome lido do digitalizador, revise ausências e corrija o vínculo no SQLite. Ao excluir, desative cadastros vinculados e remova os demais.
- Produtividade conta cada documento concluído uma vez pela criação da origem. Se indisponível, registre a substituição pela data de processamento.
- Backups novos criptografados com chave local sem senha. Senha só para antigos. Preserve manual e instruções na interface. Diário opcional com aplicativo aberto. Retenha os 30 últimos automáticos por pasta, todos os manuais e cópias pré-restauração. Restaure com conexões fechadas após verificar integridade e copiar o banco atual, sem alterar PDFs.

## Validação obrigatória

- Após cada implementação, com ambiente virtual ativo, execute `python -m pre_commit run --all-files` e `git diff --check`. Registre falhas, testes ignorados e limitações.
- Interface alterada exige testes gráficos e inspeção visual. Para OCR, confirme `por` em `tesseract --list-langs` e valide com novos documentos antes da homologação. Para Windows, siga `docs/HOMOLOGACAO.md`.

# Homologação do instalador Windows x64

Use uma estação descartável ou autorizada, uma base de homologação e arquivos totalmente fictícios. Não use dados de pacientes, credenciais de produção ou pastas de produção. Execute os ensaios de desconexão em compartilhamento isolado, com autorização da equipe de infraestrutura. Não desconecte uma rede em uso.

Registre a versão e o SHA-256 do instalador, a edição e a compilação do Windows, as versões do cliente e do servidor Firebird, o resultado de cada ensaio e a data da aprovação. Não registre senhas, caminhos identificáveis ou imagens de documentos. Marque como pendente todo ensaio sem evidência. A aprovação de uso operacional depende do hospital.

## Preparar e verificar o pacote

**Teste inicial no Windows** — O usuário relatou funcionamento geral sem falhas. A versão instalada e os ensaios individuais não foram especificados. A conexão ao Firebird ainda não foi testada.

- [ ] Conferir o logotipo do SAME digital no instalador, atalho do menu Iniciar e janela. Ao atualizar uma instalação anterior, conferir a remoção do atalho antigo e a continuidade do histórico.

- [ ] Revisar o manifesto de arquivos, os avisos das dependências, a origem dos binários, a assinatura e os requisitos de redistribuição com a equipe responsável. O pacote de desenvolvimento é gerado sem assinatura digital.
- [ ] Usar Windows x64 limpo, sem Python, compilador, cliente Firebird, Tesseract ou ferramentas de desenvolvimento. Confirmar a proteção do volume local e as permissões da conta padrão sobre o histórico, os temporários, os backups, os relatórios e as pastas de PDFs.
- [ ] Conferir o SHA-256 fornecido por canal confiável e instalar sem acesso à internet. Abrir pelo menu Iniciar. Executar a autoverificação do README e conferir a saída de sucesso. Confirmar abertura dos PDFs, acentuação, calendário e interface em diferentes escalas.
- [ ] Monitorar a instalação, inicialização, OCR, relatório e recuperação conforme os controles da estação. Confirmar que não houve comunicação com serviços externos nem instalação de servidores ou serviços. Permitir apenas os destinos internos de homologação necessários para os ensaios seguintes.

## Conferir o fluxo integrado

1. Configurar a unidade mapeada com a conta que executará o aplicativo. Usar um servidor de homologação Firebird 2.0.5 com usuário somente leitura. Selecionar Firebird 2.x na tela. Conferir a proteção da conexão legada com a infraestrutura antes de informar credenciais. Registrar as versões do driver Python e do cliente nativo. Verificar acentos em dados fictícios com a codificação fornecida pelo administrador. Em ambientes com servidor 3 ou superior, repetir com a opção correspondente. Validar conexão, transação somente leitura, charset, autenticação, zeros à esquerda e cardinalidade das junções nas duas consultas. O teste de conexão sozinho não valida os atendimentos.
2. Preparar um lote com os quatro layouts, incluindo as duas posições dos campos de Radiologia, pares internos e externos distintos, um nome ausente, uma cópia idêntica, dois PDFs diferentes com o mesmo par e um arquivo ilegível. Registrar previamente totais, datas clínicas e de criação distintas, número de páginas e hashes de cada original.
3. Conferir prévia e OCR, processar o lote misto, corrigir digitalizador, modelo e identificadores, e revalidar. Confirmar nome e pasta pela data clínica, preservação do nome lido, classificação pelo Firebird e revisão de ambiguidades. Conferir que erros e duplicados permanecem na origem.
4. Comparar SHA-256 de cada destino com o original e confirmar a remoção apenas após verificação. Repetir com um destino diferente já existente e com dois publicadores concorrentes no mesmo destino de teste. Exigir preservação do primeiro arquivo publicado, sem substituição nem perda da origem em conflito.
5. Interromper o acesso ao compartilhamento em ensaios separados durante a cópia, após publicação e antes da remoção da origem. Reabrir com a unidade indisponível e depois restabelecer o acesso. Executar a conferência. Verificar que casos incertos preservam as cópias e ficam pendentes. Só aceitar conclusão recuperada com verificação registrada, destino íntegro e origem ausente em pasta acessível.
6. Comparar indicadores da tela e do PDF com os valores previamente registrados. Combinar período e tipo. Confirmar que reprocessamentos não contam novamente e que a data substituta aparece quando aplicável.
7. Criar e verificar backup manual e automático. Conferir a solicitação de senha por sessão, a retenção e as permissões. Tentar senha errada e cópia alterada, mantendo o banco atual. Restaurar a cópia íntegra, conferir histórico, pendências e versão anterior. Comparar hashes dos PDFs antes e depois.
8. Com o aplicativo fechado e um backup verificado, desinstalar e reinstalar. Confirmar que histórico, catálogo, PDFs e backups foram preservados. Testar também a recuperação em uma estação limpa com a senha original.

## Gerar uma nova versão de homologação

O fluxo manual **Instalador de homologação** em GitHub Actions executa as verificações do projeto, gera o instalador no Ubuntu e testa o pacote em um segundo executor Windows. O executor Windows usa o interpretador distribuído, confere o manifesto e testa a desinstalação. Um artefato disponível antes da conclusão do segundo trabalho ainda não passou nessa verificação. A CI não consulta a rede hospitalar.

Para compilar localmente, use Ubuntu 24.04 x64, Python 3.14 no ambiente virtual, NSIS com suporte a amd64 Unicode e 7-Zip. Os comandos pressupõem os pacotes de desenvolvimento do README e o Tesseract com português para os testes.

```bash
sudo apt-get install nsis 7zip
python -m pre_commit run --all-files
python installer/build.py
cd dist
sha256sum --check *.exe.sha256
```

O primeiro preparo baixa dependências públicas para `build/win`. A compilação verifica o SHA-256 de cada arquivo antes de usá-lo. As variáveis `MAKENSIS` e `SEVENZIP` permitem informar executáveis fora do PATH. A saída fica em `dist/`. Mantenha os dois diretórios fora do Git. Ao mudar dependências, reveja licenças e binários, atualize `pyproject.toml` e `installer/windows.lock.json` e repita os testes. Ao adicionar módulos da aplicação, atualize `installer/modules.txt`.

# Homologação do SAME digital no Windows x64

**Uso operacional depende de aprovação hospitalar.** Use estação descartável ou autorizada, base de homologação e dados fictícios. Nunca use credenciais ou pastas de produção. Simule desconexões apenas em compartilhamento isolado com autorização da infraestrutura. Não interrompa redes em uso.

Registre versão e SHA-256 do instalador, edição e compilação do Windows, versões do servidor, cliente e driver Firebird, resultados e data de aprovação. Sem evidência, marque pendente. Omita senhas, caminhos identificáveis e imagens de documentos.

## Validação pendente no hospital

O funcionamento geral foi relatado no Windows. Ainda falta documentar o aceite integrado na estação do hospital, incluindo consultas ao Firebird 2.0.5, proteção das credenciais e do volume, recuperação dos backups e transferências na unidade mapeada. Os testes automatizados usam Firebird simulado. Os documentos usados para ajustar o OCR não servem como validação independente.

## Pacote e instalação

- [ ] Confira o SHA-256 por canal confiável, manifesto, origem dos binários, ausência de dados e segredos, assinatura e redistribuição. O pacote de desenvolvimento não tem assinatura digital. Revise avisos e fontes correspondentes de Qt, PDFium e demais componentes nativos.
- [ ] Instale offline em Windows x64 limpo sem Python, compilador, cliente Firebird, Tesseract ou ferramentas de desenvolvimento. Abra pelo menu Iniciar e confirme sucesso da [autoverificação](#verificar-o-instalador).
- [ ] Compare o publicador em Aplicativos instalados e o campo `Author` do instalador com `publisher` e `authors` em [pyproject.toml](../pyproject.toml).
- [ ] Teste o destino padrão e uma pasta personalizada com espaços. Abra o programa pelos atalhos da área de trabalho e do menu Iniciar. Confira a autoverificação e a pasta sugerida na atualização. Confirme que a desinstalação remove ambos os atalhos e preserva os dados.
- [ ] Confira marca na janela, instalador e atalho, PDFs, acentos, calendário e escalas. Na atualização, confirme remoção do atalho antigo e continuidade do histórico.
- [ ] Verifique proteção do volume e permissões da conta padrão sobre banco, catálogo, temporários, chave, backups, relatórios, PDFs e nomes com CPF. Mapeie a unidade nessa conta.
- [ ] Monitore instalação, abertura, OCR, relatório e recuperação. Permita apenas destinos internos de homologação. Confirme ausência de serviços externos, servidores e serviços instalados.

## Firebird e credenciais

- [ ] Antes de informar credenciais, valide com a infraestrutura a proteção do tráfego legado. Use conta somente leitura e opção 2.x para servidor 2.0.5 com o cliente incluído no pacote. Se houver servidor 3+, repita com a opção correspondente.
- [ ] Teste autenticação e ambas as consultas de atendimento. Confira transação de leitura, charset indicado pelo administrador, acentos, tipos, zeros iniciais e cardinalidade das junções. O teste de conexão consulta só uma constante.
- [ ] Para um atendimento externo fictício, confirme que a consulta exige matrícula em FCCTAEXT e retorna uma linha mesmo com várias contas da mesma matrícula. Dois atendimentos com o mesmo prontuário e registro devem seguir para revisão.
- [ ] Em **Atendimentos**, valide a unicidade de `ATCABECATEND.ID` e confira os dois tipos, as datas clínicas nos limites do período e matrículas com várias contas. Compare os totais com um gabarito fictício, incluindo revisão aberta, duplicata, substituição e dois IDs com o mesmo par. Confira que Consultar sem tipo não abre conexão. Selecione Todos e teste falha na segunda consulta. Durante uma consulta grande, navegue, cancele e consulte outro tipo. Altere também o período durante a espera e confirme que respostas antigas não aparecem. Em falha, confirme ausência de contagens e exportação. Confira busca e filtro de status e abra o PDF paginado com apenas os pendentes do período e tipo em pasta protegida.
- [ ] Após teste válido, reabra na mesma conta e processe sem redigitar a senha. Outra conta não deve recuperar a conexão. Confira ausência de credenciais nos backups.
- [ ] Altere o banco e confirme exigência de senha. Após teste malsucedido, reabra e confira a configuração anterior. Use **Apagar conexão salva** e confirme banco, usuário e senha vazios após reabrir.

## Fluxo integrado

1. Prepare lotes de 1 e 100 PDFs, incluindo arquivos de uma e várias páginas em subpastas. Cubra os quatro layouts com ambas as posições de Radiologia, internos e externos, nome ausente, cópia idêntica, PDFs distintos com mesmo par e arquivo ilegível. Anote totais, páginas, hashes e datas clínicas distintas das de criação.
2. Compare as leituras com um gabarito de novos documentos fictícios, incluindo rotação, inclinação e ruído. Confira prévia, criação na rede e progresso. Na prévia e no lote, use Interromper e Continuar. Confira o progresso e a ausência de repetições. Teste também Encerrar durante a pausa. Corrija digitalizador, modelo e identificadores com o PDF visível. Revalide. Confira nome lido, tipo pelo Firebird, destino pela data clínica e revisão de ambiguidades. Erros e cópias idênticas permanecem na origem. Para três PDFs distintos com o mesmo par, confirme o primeiro nome sem sufixo e os seguintes com `_02.pdf` e `_03.pdf` no destino e no histórico. Repita em lotes separados e confira que sufixos ocupados são pulados.
   - Navegue pelas oito telas durante a prévia, a pausa e o lote. Confira se o término mantém a tela selecionada e libera as ações de revisão.
   - No Histórico, confira Arquivo seguido de Paciente, sem coluna de lote. Verifique o travessão quando não houver paciente identificado, as datas e as cores alternadas por coluna.
   - Em Verificação, sem destino ou Firebird, selecione juntos vários PDFs sintéticos inéditos, com mudanças de paciente, cabeçalhos ilegíveis, registros diferentes do mesmo paciente e números no rodapé. Alterne os quatro modelos no mesmo PDF, incluindo a posição alternativa de Radiologia. Confira os alertas após reiniciar. Confirme que um clique só seleciona e o duplo clique abre a primeira página suspeita. Troque de linha e confira que os cortes anteriores são limpos. Navegue, descarte um falso positivo e ajuste vários cortes em outro PDF. Confira as partes na pasta de origem, ordem, nitidez, folha final única e ausência de lote e pendências. Verifique a criação e a reutilização de `Originais SAME`, a movimentação do original com o mesmo hash e a proteção contra nomes ocupados. Selecione a pasta de origem em Processamento, confirme que a busca ignora a subpasta de originais e confira data, produtividade e D4. Confira que a prévia, o lote e a revisão não verificam mudanças de paciente. Simule falta de espaço e alteração da origem.
   - Em estação Windows de teste, confirme que o desligamento vem desmarcado. Confira que as opções de Processamento e Verificação são independentes. Cancele a contagem e interrompa um lote. Teste a Verificação com alertas, outra tarefa ativa, seleção vazia, falha de leitura e interrupção. Confira a retomada dos alertas após reiniciar. Teste o desligamento autorizado após o último item com pendências, sem trabalho aberto, e confira a recuperação ao reiniciar.
   - Em Pendências, ajuste a divisória e confira Arquivo, Motivo e progresso. Revalide um documento e confirme que o resultado aparece sem mudar de tela.
   - Reprocesse uma cópia idêntica de um PDF arquivado. Confira a recusa e a confirmação, a preservação dos arquivos e a contagem única na produtividade.
3. Confira persistência de destino e retenção. Mesmo com prazo configurado, nenhum registro ou PDF deve ser apagado. Teste cadastro, cancelamento e exclusão entre homônimos. Preserve histórico e produtividade.
4. Na unidade mapeada, teste limites de caminho, sincronização e publicação exclusiva. Compare SHA-256 antes da remoção. Repita com destino ocupado por outro arquivo e com dois publicadores concorrentes. Preserve o primeiro publicado e a origem em conflito.
5. Interrompa o acesso em ensaios separados durante a cópia, após publicação e antes da remoção. Reabra sem rede, restabeleça e confira. Só aceite conclusão com verificação gravada, destino íntegro e origem ausente em pasta acessível. Mantenha cópias incertas pendentes.
6. Compare tela e PDF aos totais previstos combinando período e tipo. Confira data substituta, ausência de recontagem, intervalo inválido, resultado vazio e recusa de sobrescrita do relatório.
7. Confira instruções, pasta, permissões, manual com diário desligado, automático sem senha após reabertura e retenção dos 30 últimos automáticos por pasta ao gerar a 31ª cópia. Preserve os backups manuais e anteriores à restauração. Verifique as cópias. Chave incorreta, senha antiga errada ou arquivo alterado devem preservar o banco atual.
8. Restaure cópia íntegra. Compare histórico, pendências, versão anterior e hashes dos PDFs. Com aplicativo fechado e backup verificado, desinstale e reinstale. Confira histórico, catálogo, PDFs e backups. Repita a recuperação em estação limpa com cópia protegida da chave original.

## Versionamento

Use `project.version` em [pyproject.toml](../pyproject.toml) como fonte da versão do aplicativo e do instalador. Durante a homologação, mantenha a série `0.x.y`. Para correções, incremente o último número. Para funcionalidades novas ou mudanças incompatíveis, incremente o número do meio e zere o último. Registre incompatibilidades e instruções de migração. Reserve `1.0.0` para a primeira versão estável aprovada.

1. Durante o desenvolvimento, registre mudanças em **Em desenvolvimento** no [histórico de versões](../CHANGELOG.md). Agrupe as alterações de um mesmo lançamento.
2. Ao preparar uma versão, atualize `project.version` e abra uma seção no histórico com esse número e a data. Execute as verificações da próxima seção antes de marcar o commit.
3. Crie uma tag anotada no commit que define a versão. Por exemplo, para a versão 0.2.0, use `git tag -a v0.2.0 -m "SAME digital 0.2.0"`. Preserve as tags existentes. Para uma nova distribuição com código alterado, atribua outra versão.
4. Ao gerar o instalador, registre tag, commit e SHA-256 do executável. Registre a aprovação no Windows separadamente.

## Gerar uma versão

Gere pacotes somente sob solicitação. No GitHub Actions, o fluxo manual [Instalador de homologação](../.github/workflows/installer.yml) verifica o projeto e compila no Ubuntu. Aguarde o segundo trabalho no Windows validar interpretador distribuído, manifesto e desinstalação. A disponibilidade do artefato não comprova sucesso. CI sem rede hospitalar.

Para compilação local, use Ubuntu 24.04 x64, Python 3.14 em ambiente virtual, [dependências de desenvolvimento](../README.md#ambiente-de-desenvolvimento), Tesseract com português, NSIS amd64 Unicode e 7-Zip.

```bash
sudo apt-get install nsis 7zip
python -m pre_commit run --all-files
git diff --check
python installer/build.py
versao=$(python -c 'from installer.build import VERSION; print(VERSION)')
(cd dist && sha256sum --check "SAME-digital-${versao}-windows-x64.exe.sha256")
```

O preparo baixa dependências públicas para `build/win` e verifica SHA-256 antes do uso. Para executáveis fora do PATH, defina `MAKENSIS` e `SEVENZIP`. Não versione `build/` ou `dist/`. Ao mudar dependências, revise licenças e binários, atualize `pyproject.toml` e `installer/windows.lock.json` e repita os testes. Inclua novos módulos em `installer/modules.txt`.

## Verificar o instalador

Use o executável indicado ao final da compilação, diretamente em `dist/`. Subpastas podem conter pacotes anteriores com o mesmo nome e versão. Registre o SHA-256 de cada compilação.

Na pasta do download, informe o caminho do instalador no PowerShell e compare o valor com o SHA-256 recebido por canal confiável antes de executar o arquivo.

```powershell
$instalador = Read-Host "Caminho do instalador"
Get-FileHash -LiteralPath $instalador -Algorithm SHA256
```

Após instalar, execute a autoverificação no PowerShell. Ela usa arquivos sintéticos temporários e carrega as duas APIs do cliente Firebird sem consultar o servidor. Confira a mensagem de sucesso e o código de saída zero.

```powershell
$chave = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Prontuarios'
$pasta = Get-ItemPropertyValue -Path $chave -Name InstallLocation
& "$pasta\app\python.exe" -B -m iniciar --verificar
$LASTEXITCODE
```

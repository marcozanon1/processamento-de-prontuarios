import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from prontuarios.application.backups import BackupSettings
from prontuarios.infrastructure.backup import (
    create_backup,
    needs_password,
    verify_backup,
)
from prontuarios.infrastructure.backup_schedule import (
    backup_settings,
    configure_backups,
    run_daily,
)
from prontuarios.presentation.widgets import button, label


class BackupJob(QThread):
    def __init__(self, action: Callable[[], object]):
        super().__init__()
        self.action = action
        self.ok = False

    def run(self) -> None:
        try:
            self.result = self.action()
            self.ok = True
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return


class BackupPanel(QWidget):
    restore = Signal(object, str)
    notice = Signal(str)

    def __init__(self, database: Path):
        super().__init__()
        self.database = database
        self.job: BackupJob | None = None
        self.settings = BackupSettings()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_daily)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(label("Backup do histórico local", "subheading"))
        layout.addWidget(
            label(
                "As cópias são criptografadas e não incluem PDFs. Guarde a chave "
                "de recuperação separadamente. Consulte as instruções."
            )
        )
        row = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Pasta para os backups")
        browse = button("Procurar")
        browse.clicked.connect(self.choose)
        row.addWidget(self.folder)
        row.addWidget(browse)
        layout.addLayout(row)
        self.daily = QCheckBox(
            "Backup diário com o aplicativo aberto · manter os 30 últimos automáticos"
        )
        layout.addWidget(self.daily)
        self.last = label("")
        layout.addWidget(self.last)
        row = QHBoxLayout()
        self.apply = button("Salvar configurações", True)
        self.apply.clicked.connect(self.configure)
        row.addWidget(self.apply)
        self.help_button = button("Instruções de backup")
        self.help_button.clicked.connect(self.instructions)
        row.addWidget(self.help_button)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.manual = button("Backup manual")
        self.verify = button("Verificar cópia")
        self.recover = button("Restaurar")
        for widget in (self.manual, self.verify, self.recover):
            row.addWidget(widget)
        layout.addLayout(row)
        self.manual.clicked.connect(self.create_manual)
        self.verify.clicked.connect(self.inspect)
        self.recover.clicked.connect(self.request_restore)
        self.status = label("")
        layout.addWidget(self.status)
        layout.addStretch()
        self.reload()
        self.timer.start(60000)
        self.check_daily()

    def instructions(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Instruções de backup")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.resize(720, 520)
        layout = QVBoxLayout(dialog)
        guide = QTextBrowser()
        guide.document().setDocumentMargin(16)
        guide.setHtml(
            "<h3>1. Como funcionam os backups</h3>"
            "<p>O arquivo <b>.bak</b> guarda o histórico, os cadastros, as pendências "
            "e as configurações do banco local. Guarde os PDFs separadamente.</p>"
            "<p>Em <b>Configurações → Backups</b>, clique em <b>Procurar</b> e escolha "
            "uma pasta protegida, de preferência em outro disco. Se quiser uma cópia "
            "automática, marque <b>Backup diário</b>. Clique em "
            "<b>Salvar configurações</b>.</p>"
            "<p><b>Backup diário</b> cria uma cópia por dia com o programa aberto. "
            "Cada pasta mantém as 30 cópias automáticas mais recentes. "
            "<b>Backup manual</b> cria uma cópia a qualquer momento, mesmo com o "
            "diário desativado. O programa preserva todas as cópias manuais e as "
            "que cria antes de uma restauração.</p>"
            "<p><b>Guarde a chave.</b> Os novos backups são criptografados sem senha. "
            "Após a primeira cópia, peça à equipe de informática que guarde uma cópia "
            "de <b>same-backup.key</b> em local seguro, separado dos backups e do "
            "computador. Sem a chave original, não é possível restaurá-los.</p>"
            "<p>Pasta da chave no Windows<br><b>%LOCALAPPDATA%\\Prontuarios</b></p>"
            "<h3>2. Como restaurar um backup</h3>"
            "<p>A restauração recupera os dados da data da cópia. Os PDFs permanecem "
            "onde estão. Antes da troca, o programa salva uma cópia do histórico "
            "atual na pasta do banco.</p>"
            "<p><b>Em outro computador</b>, peça à equipe de informática que coloque "
            "a chave original na pasta indicada acima, com o programa fechado. "
            "Não substitua uma chave existente.</p>"
            "<ol><li>Aguarde o fim das operações. Em <b>Configurações → Backups</b>, "
            "clique em <b>Verificar cópia</b> e escolha o arquivo <b>.bak</b>. "
            "Só backups antigos pedem a senha original.</li>"
            "<li>Quando aparecer <b>Cópia íntegra e compatível</b>, clique em "
            "<b>Restaurar</b>, selecione o mesmo arquivo e confirme.</li>"
            "<li>Após a reabertura, confira o histórico e os PDFs arquivados depois "
            "da data da cópia antes de processar novos lotes.</li></ol>"
        )
        layout.addWidget(guide)
        close = button("Fechar")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        dialog.open()

    def reload(self) -> None:
        try:
            self.settings = backup_settings(self.database)
        except (sqlite3.Error, OSError, ValueError):
            self.status.setText("Falha ao ler a configuração dos backups.")
            return
        self.folder.setText(str(self.settings.folder or ""))
        self.daily.setChecked(self.settings.enabled or self.settings.folder is None)
        day = self.settings.last_success
        self.last.setText(
            f"Último automático em {day:%d/%m/%Y}"
            if day
            else "Nenhum backup automático registrado nesta pasta."
        )

    def choose(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Pasta de backups")
        if path:
            self.folder.setText(path)

    def configure(self) -> None:
        folder = Path(self.folder.text().strip())
        enabled = self.daily.isChecked()
        self._start(
            lambda: configure_backups(self.database, folder, enabled),
            "Configuração salva.",
            self.configured,
        )

    def configured(self, result: object) -> None:
        self.reload()
        self.check_daily()

    def _start(
        self,
        action: Callable[[], object],
        message: str,
        on_success: Callable[[object], None] | None = None,
    ) -> None:
        if self.job:
            return
        self.status.setText("Aguarde a conclusão da operação…")
        self.setEnabled(False)
        self.job = BackupJob(action)
        self.success = message
        self.on_success = on_success
        self.job.finished.connect(self._finished)
        self.job.start()

    def _finished(self) -> None:
        assert self.job
        job = self.job
        job.deleteLater()
        self.job = None
        self.setEnabled(True)
        callback = self.on_success
        self.on_success = None
        self.status.setText(
            self.success
            if job.ok
            else "Falha. Confira a pasta, o espaço, a cópia e a chave ou senha antiga."
        )
        self.notice.emit(self.status.text())
        if job.ok and callback:
            callback(job.result)

    def check_daily(self) -> None:
        today = date.today()
        if not self.job and self.settings.due(today):
            self._start(
                lambda: run_daily(self.database, today),
                "Backup diário criado e verificado.",
                lambda _: self.reload(),
            )

    def create_manual(self) -> None:
        folder = self.settings.folder
        if not folder or Path(self.folder.text()) != folder:
            self.status.setText("Salve a pasta de backups antes de criar uma cópia.")
            return
        self._start(
            lambda: create_backup(self.database, folder),
            "Backup manual criado e verificado.",
        )

    def select(self, action: Callable[[Path, str], None]) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar backup",
            str(self.settings.folder or ""),
            "Backups (*.bak)",
        )
        if not filename:
            return
        archive = Path(filename)

        def selected(legacy: object) -> None:
            password = ""
            if legacy:
                password, ok = QInputDialog.getText(
                    self,
                    "Backup antigo",
                    "Senha original da cópia",
                    QLineEdit.EchoMode.Password,
                )
                if not ok or not password:
                    return
            action(archive, password)

        self._start(lambda: needs_password(archive), "", selected)

    def inspect(self) -> None:
        self.select(self._verify)

    def _verify(self, archive: Path, password: str) -> None:
        self._start(
            lambda: verify_backup(archive, self.database.parent, password),
            "Cópia íntegra e compatível.",
        )

    def request_restore(self) -> None:
        self.select(self._confirm_restore)

    def _confirm_restore(self, archive: Path, password: str) -> None:
        answer = QMessageBox.question(
            self,
            "Restaurar histórico",
            "O histórico será restaurado. Registros posteriores ficarão apenas "
            "no backup anterior, salvo junto ao banco. Nenhum PDF será alterado. "
            "Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.restore.emit(archive, password)

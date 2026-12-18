import sqlite3
from collections.abc import Callable
from datetime import date
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)

from prontuarios.application.backups import BackupSettings
from prontuarios.infrastructure.backup import create_backup, verify_backup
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
            self.action()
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
        self.secret = ""
        self.settings = BackupSettings()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_daily)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(label("Backup do histórico local", "subheading"))
        layout.addWidget(
            label(
                "Use um volume protegido para o banco. Os backups são criptografados "
                "e não incluem PDFs. Guarde a senha para conseguir restaurá-los."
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
        self.password = QLineEdit()
        self.confirm = QLineEdit()
        for edit, hint in (
            (self.password, "Senha da sessão"),
            (self.confirm, "Confirmar senha"),
        ):
            edit.setEchoMode(QLineEdit.EchoMode.Password)
            edit.setPlaceholderText(hint)
        row = QHBoxLayout()
        row.addWidget(self.password)
        row.addWidget(self.confirm)
        self.apply = button("Salvar e ativar senha", True)
        self.apply.clicked.connect(self.configure)
        row.addWidget(self.apply)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.manual = button("Criar backup")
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
        self.status.setText("Informe a senha nesta sessão para iniciar os backups.")
        self.reload()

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
        password = self.password.text()
        if not password.strip() or password != self.confirm.text():
            self.status.setText("Informe e confirme a mesma senha de backup.")
            return
        folder = Path(self.folder.text().strip())
        enabled = self.daily.isChecked()
        self.timer.stop()
        self.secret = ""
        self.password.clear()
        self.confirm.clear()
        self._start(
            lambda: configure_backups(self.database, folder, enabled),
            "Configuração salva. Senha ativa nesta sessão.",
            password,
        )

    def _start(
        self, action: Callable[[], object], message: str, password: str = ""
    ) -> None:
        if self.job:
            return
        self.status.setText("Aguarde a conclusão da operação…")
        self.setEnabled(False)
        self.job = BackupJob(action)
        self.success = message
        self.new_password = password
        self.job.finished.connect(self._finished)
        self.job.start()

    def _finished(self) -> None:
        assert self.job
        ok = self.job.ok
        self.job.deleteLater()
        self.job = None
        self.setEnabled(True)
        configured = bool(self.new_password)
        if ok and configured:
            self.secret = self.new_password
            self.timer.start(60000)
        self.new_password = ""
        self.status.setText(
            self.success
            if ok
            else "Falha. Confira a pasta, o espaço, a senha e a cópia."
        )
        self.notice.emit(self.status.text())
        self.reload()
        if ok and configured:
            self.check_daily()

    def check_daily(self) -> None:
        today = date.today()
        if not self.job and self.secret and self.settings.due(today):
            self._start(
                lambda: run_daily(self.database, self.secret, today),
                "Backup diário criado e verificado.",
            )

    def ready(self) -> bool:
        if not self.secret or self.password.text() or self.confirm.text():
            self.status.setText("Salve a senha da sessão antes de continuar.")
            return False
        return True

    def create_manual(self) -> None:
        folder = self.settings.folder
        if not self.ready():
            return
        if not folder or Path(self.folder.text()) != folder:
            self.status.setText("Salve a pasta de backups antes de criar uma cópia.")
            return
        self._start(
            lambda: create_backup(self.database, folder, self.secret),
            "Backup manual criado e verificado.",
        )

    def select(self) -> Path | None:
        if not self.ready():
            return None
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "Selecionar backup",
            str(self.settings.folder or ""),
            "Backups (*.bak)",
        )
        return Path(filename) if filename else None

    def inspect(self) -> None:
        if archive := self.select():
            self._start(
                lambda: verify_backup(archive, self.database.parent, self.secret),
                "Cópia íntegra e compatível.",
            )

    def request_restore(self) -> None:
        if archive := self.select():
            answer = QMessageBox.question(
                self,
                "Restaurar histórico",
                "O histórico será restaurado. Registros posteriores "
                "ficarão apenas no backup anterior, salvo junto ao banco com a senha "
                "desta sessão. Nenhum PDF será alterado. Continuar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                self.restore.emit(archive, self.secret)

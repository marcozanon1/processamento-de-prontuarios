import ctypes
import json
import sys
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from prontuarios.infrastructure.firebird import FirebirdSource


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, *, decrypt: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("DPAPI unavailable")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    transform = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.addressof(buffer))
    result = _Blob()
    # CRYPTPROTECT_UI_FORBIDDEN, current user scope.
    if not transform(
        ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free(result.data)


class ConnectionFile:
    def __init__(self, path: Path):
        self.path = path

    def save(self, source: FirebirdSource) -> None:
        encrypted = _dpapi(json.dumps(asdict(source)).encode(), decrypt=False)
        with TemporaryDirectory(dir=self.path.parent) as folder:
            temporary = Path(folder) / self.path.name
            temporary.write_bytes(encrypted)
            temporary.replace(self.path)

    def load(self) -> FirebirdSource | None:
        try:
            encrypted = self.path.read_bytes()
        except FileNotFoundError:
            return None
        try:
            match json.loads(_dpapi(encrypted, decrypt=True)):
                case {
                    "database": str(database),
                    "user": str(user),
                    "password": str(password),
                    "charset": (str() | None) as charset,
                    "legacy": bool(legacy),
                } if database and user and password:
                    return FirebirdSource(database, user, password, charset, legacy)
        except (ValueError, RecursionError):
            pass
        raise OSError("Invalid connection file")

    def delete(self) -> None:
        self.path.unlink(missing_ok=True)

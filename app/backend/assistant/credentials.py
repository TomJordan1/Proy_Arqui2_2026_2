"""Credencial BYOK en memoria o protegida para el usuario de Windows."""
import ctypes
import os
import re
from ctypes import wintypes
from pathlib import Path
from tempfile import NamedTemporaryFile

_KEY = re.compile(r"[A-Za-z0-9_.~-]{12,200}", re.ASCII)
_SECRET = re.compile(r"(?i)\bsk-[A-Za-z0-9_-]{12,}\b")


def validated_key(value: str) -> str:
    key = value.strip()
    if not _KEY.fullmatch(key):
        raise ValueError("Introduce una clave de API válida, sin espacios.")
    return key


def redact(text: str, key: str = "") -> str:
    if key:
        text = text.replace(key, "[clave omitida]")
    return _SECRET.sub("[clave omitida]", text)


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, decrypt: bool) -> bytes:
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    incoming = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = _Blob(len(data), incoming)
    result = _Blob()
    operation = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    operation.argtypes = (
        ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.POINTER(_Blob), ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob),
    )
    operation.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel.LocalFree.restype = ctypes.c_void_p
    try:
        # CRYPTPROTECT_UI_FORBIDDEN. Sin el flag LOCAL_MACHINE, DPAPI liga el secreto al usuario.
        if not operation(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
            raise OSError("Windows no pudo procesar la credencial protegida.")
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.memset(incoming, 0, len(data))
        if result.data:
            if decrypt:
                ctypes.memset(result.data, 0, result.size)
            kernel.LocalFree(result.data)


class CredentialStore:
    def __init__(self, path: Path):
        self.path = path

    @property
    def supported(self) -> bool:
        return os.name == "nt"

    def load(self) -> str | None:
        if not self.supported or not self.path.exists():
            return None
        with self.path.open("rb") as source:
            encrypted = source.read(8193)
        if not 0 < len(encrypted) <= 8192:
            raise ValueError("Tamaño de credencial protegida inválido.")
        return validated_key(_dpapi(encrypted, decrypt=True).decode("ascii"))

    def save(self, key: str) -> None:
        if not self.supported:
            raise OSError("El almacenamiento protegido está disponible en Windows.")
        encrypted = _dpapi(validated_key(key).encode("ascii"), decrypt=False)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(dir=self.path.parent, suffix=".dpapi.tmp", delete=False) as target:
                temporary = Path(target.name)
                target.write(encrypted)
            temporary.replace(self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def remove(self) -> None:
        self.path.unlink(missing_ok=True)

"""Ajustes comunes de los tests."""
import pytest


@pytest.fixture(autouse=True)
def _sin_vault_real(monkeypatch):
    """Ningún test escribe en el vault de Obsidian de verdad aunque sparkloom.toml tenga [vault] ruta."""
    monkeypatch.setenv("SPARKLOOM_SIN_VAULT", "1")

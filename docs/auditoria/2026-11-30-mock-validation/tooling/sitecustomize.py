"""Trava de rede: nenhuma conexão para fora do loopback nesta sessão de testes.

O repositório tem um `.env` com credenciais reais. Confiar apenas em
`STOCKFLOW_BACKEND=demo` deixaria um import distraído alcançar o Supabase.
Aqui a recusa é do socket, antes de qualquer biblioteca: o que não é
127.0.0.1/::1 levanta `RuntimeError` com o destino no texto, então um escape
aparece como falha barulhenta em vez de uma chamada silenciosa.

Ativar com PYTHONPATH apontando para este diretório.
"""
import socket

_LOCAIS = {"127.0.0.1", "::1", "localhost", ""}


class RedeBloqueada(RuntimeError):
    pass


def _destino(endereco):
    if isinstance(endereco, tuple) and endereco:
        return str(endereco[0])
    return str(endereco)


def _barrar(original):
    def envoltorio(self, endereco, *args, **kwargs):
        alvo = _destino(endereco)
        if alvo not in _LOCAIS and not alvo.startswith("/"):
            raise RedeBloqueada(
                f"conexao de rede bloqueada nesta sessao de testes: {alvo!r}"
            )
        return original(self, endereco, *args, **kwargs)
    return envoltorio


socket.socket.connect = _barrar(socket.socket.connect)
socket.socket.connect_ex = _barrar(socket.socket.connect_ex)

_criar_original = socket.create_connection


def create_connection(address, *args, **kwargs):
    alvo = _destino(address)
    if alvo not in _LOCAIS:
        raise RedeBloqueada(
            f"conexao de rede bloqueada nesta sessao de testes: {alvo!r}"
        )
    return _criar_original(address, *args, **kwargs)


socket.create_connection = create_connection

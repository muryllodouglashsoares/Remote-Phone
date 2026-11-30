"""Exceções compartilhadas entre serviços e rotas."""


class Unavailable(Exception):
    """O recurso não existe ou não pôde ser usado neste computador (mensagem já em pt-BR)."""

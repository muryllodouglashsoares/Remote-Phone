"""Exceções compartilhadas entre serviços e rotas."""


class Unavailable(Exception):
    """O recurso não existe ou não pôde ser usado neste computador (mensagem já em pt-BR)."""


class SeekNotSupported(Unavailable):
    """O player atual não permite mudar a posição da reprodução."""

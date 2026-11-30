"""Lista dos setores com painel. Cada app de setor se registra no seu apps.py (método ready)."""
_setores = []


def registrar(setor):
    if all(s.codigo != setor.codigo for s in _setores):
        _setores.append(setor)


def setores():
    return list(_setores)


def setores_visiveis(user):
    return [s for s in _setores if s.pode_ver(user)]

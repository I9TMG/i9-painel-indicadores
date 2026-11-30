from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render

from . import registro


@login_required
def inicio(request):
    """Tela inicial: um botão por setor que o usuário pode ver."""
    setores = registro.setores_visiveis(request.user)
    if not setores:
        raise PermissionDenied("Sem permissão para nenhum painel.")
    base = setores[0].config("TEMPLATE_BASE")
    return render(request, "paineis/inicio.html", {"setores": setores, "painel_base": base})

"""
{% static_v 'paineis/painel.css' %} → /static/paineis/painel.css?v=<data de modificação>

Faz o navegador baixar de novo CSS e JS sempre que o arquivo mudar (evita ver o visual antigo em cache).
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(caminho):
    url = static(caminho)
    arquivo = finders.find(caminho)
    if arquivo and os.path.exists(arquivo):
        return f"{url}?v={int(os.path.getmtime(arquivo))}"
    return url

from django import template

from ..i18n import tr

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, text):
    """{% t "English text" %}: the text in the page's language."""
    return tr(context.get('lang', 'en'), text)


@register.filter
def tr_in(text, lang):
    """{{ value|tr_in:lang }} for labels that come from the models (statuses, kinds)."""
    return tr(lang, str(text))

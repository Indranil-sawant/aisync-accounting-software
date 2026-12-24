from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()


def format_indian_number(value):
    """Format a number using the Indian numbering system (e.g. 1,23,456.00)."""
    if value is None or value == '':
        return '0.00'
    try:
        num = Decimal(str(value)).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError, TypeError):
        return str(value)

    sign = '-' if num < 0 else ''
    num = abs(num)
    integer_part, decimal_part = f'{num:.2f}'.split('.')

    if len(integer_part) <= 3:
        formatted_int = integer_part
    else:
        last_three = integer_part[-3:]
        rest = integer_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        formatted_int = ','.join(reversed(groups)) + ',' + last_three

    return f'{sign}{formatted_int}.{decimal_part}'


@register.filter(name='inr')
def inr_filter(value, symbol='₹'):
    """Format value as Indian Rupees: ₹1,23,456.00."""
    return f'{symbol}{format_indian_number(value)}'


@register.filter(name='indian_num')
def indian_num_filter(value):
    """Format value with Indian commas without currency symbol."""
    return format_indian_number(value)

from django import template

register = template.Library()


@register.filter
def has_role(user_role, role):
    return user_role == role


@register.filter
def is_admin(user_role):
    return user_role == 'ADMIN'

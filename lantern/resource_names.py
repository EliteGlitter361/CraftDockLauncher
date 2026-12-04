"""Consistent Chinese-first names for list rows and project details."""
import re


def resource_name(hit):
    clean=lambda value:' '.join(str(value or '').split())
    zh=clean(hit.get('zh_title'))
    title=clean(hit.get('title'))
    en=clean(hit.get('en_title')) or title
    if zh and re.search(r'[\u4e00-\u9fff]',en) and not re.search(r'[A-Za-z]',en):en=''
    if zh and en and zh.casefold()!=en.casefold():return zh+'  |  '+en
    return zh or en or title

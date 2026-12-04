"""Independent custom homepage validation and update manifest handling."""
import json,re
from pathlib import Path
from urllib.parse import urlsplit
import requests
from packaging.version import Version,InvalidVersion


def validate_home(data):
    if not isinstance(data,dict):raise ValueError('主页配置必须为 JSON 对象')
    result={'title':str(data.get('title','从这里，开启新世界。'))[:100],
            'subtitle':str(data.get('subtitle','每一个方块，都是新的可能。'))[:200], 'links':[]}
    for item in data.get('links',[])[:12]:
        parsed=urlsplit(item.get('url',''))
        if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError('主页链接仅支持不含账户密码的 HTTPS 地址')
        result['links'].append({'text':str(item.get('text','链接'))[:40],'url':item['url']})
    return result


def fetch_update(url,current='0.3.0'):
    parsed=urlsplit(url)
    if parsed.scheme!='https' or not parsed.hostname:raise ValueError('更新清单地址必须为 HTTPS')
    response=requests.get(url,headers={'User-Agent':'CraftDock/0.3.0'},timeout=(10,30))
    response.raise_for_status()
    data=response.json()
    try:available=Version(data['version'])>Version(current)
    except (KeyError,InvalidVersion):raise ValueError('更新清单版本无效')
    if available:
        if urlsplit(data.get('url','')).scheme!='https':raise ValueError('更新文件地址必须为 HTTPS')
        if not re.fullmatch('[0-9a-fA-F]{64}',data.get('sha256','')):raise ValueError('更新清单必须提供 SHA-256 校验值')
    return {'available':available,'version':data['version'],'url':data.get('url',''),'sha256':data.get('sha256',''),'notes':str(data.get('notes',''))[:10000]}

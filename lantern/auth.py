"""Third-party Yggdrasil and Minecraft profile operations, from public APIs."""
import base64
from pathlib import Path
import uuid
from urllib.parse import urlsplit
import requests


def api_root(value):
    parsed=urlsplit(value)
    if parsed.scheme!='https' or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('认证服务器必须是完整的 HTTPS API 根地址')
    return value.rstrip('/')+'/'


def post(root,endpoint,payload):
    r=requests.post(api_root(root)+endpoint,json=payload,timeout=(15,45),headers={'User-Agent':'CraftDock/0.2.0'})
    if not r.ok:
        raise ValueError('认证服务拒绝请求（HTTP '+str(r.status_code)+'），请检查登录信息或重新登录')
    return r.json() if r.content else {}


def ygg_login(server,username,password):
    response=post(server,'authserver/authenticate',{'agent':{'name':'Minecraft','version':1},'username':username,'password':password,'clientToken':uuid.uuid4().hex,'requestUser':True})
    profiles=response.get('availableProfiles',[])
    selected=response.get('selectedProfile')
    if selected and not profiles:
        profiles=[selected]
    if not profiles:
        raise ValueError('此账户没有可用角色，请先在认证站创建角色')
    return dict(server=api_root(server),access_token=response['accessToken'],client_token=response['clientToken'],profiles=profiles)


def ygg_refresh(account,token,client_token):
    result=post(account['server'],'authserver/refresh',dict(accessToken=token,clientToken=client_token,selectedProfile={'id':account['id'],'name':account['name']},requestUser=True))
    return dict(access_token=result['accessToken'],client_token=result.get('clientToken',client_token),id=result.get('selectedProfile',account)['id'],name=result.get('selectedProfile',account)['name'])


def injector(network,root,server,report):
    r=requests.get('https://authlib-injector.yushi.moe/artifact/latest.json',timeout=(15,45))
    r.raise_for_status()
    meta=r.json()
    target=Path(root)/'launcher-libraries/authlib-injector'/str(meta['build_number'])/'authlib-injector.jar'
    network.file(meta['download_url'],target,meta['checksums'],progress=report)
    config=requests.get(api_root(server),timeout=(15,45))
    config.raise_for_status()
    return [f'-javaagent:{target}={api_root(server)}','-Dauthlibinjector.yggdrasil.prefetched='+base64.b64encode(config.content).decode('ascii')]


def microsoft_profile(client_id,redirect,refresh_token):
    import minecraft_launcher_lib as mc
    return mc.microsoft_account.complete_refresh(client_id,None,redirect,refresh_token)


def skin_operation(p,profile):
    headers={'Authorization':'Bearer '+profile['access_token']}
    root='https://api.minecraftservices.com/minecraft/profile'
    action=p['operation']
    if action=='profile':
        r=requests.get(root,headers=headers,timeout=(15,45))
    elif action=='upload_skin':
        path=Path(p['path'])
        with path.open('rb') as f:
            r=requests.post(root+'/skins',headers=headers,data={'variant':p.get('variant','classic')},files={'file':(path.name,f,'image/png')},timeout=(15,60))
    elif action=='reset_skin':
        r=requests.delete(root+'/skins/active',headers=headers,timeout=(15,45))
    elif action=='cape':
        r=requests.put(root+'/capes/active',headers=headers,json={'capeId':p['cape_id']},timeout=(15,45))
    elif action=='hide_cape':
        r=requests.delete(root+'/capes/active',headers=headers,timeout=(15,45))
    else:
        raise ValueError('未知皮肤操作')
    r.raise_for_status()
    return r.json() if r.content else {'success':True}


def nide_agent(network,root,server_id,report):
    import re
    if not re.fullmatch(r'[0-9a-fA-F]{32}',server_id):raise ValueError('统一通行证服务器 ID 必须为 32 位十六进制字符串')
    response=requests.get('https://auth.mc-user.com:233/'+server_id,timeout=(15,45))
    response.raise_for_status()
    metadata=response.json()
    sha=metadata.get('sha1') or metadata.get('jarSha1') or metadata.get('jarHash')
    if not sha:raise ValueError('认证站没有提供认证组件校验值')
    target=Path(root)/'launcher-libraries/nide8auth.jar'
    algorithm={32:'md5',40:'sha1',64:'sha256'}.get(len(sha))
    if not algorithm:raise ValueError('认证组件校验值格式无效')
    network.file('https://login.mc-user.com:233/index/jar',target,{algorithm:sha},progress=report)
    return ['-javaagent:'+str(target)+'='+server_id]

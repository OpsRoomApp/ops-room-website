import json,sys,urllib.request,urllib.error
sys.stdout.reconfigure(encoding='utf-8')
E={}
for l in open('/opt/ops-control-bot/.env'):
    l=l.strip()
    if l and not l.startswith('#') and '=' in l:
        k,v=l.split('=',1); E[k.strip()]=v.strip()
API='https://discord.com/api/v10'; T=E['DISCORD_TOKEN']; G=E['GUILD_ID']
def get(p):
    r=urllib.request.Request(API+p,headers={'Authorization':'Bot '+T,'User-Agent':'audit'})
    try:
        with urllib.request.urlopen(r,timeout=20) as x: return x.status,json.loads(x.read().decode())
    except urllib.error.HTTPError as e:
        try: return e.code,json.loads(e.read().decode())
        except Exception: return e.code,None
out={}
st,g=get(f'/guilds/{G}?with_counts=true'); out['counts']={'approximate_member_count':g.get('approximate_member_count'),'approximate_presence_count':g.get('approximate_presence_count')} if isinstance(g,dict) else g
st,onb=get(f'/guilds/{G}/onboarding'); out['onboarding_status']=st; out['onboarding']=onb
st,w=get(f'/guilds/{G}/welcome-screen'); out['welcome_screen_status']=st; out['welcome_screen']=w
for cid in ['1587267194474201122','1586924471208382485','1522060679106920522']:
    st,c=get(f'/channels/{cid}'); out['chan_'+cid]={'status':st,'name':c.get('name') if isinstance(c,dict) else c,'type':c.get('type') if isinstance(c,dict) else None,'parent_id':c.get('parent_id') if isinstance(c,dict) else None,'thread_metadata':c.get('thread_metadata') if isinstance(c,dict) else None}
st,ann=get('/channels/1522225431242080377/messages?limit=3'); out['announcements']=[{'content':m.get('content'),'embeds':[{'title':e.get('title'),'description':e.get('description'),'url':e.get('url')} for e in m.get('embeds',[])]} for m in ann] if isinstance(ann,list) else ann
st,dl=get('/channels/1522225534514499724/messages?limit=2'); out['downloads']=[{'content':m.get('content'),'embeds':[{'title':e.get('title'),'description':e.get('description'),'url':e.get('url'),'fields':e.get('fields')} for e in m.get('embeds',[])]} for m in dl] if isinstance(dl,list) else dl
for uid in ['350213550788050944']:
    st,m=get(f'/guilds/{G}/members/{uid}'); out['inviter_'+uid]={'status':st,'roles':m.get('roles') if isinstance(m,dict) else m,'nick':m.get('nick') if isinstance(m,dict) else None}
print(json.dumps(out,indent=1,ensure_ascii=False)[:12000])

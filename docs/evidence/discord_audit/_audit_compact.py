import json,sys
sys.stdout.reconfigure(encoding='utf-8')
D=json.load(open('raw_guild.json',encoding='utf-8'))
roles=D['roles']; channels=D['channels']; g=D['guild']
rb={r['id']:r for r in roles}
def ch(id):
    for c in channels:
        if c['id']==id: return c
print('ROLE COUNT',len(roles))
for r in sorted(roles,key=lambda x:-x['position']):
    if r['position']>=20 or r['name'] in ('OPS CONTROL','System Admin','Operations Director','Operations Manager','Developer','Support Dispatch','Moderator','Beta Coordinator','Pro'):
        print(r['position'],r['id'],repr(r['name']),'perms:',r['permissions'],'managed',r['managed'],'mention',r['mentionable'],'hoist',r['hoist'])
print()
print('CATEGORY/CHANNEL TREE:')
for c in sorted(channels,key=lambda x:x['position']):
    if c['type']==4:
        print('CAT',c['position'],c['id'],c['name'])
        for k in sorted(channels,key=lambda x:x['position']):
            if k.get('parent_id')==c['id']:
                print('   ',k['type'],k['position'],k['id'],'#'+k['name'],'topic=',(k.get('topic') or '')[:110])
print()
print('NO-PARENT:',[(c['type'],c['name'],c['id']) for c in channels if not c.get('parent_id') and c['type']!=4])
print()
print('DISCORD db rows tickets count/open:', D.get('db_tickets',{}).get('count'), [r[0:2]+[r[5]] for r in D.get('db_tickets',{}).get('rows',[])])
print('guild_settings:', json.dumps(D.get('db_guild_settings',{}),ensure_ascii=False)[:1200])
print('invites:', [(i['code'], i['channel']['name'], i['channel']['id'], 'uses',i.get('uses'),'max',i.get('max_age'),'expires',i.get('expires_at'),'inviter',i['inviter']['username']) for i in D.get('invites',[]) if isinstance(i,dict)])

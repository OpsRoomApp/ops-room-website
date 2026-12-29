import json,sys
sys.stdout.reconfigure(encoding='utf-8')
D=json.load(open('raw_guild.json',encoding='utf-8'))
roles=D['roles']; channels=D['channels']; g=D['guild']
rb={r['id']:r for r in roles}
M={'VIEW_CHANNEL':1<<10,'SEND_MESSAGES':1<<11,'MANAGE_MESSAGES':1<<13,'EMBED_LINKS':1<<14,'ATTACH_FILES':1<<15,'READ_MESSAGE_HISTORY':1<<16,'MENTION_EVERYONE':1<<17,'MANAGE_THREADS':1<<34,'CREATE_PUBLIC_THREADS':1<<35,'CREATE_PRIVATE_THREADS':1<<36,'SEND_MESSAGES_IN_THREADS':1<<38,'CONNECT':1<<20,'SPEAK':1<<21,'MANAGE_ROLES':1<<28,'MANAGE_CHANNELS':1<<4,'ADMINISTRATOR':1<<3,'MANAGE_WEBHOOKS':1<<29,'BAN_MEMBERS':1<<2,'KICK_MEMBERS':1<<1,'MODERATE_MEMBERS':1<<40,'CREATE_INSTANT_INVITE':1<<0,'MANAGE_EVENTS':1<<33,'CREATE_EVENTS':1<<44}
def compute(member_roles, chan):
    base=0
    for r in member_roles:
        base |= int(r['permissions'])
    if base & M['ADMINISTRATOR']:
        return 0x7fffffffffff
    everyone=[r for r in roles if r['id']==g['id']][0]
    base=int(everyone['permissions'])
    for r in member_roles:
        if r['id']!=g['id']: base |= int(r['permissions'])
    ow=chan.get('permission_overwrites') or []
    def apply(perms, allow, deny):
        perms &= ~deny
        perms |= allow
        return perms
    eo=[o for o in ow if o['id']==g['id']]
    if eo: base=apply(base,int(eo[0]['allow']),int(eo[0]['deny']))
    for r in member_roles:
        if r['id']==g['id']: continue
        o=[x for x in ow if x['id']==r['id']]
        if o: base=apply(base,int(o[0]['allow']),int(o[0]['deny']))
    return base
def names(v): return [k for k,b in M.items() if v & b]
everyone=[r for r in roles if r['id']==g['id']]
member=[r for r in roles if r['name']=='Member']
pro=[r for r in roles if r['name']=='Pro']
print('=== @everyone (unverified) effective VIEW/SEND-ish per channel ===')
for c in sorted(channels,key=lambda x:(x.get('parent_id') or '',x['position'])):
    if c['type']==4: continue
    v=compute(everyone,c)
    print(f"#{c['name']:<28} view={'Y' if v&M['VIEW_CHANNEL'] else 'n'} send={'Y' if v&M['SEND_MESSAGES'] else 'n'} manage_msgs={'Y' if v&M['MANAGE_MESSAGES'] else 'n'} manage_threads={'Y' if v&M['MANAGE_THREADS'] else 'n'} attach={'Y' if v&M['ATTACH_FILES'] else 'n'} embed={'Y' if v&M['EMBED_LINKS'] else 'n'} mentionall={'Y' if v&M['MENTION_EVERYONE'] else 'n'}")
print('=== Member effective (VIEW/SEND/MANAGE/ATTACH/EMBED) ===')
for c in sorted(channels,key=lambda x:(x.get('parent_id') or '',x['position'])):
    if c['type']==4: continue
    v=compute(member,c)
    allow=sorted([k for k in ('VIEW_CHANNEL','SEND_MESSAGES','MANAGE_MESSAGES','ATTACH_FILES','EMBED_LINKS','MENTION_EVERYONE','CREATE_PUBLIC_THREADS','SEND_MESSAGES_IN_THREADS','MANAGE_THREADS') if v&M[k]])
    print(f"#{c['name']:<28} {','.join(allow)}")
print('=== Pro effective view ===')
for c in sorted(channels,key=lambda x:(x.get('parent_id') or '',x['position'])):
    if c['type']==4: continue
    v=compute(pro,c)
    print(f"#{c['name']:<28} view={'Y' if v&M['VIEW_CHANNEL'] else 'n'} send={'Y' if v&M['SEND_MESSAGES'] else 'n'}")
print()
print('=== choose-roles message components ===')
for m in D['messages'].get('1532758789223219282',[]):
    if m.get('components'):
        for row in m['components']:
            print([ (b.get('label'),b.get('custom_id')) for b in row.get('components',[])])
print()
print('=== all roles order summary ===')
for r in sorted(roles,key=lambda x:-x['position']):
    print(r['position'],r['name'],'color',hex(r['color']),'hoist',r['hoist'],'mention',r['mentionable'],'managed',r['managed'])

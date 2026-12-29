import json, re, sys
sys.stdout.reconfigure(encoding='utf-8')
D = json.load(open('raw_guild.json', encoding='utf-8'))
g = D['guild']; roles = D['roles']; channels = D['channels']; me = D['bot_member']
print('GUILD', g)
print('ME', D['me'], 'bot_member roles', me.get('roles'), 'pending', me.get('pending'), 'joined', me.get('joined_at'))
print('INVITES', json.dumps(D.get('invites'), ensure_ascii=False)[:1500])
print('WIDGET', json.dumps(D.get('widget'), ensure_ascii=False)[:600])
print('DB TABLES', D.get('db_tables'))
for k in D:
    if k.startswith('db_') and k != 'db_tables':
        print(k, json.dumps(D[k], ensure_ascii=False)[:2500])
print()
P = {
 'CREATE_INSTANT_INVITE':1<<0,'KICK_MEMBERS':1<<1,'BAN_MEMBERS':1<<2,'ADMINISTRATOR':1<<3,'MANAGE_CHANNELS':1<<4,'MANAGE_GUILD':1<<5,
 'ADD_REACTIONS':1<<6,'VIEW_AUDIT_LOG':1<<7,'PRIORITY_SPEAKER':1<<8,'STREAM':1<<9,'VIEW_CHANNEL':1<<10,'SEND_MESSAGES':1<<11,
 'SEND_TTS_MESSAGES':1<<12,'MANAGE_MESSAGES':1<<13,'EMBED_LINKS':1<<14,'ATTACH_FILES':1<<15,'READ_MESSAGE_HISTORY':1<<16,
 'MENTION_EVERYONE':1<<17,'USE_EXTERNAL_EMOJIS':1<<18,'VIEW_GUILD_INSIGHTS':1<<19,'CONNECT':1<<20,'SPEAK':1<<21,'MUTE_MEMBERS':1<<22,
 'DEAFEN_MEMBERS':1<<23,'MOVE_MEMBERS':1<<24,'USE_VAD':1<<25,'CHANGE_NICKNAME':1<<26,'MANAGE_NICKNAMES':1<<27,'MANAGE_ROLES':1<<28,
 'MANAGE_WEBHOOKS':1<<29,'MANAGE_GUILD_EXPRESSIONS':1<<30,'USE_APPLICATION_COMMANDS':1<<31,'REQUEST_TO_SPEAK':1<<32,
 'MANAGE_EVENTS':1<<33,'MANAGE_THREADS':1<<34,'CREATE_PUBLIC_THREADS':1<<35,'CREATE_PRIVATE_THREADS':1<<36,
 'USE_EXTERNAL_STICKERS':1<<37,'SEND_MESSAGES_IN_THREADS':1<<38,'USE_EMBEDDED_ACTIVITIES':1<<39,'MODERATE_MEMBERS':1<<40,
 'VIEW_CREATOR_MONETIZATION_ANALYTICS':1<<41,'USE_SOUNDBOARD':1<<42,'CREATE_GUILD_EXPRESSIONS':1<<43,'CREATE_EVENTS':1<<44,
 'USE_EXTERNAL_SOUNDS':1<<45,'SEND_VOICE_MESSAGES':1<<46,
}
def perms(v):
    return [k for k,b in P.items() if v & b]
def ch_type(t):
    return {0:'text',2:'voice',4:'category',5:'news',13:'stage',15:'forum',16:'media'}.get(t,str(t))
rbit = {r['id']: r for r in roles}
everyone_role = [r for r in roles if r['id'] == g['id']][0]
print('EVERYONE PERMS', everyone_role['permissions'], perms(int(everyone_role['permissions'])))
print()
print('ROLES (high->low):')
for r in sorted(roles, key=lambda x: -x['position']):
    print(f"  {r['position']:>3} {r['id']} {r['name']!r} color={r['color']} hoist={r['hoist']} mention={r['mentionable']} managed={r['managed']} perms={perms(int(r['permissions']))}")
print()
cats = {c['id']: c for c in channels if c['type'] == 4}
def find_name(t, i):
    if i is None: return '-'
    if i == g['id']: return '@everyone'
    if i in rbit: return '@' + rbit[i]['name']
    return 'member:' + str(i)
print('CHANNELS:')
for c in sorted(channels, key=lambda x: (x.get('parent_id') or '0', x['position'])):
    par = cats.get(c.get('parent_id'))
    print(f"  [{ch_type(c['type'])}] pos={c['position']:>2} {c['id']} #{c['name']!r} parent={('#'+par['name']) if par else '-'} nsfw={c.get('nsfw')} slow={c.get('rate_limit_per_user')} topic={c.get('topic')!r}")
    if c.get('permission_overwrites'):
        for o in c['permission_overwrites']:
            print(f"      overwrite {find_name(o['type'], o['id'])} type={o['type']} allow={perms(int(o['allow']))} deny={perms(int(o['deny']))}")
print()
print('ENV ID MAP:')
for k, v in sorted(D.get('env_ids', {}).items()):
    hit = None
    if v == g['id']: hit = 'GUILD'
    elif v in rbit: hit = 'role:' + rbit[v]['name']
    elif v in {c['id']: c for c in channels}: hit = 'channel:#' + {c['id']: c for c in channels}[v]['name']
    else:
        # maybe user id
        hit = 'NOT a role/channel/guild in this guild'
    print(f"  {k}={v} -> {hit}")
print()
print('MESSAGES/PINS with links or key text:')
linkre = re.compile(r'https?://[^\s)>\]"\']+')
for c in channels:
    cid = c['id']
    ms = D['messages'].get(cid)
    if isinstance(ms, list):
        for m in ms:
            text = m.get('content') or ''
            emb = m.get('embeds') or []
            comp = m.get('components')
            blob = text + ' ' + ' '.join((e.get('description') or '') + ' ' + (e.get('title') or '') for e in emb)
            links = sorted(set(linkre.findall(blob)))
            if links or m.get('author_id') == D['me']['id'] or comp:
                print(f"  #{c['name']} ({cid}) msg {m['id']} author={m['author']} pinned={m['pinned']} ts={m['timestamp']}")
                print('     text:', text[:700].replace('\n',' | '))
                for e in emb: print('     embed:', (e.get('title') or ''), '|', (e.get('description') or '')[:400].replace('\n',' | '))
                if comp: print('     components:', json.dumps(comp)[:500])
                if links: print('     links:', links)
    elif isinstance(ms, dict) and 'error_status' in ms:
        print(f"  #{c['name']} ({cid}) messages error {ms['error_status']} {str(ms.get('error'))[:120]}")
for c in channels:
    cid = c['id']
    ps = D.get('pins', {}).get(cid)
    if ps:
        print(f"  PINS #{c['name']} count={len(ps)}")
        for p in ps:
            print('     pin', p['id'], p['author'], (p.get('content') or '')[:400].replace('\n',' | '))

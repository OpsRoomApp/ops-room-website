import json,sys
sys.stdout.reconfigure(encoding='utf-8')
D=json.load(open('raw_guild.json',encoding='utf-8'))
for cid,name in [('1522225534514499724','downloads'),('1522225386719809718','rules'),('1538004661741822023','resources'),('1532758789223219282','choose-roles'),('1522225886282121447','submit-ticket'),('1536723890259099839','verification')]:
    print('=====',name)
    ms=D['messages'].get(cid)
    if isinstance(ms,list):
        for m in ms:
            print('---',m['id'],m['author'],m['timestamp'],'pinned',m['pinned'])
            print(m['content'])
            for e in m['embeds']:
                print('EMBED TITLE:',e.get('title'))
                print(e.get('description'))
                print('FIELDS:',e.get('fields'))

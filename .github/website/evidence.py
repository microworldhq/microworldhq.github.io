"""Read-only public channel reconciliation for a hosted release check."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import json,re,sys
from pathlib import Path
import catalog as c
from publisher import read,check
def listing(short):
    path='shorts' if short else 'videos'
    page=c.get('https://www.youtube.com/@MicroWorldHQ/'+path)
    value=json.JSONDecoder().raw_decode(page.split('var ytInitialData = ',1)[1])[0]
    check(value['metadata']['channelMetadataRenderer']['externalId']==c.CHANNEL,'Channel mismatch')
    tabs=[q['tabRenderer'] for q in value['contents']['twoColumnBrowseResultsRenderer']['tabs'] if q.get('tabRenderer',{}).get('selected')]
    check(len(tabs)==1 and tabs[0]['title'].lower()==path,'Channel section mismatch')
    result={}
    for card in tabs[0]['content']['richGridRenderer']['contents']:
        data=card.get('richItemRenderer',{}).get('content',{})
        duration=None
        if short and 'shortsLockupViewModel' in data:
            model=data['shortsLockupViewModel']
            vid=model['onTap']['innertubeCommand']['reelWatchEndpoint']['videoId']
            title=model['overlayMetadata']['primaryText']['content']
        elif not short and 'lockupViewModel' in data:
            model=data['lockupViewModel']
            vid=model['contentId']
            title=model['metadata']['lockupMetadataViewModel']['title']['content']
            overlays=model['contentImage']['thumbnailViewModel'].get('overlays',[])
            labels=[b['thumbnailBadgeViewModel'].get('text','') for x in overlays for b in
                    x.get('thumbnailBottomOverlayViewModel',{}).get('badges',[]) if 'thumbnailBadgeViewModel' in b]
            times=[t for t in labels if re.fullmatch(r'\d{1,2}:[0-5]\d',t)]
            if len(times)!=1:continue
            m,s=map(int,times[0].split(':'))
            duration=f'PT{m}M{s}S'
        else:continue
        check(re.fullmatch('[a-zA-Z0-9_-]{11}',vid) and vid not in result,'Ambiguous listing')
        result[vid]=(title,short,duration)
    check(bool(result),'Empty channel section')
    return result
def embed(v,d):
    response=json.loads(c.get('https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D'+v+'&format=json'))
    check(response['author_url'].rstrip('/').lower()=='https://www.youtube.com/@microworldhq' and
          c.normal(response['title'])==c.normal(d['title']) and response['type']=='video' and
          'https://www.youtube.com/embed/'+v in response['html'],'Embed mismatch')
def reconcile():
    old=read(c.HERE/'published.json')
    mapping=read(c.HERE/'expected.json')
    rows=c.feed()
    check(rows,'Missing official feed')
    oldest=min(datetime.fromisoformat(x['published']) for x in rows.values())
    check(not any(v not in rows and datetime.fromisoformat(d['published'])>=oldest for v,d in old.items()),'Unexpected feed gap')
    items,issues=c.candidates(rows,old,mapping)
    films=listing(False)
    shorts=listing(True)
    check(not films.keys()&shorts.keys(),'Duplicate format')
    slots=films|shorts
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs=[]
        for v,d in items.items():
            check(v not in c.BLOCK and re.fullmatch('[a-zA-Z0-9_-]{11}',v),'Unapproved video')
            check(datetime.fromisoformat(d['published'])<=c.now(),'Future item')
            if v not in old:
                check(v in rows and v in slots,'Missing public listing')
            if v in slots:
                title,short,duration=slots[v]
                check(short is d['short'] and c.normal(title)==c.normal(d['title']),'Listing mismatch')
            if v in rows or v not in old:jobs.append(pool.submit(embed,v,d))
        for job in jobs:job.result()
    local=c.now().astimezone()
    have={(d['ep'],d['kind']) for d in items.values()}
    issues.extend('Unconfirmed release' for m in mapping if (m['ep'],m['kind']) not in have and c.due(m,local))
    if local.date().isoformat()>max(a['date'] for a in mapping):issues.append('Extend reviewed calendar')
    return old,items,issues,slots

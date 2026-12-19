"""Read-only public channel reconciliation for a hosted release check."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import json,re,sys
from pathlib import Path
import catalog as c
from publisher import read,check
def runtime(model):
    overlays=model['contentImage']['thumbnailViewModel'].get('overlays',[])
    labels=[b['thumbnailBadgeViewModel'].get('text','') for x in overlays for b in
            x.get('thumbnailBottomOverlayViewModel',{}).get('badges',[]) if 'thumbnailBadgeViewModel' in b]
    times=[t for t in labels if re.fullmatch(r'\d{1,2}:[0-5]\d',t)]
    if len(times)!=1:return None
    m,s=map(int,times[0].split(':'))
    return f'PT{m}M{s}S' if m or s else None

def uploads():
    playlist='UU'+c.CHANNEL[2:]
    page=c.get('https://www.youtube.com/playlist?list='+playlist)
    value=json.JSONDecoder().raw_decode(page.split('var ytInitialData = ',1)[1])[0]
    canonical=value['microformat']['microformatDataRenderer']['urlCanonical']
    check(canonical.removeprefix('https:').removeprefix('http:')=='//www.youtube.com/playlist?list='+playlist,'Wrong uploads page')
    tabs=[t['tabRenderer'] for t in value['contents']['twoColumnBrowseResultsRenderer']['tabs'] if t.get('tabRenderer',{}).get('selected')]
    check(len(tabs)==1,'Ambiguous uploads')
    result={}
    for block in tabs[0]['content']['sectionListRenderer']['contents']:
        for row in block.get('itemSectionRenderer',{}).get('contents',[]):
            if 'lockupViewModel' not in row:continue
            entry=row['lockupViewModel']
            vid=entry['contentId']
            title=entry['metadata']['lockupMetadataViewModel']['title']['content']
            check(re.fullmatch(r'[a-zA-Z0-9_-]{11}',vid) and vid not in result and
                  json.dumps(c.CHANNEL) in json.dumps(entry['metadata']),'Unexpected upload')
            length=runtime(entry)
            if length:result[vid]=(title,length)
    check(bool(result),'Empty uploads page')
    return result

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
            duration=runtime(model)
            if not duration:continue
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
    import bridge
    rows=c.feed()
    check(rows,'Missing official feed')
    mapping=bridge.extend(rows,old)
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
    if local.date().isoformat()>'2027-01-04' and (not bridge.CAL or not bridge.CAL.get('stamp') or
        (c.now()-datetime.fromisoformat(bridge.CAL['stamp'])).total_seconds()>36*3600):issues.append('Check calendar sync')
    return old,items,issues,slots

def public_check():
    old,items,issues,slots=reconcile()
    public=uploads()
    for v,d in items.items():
        if v not in old:
            check(v in public and v in slots,'Release has not propagated')
        if v in public:
            title,duration=public[v]
            check(c.normal(title)==c.normal(d['title']),'Wrong upload')
            if v in slots and not d['short']:check(duration==slots[v][2],'Inconsistent film duration')
            m,s=map(int,re.fullmatch(r'PT(\d+)M(\d+)S',duration).groups())
            check(not d['short'] or m*60+s<=180,'Unexpected Short duration')
            if v in old:check(old[v]['duration']==duration,'Existing duration changed')
        if v in old:
            check(all(d[k]==old[v][k] for k in ('title','ep','kind','short','published')),'Released metadata changed')
            items[v]=old[v]
        else:
            items[v]=dict(d,channel=c.CHANNEL,verifiedPublic=True,status='OK',embed=True,duration=public[v][1])
    return dict(checked=c.now().isoformat(),items=items,issues=issues)

"""Public YouTube Data API queries only. Never use an account login."""
import re,json
from datetime import datetime
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.parse import urlencode
import catalog as c
from publisher import check
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def public_metadata(ids,key):
    check(bool(key) and not any(z.isspace() for z in key),'Missing YouTube Data API key')
    results={}
    for i in range(0,len(ids),50):
        page=ids[i:i+50]
        query=urlencode({'id':','.join(page),'part':'snippet,status,contentDetails','fields':
            'items(id,snippet(channelId,title,publishedAt,liveBroadcastContent),status(privacyStatus,uploadStatus,embeddable),contentDetails(duration,regionRestriction,contentRating(ytRating)))'})
        request=Request('https://www.googleapis.com/youtube/v3/videos?'+query,headers={'X-Goog-Api-Key':key,'Cache-Control':'no-cache','Accept':'application/json'})
        with build_opener(NoRedirect).open(request,timeout=20) as response:
            for row in json.load(response)['items']:
                check(row['id'] in page and row['id'] not in results,'Unexpected public result')
                results[row['id']]=row
    check(results.keys()==set(ids),'Missing public metadata')
    return results
def validate(row,item):
    info=row['snippet']
    flags=row['status']
    meta=row['contentDetails']
    allowed={'GB','US','CA'}
    restrictions=meta.get('regionRestriction',{})
    check(info['channelId']==c.CHANNEL and c.normal(info['title'])==c.normal(item['title']) and info['liveBroadcastContent']=='none','Channel or title mismatch')
    stamp=datetime.fromisoformat(info['publishedAt'])
    check(stamp==datetime.fromisoformat(item['published']) and stamp<=c.now(),'Incorrect time')
    check(flags['privacyStatus']=='public' and flags['uploadStatus']=='processed' and flags['embeddable'] is True,'Not a public embed')
    check(not allowed.intersection(restrictions.get('blocked',[])) and allowed<=set(restrictions.get('allowed',allowed)) and not meta.get('contentRating',{}).get('ytRating'),'Restricted video')
    match=re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?',meta['duration'])
    check(match,'Unknown runtime')
    h,m,s=map(int,match.groups('0'))
    seconds=h*3600+m*60+s
    check(seconds>0 and (not item['short'] or seconds<=180),'Unexpected duration')
    return 'PT%dM%dS'%divmod(seconds,60)

def verify_public(items,key):
    records=public_metadata(sorted(items),key)
    for v,d in items.items():
        check(records[v]['id']==v and validate(records[v],d)==d['duration'],'Inconsistent upload')

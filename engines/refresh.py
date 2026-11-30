"""Bounded, standard-library ingestion. No contact data, paid services or autonomous email."""
import datetime as dt
import json, os, re, tempfile, urllib.request, urllib.parse, math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
UTC=dt.timezone.utc
MAX_BYTES=8_000_000
MAX_PAGES=8
CATEGORIES={'Pumps and valves':r'\b(pumps?|valves?|pumping)\b','Power and electrical':r'\b(generators?|transformers?|switchgear|motors?|electrical equipment)\b','Renewable energy':r'\b(solar panels?|inverters?|wind turbines?|photovoltaic|batteries)\b','Construction machinery':r'\b(excavators?|bulldozers?|forklifts?|cranes?|construction machinery)\b','Manufacturing equipment':r'\b(cnc|machine tools?|compressors?|industrial machinery|production equipment|bearings)\b','Water infrastructure':r'\b(water treatment|filtration equipment|irrigation equipment)\b'}
HS={'8413':'Pumps for liquids','8481':'Valves and similar appliances','8504':'Electrical transformers and converters','8502':'Generating sets','8429':'Self-propelled construction machinery'}

def stamp(v):
    try:
        d=dt.datetime.fromisoformat(str(v).replace('Z','+00:00'))
        return d.astimezone(UTC) if d.tzinfo else None
    except (ValueError,TypeError): return None

def safe_text(v,n=300): return str(v or '')[:n].strip() if isinstance(v,(str,int,float)) else ''
def category(text):
    return next((k for k,p in CATEGORIES.items() if re.search(p,text,re.I)),None)

def fetch(url, host):
    if urllib.parse.urlsplit(url).scheme!='https' or urllib.parse.urlsplit(url).netloc!=host: raise ValueError('Unapproved URL')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): raise ValueError('Redirect blocked')
    req=urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'IndustrialTradeCompass/0.0.1'})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as r:
        raw=r.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise ValueError('Response exceeds limit')
    return json.loads(raw)

def procurement_release(r, now):
    if not isinstance(r,dict): return None
    ocid=safe_text(r.get('ocid')); rid=safe_text(r.get('id')); date=stamp(r.get('date'))
    if not ocid or not rid or not date: return None
    t=r.get('tender') or {}; tags=r.get('tag') or []
    if not isinstance(t,dict): return None
    # Invalidate older active entries on lifecycle changes, even without a new title.
    status=safe_text(t.get('status')).lower(); inactive=status in ('cancelled','complete','unsuccessful','withdrawn') or any(x in tags for x in ('tenderCancellation','award','contract','contractTermination','awardCancellation'))
    base={'id':ocid,'release_id':rid,'updated':date.isoformat(),'active':False}
    if inactive: return base
    title=safe_text(t.get('title')); desc=safe_text(t.get('description'),1500)
    cat=category(title+' '+desc); deadline=stamp((t.get('tenderPeriod') or {}).get('endDate'))
    if not cat or not title or status!='active' or not deadline or deadline<=now: return base
    value=t.get('value') or {}; amount=value.get('amount'); currency=safe_text(value.get('currency'),3)
    if isinstance(amount,bool) or not isinstance(amount,(float,int)) or not math.isfinite(amount) or amount<0 or not re.fullmatch('[A-Z]{3}',currency): amount=None; currency=''
    # Release package query is the authoritative evidence link, not an invented notice URL.
    source='https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?'+urllib.parse.urlencode({'ocid':ocid})
    return dict(base,active=True,title=title,description=desc,category=cat,buyer=safe_text((r.get('buyer') or {}).get('name')),country='United Kingdom',deadline=deadline.isoformat(),amount=amount,currency=currency,source=source,source_id='uk-fts')

def merge(rows, changes, now):
    by={r['id']:r for r in rows}
    for r in sorted(changes,key=lambda x:(x['updated'],x['active'])):
        old=by.get(r['id'])
        if not old or r['updated']>old['updated'] or (r['updated']==old['updated'] and not r['active']): by[r['id']]=r
    # Retain inactive tombstones privately in snapshot only as identifiers/timestamps.
    cutoff=now-dt.timedelta(days=60)
    for key,r in list(by.items()):
        if r['active'] and (not stamp(r.get('deadline')) or stamp(r['deadline'])<=now):
            by[key]={k:r[k] for k in ('id','release_id','updated')}; by[key]['active']=False
        if not by[key]['active'] and (stamp(r['updated']) or now)<cutoff: del by[key]
    return sorted(by.values(),key=lambda r:r['updated'],reverse=True)[:4000]

def fts(now, since):
    url='https://www.find-tender.service.gov.uk/api/1.0/ocdsReleasePackages?'+urllib.parse.urlencode({'updatedFrom':since.strftime('%Y-%m-%dT%H:%M:%S'),'updatedTo':now.strftime('%Y-%m-%dT%H:%M:%S'),'limit':100})
    seen=set(); rows=[]
    for _ in range(MAX_PAGES):
        if url in seen: raise ValueError('Pagination loop')
        seen.add(url); p=fetch(url,'www.find-tender.service.gov.uk')
        if not isinstance(p.get('releases'),list): raise ValueError('Missing releases')
        if 'nationalarchives.gov.uk/doc/open-government-licence' not in str(p.get('license','')): raise PermissionError('Licence evidence absent or changed')
        for r in p['releases']:
            x=procurement_release(r,now)
            if x: rows.append(x)
        nxt=(p.get('links') or {}).get('next')
        if not nxt: return rows,True
        url=urllib.parse.urljoin(url,nxt)
    return rows,False

def months(now):
    # Start with a three-month publication lag; fixed 3-month historical window.
    for lag in (5,4,3):
        m=now.year*12+now.month-1-lag
        yield f'{m//12:04d}-{m%12+1:02d}'

def trade_rows(payload, direction, period, code):
    if not isinstance(payload,list) or not payload or not isinstance(payload[0],list): raise ValueError('Unexpected Census data')
    h=payload[0]; field='GEN_VAL_MO' if direction=='imports' else 'ALL_VAL_MO'
    if field not in h or 'CTY_NAME' not in h or 'CTY_CODE' not in h: raise ValueError('Missing Census fields')
    out=[]
    for row in payload[1:]:
        if len(row)!=len(h): continue
        x=dict(zip(h,row)); partner=safe_text(x['CTY_NAME']); partner_code=safe_text(x['CTY_CODE'])
        # Only individual numeric four-digit Census country codes, exclude world/region aggregates.
        if not re.fullmatch(r'[1-9]\d{3}',partner_code) or not partner: continue
        try: value=int(x[field])
        except (ValueError,TypeError): continue
        if value<0: continue
        out.append({'direction':direction,'period':period,'hs':code,'product':HS[code],'partner':partner,'partner_code':partner_code,'value_usd':value,'reporter':'United States','source':'https://www.census.gov/data/developers/data-sets/international-trade.html'})
    return out

def census(now,key):
    result=[]
    for period in months(now):
        for code in HS:
            for direction in ('imports','exports'):
                prefix='I' if direction=='imports' else 'E'; field='GEN_VAL_MO' if direction=='imports' else 'ALL_VAL_MO'
                params={'get':f'CTY_NAME,{field}','time':period,'CTY_CODE':'*','COMM_LVL':'HS4',prefix+'_COMMODITY':code,'key':key}
                url=f'https://api.census.gov/data/timeseries/intltrade/{direction}/hs?'+urllib.parse.urlencode(params)
                result.extend(trade_rows(fetch(url,'api.census.gov'),direction,period,code))
    return result

def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,separators=(',',':')); name=f.name
    os.replace(name,path)

def main():
    now=dt.datetime.now(UTC); state=ROOT/'data/state.json'; old=json.loads(state.read_text()) if state.exists() else {'procurement':[],'trade':[],'checkpoint':None,'sources':{}}
    statuses=old.get('sources',{}); registry=json.loads((ROOT/'engines/registry.json').read_text()); approved={s['id'] for s in registry if s['status']=='approved'}
    def mark(id,status): statuses[id]={'status':status,'checked_at':now.isoformat(),'last_success':now.isoformat() if status=='ok' else statuses.get(id,{}).get('last_success')}
    if 'uk-fts' in approved:
        try:
            since=stamp(old.get('checkpoint')) or now-dt.timedelta(days=2)
            # Bounded window with overlap; no silent skipping after a pagination cap.
            end=min(now,since+dt.timedelta(days=1)); changes,complete=fts(end,since-dt.timedelta(minutes=5))
            if complete:
                old['procurement']=merge(old.get('procurement',[]),changes,now); old['checkpoint']=end.isoformat(); mark('uk-fts','ok')
            else: mark('uk-fts','pagination_cap')
        except PermissionError: mark('uk-fts','licence_blocked'); old['procurement']=[]
        except Exception as e: mark('uk-fts','error_'+type(e).__name__)
    key=os.getenv('CENSUS_API_KEY','').strip()
    if 'us-census' in approved:
        if not key: mark('us-census','missing_key')
        elif not stamp(statuses.get('us-census',{}).get('last_success')) or now-stamp(statuses['us-census']['last_success'])>dt.timedelta(days=7):
            try:
                rows=census(now,key)
                if not rows: raise ValueError('Empty trade snapshot')
                old['trade']=rows; mark('us-census','ok')
            except Exception as e: mark('us-census','error_'+type(e).__name__)
    if 'uk-fts' not in approved: old['procurement']=[]
    if 'us-census' not in approved: old['trade']=[]
    old['procurement']=merge(old.get('procurement',[]),[],now); old['sources']=statuses
    atomic(state,old)
    public={'version':'0.0.1','generated_at':now.isoformat(),'sources':[dict(s,**statuses.get(s['id'],{})) for s in registry], 'procurement':[r for r in old['procurement'] if r['active']], 'trade':old['trade']}
    atomic(ROOT/'data/snapshot.json',public)
    print(json.dumps({'published_procurement':len(public['procurement']),'trade_rows':len(public['trade']),'source_statuses':statuses},indent=2))

if __name__=='__main__': main()

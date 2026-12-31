import datetime as dt, json, re, subprocess, time, fcntl, os, sys
from pathlib import Path
import shopping
vendors={'15119':('m.sovomall.co.kr','sovoshop'),'6013':('m.camelbrown.co.kr','won4866'),'11723':('www.morenne.co.kr','twee0401'),'6372':('m.yuirmui.kr','auroreshop'),'717567':('www.annpiona.co.kr','')}
def expected(k):
 if k.isdigit():return shopping.BASE+'/product/detail.html?product_no='+k
 pid=k.split('-')[-1]
 return 'https://'+vendors[pid][0]+('/shop/shopdetail.html?branduid=' if pid=='717567' else '/product/detail.html?product_no=')+pid
def get(k):
 b=subprocess.check_output(['/usr/bin/curl','-q','-fsS','--max-time','18','--max-filesize','5000000','-A','Mozilla/5.0',expected(k)])
 try:return b.decode()
 except UnicodeDecodeError:return b.decode('cp949')
def positive(v):
 n=int(v)
 if not 0<n<10000000:raise ValueError('price')
 return n
def inspect(d,s):
 k=d['id'];pid=k.split('-')[-1]
 blocks=[json.loads(b) for b in re.findall(r'<script[^>]*ld\+json[^>]*>(.*?)</script>',s,re.S) if 'hasVariant' in b or '"offers"' in b]
 if pid=='717567':
  o=next(b['offers'] for b in blocks if b.get('name')=='후드 하이넥 다운 숏패딩')
  if o['url']!=expected(k) or o['priceCurrency']!='KRW':raise ValueError()
  tag=next(t for t in re.findall('<option [^>]+>',s) if 'opt_title="아이보리"' in t)
  qty=int(re.search('stock_cnt="(\\d+)"',tag)[1])
  price=positive(o['price'])
  if 'price="%s"'%price not in tag or 'opt_price="0"' not in tag:raise ValueError()
  if qty==0 or o['availability'].endswith('/OutOfStock'):return price,'sold'
  if o['availability'].endswith('/InStock'):return price,'in'
  raise ValueError()
 prefix='cafe24_'+('fixu' if k.isdigit() else vendors[pid][1])+'_1_'+pid
 g=next(b for b in blocks if b.get('productGroupID')==prefix)
 opts=[v for v in g['hasVariant'] if v.get('color','').split('(')[0].strip()==d['watchColor']]
 if not opts:raise ValueError('color')
 prices=[];available=[]
 for v in opts:
  o=v['offers']
  if not v['sku'].startswith(prefix+'_') or o['priceCurrency']!='KRW':raise ValueError()
  prices.append(positive(o['price']))
  state=o['availability'].split('/')[-1]
  if state=='InStock':available.append(prices[-1])
  elif state not in ('SoldOut','OutOfStock'):raise ValueError('status')
 if not available:return min(prices),'sold'
 if k.isdigit():
  price=shopping.detail((k,d['name'].split(' (')[0],d['price']),s,[d['watchColor']])['price']
 else:price=min(available)
 return price,'partial' if len(available)<len(opts) else 'in'

SITE='https://wearcast.robust-chime-8562.chatgpt.site'
OUTPUT=Path('public/prices.json')

def catalog():
 raw=subprocess.check_output(['/usr/bin/curl','-q','-fsS','--max-time','25','--max-filesize','4000000',SITE+'/']).decode()
 episodes=json.JSONDecoder().raw_decode(raw.split('const episodes=',1)[1])[0]
 colors=json.JSONDecoder().raw_decode(raw.split('const watchColors=',1)[1])[0] if 'const watchColors=' in raw else json.loads(Path('colors.json').read_text())
 rows={}
 for ep in episodes:
  day=dt.date.fromisoformat(ep['day']).isoformat()
  for d in ep['items']:
   key=day+'/'+d['id']
   if not re.fullmatch(r'(yeouido-)?[0-9]{1,12}',d['id']):raise ValueError('Invalid ID')
   rows[key]=dict(d,watchColor=colors.get(key,d['color']),asof=ep['asof'].replace('. ','-').rstrip('.'))
 if not rows:raise ValueError('Empty catalog')
 return rows

def collect(rows,old,now,fetch=get):
 out={};cache={}
 for key,d in rows.items():
  prev=old.get(key,{})
  try:
   if d['url']!=expected(d['id']):raise ValueError('Unexpected link')
   pair=(d['id'],d['watchColor'])
   if pair not in cache:
    if cache:time.sleep(.65)
    cache[pair]=inspect(d,fetch(d['id']))
   amount,state=cache[pair]
   baseline=prev.get('price',d['price'])
   if prev.get('checked')==now[:10]:baseline-=prev.get('delta',0)
   out[key]=dict(price=positive(amount),state=state,checked=now[:10],delta=amount-baseline)
  except Exception as exc:
   print('::warning::Review',key,type(exc).__name__)
   out[key]=dict(price=prev.get('price',d['price']),state='unknown',checked=prev.get('checked',d['asof']),delta=0)
 return out

# Verified seller prices in the original 2026-12-30 Yeouido product list.
SEED={'yeouido-15119': 34900, 'yeouido-6013': 82000, 'yeouido-717567': 78500, 'yeouido-11723': 43000, 'yeouido-6372': 89000}

def track(rows,old,result):
 # One last valid quote per Korea calendar day. Keep the all-time minimum separately.
 groups={}
 for key,d in rows.items():
  groups.setdefault((d['id'],d['watchColor']),[]).append(key)
 for (pid,color),keys in groups.items():
  quotes={}
  if pid in SEED and any(k.startswith('2026-12-31/') for k in keys):
   quotes['2026-12-30']=SEED[pid]
  for k in keys:
   prev=old.get(k,{})
   if prev.get('seriesColor',color)!=color:continue
   for date,price in prev.get('history',[]):quotes[date]=price
   if prev.get('lowest'):
    date,price=prev['lowest']
    quotes[date]=min(price,quotes.get(date,price))
   if prev.get('state') in ('in','partial'):quotes[prev['checked']]=prev['price']
  for k in keys:
   v=result[k]
   if v['state'] in ('in','partial'):quotes[v['checked']]=v['price']
  if not quotes:continue
  points=sorted(quotes.items())
  low=min(points,key=lambda p:p[1])
  for k in keys:
   prev=old.get(k,{})
   first=min([points[0][0]]+[old[j]['since'] for j in keys if old.get(j,{}).get('seriesColor')==color and 'since' in old[j]])
   result[k].update(seriesColor=color,since=first,lowest=list(low),history=[list(x) for x in points[-90:]])

def track_stock(old,result,now):
 # An unknown response is not a change in availability.
 for key,row in result.items():
  prev=old.get(key,{})
  sold_at=prev.get('soldAt')
  if row['state']=='sold':sold_at=now
  if sold_at:row['soldAt']=sold_at

if __name__=='__main__':
 rows=catalog()
 old=json.loads(OUTPUT.read_text())['items'] if OUTPUT.exists() else {}
 now=shopping.stamp()
 result=collect(rows,old,now)
 track(rows,old,result)
 track_stock(old,result,now)
 failed=sum(v['state']=='unknown' for v in result.values())
 print(now,len(result),'items;',failed,'unknown')
 if failed==len(result):raise SystemExit('All retailers failed. Keeping previous feed.')
 OUTPUT.write_text(json.dumps(dict(version=1,updated=now,items=result),sort_keys=True,separators=(",",":"))+'\n')

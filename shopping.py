"""Read only, first-party Common Unique catalog. No cookies or commerce actions."""
import datetime as dt, hashlib, html, json, os, re, subprocess, fcntl
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib import request, parse
from decimal import Decimal
ROOT=Path(__file__).resolve().parent
BASE='https://common-unique.com'
GUIDE=BASE+'/shopinfo/guide.html'
SHOP='커먼유니크'
MB='https://www.maybe-baby.co.kr'
MALL='메이비베이비'
MG=MB+'/shopinfo/guide.html'
MSHIP='전국 택배 · 5만원 미만 2,500원'

def stamp(): return dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec='seconds')
def check(ok,msg):
 if not ok: raise ValueError(msg)
def one(pattern,s):
 m=re.search(pattern,s)
 check(m,'필수 판매 정보 누락')
 return html.unescape(m[1]).strip()
def price(s):
 p=Decimal(str(s).replace(',',''))
 check(p>=0 and p==int(p),'금액 확인 불가')
 return int(p)
def detail(row,s,colors,second=False):
 site,shop,org=(MB,MALL,"https://maybe-baby.co.kr") if second else (BASE,SHOP,BASE)
 pid,title,listed=row
 g=next((json.loads(a) for a in re.findall(r'<script type="application/ld\+json">(.*?)</script>',s,re.S) if '"@type":"ProductGroup"' in a),None)
 prefix=('cafe24_mbaby_1_' if second else 'cafe24_fixu_1_')+pid
 check(g and g['productGroupID']==prefix and g['@id'].startswith(org+'/product/') and g['@id'].endswith('/'+pid+'/'),'상품 ID 불일치')
 name=html.unescape(g['name'])
 def normalize(t):
  return re.sub(r'^\[(S-2XL)/[가-힣, ]*기장선택\]',r'[\1/기장선택]',t)
 check(normalize(name if second else name.split(' (')[0])==normalize(title) and name==one(r'<meta property="og:title" content="([^"]+)"',s),'상품명 불일치')
 check(re.search(r'class="btnSubmit *(?:size[ML] *)?" onclick="product_submit\(1,',s) and re.search(r'id="actionBuy">(?:BUY NOW|Buy Now|바로구매)',s) and not re.search('회원전용|회원 전용|해외배송전용|해외배송 전용|중고',name),'일반 구매 불가')
 if second:
  base=price(one('id="span_product_price_text">KRW ([0-9,]+)',s))
  sale=price(one('property="product:sale_price:amount" content="([0-9]+)"',s))
  check(sale==base,'할인 적용 조건 확인 필요')
 else:
  base=price(one('id="span_product_price_text">([0-9,]+) won',s))
  sale=price(one('id="productSalePrice">([0-9]+)<',s))
 check(0<sale<=base,'일반 판매가 불명')
 stock=json.loads(json.loads('"'+one("var option_stock_data = '([^']+)'",s)+'"'))
 available=[]; seen=set()
 for v in g['hasVariant']:
  color=v.get('color','')
  seen.add(color)
  if color not in colors: continue
  o=v['offers']; code=v['sku'].split('_')[-1]; opt=stock.get(code,{})
  if o.get('availability')!='https://schema.org/InStock' or opt.get('is_selling')!='T' or opt.get('is_display')!='T':continue
  if opt.get('is_auto_soldout')!='F' or opt.get('is_reserve_stat')!='N' or (opt.get('use_stock') and ('stock_number' in opt or not second) and int(opt['stock_number'])<1):continue
  check(v['brand']['name']==shop and o['seller']['@id']==org+'/#organization' and v['sku']==prefix+'_'+code and o['url'] in [host+parse.urlsplit(g['@id']).path+'?item_code='+code for host in (site,org)],'브랜드·옵션 링크 불일치')
  vals=opt['option_value_orginal']
  if not re.fullmatch('[A-Z0-9]+',code) or color not in vals or (v.get('size') and str(v['size']) not in vals) or not all(vals):continue
  extra=price(opt['stock_price'])
  check(o['priceCurrency']=='KRW' and price(o['price']) in (base+extra,sale+extra) and price(opt['option_price'])==base+extra,'옵션 가격 불일치')
  available.append((colors.index(color),extra,vals,code))
 check(available,'해당 색상 품절·옵션 불일치' if seen.intersection(colors) else '유사 색상 없음')
 rank,extra,vals,code=min(available,key=lambda x:(x[0],x[1],"STANDARD VER." not in x[2],"M" not in x[2],x[3]))
 return dict(id=pid,name=name,brand=shop,seller=shop,option=' / '.join(vals),sku=code,color=colors[rank],rank=rank,
  price=sale+extra,basePrice=base,extra=extra,listed=listed,currency='KRW',shipping=MSHIP if second else shipping_note,
  url=site+'/product/detail.html?product_no='+pid,stock='InStock',checked=stamp(),verified=True,affiliate=False)
shipping_note='전국 택배 · 1만원 미만 2,500원 조건과 선불 2,500원 안내 병기. 결제 전 확인'

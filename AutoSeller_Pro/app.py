import os, re, json, csv, sqlite3, threading, queue, time, urllib.parse, urllib.request
from pathlib import Path
from datetime import datetime
from updater import CURRENT_VERSION, GITHUB_OWNER, GITHUB_REPO, check_update, stage_update
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = Path.home() / 'AutoSellerData'
IMG_DIR = DATA_DIR / 'images'
DATA_DIR.mkdir(exist_ok=True); IMG_DIR.mkdir(exist_ok=True)
DB = DATA_DIR / 'autoseller.db'

try:
    import requests
    from bs4 import BeautifulSoup
except Exception:
    requests = None; BeautifulSoup = None

try:
    from playwright.sync_api import sync_playwright
except Exception:
    sync_playwright = None

SCHEMA='''CREATE TABLE IF NOT EXISTS products(
 id INTEGER PRIMARY KEY AUTOINCREMENT, source_url TEXT UNIQUE, name TEXT, brand TEXT,
 source_price REAL DEFAULT 0, shipping_cost REAL DEFAULT 0, extra_cost REAL DEFAULT 0,
 sale_price REAL DEFAULT 0, margin_rate REAL DEFAULT 20, image_url TEXT, image_path TEXT,
 category TEXT, memo TEXT, status TEXT DEFAULT '수집', created_at TEXT, updated_at TEXT);
 CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);'''

def db():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.executescript(SCHEMA); return c

def money(v):
 try:return float(str(v).replace(',','').replace('원','').strip() or 0)
 except:return 0.0

def calc_sale(cost, margin, fee=0):
 # target margin is net margin after platform fee percentage
 rate=max(0,min(95,float(margin)))/100; fee=max(0,min(90,float(fee)))/100
 denom=1-rate-fee
 return round(cost/denom) if denom>0 else 0

class App(tk.Tk):
 def __init__(self):
  super().__init__(); self.title('AutoSeller Pro | 상품 수집 · 관리'); self.geometry('1420x850'); self.minsize(1120,700)
  self.q=queue.Queue(); self.rows=[]; self.pending_update=False; self._style(); self._build(); self.refresh(); self.after(150,self._poll); self.after(2500,self._scheduled_update_check)
 def _style(self):
  s=ttk.Style(self); s.theme_use('clam'); s.configure('TFrame',background='#f4f6fa'); s.configure('TLabel',background='#f4f6fa',foreground='#202938',font=('Malgun Gothic',10)); s.configure('Title.TLabel',font=('Malgun Gothic',19,'bold'),foreground='#172554'); s.configure('Sub.TLabel',font=('Malgun Gothic',10),foreground='#64748b'); s.configure('TButton',font=('Malgun Gothic',10),padding=7); s.configure('Accent.TButton',background='#2563eb',foreground='white'); s.map('Accent.TButton',background=[('active','#1d4ed8')]); s.configure('Treeview',font=('Malgun Gothic',9),rowheight=30); s.configure('Treeview.Heading',font=('Malgun Gothic',9,'bold'))
 def _build(self):
  root=ttk.Frame(self,padding=16); root.pack(fill='both',expand=True)
  head=ttk.Frame(root); head.pack(fill='x'); ttk.Label(head,text='AutoSeller Pro',style='Title.TLabel').pack(side='left'); ttk.Label(head,text='상품 소싱부터 판매가격 계산까지',style='Sub.TLabel').pack(side='left',padx=16)
  self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,pady=(14,0))
  self.collect=ttk.Frame(self.tabs,padding=14); self.manage=ttk.Frame(self.tabs,padding=14); self.price=ttk.Frame(self.tabs,padding=14); self.settings=ttk.Frame(self.tabs,padding=14)
  self.tabs.add(self.collect,text='  상품 수집  '); self.tabs.add(self.manage,text='  상품 관리  '); self.tabs.add(self.price,text='  가격 계산  '); self.tabs.add(self.settings,text='  설정 / 안내  ')
  self._collect_ui(); self._manage_ui(); self._price_ui(); self._settings_ui()
  self.status=tk.StringVar(value='준비됨'); ttk.Label(root,textvariable=self.status,style='Sub.TLabel').pack(anchor='w',pady=(8,0))
 def _collect_ui(self):
  f=self.collect; ttk.Label(f,text='상품 수집',style='Title.TLabel').pack(anchor='w'); ttk.Label(f,text='카테고리/검색 결과 URL 또는 상품 상세 URL을 입력하세요. 여러 URL은 줄바꿈으로 구분합니다.',style='Sub.TLabel').pack(anchor='w',pady=(2,12))
  ttk.Label(f,text='수집할 URL').pack(anchor='w'); self.urlbox=tk.Text(f,height=5,font=('Consolas',10),wrap='word'); self.urlbox.pack(fill='x',pady=6); self.urlbox.insert('1.0','https://')
  bar=ttk.Frame(f); bar.pack(fill='x',pady=5); ttk.Button(bar,text='URL 수집 시작',style='Accent.TButton',command=self.start_collect).pack(side='left'); ttk.Button(bar,text='텍스트 파일에서 URL 불러오기',command=self.load_urls).pack(side='left',padx=8); ttk.Button(bar,text='상품 CSV 가져오기',command=self.import_csv).pack(side='left'); ttk.Button(bar,text='CSV 양식 저장',command=self.export_template).pack(side='left',padx=8); ttk.Button(bar,text='입력 지우기',command=lambda:self.urlbox.delete('1.0','end')).pack(side='left')
  opts=ttk.Frame(f); opts.pack(fill='x',pady=5); ttk.Label(opts,text='최대 상품 수').pack(side='left'); self.maxn=tk.IntVar(value=80); ttk.Spinbox(opts,from_=1,to=500,width=7,textvariable=self.maxn).pack(side='left',padx=6); ttk.Label(opts,text='Chrome 기반 브라우저로 페이지를 열어 상품 링크를 찾습니다. 보안 확인은 직접 완료해야 하며 차단된 사이트는 수집되지 않을 수 있습니다.',style='Sub.TLabel').pack(side='left',padx=12)
  cols=('name','brand','price','url'); self.preview=ttk.Treeview(f,columns=cols,show='headings',height=12,selectmode='extended')
  for c,t,w in [('name','상품명',430),('brand','브랜드',150),('price','판매가',110),('url','상품 URL',560)]: self.preview.heading(c,text=t); self.preview.column(c,width=w,anchor='w')
  self.preview.pack(fill='both',expand=True,pady=(12,6)); foot=ttk.Frame(f); foot.pack(fill='x'); ttk.Button(foot,text='선택 상품 저장',style='Accent.TButton',command=self.save_preview).pack(side='left'); ttk.Button(foot,text='전체 선택',command=lambda:self.preview.selection_set(self.preview.get_children())).pack(side='left',padx=7); ttk.Button(foot,text='선택 해제',command=lambda:self.preview.selection_remove(self.preview.selection())).pack(side='left')
 def _manage_ui(self):
  f=self.manage; top=ttk.Frame(f); top.pack(fill='x'); ttk.Label(top,text='저장된 상품',style='Title.TLabel').pack(side='left'); self.search=tk.StringVar(); ttk.Entry(top,textvariable=self.search,width=28).pack(side='right',padx=5); ttk.Button(top,text='검색',command=self.refresh).pack(side='right');
  bar=ttk.Frame(f); bar.pack(fill='x',pady=10); ttk.Button(bar,text='새로고침',command=self.refresh).pack(side='left'); ttk.Button(bar,text='선택 삭제',command=self.delete_selected).pack(side='left',padx=6); ttk.Button(bar,text='CSV 내보내기',command=self.export_csv).pack(side='left'); ttk.Button(bar,text='CSV 가져오기',command=self.import_csv).pack(side='left',padx=6); ttk.Button(bar,text='선택 이미지 다운로드',command=self.download_images).pack(side='left')
  cols=('id','name','brand','source_price','sale_price','margin_rate','status','source_url'); self.table=ttk.Treeview(f,columns=cols,show='headings',selectmode='extended')
  heads={'id':'ID','name':'상품명','brand':'브랜드','source_price':'매입가','sale_price':'판매가','margin_rate':'목표 마진(%)','status':'상태','source_url':'원본 URL'}; widths={'id':45,'name':300,'brand':110,'source_price':90,'sale_price':90,'margin_rate':100,'status':80,'source_url':450}
  for c in cols:self.table.heading(c,text=heads[c]); self.table.column(c,width=widths[c],anchor='w')
  self.table.pack(fill='both',expand=True); self.table.bind('<Double-1>',self.edit_product)
  ttk.Label(f,text='상품 행을 더블클릭하면 매입가·판매가·마진·메모를 수정할 수 있습니다.',style='Sub.TLabel').pack(anchor='w',pady=7)
 def _price_ui(self):
  f=self.price; ttk.Label(f,text='판매가격 / 마진 계산기',style='Title.TLabel').pack(anchor='w'); ttk.Label(f,text='매입가와 배송비, 기타 비용 및 판매 수수료를 입력하면 목표 순마진에 맞는 판매가를 계산합니다.',style='Sub.TLabel').pack(anchor='w',pady=(2,18))
  box=ttk.LabelFrame(f,text='계산 조건',padding=16); box.pack(anchor='nw',fill='x')
  self.vars={k:tk.StringVar(value=v) for k,v in {'cost':'10000','ship':'3000','extra':'0','fee':'6','margin':'20'}.items()}
  labels=[('cost','상품 매입가(원)'),('ship','공급처 배송비(원)'),('extra','기타 비용(원)'),('fee','판매 플랫폼 수수료(%)'),('margin','목표 순마진(%)')]
  for i,(k,label) in enumerate(labels):
   r=i//3; c=(i%3)*2; ttk.Label(box,text=label).grid(row=r,column=c,sticky='w',padx=8,pady=9); ttk.Entry(box,textvariable=self.vars[k],width=16).grid(row=r,column=c+1,sticky='w',padx=8,pady=9)
  ttk.Button(box,text='판매가 계산',style='Accent.TButton',command=self.calculate).grid(row=1,column=6,padx=15)
  self.calc_result=tk.StringVar(value='판매가를 계산해 보세요.'); ttk.Label(f,textvariable=self.calc_result,font=('Malgun Gothic',16,'bold'),foreground='#1d4ed8').pack(anchor='w',pady=24)
  ttk.Label(f,text='계산식: (매입가 + 배송비 + 기타 비용) ÷ (1 - 목표 마진율 - 플랫폼 수수료율). 실제 결제 수수료·광고비·반품비 등은 별도 확인이 필요합니다.',style='Sub.TLabel',wraplength=1100).pack(anchor='w')
 def _settings_ui(self):
  f=self.settings; ttk.Label(f,text='설정 및 사용 안내',style='Title.TLabel').pack(anchor='w'); notes=[
  '데이터 저장 위치: 사용자 폴더의 AutoSellerData\\autoseller.db',
  '웹사이트가 Access Denied / CAPTCHA / 403 등으로 접속을 거부하면 자동 우회하지 않습니다. 해당 사이트는 공식 API·제휴 피드 또는 상품 CSV로 가져오세요.',
  '상품 CSV 양식은 상품 수집 탭의 CSV 양식 저장 버튼으로 만들 수 있습니다. 상품 관리 탭에서도 CSV 가져오기/내보내기가 가능합니다.',
  '목록 페이지의 상품 링크를 찾아 상세 페이지를 순차 확인합니다. 사이트마다 구조가 달라 모든 상품을 보장하지 않습니다.',
  '이미지 다운로드는 상품 페이지에서 확인된 대표 이미지 URL을 저장합니다. 이미지의 사용 권리와 판매처 정책을 확인하세요.',
  '현재 버전은 상품 소싱·관리·가격 계산 도구입니다. 스마트스토어/쿠팡 등록, 주문 자동 결제, 송장/배송 동기화는 아직 연결되어 있지 않습니다.',
  '사이트 이용약관, robots 정책, 저작권, 상표권, 재판매 및 플랫폼 자동화 정책을 준수하세요.'
  ]
  for n in notes: ttk.Label(f,text='• '+n,wraplength=1120).pack(anchor='w',pady=10)
  ttk.Label(f,text=f'프로그램 버전: {CURRENT_VERSION}',style='Sub.TLabel').pack(anchor='w',pady=(12,4))
  ttk.Label(f,text=f'업데이트 서버: GitHub Releases ({GITHUB_OWNER}/{GITHUB_REPO})').pack(anchor='w',pady=(8,2))
  ttk.Label(f,text='프로그램 시작 시 및 6시간마다 최신 정식 릴리스를 자동 확인합니다. 새 버전이 있으면 ZIP을 내려받아 SHA-256 검증 후 적용합니다.',style='Sub.TLabel',wraplength=1120).pack(anchor='w',pady=4)
  updater_bar=ttk.Frame(f); updater_bar.pack(anchor='w',pady=8)
  ttk.Button(updater_bar,text='지금 업데이트 확인',command=lambda:self.check_for_updates(manual=True)).pack(side='left')
  ttk.Button(f,text='데이터 폴더 열기',command=lambda:os.startfile(DATA_DIR)).pack(anchor='w',pady=10)
  ttk.Label(f,text='상품 가격·재고 자동 갱신과 프로그램 자체 업데이트는 별도 기능입니다.',style='Sub.TLabel').pack(anchor='w',pady=4)
 def _scheduled_update_check(self):
  self.check_for_updates(manual=False)
  self.after(6*60*60*1000,self._scheduled_update_check)
 def check_for_updates(self,manual=False):
  def worker():
   try:
    info=check_update()
    if info is None:
     self.q.put(('update_result',('latest','현재 최신 버전입니다.'))); return
    msg=stage_update(info)
    self.q.put(('update_result',('ready',msg)))
   except Exception as e:self.q.put(('update_result',('error',str(e))))
  if manual:self.status.set('GitHub에서 업데이트 확인 중...')
  threading.Thread(target=worker,daemon=True).start()

 def load_urls(self):
  p=filedialog.askopenfilename(filetypes=[('Text files','*.txt'),('All files','*.*')]);
  if p:self.urlbox.delete('1.0','end'); self.urlbox.insert('1.0',Path(p).read_text(encoding='utf-8-sig'))
 def start_collect(self):
  urls=[x.strip() for x in self.urlbox.get('1.0','end').splitlines() if x.strip().startswith(('http://','https://'))]
  if not urls:messagebox.showwarning('URL 필요','http:// 또는 https:// 로 시작하는 URL을 입력하세요.'); return
  self.preview.delete(*self.preview.get_children()); self.status.set('수집 중...'); threading.Thread(target=self._worker_collect,args=(urls,max(1,self.maxn.get())),daemon=True).start()
 def _fetch(self,url):
  if requests:
   r=requests.get(url,headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36'},timeout=20); r.raise_for_status(); html=r.text
  else:
   req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}); html=urllib.request.urlopen(req,timeout=20).read().decode('utf-8','ignore')
  return html
 def _parse(self,url,html):
  soup=BeautifulSoup(html,'html.parser') if BeautifulSoup else None
  if not soup:return None
  def meta(*names):
   for n in names:
    x=soup.find('meta',attrs={'property':n}) or soup.find('meta',attrs={'name':n})
    if x and x.get('content'):return x['content'].strip()
   return ''
  data={'source_url':url,'name':meta('og:title') or (soup.title.string.strip() if soup.title and soup.title.string else ''),'brand':'','source_price':0,'image_url':meta('og:image'),'category':'','status':'수집'}
  def walk(x):
   if isinstance(x,dict):
    typ=x.get('@type',[]); typ=[typ] if isinstance(typ,str) else typ
    if 'Product' in typ:
     data['name']=x.get('name') or data['name']; data['brand']=(x.get('brand') or {}).get('name','') if isinstance(x.get('brand'),dict) else str(x.get('brand') or '')
     data['image_url']=(x.get('image') or data['image_url']); data['image_url']=data['image_url'][0] if isinstance(data['image_url'],list) else data['image_url']
     offers=x.get('offers') or {}; offers=offers[0] if isinstance(offers,list) and offers else offers
     if isinstance(offers,dict):data['source_price']=money(offers.get('price') or offers.get('lowPrice') or 0)
    for v in x.values():walk(v)
   elif isinstance(x,list):
    for v in x:walk(v)
  for tag in soup.find_all('script',type='application/ld+json'):
   try:walk(json.loads(tag.string or tag.get_text()))
   except:pass
  if not data['source_price']:
   p=meta('product:price:amount','og:price:amount'); data['source_price']=money(p)
  if not data['name']:data['name']=url
  if data['image_url']:data['image_url']=urllib.parse.urljoin(url,data['image_url'])
  return data
 def _worker_collect(self,urls,limit):
  if not sync_playwright:
   self.q.put(('done','브라우저 모듈이 없습니다. run.bat을 다시 실행해 설치하세요.')); return
  found={}; errors=0; visited=set()
  profile=DATA_DIR / 'browser_profile'
  profile.mkdir(exist_ok=True)
  try:
   with sync_playwright() as p:
    # Persistent, visible browser: user can complete normal site checks themselves.
    context=p.chromium.launch_persistent_context(user_data_dir=str(profile),headless=False, viewport={'width':1400,'height':900})
    page=context.pages[0] if context.pages else context.new_page()
    for start_url in urls:
     if len(found)>=limit: break
     self.q.put(('log','브라우저에서 페이지 여는 중: '+start_url))
     try:
      page.goto(start_url,wait_until='domcontentloaded',timeout=60000)
      try: page.wait_for_load_state('networkidle',timeout=8000)
      except: pass
      # Detect explicit access denial immediately; do not retry or evade site controls.
      try: initial_body=(page.locator('body').inner_text(timeout=3000) or '').lower()
      except: initial_body=''
      denied=any(k in initial_body for k in ['access denied','접근이 거부','접근이 차단','403 forbidden','request blocked','you don\'t have permission'])
      if denied:
       self.q.put(('log','사이트가 Access Denied로 접속을 거부했습니다. 자동 우회하지 않고 이 주소를 건너뜁니다.'))
       continue
      # Keep the browser open while a human resolves a visible verification page.
      for _ in range(120):
       try: body=(page.locator('body').inner_text(timeout=2500) or '').lower()
       except: body=''
       challenge=any(k in body for k in ['로봇이 아닙니다','로봇인지 확인','보안 확인','captcha','verify you are human','checking your browser','unusual traffic'])
       if not challenge: break
       self.q.put(('log','보안 확인이 표시되어 있습니다. 열린 Chrome에서 직접 완료하세요. 브라우저는 닫지 않습니다.'))
       time.sleep(5)
      else:
       self.q.put(('log','보안 확인이 계속되어 이 주소는 건너뜁니다. Chrome은 열어 둡니다.'))
       continue
      page.wait_for_timeout(2500)
      # Collect candidate links from rendered DOM, product microdata and common URL patterns.
      links=page.evaluate("""() => {
       const out=[]; const seen=new Set();
       const add=(u)=>{try{const x=new URL(u,location.href); if(!/^https?:$/.test(x.protocol)||x.origin!==location.origin)return; x.hash=''; const s=x.href; if(!seen.has(s)){seen.add(s);out.push(s)}}catch(e){}};
       for(const a of document.querySelectorAll('a[href]')){
        const h=a.getAttribute('href')||''; const txt=(a.innerText||'')+' '+(a.getAttribute('aria-label')||'')+' '+h;
        if(/goodsNo=|itemNo=|productNo=|productId=|\/products?\/|\/goods\/|\/item\/|\/p\//i.test(txt)) add(h);
       }
       for(const el of document.querySelectorAll('[itemtype*=Product]')){const u=el.querySelector('a[href]'); if(u)add(u.href)}
       return out;
      }""")
      # A direct product URL is also a candidate.
      if re.search(r'goodsNo=|itemNo=|productNo=|productId=|/products?/|/goods/|/item/|/p/',start_url,re.I): links.insert(0,start_url)
      links=list(dict.fromkeys(links))[:max(limit*3,limit)]
      self.q.put(('log',f'화면에서 상품 후보 링크 {len(links)}개 발견'))
      # Parse current list page as a possible single product, then each candidate.
      candidates=[start_url]+[u for u in links if u!=start_url]
      for u in candidates:
       if len(found)>=limit: break
       if u in visited: continue
       visited.add(u)
       try:
        if page.url!=u: page.goto(u,wait_until='domcontentloaded',timeout=45000)
        try: page.wait_for_load_state('networkidle',timeout=5000)
        except: pass
        d=page.evaluate("""() => {
         const meta=q=>document.querySelector(q)?.content||'';
         const txt=q=>document.querySelector(q)?.innerText?.trim()||'';
         let name=meta('meta[property="og:title"]')||meta('meta[name="twitter:title"]')||txt('h1');
         let image=meta('meta[property="og:image"]')||meta('meta[name="twitter:image"]');
         let price=meta('meta[property="product:price:amount"]')||meta('meta[property="og:price:amount"]')||meta('meta[itemprop="price"]');
         let brand=txt('[itemprop="brand"]')||meta('meta[name="brand"]');
         const walk=x=>{if(!x)return; if(Array.isArray(x)){x.forEach(walk);return} if(typeof x==='object'){const typ=x['@type']; if(typ==='Product'||(Array.isArray(typ)&&typ.includes('Product'))){name=x.name||name; brand=(typeof x.brand==='object'?x.brand.name:x.brand)||brand; image=(Array.isArray(x.image)?x.image[0]:x.image)||image; let o=Array.isArray(x.offers)?x.offers[0]:x.offers; price=(o&&(o.price||o.lowPrice))||price;} Object.values(x).forEach(walk)}};
         for(const s of document.querySelectorAll('script[type="application/ld+json"]')){try{walk(JSON.parse(s.textContent))}catch(e){}}
         if(!price){const m=(document.body.innerText||'').match(/(?:판매가|할인가|가격)?\s*([0-9][0-9,]{2,})\s*원/);if(m)price=m[1].replace(/,/g,'')}
         return {name,brand,image,price};
        }""")
        name=(d.get('name') or '').strip()
        # Reject category/search pages and generic site titles.
        if not name or name.lower() in ['쿠팡','네이버쇼핑','올리브영','olive young','상품 검색','검색 결과'] or len(name)<2: continue
        image=urllib.parse.urljoin(page.url,d.get('image') or '')
        item={'source_url':page.url,'name':name,'brand':str(d.get('brand') or ''),'source_price':money(d.get('price')),'image_url':image,'category':'','status':'수집'}
        found[item['source_url']]=item; self.q.put(('item',item)); self.q.put(('log',f'상품 확인: {name[:55]}'))
       except Exception as e:
        errors+=1; self.q.put(('log','상세 페이지 읽기 실패: '+str(e)[:100]))
     except Exception as e:
      errors+=1; self.q.put(('log',f'페이지 열기 실패: {start_url} ({str(e)[:120]})'))
    context.close()
  except Exception as e:
   self.q.put(('done','브라우저 실행 오류: '+type(e).__name__+' '+str(e)[:180])); return
  if found: msg=f'수집 완료: {len(found)}개 상품 / 실패 {errors}건. 결과를 확인하고 선택 저장하세요.'
  else: msg=f'상품 0개. 페이지 구조, 로그인, 보안 차단 또는 상품 링크 미노출 가능성 (실패 {errors}건).'
  self.q.put(('done',msg))
 def _poll(self):
  try:
   while True:
    typ,data=self.q.get_nowait()
    if typ=='item':self.preview.insert('', 'end',values=(data['name'],data['brand'],f"{data['source_price']:,.0f}",data['source_url']),tags=(json.dumps(data,ensure_ascii=False),))
    elif typ=='log':self.status.set(data)
    elif typ=='done':self.status.set(data)
    elif typ=='update_result':
     kind,msg=data; self.status.set(msg)
     if kind=='ready': messagebox.showinfo('업데이트 준비 완료',msg+' 지금 프로그램을 종료하면 자동 적용됩니다.')
     elif kind=='error': messagebox.showerror('업데이트 확인 실패',msg)
  except queue.Empty:pass
  self.after(150,self._poll)
 def save_preview(self):
  sel=self.preview.selection()
  if not sel:messagebox.showinfo('선택 필요','저장할 상품을 선택하세요.');return
  c=db(); added=0
  for iid in sel:
   vals=self.preview.item(iid,'values'); url=vals[3]; raw=self.preview.item(iid,'tags');
   try:d=json.loads(raw[0])
   except:d={'source_url':url,'name':vals[0],'brand':vals[1],'source_price':money(vals[2])}
   try:c.execute('INSERT OR IGNORE INTO products(source_url,name,brand,source_price,image_url,category,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(d['source_url'],d.get('name',''),d.get('brand',''),d.get('source_price',0),d.get('image_url',''),d.get('category',''),'수집',datetime.now().isoformat(timespec='seconds'),datetime.now().isoformat(timespec='seconds'))); added+=c.execute('SELECT changes()').fetchone()[0]
   except:pass
  c.commit();c.close();self.refresh();self.status.set(f'{added}개 상품 저장 완료')
 def refresh(self):
  if not hasattr(self,'table'):return
  self.table.delete(*self.table.get_children()); c=db(); q='%'+self.search.get().strip()+'%'; rows=c.execute('SELECT * FROM products WHERE name LIKE ? OR brand LIKE ? ORDER BY id DESC',(q,q)).fetchall();c.close()
  for r in rows:self.table.insert('','end',iid=str(r['id']),values=(r['id'],r['name'],r['brand'],f"{r['source_price']:,.0f}",f"{r['sale_price']:,.0f}",r['margin_rate'],r['status'],r['source_url']))
 def delete_selected(self):
  ids=self.table.selection()
  if not ids:return
  if not messagebox.askyesno('삭제 확인',f'{len(ids)}개 상품을 삭제할까요?'):return
  c=db();c.executemany('DELETE FROM products WHERE id=?',[(int(i),) for i in ids]);c.commit();c.close();self.refresh()
 def edit_product(self,event=None):
  iid=self.table.focus()
  if not iid:return
  c=db();r=c.execute('SELECT * FROM products WHERE id=?',(int(iid),)).fetchone();c.close()
  w=tk.Toplevel(self);w.title('상품 정보 수정');w.geometry('520x520');w.transient(self);w.grab_set(); fields={}
  for key,label in [('name','상품명'),('brand','브랜드'),('source_price','매입가'),('shipping_cost','배송비'),('extra_cost','기타 비용'),('sale_price','판매가'),('margin_rate','목표 마진(%)'),('image_url','이미지 URL'),('memo','메모'),('status','상태')]:
   ttk.Label(w,text=label).pack(anchor='w',padx=18,pady=(8,0));v=tk.StringVar(value=str(r[key] or ''));fields[key]=v;ttk.Entry(w,textvariable=v,width=68).pack(padx=18,fill='x')
  def save():
   vals={k:v.get() for k,v in fields.items()};
   for k in ['source_price','shipping_cost','extra_cost','sale_price','margin_rate']:vals[k]=money(vals[k])
   c=db();c.execute('UPDATE products SET name=?,brand=?,source_price=?,shipping_cost=?,extra_cost=?,sale_price=?,margin_rate=?,image_url=?,memo=?,status=?,updated_at=? WHERE id=?',(vals['name'],vals['brand'],vals['source_price'],vals['shipping_cost'],vals['extra_cost'],vals['sale_price'],vals['margin_rate'],vals['image_url'],vals['memo'],vals['status'],datetime.now().isoformat(timespec='seconds'),int(iid)));c.commit();c.close();w.destroy();self.refresh()
  ttk.Button(w,text='저장',style='Accent.TButton',command=save).pack(pady=14)
 def calculate(self):
  v={k:money(x.get()) for k,x in self.vars.items()}; cost=v['cost']+v['ship']+v['extra']; sale=calc_sale(cost,v['margin'],v['fee']); profit=sale-cost-sale*v['fee']/100; actual=profit/sale*100 if sale else 0
  self.calc_result.set(f"권장 판매가  {sale:,.0f}원     예상 순이익  {profit:,.0f}원     순마진  {actual:.1f}%")
 def export_csv(self):
  p=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')]);
  if not p:return
  c=db();rows=c.execute('SELECT * FROM products ORDER BY id').fetchall();c.close()
  with open(p,'w',newline='',encoding='utf-8-sig') as f:
   wr=csv.writer(f);wr.writerow(rows[0].keys() if rows else ['id','source_url','name']);[wr.writerow(tuple(r)) for r in rows]
  self.status.set(f'CSV 저장: {p}')
 def export_template(self):
  p=filedialog.asksaveasfilename(defaultextension='.csv',initialfile='AutoSeller_상품등록양식.csv',filetypes=[('CSV','*.csv')])
  if not p:return
  headers=['source_url','name','brand','source_price','shipping_cost','extra_cost','sale_price','margin_rate','image_url','category','memo','status']
  example=['https://example.com/product/123','상품명 예시','브랜드명','12000','3000','0','19900','20','https://example.com/image.jpg','뷰티','상품 메모','가져옴']
  with open(p,'w',newline='',encoding='utf-8-sig') as f:
   w=csv.writer(f);w.writerow(headers);w.writerow(example)
  self.status.set('상품 CSV 양식 저장 완료: '+p)
 def import_csv(self):
  p=filedialog.askopenfilename(filetypes=[('CSV','*.csv')])
  if not p:return
  c=db();n=0; skipped=0
  try:
   with open(p,encoding='utf-8-sig',newline='') as f:
    reader=csv.DictReader(f)
    for raw in reader:
     r={str(k or '').strip().lower():str(v or '').strip() for k,v in raw.items()}
     url=r.get('source_url') or r.get('product_url') or r.get('url') or ''
     name=r.get('name') or r.get('product_name') or r.get('상품명') or ''
     if not url or not name:
      skipped+=1;continue
     vals=(url,name,r.get('brand',''),money(r.get('source_price') or r.get('price')),money(r.get('shipping_cost')),money(r.get('extra_cost')),money(r.get('sale_price')),money(r.get('margin_rate') or 20),r.get('image_url') or r.get('image',''),r.get('category',''),r.get('memo',''),r.get('status') or '가져옴',datetime.now().isoformat(timespec='seconds'),datetime.now().isoformat(timespec='seconds'))
     c.execute('''INSERT INTO products(source_url,name,brand,source_price,shipping_cost,extra_cost,sale_price,margin_rate,image_url,category,memo,status,created_at,updated_at)
       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(source_url) DO UPDATE SET name=excluded.name,brand=excluded.brand,source_price=excluded.source_price,shipping_cost=excluded.shipping_cost,extra_cost=excluded.extra_cost,sale_price=excluded.sale_price,margin_rate=excluded.margin_rate,image_url=excluded.image_url,category=excluded.category,memo=excluded.memo,status=excluded.status,updated_at=excluded.updated_at''',vals)
     n+=1
   c.commit()
  except Exception as e:
   c.rollback();messagebox.showerror('CSV 가져오기 실패',str(e));return
  finally:c.close()
  self.refresh();self.status.set(f'CSV 가져오기 완료: {n}개 등록/갱신, {skipped}개 건너뜀')
 def download_images(self):
  ids=self.table.selection()
  if not ids:messagebox.showinfo('선택 필요','이미지를 다운로드할 상품을 선택하세요.');return
  threading.Thread(target=self._image_worker,args=(ids,),daemon=True).start()
 def _image_worker(self,ids):
  c=db();n=0
  for iid in ids:
   r=c.execute('SELECT image_url,name FROM products WHERE id=?',(int(iid),)).fetchone()
   if not r or not r['image_url']:continue
   try:
    ext=os.path.splitext(urllib.parse.urlparse(r['image_url']).path)[1][:5] or '.jpg'; path=IMG_DIR/f'{iid}{ext}'
    if requests:
     z=requests.get(r['image_url'],headers={'User-Agent':'Mozilla/5.0'},timeout=25);z.raise_for_status();path.write_bytes(z.content)
    else:urllib.request.urlretrieve(r['image_url'],path)
    c.execute('UPDATE products SET image_path=? WHERE id=?',(str(path),int(iid)));n+=1
   except Exception as e:self.q.put(('log',f'이미지 다운로드 실패 ID {iid}: {e}'))
  c.commit();c.close();self.q.put(('done',f'이미지 {n}개 다운로드 완료'))

if __name__=='__main__':
 if not requests or not BeautifulSoup or not sync_playwright:
  import tkinter.messagebox as mb
  mb.showerror('설치 필요','필수 모듈이 없습니다. run.bat을 실행해 필요한 구성요소를 설치하세요.')
 else:
  App().mainloop()

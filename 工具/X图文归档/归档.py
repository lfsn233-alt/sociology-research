import csv,sys,json,re,pathlib,time,hashlib,urllib.parse,datetime,email.utils,collections
from pathlib import Path
home=Path(__file__).resolve().parent
def pics(x):
 return re.findall(r'https://pbs\.twimg\.com/media/[\w.-]+(?:\?[^,\s]+)?',x.get('media_urls') or '')
def key(u):return urllib.parse.urlparse(u).path.split('/')[-1].split('.')[0]

from pathlib import Path
import sys,os,hashlib,json,asyncio,cv2,numpy as np,time
base=Path('高精度').resolve()
sys.path.insert(0,str(base/'win'))
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.globalization import Language
from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat
from winrt.windows.security.cryptography import CryptographicBuffer
engine=OcrEngine.try_create_from_language(Language('zh-Hans-CN'))
cv2.setNumThreads(1)
async def win(pic,engine=engine):
 im=cv2.imdecode(np.frombuffer(pic,np.uint8),0)
 h,w=im.shape
 scale=min(1.5,1450/w,4000/max(h,w))
 im=cv2.resize(im,None,fx=scale,fy=scale,interpolation=cv2.INTER_CUBIC)
 if im.mean()<105:im=255-im
 H,W=im.shape
 buf=CryptographicBuffer.create_from_byte_array(im.tobytes())
 bitmap=SoftwareBitmap.create_copy_from_buffer(buf,BitmapPixelFormat.GRAY8,W,H)
 res=await engine.recognize_async(bitmap)
 lines=[]
 for l in res.lines:
  boxes=[m.bounding_rect for m in l.words]
  lines.append([l.text,round(min(b.x for b in boxes)/scale),round(min(b.y for b in boxes)/scale),round(max(b.x+b.width for b in boxes)/scale),round(max(b.y+b.height for b in boxes)/scale)])
 bitmap.close()
 return lines

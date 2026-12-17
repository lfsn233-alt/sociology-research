from pathlib import Path
import hashlib,urllib.request
root=Path(__file__).resolve().parent/'高精度'
root.mkdir(exist_ok=True)
base='https://huggingface.co/monkt/paddleocr-onnx/resolve/7b02d0a30a07ba2b92ad1ff5a8941ae2c633de65/'
for item,expected in {
 'detection/v5/det.onnx':'61824840edf6e74581898930b8091b1b2318f4b2705a2e8a40ad3de7ac480133',
 'languages/chinese/rec.onnx':'26fa4f47060f58e25962b9af6beaee05c8182b90e026c4ecc6db165d9dfdc38a',
 'languages/chinese/dict.txt':'d1979e9f794c464c0d2e0b70a7fe14dd978e9dc644c0e71f14158cdf8342af1b'
}.items():
 p=root/Path(item).name
 if p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==expected:continue
 print('下载',item,flush=True)
 tmp=p.with_suffix('.part')
 with urllib.request.urlopen(base+item,timeout=120) as res,tmp.open('wb') as f:
    while chunk:=res.read(1024*1024):f.write(chunk)
 if hashlib.sha256(tmp.read_bytes()).hexdigest()!=expected:raise RuntimeError('校验失败 '+item)
 tmp.replace(p)
print('V5 模型已校验')
if __name__=='__main__':
    import tkinter as tk
    from tkinter import ttk,filedialog
    from pathlib import Path
    import threading,sys,os,time,queue,re,hashlib,traceback,ctypes
    home=Path(__file__).resolve().parent
    q=queue.Queue()
    root=tk.Tk()
    root.title('X 图文归档 · '+('全量复核' if os.getenv('X_FULL_REVIEW')=='1' else '智能分流'))
    root.geometry('560x335')
    root.minsize(500,330)
    frame=ttk.Frame(root,padding=20);frame.pack(fill='both',expand=True)
    title=ttk.Label(frame,text='正在启动…',font=('Microsoft YaHei UI',14,'bold'))
    title.pack(anchor='w')
    bars=[]
    for name in ('图片下载','识别与核验'):
        label=ttk.Label(frame,text=name+' · 等待统计',font=('Microsoft YaHei UI',10))
        label.pack(anchor='w',pady=(12,4))
        bar=ttk.Progressbar(frame,maximum=100);bar.pack(fill='x')
        bars.append((label,bar,name))
    note=ttk.Label(frame,text='正在读取文件…',wraplength=510)
    note.pack(anchor='w',pady=12)
    btn=ttk.Button(frame,text='打开输出文件夹',state='disabled')
    btn.pack(anchor='w')
    active=True
    def close():
        if active:root.iconify()
        else:root.destroy()
    root.protocol('WM_DELETE_WINDOW',close)
    def update():
        global active
        last=None
        while not q.empty():last=q.get()
        if last:
            msg,n,d,c,info,path,finished=last
            title.config(text=msg)
            for (label,bar,name),v in zip(bars,[d,c]):
                if n is None:continue
                pct=v*100/n if n else 100
                label.config(text=f'{name}     {v:,} / {n:,}     {pct:.1f}%' if n else name+' · 无图片')
                bar['value']=pct
            note.config(text=info)
            if path:btn.config(state='normal',command=lambda:os.startfile(path))
            active=not finished
        if active:root.after(180,update)
    def watch(path,pid):
        handle=ctypes.windll.kernel32.OpenProcess(0x100000,False,pid)
        todo={};done=0;got=0;waiting=[]
        for f in path.glob('*.md'):
            keys=set(re.findall(r':([\w-]+) -->',f.read_text(encoding='utf8')))
            todo[f.stem]=keys
        n=sum(map(len,todo.values()))
        while True:
            if all((path/(k+'包.zip')).exists() for k in ('文字','图片')):
                q.put(('归档完成',n,got,done,'两个压缩包已生成，缺图或识别失败请看文字包内的目录。',path,True));return
            if handle and ctypes.windll.kernel32.WaitForSingleObject(handle,0)==0:
                q.put(('任务已停止',n,got,done,'请查看原命令窗口的错误信息。',path,True));return
            for a,keys in todo.items():
                for p in (home/a/'images').glob('*'):
                    if p.stem in keys and p.suffix in ('.jpg','.webp','.png','.gif'):
                        waiting.append(home/a/'OCR'/(hashlib.sha256(p.read_bytes()).hexdigest()+'.json'))
                        keys.remove(p.stem);got+=1
            waiting=[p for p in waiting if not p.exists()]
            done=got-len(waiting)
            q.put(('正在归档 · '+', '.join(todo),n,got,done,'根据本地图片和识别缓存统计，每 3 秒刷新。请保留原命令窗口。',path,False))
            time.sleep(3)
    def worker():
        try:
            if sys.argv[1:2]==['--watch']:watch(Path(sys.argv[2]),int(sys.argv[3]));return
            import 独立归档 as 双包归档
            path=双包归档.run(files,report=lambda *args:q.put(args))
        except Exception:
            traceback.print_exc()
            q.put(('运行出错',None,0,0,traceback.format_exc().splitlines()[-1][:130]+'。详情见命令窗口。',None,True))
    files=sys.argv[1:]
    if not files:
        files=filedialog.askopenfilenames(parent=root,title='选择一份或多份 XPorter JSON',filetypes=[('JSON','*.json')])
    if files:
        threading.Thread(target=worker,daemon=True).start()
        update();root.mainloop()


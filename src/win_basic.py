import ctypes as c, ctypes.wintypes as w,sys,time
k=c.WinDLL('kernel32',use_last_error=True)
H=w.HANDLE; D=w.DWORD
class OV(c.Structure):
 _fields_=[('Internal',c.c_size_t),('InternalHigh',c.c_size_t),('Offset',D),('OffsetHigh',D),('hEvent',H)]
k.CreateFileW.argtypes=[w.LPCWSTR,D,D,c.c_void_p,D,D,H];k.CreateFileW.restype=H
k.CreateEventW.argtypes=[c.c_void_p,w.BOOL,w.BOOL,w.LPCWSTR];k.CreateEventW.restype=H
k.CloseHandle.argtypes=[H];k.WaitForSingleObject.argtypes=[H,D];k.WaitForSingleObject.restype=D
k.ReadFile.argtypes=[H,c.c_void_p,D,c.POINTER(D),c.POINTER(OV)];k.WriteFile.argtypes=k.ReadFile.argtypes
k.GetOverlappedResult.argtypes=[H,c.POINTER(OV),c.POINTER(D),w.BOOL];k.CancelIoEx.argtypes=[H,c.POINTER(OV)]
path=sys.argv[1];assert 'vid_34bf&pid_ff01' in path.lower()
h=k.CreateFileW(path,0xc0000000,3,None,3,0x40000000,None)
if not h or h==c.c_void_p(-1).value:raise c.WinError(c.get_last_error())
def io(fn,buf,ms):
 ev=k.CreateEventW(None,True,False,None);o=OV();o.hEvent=ev;n=D()
 try:
  if not fn(h,buf,len(buf),c.byref(n),c.byref(o)):
   e=c.get_last_error()
   if e!=997:raise c.WinError(e)
   if k.WaitForSingleObject(ev,ms)!=0:
    k.CancelIoEx(h,c.byref(o));k.GetOverlappedResult(h,c.byref(o),c.byref(n),True);return None
   if not k.GetOverlappedResult(h,c.byref(o),c.byref(n),False):raise c.WinError(c.get_last_error())
  return n.value
 finally:k.CloseHandle(ev)
def send(b):
 assert len(b)<=63
 q=c.create_string_buffer(bytes([0,len(b)])+b+bytes(63-len(b)),65)
 if io(k.WriteFile,q,2000)!=65:raise IOError('write failed')
def recv():
 q=c.create_string_buffer(65);n=io(k.ReadFile,q,200)
 if not n:return b''
 b=q.raw[:n];sz=b[1]
 if sz>63 or sz+2>len(b):raise IOError('bad report '+b.hex())
 return b[2:2+sz]
def until(token,seconds):
 end=time.monotonic()+seconds;result=bytearray()
 while time.monotonic()<end:
  b=recv();result.extend(b)
  if b:sys.stdout.buffer.write(b);sys.stdout.buffer.flush()
  if token in result:return
 raise TimeoutError(repr(result))
import threading
stop=threading.Event()
def read_loop():
 while not stop.is_set():
  try:b=recv()
  except OSError as e:
   if not stop.is_set():print('\nUSB disconnected:',e,flush=True)
   stop.set();return
  if b:sys.stdout.buffer.write(b);sys.stdout.buffer.flush()
t=threading.Thread(target=read_loop,daemon=True);t.start()
try:
 send(b'\r')
 while not stop.is_set():
  try:line=input()
  except (EOFError,KeyboardInterrupt):break
  if line.strip()=='.exit':break
  data=line.encode('ascii')+b'\r'
  for i in range(0,len(data),63):send(data[i:i+63])
finally:
 stop.set();t.join(1);k.CloseHandle(h)
